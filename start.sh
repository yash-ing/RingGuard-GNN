#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
uv sync --python 3.12 --extra dev
if [ ! -f data/workspace/metrics.json ] || [ "${1:-}" = '--retrain' ]; then uv run ringguard prepare; fi
(cd frontend && npm install --no-audit --no-fund && npm run build)
echo 'Open http://127.0.0.1:8000 (Ctrl+C to stop)'
exec uv run uvicorn app.api:app --host 127.0.0.1 --port 8000
