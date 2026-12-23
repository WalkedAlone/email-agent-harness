# Enterprise Email Agent Harness

An enterprise intranet email agent platform. Employees can connect multiple email accounts and use a unified inbox, hybrid retrieval, AI triage, summaries, cited Q&A, confirmed draft sending, attachment extraction, task and calendar extraction, and model usage management.

The project includes an employee web app and an admin console, with support for Gmail OAuth, IMAP/SMTP, a mock mailbox for demos, OpenAI-compatible model gateways, and a local OCR service.

## Screenshots

| Dashboard | Unified Inbox |
| --- | --- |
| ![Dashboard](docs/screenshots/home.png) | ![Unified Inbox](docs/screenshots/inbox.png) |
| **Hybrid Search & Recent History** | **AI Q&A** |
| ![Search](docs/screenshots/search.png) | ![AI Q&A](docs/screenshots/qa.png) |

<p align="center">
  <img src="docs/screenshots/chat.png" alt="AI chat with tools and context management" width="88%" />
</p>

## Core Capabilities

### Mailbox Integration & Sync

- Supports Gmail OAuth, Gmail app passwords, IMAP/SMTP, and a mock mailbox
- Supports initial sync, incremental sync, background scheduled sync, and Gmail Pub/Sub push notifications
- Provides a unified inbox, threads, account filters, unread filters, and attachment management
- Maintains an email vector index automatically: new synced/sent emails and extracted attachment text are embedded; trashing or deleting an email removes its vectors and restoring rebuilds them
- Supports cross-account hybrid retrieval fusing local vector similarity, BM25, exact keyword/phrase matching, field-aware scoring, and character n-gram similarity
- Shows recent search and AI Q&A history, preserving search/QA workspace state when switching tabs or navigating back

### Email Agent

- Automatically generates email triage, thread summaries, and daily digests; the dashboard color-codes urgent, normal, and ignore results
- Recognizes user intent and calls tools such as `search_emails`, `get_email`, `search_chat_files`, `list_tasks`, and `save_memory`
- Keeps referenced emails and files under user control: the system never auto-attaches search results to the reference list; tool results are internal evidence only
- Uses a 1M-token context manager that budgets the system prompt, tool definitions, long-term memory, user references, tool results, recent history, and compressed older turns
- Compresses older conversation turns into a bounded summary when context approaches its configurable threshold while keeping recent turns verbatim
- Supports short-term conversation context and searchable, manageable long-term memory
- Supports human triage corrections and calibration samples
- Extracts tasks, meetings, deadlines, relative dates in Chinese and English, and time zones

### Drafts, Rules & Sending

- Supports reply, reply-all, forward, and new-email drafts
- Drafts must be confirmed by the user before entering the Outbox
- Supports send quotas, recipient validation, external-domain warnings, and retries
- Supports automation rules based on sender, domain, subject, body, attachments, and triage category
- Supports dry-run rule previews; high-risk actions such as send, delete, and forward require human handling

### Attachments & OCR

- Extracts text from TXT, CSV, MD, HTML, PDF, DOCX, XLSX, and PPTX files
- Includes an OCR container for images, scanned documents, and image-only PDFs
- Enforces attachment size, page count, format, magic-byte, and daily OCR quota limits
- Extracted text participates in search and email Q&A

### Models, Quotas & Cost

- Supports company default models, employee BYOK, and OpenAI-compatible model gateways
- Supports per-task model routing for priority, summary, Q&A, drafts, extraction, and chat
- Supports user and enterprise monthly token quotas, send quotas, and OCR quotas
- Provides call details, task distribution, context token usage, and estimated cost analytics
- Supports pre-call PII masking and attachment full-text sending policies

### Enterprise Security & Governance

- Supports local accounts, admin invitations, TOTP MFA, and refresh-token rotation
- Supports role permissions, session timeouts, login rate limiting, and audit logs
- Supports trash, soft delete, restore, permanent delete, and deletion tombstones
- Supports retention policies, legal holds, data export, and audit-log export
- Supports backup, restore, upgrade, rollback, health checks, and HTTPS reverse proxy

## Hybrid Retrieval & Context Management

