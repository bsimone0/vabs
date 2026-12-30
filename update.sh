#!/usr/bin/env bash
# update.sh — aggiorna V.A.B.S su Linux: git pull --ff-only, poi dipendenze Python con hash (niente sudo).
# Si ferma senza toccare niente se ci sono modifiche locali o se il pull non è un avanzamento semplice.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
[[ -d .git ]] || { echo "✗ serve una copia presa con git clone (qui manca .git)"; exit 1; }
if [[ "$(git status --porcelain --untracked-files=no)" == " M providers.json" ]]; then   # modelli cambiati dall'app con una versione vecchia
  PY=.venv/bin/python; [[ -x "$PY" ]] || PY=python3
  echo "i modelli scelti da te passano in providers.local.json:"
  "$PY" -m vabs.providers --sposta || { echo "✗ non riesco a spostarli: niente è stato cambiato"; exit 1; }
fi
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || { echo "✗ modifiche locali non salvate: salvale o annullale prima"; exit 1; }
git pull --ff-only || { echo "✗ git pull non riuscito: niente è stato cambiato"; exit 1; }
[[ -x .venv/bin/python ]] || { echo "✗ manca .venv: prima installa con ./setup.sh"; exit 1; }
.venv/bin/python -m pip install -q --disable-pip-version-check --require-hashes --no-deps -r requirements-pip.lock
.venv/bin/python -m pip install -q --disable-pip-version-check --require-hashes --no-deps -r requirements.lock
if [[ -f requirements-voice.lock ]] && .venv/bin/python -c "import faster_whisper" 2>/dev/null; then   # voce già installata
  .venv/bin/python -m pip install -q --disable-pip-version-check --require-hashes --no-deps -r requirements-voice.lock
fi
if [[ -f requirements-app.lock ]] && .venv/bin/python -c "import webview" 2>/dev/null; then   # finestra nativa già installata
  .venv/bin/python -m pip install -q --disable-pip-version-check --require-hashes --no-deps -r requirements-app.lock || echo "! finestra nativa non aggiornata (resta la versione attuale)"
fi
.venv/bin/python main.py --diagnostica
