# 企业级 Agent Harness 详细设计

> 版本：v1.1（单企业内部版，设计定稿 + P1 实现记录）
> 日期：2026-12-15
> 状态：P0 清理与骨架、P1 邮箱接入与只读 AI、P2 发送/规则/附件/抽取/BYOK/脱敏/配额已完成并推送 GitHub；准备进入 P3。
> 工作目录：`assignment1-harness`（已从课程项目起点迁移为企业级项目结构）

---

## 0. 结论摘要

- 产品定位：面向 **单一企业内部员工** 的邮件智能体 harness；员工可自行接入多个邮箱，完成日常邮件智能处理。
- 交付形态：企业内部部署；首期标准 Linux x86_64 + Docker Compose 单机，可接企业已有 PostgreSQL/Redis/MinIO；不做跨企业 SaaS 多租户与在线计费。
- 用户与权限：企业管理员 + 内部员工两类主要角色；管理员管理本企业用户、模型策略、审计与安全策略；员工管理自己的邮箱与模型配置。首期管理员创建/邀请制，预留企业 SSO（OIDC/SAML）。
- 首发邮箱：Gmail API（企业自有 OAuth 应用，交付方协助配置）+ 国内企业邮箱（阿里/腾讯/网易/飞书，用户级 IMAP/SMTP）+ Provider Profile 接入。
- 多邮箱模型：单员工默认最多绑定 5 个邮箱账号（管理员可配），独立授权管理；首期支持个人邮箱，共享/委派邮箱纳入后续规划；搜索与发件采用混合默认策略。
- 模型服务：公司提供 DeepSeek 官方/云 API 作为基础/默认模型（统一网关、额度与审计；邮件内容按最小片段与 PII 脱敏后发送）；BYOK 采用企业管理员开启/审批 + 白名单 + 任务数据安全等级判断，员工只能在允许的提供方/模型范围内添加个人 API Key（Claude / GPT / Gemini / DeepSeek 等）；API Key 加密存储且不写入普通日志；管理员可禁用外部模型。
- 管理员初始化：首次安装自动生成唯一管理员账号与高强度随机一次性密码（仅终端输出一次、默认 24h 有效期、首次登录强制改密、强制绑定 TOTP MFA；过期走安全本地重置流程）。
- 配额与语言：双层月度 token 配额（用户 100 万输入 / 20 万输出；企业 5,000 万输入 / 1,000 万输出，试运行初始）；语言三层配置（平台 UI zh-CN、企业默认 zh-CN、用户设置覆盖）。
- 法律保全：首期不做完整保全管理系统，但预留 Legal Hold 状态与删除拦截机制，以及企业管理员/合规负责人/法务负责人/系统管理员角色。
- 部署依赖：本地 Docker；PostgreSQL、Redis、MinIO 等首期使用免费/开源版本。
- 首发能力：统一收件箱、AI 分诊/摘要/搜索问答、草稿与用户确认发送、基础规则（标签/移动/草稿）、附件解析/本地 OCR、日历/待办/会议提取；支持中/英文界面与国际化邮件内容。
- 技术栈：Python FastAPI + Next.js；PostgreSQL（pgvector 预留）、Redis、对象存储、轻量任务队列（后续可接 Temporal）、OpenTelemetry；首期检索仅 BM25。
- 客户端范围：首期 Web 用户端 + Web 管理后台 + REST API + OpenAPI 文档；平台运营后台、CLI/SDK、微信/钉钉/飞书机器人首期不做。
- 用量与额度：不做套餐、支付、开票；仅做企业内部用量与成本统计、公司默认模型额度与超额提醒；员工 BYOK 用量单独统计。
- 数据保留：首次同步最近 90 天；正文/附件/向量索引 30 天，元数据与摘要 180 天（管理员可配）；对话 180 天、Agent 日志 90 天、审计日志 365 天；普通删除进回收站（默认 30 天，可配置）、永久删除立即执行、管理员批量删除二次确认、法律保全单独管理；备份默认 30 天；级联清理且备份恢复不复活已删除数据。
- 模型数据边界：默认只发任务所需片段；附件全文需管理员开启；支持手机号/身份证号/邮箱等 PII 脱敏；管理员可禁止外部/公有云模型，只允许公司内部网关或本地模型。
- 多语言策略：输出语言优先级 用户明确指定 > 个人偏好 > 线程语言 > 企业默认；界面语言与输出语言分离。
- 安全合规：企业内网部署、角色与权限隔离、MFA/会话策略、凭证信封加密、全量审计、审批流、DLP、防提示注入、沙箱执行；首期不强求国密，预留适配接口。
- 附件与 OCR：平台内置 PaddleOCR 容器（可切换企业自建 OCR）；单附件 25 MB、每封 20 个附件、单文档 100 页、试运行每企业每日 100 页；压缩包默认关闭；格式白名单、MIME/魔数检测、恶意扫描、解压大小/嵌套限制。
- 首期试点规模（已确认）：1 家企业、50 名员工、平均 3 个邮箱/人（约 150 个邮箱）、约 4,500 封/日、10 个并发会话（后续可扩展）。

### 0.1 范围收敛说明（v0.6）

相对原 v0.5 方案，本版本明确收敛为 **单一企业内部使用的邮件智能体 harness**，以降低实施难度：

- 不建设跨企业 SaaS 多租户、套餐订阅、在线支付、自动开票、平台运营后台；原文档中的 `tenant` / 租户概念默认指本企业内部实例（或直接以企业配置替代）。
- 部署以企业内部 Docker Compose 单机为主，Kubernetes/Helm、区域 Cell、商业化 License 机制首期不做。
- 首期聚焦员工个人邮箱接入、统一收件箱、基础 AI 能力、草稿确认发送、基础规则、附件 OCR、日历/待办/会议提取；共享/委派邮箱、更多邮箱协议、IM 机器人等列为后续。
- 保留企业管理员后台用于用户、模型策略、审计、保留策略与配额管理；员工端支持公司默认模型与个人 BYOK 模型选择。
- 首期登录采用本地账号 + 管理员邀请制，预留企业 SSO；员工 BYOK 需企业管理员开启/审批并在白名单内使用，管理员可禁用外部模型。

---

## 1. 背景与目标

### 1.1 现状

当前仓库是课程作业项目，具备以下可复用组件：

- Agent Runtime 雏形：`cs329z_hw1/agent/session.py`、`tool_protocol.py`、`tool_registry.py`
- 模型封装：`cs329z_hw1/llm.py`（缓存、账本、预算）
- 终端沙箱：`cs329z_hw1/sandbox.py`、`sandbox_windows.py`
- 通用类型与工具：`types.py`、`tokens.py`、`tokenizer.py`、`user.py`
- BM25 检索：`cs329z_hw1/pipelines/bm25.py`
- 评测框架：`cs329z_hw1/simulation/`

同时包含大量课程专用内容：`tests/`、`runs/`、`adapters.py`、`cardinal.py`、`data.py`、`show.py`、课程数据与 PDF 等。

### 1.2 目标

1. 构建可企业内部部署、可扩展、可审计的邮件智能体平台。
2. 真实连接和管理多个邮箱账号，形成统一收件箱与统一邮件模型。
3. 基于邮箱提供可落地的 AI 能力：分诊、摘要、检索问答、草稿、基础规则、附件理解、日程提取。
4. 将“人机协同审批、权限治理、成本控制、可观测性、评测”做成平台基础能力，而不是事后补丁。
5. 一套代码支持企业内部部署，并可平滑扩展测试/生产环境。

### 1.3 非目标

- 本期不做完整办公套件（文档协同、即时通讯全功能）。
- 本期不做自研大模型训练。
- 本期不追求覆盖所有邮箱协议，按首发 provider 逐步扩展。

### 1.4 已确认决策

| 决策项 | 结论 |
|---|---|
| 部署形态 | 单一企业内部部署；首期 Linux x86_64 + Docker Compose 单机 |
| 登录方式 | 本地账号 + 管理员邀请制，预留企业 SSO（OIDC/SAML） |
| 数据与模型 | 公司默认模型 DeepSeek + 员工个人 BYOK 模型；BYOK 需企业管理员开启/审批、白名单与任务数据安全等级检查；管理员可禁用外部模型 |
| 管理初始化 | 首次安装生成唯一管理员账号 + 一次性密码（仅终端输出一次、24h 有效、首次改密、强制 TOTP MFA） |
| 配额 | 用户月输入 100 万 / 输出 20 万 token；企业月输入 5,000 万 / 输出 1,000 万 token（试运行初始） |
| 语言配置 | 平台 UI zh-CN、企业默认 zh-CN、用户设置覆盖；支持英文切换 |
| 法律保全 | 首期预留 Legal Hold 状态与删除拦截，不做完整保全管理系统 |
| 首发邮箱 | Gmail API（企业自有 OAuth 应用，交付方协助）；阿里/腾讯/网易/飞书企业邮箱（用户级 IMAP/SMTP） |
| 首发能力 | 统一收件箱、分诊/摘要/搜索问答、草稿确认发送、基础规则、附件解析/本地 OCR、日历待办提取 |
| 技术栈 | Python FastAPI + Next.js |
| 模型来源 | 公司默认模型：DeepSeek 官方/云 API；员工 BYOK（Claude/GPT/Gemini/DeepSeek 等）；本地/内部网关（可选） |
| 检索方式 | 首期仅 BM25，向量检索与 embedding 接口预留开关 |
| 本地 OCR | 平台内置 PaddleOCR 容器（Compose 一键启动），可切换企业自建 OCR 服务 |
| 保留期默认 | 回收站 30 天、审计日志 365 天、备份 30 天（可配置） |
| 安全要求 | 企业内部权限隔离、审计留痕、数据保留与导出；首期不强求等保/国密，预留接口 |

---

## 2. 总体架构

### 2.1 分层架构

```mermaid
flowchart TB
  subgraph Client[接入层]
    Web[Web 控制台]
    API[REST API / Webhook / SDK]
    CLI[CLI]
    IM[飞书 / 钉钉 / Slack 机器人]
  end

  subgraph Control[控制面]
    SSO[SSO / OIDC / SAML]
    AuthZ[RBAC + ABAC]
    Config[配置 / 提示词版本 / 租户策略]
    Audit[审计与合规]
  end

  subgraph App[应用与编排层]
    Gateway[API Gateway]
    Session[会话 / Agent 服务]
    Workflow[工作流与调度]
    Approval[审批中心 HITL]
  end

  subgraph Intel[智能层]
    Runtime[Agent Runtime<br/>循环 / 上下文 / 记忆 / 护栏]
    ModelGW[Model Gateway<br/>路由 / 重试 / 缓存 / 预算]
    RAG[检索与 RAG<br/>BM25 + 向量]
    Eval[评测与回归]
  end

  subgraph Conn[连接器层]
    Email[邮箱连接器<br/>Gmail / IMAP-SMTP / Provider Profile]
    Tools[工具注册表 + 沙箱]
    MCP[MCP / 外部系统]
  end

  subgraph Data[数据层]
    PG[(PostgreSQL + pgvector)]
    Redis[(Redis)]
    S3[(对象存储)]
    MQ[(任务队列 / Temporal)]
  end

  Client --> Gateway --> Session --> Runtime
  Runtime --> ModelGW
  Runtime --> Tools
  Runtime --> RAG
  Session --> Approval
  Email --> PG
  Email --> S3
  Workflow --> Email
  Workflow --> MQ
  Control --> App
  Control --> Conn
  Runtime --> Audit
```

### 2.2 关键数据流

**邮件同步流**

1. 调度器/webhook 触发同步任务。
2. Worker 获取账号租约，读取同步游标。
3. 连接器增量拉取变更 → 标准化为统一模型 → 去重/线程重建 → 入库。
4. 附件转存对象存储，异步做病毒扫描与文本/OCR 提取。
5. 更新游标，写入 outbox 事件，异步更新检索索引与触发规则。

**Agent 会话流**

1. 用户通过 Web/API 发送消息。
2. Agent Runtime 组装系统提示词、工具定义、历史上下文与检索结果。
3. Model Gateway 调用模型，支持流式返回。
4. 若产生工具调用：Schema 校验 → 权限/风险判定 → 自动执行或进入审批。
5. 工具结果写回上下文并继续循环，直到给出最终回复或触发停止条件。
6. 全链路记录会话事件、工具调用、模型用量与审计日志。

**审批发送流**

1. Agent 生成草稿或调用发送工具。
2. 策略引擎判定是否需要审批。
3. 需要审批时写入 `approval_requests` 并挂起流程。
4. 审批人批准/拒绝；批准后写入 `outbox`。
5. 发送 worker 幂等发送，失败重试，记录审计与状态。

### 2.3 部署模式

本项目定位为单一企业内部使用，首期仅提供企业内部部署：

| 模式 | 说明 |
|---|---|
| 标准内网 Docker Compose（首期） | 部署在企业内网服务器/公司云主机，内置 PostgreSQL/Redis/MinIO，可外接企业已有服务 |
| 企业内高可用/多机（后续） | 拆分数据库、对象存储与 Worker，按需扩展 |
| Kubernetes + Helm（后续） | 规模化与企业已有平台集成 |

说明：

- 不建设跨企业 SaaS 多租户平台；企业内部如有多部门，可通过部门/角色做逻辑管理。
- 员工访问企业内网/公司 VPN；外部邮箱（Gmail/IMAP/SMTP）与外部模型 API 通过受控出站访问。
- 企业管理员可配置是否允许员工使用外部/个人模型 Key（BYOK）。

### 2.4 首期客户端范围

首期必须交付：

- Web 用户端（员工使用）
- Web 企业管理后台（管理用户、邮箱、模型策略、配额、审计）
- REST API
- API 文档（OpenAPI）

首期不需要：

- 平台运营后台（单企业内部使用，暂无跨企业运营需求）
- CLI
- SDK
- 微信机器人、钉钉机器人、飞书机器人

