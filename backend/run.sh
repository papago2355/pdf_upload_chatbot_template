#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -U pip
pip install -q -r requirements.txt

if [ -f .env ]; then
  set -a; source .env; set +a
fi

: "${BACKEND_HOST:=0.0.0.0}"
: "${BACKEND_PORT:=8100}"

exec uvicorn app.main:app --host "$BACKEND_HOST" --port "$BACKEND_PORT" --reload
