# Enterprise Email Agent Harness

企业内部使用的邮件智能体 Harness：员工可自行接入多个邮箱，通过公司默认模型（DeepSeek）或管理员允许的个人 BYOK 模型完成邮件分诊、摘要、搜索问答、草稿与确认发送等能力。

> 当前阶段：**P3 已完成**（数据保留与删除/恢复、法律保全预留与删除拦截、审计增强与导出、MFA/会话安全策略、Linux Docker 部署/备份/恢复/升级脚本、回归测试）。详细设计见 [`docs/enterprise-harness-design.md`](docs/enterprise-harness-design.md)（v1.1 设计定稿）。
>
> P2 已支持：草稿与确认发送/Outbox（发送成功后草稿自动物理删除并保留 Outbox 记录，也支持手动删除未发送草稿）、基础规则、附件解析与本地 OCR 接入、待办/日程提取（自动解析邮件正文中的相对/绝对时间与时间段，支持软删除与恢复）、员工 BYOK、PII 脱敏、用量与配额报表。
>
> P4 已支持：后台定时自动同步新邮件；新入站邮件自动分诊（紧急程度）、生成线程摘要并创建待确认的待办/日程候选；搜索问答与邮件对话支持短期会话记忆、长期记忆管理、邮件/线程直接开启对话，并最多引用 10 封邮件问答。P4 增强：分诊人工纠错与用户/团队校准样本注入；首页一键确认/忽略与到期提醒、Google Calendar 快捷添加与企业日历 iCal 导出；会话搜索/导出、批量引用、长期记忆搜索/编辑/启停/场景范围与自动标题；Gmail Pub/Sub 推送 + 站内/浏览器/PWA 新邮件通知；分诊准确率、OCR 成功率、上下文 Token 与模型费用评测看板。
>
> P1 已支持：Mock 演示邮箱、Gmail OAuth（同步+发信）与 Gmail 应用专用密码 IMAP/SMTP 预设、国内企业邮箱 IMAP 接入、QQ/163/126 私人邮箱预设与自定义 IMAP 接入、首次 90 天 + 增量同步、统一收件箱/线程视图、跨账号 BM25 搜索（含中文摘要）、AI 分诊/线程摘要/每日摘要/带引用搜索问答、DeepSeek/OpenAI 兼容模型网关、用量账本；前端员工端已提供邮箱账号、收件箱、线程详情、搜索问答和用量页面。
>
> 前端界面已升级为完整设计系统：明暗双主题、响应式侧边栏应用外壳、统一组件库（按钮/表单/卡片/徽标/表格/Toast/确认弹窗/骨架屏/空状态）与自绘图标集，覆盖员工端全部页面与管理控制台。

## 技术栈

- 后端：Python 3.12（本地兼容 3.11+）、FastAPI、Pydantic v2、SQLAlchemy 2、Alembic、PostgreSQL 16、Redis 7、MinIO
- 前端：Next.js App Router、TypeScript、TanStack Query、自研设计系统 `@harness/ui`（明暗主题、响应式应用外壳、组件库、SVG 图标、Toast/确认弹窗）、中英文 i18n 基础框架
- 部署：Docker Compose（开发主机 Windows 可使用 Docker Desktop / WSL2；生产为 x86_64 Linux）
- 认证安全：本地账号 + 管理员邀请制、首次安装唯一管理员一次性密码、强制改密、强制 TOTP MFA、会话超时与刷新令牌轮换

## 目录结构

```text
backend/
  app/
    api/v1/          # REST API
    core/            # 配置、安全、日志、异常、类型、token、tokenizer
    db/              # SQLAlchemy engine / session / Base
    models/          # 用户、邀请、刷新令牌、审计、系统设置
    schemas/         # Pydantic 模型
    services/        # 认证、邀请、初始化、AI 能力参考实现
    agent/           # 迁移后的 Runtime、工具协议、注册表、HITL
    retrieval/       # 迁移后的 BM25 与文档检索
    llm/             # Model Gateway 抽象（P0 使用 mock provider）
    tools/sandbox/   # 参考沙箱实现（生产替换容器沙箱）
    evals/           # 评测记录与检查脚手架
  migrations/        # Alembic
  tests/             # P0 单元/集成测试
frontend/
  apps/user-web/     # 员工端 Next.js（工作台、收件箱、线程、搜索、草稿、规则、待办、模型、回收站、用量）
  apps/admin-web/    # 企业管理后台 Next.js（登录、用户/邀请、规则审批、模型策略、用量、审计、合规与保留）
  packages/ui/       # 共享设计系统 styles.css、组件库、图标与 i18n 字典
  packages/api-client/
deploy/
  docker-compose.yml
  docker/            # 后端/前端 Dockerfile
  scripts/           # dev-up.ps1 / dev-up.sh
docs/
  enterprise-harness-design.md
```

