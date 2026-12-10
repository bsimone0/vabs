#!/usr/bin/env bash
# setup.sh — installazione per Debian 13 (Trixie). Idempotente. Uso: ./setup.sh [--no-apt]
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; N=$'\e[0m'
info() { echo "${G}[+]${N} $*"; }
warn() { echo "${Y}[!]${N} $*"; }
die()  { echo "${R}[x]${N} $*" >&2; exit 1; }

SKIP_APT=0
for a in "$@"; do
  case "$a" in
    --no-apt) SKIP_APT=1 ;;
    -h|--help) echo "Uso: ./setup.sh [--no-apt]"; exit 0 ;;
    *) die "Opzione sconosciuta: $a" ;;
  esac
done

if [[ -r /etc/os-release ]]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  [[ "${ID:-}" == "debian" ]] || warn "Sistema non Debian (${PRETTY_NAME:-?}): proseguo, ma gli script sono pensati per Debian 13."
  [[ "${VERSION_ID:-13}" == "13" ]] || warn "Versione Debian ${VERSION_ID:-?}: testato su 13 (Trixie)."
fi
[[ ${EUID} -eq 0 ]] && warn "Esecuzione come root sconsigliata: usa un utente normale (sudo verrà chiamato solo per apt)."

if [[ ${SKIP_APT} -eq 0 ]]; then
  SUDO=""; [[ ${EUID} -ne 0 ]] && SUDO="sudo"
  command -v apt-get >/dev/null || die "apt-get non trovato."
  info "Installo dipendenze di sistema (apt)..."
  ${SUDO} apt-get update
  ${SUDO} apt-get install -y --no-install-recommends python3 python3-venv python3-pip git ripgrep curl ca-certificates bubblewrap passt
else
  warn "--no-apt: salto l'installazione dei pacchetti di sistema."
fi

command -v python3 >/dev/null || die "python3 non trovato."
python3 - <<'PY' || die "Serve Python >= 3.10 (Debian 13 include 3.13)."
import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)
PY
python3 -c "import venv, ensurepip" 2>/dev/null || die "Manca python3-venv: sudo apt install python3-venv"

if [[ ! -d .venv ]]; then
  info "Creo il virtualenv .venv ..."
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
info "Installo le dipendenze Python (PEP 668: solo dentro il venv)..."
pip install --upgrade pip
if [[ -f requirements.lock ]] && pip install --require-hashes --no-deps -r requirements.lock; then
  info "Dipendenze installate alle versioni provate, hash SHA-256 verificati (requirements.lock)."
else
  warn "requirements.lock non installabile qui (Python fuori 3.10-3.13?): uso gli intervalli di requirements.txt, SENZA hash."
  pip install -r requirements.txt
fi

mkdir -p logs
if [[ ! -f .env ]]; then
  cp .env.example .env
  info "Creato .env da .env.example"
fi
chmod 600 .env
chmod +x setup.sh

info "RAM disponibile: $(free -m | awk '/^Mem:/ {print $7 " MB liberi su " $2 " MB"}')"
info "Self-test sanitizer..."
python -m vabs.sanitizer

echo
info "Setup completato. Prossimi passi:"
echo "   1) nano .env                        # incolla le API key (vedi README, sezione «Chiavi gratuite»)"
echo "   2) source .venv/bin/activate"
echo "   3) python -m vabs.llm_router --status"
echo "   4) python -m vabs.llm_router --ping    # verifica che le chiavi funzionino"
echo "   5) python -m vabs.llm_router --chat 'ciao' --task fast"
