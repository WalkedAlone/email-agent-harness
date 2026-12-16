#!/usr/bin/env bash
# Pre-flight integrity/configuration checks before production cutover.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
FAILED=0
if [ ! -f .env ]; then
  echo "[verify] FAIL: .env is missing" >&2
  exit 1
fi
if grep -q '^HARNESS_SECRET_KEY=dev-insecure' .env || grep -q '^HARNESS_SECRET_KEY=change-me' .env; then
  echo "[verify] FAIL: HARNESS_SECRET_KEY is still a default value" >&2
  FAILED=1
else
  echo "[verify] OK: secret key customized"
fi
if grep -q '^HARNESS_MASTER_KEY=$' .env; then
  echo "[verify] FAIL: HARNESS_MASTER_KEY is empty (required to encrypt credentials)" >&2
  FAILED=1
else
  echo "[verify] OK: master key configured"
fi
if grep -q '^HARNESS_APP_ENV=production' .env; then
  echo "[verify] OK: production environment"
else
  echo "[verify] WARN: HARNESS_APP_ENV is not production"
fi
if [ "$FAILED" -ne 0 ]; then
  echo "[verify] Verification failed; fix .env before deployment." >&2
  exit 1
fi
echo "[verify] Configuration checks passed."
