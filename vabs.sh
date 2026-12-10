#!/usr/bin/env bash
# Launcher: usa sempre il venv del progetto e lascia invariata la cartella corrente (l'agente lavora lì).
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/.venv/bin/python" "$HERE/main.py" "$@"
