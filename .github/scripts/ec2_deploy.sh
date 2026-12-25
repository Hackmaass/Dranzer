#!/usr/bin/env bash
set -euo pipefail

REBUILD_BACKEND="${1:-true}"
REBUILD_WEB="${2:-true}"
export VITE_API_BASE_URL="${3:-https://nivaran.3.105.246.159.sslip.io}"

cd ~/Hackfusion-4.0

if docker info >/dev/null 2>&1; then
  DOCKER="docker"
else
  DOCKER="sudo -n docker"
fi
DC="$DOCKER compose"

if [ "$REBUILD_BACKEND" = "true" ]; then
  echo "=== Rebuilding backend & applying idempotent SQL migrations ==="
  # Keep the running version so it can be restored without a rebuild (docs/harness/DEPLOY.md).
  if RUNNING_IMAGE="$($DOCKER inspect -f '{{.Image}}' nivaran-backend 2>/dev/null)"; then
    $DOCKER tag "$RUNNING_IMAGE" nivaran-backend:previous
  fi
  $DC build backend
  # Stop here, with the old version still serving, if this server's .env is not ready for the new code.
  $DC run --rm -T --no-deps backend uv run --no-sync python -c \
    "from app.config import Settings; Settings().validate_security_config(); print('settings OK')"
  $DC run --rm -T --no-deps backend uv run --no-sync python scripts/run_migrations.py
  $DC up -d --no-deps backend
else
  echo "=== Skipping backend Docker rebuild (no backend/data/database changes) ==="
fi

if [ "$REBUILD_WEB" = "true" ]; then
  echo "=== Rebuilding EC2 admin-web fallback mirror ==="
  $DC up -d --build --no-deps admin-web
else
  echo "=== Skipping EC2 admin-web rebuild (Vercel serves primary frontend) ==="
fi

echo "=== Pruning stale Docker images & build cache (>7d) to protect 19 GB EC2 disk ==="
$DOCKER image prune -f
$DOCKER builder prune -af --filter "until=168h"
$DC ps
