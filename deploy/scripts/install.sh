#!/usr/bin/env bash
# First-time Linux Docker Compose installation for the enterprise harness.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

echo "[install] Checking prerequisites..."
command -v docker >/dev/null 2>&1 || { echo "Docker Engine is required." >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required." >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "curl is required." >&2; exit 1; }

if [ ! -f .env ]; then
  echo "[install] Creating .env from .env.example with generated secrets..."
  cp .env.example .env
  SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))' 2>/dev/null || openssl rand -base64 48 | tr -d '\n')"
  MASTER_KEY="$(python3 -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())' 2>/dev/null || true)"
  if [ -n "$MASTER_KEY" ]; then
    sed -i "s|^HARNESS_SECRET_KEY=.*|HARNESS_SECRET_KEY=${SECRET_KEY}|" .env
    sed -i "s|^HARNESS_MASTER_KEY=.*|HARNESS_MASTER_KEY=${MASTER_KEY}|" .env
  else
    sed -i "s|^HARNESS_SECRET_KEY=.*|HARNESS_SECRET_KEY=${SECRET_KEY}|" .env
    echo "[install] warning: cryptography not available locally; set HARNESS_MASTER_KEY manually in .env" >&2
  fi
  echo "[install] Review .env (TLS/domain/model/OCR settings) before production use."
else
  echo "[install] Keeping existing .env"
fi

bash deploy/scripts/dev-up.sh
bash deploy/scripts/healthcheck.sh
echo "[install] Installation finished. Create the first admin credential with:"
echo "  docker compose -f deploy/docker-compose.yml exec backend python -m app.cli bootstrap-admin"
