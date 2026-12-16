#!/usr/bin/env bash
# Restore a backup produced by backup.sh. Requires explicit --yes.
set -euo pipefail

if [ "${1:-}" != "--yes" ]; then
  echo "Usage: $0 --yes <backup-directory>" >&2
  exit 2
fi
BACKUP_PATH="${2:-}"
if [ -z "$BACKUP_PATH" ] || [ ! -f "$BACKUP_PATH/postgres.sql" ]; then
  echo "Backup directory not found or missing postgres.sql: $BACKUP_PATH" >&2
  exit 2
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE="$ROOT/deploy/docker-compose.yml"
COMPOSE_ARGS=(compose)
if [ -f "$ROOT/.env" ]; then
  COMPOSE_ARGS+=(--env-file "$ROOT/.env")
fi
COMPOSE_ARGS+=(-f "$COMPOSE")
TMP_TOMBSTONES="$(mktemp)"
trap 'rm -f "$TMP_TOMBSTONES"' EXIT

echo "[restore] Preserving current tombstones..."
docker "${COMPOSE_ARGS[@]}" exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "COPY data_tombstones TO STDOUT WITH CSV HEADER"' \
  > "$TMP_TOMBSTONES" 2>/dev/null || true

echo "[restore] Stopping application services..."
docker "${COMPOSE_ARGS[@]}" stop backend user-web admin-web >/dev/null 2>&1 || true

echo "[restore] Restoring PostgreSQL..."
docker "${COMPOSE_ARGS[@]}" exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"' >/dev/null
docker "${COMPOSE_ARGS[@]}" exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -f -' \
  < "$BACKUP_PATH/postgres.sql" >/dev/null

if [ -s "$TMP_TOMBSTONES" ]; then
  echo "[restore] Merging tombstones captured before restore..."
  docker "${COMPOSE_ARGS[@]}" exec -T postgres sh -c \
    'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "CREATE TEMP TABLE _tombs (id text, target_type text, target_id text, reason text, deleted_at timestamptz); COPY _tombs FROM STDIN WITH CSV HEADER; INSERT INTO data_tombstones (id, target_type, target_id, reason, deleted_at) SELECT id, target_type, target_id, reason, deleted_at FROM _tombs ON CONFLICT (target_type, target_id) DO UPDATE SET deleted_at = EXCLUDED.deleted_at;"' \
    < "$TMP_TOMBSTONES" >/dev/null 2>&1 || echo "[restore] warning: tombstone merge skipped" >&2
fi

if [ -f "$BACKUP_PATH/minio-data.tar.gz" ] && [ "${SKIP_MINIO:-0}" != "1" ]; then
  echo "[restore] Restoring MinIO data..."
  docker run --rm \
    -v "${MINIO_VOLUME:-email-agent-harness_minio-data}:/data" \
    -v "$(cd "$BACKUP_PATH" && pwd):/backup:ro" \
    pgvector/pgvector:pg16 \
    sh -c 'rm -rf /data/* && tar xzf /backup/minio-data.tar.gz -C /data' || echo "[restore] warning: MinIO restore failed" >&2
fi

echo "[restore] Starting backend and applying deletion tombstones..."
docker "${COMPOSE_ARGS[@]}" up -d postgres minio redis backend >/dev/null
sleep 3
docker "${COMPOSE_ARGS[@]}" exec -T backend python -m app.cli apply-tombstones
docker "${COMPOSE_ARGS[@]}" up -d user-web admin-web >/dev/null

echo "[restore] Done. Verify with deploy/scripts/healthcheck.sh"
