"""
vabs/tts.py — Voce che risponde: sintesi vocale LOCALE e gratuita con Piper (piper-tts, GPL-3.0, gira sulla CPU).

Voci (Hugging Face rhasspy/piper-voices, gratuite), due per lingua, scelte con la lingua dell'interfaccia (i18n):
  italiano: it_IT-paola-medium (femminile, predefinita, 63 MB) e it_IT-riccardo-x_low (maschile, 28 MB);
  inglese: en_US-ljspeech-medium (femminile, predefinita) e en_US-norman-medium (maschile), 63 MB l'una,
  PUBBLICO DOMINIO sia i dati (LJ Speech, LibriVox) sia il modello (dichiarazione dell'autore, brycebeattie.com).
Scaricamento verificato: revisione fissa del repository + impronta SHA-256 di ogni file (un file diverso è rifiutato).
Misurato su questo PC: 0,3 s per 5 s di audio, ~220 MB di RAM.
La voce si sceglie con VABS_VOICE (nome della voce), la velocità con VABS_VOICE_SPEED (predefinita 1.35) o VABS_TTS=off per spegnere: l'app ripiega sulla voce del browser.

  tts.available            -> bool   (pacchetto + voce presenti, non spento)
  tts.synth("testo")         -> bytes  (WAV; None se non disponibile)
  tts.download(nome)         -> Path   (scarica la voce in data_dir/voices, impronte verificate)
  tts.ensure(lingua)         -> list   (scarica le voci della lingua che mancano)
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

VOICES = {"it_IT-paola-medium": "femminile, naturale (predefinita)", "it_IT-riccardo-x_low": "maschile, leggera",
          "en_US-ljspeech-medium": "femminile, naturale (predefinita in inglese)", "en_US-norman-medium": "maschile",
          "es_ES-davefx-medium": "spagnolo (app web)", "fr_FR-siwis-medium": "francese (app web)",
          "de_DE-thorsten-medium": "tedesco (app web)", "pt_PT-tugão-medium": "portoghese (app web)"}
LANG_VOICES = {"it": ("it_IT-paola-medium", "it_IT-riccardo-x_low"), "en": ("en_US-ljspeech-medium", "en_US-norman-medium"),
               # lingue solo-web: una voce ciascuna, scaricata la prima volta che serve
               "es": ("es_ES-davefx-medium",), "fr": ("fr_FR-siwis-medium",), "de": ("de_DE-thorsten-medium",), "pt": ("pt_PT-tugão-medium",)}
DEFAULT = "it_IT-paola-medium"   # compatibilità: la predefinita vera dipende dalla lingua (default_voice)
REV = "787e2bde51f316fdd6727dbe37b765f37c766413"   # revisione di rhasspy/piper-voices con cui sono state verificate
BASE = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REV}/"
FILES = {   # voce -> (percorso nel repository, SHA-256 del .onnx, SHA-256 del .onnx.json)
    "it_IT-paola-medium": ("it/it_IT/paola/medium/", "f9b8658aa8c01f8280aa88488f6e7643a639b6225a81514c40440a01f6364a20",
                           "10e46e8534dd2d4051f1534ba6542f189f854454acea44a6d45ff464a83260fa"),
    "it_IT-riccardo-x_low": ("it/it_IT/riccardo/x_low/", "1368de15f123275a7ef951c9e5e30be0f58a032daa14a0da44037443c1d1d21b",
                             "146ab9c634afe524e9fb7530f2510df7a42fb1db56b52658ca1fb3d98001a62a"),
    "en_US-ljspeech-medium": ("en/en_US/ljspeech/medium/", "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22",
                              "141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860"),
    "en_US-norman-medium": ("en/en_US/norman/medium/", "b9739443232a80a59c7d18810dd856899bf16a7964725f5ab81ea49b1351cb71",
                            "6c2db7f558a4a8deb9fe822583c1c5105f6c4e834dd0f9de8ad17a888ee9fe1d"),
    "es_ES-davefx-medium": ("es/es_ES/davefx/medium/", "d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07",
                            "7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256"),
    "fr_FR-siwis-medium": ("fr/fr_FR/siwis/medium/", "b1d946fd68d0347155fa59bce0a018924abbef3c1561181db45ca463d83963ef",
                           "3b3efdbcdcae930c40d8255527170ec5c87bf05e510b67f53d75fd028df40f43"),
    "de_DE-thorsten-medium": ("de/de_DE/thorsten/medium/", "fd270eb3d1ebf91d763f8a0f949b1b1bebdfefaea18c3aaf8577dd34536e064f",
                              "e5bb7410dcbbcc0be6f4544f6bc66612b315ab5cb3099ec44bb46d860bc7cca9"),
    "pt_PT-tugão-medium": ("pt/pt_PT/tug%C3%A3o/medium/", "f90d87efaa88ba0d24018f7e74a0ea3feeddeb407bf46332322a3824e9451219",
                           "511b014b3baeeb7dabc0c96b35ebdc1a039e9436f6912ec94cd85e6a7a6a533e"),
}
MAX_CHARS = 1200
SPEED = 1.35   # l'utente la trovava lenta a 1.0; VABS_VOICE_SPEED cambia (0.7-2.0)
_LOCK = threading.Lock()
_BUSY: set[str] = set()
_CACHE: dict[str, Any] = {}


def speed() -> float:
    try:
        v = float(os.getenv("VABS_VOICE_SPEED", "") or SPEED)
    except ValueError:
        v = SPEED
    return min(max(v, 0.7), 2.0)


def voices_for(lang: str) -> tuple[str, ...]:
    """Voci locali di una lingua: le nostre o, per una lingua aggiunta, quella della tabella. = nessuna voce libera: parla il browser."""
    from . import languages, mandarin
    if lang == "zh" and not mandarin.available():
        return ()   # chi ha aggiornato senza reinstallare le librerie: come prima, parla il browser
    return LANG_VOICES.get(lang) or languages.voices(lang)


def _files(name: str) -> tuple[str, str, str] | None:
    from . import languages
    return FILES.get(name) or languages.voice_files(name)


def default_voice() -> str:
    from . import i18n
    return (voices_for(i18n.web_lang()) or ("",))[0]


def voice_name() -> str:
    return os.getenv("VABS_VOICE", "").strip() or default_voice()


def voices_dir() -> Path:
    return data_dir() / "voices"


def _model(name: str) -> Path:
    return voices_dir() / f"{name}.onnx"


def _piper() -> Any:
    """Il pacchetto si chiama piper_tts dalla 1.9 (prima piper)."""
    from . import oscompat
    if oscompat.module_available("onnxruntime") and not oscompat.native_loads("onnxruntime"):
        raise ImportError("onnxruntime non si carica: " + oscompat.VCREDIST)   # importarla chiuderebbe V.A.B.S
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


def installed() -> bool:
    """Piper c'è e la voce non è spenta: solo allora ha senso scaricarne una."""
    return os.getenv("VABS_TTS", "").lower() not in ("off", "0", "no") and _installed()


