#!/usr/bin/env bash
# Rigenera requirements.lock (requirements.txt) e requirements-voice.lock (+ requirements-voice.txt):
# versioni fissate e hash SHA-256 per Linux, Windows e macOS, Python 3.10 e successivi (marcatori PEP 508).
# Serve uv (gratuito, MIT/Apache-2.0) SOLO qui; installazione e chiavetta usano pip --require-hashes.
# Le versioni già nel lock restano se ancora valide: niente aggiornamenti non richiesti.
#   ./aggiorna_lock.sh                      rigenera
#   ./aggiorna_lock.sh --upgrade-package X  aggiorna solo X (e ciò che serve)
# Poi: .venv/bin/python portable/build_usb.py --verifica-lock   e   pip-audit -r requirements-voice.lock
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "Manca uv. In un ambiente temporaneo: python3 -m venv /tmp/uv && /tmp/uv/bin/pip install uv && PATH=/tmp/uv/bin:\$PATH $0" >&2; exit 1; }
common=(--universal --python-version 3.10 --generate-hashes --annotation-style line --custom-compile-command ./aggiorna_lock.sh -q "$@")
uv pip compile requirements.txt -c requirements-constraints.txt "${common[@]}" -o requirements.lock
uv pip compile requirements.txt requirements-voice.txt -c requirements-constraints.txt -c requirements.lock "${common[@]}" -o requirements-voice.lock
echo "ok: requirements.lock ($(grep -c '==' requirements.lock) voci), requirements-voice.lock ($(grep -c '==' requirements-voice.lock) voci)"
