#!/usr/bin/env bash
set -euo pipefail
CODE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$CODE_DIR"
command -v python3 >/dev/null || { echo "Python 3 é necessário."; exit 1; }
command -v npm >/dev/null || { echo "Node.js/npm são necessários."; exit 1; }
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
npm install
export VITE_BUILD_ID="$(git rev-parse --short HEAD 2>/dev/null || cat BUILD_ID 2>/dev/null || true)"
npm run build
mkdir -p data exports
echo "Configuração concluída. Execute: bash code/scripts/start.sh"
