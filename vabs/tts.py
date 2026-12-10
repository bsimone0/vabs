"""
vabs/tts.py — Voce che risponde: sintesi vocale LOCALE e gratuita con Piper (piper-tts, GPL-3.0, gira sulla CPU).

Voci italiane (Hugging Face rhasspy/piper-voices, gratuite): it_IT-paola-medium (femminile, predefinita, 63 MB) e
it_IT-riccardo-x_low (maschile, 28 MB). Misurato su questo PC: 0,3 s per 5 s di audio, ~220 MB di RAM.
La voce si sceglie con VABS_VOICE (nome della voce), la velocità con VABS_VOICE_SPEED (predefinita 1.35) o VABS_TTS=off per spegnere: l'app ripiega sulla voce del browser.

  tts.available            -> bool   (pacchetto + voce presenti, non spento)
  tts.synth("testo")         -> bytes  (WAV; None se non disponibile)
  tts.download(nome)         -> Path   (scarica la voce in data_dir/voices)
"""
from __future__ import annotations

import io
import os
import re
import threading
import wave
from pathlib import Path
from typing import Any

from .config import data_dir

VOICES = {"it_IT-paola-medium": "femminile, naturale (predefinita)", "it_IT-riccardo-x_low": "maschile, leggera"}
DEFAULT = "it_IT-paola-medium"
MAX_CHARS = 1200
SPEED = 1.35   # l'utente la trovava lenta a 1.0; VABS_VOICE_SPEED cambia (0.7-2.0)
_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {}


def speed() -> float:
    try:
        v = float(os.getenv("VABS_VOICE_SPEED", "") or SPEED)
    except ValueError:
        v = SPEED
    return min(max(v, 0.7), 2.0)


def voice_name() -> str:
    return os.getenv("VABS_VOICE", DEFAULT).strip() or DEFAULT


def voices_dir() -> Path:
    return data_dir() / "voices"


def _model(name: str) -> Path:
    return voices_dir() / f"{name}.onnx"


def _piper() -> Any:
    """Il pacchetto si chiama piper_tts dalla 1.9 (prima piper)."""
    try:
        import piper_tts as mod
    except ImportError:
        import piper as mod
    return mod


def _installed() -> bool:
    try:
        _piper()
        return True
    except Exception:  # noqa: BLE001
        return False


def available(voice: str | None = None) -> bool:
    if os.getenv("VABS_TTS", "").lower() in ("off", "0", "no"):
        return False
    m = _model(voice or voice_name())
    return _installed() and m.exists() and m.with_suffix(".onnx.json").exists()


def clean(text: str) -> str:
    """Testo da leggere: niente blocchi di codice, link, simboli markdown."""
    t = re.sub(r"```[\s\S]*?```", " codice omesso. ", text or "")
    t = re.sub(r"\[([^\]]+)\]\((?:https?://)?[^)\s]+\)", r"\1", t)   # [testo](url) → testo (le fonti delle ricerche)
    t = re.sub(r"https?://(?:www\.)?([^/\s)]+)\S*", r" \1 ", t)        # url nudo → nome del sito
    t = re.sub(r"[*`#|>_~\[\]]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:MAX_CHARS]


def _voice(name: str | None = None) -> Any:
    name = name or voice_name()
    if name not in _CACHE:
        PiperVoice = _piper().PiperVoice
        if len(_CACHE) >= 2:
            _CACHE.clear()   # al massimo due voci in RAM
        _CACHE[name] = PiperVoice.load(str(_model(name)))
    return _CACHE[name]


def synth(text: str, voice: str | None = None) -> bytes | None:
    """voice = una di VOICES già scaricata (scelta dall'app: «cambia voce»); altrimenti quella predefinita."""
    t = clean(text)
    voice = voice if voice in VOICES and available(voice) else None
    if not t or not available(voice):
        return None
    with _LOCK:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            cfg = _piper().SynthesisConfig(length_scale=1.0 / speed())
            _voice(voice).synthesize_wav(t, w, syn_config=cfg)
        return buf.getvalue()


def download(name: str = DEFAULT) -> Path:
    if name not in VOICES:
        raise ValueError(f"voce sconosciuta: {name} (disponibili: {', '.join(VOICES)})")
    import importlib
    download_voice = importlib.import_module(_piper().__name__ + ".download_voices").download_voice
    voices_dir().mkdir(parents=True, exist_ok=True)
    download_voice(name, voices_dir())
    return _model(name)
