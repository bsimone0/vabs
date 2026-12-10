#!/bin/sh
# Linux / Android (Termux):  sh /percorso/vabs-usb/avvia.sh [--dir CARTELLA] [--online] [--keep]
PY=$(command -v python3 || command -v python)
[ -n "$PY" ] || { echo "Serve Python 3.10+ (Debian/Ubuntu: sudo apt install python3 python3-venv · Termux: pkg install python)"; exit 2; }
exec "$PY" "$(dirname "$0")/start.py" "$@"
