#!/usr/bin/env bash
# Linux/macOS equivalent of start_agent.bat — activates the venv, starts the
# local web server, and opens your browser to the chat page automatically.
set -e
cd "$(dirname "$0")/.."

if [ ! -f ".venv/bin/activate" ]; then
    echo ""
    echo "It looks like setup hasn't run yet."
    echo "Create a virtual environment and install dependencies first:"
    echo "  python3 -m venv .venv && source .venv/bin/activate"
    echo "  pip install -r requirements.txt -r requirements-dev.txt"
    echo ""
    exit 1
fi

source .venv/bin/activate

( sleep 3
  if command -v xdg-open >/dev/null 2>&1; then xdg-open http://127.0.0.1:8765
  elif command -v open >/dev/null 2>&1; then open http://127.0.0.1:8765
  fi
) &

echo ""
echo "Starting Local Dev Agent... your browser should open automatically."
echo "Keep this terminal open while you use the agent. Press Ctrl+C to stop."
echo ""

python -m uvicorn agent.server:app --host 127.0.0.1 --port 8765