def available(voice: str | None = None) -> bool:
    if os.getenv("VABS_TTS", "").lower() in ("off", "0", "no"):
        return False
    m = _model(voice or voice_name())
    return _installed() and m.exists() and m.with_suffix(".onnx.json").exists()


def clean(text: str) -> str:
    """Testo da leggere: niente blocchi di codice, link, simboli markdown."""
    from . import i18n
    t = re.sub(r"```[\s\S]*?```", f" {i18n.web_t('codice omesso.')} ", text or "")   # nella lingua della voce, non solo italiano o inglese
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
        engine = PiperVoice.load(str(_model(name)))
        if name.startswith("zh_"):
            from . import mandarin
            mandarin.prepare(engine)
        _CACHE[name] = engine
    return _CACHE[name]


def synth(text: str, voice: str | None = None) -> bytes | None:
    """voice = una delle voci della lingua attiva già scaricata (scelta dall'app: «cambia voce»); altrimenti la predefinita.
    Una voce dell'altra lingua (rimasta salvata nel telefono) non si usa: parlerebbe con l'accento sbagliato."""
    from . import i18n
    t = clean(text)
    lang = i18n.web_lang()
    mine = voices_for(lang)
    voice = voice if voice in mine and available(voice) else None
    if voice is None and lang in i18n.extras():
        if not mine:
            return None
        voice = mine[0]   # mai una voce italiana o inglese (VABS_VOICE) per leggere un'altra lingua
    if not t or not available(voice):
        return None
    if lang == "zh":
        from . import mandarin
        if not mandarin.sounds(t):
            return None   # parole latine che questa voce non sa leggere: legge quella del browser
    with _LOCK:
        cfg = _piper().SynthesisConfig(length_scale=1.0 / speed())   # prima di wave.open, che chiudendosi vuoto
        engine = _voice(voice)                                       # copriva l'errore vero con «# channels not specified»
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            engine.synthesize_wav(t, w, syn_config=cfg)
        return buf.getvalue()


