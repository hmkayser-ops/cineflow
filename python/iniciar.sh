#!/bin/sh
set -e
cd "$(dirname "$0")"
command -v python3 >/dev/null 2>&1 || { echo "Instale Python 3.10 ou superior."; exit 1; }
[ -d .venv ] || python3 -m venv .venv
./.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
./.venv/bin/python dados_demo.py
echo "CineFlow em http://127.0.0.1:5000 - Ctrl+C para parar."
if command -v open >/dev/null 2>&1; then
  ( sleep 2; open http://127.0.0.1:5000 ) &
elif command -v xdg-open >/dev/null 2>&1; then
  ( sleep 2; xdg-open http://127.0.0.1:5000 ) &
fi
exec ./.venv/bin/python app.py
