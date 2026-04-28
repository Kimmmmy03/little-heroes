#!/usr/bin/env bash
# Boot the backend (FastAPI) and frontend (Streamlit).
# Usage:
#   ./run.sh             # both
#   ./run.sh backend     # backend only
#   ./run.sh frontend    # frontend only (assumes backend already running)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# Activate venv if present (Windows: venv/Scripts, Unix: venv/bin)
if [ -x "venv/Scripts/python.exe" ]; then
    PY="venv/Scripts/python.exe"
elif [ -x "venv/bin/python" ]; then
    PY="venv/bin/python"
else
    PY="python"
fi

if [ ! -f .env ]; then
    echo "⚠️  No .env found. Copy .env.example to .env and fill in your API keys."
    exit 1
fi

# Windows consoles default to cp1252 — backend uses emoji prints. Force UTF-8.
export PYTHONIOENCODING="${PYTHONIOENCODING:-utf-8}"

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-8501}"

start_backend() {
    echo "🚀 Starting backend on :$BACKEND_PORT..."
    "$PY" -m uvicorn backend.main:app --reload --host 127.0.0.1 --port "$BACKEND_PORT"
}

start_frontend() {
    echo "🎨 Starting Streamlit on :$FRONTEND_PORT..."
    "$PY" -m streamlit run frontend/app.py --server.port "$FRONTEND_PORT"
}

start_both() {
    echo "🚀 Starting backend on :$BACKEND_PORT (background)..."
    "$PY" -m uvicorn backend.main:app --reload --host 127.0.0.1 --port "$BACKEND_PORT" &
    BACKEND_PID=$!
    trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT INT TERM

    # Wait until /health responds
    echo "⏳ Waiting for backend..."
    for _ in $(seq 1 60); do
        if curl -fsS "http://127.0.0.1:$BACKEND_PORT/health" >/dev/null 2>&1; then
            echo "✅ Backend up"
            break
        fi
        sleep 1
    done

    start_frontend
}

case "${1:-both}" in
    backend)  start_backend ;;
    frontend) start_frontend ;;
    both|"")  start_both ;;
    *)        echo "Usage: $0 [backend|frontend|both]" ; exit 2 ;;
esac
