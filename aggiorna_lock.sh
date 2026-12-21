#!/usr/bin/env bash
# Rigenera requirements.lock (requirements.txt), requirements-voice.lock (+ requirements-voice.txt) e requirements-app.lock (finestra nativa):
# versioni fissate e hash SHA-256 per Linux, Windows e macOS (marcatori PEP 508): base da Python 3.10, voce da 3.11.
# Serve uv (gratuito, MIT/Apache-2.0) SOLO qui; l'installazione (setup.sh, install.ps1) usa pip --require-hashes.
# Le versioni già nel lock restano se ancora valide: niente aggiornamenti non richiesti.
#   ./aggiorna_lock.sh                      rigenera
#   ./aggiorna_lock.sh --upgrade-package X  aggiorna solo X (e ciò che serve)
# Poi: pip-audit -r requirements.lock   e   pip-audit -r requirements-voice.lock   e   pip-audit -r requirements-app.lock
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "Manca uv. In un ambiente temporaneo: python3 -m venv /tmp/uv && /tmp/uv/bin/pip install uv && PATH=/tmp/uv/bin:\$PATH $0" >&2; exit 1; }
common=(--universal --generate-hashes --annotation-style line --custom-compile-command ./aggiorna_lock.sh -q "$@")
uv pip compile requirements.txt -c requirements-constraints.txt --python-version 3.10 "${common[@]}" -o requirements.lock
# Voce: solo Python 3.11+ (su 3.10 servirebbe filelock 4.1.0, vulnerabile e senza correzioni per 3.10)
uv pip compile requirements.txt requirements-voice.txt -c requirements-constraints.txt -c requirements.lock --python-version 3.11 "${common[@]}" -o requirements-voice.lock
! grep -q "python_full_version < '3.11'" requirements-voice.lock || { echo "requirements-voice.lock ha voci per Python 3.10" >&2; exit 1; }
# App desktop (pywebview): opzionale, a parte, così un problema di compilazione di PyGObject non tocca l'installazione base
uv pip compile requirements-app.txt -c requirements-constraints.txt -c requirements.lock --python-version 3.10 "${common[@]}" -o requirements-app.lock
# uv (installatore veloce, opzionale): fissato con hash come tutto il resto (una sola cartella temporanea, tolta a fine; niente percorsi locali nel lock)
uvtmp="$(mktemp -d)"; trap 'rm -rf "$uvtmp"' EXIT
printf 'uv\n' > "$uvtmp/uv.in"
{ echo "# uv (installatore veloce, opzionale) con SHA-256: setup.sh / install.ps1. Rigenerato da ./aggiorna_lock.sh"; \
  uv pip compile "$uvtmp/uv.in" --python-version 3.10 --universal --generate-hashes --no-annotate --no-header -q; } > requirements-uv.lock
echo "ok: requirements.lock ($(grep -c '==' requirements.lock) voci), requirements-voice.lock ($(grep -c '==' requirements-voice.lock) voci)"
