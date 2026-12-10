#!/bin/sh
# macOS: TELECOMANDO (usa il V.A.B.S del PC di casa via Tailscale). Doppio clic nel Finder.
VABS_MIN_PY=8 VABS_SCRIPT=remoto.py exec /bin/sh "$(cd "$(dirname "$0")" && pwd)/avvia.command" "$@"
