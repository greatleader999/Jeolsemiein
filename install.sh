#!/usr/bin/env bash
set -euo pipefail

if ! command -v node >/dev/null 2>&1; then
  echo "[안내] Node.js 18 이상이 필요합니다. https://nodejs.org 에서 설치 후 다시 실행해 주세요."
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/jeolsemiein-erp"
node scripts/auto-install.mjs "$@"