## 前端界面与设计系统

- **设计系统**：`frontend/packages/ui/src/styles.css` 提供完整设计令牌与组件样式（明暗双主题、语义色、阴影、圆角、排版），`@harness/ui` 导出 React 组件：`Button`、`Card`、`Field`、`Badge`、`Avatar`、`Callout`、`EmptyState`、`Skeleton`、`PageHeader`、`Icon`、`ThemeToggle`、`UiProvider`（Toast 与确认弹窗）及 `useToast`/`useConfirm`。
- **应用外壳**：左侧分组侧边栏 + 顶栏快捷搜索 + 用户区，小屏幕自动折叠为抽屉式导航；支持浅色 / 深色主题切换（跟随系统并记忆偏好）。
- **员工端页面**：工作台（统计卡片、快捷入口、最近邮件、AI 每日摘要、待确认事项）、统一收件箱（账号筛选/未读过滤/同步/摘要）、线程详情（AI 摘要/分诊/回复草稿/附件提取）、搜索与 AI 问答（引用卡片）、草稿与 Outbox、自动规则与 Dry-run 预览、待办与日程、邮箱账号、模型设置（策略/偏好/BYOK）、回收站、用量统计（配额进度条、每日趋势、任务/模型分布与明细表）。
- **管理后台**：独立管理员登录（密码 + TOTP MFA、角色校验），侧边栏应用外壳（明暗主题 / 移动端抽屉），包含控制台首页（系统状态、待处理事项、最新审计）、用户管理（搜索筛选、角色调整、启用/停用）、邀请管理（生成一次性邀请链接与邀请码复制、撤销）、规则审批（通过/驳回）、模型策略（BYOK/外部模型/PII 脱敏/附件全文/服务商开关）、用量与配额（企业配额进度与按用户分布）、审计日志（搜索、动作筛选、JSONL/CSV 导出）、合规与保留（保留策略与 Dry-run 清理、安全策略、法律保全工作流、删除任务与数据墓碑）。

## 快速开始

### 方式一：Docker Compose 一键启动（推荐）

前置条件：Docker Engine / Docker Desktop（Windows 需启用 WSL2）。

Windows PowerShell：

```powershell
Copy-Item .env.example .env
.\deploy\scripts\dev-up.ps1
```

Linux / macOS：

```bash
cp .env.example .env
bash deploy/scripts/dev-up.sh
```

服务地址：

- 后端 API 文档：<http://localhost:8000/docs>
- 员工端：<http://localhost:3000>
- 管理后台：<http://localhost:3001>
- MinIO Console：<http://localhost:9001>

首次启动脚本会执行数据库迁移并输出唯一管理员的**一次性密码**（仅终端输出一次，不写入应用日志）。首次登录后必须修改密码并绑定 TOTP MFA（Google / Microsoft Authenticator）。

如需手动初始化管理员：

```bash
docker compose -f deploy/docker-compose.yml exec backend python -m app.cli bootstrap-admin
```

一次性密码过期后，通过本地命令重置：

```bash
docker compose -f deploy/docker-compose.yml exec backend python -m app.cli reset-bootstrap-password
```

启用真实大模型（可选）：复制 `.env.example` 为根目录 `.env`，设置：

```dotenv
HARNESS_MODEL_PROVIDER_MODE=openai_compatible
HARNESS_MODEL_API_KEY=sk-your-api-key
HARNESS_DEFAULT_MODEL=deepseek-chat
```

然后重新运行 `.\deploy\scripts\dev-up.ps1`（脚本会自动加载根目录 `.env`）。未配置密钥时仍可使用本地 Mock 模型完成演示，Mock 模式会基于检索到的邮件生成抽取式回答。

