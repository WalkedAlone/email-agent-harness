# 企业内网部署说明（P3）

目标环境：Linux x86_64（Ubuntu 22.04+ / Debian 12+ / Rocky Linux 9+），Docker Engine + Docker Compose v2。

## 首次安装

```bash
cp .env.example .env
# 编辑 .env：HARNESS_APP_ENV=production、强随机 HARNESS_SECRET_KEY、HARNESS_MASTER_KEY、
# 域名/TLS、模型网关、OCR 服务、数据库/对象存储密码
bash deploy/scripts/verify.sh
bash deploy/scripts/install.sh
```

`install.sh` 会创建缺失的 `.env`、生成基础密钥、启动 Compose 栈并做健康检查。首次启动后按终端输出的一次性密码创建管理员；生产环境请设置 `HARNESS_APP_ENV=production` 并使用 HTTPS 反向代理（模板见 `deploy/nginx/harness.conf`）。

## 升级与回滚

```bash
bash deploy/scripts/upgrade.sh
```

升级脚本会先执行一次备份，再重建/启动镜像并检查迁移版本与健康状态。回滚时使用上一版本镜像与升级前备份目录执行恢复脚本。

## 备份与恢复

```bash
bash deploy/scripts/backup.sh
bash deploy/scripts/restore.sh --yes backups/<timestamp>
```

Windows 可使用 `deploy\scripts\backup.ps1` 与 `deploy\scripts\restore.ps1 -BackupPath backups\<timestamp> -Yes`。

备份内容包括 PostgreSQL dump、MinIO 数据卷压缩包和删除墓碑（tombstones）导出；默认保留 30 天，可通过 `HARNESS_BACKUP_RETENTION_DAYS` 调整。恢复后脚本会调用 `python -m app.cli apply-tombstones`，防止已永久删除的邮件因恢复旧备份而重新出现。

## Gmail OAuth 与时间解析配置

