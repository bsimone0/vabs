#!/usr/bin/env bash
# setup_desktop.sh — icona sul desktop + voce nel menu applicazioni (+ scorciatoia da tastiera opzionale).
#
#   ./setup_desktop.sh                     crea il lanciatore dell'APP (finestra): è l'ingresso predefinito
#   ./setup_desktop.sh --client            l'icona apre l'app in modalità CLIENT (altro PC: si collega al V.A.B.S di un altro computer)
#   ./setup_desktop.sh --terminal          il lanciatore apre invece l'interfaccia a pannelli in un terminale (come prima)
#   ./setup_desktop.sh --classic           il lanciatore apre la modalità classica in un terminale
#   ./setup_desktop.sh --shortcut          aggiunge anche la scorciatoia globale Ctrl+Alt+J (XFCE)
#   ./setup_desktop.sh --remove            toglie tutto
#
# L'app si apre in una finestra nativa (pywebview; ripiego Chrome/Chromium/Edge/Brave in modalità app), senza terminale. Sul PC con
# V.A.B.S apre sempre questo PC. Clic destro sull'icona: "Terminale (pannelli)" · "Modalità classica" (e, col client, "Cambia PC"). Con --terminal/--classic il lanciatore apre un terminale
# (xfce4-terminal, altrimenti il predefinito) che esegue vabs-desktop.sh.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APPS="$DATA/applications"
ICON_DIR="$DATA/icons/hicolor/scalable/apps"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"; DESKTOP_DIR="${DESKTOP_DIR:-$HOME/Desktop}"
NAME="vabs.desktop"
MODE="--tui"; APP=1; SHORTCUT=0; REMOVE=0; CLIENT=0

for a in "$@"; do
  case "$a" in
    --classic)  MODE=""; APP=0 ;;
    --terminal) APP=0 ;;
    --client)   CLIENT=1 ;;
    --shortcut) SHORTCUT=1 ;;
    --remove)   REMOVE=1 ;;
    -h|--help)  sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "opzione sconosciuta: $a" >&2; exit 2 ;;
  esac
done

if [ "$REMOVE" -eq 1 ]; then
  rm -f "$APPS/$NAME" "$DESKTOP_DIR/$NAME" "$ICON_DIR/vabs.svg"
  command -v xfconf-query >/dev/null && xfconf-query -c xfce4-keyboard-shortcuts -p "/commands/custom/<Primary><Alt>j" -r 2>/dev/null || true
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
  echo "Rimosso."; exit 0
fi

[ -x "$HERE/vabs.sh" ] || { echo "Non trovo $HERE/vabs.sh: esegui prima ./setup.sh" >&2; exit 1; }
chmod +x "$HERE/vabs-desktop.sh"

# terminale: il comando da eseguire è l'ultimo argomento, senza virgolette annidate (-x/--/-e a seconda del terminale)
# (con l'app serve solo per le voci «Terminale» e «Classica» del clic destro: se manca, quelle voci non funzionano)
if command -v xfce4-terminal >/dev/null;     then TERM_CMD='xfce4-terminal --title=V.A.B.S -x'
elif command -v gnome-terminal >/dev/null;   then TERM_CMD='gnome-terminal --title=V.A.B.S --'
elif command -v konsole >/dev/null;          then TERM_CMD='konsole -e'
elif command -v x-terminal-emulator >/dev/null; then TERM_CMD='x-terminal-emulator -e'
elif [ "$APP" -eq 1 ]; then TERM_CMD="x-terminal-emulator -e"
else echo "Nessun emulatore di terminale trovato (installa xfce4-terminal)." >&2; exit 1; fi

# Exec= secondo la specifica freedesktop: l'eseguibile va tra virgolette e dentro le virgolette `"`, «$», «`» e «\» si proteggono con «\»,
# poi ogni «\» si raddoppia nel file; «%» diventa «%%». Così funziona anche una cartella con spazi o caratteri strani.
dq() {
  local s="$1"
  s="${s//%/%%}"
  s="${s//\\/\\\\\\\\}"
  s="${s//\"/\\\\\"}"
  s="${s//\$/\\\\\$}"
  s="${s//\`/\\\\\`}"
  printf '"%s"' "$s"
}
mkdir -p "$APPS" "$ICON_DIR"
cp "$HERE/assets/vabs.svg" "$ICON_DIR/vabs.svg"
LAUNCH="$TERM_CMD $(dq "$HERE/vabs-desktop.sh")"
TERM_LAUNCH="$LAUNCH"
if [ "$APP" -eq 1 ]; then LAUNCH="$(dq "$HERE/vabs.sh")"; MODE="--app"; [ "$CLIENT" -eq 1 ] && MODE="--app-client"; fi
CHANGE_ACTION=""; CHANGE_BLOCK=""
if [ "$CLIENT" -eq 1 ]; then CHANGE_ACTION="change;"; CHANGE_BLOCK="[Desktop Action change]
Name=Cambia il PC a cui collegarsi
Exec=$(dq "$HERE/vabs.sh") --app-cambia
"; fi

write_entry() {
  cat > "$1" <<DESK
[Desktop Entry]
Type=Application
Version=1.0
Name=V.A.B.S
GenericName=Assistente AI
Comment=Agente su API gratuite: app con finestra, voce, cronologia e lavori programmati
Exec=$LAUNCH $MODE
Icon=vabs
Terminal=false
Categories=Development;Utility;
Keywords=ai;agent;assistente;coding;
StartupNotify=true
StartupWMClass=vabs
Actions=${CHANGE_ACTION}resume;classic;

${CHANGE_BLOCK}
[Desktop Action resume]
Name=Terminale: riprendi l'ultima chat
Exec=$TERM_LAUNCH --tui --resume

[Desktop Action classic]
Name=Terminale: modalità classica
Exec=$TERM_LAUNCH
DESK
  chmod +x "$1"
}

write_entry "$APPS/$NAME"
if [ -d "$DESKTOP_DIR" ]; then
  write_entry "$DESKTOP_DIR/$NAME"
  # XFCE/Thunar: il lanciatore va marcato come attendibile, altrimenti chiede conferma a ogni apertura
  if command -v gio >/dev/null; then
    gio set "$DESKTOP_DIR/$NAME" metadata::trusted true 2>/dev/null || true
    gio set -t string "$DESKTOP_DIR/$NAME" metadata::xfce-exe-checksum "$(sha256sum "$DESKTOP_DIR/$NAME" | cut -d' ' -f1)" 2>/dev/null || true
  fi
fi
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t "$DATA/icons/hicolor" 2>/dev/null || true

if [ "$SHORTCUT" -eq 1 ]; then
  if command -v xfconf-query >/dev/null; then
    xfconf-query -c xfce4-keyboard-shortcuts -p "/commands/custom/<Primary><Alt>j" -n -t string -s "$LAUNCH $MODE" \
      && echo "Scorciatoia Ctrl+Alt+J creata."
  else
    echo "xfconf-query non disponibile: imposta tu la scorciatoia in Impostazioni → Tastiera → Scorciatoie applicazioni con:" >&2
    echo "  $LAUNCH $MODE" >&2
  fi
fi

echo "Fatto."
echo "  • Menu applicazioni: «V.A.B.S» (categoria Sviluppo)"
[ -d "$DESKTOP_DIR" ] && echo "  • Desktop: $DESKTOP_DIR/$NAME (se XFCE chiede conferma al primo avvio: «Consenti l'avvio»)"
echo "  • Cartella di partenza: la tua home (cambiala con  export VABS_DESKTOP_DIR=~/progetti  in ~/.profile)"