说明：管理后台只提供本企业内部管理能力，不做跨企业租户运营；管理员默认不可查看员工邮件正文与对话，授权临时查看需审计。

---

## 3. 邮箱连接器设计

### 3.1 统一邮件模型

所有 provider 的原始数据统一转换为以下核心对象：

| 对象 | 关键字段 |
|---|---|
| `Account` | `id`、`tenant_id`、`owner_user_id`、`account_type`（personal/shared/delegated）、`provider`、`email_address`、`display_name`、`color`、`auth_type`、`credential_ref`、`scopes`、`status`、`capabilities`、`sync_enabled`、`is_primary`、`is_default_send` |
| `MailboxFolder` | `provider_folder_id`、`name`、`role`（inbox/sent/drafts/trash/spam/archive/other）、`unread_count`、`is_selectable` |
| `EmailMessage` | `provider_message_id`、`thread_id`、`rfc_message_id`、`in_reply_to`、`references`、from/to/cc/bcc、`subject`、`body_text`、`body_html`、`snippet`、`sent_at`、`received_at`、`labels`、`flags`、`has_attachments`、`raw_object_key` |
| `EmailThread` | `provider_thread_id`、`subject_norm`、`message_count`、`last_message_at` |
| `Attachment` | `provider_attachment_id`、`filename`、`mime_type`、`size_bytes`、`object_key`、`sha256`、`scan_status`、`extraction_status`、`extracted_text` |
| `SyncCursor` | `folder_id`、`cursor_type`、`cursor_value`、`uid_validity`、`last_sync_at`、`status` |
| `OutboxItem` | `account_id`、`draft_id`、`idempotency_key`、`status`、`attempts`、`next_attempt_at`、`approved_by`、`sent_at` |

统一约定：

- 正文保留 `body_text` 与 `body_html`，HTML 入库前做安全清洗。
- 时间统一存储为 UTC，展示时按用户时区转换。
- 原始报文保留在对象存储，便于审计与重放。
- 同步必须保存的最小字段集：邮件 ID、Thread ID、发件人/收件人、主题、时间、附件元数据、已读/未读状态等；不能只保存正文。
- `capabilities` 声明该账号/连接器支持的能力，上层根据能力降级。

### 3.2 连接器接口（概念定义）

```python
class EmailConnector(Protocol):
    provider: str

    def capabilities(self) -> Capabilities: ...
    def list_folders(self, account: AccountContext) -> list[Folder]: ...
    def sync(self, account: AccountContext, cursor: SyncCursor | None, limit: int) -> SyncPage: ...
    def search(self, account: AccountContext, query: SearchQuery) -> SearchPage: ...
    def get_message(self, account: AccountContext, provider_message_id: str) -> RawMessage: ...
    def get_thread(self, account: AccountContext, provider_thread_id: str) -> ThreadData: ...

    def create_draft(self, account: AccountContext, draft: DraftInput) -> DraftRef: ...
    def update_draft(self, account: AccountContext, draft_id: str, draft: DraftInput) -> DraftRef: ...
    def send(self, account: AccountContext, message: OutgoingMessage, idempotency_key: str) -> SendResult: ...

    def modify(self, account: AccountContext, op: ModifyOp) -> ModifyResult: ...
    def download_attachment(self, account: AccountContext, attachment_id: str) -> AttachmentStream: ...

    def watch(self, account: AccountContext) -> WatchResult: ...
    def handle_webhook(self, payload: bytes, headers: Mapping[str, str]) -> list[ChangeEvent]: ...
```

接口约束：

- 所有写操作必须接受幂等键或具备幂等判定。
- 所有方法统一抛出可分类异常：认证失效、限流、临时网络错误、永久错误、不支持能力。
- 连接器不直接访问数据库，由服务层负责持久化与事务。

### 3.3 Provider 实现

#### 3.3.1 Gmail API

- **认证**：OAuth2，请求 offline access 以获取 refresh token。
- **应用归属**：企业自有 Google Cloud 项目与 OAuth 应用，交付方协助创建与配置；企业员工直接完成授权，不自建额外 OAuth 应用。
- **环境隔离**：测试项目与生产项目独立创建；OAuth Client ID/Secret 由企业或授权管理员管理并服务端安全保存；回调地址使用企业自有 HTTPS 域名。
- **合规材料**：企业提供公开主页、隐私政策、服务条款；准备多个 Gmail 测试账号；Pub/Sub 使用企业自有项目统一管理；上线前完成 Google 验证与安全评估。
- **Scope 策略**：
  - 只读阶段：`gmail.readonly`
  - 需要标签/草稿/写操作：`gmail.modify`
  - 发送阶段：`gmail.send`
  - 按账号渐进授权，避免首次申请过大权限。
- **增量同步**：初次全量分页拉取 `users.messages.list`；后续使用 `users.history.list`，以 `historyId` 作为游标。
- **实时推送**：`users.watch` 绑定 Pub/Sub topic；webhook 校验推送来源；watch 到期前自动续期。
- **结构映射**：
  - Labels → 统一 folder/role
  - Threads → `EmailThread`
  - Drafts / Send → 草稿与发送接口
  - Attachments → 对象存储
- **限流与错误**：处理 429/5xx 指数退避；区分用户级与项目级配额。
- **合规注意**：`gmail.readonly`、`gmail.modify`、`gmail.send` 属于受限 scope，企业生产环境使用仍建议提前准备 Google OAuth 验证与安全评估。

#### 3.3.2 IMAP / SMTP 通用连接器

面向阿里、腾讯、网易、飞书等国内企业邮箱，首发采用 **IMAP/SMTP + Provider Profile**。

- **认证**：
  - 支持 XOAUTH2（provider 支持时优先）
  - 支持授权码/应用专用密码（加密存储，不落明文）
  - 凭证通过 KMS/Vault 信封加密，仅运行时解密
- **连接参数**：主机、端口、TLS 模式、认证方式、特殊文件夹、编码偏好、限流参数统一放在 Provider Profile，不硬编码。
- **同步**：
  - 按文件夹维护 `UIDVALIDITY` + 最后处理 UID
  - 使用 `UID SEARCH UID {last+1}:*` 获取增量
  - 使用 `BODY.PEEK[]` 避免拉取时误标已读
  - `UIDVALIDITY` 变化时触发该文件夹全量重建
- **编码与 MIME**：
  - 处理 RFC 2047 编码标题、GBK/GB18030 等中文编码
  - MIME 解析失败时保留原始报文并标记解析异常
- **文件夹映射**：
  - 优先使用 RFC 6154 special-use 标记（`\Inbox`、`\Sent`、`\Drafts`、`\Trash`、`\Junk`、`\Archive`）
  - 否则按名称规则兜底
- **推送**：
  - 支持 IDLE 的 provider 可选长连接
  - 不支持或受限时使用定时轮询 + 抖动 + 指数退避
- **SMTP 发送**：
  - TLS + AUTH，RFC 合规头部（From/To/Cc/Bcc、Subject 编码、Message-ID、In-Reply-To/References）
  - 发送成功后通过 IMAP `APPEND` 保存到 Sent（若 provider 未自动保存）
  - 区分 4xx 可重试与 5xx 永久失败
  - 每账号发送速率限制与附件大小限制

#### 3.3.3 国内企业邮箱 Provider Profile

| Provider | 接入方式 | 认证 | 同步 | 备注 |
|---|---|---|---|---|
| 阿里企业邮箱 | 用户级 IMAP/SMTP | 授权码/应用密码 | IDLE + 轮询 | 联调时确认特殊文件夹与编码差异 |
| 腾讯企业邮 | 用户级 IMAP/SMTP | 授权码/应用密码 | IDLE + 轮询 | 控制并发与限流 |
| 网易企业邮 | 用户级 IMAP/SMTP | 授权码 | 轮询 + IDLE | 注意登录频率与风控 |
| 飞书邮箱 | 用户级 IMAP/SMTP | 授权码/应用密码 | 轮询 + IDLE | 暂不接入管理 API，后续按需评估 |

> 具体主机、端口、认证方式、是否支持 OAuth/IDLE 在联调阶段确认后写入 Profile 配置，不写死在代码中。

首期范围：国内企业邮箱仅做用户级 IMAP/SMTP 接入和邮件管理，不接入管理员级组织架构、审计导出 API；如后续客户有需求，再以独立连接器扩展。

#### 3.3.4 后续扩展

- Microsoft 365 / Outlook：Graph API + deltaLink + change notifications
- Exchange 本地部署：EWS / Graph hybrid
- JMAP：RFC 8620/8621
- 其他兼容 IMAP/SMTP 的邮箱：复用通用连接器，仅新增 Profile

### 3.4 同步机制

采用 **首次有限范围同步 + 后续增量同步**。

**同步方式**

| 邮箱类型 | 同步方式 |
|---|---|
| Gmail | Gmail Watch + Pub/Sub |
| 支持 IDLE 的企业邮箱 | IMAP IDLE |
| 不支持 IDLE 的企业邮箱 | 每 5 分钟增量轮询 |
| 暂不支持推送的邮箱 | 轮询兜底 |

> 企业内网部署若无法暴露公网 Webhook，Gmail 可降级为增量轮询或通过企业 DMZ 网关转发推送。

**默认同步范围**

- 收件箱（Inbox）
- 已发送（Sent）
- 用户主动选择的其他文件夹

**首次同步**

- 默认同步最近 90 天（租户可配置），不直接下载全部历史邮件。
- 用户需要时可按需补充历史邮件，支持断点续传、限速与暂停。
- 增量同步使用调度器 + 每账号租约（Redis 分布式锁），避免重复执行；推送类 provider 通过 webhook 触发增量任务。
- 游标管理：每个文件夹独立游标；成功一页更新一次游标，失败保留原游标重试。
- 标准化流水线：`raw → 解析 → 去重 → 线程重建 → 安全清洗 → 入库 → 异步索引/附件/规则`。
- 最小存储字段：邮件 ID、Thread ID、发件人/收件人、主题、时间、附件元数据、已读/未读状态等；不能只保存正文。
- 事件发布：使用 outbox 表 + relay 任务保证事务与事件一致性。

### 3.5 线程与去重

- 去重键：`(account_id, provider_message_id)`；辅助按 `rfc_message_id` 去重。
- 线程重建：
  1. 优先使用 provider thread id（Gmail）。
  2. 否则按 `References`、`In-Reply-To`、根 `Message-ID` 归并。
  3. 无头部信息时按规范化 subject + 参与者 + 时间窗口启发式归并。
- 线程信息用于会话摘要、引用问答与回复草稿。

### 3.6 发送与审批

- 发送统一走 `Outbox`，不直接从请求线程调用 provider。
- 默认两阶段：
  1. 生成草稿（本地或 provider 草稿）
  2. 策略判定 → 审批（可选）→ 发送
- 幂等：`idempotency_key` 唯一约束；重试前先查询发送状态。
- 审批策略（可由租户配置）：
  - 读操作：自动放行
  - 草稿、移动、打标签：自动执行并审计
  - 发送：首期一律需要用户最终确认后发送，默认关闭自动发送；后续可按租户策略放宽
  - 删除、转发：需要用户确认
  - 永久删除：强制审批，建议二次确认
  - 规则创建/启用：需要管理员审批；规则动作默认仅允许打标签、移动、生成草稿，发送/删除/转发仍需用户确认
- 发件账号自动选择与实际发送授权分开处理：系统可推荐/选择账号，但发送动作仍需完成授权与用户确认。
- 发送失败分类：可重试（网络/429/4xx 临时）与不可重试（认证/5xx 永久/地址错误）。
- 全量记录：谁生成、谁审批、何时发送、发往何处、模型与工具调用链路。

### 3.7 附件处理

- 同步时仅存元数据与对象存储引用，不阻塞主流程。
- 异步流水线：
  1. 下载与校验大小/哈希
  2. 病毒扫描（ClamAV）
  3. 类型识别与文本提取
  4. 图片/扫描 PDF 走本地 OCR（默认使用平台内置 PaddleOCR 容器，可切换到企业自建 OCR 服务，不使用云 OCR 作为默认）
- 支持类型：PDF、DOCX、XLSX、PPTX、TXT、HTML、常见图片；支持文件格式白名单。
- 类型检测不能只依赖扩展名，需结合 MIME 与文件头（magic number）校验。
- 默认限制：

| 限制项目 | 初始值 |
|---|---|
| 单附件大小 | 25 MB |
| 每封邮件附件数量 | 20 个 |
| 单个 OCR 文档页数 | 100 页 |
| 每企业每日 OCR 配额 | 100 页（试运行阶段，成本保护阈值） |
| 压缩包解析 | 默认关闭 |
| 支持的压缩格式 | ZIP（首期） |

- 正式上线后 OCR 配额支持管理员自定义额度。
- 压缩包安全：解压大小限制、嵌套层数限制；压缩包解析需管理员显式开启。
- 恶意文件扫描必做；超限或被拒绝的文件标记状态并审计。
- OCR 超额时提示用户/管理员，不无限处理。
- 提取文本用于检索与问答，原始附件按租户策略保留；附件原文件单独存对象存储，不直接存入 PostgreSQL。

### 3.8 错误处理与限流

统一错误类型：

- `AuthExpired`：标记账号需要重新授权，通知用户
- `RateLimited`：读取 `Retry-After`，指数退避
- `TransientError`：重试
- `PermanentError`：停止重试并记录
- `UnsupportedCapability`：上层降级
- `ParseError`：保留原文，标记异常，不影响其他邮件

限流维度：

- 租户级、账号级、provider 级、操作类型级
- 发送单独配额，避免触发邮箱服务商风控
- 同步 worker 按 provider 限制并发

### 3.9 单用户多邮箱管理

一个用户可以同时绑定、管理和使用多个邮箱账号（例如公司邮箱 + 个人 Gmail + 客户共享邮箱）。

#### 3.9.1 归属与访问模型

