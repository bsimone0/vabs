#!/bin/sh
# macOS: doppio clic nel Finder, oppure  sh /Volumes/<CHIAVETTA>/vabs-usb/avvia.command [--dir CARTELLA] [--online] [--keep]
# Il Python di sistema del Mac (/usr/bin/python3) è troppo vecchio (3.9) e, senza gli Strumenti da riga di comando,
# apre una finestra d'installazione: lo saltiamo e cerchiamo un Python 3.10+ (python.org o Homebrew).
DIR=$(cd "$(dirname "$0")" && pwd)
MIN=${VABS_MIN_PY:-10}
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 \
         /Library/Frameworks/Python.framework/Versions/3.1[0-9]/bin/python3; do
  p=$(command -v "$c" 2>/dev/null) || continue
  [ "$p" = "/usr/bin/python3" ] && continue
  "$p" -c "import sys; sys.exit(0 if sys.version_info >= (3, $MIN) else 1)" 2>/dev/null && { PY=$p; break; }
done
if [ -z "$PY" ]; then
  echo "Serve Python 3.$MIN o più recente: scaricalo da https://www.python.org/downloads/macos/ e installalo,"
  echo "poi riapri questo file. (Il Python di sistema del Mac è troppo vecchio.)"
  exit 2
fi
exec "$PY" "$DIR/${VABS_SCRIPT:-start.py}" "$@"