### 方式二：本地开发

后端：

```bash
cd backend
uv sync --extra dev
# 若暂不启动 PostgreSQL，可先用 SQLite：
#   export HARNESS_DATABASE_URL=sqlite+pysqlite:///./dev.db   (Windows PowerShell: $env:HARNESS_DATABASE_URL="sqlite+pysqlite:///./dev.db")
uv run alembic upgrade head
uv run python -m app.cli bootstrap-admin
uv run uvicorn app.main:app --reload --port 8000
```

前端：

```bash
cd frontend
npm install
npm run dev:user    # http://localhost:3000
npm run dev:admin   # http://localhost:3001
```

## 测试与检查

后端：

```bash
cd backend
uv run pytest -q
uv run ruff check app tests
```

前端：

```bash
cd frontend
npm run typecheck
npm run build
```

Docker Compose 配置校验：

```bash
docker compose -f deploy/docker-compose.yml config
```

## P3 已实现能力（治理、安全与交付）

- 回收站与删除：邮件移入回收站、恢复、永久删除；永久删除级联清理附件文本与派生日程/待办，并写入 `data_tombstones`；空回收站与管理员批量删除（需二次确认）
- 法律保全预留：管理员发起、合规负责人审批、管理员申请解除、法务负责人审批；处于保全（含待审批/解除待审批）的数据禁止删除，流程与操作全部审计
- 数据保留策略：管理员可配置回收站、附件/OCR 临时数据、邮件缓存、邮件元数据、审计日志、备份保留天数；`python -m app.cli retention-cleanup` 或管理员接口执行，支持 dry-run；受法律保全的数据跳过并计数
- 备份/恢复不复活：`deploy/scripts/backup.sh|ps1` 生成 PostgreSQL dump、MinIO 卷归档与墓碑导出；`restore.sh|ps1` 恢复后自动执行 `apply-tombstones` 清理已永久删除数据
- 审计增强：审计记录请求 ID（`request_id`），支持管理员按 JSONL/CSV 导出并可按动作/时间过滤
- 用户数据导出：`GET /api/v1/me/export` 导出个人资料、邮箱、邮件、草稿、规则、抽取与用量；前端回收站页提供“导出我的数据”
- 安全策略加固：管理员可配置员工强制 MFA、普通用户/管理员空闲超时、最大会话时长；管理员/合规/法务/系统管理员角色强制 MFA；角色扩展支持合规与法务审批隔离
- 企业内网交付脚本：安装、升级（升级前自动备份）、健康检查、配置预检、备份/恢复、Nginx TLS 反向代理模板；部署说明见 [`deploy/README.md`](deploy/README.md)
- 新增员工端页面：`/trash`（回收站、恢复/永久删除/清空、数据导出）；线程详情页支持“移入回收站”

### P3 新增主要接口

- 用户：`GET /api/v1/trash`、`DELETE /api/v1/email/messages/{id}`、`POST /api/v1/trash/{id}/restore`、`DELETE /api/v1/trash/{id}?confirm=true`、`POST /api/v1/trash/empty?confirm=true`、`GET /api/v1/me/export`、`GET /api/v1/retention`
- 管理员：`GET/PATCH /api/v1/admin/retention-policy`、`POST /api/v1/admin/retention/run`、`GET /api/v1/admin/deletion-jobs`、`POST /api/v1/admin/deletions/batch`、`GET/POST /api/v1/admin/legal-holds`、保全审批/解除接口、`GET/PATCH /api/v1/admin/security-policy`、`GET /api/v1/admin/tombstones`、`GET /api/v1/admin/audit-logs/export`

## P2 已实现能力（发送、规则、附件、抽取、BYOK 与用量）