- `User 1:N EmailAccount`：默认每个邮箱账号归属于一个用户，独立凭证、独立同步游标、独立 provider 能力。
- 首期支持个人邮箱；默认单用户最多绑定 5 个邮箱账号，租户级可配置上限。
- `account_type` 区分 `personal` / `shared` / `delegated`：首期落地个人邮箱，共享邮箱/委派邮箱在架构、权限模型和数据模型上提前预留，后续开放。
- `MailboxAccessGrant`：共享/委派邮箱按用户或用户组授权，角色包括 `viewer`、`operator`、`sender`、`approver`、`admin`（后续启用）。
- 用户看到的“我的邮箱”= 自己拥有的账号 + 被授权的共享/委派账号。
- 每个邮箱独立授权、独立管理，支持在邮箱之间切换；设置主要邮箱（`is_primary`）与默认发件邮箱（`is_default_send`）。
- 所有邮件、线程、附件、索引、审计记录都带 `account_id`，不能只带 `user_id`。

#### 3.9.2 账号生命周期

- 添加账号：OAuth 授权（Gmail）或 IMAP/SMTP 授权码/应用密码（国内邮箱）。
- 验证：登录校验、文件夹枚举、发送权限检查、能力探测。
- 同步：首次回填 + 增量同步，每个账号独立游标和任务租约。
- 状态管理：`active`、`needs_reauth`、`disabled`、`error`、`deleting`。
- 重新授权：只影响该账号，不阻塞用户其他邮箱。
- 解绑/删除：撤销并删除 OAuth Token/授权码；按租户策略级联删除邮件缓存、附件、OCR 数据与索引；操作前二次确认并审计。

#### 3.9.3 统一收件箱与跨账号检索

- 收件箱默认提供“全部账号”聚合视图，同时支持按账号筛选与账号标识。
- 搜索默认采用混合模式：
  1. 用户未指定范围时，默认搜索用户设置的主要邮箱（`is_primary`）。
  2. 用户明确指定邮箱时，只搜索指定账号。
  3. 用户明确要求“跨账号/所有邮箱”或主动选择全部账号时，搜索其有权限访问的全部账号。
- 跨账号检索使用本地统一索引（BM25 + 向量），而不是逐个 provider 远端搜索；provider 搜索仅用于回填或兜底。
- 搜索结果必须返回来源账号；同一封邮件被多个账号收到时保留多份来源记录，不自动合并，可标记为疑似重复。
- 跨账号线程默认按账号隔离；若开启全局线程视图，需标注来源账号并避免混淆正文与附件。
- 严格执行每个账号独立的授权与权限控制；共享/委派邮箱也按账号独立鉴权。

#### 3.9.4 Agent 跨账号工具语义

- 所有邮件类工具接受可选 `account_ids` 参数；未指定时 `search_emails` 默认搜索用户的主要邮箱，只有用户明确要求跨账号/全部邮箱时才搜索全部有权限账号；输出必须标注来源账号。
- `list_email_accounts` 返回账号列表、账号类型、能力、同步状态、主要邮箱与默认发件账号。
- `get_email`、`get_thread`、`get_attachment_text` 必须同时携带 `account_id` 与消息/线程 ID，防止跨账号 ID 碰撞。
- `search_emails` 支持按账号、文件夹、发件人、时间范围过滤；支持 `scope = primary | selected | all`。
- `draft_reply` 默认使用线程所属账号；若线程来自共享/委派账号，必须遵守该账号的发送权限。
- `send_email` 必须明确 `account_id`（发件账号）；若用户未指定且存在多个可用账号，Agent 必须先询问用户，不能自行猜测。
- 跨账号任务（如“查一下所有邮箱里 Alice 发来的报价”）由 Agent 在授权范围内并行检索，并在回答中引用每个来源账号。

#### 3.9.5 发送账号选择规则

采用混合策略：

1. 回复/转发已有邮件时，默认使用原邮件所属邮箱账号，保证线程与发件身份一致。
2. 创建新邮件时，默认使用用户预先设置的主要发件账号。
3. 用户明确指定发件账号时，以用户指定为准（覆盖以上默认规则）。
4. 如果无法确定发件账号，或目标账号未授权/不可用，则调用 `ask_user` 要求用户显式选择。

其他规则：

- 发件账号自动选择与实际发送授权分开处理。
- 首期所有邮件生成后由用户确认再发送，不做自动发送，避免 Agent 误发。
- 发送前检查：账号状态、发送 scope、发件人地址、外部收件人提醒、租户发送配额与数据安全策略。

#### 3.9.6 同步、限流与故障隔离

- 每账号独立租约（Redis 分布式锁），同一账号同一时间只有一个同步任务。
- 同一用户的多个账号可并行同步，但受 provider 级、账号级和租户级并发/速率限制约束。
- 单账号认证失败、限流或解析异常不影响其他账号；状态独立展示并告警。
- OAuth token 刷新任务按账号调度；IMAP/SMTP 连接池按账号隔离。
- 用户级配额 = 各账号用量汇总；租户级配额再做总闸。

#### 3.9.7 权限与审计

- 账号级权限：读取、搜索、发送、审批、规则管理、账号管理。
- Agent 工具权限与用户对目标账号的权限取交集；无权限账号不进入检索候选集。
- 共享邮箱操作需记录实际操作者、授权来源、发件账号与审批人。
- 审计日志支持按 `user_id + account_id` 检索。

#### 3.9.8 共享邮箱与委派邮箱规划（后续）

- 首期不开放共享/委派邮箱管理界面与授权流程，但数据模型、权限模型与审计字段提前区分 `personal` / `shared` / `delegated`。
- 后续支持部门公共邮箱多人协作，以及邮箱所有者向其他用户授权读取、发送、审批等不同权限。
- 权限按“用户 + 邮箱 + 操作类型”管理；共享/委派邮箱同样纳入独立权限与审计。
- 具体接入能力取决于不同邮箱服务商的 API/协议支持情况。

---

## 4. 智能体运行时

### 4.1 会话状态机

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Planning: 用户消息
  Planning --> ToolUse: 模型返回工具调用
  Planning --> Done: 模型返回最终回复
  ToolUse --> AwaitingApproval: 需要审批
  ToolUse --> Planning: 工具执行完成
  AwaitingApproval --> ToolUse: 批准
  AwaitingApproval --> Planning: 拒绝并反馈
  Planning --> Error: 超过最大轮次/token/连续异常
  Done --> [*]
  Error --> [*]
```

- 会话事件持久化，支持进程重启后恢复。
- 停止条件：最终答复、最大轮次、token 预算、连续格式错误、用户取消。
- 流式输出通过 SSE/WebSocket 推送。

### 4.2 工具注册与协议

工具元数据：

| 字段 | 说明 |
|---|---|
| `name` / `description` | 模型可见定义 |
| `parameters` | JSON Schema |
| `risk_level` | read / write / destructive |
| `required_permission` | 所需权限点 |
| `approval_policy` | 自动 / 需审批 / 强制双人审批 |
| `timeout_ms` / `max_retries` | 执行控制 |
| `idempotent` | 是否支持幂等键 |
| `output_limit` | 返回内容上限，避免撑爆上下文 |

调用协议：

- 优先使用模型原生 function calling / tool use。
- 不支持原生调用的模型降级为文本 JSON 协议解析，并做严格 Schema 校验。
- 参数校验失败、未知工具、权限不足均返回结构化错误，不抛异常中断会话。

内置工具建议：

- 邮箱账号：`list_email_accounts`
- 邮件：`search_emails`、`get_email`、`get_thread`、`summarize_thread`、`draft_reply`、`send_email`（均支持账号范围；发送必须明确发件账号）
- 检索：`search_docs`、`read_doc`
- 附件：`get_attachment_text`
- 自动化：`create_rule`、`run_rule_preview`
- 交互：`ask_user`、`remember`、`recall`
- 执行：`run_terminal`（沙箱）、`create_task`、`extract_calendar_event`

### 4.3 上下文与记忆

- 上下文预算：按模型上下文窗口与任务配置 token 预算。
- 历史压缩：超过阈值时对早期消息做结构化摘要，保留关键事实与工具结果引用。
- 记忆分层：
  - 会话短期记忆
  - 用户长期偏好/事实
  - 租户级知识
- 记忆要求：可查看、可编辑、可删除、有 TTL、按租户隔离；写入敏感事实前遵守租户策略。

### 4.4 Model Gateway

- Provider 适配：OpenAI、DeepSeek、Anthropic；本地模型统一对接客户自建推理网关（OpenAI 兼容协议，客户提供 endpoint、认证方式、模型名与健康检查地址），平台不自建、不打包模型权重。
- Embedding / Rerank：首期不启用向量检索，仅使用 BM25；pgvector / embedding 接口预留开关，后续可接企业内部或外部 embedding 服务。
- 能力：重试、超时、流式、缓存、限流、用量统计、成本预算、内容安全。
- 路由策略：任务级模型路由 + 租户级覆盖 + 预算控制，不在业务代码中写死模型名称。
  - 邮件分类：低成本、低延迟模型
  - 邮件摘要：性价比模型
  - 邮件问答：推理能力较强的模型
  - 邮件草稿：生成质量较好的模型
  - Embedding：独立 Embedding 模型
- 统一配置示例：

```yaml
model_routing:
  priority:
    model: model_a
  summary:
    model: model_b
  email_qa:
    model: model_c
  email_draft:
    model: model_b
  embedding:
    model: embedding_a

budget:
  daily_limit: 100
  monthly_limit: 2000
  on_exceed: stop
```

- 模型来源：
  - 公司默认模型：首期使用 DeepSeek，由公司配置 API Key、额度与任务级路由，员工开箱即用。
  - 员工 BYOK：由企业管理员开启并配置提供方/模型白名单与审批策略；员工只能在允许范围内添加自己的 API Key（Claude、OpenAI/GPT、Gemini、DeepSeek 等），保存时加密，仅在本人会话/任务中使用；员工不能绕过企业白名单。
  - 本地/内部推理网关：通过 OpenAI 兼容端点接入，作为管理员可配置的备选或合规模型。
- 员工可在会话/任务中选择可用模型；默认使用公司默认模型；个人 BYOK 调用失败时可回退到公司默认模型（需管理员允许并提示用户）。
- 预算策略：
  - 软预算：达到 80% 提醒管理员。
  - 硬预算：达到 100% 停止新增付费调用。
  - 允许自动切换低成本模型，但必须同时满足：企业提前允许该模型、数据安全级别一致、模型满足当前任务要求、向用户/管理员明确提示。
  - 不能因预算超限将企业内网数据静默发送到公有云模型。
- 失败 fallback 仅限租户允许的模型；本地推理网关调用支持 TLS、鉴权、超时与健康检查。
- 提示词版本化管理，支持灰度与回滚。
- 账单账本按 `tenant_id / user_id / session_id / model / task_type / tag` 统计。

### 4.5 检索与 RAG

- 首期检索：仅使用 BM25/全文检索；pgvector 向量检索与 embedding 接口预留开关，后续启用时再增加融合与重排。
- 中文分词：评估 `pg_jieba`/`zhparser` 或应用层分词；规模化后可切换 OpenSearch + 中文分析器。
- 过滤条件：租户、账号、文件夹、发件人、时间范围、附件、标签、未读状态。
- 答案必须带引用：返回 `message_id`、主题、时间、片段与可跳转链接。
- 索引异步更新，支持失败重试与重建。

### 4.6 审批与护栏

- 审批中心统一管理：审批请求、状态、审批人、理由、超时过期。
- 风险分级与策略引擎（见 3.6）。
- 邮件内容按“不可信输入”处理：
  - 明确数据与指令边界
  - 禁止仅凭邮件正文内容触发写操作
  - 提示注入检测与可疑内容标记
  - 工具白名单与参数范围限制
- DLP：按租户策略对发往公有云模型的内容做 PII/密钥掩码或拦截。
- 输出侧：敏感信息检测、HTML 清洗、链接安全提示。

### 4.7 沙箱

- 终端/代码执行工具放在独立沙箱服务：
  - 容器隔离，可选 gVisor
  - 默认无网络或白名单网络
  - CPU/内存/磁盘/时间限制
  - 只读挂载与临时工作区
  - 命令与输出审计
- 不使用课程项目的 allowlist-only 方案作为生产安全边界。

### 4.8 模型数据发送边界与脱敏

- 默认只向模型发送完成当前任务所需的邮件片段，不发送整封邮件或无关上下文。
- 邮件附件默认不向模型发送全文；需要时才进行 OCR 与内容提取。
- 附件全文发送给模型必须由租户管理员显式开启。
- 支持 PII 脱敏，包括手机号、身份证号、邮箱地址等敏感字段；租户可配置脱敏策略。
- 租户可配置是否允许使用公有云模型；禁止公有云的租户只能使用符合其数据要求的本地模型或内部推理网关。
- 模型调用前记录数据安全策略命中情况；脱敏/拦截行为纳入审计。

### 4.9 员工自选模型（BYOK）与安全策略

**三级控制机制**

| 控制层级 | 推荐策略 |
|---|---|
| 企业管理员 | 决定允许哪些外部模型/提供方，配置 BYOK 开关、白名单、审批与安全策略 |
| 普通员工 | 只能使用企业允许的模型；在允许范围内可添加个人 API Key、设置个人默认模型或在会话中切换 |
| 任务执行 | 根据数据安全等级判断是否允许外发；高敏感任务禁止使用外部模型或需升级审批 |

- 支持员工接入个人模型：Claude（Anthropic）、OpenAI/GPT、Google Gemini、DeepSeek 及其他 OpenAI 兼容提供方。
- 提供方适配层统一处理不同 API 协议（OpenAI 兼容、Anthropic Messages、Gemini API），对上层暴露统一 `ModelGateway` 接口。
- API Key 加密存储，不能出现在普通日志中；个人凭证按用户隔离，管理员不可明文查看。
- 企业管理员可禁止所有外部模型，强制使用公司内部网关或本地模型；BYOK 白名单为租户/企业级授权，员工个人 BYOK 只能作为可选扩展。
- 员工不得绕过企业管理员设置的模型白名单。

**首次添加 BYOK 模型的授权提示**

首次添加或使用外部模型时，展示明确提示（实际界面应显示具体服务商、数据范围及隐私政策）：

> **外部模型数据使用提示**
>
> 你即将连接一个外部模型服务。
>
> 使用该模型时，平台可能会将以下数据发送至模型服务商：
>
> - 邮件正文及相关片段。
> - 用户输入的任务内容。
> - 附件 OCR 提取结果。
> - Agent 执行所需的上下文信息。
>
> 请确认该模型服务符合企业的数据安全要求。

首次授权后不需要每次普通任务都弹出确认框；以下情况需重新确认：

- 更换模型服务商。
- 更换为新的数据处理区域。
- 开启附件全文发送。
- 扩大数据授权范围。
- 企业安全策略发生变化。

**推荐配置**

```yaml
byok:
  enabled: true
  require_admin_approval: true
  first_use_confirmation: true
  every_task_confirmation: false
  model_allowlist: []
  encrypt_api_key: true
