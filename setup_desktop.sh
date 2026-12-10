#!/usr/bin/env bash
# setup_desktop.sh — icona sul desktop + voce nel menu applicazioni (+ scorciatoia da tastiera opzionale).
#
#   ./setup_desktop.sh                     crea il lanciatore (interfaccia a pannelli)
#   ./setup_desktop.sh --classic           il lanciatore apre la modalità classica invece della TUI
#   ./setup_desktop.sh --shortcut          aggiunge anche la scorciatoia globale Ctrl+Alt+J (XFCE)
#   ./setup_desktop.sh --remove            toglie tutto
#
# Il lanciatore apre un terminale (xfce4-terminal, altrimenti il terminale predefinito) che esegue vabs-desktop.sh.
# Clic destro sull'icona: "Riprendi l'ultima chat" · "Modalità classica".
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APPS="$DATA/applications"
ICON_DIR="$DATA/icons/hicolor/scalable/apps"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"; DESKTOP_DIR="${DESKTOP_DIR:-$HOME/Desktop}"
NAME="vabs.desktop"
MODE="--tui"; SHORTCUT=0; REMOVE=0

for a in "$@"; do
  case "$a" in
    --classic)  MODE="" ;;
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
if command -v xfce4-terminal >/dev/null;     then TERM_CMD='xfce4-terminal --title=V.A.B.S -x'
elif command -v gnome-terminal >/dev/null;   then TERM_CMD='gnome-terminal --title=V.A.B.S --'
elif command -v konsole >/dev/null;          then TERM_CMD='konsole -e'
elif command -v x-terminal-emulator >/dev/null; then TERM_CMD='x-terminal-emulator -e'
else echo "Nessun emulatore di terminale trovato (installa xfce4-terminal)." >&2; exit 1; fi

mkdir -p "$APPS" "$ICON_DIR"
cp "$HERE/assets/vabs.svg" "$ICON_DIR/vabs.svg"
LAUNCH="$TERM_CMD \"$HERE/vabs-desktop.sh\""

write_entry() {
  cat > "$1" <<DESK
[Desktop Entry]
Type=Application
Version=1.0
Name=V.A.B.S
GenericName=Agente AI da terminale
Comment=Agente di coding su API gratuite (solo gratuito, con cronologia e lavori programmati)
Exec=$LAUNCH $MODE
Icon=vabs
Terminal=false
Categories=Development;Utility;
Keywords=ai;agent;assistente;coding;
StartupNotify=true
Actions=resume;classic;

[Desktop Action resume]
Name=Riprendi l'ultima chat
Exec=$LAUNCH $MODE --resume

[Desktop Action classic]
Name=Modalità classica (senza pannelli)
Exec=$LAUNCH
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
