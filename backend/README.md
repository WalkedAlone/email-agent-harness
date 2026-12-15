# Backend

FastAPI backend for the Enterprise Email Agent Harness.

```bash
uv sync --extra dev
uv run alembic upgrade head
uv run python -m app.cli bootstrap-admin
uv run uvicorn app.main:app --reload --port 8000
```

Run tests:

```bash
uv run pytest -q
uv run ruff check app tests
```
