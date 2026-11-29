#!/usr/bin/env bash
set -euo pipefail
CODE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$CODE_DIR"
if [[ ! -x ".venv/bin/python" ]]; then
  echo "Ambiente local não configurado. Execute primeiro: bash code/scripts/setup.sh"
  exit 1
fi
if [[ ! -f "dist/index.html" ]]; then npm run build; fi
PYTHON=".venv/bin/python"
export LCR_INSTANCE_ID="$("$PYTHON" -c 'import secrets; print(secrets.token_hex(16))')"
export LCR_BUILD_ID="$(git rev-parse --short HEAD 2>/dev/null || cat BUILD_ID 2>/dev/null || true)"
export LCR_BUILD_ID="${LCR_BUILD_ID:-local}"
"$PYTHON" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765 --no-proxy-headers --no-access-log &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null || true; wait "$SERVER_PID" 2>/dev/null || true' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
healthy=false
for _ in {1..30}; do
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then break; fi
  if "$PYTHON" -c '
import json, os, urllib.request
try:
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:8765/api/health", timeout=0.5) as response:
        health = json.load(response)
    assert health["service"] == "lcr-research-hub" and health["status"] == "ok"
    assert health["instance"] == os.environ["LCR_INSTANCE_ID"]
except Exception:
    raise SystemExit(1)
'; then healthy=true; break; fi
  sleep 1
done
if [[ "$healthy" != true ]]; then
  echo "Falha ao iniciar o Research Hub. Verifique as mensagens acima e se a porta 8765 está livre."
  exit 1
fi
echo "LCR Research Hub disponível em http://127.0.0.1:8765"
if command -v xdg-open >/dev/null && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
  xdg-open http://127.0.0.1:8765 >/dev/null 2>&1 &
fi
wait "$SERVER_PID"
