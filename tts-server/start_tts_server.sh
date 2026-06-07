#!/usr/bin/env bash
set -euo pipefail

cd "$HOME/Style-Bert-VITS2-API"
source "$HOME/.venv/bin/activate"

# Launch FastAPI on configured port
exec python server_fastapi.py