- **Vector index lifecycle**: each message stores a deterministic local embedding in `email_embeddings`; sync and send flows index new mail, attachment extraction refreshes the message embedding, and trash/permanent delete remove vectors (restore re-indexes).
- **Multi-signal ranking**: vector cosine similarity, BM25, field-aware keyword/phrase coverage (subject, sender, body, attachments), and character n-gram matching are normalized and fused for search, email Q&A, chat tools, and document search.
- **Intent-aware tools**: chat detects search, file, task, memory, reference-Q&A, and email-thread intents; tools are executed through a structured `<tool_call>` protocol with at most two tool rounds per turn.
- **User-controlled references**: only emails/files explicitly selected by the user appear in `referenced_messages` / `referenced_files`; tool results are internal evidence and never auto-attached.
- **1M-token context manager**: budgets system prompt, tool definitions, long-term memory, user references, tool results, recent history, and compressed summaries separately; when usage approaches the configurable compression threshold, older turns are summarized and recent turns stay verbatim.
- **Persistent workspace**: search and Q&A tabs keep independent state across tab switches and route navigation, and recent search/Q&A/chat queries are stored per user.

## Architecture

```text
Next.js Employee App / Admin Console
            |
            v
      FastAPI REST API
            |
  +---------+----------+
  |                    |
  v                    v
Agent Runtime      Email Connectors
  |                    |
  +--> Model Gateway    +--> Gmail API
  +--> Hybrid Retrieval +--> IMAP / SMTP
  |    (Vector + BM25    +--> Mock Mailbox
  |     + Keywords)
  +--> Tool Registry
  |
  v
PostgreSQL (email + vector index) + Redis + MinIO + Local OCR
```

Main layers:

- `frontend/apps/user-web`: employee web app
- `frontend/apps/admin-web`: enterprise admin console
- `frontend/packages/ui`: shared design system
- `frontend/packages/api-client`: frontend API client
- `backend/app/api`: REST API and authentication dependencies
- `backend/app/agent`: Agent Runtime, tool protocol, and human approval
- `backend/app/connectors/email`: Gmail, IMAP/SMTP, and Mock connectors
- `backend/app/retrieval`: vector embeddings, BM25, keyword/phrase/field hybrid retrieval, and document retrieval
- `backend/app/llm`: model gateway and task routing
- `backend/app/services`: sync, drafts, chat, attachments, extraction, usage, and other business services
- `backend/migrations`: Alembic database migrations
- `deploy`: Docker Compose, container images, and operations scripts

See [`docs/enterprise-harness-design.md`](docs/enterprise-harness-design.md) for the detailed design.

## Tech Stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| Data Stores | PostgreSQL (relational data + email vector index), Redis, MinIO |
| Retrieval & Agent | Vector + BM25 + keyword/phrase + field weights + n-gram hybrid retrieval, intent-aware tool calling, DeepSeek-harness-style context budgeting/compression, OpenAI-compatible model gateway |
| Frontend | Next.js 15, React 19, TypeScript, TanStack Query |
| UI | Custom `@harness/ui` component library, light/dark themes, responsive layouts, i18n |
| Deployment | Docker Compose, Docker, Nginx, Linux |
| OCR | Tesseract, PyMuPDF, local OCR HTTP service |

## Project Structure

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

## Quick Start

### Using Docker Compose

Docker Desktop or Linux Docker Engine is recommended.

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

After startup, open:

| Service | URL |
| --- | --- |
| Employee app | http://localhost:3000 |
| Admin console | http://localhost:3001 |
| Backend API docs | http://localhost:8000/docs |
| MinIO Console | http://localhost:9001 |

On first startup, database migrations run and a one-time password for the single bootstrap administrator is printed to the terminal. The administrator must change the password and bind TOTP MFA after the first login.

### Local Development

Start the backend:

```bash
cd backend
uv sync --extra dev
uv run alembic upgrade head
uv run python -m app.cli bootstrap-admin
uv run uvicorn app.main:app --reload --port 8000
```

Start the frontend:

```bash
cd frontend
npm install
npm run dev:user
npm run dev:admin
```

The backend can also use SQLite for lightweight development:

