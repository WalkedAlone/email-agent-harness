#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE="$ROOT/deploy/docker-compose.yml"
COMPOSE_ARGS=(compose)
if [ -f "$ROOT/.env" ]; then
  COMPOSE_ARGS+=(--env-file "$ROOT/.env")
fi
COMPOSE_ARGS+=(-f "$COMPOSE")

echo "Starting email-agent-harness development stack..."
docker "${COMPOSE_ARGS[@]}" up -d --build

echo "Waiting for backend health..."
for _ in $(seq 1 60); do
  if curl -fsS http://localhost:8000/healthz >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
curl -fsS http://localhost:8000/healthz >/dev/null

STATUS="$(docker "${COMPOSE_ARGS[@]}" exec -T backend python -m app.cli bootstrap-status 2>/dev/null | tr -d '\r' | tail -n 1 || true)"
if [ "$STATUS" != "completed" ]; then
  echo "Bootstrapping initial administrator (one-time password will be printed once):"
  docker "${COMPOSE_ARGS[@]}" exec -T backend python -m app.cli bootstrap-admin
fi

echo
echo "Stack is ready:"
echo "  Backend API:  http://localhost:8000/docs"
echo "  User web:     http://localhost:3000"
echo "  Admin web:    http://localhost:3001"
echo "  MinIO console: http://localhost:9001"
