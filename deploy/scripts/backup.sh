#!/usr/bin/env bash
# Backup PostgreSQL, MinIO data, and deletion tombstones.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE="$ROOT/deploy/docker-compose.yml"
BACKUP_DIR="${BACKUP_DIR:-$ROOT/backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TARGET="$BACKUP_DIR/$TIMESTAMP"
RETENTION_DAYS="${HARNESS_BACKUP_RETENTION_DAYS:-30}"

if [ -f "$ROOT/.env" ]; then
  RETENTION_DAYS="$(grep -E '^HARNESS_BACKUP_RETENTION_DAYS=' "$ROOT/.env" | tail -n1 | cut -d= -f2- | tr -d '\r' || true)"
  RETENTION_DAYS="${RETENTION_DAYS:-30}"
fi

COMPOSE_ARGS=(compose)
if [ -f "$ROOT/.env" ]; then
  COMPOSE_ARGS+=(--env-file "$ROOT/.env")
fi
COMPOSE_ARGS+=(-f "$COMPOSE")

mkdir -p "$TARGET"

echo "[backup] Dumping PostgreSQL..."
docker "${COMPOSE_ARGS[@]}" exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=plain --no-owner' \
  > "$TARGET/postgres.sql"

echo "[backup] Exporting tombstones..."
docker "${COMPOSE_ARGS[@]}" exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "COPY data_tombstones TO STDOUT WITH CSV HEADER"' \
  > "$TARGET/tombstones.csv" 2>/dev/null || true

if [ "${SKIP_MINIO:-0}" != "1" ]; then
  echo "[backup] Archiving MinIO data volume..."
  docker run --rm \
    -v "${MINIO_VOLUME:-email-agent-harness_minio-data}:/data:ro" \
    -v "$TARGET:/backup" \
    pgvector/pgvector:pg16 \
    tar czf /backup/minio-data.tar.gz -C /data . || echo "[backup] warning: MinIO archive failed; skipped" >&2
fi

cat > "$TARGET/manifest.json" <<EOF
{
  "created_at": "$TIMESTAMP",
  "app_version": "${HARNESS_APP_VERSION:-unknown}",
  "files": ["postgres.sql", "tombstones.csv", "minio-data.tar.gz"],
  "retention_days": $RETENTION_DAYS
}
EOF

if command -v sha256sum >/dev/null 2>&1; then
  (cd "$TARGET" && sha256sum postgres.sql tombstones.csv minio-data.tar.gz 2>/dev/null > checksums.sha256 || true)
fi

if [ "$RETENTION_DAYS" -gt 0 ] 2>/dev/null; then
  find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -name '20*' -mtime +"$RETENTION_DAYS" -exec rm -rf {} + 2>/dev/null || true
fi

echo "[backup] Done: $TARGET"