```

- 公司默认模型计入公司用量与额度；员工 BYOK 用量单独统计，不计入公司费用，仅保留调用量/时间/任务类型审计。
- 管理员可配置允许的提供方/模型清单、按部门/用户组限制 BYOK、配置哪些任务类型允许使用外部模型。
- 若管理员禁止外部模型或员工 Key 不在白名单，配置不可用并提示原因；脱敏/拦截行为纳入审计。

---

## 5. 业务功能设计

### 5.1 统一收件箱

- 跨账号聚合，按账号/文件夹/标签/未读/重要/待处理筛选。
- 会话线程视图、附件列表、AI 标签与摘要。
- 行内操作：标记、移动、归档、草稿、审批发送。
- 搜索：结构化筛选 + 自然语言检索。

### 5.2 AI 分诊、摘要、搜索问答

- **分诊**：`urgent / normal / ignore` + 理由 + 置信度；支持租户自定义规则与反馈学习。
- **每日摘要**：按账号/租户/时间生成；突出重要邮件、待办与截止时间。
- **线程摘要**：参与者、结论、未决问题、下一步动作。
- **搜索问答**：跨邮件检索，引用原始邮件；无依据时明确说明，不编造。
- **评测指标**：分诊准确率、摘要覆盖率、问答引用正确率、幻觉率。

### 5.3 草稿与发送

- 基于线程上下文生成回复草稿，支持语气/长度/模板。
- 草稿可编辑；首期必须由用户确认后提交发送，确认后进入 Outbox 发送。
- 支持回复、全部回复、转发、新邮件；发件账号遵循 3.9.5 混合策略。
- 发送前检查：收件人、附件、敏感信息、外部域名提醒、账号发送权限与配额。

### 5.4 规则引擎与工作流

- 规则结构：`trigger + conditions + actions`。
- 触发源：邮件到达、同步事件、定时任务、手动执行、Agent 调用。
- 条件：发件人/域名、主题、正文关键词、标签、附件、AI 分类与置信度。
- 动作：打标签、移动文件夹、生成草稿、通知、转发、创建任务、调用 webhook。
- 安全：dry-run 预览、版本管理、启用/停用、循环触发保护、每次执行审计。
- 权限：规则创建/启用需管理员审批；规则动作默认仅允许打标签、移动、生成草稿；发送/删除/转发仍需用户确认。
- 首期仅提供基础规则（打标签、移动、生成草稿、通知）；复杂多步工作流由轻量任务队列执行，Temporal 作为后续可选。

### 5.5 附件解析与 OCR

- 异步处理，结果写入 `attachments.extracted_text` 并进入检索索引。
- OCR 默认使用平台内置 PaddleOCR 容器（Docker Compose 一键启动），支持中英文；可切换到企业自建 OCR 服务；不使用云 OCR 作为默认。
- 按企业配置 OCR 服务地址、开关与并发限制。
- 解析结果用于摘要、问答、规则条件与导出。

### 5.6 日历、待办、会议提取

- 从邮件正文/附件中提取：
  - 待办事项与负责人
  - 截止时间/提醒时间
  - 会议时间、地点、参会人、会议链接
- 生成候选结果，低置信度需用户确认。
- 首期仅提供提取、列表展示、用户确认与 iCal 导出，不做日历双向写入；后续接入 Google Calendar、飞书日历、Outlook Calendar。

### 5.7 多语言与国际化

**三层语言配置**

| 层级 | 推荐默认值 | 优先级 |
|---|---|---|
| 平台 UI | `zh-CN` | 基础默认值 |
| 企业语言 | `zh-CN` | 企业级默认值 |
| 用户语言 | 跟随用户设置 | 覆盖企业默认值 |

规则：

1. UI 默认简体中文。
2. 支持英文切换。
3. 企业可以设置默认模型输出语言。
4. 用户可以设置自己的输出语言。
5. 用户明确指定语言时，优先执行用户指令。
6. 邮件回复默认跟随原邮件线程语言。
7. 模型输出语言优先级：用户明确指定 > 用户个人偏好 > 邮件线程语言（草稿/回复默认） > 企业默认输出语言 > 平台 UI 默认。

- 示例：

| 场景 | 推荐语言 |
|---|---|
| 中文用户总结英文邮件 | 中文 |
| 英文用户总结中文邮件 | 英文 |
| 用户要求翻译成日文 | 日文 |
| 用户要求回复英文邮件 | 默认英文 |
| 用户明确要求中文回复英文邮件 | 中文 |

- 界面语言与模型输出语言分开配置，示例：

```yaml
language:
  platform_ui_default: zh-CN
  enterprise_default: zh-CN
  supported_ui:
    - zh-CN
    - en-US
  output_mode: user_preference
  preserve_email_language: true