```bash
# Linux / macOS
export HARNESS_DATABASE_URL=sqlite+pysqlite:///./dev.db

# Windows PowerShell
$env:HARNESS_DATABASE_URL="sqlite+pysqlite:///./dev.db"
```

## Configuration

Copy `.env.example` and adjust it as needed. Key settings include:

```dotenv
# Models
HARNESS_MODEL_PROVIDER_MODE=mock
HARNESS_DEFAULT_MODEL=deepseek-chat
HARNESS_MODEL_API_BASE=https://api.deepseek.com/v1
# HARNESS_MODEL_API_KEY=sk-your-api-key

# Gmail OAuth
# HARNESS_GMAIL_CLIENT_ID=
# HARNESS_GMAIL_CLIENT_SECRET=
HARNESS_GMAIL_REDIRECT_URI=http://localhost:3000/accounts/gmail/callback

# Automatic sync and chat
HARNESS_AUTO_SYNC_ENABLED=true
HARNESS_AUTO_SYNC_INTERVAL_SECONDS=60
HARNESS_CHAT_CONTEXT_WINDOW_TOKENS=1000000

# OCR and attachments
HARNESS_OCR_ENABLED=true
HARNESS_OCR_SERVICE_URL=http://ocr:8080
HARNESS_ALLOW_ATTACHMENT_FULL_TEXT=false

# Security and retention
HARNESS_REQUIRE_MFA_FOR_EMPLOYEES=false
HARNESS_TRASH_RETENTION_DAYS=30
HARNESS_AUDIT_LOG_RETENTION_DAYS=365
HARNESS_BACKUP_RETENTION_DAYS=30
```

See [`.env.example`](.env.example) for the complete configuration reference.

### Configure an OpenAI-Compatible Model

```dotenv
HARNESS_MODEL_PROVIDER_MODE=openai_compatible
HARNESS_MODEL_API_KEY=sk-your-api-key
HARNESS_DEFAULT_MODEL=deepseek-chat
```

When no model API key is configured, the system defaults to the mock model and local demo data.

### Configure Gmail OAuth

1. Create a Web OAuth 2.0 credential in the Google Cloud Console.
2. Enable the Gmail API.
3. Add the redirect URI `http://localhost:3000/accounts/gmail/callback`.
4. Set the Gmail Client ID and Client Secret in `.env`.
5. Restart the backend and connect Gmail on the Email Accounts page.

Production environments should use an HTTPS redirect URI and strong random keys.

## Testing & Checks

Backend tests and lint:

```bash
cd backend
uv run pytest -q
uv run ruff check app tests
```

Frontend type checks and build:

```bash
cd frontend
npm run typecheck
npm run build
```

Docker Compose configuration check:

```bash
docker compose -f deploy/docker-compose.yml config
```

## Deployment & Operations

Enterprise intranet deployment documentation is available in [`deploy/README.md`](deploy/README.md), covering:

- Linux installation and upgrades
- Database and object storage backups
- Deletion tombstone recovery
- Health checks
- Data retention cleanup
- Outbox queue processing
- Nginx HTTPS reverse proxy

Common maintenance commands:

```bash
# Preview retention cleanup
docker compose -f deploy/docker-compose.yml exec -T backend \
  python -m app.cli retention-cleanup --dry-run

# Run retention cleanup
docker compose -f deploy/docker-compose.yml exec -T backend \
  python -m app.cli retention-cleanup

# Process Outbox
docker compose -f deploy/docker-compose.yml exec -T backend \
  python -m app.cli process-outbox

# Backfill missing message vector embeddings
docker compose -f deploy/docker-compose.yml exec -T backend \
  python -m app.cli reindex-vectors
```

## Security Recommendations

- Never commit `.env`, API keys, mailbox credentials, or certificates to Git.
- Replace `HARNESS_SECRET_KEY` and `HARNESS_MASTER_KEY` in production.
- Enable enforced MFA, HTTPS, and network isolation for internal admin ports.
- Enable PII masking before model calls according to enterprise policy.
- Regularly verify production backup restoration and keep deletion tombstones so old backups cannot resurrect deleted data.

## License

This project is licensed under the [MIT License](LICENSE).
