"""
vabs/voice.py — Input vocale: registra dal microfono e trascrive con un programma ESTERNO e LOCALE (gratuito, offline).

  text = await listen(language="it")          registra finché smetti di parlare, trascrive, restituisce il testo

REGISTRAZIONE  primo programma trovato tra arecord (alsa-utils) · parecord · pw-record · ffmpeg  (oppure VABS_REC_CMD,
               che deve scrivere PCM s16le 16 kHz mono su stdout). Si ferma da sola dopo ~1,4 s di silenzio.
TRASCRIZIONE   in ordine:  1) VABS_STT_CMD  (es. "whisper-cli -m ~/modelli/ggml-small.bin -f {wav} -l {lang} -nt")
                           2) whisper-cli (whisper.cpp) se è impostato VABS_WHISPER_MODEL
                           3) faster-whisper nel venv, tramite vabs/stt_helper.py (modello scaricato una volta, poi offline)
               Il comando deve stampare il testo su stdout. {wav} e {lang} vengono sostituiti; nessuna shell di mezzo.
GRATUITO       il FreeGuard accetta solo programmi locali noti (whisper-cli, faster-whisper, vosk...). Un programma diverso
               richiede la tua conferma esplicita: /free confirm stt.
"""
from __future__ import annotations

import array
import asyncio
import math
import os
import shlex
import shutil
import sys
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import oscompat

__all__ = ["VoiceError", "Vad", "rms", "recorder_cmd", "stt_cmd", "record", "transcribe", "listen"]

VOICE_MIN_PY = (3, 11)   # la voce (faster-whisper, Vosk) richiede Python 3.11+: vedi unavailable_reason
RATE = 16000
FRAME = RATE // 10 * 2   # 100 ms di PCM s16 = 3200 byte


class VoiceError(RuntimeError):
    pass


