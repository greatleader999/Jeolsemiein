#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

if ! command -v docker >/dev/null 2>&1; then
  echo "[Error] Docker is not installed."
  exit 1
fi

echo "[1/2] Flushing PostgreSQL WAL buffers (CHECKPOINT)..."
docker compose exec -T postgres sh -c 'psql -U "${POSTGRES_USER:-jeolsemiein}" -d "${POSTGRES_DB:-jeolsemiein}" -c "CHECKPOINT;"' >/dev/null 2>&1 || true

echo "[2/2] Stopping Jeolsemiein containers (preserving database volume)..."
docker compose down

echo "Jeolsemiein Docker containers stopped safely. PostgreSQL volume (jeolsemiein_pg_data) is preserved."
