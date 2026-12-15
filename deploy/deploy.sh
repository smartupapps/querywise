#!/usr/bin/env bash
# Run on the server: ./deploy/deploy.sh  (pulls main, rebuilds, restarts)
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
cd deploy
[ -f .env ] || { echo "Create deploy/.env from deploy/.env.example first"; exit 1; }
docker compose up -d --build
docker compose ps
