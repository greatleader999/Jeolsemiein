#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

if ! command -v docker >/dev/null 2>&1; then
  echo "[Error] Docker is not installed."
  exit 1
fi

if [[ ! -f .env && -f .env.example ]]; then
  cp .env.example .env
fi

echo "[1/3] Starting PostgreSQL + Jeolsemiein..."
docker compose up -d --build

echo "[2/3] Waiting for http://localhost:8000/api/health ..."
for _ in $(seq 1 30); do
  if curl -fsS http://localhost:8000/api/health >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

echo "[3/3] Ready at http://localhost:8000"
if command -v open >/dev/null 2>&1; then
  open http://localhost:8000 || true
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open http://localhost:8000 || true
fi
