#!/usr/bin/env bash
# Verify harness health endpoints, containers and migration head.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE="$ROOT/deploy/docker-compose.yml"
COMPOSE_ARGS=(compose)
if [ -f "$ROOT/.env" ]; then
  COMPOSE_ARGS+=(--env-file "$ROOT/.env")
fi
COMPOSE_ARGS+=(-f "$COMPOSE")

docker "${COMPOSE_ARGS[@]}" ps
for url in http://localhost:8000/healthz http://localhost:8000/readyz http://localhost:3000/login http://localhost:3001; do
  if ! curl -fsS --max-time 10 "$url" >/dev/null; then
    echo "[healthcheck] FAILED: $url" >&2
    exit 1
  fi
  echo "[healthcheck] OK: $url"
done
docker "${COMPOSE_ARGS[@]}" exec -T backend alembic current
echo "[healthcheck] All checks passed."