- 草稿与确认发送：AI 或模板生成回复/全部回复/转发/新邮件草稿，支持人工编辑；必须经用户点击确认才进入 `outbox`；发送前检查收件人、主题/正文、外部域名提醒和每日发送配额；Mock、IMAP/SMTP 与 Gmail OAuth 发送，失败自动重试并保留错误；发送成功后草稿记录被物理删除，Outbox 记录保留（`draft_id` 置空以保留发送历史）；排队/发送中的草稿不可删除，失败的草稿删除后 Outbox 失败记录仍保留供审计
- 基础规则：条件（发件人/域名、主题、正文关键词、附件、分类）与动作（打标签、移动文件夹、生成草稿、站内通知）；支持 dry-run 预览、运行记录、管理员审批后生效；禁止发送/删除/转发类自动动作
- 附件解析与 OCR：同步时保存附件内容（Gmail 自动下载附件内容，IMAP 同步即取回内容），并在同步后自动解析；支持 TXT/CSV/MD/HTML/PDF/DOCX/XLSX/PPTX 文本抽取；PDF 优先提取内嵌文本，扫描版/无文本页自动调用本地 OCR 服务（Tesseract 中英文，PDF 由 PyMuPDF 渲染），图片同样走 OCR；历史缺失内容的附件在点击“提取文本 / OCR”时会尝试从原邮箱回取内容；Docker Compose 默认启动 OCR 容器并设置 `HARNESS_OCR_SERVICE_URL=http://ocr:8080`，限制 25MB、每封 20 个附件、单文档 100 页、每日 100 页 OCR 配额并做魔数/可执行文件扫描；提取文本进入 BM25 搜索与附件查看
- 待办与日程提取：从邮件正文（管理员允许时可含附件全文）提取任务、截止时间、会议、地点、参会人、会议链接；自动识别中英文相对/绝对时间表达（如“明天下午五点前”“5pm today”“下周三10:30”“2026-12-20 14:00”）、时间段（如“明天10:00-11:30”“今天下午三点到五点”）、相对时长（如“in 2 hours”“两小时后”）及常见时区缩写（UTC/GMT/EST/EDT/PST/PDT 等），并按 `HARNESS_LOCAL_TIMEZONE_OFFSET_MINUTES`（默认 UTC+8）解析为 UTC 时间；仅出现时间且已过期时自动顺延到次日；模型返回无时区的时间按本地时区解释；模型未返回时间时由确定性解析器按条目文本补齐；支持确认/忽略/软删除、恢复与永久删除（页面“最近删除”），支持导出已确认项目为 iCal（VEVENT/VTODO）
- 员工 BYOK 与模型策略：支持 DeepSeek/OpenAI/Gemini/Anthropic/自定义 OpenAI 兼容网关；个人 API Key 加密保存且不回显；员工选择公司默认模型或个人模型；管理员配置 BYOK 开关、提供方白名单、外部模型开关、附件全文发送与 PII 脱敏策略
- 数据边界与配额：模型调用前支持邮箱、手机号、身份证、银行卡 PII 脱敏并记录审计；用户级/企业级月度 Token 配额（80% 提醒、100% 拒绝）、OCR 页数配额、发送配额；员工端用量报表与管理员企业用量报表

### 启动本地 OCR 服务

Docker Compose 会默认启动本地 OCR 服务（`ocr` 容器），后端默认使用 `HARNESS_OCR_SERVICE_URL=http://ocr:8080`；非 Docker 本地运行后端时，可单独启动该服务并设置 `HARNESS_OCR_SERVICE_URL=http://localhost:8080`。OCR 服务支持图片与 PDF，返回 `{text, pages}`，也可以替换为企业自建 OCR HTTP 服务。

### P2 新增主要接口

- 草稿/发件：`POST/GET /api/v1/email/drafts`、`PATCH/DELETE /api/v1/email/drafts/{id}`（发送后草稿已物理删除；排队中返回 409）、`POST /api/v1/email/drafts/{id}/submit`、`GET /api/v1/email/outbox`、`POST /api/v1/email/outbox/{id}/retry`
- 规则：`GET/POST /api/v1/rules`、`POST /api/v1/rules/{id}/preview`、`GET /api/v1/rules/{id}/runs`、管理员审批 `POST /api/v1/admin/rules/{id}/decision`
- 附件：`POST /api/v1/email/attachments/{id}/extract`、`GET /api/v1/email/attachments/{id}/text`
- 抽取：`POST /api/v1/email/messages/{id}/extract`、`GET /api/v1/extractions`、`GET /api/v1/extractions/deleted`、`PATCH/DELETE /api/v1/extractions/tasks|events/{id}`、`POST /api/v1/extractions/tasks|events/{id}/restore`、`DELETE /api/v1/extractions/tasks|events/{id}/purge`、`GET /api/v1/extractions/export.ics`
- 模型：`GET /api/v1/models`、`GET/POST/DELETE /api/v1/me/model-credentials`、`PATCH /api/v1/me/model-preferences`、管理员 `GET/PATCH /api/v1/admin/model-policy`
- 用量：`GET /api/v1/usage/report`、管理员 `GET /api/v1/admin/usage-report`

