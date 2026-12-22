#!/usr/bin/env bash
# Creates a virtualenv on first run, installs requirements, starts HarmonyHub.
# Any arguments are passed through: ./run.sh --demo, ./run.sh --port /dev/ttyUSB0
set -e
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
    PY=$(command -v python3.12 || command -v python3.11 || command -v python3)
    echo "Creating virtualenv with $PY ..."
    "$PY" -m venv .venv
    .venv/bin/pip install --upgrade pip >/dev/null
fi

if [ requirements.txt -nt .venv/.installed ] || [ ! -f .venv/.installed ]; then
    echo "Installing requirements ..."
    .venv/bin/pip install -r requirements.txt
    touch .venv/.installed
fi

exec .venv/bin/python main.py "$@"