def rms(frame: bytes) -> float:
    a = array.array("h")
    a.frombytes(frame[: len(frame) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    if not a:
        return 0.0
    s = a[::2] if len(a) > 800 else a   # sottocampiona: basta per un VAD, costa meno CPU
    return math.sqrt(sum(x * x for x in s) / len(s))


@dataclass
class Vad:
    """Rilevatore di fine frase: calibra il rumore di fondo, poi stop dopo `silence_s` di silenzio seguito al parlato."""
    silence_s: float = 1.4
    max_wait_s: float = 8.0
    max_total_s: float = 60.0
    calib_frames: int = 5

    def __post_init__(self) -> None:
        self.n = 0
        self.noise: list[float] = []
        self.thr = 300.0
        self.heard = False
        self.quiet = 0

    def feed(self, level: float) -> str:
        """-> 'wait' | 'speech' | 'stop' | 'nospeech'"""
        self.n += 1
        t = self.n * 0.1
        if self.n <= self.calib_frames:
            self.noise.append(level)
            if self.n == self.calib_frames:
                self.thr = max(300.0, (sum(self.noise) / len(self.noise)) * 3.0)
            return "wait"
        if level > self.thr:
            self.heard, self.quiet = True, 0
            return "stop" if t >= self.max_total_s else "speech"
        self.quiet += 1
        if self.heard and self.quiet * 0.1 >= self.silence_s:
            return "stop"
        if not self.heard and t >= self.max_wait_s:
            return "nospeech"
        return "stop" if t >= self.max_total_s else ("speech" if self.heard else "wait")


def recorder_cmd() -> list[str]:
    custom = os.getenv("VABS_REC_CMD", "").strip()
    if custom:
        return oscompat.split_cmd(custom)
    from . import osservice   # macOS (avfoundation) e Windows (DirectShow) con ffmpeg
    if (os_name := osservice.current()) != "linux":
        cmd = osservice.recorder_cmd(RATE, os_name)
        if cmd:
            return cmd
        raise VoiceError("serve ffmpeg per il microfono: " + ("brew install ffmpeg" if os_name == "mac" else
                         "winget install ffmpeg (poi riapri il terminale; microfono a scelta con VABS_MIC_DEVICE)")
                         + " — oppure imposta VABS_REC_CMD")
    if shutil.which("arecord"):
        return ["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-"]
    if shutil.which("parecord"):
        return ["parecord", "--raw", "--format=s16le", f"--rate={RATE}", "--channels=1"]
    if shutil.which("pw-record"):
        return ["pw-record", "--rate", str(RATE), "--channels", "1", "--format", "s16", "-"]
    if shutil.which("ffmpeg"):
        return ["ffmpeg", "-loglevel", "quiet", "-f", "pulse", "-i", "default", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"]
    raise VoiceError("nessun programma di registrazione: sudo apt install alsa-utils (oppure imposta VABS_REC_CMD)")


def unavailable_reason(version: tuple[int, ...] | None = None) -> str | None:
    """Perché la voce non è disponibile con questo Python (None = disponibile). Su 3.10 il lock della voce non esiste:
    servirebbe filelock 4.1.0, con vulnerabilità note corrette solo nelle versioni per 3.11+. Il resto funziona."""
    v = tuple(version or sys.version_info)[:2]
    if v >= VOICE_MIN_PY:
        return None
    return (f"la voce richiede Python 3.11 o più recente (qui: {v[0]}.{v[1]}). Con Python 3.10 V.A.B.S funziona normalmente, "
            "ma i pacchetti della voce non si installano (servirebbero versioni con vulnerabilità note). "
            "Per la voce ricrea il venv con Python 3.11+ (./setup.sh) e poi esegui ./setup_voice.sh")


def stt_cmd(language: str = "it") -> list[str]:
    """Comando di trascrizione con segnaposto {wav} e {lang} già nei token (da sostituire prima dell'esecuzione)."""
    reason = unavailable_reason()
    if reason:
        raise VoiceError(reason)
    custom = os.getenv("VABS_STT_CMD", "").strip()
    if custom:
        return oscompat.split_cmd(custom)
    model = os.getenv("VABS_WHISPER_MODEL", "").strip()
    if model and shutil.which("whisper-cli"):
        return ["whisper-cli", "-m", os.path.expanduser(model), "-f", "{wav}", "-l", "{lang}", "-nt", "-np"]
    if not oscompat.module_available("faster_whisper"):
        raise VoiceError("nessun trascrittore: esegui ./setup_voice.sh (installa faster-whisper), "
                         "oppure imposta VABS_STT_CMD / VABS_WHISPER_MODEL (vedi setup_voice.sh)")
    return [sys.executable, "-m", "vabs.stt_helper", "{wav}", "{lang}"]


async def record(stop: asyncio.Event | None = None, on_level: Callable[[float, str], None] | None = None,
                 vad: Vad | None = None) -> Path:
    """Registra in un WAV temporaneo (chmod 600). `stop` permette di fermare a mano; Ctrl+C/cancel termina il processo."""
    cmd = recorder_cmd()
    vad = vad or Vad()
    try:
        proc = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.DEVNULL,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    except OSError as e:
        raise VoiceError(f"impossibile avviare {cmd[0]}: {e}") from e
    pcm = bytearray()
    verdict = "wait"
    try:
        assert proc.stdout is not None
        while True:
            if stop is not None and stop.is_set():
                break
            try:
                frame = await asyncio.wait_for(proc.stdout.readexactly(FRAME), 3.0)
            except asyncio.IncompleteReadError:
                raise VoiceError("il microfono non produce audio (controlla il dispositivo di ingresso)") from None
            except asyncio.TimeoutError:
                raise VoiceError("nessun audio dal microfono per 3 secondi") from None
            pcm += frame
            level = rms(frame)
            verdict = vad.feed(level)
            if on_level:
                on_level(level, verdict)
            if verdict in ("stop", "nospeech"):
                break
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        try:
            await asyncio.wait_for(proc.wait(), 2)
        except Exception:  # noqa: BLE001
            pass
    if verdict == "nospeech" or not vad.heard:
        raise VoiceError("non ho sentito nessun parlato")
    fd, name = tempfile.mkstemp(prefix="vabs-voice-", suffix=".wav")
    os.close(fd)
    os.chmod(name, 0o600)
    with wave.open(name, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(pcm))
    return Path(name)


async def transcribe(wav: Path, language: str = "it", argv: list[str] | None = None, timeout: float | None = None) -> str:
    """Esegue il trascrittore. Se si blocca: dopo `timeout` s (VABS_STT_TIMEOUT, default 90) lo uccide e dice in che fase era.
    Con Ctrl+C / cancel il processo figlio viene ucciso (prima restava vivo in background a consumare CPU e RAM)."""
    if timeout is None:
        try:
            timeout = float(os.getenv("VABS_STT_TIMEOUT", "90"))
        except ValueError:
            timeout = 90.0
    cmd = [t.replace("{wav}", str(wav)).replace("{lang}", language) for t in (argv or stt_cmd(language))]
    if not any(str(wav) in t for t in cmd):
        cmd.append(str(wav))   # comando personalizzato senza segnaposto: il file va in coda
    errf = tempfile.TemporaryFile()   # stderr su file: si legge anche se il processo viene ucciso a metà
    proc = None

    def stage() -> str:
        try:
            errf.seek(0)
            return errf.read().decode("utf-8", "replace").strip()[-400:]
        except OSError:
            return ""

    try:
        try:
            proc = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                        stderr=errf, cwd=str(Path(__file__).resolve().parent.parent))
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            await _kill(proc)
            last = stage()
            raise VoiceError(f"trascrizione ferma dopo {timeout:.0f}s (processo terminato). Ultima fase:\n{last or '(nessun output: bloccato prima di iniziare)'}\n"
                             "→ prova VABS_WHISPER_SIZE=base, oppure lancia a mano: python -m vabs.stt_helper FILE.wav it") from None
        except OSError as e:
            raise VoiceError(f"impossibile avviare {cmd[0]}: {e}") from e
        except BaseException:   # Ctrl+C, cancel
            await _kill(proc)
            raise
        if proc.returncode != 0:
            raise VoiceError(f"{os.path.basename(cmd[0])} è fallito: {stage()[-300:]}")
    finally:
        errf.close()
    text = " ".join(out.decode("utf-8", errors="replace").split())
    if not text:
        raise VoiceError("trascrizione vuota")
    return text


async def _kill(proc: "asyncio.subprocess.Process | None") -> None:
    if proc is None or proc.returncode is not None:
        return
    try:
        proc.kill()
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(proc.wait(), 3)
    except Exception:  # noqa: BLE001
        pass


async def listen(language: str = "it", stop: asyncio.Event | None = None, on_level: Callable[[float, str], None] | None = None) -> str:
    argv = stt_cmd(language)      # fallisce subito (prima di registrare) se manca il trascrittore
    wav = await record(stop, on_level)
    try:
        return await transcribe(wav, language, argv)
    finally:
        try:
            wav.unlink()
        except OSError:
            pass