## P4 自动化收信与对话记忆

- **后台自动同步**：后端启动时创建轮询任务，默认每 60 秒同步所有启用且状态正常的邮箱（`HARNESS_AUTO_SYNC_ENABLED`、`HARNESS_AUTO_SYNC_INTERVAL_SECONDS`、`HARNESS_AUTO_SYNC_INITIAL_DELAY_SECONDS`）；手动点击同步仍可立即触发。收件箱页面每 30 秒静默刷新列表。
- **附件自动解析与 OCR**：同步新邮件后自动解析附件文本；Gmail 同步会下载附件内容，IMAP 同步已带附件内容；PDF 优先提取内嵌文本，扫描版/无文本页自动调用 OCR 服务（默认 `http://ocr:8080`）并写入 `extracted_text`；同步响应返回 `attachments_extracted`。
- **新邮件自动分析**：同步完成后，对本次新增的收件箱邮件（按时间倒序，默认最多 `HARNESS_AUTO_ANALYZE_MAX_MESSAGES_PER_SYNC=5` 封）自动执行：
  - AI 分诊（`urgent/normal/ignore` + 中文理由 + 置信度）写入邮件，收件箱/工作台显示紧急徽标；发票/收据/账单类邮件默认 `normal`（而非 `urgent` 或 `ignore`），只有明确要求限时审批或付款时才为 `urgent`；
  - 调用待办/日程提取生成 `candidate` 状态的待办与会议候选，用户可在“待办与日程”页面确认、忽略、删除或恢复；
  - 为涉及的邮件线程自动生成/更新中文 AI 摘要（线程摘要与每日摘要均固定输出简体中文）；
  - 分析在核心同步提交后执行，单封失败不会影响已同步邮件与游标；同步响应返回 `attachments_extracted / auto_triaged / auto_summarized / tasks_created / events_created`。
- **首页新邮件摘要**：首页顶部“新邮件摘要与紧急程度”区域直接展示最新邮件的紧急/普通/忽略徽标、分诊理由和中文摘要，无需进入详情页。
- **多轮对话与记忆**：
  - **1M 上下文（短期记忆）**：每个会话的所有消息保存在 `chat_messages`，调用模型时按约 1M token 上下文预算（`HARNESS_CHAT_CONTEXT_WINDOW_TOKENS=1000000`）动态纳入系统提示、长期记忆、引用邮件/OCR 附件结果、完整会话历史与当前问题，并预留输出 token，不再固定截断为 12 条消息；模型实际支持的上下文长度需与所配置模型匹配；调用响应返回 `context_usage` 用量明细；
  - **长期记忆**：`chat_memories` 按用户保存事实/偏好/指令，自动注入每次对话的系统提示；支持在对话框“长期记忆”面板新增/删除、将 AI 回复“保存为长期记忆”，或在发送时勾选“同时保存到长期记忆”；
  - **搜索/问答对话**：搜索页可勾选最多 10 封结果邮件作为引用（`HARNESS_CHAT_MAX_REFERENCE_EMAILS=10`）后开启对话；未手动引用时按问题自动检索相关邮件（最多 10 封），并保留上一轮引用用于追问；回答带引用邮件链接；会话中可随时点击“手动添加邮件”搜索并加入/移除引用邮件（最多 10 封）；
  - **邮件直接对话**：邮件线程页支持“开启对话”（整线程上下文）及每封邮件“对话”（单封邮件上下文），对话中也可再手动添加其他邮件作为引用；
  - **默认模型路由**：聊天使用模型任务 `chat`，支持 `HARNESS_CHAT_MODEL` 单独指定模型，默认跟随公司默认模型或员工 BYOK 模型。

### P4 新增主要接口