def _fetch(url: str, dest: Path, sha256: str) -> None:
    """Scarica in un file .part, controlla l'impronta e solo allora lo mette al suo posto (mai un file non verificato)."""
    import hashlib
    import urllib.request
    from .oscompat import https_context
    part = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60, context=https_context()) as r, open(part, "wb") as f:   # noqa: S310 (https, URL fisso)  # nosec B310 - https, URL fisso
        while chunk := r.read(1 << 20):
            h.update(chunk)
            f.write(chunk)
    if h.hexdigest() != sha256:
        part.unlink(missing_ok=True)
        raise ValueError(f"impronta diversa da quella attesa per {dest.name}: file rifiutato")
    part.replace(dest)


def download(name: str = DEFAULT) -> Path:
    """Scarica una voce (revisione fissa + impronte SHA-256). Una voce già presente e integra non si riscarica."""
    import hashlib
    found = _files(name)
    if found is None:
        raise ValueError(f"voce sconosciuta: {name} (disponibili: {', '.join(FILES)})")
    folder, sha_onnx, sha_json = found
    voices_dir().mkdir(parents=True, exist_ok=True)
    for suffix, sha in ((".onnx", sha_onnx), (".onnx.json", sha_json)):
        dest = voices_dir() / f"{name}{suffix}"
        if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == sha:
            continue
        from urllib.parse import quote
        _fetch(BASE + folder + quote(name) + suffix, dest, sha)
    return _model(name)


def missing(lang: str) -> list[str]:
    return [v for v in voices_for(lang) if not (_model(v).exists() and _model(v).with_suffix(".onnx.json").exists())]


def ensure_background(lang: str, log: Any = None) -> bool:
    """Se Piper c'è e mancano voci della lingua, le scarica in un thread (non blocca l'avvio). True = scaricamento partito."""
    if os.getenv("VABS_TTS", "").lower() in ("off", "0", "no") or not _installed() or not missing(lang):
        return False
    with _LOCK:   # un solo scaricamento per lingua (più richieste insieme scrivevano sullo stesso .part)
        if lang in _BUSY:
            return False
        _BUSY.add(lang)

    def run() -> None:
        try:
            got = ensure(lang)
            if log:
                log(f"✓ voci scaricate: {', '.join(got)}")
        except Exception as e:  # noqa: BLE001
            if log:
                log(f"✗ voci non scaricate ({e}): resta la voce del browser")
        finally:
            _BUSY.discard(lang)
    threading.Thread(target=run, daemon=True, name="vabs-voices").start()
    return True


def ensure(lang: str) -> list[str]:
    """Scarica le voci della lingua che mancano; restituisce quelle scaricate ora."""
    todo = missing(lang)
    for v in todo:
        download(v)
    return todo
