#!/bin/sh
# Telecomando: usa il V.A.B.S del PC di casa via Tailscale (Linux/macOS):  sh /percorso/vabs-usb/remoto.sh
PY=$(command -v python3 || command -v python)
[ -n "$PY" ] || { echo "Serve Python 3 (Debian/Ubuntu: sudo apt install python3). In alternativa apri dal browser l'indirizzo del PC (vedi LEGGIMI.txt)."; exit 2; }
exec "$PY" "$(dirname "$0")/remoto.py" "$@"