- **Gmail OAuth（同步 + 发信）**：在 `.env` 设置 `HARNESS_GMAIL_CLIENT_ID`、`HARNESS_GMAIL_CLIENT_SECRET`，并在 Google Cloud Console 启用 Gmail API、配置 OAuth 同意屏幕。生产环境需将回调地址设置为公网 HTTPS 地址（示例：`https://mail.example.com/accounts/gmail/callback`），并同步设置 `HARNESS_GMAIL_REDIRECT_URI`；该路径由前端 `user-web` 提供，Nginx 仅需保持现有 `/` 反向代理与 HTTPS 转发。`HARNESS_GMAIL_SCOPES` 默认包含 `gmail.readonly` 与 `gmail.send`；修改环境变量后重建 backend 容器。
- **Gmail 应用专用密码**：无需 Google Cloud 项目，在 Google 账号开启两步验证生成应用专用密码后，在页面“邮箱账号 → IMAP / SMTP 邮箱”选择“Gmail（应用专用密码）”预设即可。
- **时间解析时区**：`HARNESS_LOCAL_TIMEZONE_OFFSET_MINUTES` 默认 `480`（UTC+8），用于解析邮件正文中的相对日期/时间和无时区时间；海外部署请按目标时区设置固定偏移量（不支持夏令时自动切换）。
- **自动收信与自动分析**：默认开启后台轮询（`HARNESS_AUTO_SYNC_ENABLED=true`、`HARNESS_AUTO_SYNC_INTERVAL_SECONDS=60`、`HARNESS_AUTO_SYNC_INITIAL_DELAY_SECONDS=10`）、附件自动解析/OCR（`HARNESS_AUTO_EXTRACT_ATTACHMENTS=true`、`HARNESS_AUTO_EXTRACT_MAX_ATTACHMENTS_PER_SYNC=20`）和自动分析（`HARNESS_AUTO_ANALYZE_NEW_MESSAGES=true`、`HARNESS_AUTO_ANALYZE_MAX_MESSAGES_PER_SYNC=5`）。默认随 Compose 启动内置 OCR 服务（Tesseract 中英文，支持 PDF 渲染），后端默认连接 `http://ocr:8080`；扫描版/无文本 PDF 会自动 OCR 后入库并可被搜索。自动分析会对新入站邮件调用模型执行分诊、中文摘要与待办/日程提取，会产生额外模型 Token 消耗；如使用外部模型请评估配额，可通过环境变量关闭或调小每轮数量。后台任务随 backend 进程启动，建议单 worker 运行（当前 Docker 配置为单进程）；多 worker 时会重复轮询（数据库去重仍生效）。
- **对话与记忆**：对话默认使用约 1M token 上下文预算（`HARNESS_CHAT_CONTEXT_WINDOW_TOKENS=1000000`，包含系统提示、长期记忆、引用邮件/OCR 附件结果、完整会话历史和输出预留；单轮最多引用 10 封邮件由 `HARNESS_CHAT_MAX_REFERENCE_EMAILS=10` 控制，可在对话中手动搜索添加/移除引用邮件）；`HARNESS_CHAT_EMAIL_EXCERPT_CHARS=120000`、`HARNESS_CHAT_ATTACHMENT_EXCERPT_CHARS=120000` 控制单封邮件/附件在预算内的最大摘录字符数；`HARNESS_CHAT_LONG_TERM_MEMORY_LIMIT=50` 控制注入提示词的长期记忆条数上限；可用 `HARNESS_CHAT_MODEL` 单独指定聊天模型（需该模型实际支持相应上下文长度），聊天会话与长期记忆存储在 PostgreSQL，迁移 `0006_chat_memory` 自动创建对应表。
- **摘要与分诊规则**：AI 线程摘要和每日摘要固定输出简体中文；发票、收据、账单和付款确认类邮件默认归为 `normal`（而非 `urgent` 或 `ignore`），只有明确要求收件人在今天/下一工作日/两个工作日内审批或付款时才归为 `urgent`。
- **分诊校准与评测看板**：线程详情页可人工纠正分诊分类并保存用户/团队校准样本，后续分诊自动注入；`/analytics` 展示分诊准确率、OCR 成功率、上下文 Token 与本月模型费用；`GET /api/v1/analytics/overview` 提供原始数据。校准样本上限由 `HARNESS_TRIAGE_CALIBRATION_MAX_EXAMPLES=20` 控制。
- **待办提醒与日历**：工作台展示到期/逾期提醒并支持一键确认/忽略候选；已确认日程提供 Google Calendar 预填链接，企业日历可导出 iCal。
- **Gmail Pub/Sub 实时推送**：在 Google Cloud 启用 Pub/Sub、创建主题并授予 Gmail 发布权限后，在 `.env` 设置 `HARNESS_GMAIL_PUBSUB_TOPIC=projects/<project>/topics/<topic>` 与 `HARNESS_GMAIL_PUBSUB_WEBHOOK_TOKEN=<强随机令牌>`；将 Pub/Sub 订阅的 push endpoint 设置为 `https://<域名>/api/v1/email/webhooks/gmail?token=<强随机令牌>`，重建 backend 后在邮箱账号页对 Gmail 账号点击“开启实时推送”。收到 push 后后端会在后台同步对应邮箱并生成站内/浏览器通知。Gmail watch 有有效期，需要在到期前重新开启（当前提供手动/API 入口）；IMAP 邮箱仍为定时轮询。
- **PWA 与浏览器通知**：员工端提供 `/manifest.webmanifest` 与 `/sw.js`，登录后在顶栏通知中心可开启浏览器通知；新邮件/紧急邮件由前端轮询站内通知后弹出系统通知（页面保持打开；后台标签页可能受浏览器节流影响）。
- **迁移 0007**：新增 `triage_examples` 表及 `chat_memories.enabled/scope` 字段；后端容器启动时自动执行 `alembic upgrade head`。
- 升级到包含迁移 `0005_p4_refinements` 的版本后，后端启动时会自动添加提取项软删除字段并把 Outbox 的草稿外键调整为 `SET NULL`（已发送草稿会被物理清理，Outbox 历史保留）。

## 定期维护

```bash
# 应用保留策略（回收站/附件缓存/邮件缓存/元数据/审计日志）
docker compose -f deploy/docker-compose.yml exec -T backend python -m app.cli retention-cleanup --dry-run
docker compose -f deploy/docker-compose.yml exec -T backend python -m app.cli retention-cleanup
# 处理 Outbox 队列
docker compose -f deploy/docker-compose.yml exec -T backend python -m app.cli process-outbox
# 健康检查
bash deploy/scripts/healthcheck.sh
```

建议使用 cron 或企业调度器定期执行保留清理、Outbox 处理和备份。
