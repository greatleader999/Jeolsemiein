#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ ! -f "$SCRIPT_DIR/jeolsemiein-erp/scripts/auto-install.mjs" ]]; then
  echo '[Error] The folder "jeolsemiein-erp" was not found next to this script.'
  echo 'Extract the whole ZIP file first, then run ./install.sh from the extracted folder.'
  exit 1
fi

if ! command -v node >/dev/null 2>&1; then
  echo '[Error] Node.js 18 or newer is required.'
  echo 'Install the LTS version from https://nodejs.org and run ./install.sh again.'
  exit 1
fi

cd "$SCRIPT_DIR/jeolsemiein-erp"
node scripts/auto-install.mjs "$@"