```

- `preserve_email_language` 主要用于邮件草稿和回复，不强制摘要必须使用原文语言。
- 邮件内容国际化处理：
  - 正确解析与展示多语言编码（UTF-8、GBK/GB18030、RFC 2047 编码头）。
  - 对邮件语言做检测，摘要/抽取/问答提示词按语言适配或明确指定语言输出。
  - 时间、时区、日期格式、姓名顺序按用户区域设置展示。
  - 附件 OCR 与文本抽取支持中英文混合内容。
- API 返回结构化错误码，前端按语言展示；日志与审计保持统一格式。

---

## 6. 企业内部部署与权限设计

### 6.1 企业内部隔离与分组

- 首期面向单一企业，核心隔离边界为“用户/部门”与“邮箱账号”。
- 所有邮件、线程、附件、索引、审计记录都带 `account_id` 与 `user_id`。
- 用户只能访问自己绑定的邮箱；管理员按角色与授权访问管理数据，默认不可查看员工邮件正文与对话。
- 按部门/用户组做配额、模型策略与功能开关；不建设跨企业多租户 SaaS 隔离。
- 对象存储按 `enterprise/{enterprise_id}/...` 前缀隔离；数据库查询层强制企业/用户过滤（保留字段以便未来扩展）。
- 企业数据加密密钥（首期单企业）支持轮换。

### 6.2 认证与授权

- 首期采用管理员创建/邀请制 + 本地账号；预留企业统一 SSO（OIDC/SAML，可接 Keycloak/企业 IdP）。
- 角色初始集合：`admin`、`operator`、`analyst`、`viewer`、`compliance_officer`、`legal_officer`、`system_admin`；企业管理员负责发起保全申请，合规负责人审批保全，法务负责人审批解除，系统管理员负责技术执行且默认不拥有业务内容访问权。
- 权限点覆盖：用户管理、邮箱账号管理、邮件读取、发送审批、规则管理、审计查看、模型策略配置。
- ABAC 维度：部门/用户组、邮箱账号、文件夹范围、操作风险等级。
- 管理员数据访问边界：默认不可查看员工邮件正文与对话记录；仅可查看审计与用量；经授权可临时查看（break-glass），全过程审计。
- API 访问：个人访问令牌 / 服务账号，支持 scope 与过期时间。

### 6.3 配额、限流与用量统计

**计量方式**

| 资源 | 计量单位 |
|---|---|
| LLM 输入 | Input Tokens |
| LLM 输出 | Output Tokens |
| 模型缓存输入 | Cached Input Tokens（单独记录） |
| 工具调用 | 次数 |
| OCR | 页数 |
| Embedding | Token 数或文本处理量 |
| 文件存储 | GB·天或 GB·月 |
| 邮箱同步 | 邮箱数量及同步量 |

- 工具调用次数与模型 Token 是两种不同成本，分开统计。
- 每条用量记录包含：`enterprise_id`/`tenant_id`、`user_id`、`task_type`、`model_name`、`model_source`（company/byok）、`input_tokens`、`output_tokens`、`cached_input_tokens`、`tool_calls`、`ocr_pages`、`embedding_tokens`、`storage_gb_days`、`mailbox_sync_count`、`created_at`。
- 配额：单用户邮箱账号数（默认 5，管理员可配）、公司默认模型月度/每日 token 配额、并发会话数、OCR 页数、发送配额。
- 试运行初始配额（后续按模型价格与使用数据调整）：

| 层级 | 月度输入 Token | 月度输出 Token |
|---|---|---|
| 用户级 | 1,000,000 | 200,000 |
| 企业级 | 50,000,000 | 10,000,000 |

用户级配额避免个别员工消耗过多资源，企业级配额避免整体超预算。
- 限流：企业级 + 账号级 + provider 级，防止影响内部其他用户。
- 额度策略（针对公司默认模型）：软额度达到 80% 提醒管理员；硬额度达到 100% 停止新增付费调用或按允许策略切低成本模型；不得静默切到外部模型。
- 员工 BYOK 用量单独统计，不计入公司默认模型额度/费用；仅记录用量与审计。
- 不做套餐、在线支付、账单结算；管理后台提供内部用量与成本报表。

### 6.4 企业策略与数据驻留

- 企业配置：
  - `model_policy`：公司默认模型、允许的 BYOK 提供方、是否允许外部模型
  - `retention_policy`：各类数据保留期（默认策略见 9.6，管理员可配置）
  - `language_policy`：界面语言、默认输出语言
  - `audit_export`：审计导出目标
  - `feature_flags`：功能开关（OCR、规则、日历提取等）
- 首期部署在企业内部（内网/公司云），邮件正文与附件默认存储在企业自有数据库/对象存储。
- 使用外部模型（公司 API 或员工 BYOK）时按管理员策略执行数据脱敏与最小片段发送；管理员可禁止外部模型。
- 后续如需多环境/多实例，可按企业实例进行部署拆分。

### 6.5 管理员后台与员工端权限边界

- 员工端：只能访问和管理自己的邮箱账号、个人模型配置、个人会话与个人记忆。
- 管理后台：管理本企业用户、部门、邮箱接入策略、模型策略、配额、审计与保留策略；默认不可查看员工邮件正文与对话内容，授权临时查看需审计。
- 不建设独立平台运营后台；企业 IT/安全管理员承担管理职责。
- 管理操作与员工操作分别审计，权限模型分离。

---

## 7. 数据模型

### 7.1 核心表

| 表 | 说明 |
|---|---|
| `enterprises` / `tenants` | 企业实例（单企业内部部署通常仅一条）、部门与策略 |
| `departments` | 企业内部部门/用户组 |
| `enterprise_settings` / `tenant_settings` | 模型策略、保留策略、语言配置、功能开关 |
| `model_routes` | 企业默认任务级模型路由 |
| `model_providers` | 支持的模型提供方与能力配置 |
| `model_credentials` | 企业默认模型 Key / 员工 BYOK 凭证引用（加密，不存明文，按用户隔离） |
| `quotas` | 企业/用户默认模型额度与 OCR 等配额 |
| `retention_policies` | 租户级各类数据保留周期、清理策略与备份过期策略 |
| `deletion_jobs` | 用户/管理员删除任务、级联清理状态与重试记录 |
| `legal_holds` | 法律保全记录：保全对象、范围、审批人、开始时间、解除条件、依据、状态 |
| `users` | 用户、SSO 标识、状态 |
| `roles` / `user_roles` / `permissions` / `role_permissions` | RBAC |
| `email_accounts` | 邮箱账号、归属用户、账号类型（personal/shared/delegated）、provider、认证引用、scope、能力、状态、主要邮箱、默认发件标记 |
| `mailbox_access_grants` | 共享/委派邮箱授权：账号、用户/组、角色、有效期（后续启用） |
| `user_account_settings` | 用户级账号展示名称、颜色、排序、主要邮箱、默认发件账号 |
| `mailbox_folders` | 文件夹与角色映射 |
| `email_threads` | 线程聚合 |
| `email_messages` | 标准化邮件 |
| `attachments` | 附件元数据、对象存储键、扫描/解析状态 |
| `sync_cursors` | 每文件夹同步游标 |
| `sync_jobs` | 同步任务状态与租约 |
| `webhook_events` | 推送事件去重与处理状态 |
| `outbox` | 发送队列与幂等状态 |
| `approval_requests` | 审批请求与决策 |
| `agent_sessions` / `agent_messages` | 会话与消息事件 |
| `tool_calls` | 工具调用记录、耗时、结果状态 |
| `automation_rules` / `rule_runs` | 规则与执行记录 |
| `extracted_tasks` / `extracted_events` | 待办与日历候选 |
| `audit_logs` | 不可变审计日志 |
| `usage_ledger` | 用量与成本账本：tokens、cached tokens、tool_calls、ocr_pages、embedding、storage、sync 等 |
| `eval_runs` / `eval_cases` | 评测记录 |
| `credentials` | 凭证密文引用与密钥元数据（不存明文） |

### 7.2 关键约束与索引

- 唯一约束：
  - `email_accounts(tenant_id, provider, email_address)`
  - `mailbox_access_grants(account_id, user_id)`
  - `email_messages(account_id, provider_message_id)`
  - `outbox(idempotency_key)`
  - `sync_cursors(account_id, folder_id)`
  - `webhook_events(provider, provider_event_id)`
- 主要索引：
  - `email_messages(tenant_id, account_id, sent_at desc)`
  - `email_messages(tenant_id, thread_id)`
  - `email_messages(tenant_id, rfc_message_id)`
  - 全文/向量索引按租户与账号过滤
- 审计日志只追加，不允许普通业务角色修改或删除。

### 7.3 Outbox 与事件

- 业务事务内同时写业务表与 `outbox`。
- Relay 任务异步发布事件到队列（或 Temporal signal）。
- 保证邮件入库、索引更新、规则触发、通知之间的最终一致性。

---

## 8. API 设计

### 8.1 通用约定

- 前缀：`/v1`
- 认证：Bearer Token（OAuth2 / OIDC / PAT）
- 租户：由 token 或子域确定，请求体不得跨租户操作
- 幂等：写操作支持 `Idempotency-Key`
- 分页：游标分页 `cursor` + `limit`
- 错误：统一错误码结构 `{code, message, request_id, details}`
- 追踪：响应头返回 `X-Request-Id` / `traceparent`
- API 文档：自动生成 OpenAPI 规范并随版本发布

### 8.2 主要端点

| 领域 | 端点示例 |
|---|---|
| 身份 | `GET /v1/me`、SSO 登录/回调 |
| 企业设置 | `GET/PATCH /v1/settings`、`GET/PATCH /v1/model-routes`、`GET/PATCH /v1/language`、`GET/PATCH /v1/quotas` |
| 模型与 BYOK | `GET /v1/models`、`GET/POST/DELETE /v1/me/model-credentials`、`PATCH /v1/me/model-preferences`、`GET/PATCH /admin/v1/model-policy` |
| 邮箱账号 | `GET/POST /v1/email/accounts`、`PATCH /v1/email/accounts/{id}`（标签/颜色/主要邮箱/默认发件）、`POST /v1/email/accounts/{id}/oauth/start`、`POST .../sync`、`POST .../grants`（后续）、`DELETE` |
| 文件夹/邮件 | `GET /v1/email/folders?account_ids=`、`GET /v1/email/messages?account_ids=`、`GET /v1/email/threads/{id}` |
| 搜索 | `POST /v1/email/search`（`scope=primary|selected|all`，支持 `account_ids`）、`POST /v1/email/ask` |
| 数据保留/删除 | `GET/PATCH /v1/retention`、`POST /v1/data/delete-requests`、管理员批量删除接口 |
| 草稿/发送 | `POST /v1/email/drafts`、`POST /v1/email/drafts/{id}/submit` |
| 审批 | `GET /v1/approvals`、`POST /v1/approvals/{id}/decision` |
| 规则 | `GET/POST /v1/rules`、`POST /v1/rules/{id}/preview` |
| Agent | `POST /v1/agent/sessions`、`POST /v1/agent/sessions/{id}/messages`（SSE 流式） |
| 附件 | `GET /v1/attachments/{id}/download`、`GET /v1/attachments/{id}/text` |
| 用量统计 | `GET /v1/usage`、`GET /v1/usage/report` |
| 审计 | `GET /v1/audit/logs` |
| 管理后台 | `/admin/v1/users`、`/admin/v1/departments`、`/admin/v1/audit-logs`（本企业管理权限域） |

### 8.3 Webhook

- `POST /webhooks/gmail`：Gmail Pub/Sub 推送
- `POST /webhooks/feishu`：飞书事件订阅（如启用）
- 其他 provider 推送端点按需增加
- 统一要求验签、去重、异步处理、失败重试
- 内部事件通过 outbox 发布：`email.synced`、`email.received`、`approval.requested`、`approval.decided`、`outbox.sent`、`rule.triggered`

---

## 9. 安全与合规

### 9.1 身份、认证与会话安全

- 全链路租户上下文校验，跨租户访问直接拒绝并审计。
- 最小权限：按角色和资源授权；工具权限与用户权限取交集。
- 服务间通信使用 mTLS 或签名令牌。

**初始化管理员安全（首期）**

1. 首次安装自动生成唯一管理员账号。
2. 生成高强度随机一次性密码。
3. 仅在安装终端输出一次，不写入普通日志。
4. 首次登录必须修改密码。
5. 管理员必须绑定 MFA。
6. 初始密码设置短有效期（默认 24 小时）。
7. 如果密码过期，必须通过安全的本地重置流程重新初始化。
8. 安装完成后，禁止继续使用默认初始化凭证。
9. MFA 优先支持 TOTP（Google Authenticator、Microsoft Authenticator），后续再考虑企业 SSO。

**身份认证策略**

| 项目 | 策略 |
|---|---|
| 企业管理员 MFA | 强制开启，优先 TOTP（Google Authenticator / Microsoft Authenticator） |
| 普通用户 MFA | 支持开启，企业可强制 |
| 密码策略 | 最低 12 位，支持密码强度检查 |
| 登录失败 | 限流、临时锁定及风险检测 |
| SSO | 后续支持企业 SAML/OIDC；企业使用统一 IdP 时优先接企业 IdP |

**会话管理**

| 项目 | 初始配置 |
|---|---|
| 普通用户空闲超时 | 60 分钟 |
| 管理员空闲超时 | 30 分钟 |
| 会话最长时间 | 12 小时 |
| Token | 短期访问 Token + 可撤销刷新 Token |
| 退出登录 | 撤销当前会话 |

**IP 白名单**

- 普通员工用户：默认不强制。
- 企业管理员：支持配置。
- 企业内网部署：通过企业防火墙和内网访问策略控制。
- 高安全要求：支持强制 IP 白名单；不对所有用户做强制要求，避免影响移动办公与动态 IP。

**国密算法**

- 企业内部版首期不强制实现国密 SM2/SM3/SM4。
- 企业有明确信创、国密或采购要求时提供适配。
- 企业内部部署预留密码算法与密钥管理接口。

### 9.2 凭证与加密

- OAuth token / 授权码使用 KMS/Vault 信封加密存储。
- KMS 方案：
  - 企业内部部署优先接企业自有 KMS/Vault；无企业 KMS 时使用本地主密钥管理方案。
  - 采用信封加密（Envelope Encryption），支持密钥轮换和访问审计。
- 数据库、对象存储、备份启用静态加密。
- 传输层强制 TLS。
- 密钥定期轮换；凭证访问记录审计。
- 日志与错误信息中禁止出现 token、密码、完整邮件正文。

### 9.3 邮件安全与提示注入

- 邮件正文、主题、附件文本一律按不可信数据处理。
- 系统提示词明确区分“用户指令”与“邮件内容”。
- 高风险工具调用不因邮件内容自动触发。
- 入库 HTML 清洗，移除脚本与危险协议。
- 附件隔离存储、病毒扫描、大小与页数限制。
- 提供提示注入测试集，纳入回归评测。

### 9.4 审计与保留

- 记录：登录、授权变更、账号绑定/解绑、同步、邮件读取、搜索、规则变更、草稿、审批、发送、工具调用、模型调用、配置变更。
- 审计字段：租户、操作者、动作、资源、时间、来源 IP、结果、关联会话/请求 ID。
- 审计日志单独管理保留策略，不与 Agent 运行日志共用 90 天策略；默认保留期按合规要求配置。
- 管理员默认不可查看员工邮件正文与对话记录；经授权临时查看需记录操作者、授权来源、时间与范围。
- 支持审计导出到 SIEM/S3，保留策略按租户配置。
- 支持用户数据导出与删除流程（见 9.6）。

### 9.5 沙箱与执行安全

- 终端/代码执行使用独立容器化沙箱服务。
- 默认无外网、资源上限、超时强杀、只读挂载。
- 所有执行记录审计，敏感命令可按策略拦截。

### 9.6 数据保留、删除与备份过期

默认保留策略（租户级可配置）：

| 数据类型 | 默认保留期 | 说明 |
|---|---|---|
| 临时上传文件、OCR 结果、向量索引 | 30 天 | 到期自动清理 |
| 对话记录 | 180 天 | `agent_sessions` / `agent_messages` |
| Agent 运行日志 | 90 天 | 运行态日志、调试日志 |
| 审计日志 | 365 天 | 独立管理，不纳入 90 天运行日志策略；按合规要求可配置 |
| 回收站 | 30 天 | 普通删除进入回收站，可配置；永久删除立即执行 |
| 邮件缓存 | 30 天 | 仅本地缓存副本，不影响用户原邮箱中的邮件 |
| 邮件元数据与摘要 | 180 天 | 正文/附件/向量索引 30 天清理后仍可查看历史记录与摘要（管理员可配） |
| OAuth Token | 连接有效期间 | 用户断开连接后撤销并删除 |

删除机制：

- 普通用户删除：进入回收站，默认 30 天（可配置）；不强制所有删除都等待固定 7 天。
- 用户执行永久删除：立即进入删除流程，不等待回收站过期。
- 管理员批量删除：需要二次确认。
- 法律保全或企业合规保留：单独管理；处于法律保全/合规保留的数据不得被删除，解除后按策略处理。
- 删除必须级联清理关联数据：原始文件、解析文本、OCR 数据、向量数据库、缓存、附件及相关副本与派生记录。
- 使用删除任务（`deletion_jobs`）+ 重试 + 审计，失败可追踪、可重跑。
- 租户级 `retention_policy` 可覆盖默认值；到期清理任务定期执行并记录审计。
- 备份数据按明确的备份过期机制完成最终清理；删除数据带墓碑标记，备份恢复时不得重新引入已删除数据。
- 保留期限可按企业客户数据安全与合规要求调整。
- 默认值（已确认，可配置/按合规调整）：回收站 30 天；审计日志 365 天；备份保留 30 天。

### 9.7 法律保全（首期预留）

首期不实现完整的法律保全管理系统，但必须预留保全状态与删除拦截机制。

**角色职责**

| 角色 | 职责 |
|---|---|
| 企业管理员（admin） | 发起保全申请 |
| 合规负责人（compliance_officer） | 审批保全申请 |
| 法务负责人（legal_officer） | 审批解除保全 |
| 系统管理员（system_admin） | 负责技术执行，不默认拥有业务内容访问权 |

**流程**

```mermaid
flowchart TD
  A[管理员发起保全申请] --> B[合规负责人审批]
  B --> C[数据标记为 Legal Hold]
  C --> D[自动删除任务检查保全状态]
  D -->|已保全| E[禁止删除]
  D -->|未保全| F[正常删除]
  C --> G[解除保全审批]
  G --> H[恢复正常数据保留策略]
