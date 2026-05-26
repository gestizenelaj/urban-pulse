#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

"$PYTHON_BIN" src/process_data.py --limit 50000 --refresh
echo
echo "Starting dashboard at http://localhost:8765"
"$PYTHON_BIN" -m http.server 8765 -d dashboard

