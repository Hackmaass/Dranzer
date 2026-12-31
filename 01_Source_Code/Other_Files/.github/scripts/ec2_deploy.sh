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
  # A clean-up may have removed the image under the running container: try its name, then go on without a copy.
  SAVED=false
  for FIELD in '{{.Image}}' '{{.Config.Image}}'; do
    RUNNING_IMAGE="$($DOCKER inspect -f "$FIELD" nivaran-backend 2>/dev/null)" || continue
    if $DOCKER tag "$RUNNING_IMAGE" nivaran-backend:previous 2>/dev/null; then
      SAVED=true
      break
    fi
  done
  [ "$SAVED" = "true" ] || echo "::warning::The running version could not be kept. To go back, revert the commit on main."
  sed -i 's/\r$//' .github/scripts/prepare_env.sh
  # Until the new settings are checked, any failure puts the old .env back: the old version keeps running with it.
  cp -p .env .env.before-deploy.local
  trap 'mv -f .env.before-deploy.local .env' EXIT
  bash .github/scripts/prepare_env.sh .env
  $DC build backend
  # Stop here, with the old version still serving, if this server's .env is not ready for the new code.
  $DC run --rm -T --no-deps backend uv run --no-sync python -c \
    "from app.config import Settings; Settings().validate_security_config(); print('settings OK')"
  trap - EXIT
  rm -f .env.before-deploy.local
  # A private copy of the database first. The migrations only add things, so a failed copy is a warning.
  BACKUP="$HOME/takrarsathi-$(date +%F-%H%M%S).dump"
  if (umask 077; timeout 300 $DOCKER run --rm --network host --env-file .env postgres:17-alpine sh -c \
    'url=$(printf %s "$DATABASE_URL" | tr -d "\042\047"); exec pg_dump "$url" --no-owner -Fc' > "$BACKUP" 2>/dev/null) \
    && [ -s "$BACKUP" ]; then
    echo "database copy saved ($(du -h "$BACKUP" | cut -f1))"
  else
    rm -f "$BACKUP"
    echo "::warning::The database copy could not be made. The migrations only add tables and columns, so the deploy continues."
  fi
  $DC run --rm -T --no-deps backend uv run --no-sync python scripts/run_migrations.py
  $DC up -d --no-deps backend
  # The real server is already running, so nothing about the demo can stop it.
  $DC up -d --build --no-deps demo || echo "::warning::The demo server did not start. The real one is not affected."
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