```

- 法律保全不能简单理解为永久保存所有数据；每条保全记录必须明确：保全对象、范围、审批人、开始时间、解除条件、保全依据。
- 保全期间自动删除任务必须检查 `legal_holds` 状态并拦截删除；解除后恢复按原 `retention_policy` 处理。
- 保全申请、审批、解除与执行全部纳入审计。

---

## 10. 可观测性、SLO 与评测

### 10.1 可观测性

- Trace：API → Agent → Model → Tool → Connector → DB 全链路 `trace_id` 串联。
- Metrics：请求量、延迟、错误率、同步延迟、积压量、审批耗时、模型 token/成本、租户配额使用。
- Logs：结构化 JSON 日志，自动脱敏。
- Dashboard：平台总览、租户视图、同步监控、成本监控、异常告警。
- 告警：OAuth 失效、同步连续失败、发送失败率、预算超限、队列积压。

### 10.2 初始 SLO（草案）

| 指标 | 目标 |
|---|---|
| 普通页面 API p95 | < 500 ms |
| 邮件搜索（本地索引）p95 | < 2 s |
| Agent 简单问答 | 单独统计端到端耗时（受模型影响） |
| 文件 OCR | 按文件页数统计耗时 |
| Gmail 推送同步 | 正常时几秒至几十秒内收到变更并开始处理 |
| IMAP IDLE / 轮询邮箱 | 按服务商能力设定目标；5 分钟轮询不承诺所有邮件都在 5 分钟内完成同步 |
| 企业内部部署可用性 | 99.9% |
| 审计日志完整性 | 100% 可追溯 |

### 10.3 评测体系

- 数据集：
  - 分诊金标集
  - 摘要质量集
  - 邮件问答集（含引用正确性）
  - 草稿质量集
  - 附件信息抽取集
  - 提示注入对抗集
  - 企业内部权限与隔离测试集
- 方法：程序化断言 + LLM-as-Judge + 人工抽检。
- 接入 CI：每次提示词/模型/工具变更跑回归，记录与基线差异。
- 将现有 `cs329z_hw1/simulation/` 的模拟对话与裁判思路迁移为 `harness-evals`。

### 10.4 首期容量目标（已确认）

首期试点容量目标如下（后续可扩展，不作为对客户的 SLA 承诺）：

| 指标 | 初始设计目标 |
|---|---|
| 企业数 | 1 家（单企业内部使用） |
| 员工用户数 | 50 人（试点，可扩展） |
| 每用户平均绑定邮箱 | 3 个 |
| 最大邮箱绑定数 | 150 个（可扩展） |
| 每邮箱日均邮件量（假设） | 30 封 |
| 日邮件处理量 | 约 4,500 封 |
| Agent 同时活跃会话 | 10 个 |
| 企业每日 OCR | 100 页（试运行） |

**存储增长拆分统计**

- 邮件元数据
- 邮件正文
- 附件原文件（单独存对象存储，不直接进 PostgreSQL）
- OCR 文本
- 向量索引
- 对话记录
- 日志与备份

**同步延迟说明**

- Gmail 推送正常时目标几秒至几十秒内接收变更并开始处理。
- IMAP IDLE/轮询邮箱按服务商能力设定目标。
- 轮询间隔为 5 分钟时，不能承诺所有邮件都在 5 分钟内完成同步。

**API 与任务响应**

- 普通页面 API：P95 < 500 ms。
- 邮件搜索（本地索引）：P95 < 2 s。
- Agent 简单问答：单独统计端到端耗时。
- 文件 OCR：按文件页数统计耗时。

---

## 11. 技术栈与部署

### 11.1 技术栈

| 类别 | 选型 |
|---|---|
| 语言/框架 | Python 3.12、FastAPI、Pydantic v2、SQLAlchemy 2、Alembic |
| 数据库 | PostgreSQL 16（pgvector 预留，首期检索仅 BM25） |
| 缓存/锁/限流 | Redis 7 |
| 任务编排 | 首期 Redis + Celery/Arq 轻量队列；后续可接 Temporal |
| 对象存储 | S3 / MinIO |
| 前端 | Next.js App Router、TypeScript、TanStack Query、shadcn/ui、i18n（中/英） |
| 身份 | 首期内置本地账号/邀请制；预留企业 OIDC/SAML SSO（Keycloak/企业 IdP） |
| 密钥 | Vault / 云 KMS |
| OCR | 平台内置 PaddleOCR 容器（Docker Compose 一键启动），可切换企业自建 OCR 服务 |
| PDF/Office | PyMuPDF / pdfplumber / python-docx / openpyxl |
| 病毒扫描 | ClamAV |
| 沙箱 | 容器化沙箱服务，可选 gVisor |
| 可观测 | OpenTelemetry、Prometheus、Grafana、Loki |
| 部署 | Docker Compose（开发 + 首期 Linux 企业内网部署）、Kubernetes + Helm（后续规模化） |

### 11.2 部署模式

本项目为单一企业内部使用，首期部署方式收敛为：

| 模式 | 适用场景 | 说明 |
|---|---|---|
| 标准内网 Docker Compose（首期） | 企业内部服务器 / 公司私有云 | 单机部署全部组件；内置 PostgreSQL/Redis/MinIO，可外接企业已有服务 |
| 企业内多机/高可用（后续） | 员工/邮箱规模增长 | 拆分数据库、对象存储、Worker；按需扩容 |
| Kubernetes + Helm（后续） | 企业已有 K8s 平台 | 规模化与统一运维 |

部署约定：

- 员工通过企业内网/VPN 访问 Web 端与 API。
- 外部邮箱（Gmail / IMAP / SMTP）与外部模型 API 通过受控出站访问。
- 管理员可配置是否允许外部模型；禁止时仅走企业内网/本地模型网关。
- 不建设跨企业 SaaS 多租户平台与区域 Cell。
- 首期数据库/缓存/对象存储使用免费/开源版本（PostgreSQL、Redis、MinIO），不做商业版采购。
- 首期开发与联调使用用户本地主机与网络；如本机为 Windows，可通过 Docker Desktop / WSL2 运行 Docker Compose；正式部署仍使用 Linux x86_64 服务器。

### 11.3 生产部署拓扑（企业内网）

```mermaid
flowchart TB
  Users((内网用户 / VPN)) --> Edge[企业反向代理 / LB / TLS]
  Edge --> Ingress[Ingress]
  Ingress --> Web[Web / Next.js]
  Ingress --> API[API / FastAPI]
  Ingress --> Hook[Webhook Service]

  API --> DB[(PostgreSQL HA + pgvector)]
  API --> Redis[(Redis HA)]
  API --> S3[(S3 / MinIO)]
  API --> Queue[任务队列 / 可选 Temporal]

  Queue --> SyncW[sync-worker]
  Queue --> SendW[send-worker]
  Queue --> AttachW[attachment-worker]
  Queue --> AgentW[agent-worker]
  Queue --> RuleW[rule-worker]

  SyncW --> DB
  SyncW --> S3
  SyncW --> Providers[Gmail / IMAP-SMTP]
  SendW --> Providers
  AgentW --> LLM[Model Gateway / 本地模型]
  AttachW --> OCR[OCR / ClamAV]

  API --> OTel[OTel Collector]
  SyncW --> OTel
  SendW --> OTel
  AgentW --> OTel
  OTel --> Obs[Prometheus / Grafana / Loki]
```

部署原则：

- 无状态服务（API、Web、Worker）可水平扩容，状态集中在 PostgreSQL、Redis、对象存储与任务队列。
- 同步、发送、附件、Agent、规则、评测拆分为独立 Worker，按队列深度独立扩缩容。
- 所有外部回调统一走 Webhook 服务，验签、去重后入队，不直接执行业务逻辑。
- Edge 层提供 TLS、反向代理/限流与基础防护；内部服务默认不暴露公网。
- 若企业内网无法暴露公网 Webhook，Gmail 推送可降级为定时轮询或通过企业 DMZ 网关转发。

### 11.4 部署区域与数据驻留

- 项目部署在企业自有环境（内网服务器 / 公司私有云）；不建设跨区域 SaaS Cell。
- 邮件数据、附件、向量索引、对话与审计默认存放在企业自有 PostgreSQL / 对象存储。
- 访问外部邮箱服务（Gmail/IMAP/SMTP）与外部模型 API 时，按管理员数据策略执行最小片段、脱敏与审计。
- 管理员可禁止外部模型，仅使用企业内网/本地推理网关（OpenAI 兼容接口）。
- 后续若需多环境（测试/生产/灾备），按环境独立部署数据库与对象存储。

### 11.5 网络与安全边界

- 员工入口：企业内网/VPN 访问 Web 与 API；如企业需要，可在 DMZ 提供受控的反向代理/WAF。
- Webhook 入口：Gmail 推送需要公网可达回调；无法暴露时降级为轮询或通过企业 DMZ 网关转发。
- 数据库、Redis、对象存储、Temporal/队列位于企业内网私有子网，禁止公网访问。
- Worker 无公网入站；出站按白名单放行 Gmail API、企业邮箱 IMAP/SMTP、模型 API、OCR 与对象存储。
- 管理员可完全禁止外部模型 API 与外部 OCR；仅允许企业内网服务。
- 服务间建议启用 mTLS 或签名令牌；密钥通过 Vault/KMS 或本地密钥管理注入。

### 11.6 数据层高可用与灾备

- PostgreSQL：主从高可用、自动故障切换、PITR 时间点恢复；大表按租户/时间分区。
- Redis：主从 + Sentinel 或托管高可用，仅存缓存、锁、限流与短期状态。
- 对象存储：版本控制、跨可用区冗余；附件与原始报文设置生命周期策略。
- 任务队列/可选 Temporal：持久化存储高可用；队列积压告警与死信处理。
- 备份策略：数据库每日全量 + 连续 WAL，对象存储版本化；定期恢复演练。
- 备份过期清理：按租户/数据类别保留策略自动过期；删除数据带有墓碑标记，恢复后继续执行删除任务，避免数据复活。
- 初始目标建议：RPO ≤ 15 分钟，RTO ≤ 1 小时（按套餐可提升）。

### 11.7 扩缩容与容量规划

- sync-worker 按队列深度与账号数量扩容；每账号使用分布式租约，避免重复同步。
- 同一用户的多个邮箱账号独立任务、并行同步，但受 provider/账号/租户三级限流。
- agent-worker 按活跃会话数扩容；Model Gateway 做独立限流与队列。
- API 无状态水平扩容；读多写少场景可增加只读副本。
- 大邮箱首次回填使用低优先级队列与限速，避免影响增量同步。
- 初期参考规格（需压测校准）：单机 Docker Compose 部署，API/Worker 各 1–2 实例，PostgreSQL 4C8G 起、Redis 1–2C2G 起；按员工数、邮箱数、日邮件量和模型并发逐步扩容。

### 11.8 配置、迁移与发布

- 配置分层：环境变量/ConfigMap（基础设施）+ 数据库 `tenant_settings`（租户策略）。
- 密钥只通过 Secret/Vault/KMS 注入，禁止写入镜像与代码仓库。
- 数据库迁移使用 Alembic，发布前执行兼容式迁移（expand/contract）。
- 发布策略：滚动更新或蓝绿发布；功能开关支持按租户灰度。
- 回滚：镜像版本回滚 + 向后兼容迁移；关键变更保留操作手册。

### 11.9 CI/CD

- 代码质量：ruff、mypy/pyright、格式检查
- 测试：单测、集成测试、契约测试、隔离测试
- 安全：依赖扫描、镜像扫描、SBOM、密钥扫描
- 迁移：Alembic 自动检查
- 部署：镜像构建 → Helm lint → 分环境发布 → 灰度/回滚
- 企业内网部署交付：首期构建 Docker Compose 安装包（含离线镜像、配置模板、安装/升级/备份脚本）；K8s 阶段补充 Helm Chart 与回滚脚本

### 11.10 首期 Linux Docker 部署方案

采用 **Docker Compose + 内置基础服务 + 可选外接企业服务**。

**目标环境**

- x86_64 架构标准 Linux 服务器（建议 Ubuntu 22.04+ / Debian 12+ / Rocky Linux 9+）；首期不支持 ARM/信创，后续规划。
- Docker Engine + Docker Compose v2。
- 单机部署可运行全部组件；后续支持拆分数据库/对象存储到独立主机。

**部署组件与选项**

| 项目 | 推荐方案 |
|---|---|
| 部署方式 | Docker Compose |
| 依赖版本 | 免费/开源版本：PostgreSQL、Redis、MinIO、PaddleOCR、ClamAV |
| PostgreSQL + pgvector | 默认内置，可外接 |
| Redis | 默认内置，可外接 |
| MinIO（S3 兼容） | 默认内置，可外接 |
| TLS 证书 | 客户提供，平台支持配置 |
| 离线安装 | 提供完整镜像包和依赖 |
| 离线升级 | 提供版本升级包和回滚方案 |
| License | 企业内部版首期不启用（后续如需商业授权再增加） |

**交付内容**

- `docker-compose.yml` 与全部服务镜像（或离线镜像包）。
- 配置文件与环境变量模板（`.env.example`、企业默认配置）。
- 安装脚本、升级脚本、备份/恢复脚本、健康检查脚本、完整性校验脚本。
- 反向代理配置模板（Nginx/Caddy）与 HTTPS 证书配置说明。

**包含组件**

- backend（FastAPI）、frontend（Next.js，可合并部署三个 Web 应用）、worker（sync/send/attachment/agent/rule）。
- PostgreSQL + pgvector、Redis、MinIO。
- 任务队列/工作流（首期可用 Redis + 轻量队列，规模较大时接 Temporal）。
- 本地 OCR 服务（默认内置 PaddleOCR 容器，可切换企业自建服务）。
- 可选本地监控组件（Prometheus/Grafana/Loki）。

**安装流程**

1. 环境预检：操作系统、Docker、磁盘空间、端口、时间同步、内存与 CPU。
2. 生成配置：企业名称、域名、TLS、数据库密码、主密钥、对象存储、模型网关地址。
3. 初始化数据库与对象存储桶。
4. 启动服务并执行健康检查。
5. 输出管理员账号与访问地址。

**升级与运维**

- 升级前自动备份数据；执行兼容迁移并滚动更新；升级失败支持回滚。
- 支持离线安装：导入镜像包 + 离线依赖；不依赖公网。
- 支持数据备份、恢复、日志导出与保留策略清理任务。
- 镜像版本管理、镜像与安装包完整性校验。
- 客户密钥与业务数据隔离。
- 如后续启用 License，支持到期提醒与合理宽限机制。
- 可选接入客户自建监控与日志系统。

**安全要求**

- 所有默认密码强制修改；密钥不入库明文；启用 TLS。
- 容器以非 root 用户运行，限制容器权限与网络访问。
- 管理端口仅内网开放；对外只开放反向代理入口。

---

## 12. 仓库结构与现有代码迁移

### 12.1 目标目录结构

```text
enterprise-harness/
  backend/
    app/
      api/v1/               # REST 与 Webhook
      core/                 # 配置、安全、企业/用户上下文、日志、异常
      models/               # SQLAlchemy 模型
      schemas/              # Pydantic 模型
      services/             # 领域服务
      connectors/email/     # 统一接口、Gmail、IMAP/SMTP、Provider Profiles
      agent/                # Runtime、工具、记忆、审批、护栏
      llm/                  # Model Gateway、Provider 适配
      retrieval/            # BM25 + 向量混合检索
      workers/              # 同步、发送、附件、规则、评测
      evals/                # 评测集与裁判
    migrations/
    tests/
  frontend/
    apps/
      user-web/             # 员工端
      admin-web/            # 企业管理后台
    packages/
      ui/
      api-client/
  deploy/
    docker-compose.yml
    docker/               # 企业内网部署配置、离线镜像清单
    scripts/              # 安装、升级、备份、恢复、健康检查
    helm/                 # 规模化/K8s 部署
  docs/