- 对话：`GET/POST /api/v1/chat/conversations`、`GET/PATCH/DELETE /api/v1/chat/conversations/{id}`、`POST /api/v1/chat/conversations/{id}/messages`
- 长期记忆：`GET/POST /api/v1/chat/memories`、`PATCH/DELETE /api/v1/chat/memories/{id}`
- 同步响应新增：`auto_triaged`、`auto_summarized`、`tasks_created`、`events_created`

## P4 增强：校准反馈、提醒日历、对话增强、实时通知与评测看板

- **分诊反馈闭环**：线程详情页每封邮件提供“纠正分类”，可人工选择 `urgent/normal/ignore`、修改中文分诊理由并保存为用户级校准样本；管理员可勾选保存为团队级校准样本。后续分诊提示词自动注入可见的启用校准样本（`HARNESS_TRIAGE_CALIBRATION_MAX_EXAMPLES=20`），支持查看与删除样本。
- **待办与会议确认增强**：工作台“待确认事项”支持一键确认/忽略待办与日程候选；新增到期提醒（`GET /api/v1/extractions/reminders`，默认未来 48 小时 + 最近 7 天逾期，标记逾期/24 小时内即将到期）；已确认日程提供“添加到 Google Calendar”预填链接，企业日历继续支持 iCal（`.ics`）导出。
- **对话增强**：历史会话支持标题/消息全文搜索；会话可导出 Markdown 或 JSON；手动引用邮件支持勾选批量添加；长期记忆支持搜索、编辑、启用/停用与场景范围（全局/搜索问答/邮件对话），仅启用且匹配当前场景的记忆会注入提示词；搜索对话首次提问自动生成标题。
- **实时收信与通知**：Gmail 账号可调用 `POST /api/v1/email/accounts/{id}/watch` 开启 Gmail API watch 并绑定 Google Pub/Sub 主题；Pub/Sub push 推送至 `/api/v1/email/webhooks/gmail?token=...` 后在后台同步对应邮箱。新入站非忽略邮件会创建站内通知（紧急邮件前缀“紧急邮件：”，其余“新邮件：”），顶栏通知中心轮询展示并可标记已读；支持开启浏览器系统通知与 PWA（`/manifest.webmanifest`、`/sw.js`）。IMAP 邮箱目前仍使用后台定时轮询（未实现 IMAP IDLE），可通过缩短 `HARNESS_AUTO_SYNC_INTERVAL_SECONDS` 提高实时性。
- **评测与用量看板**：新增员工端 `/analytics` 页面与 `GET /api/v1/analytics/overview`，汇总分诊校准准确率/人工纠正次数/分类分布、OCR 成功率与附件状态、对话平均/最大上下文 Token/截断次数、本月调用次数/Token/预估费用及按任务/模型明细。

### P4 增强新增主要接口

- 分诊校准：`PUT /api/v1/email/messages/{id}/triage`、`GET /api/v1/email/triage/examples`、`DELETE /api/v1/email/triage/examples/{id}`
- 提醒与日历：`GET /api/v1/extractions/reminders?within_hours=48`；抽取事件响应新增 `google_calendar_url`
- 对话增强：`GET /api/v1/chat/conversations?q=...`、`GET /api/v1/chat/conversations/{id}/export?format=markdown|json`；长期记忆新增 `enabled`、`scope`（`global/search/email`）
- 实时通知：`POST /api/v1/email/accounts/{id}/watch`、`POST /api/v1/email/webhooks/gmail?token=...`；`GET /api/v1/notifications`、`POST /api/v1/notifications/{id}/read`
- 评测看板：`GET /api/v1/analytics/overview`

## P1 已实现能力（邮箱接入与只读 AI）

