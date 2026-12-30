#!/usr/bin/env bash
# vabs-install.sh — installa o aggiorna V.A.B.S su Linux (Debian, Ubuntu e derivate) e macOS con un file solo.
#   bash vabs-install.sh        chiede conferma, poi: git se manca, copia da GitHub in ~/vabs, setup.sh (pacchetti con hash verificati)
#   bash vabs-install.sh -y     non chiede conferma
set -euo pipefail
REPO="https://github.com/bsimone0/vabs.git"
say() { echo "[V.A.B.S] $*"; }
die() { say "$*" >&2; exit 1; }

[[ ${EUID} -ne 0 ]] || die "Non come root: lancialo col tuo utente. / Do not run as root."
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dest="$HOME/vabs"
[[ -f "$here/setup.sh" && -f "$here/main.py" ]] && dest="$here"

echo
echo "  V.A.B.S — installazione / setup"
echo "  Cartella / Folder:  $dest"
echo "  Installa i pacchetti di sistema che mancano (può chiedere la password di sudo)."
echo "  Installs the missing system packages (it may ask for your sudo password)."
echo
if [[ "${1:-}" != "-y" ]]; then
  read -r -p "  Continuo? s/N   Continue? y/N  " a || a=""
  [[ "$a" =~ ^[sSyY] ]] || { say "Annullato: non ho cambiato niente. / Cancelled: nothing was changed."; exit 2; }
fi

if ! command -v git >/dev/null; then
  if command -v apt-get >/dev/null; then sudo apt-get update && sudo apt-get install -y --no-install-recommends git
  elif command -v brew >/dev/null; then brew install git
  else die "Manca git: installalo e rilancia. / git is missing: install it and run this again."; fi
fi

if [[ -f "$dest/setup.sh" && -f "$dest/main.py" ]]; then
  if [[ -d "$dest/.git" && -d "$dest/.venv" ]]; then
    cd "$dest"; exec ./update.sh
  fi
elif [[ -e "$dest" && -n "$(ls -A "$dest" 2>/dev/null || echo file)" ]]; then
  die "$dest esiste già e contiene altro: non tocco niente. / already exists with other files: nothing was changed."
else
  say "Scarico V.A.B.S… / Downloading V.A.B.S…"
  git clone "$REPO" "$dest"
fi
cd "$dest"
bash ./setup.sh
say "Fatto: apri V.A.B.S dal menu delle applicazioni. / Done: open V.A.B.S from the applications menu."
