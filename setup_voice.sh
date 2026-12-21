#!/usr/bin/env bash
# setup_voice.sh — input vocale: registrazione dal microfono + trascrizione LOCALE e GRATUITA (faster-whisper).
#
#   ./setup_voice.sh                 installa faster-whisper nel venv e scarica il modello 'small' (una volta, ~0,5 GB)
#   VABS_WHISPER_SIZE=base ./setup_voice.sh      modello più leggero/veloce ('tiny' | 'base' | 'small'); 'medium' solo con 16 GB di RAM o più
#   ./setup_voice.sh --test          prova il microfono: parla, vedi la trascrizione
#
# Uso poi in V.A.B.S:  /voice  (modalità classica)  ·  F4 o /voice  (TUI). Si ferma da solo dopo ~1,4 s di silenzio.
# Alternativa a faster-whisper: whisper.cpp → in .env  VABS_WHISPER_MODEL=~/modelli/ggml-small.bin  (serve 'whisper-cli' nel PATH)
# oppure qualsiasi programma locale:  VABS_STT_CMD="mio-trascrittore {wav} {lang}"  (deve stampare il testo; poi /free confirm stt).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${VABS_PYTHON:-$HERE/.venv/bin/python}"
[ -x "$PY" ] || { echo "Non trovo il venv ($PY): esegui prima ./setup.sh" >&2; exit 1; }
SIZE="${VABS_WHISPER_SIZE:-small}"
cd "$HERE"
# La voce richiede Python 3.11+: su 3.10 il lock voce non c'è (servirebbe filelock 4.1.0, vulnerabile). Il resto di V.A.B.S
# funziona anche con 3.10. Controllo PRIMA di installare qualsiasi cosa (anche alsa-utils).
if ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "✗ La voce richiede Python 3.11 o più recente (qui: $("$PY" -c 'import platform; print(platform.python_version())'))." >&2
  echo "  Il programma base funziona normalmente con Python 3.10; per la voce ricrea il venv con Python 3.11+ (./setup.sh)." >&2
  exit 3
fi

if [ "${1:-}" = "--test" ]; then
  exec "$PY" - <<'PY'
import asyncio, sys, time
sys.path.insert(0, ".")
from vabs import voice
async def go():
    argv = voice.stt_cmd("it")
    print("🎤 parla ora… (si ferma dopo ~1,4 s di silenzio)", flush=True)
    wav = await voice.record()
    try:
        print("✓ registrato — trascrivo (la prima volta può richiedere qualche decina di secondi)…", flush=True)
        t = time.monotonic()
        text = await voice.transcribe(wav, "it", argv)
        print(f"→ {text}   ({time.monotonic() - t:.1f} s)")
    finally:
        wav.unlink(missing_ok=True)
try:
    asyncio.run(go())
except voice.VoiceError as e:
    print("✗", e); sys.exit(1)
PY
fi

echo "1/3  Registrazione: controllo che ci sia un programma per il microfono…"
if [[ "$(uname -s)" == "Darwin" ]]; then   # su macOS il microfono passa da ffmpeg (avfoundation)
  if ! command -v ffmpeg >/dev/null; then
    command -v brew >/dev/null || { echo "✗ Serve Homebrew (https://brew.sh) per installare ffmpeg." >&2; exit 1; }
    brew install ffmpeg
  fi
  echo "     ok: $(command -v ffmpeg)  (la prima volta macOS chiede il permesso al microfono per il Terminale)"
elif ! command -v arecord >/dev/null && ! command -v parecord >/dev/null && ! command -v pw-record >/dev/null; then
  echo "     Manca 'arecord'. Installo alsa-utils (serve sudo):"
  sudo apt-get install -y --no-install-recommends alsa-utils
fi
command -v arecord >/dev/null && echo "     ok: $(command -v arecord)" || true

echo "2/3  Installo faster-whisper e Vosk nel venv (gratuiti, open source)…"
[[ -f "$HERE/requirements-voice.lock" ]] || { echo "✗ manca requirements-voice.lock: senza hash verificati non installo niente (rigeneralo con ./aggiorna_lock.sh)." >&2; exit 1; }
if ! "$PY" -m pip install --quiet --require-hashes --no-deps -r "$HERE/requirements-voice.lock"; then
  echo "✗ requirements-voice.lock non si installa con questo Python/sistema. Non installo versioni senza hash." >&2
  echo "  Usa Python 3.11–3.13 su Linux, Windows o macOS supportati, oppure rigenera il lock con ./aggiorna_lock.sh." >&2
  exit 1
fi
echo "     versioni provate, hash SHA-256 verificati (requirements-voice.lock)"
if [[ "$(uname -s)" == "Darwin" ]]; then
  echo "     NOTA macOS: la parola di sveglia («agente svegliati») NON è ancora disponibile su Mac (la versione di vosk usata qui non ha il pacchetto macOS)."
  echo "     Usa il pulsante PARLA nell'app o il tasto/gesto di sistema; la trascrizione con faster-whisper funziona."
fi

echo "3/3  Scarico il modello '$SIZE' (una sola volta; poi funziona offline)…"
VABS_WHISPER_SIZE="$SIZE" "$PY" - <<'PY'
import os
from faster_whisper import WhisperModel
WhisperModel(os.environ["VABS_WHISPER_SIZE"], device="cpu", compute_type="int8")
print("     modello pronto")
PY

if [ "$SIZE" != "small" ]; then
  echo "     Ricorda di impostare in .env:  VABS_WHISPER_SIZE=$SIZE"
fi
echo
echo "Fatto. Prova il microfono con:  ./setup_voice.sh --test   (poi in V.A.B.S: /voice)"
echo "Se non senti nulla: 'alsamixer' (F6 = scheda, F4 = registrazione) o il mixer di XFCE."
