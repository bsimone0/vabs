"""
vabs/stt_helper.py — Trascrizione locale con faster-whisper:   python -m vabs.stt_helper file.wav [lingua]

Stampa il testo su stdout. Il modello (VABS_WHISPER_SIZE: tiny/base/small/medium, default small) si scarica una sola volta da
Hugging Face (gratis) e poi funziona offline. Gira in un processo separato: la RAM (~0,5 GB per 'small' in int8) torna libera
appena finisce. Su 8 GB di RAM usa 'small' o 'base'; 'medium' è troppo pesante.

DECODIFICA: i WAV registrati da V.A.B.S sono già PCM 16 bit, 16 kHz, mono, quindi vengono letti qui con la libreria standard e
passati a faster-whisper come array numpy. Così non si usa PyAV per decodificare il file (le versioni di faster-whisper e di PyAV
possono essere incompatibili: errore "open() got an unexpected keyword argument 'metadata_errors'"). Un file in altro formato
viene passato per percorso (in quel caso serve un PyAV compatibile: pip install -U av).

NIENTE RETE A OGNI AVVIO: faster-whisper, anche con il modello già in cache, di norma interroga Hugging Face a ogni caricamento;
se la rete è lenta/bloccata (IPv6, DNS, proxy) il processo resta fermo a lungo senza dire nulla. Qui si prova PRIMA solo la cache
(local_files_only) e si scarica solo se il modello manca. Lo stato di ogni fase va su stderr ("[stt] ..."): se la trascrizione si
blocca, il messaggio d'errore di V.A.B.S dice in quale fase. Prova a mano:  python -m vabs.stt_helper /tmp/t.wav it
"""
from __future__ import annotations

import os
import sys
import time
import wave
from typing import Any

# Timeout di rete brevi e niente telemetria: devono essere impostati PRIMA di importare huggingface_hub / faster_whisper.
for _k, _v in (("HF_HUB_ETAG_TIMEOUT", "10"), ("HF_HUB_DOWNLOAD_TIMEOUT", "60"), ("HF_HUB_DISABLE_TELEMETRY", "1")):
    os.environ.setdefault(_k, _v)

_T0 = time.monotonic()


def log(msg: str) -> None:
    print(f"[stt {time.monotonic() - _T0:5.1f}s] {msg}", file=sys.stderr, flush=True)


def load_model(WhisperModel: Any, size: str) -> Any:
    """Prima SOLO dalla cache locale (nessuna rete); se il modello non c'è ancora, lo scarica (una volta)."""
    kw = dict(device="cpu", compute_type="int8", cpu_threads=min(4, os.cpu_count() or 2))
    try:
        m = WhisperModel(size, local_files_only=True, **kw)
        log(f"modello '{size}' caricato dalla cache")
        return m
    except Exception as e:  # noqa: BLE001  (non in cache, o cache incompleta)
        log(f"modello '{size}' non in cache ({type(e).__name__}): lo scarico (una volta, ~0,5 GB per 'small')")
    m = WhisperModel(size, **kw)
    log(f"modello '{size}' scaricato e caricato")
    return m


def load_wav_pcm16_mono_16k(path: str) -> Any | None:
    """float32 in [-1, 1] se il WAV è 16 bit / 16 kHz / mono, altrimenti None."""
    try:
        with wave.open(path, "rb") as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1 or w.getframerate() != 16000:
                return None
            raw = w.readframes(w.getnframes())
    except (wave.Error, OSError, EOFError):
        return None
    import numpy as np
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def main() -> int:
    if len(sys.argv) < 2:
        print("uso: python -m vabs.stt_helper file.wav [lingua]", file=sys.stderr)
        return 2
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("faster-whisper non installato: ./setup_voice.sh", file=sys.stderr)
        return 3
    lang = sys.argv[2] if len(sys.argv) > 2 else "it"
    size = os.getenv("VABS_WHISPER_SIZE", "small")
    log("avvio")
    audio = load_wav_pcm16_mono_16k(sys.argv[1])
    dur = (len(audio) / 16000.0) if audio is not None else 0.0
    log(f"audio letto ({dur:.1f} s)")
    model = load_model(WhisperModel, size)
    segments, _ = model.transcribe(audio if audio is not None else sys.argv[1], language=lang, vad_filter=True, beam_size=1)
    log("trascrivo…")
    parts = []
    for s in segments:   # è un generatore: il lavoro vero avviene qui
        parts.append(s.text.strip())
        log(f"segmento {len(parts)} pronto")
    print(" ".join(parts))
    log("fatto")
    return 0


if __name__ == "__main__":
    rc = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(rc)   # il testo è già stato stampato: non aspettare i thread di onnxruntime/ctranslate2 allo spegnimento