```

### 12.2 现有文件迁移映射

| 现有路径 | 迁移方向 | 说明 |
|---|---|---|
| `cs329z_hw1/agent/session.py` | `backend/app/agent/runtime.py` | 核心循环，剥离 Cardinal 依赖 |
| `cs329z_hw1/agent/tool_protocol.py` | `backend/app/agent/tool_protocol.py` | 保留文本协议作为降级方案，增加原生调用 |
| `cs329z_hw1/agent/tool_registry.py` | `backend/app/agent/tool_registry.py` | 增加权限、风险分级、超时、幂等 |
| `cs329z_hw1/agent/doc_search.py` | `backend/app/retrieval/doc_search.py` | 接入 pgvector 与权限过滤 |
| `cs329z_hw1/llm.py` | `backend/app/llm/gateway.py` | 抽象 provider；`ScriptedLM` 移到测试 |
| `cs329z_hw1/sandbox.py`、`sandbox_windows.py` | `backend/app/tools/sandbox/` | 参考实现；生产替换容器沙箱 |
| `cs329z_hw1/types.py` | `backend/app/core/types.py` | 扩展企业/用户、邮件、工具类型 |
| `cs329z_hw1/tokens.py`、`tokenizer.py` | `backend/app/core/` | 保留 |
| `cs329z_hw1/user.py` | `backend/app/agent/hitl.py` | 保留审批/提问抽象 |
| `cs329z_hw1/pipelines/bm25.py` | `backend/app/retrieval/bm25.py` | 通用检索组件 |
| `cs329z_hw1/simulation/` | `backend/app/evals/` | 改造成评测框架 |
| `cs329z_hw1/pipelines/priority.py`、`digest.py`、`email_qa.py` | `backend/app/services/ai/` | 作为能力参考实现重写 |
| `cs329z_hw1/adapters.py`、`cardinal.py`、`data.py`、`show.py` | 删除/替换 | 课程评分与领域专用壳 |
| `tests/`、`runs/`、课程数据、PDF、`assets/` | P0 清理 | 删除前先备份或初始化 Git |

### 12.3 P0 清理清单（已执行，备份：`../assignment1-harness-backup-20261215.zip`）

- 清理课程测试与运行产物：`tests/`、`runs/`、`.pytest_cache/`、`__pycache__/`、`.lm_cache/`
- 清理课程数据：`data/emails/`、`data/emails.jsonl.gz`、`data/download.py`、`data/source.json`、`data/docs/`、`data/priority_rubric.md`
- 清理课程专用代码：`adapters.py`、`cardinal.py`、`data.py`、`show.py`
- 清理文档与素材：课程 PDF、`assets/`、`CHANGELOG.md`
- 保留并迁移核心代码（见 12.2）

> 执行前必须先做备份或初始化 Git 基线，避免不可恢复删除。

---

## 13. 实施路线图

| 阶段 | 周期 | 内容 | 交付/验收 |
|---|---|---|---|
| P0 清理与骨架 | 1 周 | 备份、Git 初始化、清理课程文件、FastAPI + Next.js（员工端/管理后台）骨架、Docker Compose（本地主机，Windows 可用 Docker Desktop/WSL2）、Alembic、本地账号/邀请制、首次安装安全初始化（唯一管理员/一次性密码/强制 TOTP MFA）、配置/日志/错误处理 | 本地一键启动；CI 跑通；核心代码迁移完成 |
| P1 邮箱接入与只读 AI | 3 周 | 员工多邮箱绑定（Gmail + 国内企业邮箱 IMAP/SMTP）、首次 90 天+增量同步、统一邮件模型与最小字段集、统一收件箱、混合搜索、公司默认模型网关、分诊/摘要/搜索问答、中英文界面、OpenAPI、基础审计/用量 | 员工可接入多个邮箱；统一收件箱与搜索可用；只读 AI 能力可用 |
| P2 发送、基础规则、BYOK 与附件 | 3 周 | 草稿与用户确认发送、Outbox、基础规则（标签/移动/草稿/通知）、附件解析与本地 OCR（限流/白名单/恶意扫描）、日历/待办/会议提取、员工 BYOK 模型接入（Claude/GPT/Gemini/DeepSeek）+ 模型选择与管理员策略、PII 脱敏、用量/配额报表 | 确认发送闭环；基础规则 dry-run；本地 OCR 可用；提取结果可确认；BYOK 可选择模型；脱敏与用量统计可用 |
| P3 企业内加固与交付 | 2–3 周 | 数据保留/删除/备份、MFA/密码/会话策略、审计与保留策略、法律保全预留（状态/审批/删除拦截）、Docker 部署包（安装/升级/备份/回滚）、测试与评测体系、性能压测、验收测试支持 | 内网 Docker 部署成功；保留/删除/审计验证；法律保全拦截验证；核心评测回归通过 |
| 后续规划（非首期） | — | 共享/委派邮箱、管理 API、Microsoft Graph/Exchange/JMAP、K8s/Helm、IM 机器人、MCP、云 OCR、国密/信创适配 | 按需扩展 |

---

## 14. 测试策略

- **单元测试**：MIME/编码解析、线程重建、去重、游标逻辑、规则条件、权限判定、审批策略、工具 Schema。
- **契约测试**：每个 provider 使用录制 fixture + 真实测试邮箱夜间运行；IMAP 可用 Dovecot 测试容器。
- **集成测试**：PostgreSQL、Redis、MinIO、队列/工作流全链路。
- **隔离测试**：跨用户/部门读取/搜索/工具调用/文件下载必须失败。
- **端到端测试**：授权邮箱 → 同步 → 搜索 → 摘要 → 草稿 → 审批 → 发送 → 审计。
- **安全测试**：提示注入、XSS/HTML 清洗、SSRF、路径穿越、超大附件、权限绕过、密钥泄漏扫描、删除级联与备份不复活验证。
- **多语言测试**：中英文界面、GBK/GB18030 与 RFC 2047 邮件、多语言提示词与抽取。
- **保留策略测试**：各类数据到期自动清理、管理员配置覆盖、用户/管理员删除、OAuth 断开后 token 撤销与删除。
- **企业内网部署测试**：Linux Docker 安装脚本、离线安装、升级、回滚、备份/恢复、完整性校验、健康检查。
- **用量统计测试**：用量记录（输入/输出/缓存 token、工具调用、OCR、Embedding、存储、同步）、默认模型额度、超额提醒、报表导出。
- **安全策略测试**：MFA、密码策略、登录限流、会话超时/撤销、IP 白名单、KMS 轮换与密钥隔离。
- **权限边界测试**：员工仅能访问自己的邮箱/会话/模型配置；管理员默认不可查看员工正文与对话，临时授权查看需审计。
- **模型选择与 BYOK 测试**：公司默认模型、员工个人 Key 加密存储与隔离、模型切换、管理员禁用外部模型、用量单独统计。
- **删除策略测试**：普通删除进回收站、永久删除立即执行、管理员批量删除二次确认、法律保全不可删、备份恢复不复活。
- **模型数据边界测试**：默认最小片段、附件全文需管理员开启、PII 脱敏、禁止外部模型企业拦截、BYOK 提供方白名单。
- **性能测试**：万级/十万级邮件同步、搜索延迟、并发会话、发送限流、本地 OCR 吞吐。
- **评测回归**：分诊/摘要/问答/草稿/抽取质量与提示注入抵抗率。
- **验收测试**：按第 21 节使用企业提供的测试邮箱、脱敏邮件数据集和 30–50 个问题 + Ground Truth 执行验收；跨用户/部门/企业数据泄露、未授权发送、已删除内容重新出现为必须通过项。

---

## 15. 风险与应对

| 风险 | 影响 | 应对 |
|---|---|---|
| Gmail 受限 scope 审核周期长 | 影响生产环境上线 | 企业自有 OAuth 应用（交付方协助）；提前准备验证材料与测试用户/内测白名单；按期完成 Google 安全评估 |
| 国内邮箱接口能力差异大、风控严格 | 同步/发送不稳定 | Provider Profile + 能力矩阵 + 限速退避 + 真实联调 |
| 邮件内容提示注入 | 数据泄漏/越权操作 | 不可信数据处理、工具白名单、写操作审批、注入检测 |
| 员工 BYOK 使用外部模型导致数据出域 | 合规/数据安全风险 | 管理员模型策略、BYOK 提供方白名单、最小片段与 PII 脱敏、审计与提示 |
| 本地模型能力不足 | AI 效果下降 | 任务分级路由、可配置模型白名单、评测驱动选型 |
| 本地 OCR 资源占用高 | 影响附件处理吞吐 | 限制页数/并发、队列削峰、独立 worker、允许客户扩容 OCR 服务 |
| 企业内网 Linux 环境差异 | 安装失败/运维困难 | 安装前预检、固定支持矩阵、离线包、一键诊断脚本、备份升级脚本 |
| 删除/保留策略执行不彻底 | 合规风险 | 级联删除任务、定期校验、备份墓碑与过期清理、审计验证 |
| 大邮箱首次同步成本高 | 资源占用/超时 | 分批回填、限流、可暂停恢复、后台异步 |
| 附件安全 | 病毒/恶意文件 | ClamAV、隔离存储、大小/页数限制、沙箱解析 |
| 审计数据增长 | 存储成本 | 分区、冷热分层、保留策略、归档到对象存储 |
| 共享/委派邮箱延后 | 企业协作需求未覆盖 | 数据与权限模型提前预留，P4 优先规划 |
| 课程代码耦合 | 迁移成本 | 按 12.2 映射逐步解耦，先建新包再迁移 |

---

## 16. 已确认事项与后续规划

> 注：本部分为 v0.5 及之前的历史决策记录；v0.6 已收敛为单企业内部版，冲突处以第 0.1、18 节为准。

### 16.1 已确认决策

| # | 事项 | 决策 |
|---|---|---|
| 1 | Gmail OAuth 应用归属 | 平台统一 OAuth 应用，租户/用户无需自建 |
| 2 | 国内企业邮箱 | 首期仅做用户级 IMAP/SMTP，不接管理员级 API |
| 3 | 私有化部署 | 首期支持标准 Linux 环境 Docker 私有化部署，提供完整配置与安装脚本 |
| 4 | 本地模型 | 对接客户自建推理网关，平台不打包模型权重 |
| 5 | OCR | 客户服务器本地 OCR，不使用云 OCR 作为默认 |
| 6 | 计费模式 | 按 token / 调用量计量，支持套餐 |
| 7 | 数据保留 | 临时文件/OCR/向量索引 30 天；对话 180 天；Agent 日志 90 天；审计日志独立管理；邮件缓存 30 天；OAuth Token 连接期间有效、断开后撤销删除；支持用户/管理员删除及级联清理、租户级配置、备份过期清理 |
| 8 | 多语言 | 首期支持中/英文界面与国际化邮件内容处理 |
| 9 | 多邮箱 | 单用户默认上限 5 个，租户可配；每邮箱独立授权管理、可切换；个人邮箱首期，共享/委派邮箱后续规划；权限模型提前区分 |
| 10 | 搜索范围 | 混合模式：默认主要邮箱；支持选择全部已授权账号；明确指定账号按指定；明确跨账号查全部有权限邮箱；结果标注来源并严格按账号鉴权 |
| 11 | 发件账号 | 混合策略：回复/转发用原线程账号；新邮件用主要发件账号；显式指定优先；不确定或未授权则询问用户；自动选择与发送授权分离；首期需用户确认后发送 |

### 16.2 后续规划（非首期）

- 共享邮箱、委派邮箱多人协作与授权管理（权限按用户 + 邮箱 + 操作类型）。
- 国内企业邮箱管理员级 API（组织架构、审计导出等），按客户需求评估。
- 私有化场景的 K8s/Helm 规模化部署与国产化环境适配。
- 云 OCR 作为可选增强（默认仍为本地 OCR）。
- 更多邮箱连接器：Microsoft Graph、Exchange、JMAP 等。

---

## 17. 第三轮确认结果（v0.5）

> 注：本部分为 v0.5 历史记录；v0.6 范围收敛与最新模型/BYOK/部署决策见第 0.1、18 节。

### 17.1 第三轮已确认决策

| # | 事项 | 决策摘要 | 详见 |
|---|---|---|---|
| 1 | 模型数据边界与脱敏 | 默认只发任务所需片段；附件默认不发全文，全文需租户管理员开启；支持手机号/身份证号/邮箱等 PII 脱敏；租户可禁用公有云，禁用后仅用本地/内部推理网关 | 4.4 / 4.8 |
| 2 | 删除与保留 | 普通删除进回收站且可配置；永久删除立即执行；管理员批量删除二次确认；法律保全/合规保留单独管理；级联清理原始文件/OCR/向量/缓存/副本；备份按过期机制清理且恢复不复活 | 9.6 |
| 3 | 同步策略 | 首次有限范围同步 + 后续增量；Gmail Watch+Pub/Sub、IDLE、5 分钟轮询、轮询兜底；默认收件箱+已发送+用户选定文件夹；首次 90 天按需补充历史；保存完整最小字段集 | 3.4 |
| 4 | 附件与 OCR | 25MB/20 个/单文档 100 页/试运行每租户每日 100 页；压缩包默认关闭，首期 ZIP；格式白名单、MIME/魔数检测、解压大小与嵌套限制、恶意扫描、超额提示 | 3.7 / 5.5 |
| 5 | 用量计量 | LLM 输入/输出/缓存 token、工具调用、OCR 页、Embedding、存储、邮箱同步分别计量；用量记录字段见 6.3；工具调用与模型调用分开统计 | 6.3 |
| 6 | 首期客户端 | Web 用户端、Web 企业管理端、平台运营后台、REST API、OpenAPI 文档；不做 CLI/SDK/微信钉钉飞书机器人；两类后台权限隔离 | 2.4 / 6.5 |
| 7 | 多语言策略 | 用户明确指定 > 个人偏好 > 当前线程语言 > 租户默认；界面语言与输出语言分离；`preserve_email_language` 主要用于草稿/回复 | 5.7 |
| 8 | 模型路由与预算 | 任务级路由 + 租户覆盖 + 预算控制，不写死模型名；软 80% 提醒、硬 100% 停止付费调用；自动切低成本模型需满足企业允许/安全一致/任务适配/明确提示；首期平台默认模型 + 可选 BYOK | 4.4 |
| 9 | 计费结算 | 首期免费试用额度 + 套餐额度 + 超额提醒 + 月报 + 管理员手动结算；账单导出 Excel/CSV；不做在线支付/自动开票 | 6.3 |
| 10 | 私有化交付 | Docker Compose + 内置 PG/Redis/MinIO（可外接）；TLS 客户提供；离线安装/升级/回滚；数字签名离线 License；版本/完整性/密钥隔离/到期宽限 | 11.10 |
| 11 | Gmail OAuth 准备 | 平台开发方统一 Google Cloud 项目；测试/生产项目分离；Client ID/Secret 平台管理；平台 HTTPS 回调；公开隐私政策/条款；多个测试账号；Pub/Sub 统一管理 | 3.3.1 |
| 12 | 安全策略 | 平台/企业管理员强制 MFA，普通用户可选/企业可强制；密码≥12 位；登录限流/锁定/风险检测；会话超时 60/30 min、最长 12h、可撤销刷新 token；IP 白名单按场景；SaaS 首期不强求国密；SaaS 平台 KMS、私有化企业 KMS/本地密钥 + 信封加密 | 9.1 / 9.2 |
| 13 | 容量与 SLO 假设 | 试运行：5 租户、每租户 50 人、平均 3 邮箱/人（最大 750）、30 封/邮箱/日（22,500/日）、20 并发会话、每租户每日 OCR 100 页；页面 API p95 < 500 ms、搜索 p95 < 2 s；存储分项统计 | 10.2 / 10.4 |

### 17.2 后续规划

所有第二轮待确认项已关闭。后续规划（非首期）见 16.2：

- 共享邮箱、委派邮箱多人协作与授权管理
- 国内企业邮箱管理员级 API
- 私有化 K8s/Helm 规模化与国产化适配
- 云 OCR 可选增强
- Microsoft Graph、Exchange、JMAP 等连接器
- 租户自助注册与试用、日历双向同步、IM 机器人、MCP 生态、第三方 DLP 集成

---

## 18. v0.6/v0.7 范围收敛与最终确认（单企业内部版）

- 应用范围：单一企业内部员工使用的邮件智能体 harness，不再建设跨企业 SaaS 多租户平台。
- 用户：企业管理员 + 内部员工；员工可自行接入多个邮箱；管理员管理用户、模型策略、审计与安全策略。
- 登录方式：本地账号 + 管理员邀请制，预留企业 SSO（OIDC/SAML）。
- 模型：公司默认模型为 DeepSeek；BYOK 需企业管理员开启/审批并在白名单内使用（Claude、GPT、Gemini、DeepSeek 等）；管理员可禁用外部模型；首次授权提示，变更服务商/区域/附件全文/授权范围/策略时重新确认。
- 部署：企业内部 x86_64 Linux + Docker Compose 单机（内置/可外接 PostgreSQL、Redis、MinIO）；首期不做 SaaS 区域 Cell、平台运营后台、套餐/支付/开票。
- 首发能力（全部已确认）：多邮箱绑定 + 统一收件箱、分诊/摘要/搜索问答、草稿生成 + 用户确认发送、基础规则（标签/移动/草稿/通知）、附件解析 + 本地 OCR、日历/待办/会议提取。
- 后续规划：共享/委派邮箱、Microsoft Graph/Exchange/JMAP、K8s/Helm、IM 机器人、MCP、云 OCR、国密/信创适配、基础规则之外的复杂工作流。
- 试点规模（已确认）：1 家企业、50 名员工、约 150 个邮箱、约 4,500 封/日、10 个并发会话；后续可扩展。

---

## 19. 首期实现范围与功能清单

### 19.1 交付范围

首期交付一套企业内部邮件智能体 harness，包含：

- Web 员工端
- Web 企业管理后台
- REST API + OpenAPI 文档
- 邮箱连接器：Gmail API + 阿里/腾讯/网易/飞书企业邮箱（用户级 IMAP/SMTP）
- Model Gateway：公司默认 DeepSeek + 员工 BYOK（Claude/GPT/Gemini/DeepSeek 等）+ 可选本地/内部网关
- Docker Compose 企业内网部署包（安装/升级/备份/回滚脚本）

试点规模：1 家企业、50 名员工、约 150 个邮箱、约 4,500 封/日、10 个并发会话。

### 19.2 员工端功能

1. 账号与登录：本地账号登录、管理员邀请、个人资料与语言设置。
2. 邮箱账号管理：绑定/解绑多个邮箱；Gmail OAuth、国内企业邮箱 IMAP/SMTP 授权码；同步状态、重新授权、主要邮箱设置、默认发件邮箱设置。
3. 统一收件箱：跨账号聚合、按账号/文件夹/标签/未读/重要筛选、线程视图、附件列表。
4. 搜索与问答：本地检索；支持默认主要邮箱、指定账号、跨账号全部搜索；回答带来源邮件引用。
5. AI 分诊与摘要：`urgent / normal / ignore` + 理由 + 置信度；每日摘要；线程摘要。
6. 草稿与发送：生成回复草稿、编辑、用户确认后发送；支持回复、全部回复、转发、新邮件；发送前检查与幂等重试。
7. 基础规则：触发条件 + 动作（打标签、移动、生成草稿、通知）；支持 dry-run 预览与执行审计。
8. 附件解析与本地 OCR：支持常见文档/图片解析与本地 OCR；执行大小、数量、页数与配额限制；恶意文件扫描。
9. 日历/待办/会议提取：从邮件正文/附件提取待办、截止时间、会议时间/地点/参会人/链接；候选结果由用户确认，支持 iCal 导出。
10. 模型设置：查看可用模型（仅企业允许范围）、设置个人默认模型或会话内切换、在管理员允许范围内添加/删除个人 BYOK Key（首次授权提示）、查看个人用量。
11. 多语言：中/英文界面；邮件内容语言检测与输出语言优先级策略。
12. 个人数据操作：查看/删除自己的会话、记忆与邮箱数据（按保留策略与权限）。

### 19.3 企业管理后台功能

- 用户与部门管理：创建/邀请员工、停用/启用、角色分配、部门/用户组。
- 邮箱接入管理：允许的 provider、单用户邮箱数上限（默认 5）、同步状态与失败告警。
- 模型管理：公司默认模型（DeepSeek）、任务级路由、公司 API Key、BYOK 开关/审批/提供方白名单、是否允许外部模型、按部门限制、任务数据安全等级策略。
- 用量与配额：公司/用户 token 额度、OCR 页数、存储、发送配额；内部用量与成本报表。
- 审计与保留：审计日志查询/导出、数据保留策略、回收站、法律保全预留（发起/审批/解除/删除拦截）、管理员批量删除。
- 安全策略：MFA、密码策略、会话超时、可选 IP 白名单、KMS/Vault 配置。
- 系统状态：同步任务、任务队列、系统健康检查与告警。

### 19.4 后端平台能力

- 统一邮件模型、邮箱连接器、同步调度（首次 90 天 + 增量）、去重与线程重建。
- 附件对象存储、异步解析、本地 OCR、病毒扫描与索引。
- 检索：BM25/全文检索；向量检索与 embedding 接口预留开关（首期不启用）。
- Agent Runtime：会话状态机、工具注册表、上下文压缩、审批/HITL、记忆、防提示注入。
- Model Gateway：任务路由、重试/超时、缓存、用量账本、额度控制、BYOK 凭证加密隔离。
- 企业内权限隔离、审计日志、凭证加密、PII 脱敏、OpenAPI 文档。
- 企业内网 Docker Compose 部署包、备份/恢复、升级/回滚、基础可观测性（OpenTelemetry/Prometheus/Grafana/Loki）。

### 19.5 首期不包含

- 跨企业 SaaS 多租户、套餐/支付/开票、平台运营后台
- 共享邮箱、委派邮箱协作
- Microsoft Graph、Exchange、JMAP 连接器
- Kubernetes/Helm（后续）
- CLI、SDK、微信/钉钉/飞书机器人
- 云 OCR 默认接入、国密/信创适配（后续）
- 日历双向写入（首期仅提取 + iCal 导出）
- 复杂多步工作流（Temporal 后续）

---

## 20. v0.9 最终确认与剩余资源项

### 20.1 已确认决策

| 事项 | 决策 |
|---|---|
| DeepSeek 接入 | DeepSeek 官方/云 API；按最小片段、PII 脱敏与审计执行数据策略 |
| 向量检索 | 首期仅 BM25；pgvector/embedding 接口预留开关 |
| Gmail OAuth | 企业自有 Google Cloud 项目，交付方协助配置 |
| 本地 OCR | 平台内置 PaddleOCR 容器（Compose 一键启动），可切换企业自建 OCR 服务 |
| 日历/待办/会议 | 提取 + 列表展示 + 用户确认 + iCal 导出；不直写企业日历 |
| 保留期默认值 | 回收站 30 天、审计日志 365 天、备份 30 天（可配置） |
| 管理员初始化安全 | 首次安装自动生成唯一管理员账号；高强度随机一次性密码；仅安装终端输出一次，不写入普通日志；首次登录强制改密；初始密码默认 24h 有效期；过期走安全本地重置流程；安装后禁用初始化凭证；管理员强制 MFA |
| MFA | 优先 TOTP（Google Authenticator / Microsoft Authenticator），后续再考虑企业 SSO |
| BYOK 三级控制 | 企业管理员决定允许哪些外部模型；普通员工只能用企业允许的模型；任务执行按数据安全等级判断是否外发；首次授权提示；更换服务商/数据处理区域/开启附件全文/扩大授权范围/企业安全策略变化时重新确认；员工不得绕过管理员白名单；API Key 加密存储且不入普通日志；推荐配置 `enabled/require_admin_approval/first_use_confirmation/every_task_confirmation/model_allowlist/encrypt_api_key` |
| 部署依赖 | 本地 Docker；PostgreSQL/Redis/MinIO 等首期使用免费/开源版本 |
| 配额 | 用户级：月输入 100 万、月输出 20 万 Token；企业级：月输入 5,000 万、月输出 1,000 万 Token（试运行初始额度，后续按模型价格/使用数据/客户规模调整） |
| 语言配置 | 三层：平台 UI 默认 `zh-CN`；企业默认 `zh-CN`；用户语言覆盖企业默认；支持英文切换；企业可设默认模型输出语言；用户可设自己的输出语言；用户明确指定优先；邮件回复默认跟随原线程语言 |
| 法律保全 | 首期不做完整管理系统，预留 Legal Hold 状态与删除拦截；角色：企业管理员发起、合规负责人审批保全、法务负责人审批解除、系统管理员技术执行且默认无业务内容访问权；记录保全对象、范围、审批人、开始时间、解除条件、保全依据 |
| 邮箱联调 | 企业提供授权测试邮箱：Gmail、国内企业邮箱；涉及共享邮箱时提供共享测试环境；不得使用员工真实生产邮箱做测试 |
| 验收资源 | 企业提供脱敏邮件测试集、附件、30–50 个验收问题与参考答案（Ground Truth），详见第 21 节 |

### 20.2 开发资源安排（已确认）

| # | 资源/信息 | 安排 |
|---|---|---|
| 1 | 主机与网络 | 首期开发与联调使用用户本地主机与网络；如本机为 Windows，通过 Docker Desktop / WSL2 运行 Docker Compose；正式部署再确认 Linux x86_64 主机规格、磁盘、DMZ 与外部服务 |
| 2 | 测试邮箱账号 | 由用户提供（后续获取） |
| 3 | Gmail 项目资料 | 后期需要时再提供（OAuth 接入联调前告知） |
| 4 | 数据与问题集 | 数据库/基础服务使用免费开源版本；开发/演示数据使用免费或自建合成数据；验收问题集由交付方生成并附参考答案；企业脱敏数据可在验收阶段按第 21 节规格替换/补充 |
| 5 | 法律保全人员与流程 | 按普遍企业结构设计角色（企业管理员、合规负责人、法务负责人、系统管理员）；具体人员后续指定 |
| 6 | 公司默认模型 API Key | 由用户后续提供；P1 模型网关联调前告知；开发阶段使用占位配置与 mock provider |

---

## 21. 首期验收资源、测试集与验收指标

> 说明：首期开发/演示阶段由交付方生成合成或免费公开样例数据，以及 30–50 个验收问题与参考答案；正式验收时可按本节规格替换为企业提供的脱敏数据。企业如需提供测试邮箱，按 21.1 执行。

### 21.1 企业提供的测试邮箱

- Gmail 测试邮箱
- 国内企业邮箱测试账号
- 如涉及共享邮箱，提供共享邮箱测试环境
- 所有测试邮箱必须获得企业授权，不能直接使用员工真实生产邮箱做测试

### 21.2 脱敏邮件数据（建议初始规模，数量可重叠）

| 数据类型 | 建议数量 |
|---|---|
| 普通邮件 | 50 封 |
| 多轮邮件线程 | 20 组 |
| 带附件邮件 | 20 封 |
| 中英文混合邮件 | 10 封 |
| 长邮件 | 10 封 |
| 复杂邮件 | 10 封 |

附件建议覆盖：PDF、Word、Excel、图片、扫描件、多页文档。

### 21.3 验收问题集

建议准备 30–50 个问题，并附参考答案（Ground Truth），否则无法判断 AI 回答是否正确。

| 类型 | 测试问题示例 |
|---|---|
| 邮件搜索 | 找出上周客户发送的合同邮件 |
| 邮件摘要 | 总结这封邮件的核心内容 |
| 多邮件问答 | 哪些客户提到了项目延期？ |
| 附件提取 | 合同金额是多少？ |
| 多语言 | 用中文总结这封英文邮件 |
| 邮件草稿 | 帮我回复客户，确认下周会议时间 |
| 邮件发送 | 将确认后的草稿发送给测试收件人 |

### 21.4 验收指标

| 验收项目 | 关注点 |
|---|---|
| 邮件同步 | 邮件是否完整同步 |
| 邮件搜索 | 是否找到正确邮件 |
| 邮件摘要 | 关键信息是否准确 |
| 搜索问答（BM25） | 是否有依据、是否出现幻觉 |
| 附件 OCR | 文字和表格识别是否正确 |
| 邮件发送 | 发件人、收件人、正文是否正确 |
| 权限隔离 | 是否能访问无权访问的邮箱 |
| 删除机制 | 删除后是否仍能被检索 |
| 性能 | API 和 Agent 响应时间是否达标 |

**必须通过的安全验收项**

- 跨用户/部门/企业数据泄露
- 未授权发送邮件
- 已删除内容重新出现