- 邮箱账号：单用户最多 5 个邮箱（可配置），Mock 演示邮箱 / Gmail OAuth（同步+发信） / Gmail 应用专用密码（IMAP+SMTP）预设 / 阿里、腾讯、网易、飞书 IMAP 配置档案，以及 QQ、163、126 私人邮箱预设和自定义 IMAP 主机；私人邮箱使用授权码或应用专用密码，凭证加密存储且接口不回显
  - **Gmail 方式一（OAuth，支持同步与发信）**：在 `.env` 设置 `HARNESS_GMAIL_CLIENT_ID`、`HARNESS_GMAIL_CLIENT_SECRET`，在 Google Cloud Console 启用 Gmail API 并登记重定向 URI（默认 `http://localhost:3000/accounts/gmail/callback`，需与 `HARNESS_GMAIL_REDIRECT_URI` 一致），重启 backend 后在“邮箱账号 → Gmail（OAuth）”点击连接；默认申请 `HARNESS_GMAIL_SCOPES`（`gmail.readonly` + `gmail.send`），可同步/搜索/AI 分析并通过 Gmail API 发信；访问令牌过期时自动使用 refresh token 刷新并加密回写，refresh token 失效或权限不足时账号状态变为“需要重新授权”，账号页提供重新授权/补充发信权限入口
  - **Gmail 方式二（应用专用密码，可发信）**：在 Google 账号开启两步验证并生成应用专用密码，在“邮箱账号 → IMAP / SMTP 邮箱”选择“Gmail（应用专用密码）”预设（`imap.gmail.com:993` / `smtp.gmail.com:465`），无需 Google Cloud 项目即可使用
- 同步：首次 90 天 + 游标增量同步、后台定时自动同步（默认 60 秒）、文件夹映射、`(account_id, provider_message_id)` 去重、线程重建、附件元数据、同步失败状态与审计
- 统一收件箱：跨账号线程列表、按账号/未读/重要/附件/标签筛选、线程详情与附件列表
- 搜索与问答：BM25 检索（支持中文 bigram）、`primary / selected / all` 账号范围、跨用户隔离、回答带邮件引用
- 只读 AI：邮件分诊（urgent/normal/ignore + 理由 + 置信度）、线程摘要、每日摘要、搜索问答
- Model Gateway：任务级路由（priority / summary / email_qa）、Mock 与 OpenAI 兼容（DeepSeek/OpenAI/本地网关）Provider、用量账本与月度统计
- 员工端页面：登录/MFA/首次安全初始化、邮箱账号、统一收件箱、线程详情、搜索问答、用量统计；中英文界面基础
- P1 真实环境接入前需要：DeepSeek API Key（`HARNESS_MODEL_API_KEY` 或 `DEEPSEEK_API_KEY`，当前默认 mock 模式可直接演示）、测试邮箱账号与 Gmail 项目资料

## P0 已实现能力

- 课程文件清理与核心代码迁移（Runtime、工具协议/注册表、HITL、BM25/文档检索、Model Gateway 抽象、沙箱参考实现、评测记录与检查、AI 能力参考实现）
- FastAPI 基础工程：配置分层、JSON 结构化日志、请求 ID、统一错误响应、安全响应头、CORS
- 数据库模型与 Alembic 初始迁移
- 安全初始化：唯一管理员、一次性随机密码（仅终端输出一次）、24 小时过期、强制改密、强制 TOTP MFA、过期本地重置
- 本地账号登录、登录限流与失败锁定、访问/刷新令牌、刷新令牌轮换与撤销、会话空闲超时与最大时长
- 管理员邀请制、接受邀请、用户启用/停用/角色更新、审计日志查询、系统状态查询
- 员工端/管理后台 Next.js 基础页面（登录、接受邀请、中英文切换基础）
- Docker Compose 开发环境与 Windows/Linux 一键启动脚本
- 基础测试与 GitHub Actions CI

## 后续阶段

- **P1**：Gmail OAuth + 国内企业邮箱 IMAP/SMTP 多邮箱接入、90 天首次同步 + 增量同步、统一邮件模型、统一收件箱、跨账号 BM25 搜索、DeepSeek Model Gateway、分诊/摘要/搜索问答、基础审计与用量
- **P2**：草稿与用户确认发送、Outbox、基础规则、附件解析与本地 OCR、日历/待办/会议提取、员工 BYOK、PII 脱敏、用量配额报表
- **P3**：保留/删除/备份、审计与法律保全预留、MFA/会话策略加固、部署包、评测回归、性能压测与验收支持

## 安全提醒

- 不要将 `.env` 提交到仓库；生产环境必须更换 `HARNESS_SECRET_KEY` 和 `HARNESS_MASTER_KEY`
- 一次性管理员密码仅通过本地终端输出，禁止写入日志、工单或聊天记录
- 生产环境请使用 HTTPS 反向代理，并限制管理端口仅内网访问
- 课程原始文件备份位于仓库外的 `assignment1-harness-backup-20261215.zip`
