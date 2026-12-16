#!/usr/bin/env bash
# Upgrade the harness with a pre-upgrade backup and health verification.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
COMPOSE="$ROOT/deploy/docker-compose.yml"
COMPOSE_ARGS=(compose)
if [ -f "$ROOT/.env" ]; then
  COMPOSE_ARGS+=(--env-file "$ROOT/.env")
fi
COMPOSE_ARGS+=(-f "$COMPOSE")

echo "[upgrade] Creating pre-upgrade backup..."
bash deploy/scripts/backup.sh

echo "[upgrade] Building/pulling new images and starting services..."
docker "${COMPOSE_ARGS[@]}" up -d --build --remove-orphans

echo "[upgrade] Waiting for backend health..."
for _ in $(seq 1 60); do
  if curl -fsS http://localhost:8000/healthz >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
docker "${COMPOSE_ARGS[@]}" exec -T backend alembic current
bash deploy/scripts/healthcheck.sh
echo "[upgrade] Upgrade completed."
