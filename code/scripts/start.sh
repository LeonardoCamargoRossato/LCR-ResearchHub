#!/usr/bin/env bash
set -euo pipefail
CODE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$CODE_DIR"
if [[ ! -x ".venv/bin/python" ]]; then
  echo "Ambiente local não configurado. Execute primeiro: bash code/scripts/setup.sh"
  exit 1
fi
. .venv/bin/activate
if [[ ! -d "dist" ]]; then npm run build; fi
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765 &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null || true' EXIT
for _ in {1..30}; do
  if curl -fsS http://127.0.0.1:8765/api/health >/dev/null; then break; fi
  sleep 1
done
if command -v xdg-open >/dev/null; then xdg-open http://127.0.0.1:8765 >/dev/null 2>&1 || true; fi
echo "LCR Research Hub disponível em http://127.0.0.1:8765"
wait "$SERVER_PID"
