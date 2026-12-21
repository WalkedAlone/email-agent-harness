# Enterprise Email Agent Harness

面向企业内网部署的邮件智能体平台。员工可接入多个邮箱账号，使用统一收件箱与 AI 能力完成邮件分诊、摘要、检索问答、草稿确认发送、附件解析、待办日程提取和模型用量管理。

项目提供员工端和管理员端，支持 Gmail OAuth、IMAP/SMTP、Mock 演示邮箱、OpenAI 兼容模型网关以及本地 OCR 服务。

## 核心能力

### 邮箱接入与同步

- 支持 Gmail OAuth、Gmail 应用专用密码、IMAP/SMTP 和 Mock 演示邮箱
- 支持首次同步、增量同步、后台定时同步和 Gmail Pub/Sub 推送
- 提供统一收件箱、邮件线程、账号筛选、未读筛选和附件管理
- 支持跨账号 BM25 检索，首期提供中文摘要与检索问答

### 邮件智能体

- 自动生成邮件分诊、线程摘要和每日摘要
- 支持搜索问答、邮件对话、线程对话和最多 10 封邮件引用
- 支持短期会话上下文和可搜索、可管理的长期记忆
- 支持人工纠正分诊并沉淀校准样本
- 支持待办、会议、截止时间、中英文相对时间和时区提取

### 草稿、规则与发送

- 支持回复、全部回复、转发和新邮件草稿
- 草稿必须经用户确认后才能提交到 Outbox
- 支持发送配额、收件人校验、外部域名提醒和失败重试
- 支持基于发件人、域名、主题、正文、附件和分类的自动规则
- 规则支持 Dry Run 预览，发送、删除和转发等高风险动作需人工处理

### 附件与 OCR

- 支持 TXT、CSV、MD、HTML、PDF、DOCX、XLSX 和 PPTX 文本抽取
- 内置 OCR 容器，支持图片、扫描件和无文本 PDF
- 支持附件大小、页数、格式、魔数和每日 OCR 配额限制
- 提取文本可参与搜索和邮件问答

### 模型、配额与成本

- 支持公司默认模型、员工 BYOK 和 OpenAI 兼容模型网关
- 支持按任务配置优先级、摘要、问答、草稿、抽取等模型
- 支持用户与企业月度 Token 配额、发送配额和 OCR 配额
- 支持调用明细、任务分布、上下文 Token 和预估费用统计
- 支持调用前 PII 脱敏和附件全文发送策略

### 企业安全与治理

- 支持本地账号、管理员邀请、TOTP MFA 和刷新令牌轮换
- 支持角色权限、会话超时、登录限流和操作审计
- 支持回收站、软删除、恢复、永久删除和删除墓碑
- 支持数据保留策略、法律保全、数据导出和审计日志导出
- 支持备份、恢复、升级、回滚、健康检查和 HTTPS 反向代理

## 系统架构

```text
Next.js 员工端 / 管理后台
            |
            v
      FastAPI REST API
            |
  +---------+----------+
  |                    |
  v                    v
Agent Runtime      邮箱连接器
  |                    |
  +--> Model Gateway   +--> Gmail API
  +--> BM25 检索       +--> IMAP / SMTP
  +--> 工具注册表      +--> Mock 邮箱
  |
  v
PostgreSQL + Redis + MinIO + 本地 OCR
```

主要分层包括：

- `frontend/apps/user-web`：员工端页面
- `frontend/apps/admin-web`：企业管理后台
- `frontend/packages/ui`：共享设计系统
- `frontend/packages/api-client`：前端 API 客户端
- `backend/app/api`：REST API 和认证依赖
- `backend/app/agent`：Agent Runtime、工具协议和人工审批
- `backend/app/connectors/email`：Gmail、IMAP/SMTP 和 Mock 连接器
- `backend/app/retrieval`：BM25 和文档检索
- `backend/app/llm`：模型网关和任务路由
- `backend/app/services`：同步、草稿、聊天、附件、抽取和用量等业务服务
- `backend/migrations`：Alembic 数据库迁移
- `deploy`：Docker Compose、容器镜像和运维脚本

详细设计可参阅 [`docs/enterprise-harness-design.md`](docs/enterprise-harness-design.md)。

## 技术栈

| 层级 | 技术 |
| --- | --- |
| 后端 | Python 3.11+、FastAPI、Pydantic v2、SQLAlchemy 2、Alembic |
| 数据存储 | PostgreSQL、Redis、MinIO |
| 检索与智能体 | BM25、自研 Agent Runtime、OpenAI 兼容模型网关 |
| 前端 | Next.js 15、React 19、TypeScript、TanStack Query |
| 用户界面 | 自研 `@harness/ui` 组件库、明暗主题、响应式布局、i18n |
| 部署 | Docker Compose、Docker、Nginx、Linux |
| OCR | Tesseract、PyMuPDF、本地 OCR HTTP 服务 |

## 项目结构

```text
.
├── backend/
│   ├── app/
│   │   ├── agent/
│   │   ├── api/v1/
│   │   ├── connectors/email/
│   │   ├── core/
│   │   ├── llm/
│   │   ├── models/
│   │   ├── retrieval/
│   │   ├── schemas/
│   │   └── services/
│   ├── migrations/
│   └── tests/
├── frontend/
│   ├── apps/
│   │   ├── user-web/
│   │   └── admin-web/
│   └── packages/
│       ├── api-client/
│       └── ui/
├── deploy/
│   ├── docker/
│   ├── nginx/
│   └── scripts/
└── docs/
```

