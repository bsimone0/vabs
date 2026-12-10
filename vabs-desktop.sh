#!/usr/bin/env bash
# vabs-desktop.sh — avvio dal desktop/menu: parte dalla cartella VABS_DESKTOP_DIR (default: la tua home).
# Se V.A.B.S esce con un errore la finestra resta aperta, così puoi leggerlo.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${VABS_DESKTOP_DIR:-$HOME}" || cd "$HOME" || exit 1
"$HERE/vabs.sh" "$@"
rc=$?
if [ "$rc" -ne 0 ]; then
  echo
  echo "V.A.B.S è terminato con codice $rc (3 = bloccato dal controllo 'solo gratuito': usa  vabs --free)."
  read -r -p "Premi Invio per chiudere… " _
fi
exit "$rc"
