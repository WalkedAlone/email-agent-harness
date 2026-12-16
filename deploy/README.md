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