## 快速开始

### 使用 Docker Compose

推荐使用 Docker Desktop 或 Linux Docker Engine。

#### Windows

```powershell
Copy-Item .env.example .env
.\deploy\scripts\dev-up.ps1
```

#### Linux / macOS

```bash
cp .env.example .env
bash deploy/scripts/dev-up.sh
```

启动后访问：

| 服务 | 地址 |
| --- | --- |
| 员工端 | http://localhost:3000 |
| 管理后台 | http://localhost:3001 |
| 后端 API 文档 | http://localhost:8000/docs |
| MinIO Console | http://localhost:9001 |

首次启动会执行数据库迁移并在终端生成唯一管理员的一次性密码。首次登录后需要修改密码并绑定 TOTP MFA。

### 本地开发

启动后端：

```bash
cd backend
uv sync --extra dev
uv run alembic upgrade head
uv run python -m app.cli bootstrap-admin
uv run uvicorn app.main:app --reload --port 8000
```

启动前端：

```bash
cd frontend
npm install
npm run dev:user
npm run dev:admin
```

后端也可使用 SQLite 进行轻量开发：

```bash
# Linux / macOS
export HARNESS_DATABASE_URL=sqlite+pysqlite:///./dev.db

# Windows PowerShell
$env:HARNESS_DATABASE_URL="sqlite+pysqlite:///./dev.db"
```

## 配置

可复制 `.env.example` 后按需修改。主要配置包括：

```dotenv
# 模型
HARNESS_MODEL_PROVIDER_MODE=mock
HARNESS_DEFAULT_MODEL=deepseek-chat
HARNESS_MODEL_API_BASE=https://api.deepseek.com/v1
# HARNESS_MODEL_API_KEY=sk-your-api-key

# Gmail OAuth
# HARNESS_GMAIL_CLIENT_ID=
# HARNESS_GMAIL_CLIENT_SECRET=
HARNESS_GMAIL_REDIRECT_URI=http://localhost:3000/accounts/gmail/callback

# 自动同步与对话
HARNESS_AUTO_SYNC_ENABLED=true
HARNESS_AUTO_SYNC_INTERVAL_SECONDS=60
HARNESS_CHAT_CONTEXT_WINDOW_TOKENS=1000000

# OCR 与附件
HARNESS_OCR_ENABLED=true
HARNESS_OCR_SERVICE_URL=http://ocr:8080
HARNESS_ALLOW_ATTACHMENT_FULL_TEXT=false

# 安全与保留
HARNESS_REQUIRE_MFA_FOR_EMPLOYEES=false
HARNESS_TRASH_RETENTION_DAYS=30
HARNESS_AUDIT_LOG_RETENTION_DAYS=365
HARNESS_BACKUP_RETENTION_DAYS=30
```

完整配置项请参阅 [`.env.example`](.env.example)。

### 配置 OpenAI 兼容模型

```dotenv
HARNESS_MODEL_PROVIDER_MODE=openai_compatible
HARNESS_MODEL_API_KEY=sk-your-api-key
HARNESS_DEFAULT_MODEL=deepseek-chat
```

未配置模型密钥时，系统默认使用 Mock 模型和本地演示数据。

### 配置 Gmail OAuth

1. 在 Google Cloud Console 创建 Web OAuth 2.0 凭据。
2. 启用 Gmail API。
3. 添加回调地址 `http://localhost:3000/accounts/gmail/callback`。
4. 在 `.env` 中设置 Gmail Client ID 和 Client Secret。
5. 重启后端并在邮箱账号页面连接 Gmail。

生产环境应使用 HTTPS 回调地址和强随机密钥。

## 测试与检查

后端测试和代码检查：

```bash
cd backend
uv run pytest -q
uv run ruff check app tests
```

前端类型检查和构建：

```bash
cd frontend
npm run typecheck
npm run build
```

Docker Compose 配置检查：

```bash
docker compose -f deploy/docker-compose.yml config
```

## 部署与运维

企业内网部署文档位于 [`deploy/README.md`](deploy/README.md)，包括：

- Linux 安装与升级
- 数据库和对象存储备份
- 删除墓碑恢复机制
- 健康检查
- 数据保留清理
- Outbox 队列处理
- Nginx HTTPS 反向代理

常用维护命令：

```bash
# 预览保留策略清理结果
docker compose -f deploy/docker-compose.yml exec -T backend \
  python -m app.cli retention-cleanup --dry-run

# 执行保留策略清理
docker compose -f deploy/docker-compose.yml exec -T backend \
  python -m app.cli retention-cleanup

# 处理 Outbox
docker compose -f deploy/docker-compose.yml exec -T backend \
  python -m app.cli process-outbox
```

## 安全建议

- 不要将 `.env`、API Key、邮箱凭据或证书提交到 Git。
- 生产环境必须替换 `HARNESS_SECRET_KEY` 和 `HARNESS_MASTER_KEY`。
- 建议启用强制 MFA、HTTPS 和内网管理端口隔离。
- 模型调用前应根据企业策略启用 PII 脱敏。
- 生产备份应定期验证恢复流程，并保留删除墓碑以防止旧备份恢复已删除数据。

## 许可证

本项目使用 [MIT License](LICENSE)。
