#!/bin/sh
set -e
cd "$(dirname "$0")"
printf 'Feche o servidor antes de continuar. Recriar dados? (s/N): '
read -r resposta
[ "$resposta" = "s" ] || [ "$resposta" = "S" ] || exit 0
[ -d .venv ] || python3 -m venv .venv
./.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
./.venv/bin/python dados_demo.py --resetar
