#!/usr/bin/env bash
# uninstall.sh — disinstalla V.A.B.S da Linux (utente corrente, senza sudo).
#   ./uninstall.sh              ferma e toglie servizi utente, avvii automatici, collegamenti, .venv e log
#   ./uninstall.sh --purge-data anche i dati (~/.local/share/vabs: chat, memoria, vault), con conferma
# Non tocca mai .env (le tue chiavi), il codice, ~/vabs-vault (note) né Ollama/servizi di sistema.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG="${XDG_CONFIG_HOME:-$HOME/.config}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/vabs"
PURGE=0
[[ "${1:-}" == "--purge-data" ]] && PURGE=1

units=()
for f in "$CFG"/systemd/user/vabs-web.service "$CFG"/systemd/user/vabs-web.socket "$CFG"/systemd/user/vabs-wake.service \
         "$CFG"/systemd/user/vabs-job-*.service "$CFG"/systemd/user/vabs-job-*.timer; do
  [[ -e "$f" ]] && units+=("$(basename "$f")")
done
if ((${#units[@]})) && command -v systemctl >/dev/null; then
  systemctl --user disable --now "${units[@]}" >/dev/null 2>&1 || true
  for u in "${units[@]}"; do rm -f -- "$CFG/systemd/user/$u"; echo "tolto servizio $u"; done
  systemctl --user daemon-reload || true
fi
desk="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
for f in "$CFG/autostart/vabs.desktop" "$CFG/autostart/vabs-wake.desktop" "$desk/vabs.desktop"; do
  [[ -e "$f" ]] && rm -f -- "$f" && echo "tolto $f"
done
if [[ "$(uname -s)" == "Darwin" ]]; then   # agenti launchd (lavori, avvio all'accesso, voce, app web)
  for f in "$HOME/Library/LaunchAgents"/com.vabs.*.plist; do
    [[ -e "$f" ]] || continue
    launchctl bootout "gui/$(id -u)/$(basename "$f" .plist)" >/dev/null 2>&1 || true
    rm -f -- "$f" && echo "tolto $f"
  done
  [[ -d "$HOME/Applications/V.A.B.S.app" ]] && rm -rf -- "$HOME/Applications/V.A.B.S.app" && echo "tolta l'app V.A.B.S"
  [[ -e "$HOME/Desktop/V.A.B.S.command" ]] && rm -f -- "$HOME/Desktop/V.A.B.S.command" && echo "tolto il collegamento sul desktop"
fi
for d in "$ROOT/.venv" "$ROOT/logs"; do
  [[ -d "$d" ]] && rm -rf -- "$d" && echo "tolto $d"
done
if ((PURGE)) && [[ -d "$DATA" ]]; then
  read -r -p "Cancellare TUTTI i dati di V.A.B.S in $DATA (chat, memoria, vault)? [s/N] " a
  if [[ "$a" =~ ^(s|si|sì|y|yes)$ ]]; then rm -rf -- "$DATA"; echo "tolto $DATA"; else echo "dati lasciati in $DATA"; fi
elif [[ -d "$DATA" ]]; then
  echo "dati lasciati in $DATA (per toglierli: --purge-data)"
fi
echo "fatto. Restano il codice e .env in $ROOT"
