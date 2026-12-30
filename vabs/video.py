"""
vabs/video.py — i modelli GRATUITI «guardano» un video (strumento analyze_video).

Idea da bradautomates/claude-video (MIT, /watch): un video diventa testo + pochi fotogrammi con il tempo. Qui, gratis:
  - FILE LOCALE (dentro la cartella di lavoro, .agentignore): sottotitoli (file .srt/.vtt accanto o traccia incorporata);
    se mancano, trascrizione LOCALE con lo stesso trascrittore della voce (se installato); poi N fotogrammi (ffmpeg) che
    vanno ognuno a UN modello gratuito con visione (vision.describe, come view_image).
  - URL (http/https pubblico): SOLO sottotitoli e titolo con yt-dlp (--skip-download), se installato. Il video NON si
    scarica: molti siti (YouTube) lo vietano nelle condizioni d'uso. Per i fotogrammi scarica tu il file e dai il percorso.
Sicurezza: argomenti dei programmi FISSI (nessuna shell, `--` prima dell'URL), host locali/privati rifiutati, file
temporanei cancellati, uscita ripulita dal sanitizer. I fotogrammi vanno al provider gratuito scelto, come le immagini.
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse

__all__ = ["MAX_FRAMES", "LEGAL_NOTE", "INSTALL", "parse_subs", "frame_times", "check_url", "analyze"]

MAX_FRAMES = 8
DEFAULT_FRAMES = 5
MAX_DURATION = 4 * 3600          # oltre 4 ore: rifiutato (solo sottotitoli)
SUBS_CHARS = 3000
LEGAL_NOTE = ("Nota: per gli URL V.A.B.S legge solo titolo e sottotitoli e non scarica il video (condizioni d'uso dei siti). "
              "Guarda solo video che hai il diritto di usare.")
INSTALL = {
    "ffmpeg": {"why": "fotogrammi e tracce dei video locali", "linux": "sudo apt install ffmpeg", "mac": "brew install ffmpeg",
               "win": "winget install Gyan.FFmpeg"},
    "ffprobe": {"why": "durata dei video locali; fa parte di ffmpeg, che qui è incompleto", "linux": "sudo apt install ffmpeg",
                "mac": "brew install ffmpeg", "win": "winget install Gyan.FFmpeg"},
    "yt-dlp": {"why": "sottotitoli dagli URL", "linux": "pipx install yt-dlp (o sudo apt install yt-dlp)", "mac": "brew install yt-dlp",
               "win": "winget install yt-dlp.yt-dlp"},
}
_TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,]\d{1,3}\s*-->")
_TAG = re.compile(r"<[^>]+>|\{[^}]*\}")


def _hint(name: str) -> str:
    from .osservice import current
    return f"{name} non installato: {INSTALL[name]['why']} → {INSTALL[name][current()]}"


def _mmss(sec: float) -> str:
    s = int(sec)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def parse_subs(text: str, bucket: float = 20.0) -> str:
    """SRT/VTT → righe «[m:ss] testo»: senza tag, senza ripetizioni (i sottotitoli automatici ripetono ogni riga),
    un'etichetta di tempo ogni `bucket` secondi."""
    out: list[str] = []
    cur_t = None
    last_bucket = -1e9
    seen_recent: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        m = _TS.search(line)
        if m:
            h, mi, se = int(m.group(1) or 0), int(m.group(2)), int(m.group(3))
            cur_t = h * 3600 + mi * 60 + se
            continue
        if not line or line.isdigit() or line.startswith(("WEBVTT", "NOTE", "Kind:", "Language:")) or "-->" in line:
            continue
        line = _TAG.sub("", line).strip()
        if not line or line in seen_recent:
            continue
        seen_recent = (seen_recent + [line])[-6:]
        if cur_t is not None and cur_t - last_bucket >= bucket:
            out.append(f"[{_mmss(cur_t)}] {line}")
            last_bucket = cur_t
        elif out:
            out[-1] += " " + line
        else:
            out.append(line)
    return "\n".join(out)


def frame_times(duration: float, n: int) -> list[float]:
    """n istanti equidistanti (a metà di n segmenti uguali): né il nero iniziale né i titoli di coda."""
    n = max(1, min(int(n), MAX_FRAMES))
    if duration <= 0:
        return [0.0]
    return [round((i + 0.5) * duration / n, 2) for i in range(n)]


def check_url(url: str) -> str | None:
    """None = ok, altrimenti il motivo del rifiuto. Solo http(s) pubblici: niente localhost, reti private, file://."""
    try:
        u = urlparse(url.strip())
    except ValueError:
        return "URL non valido"
    if u.scheme not in ("http", "https") or not u.hostname:
        return "solo URL http o https"
    host = u.hostname
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return f"host non raggiungibile: {host}"
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return "indirizzi locali o privati non ammessi"
    return None


def _run(argv: list[str], timeout: float = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False, stdin=subprocess.DEVNULL)


def _duration(p: Path) -> float:
    if not shutil.which("ffprobe"):
        return 0.0
    r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", "--", str(p)], 30)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def _local_subs(p: Path) -> str:
    for ext in (".srt", ".vtt"):
        s = p.with_suffix(ext)
        if s.exists() and s.stat().st_size < 2 * 2**20:
            return parse_subs(s.read_text(encoding="utf-8", errors="replace"))
    if shutil.which("ffmpeg"):
        r = _run(["ffmpeg", "-v", "error", "-i", str(p), "-map", "0:s:0", "-f", "srt", "-"], 60)
        if r.returncode == 0 and r.stdout.strip():
            return parse_subs(r.stdout)
    return ""


async def _transcribe(p: Path, tmp: Path) -> str:
    """Trascrizione locale con il trascrittore della voce (se c'è). Stringa vuota se non disponibile."""
    from . import voice
    if voice.unavailable_reason() or not shutil.which("ffmpeg"):
        return ""
    wav = tmp / "audio.wav"
    r = await asyncio.to_thread(_run, ["ffmpeg", "-v", "error", "-y", "-i", str(p), "-t", "600", "-vn", "-ac", "1", "-ar", "16000", str(wav)], 120)
    if r.returncode != 0 or not wav.exists():
        return ""
    try:
        return (await voice.transcribe(wav)).strip()
    except Exception:  # noqa: BLE001 - trascrittore assente o in errore: si va avanti con i soli fotogrammi
        return ""


def _url_subs(url: str) -> tuple[bool, str]:
    exe = shutil.which("yt-dlp")
    if not exe:
        return False, _hint("yt-dlp")
    with tempfile.TemporaryDirectory(prefix="vabs-video-") as d:
        r = _run([exe, "--skip-download", "--no-playlist", "--no-warnings", "--write-subs", "--write-auto-subs",
                  "--sub-langs", "it.*,en.*", "--sub-format", "vtt", "--print", "title",
                  "-o", str(Path(d) / "v.%(ext)s"), "--", url], 120)
        title = (r.stdout or "").strip().splitlines()[0] if (r.stdout or "").strip() else ""
        vtts = sorted(Path(d).glob("*.vtt"))
        subs = parse_subs(vtts[0].read_text(encoding="utf-8", errors="replace")) if vtts else ""
    if not title and not subs:
        return False, "nessun titolo né sottotitoli (video privato, senza sottotitoli o sito non supportato)"
    return True, (f"Titolo: {title}\n" if title else "") + (subs or "(nessun sottotitolo disponibile)")


async def analyze(router, source: str, local_path: Path | None, question: str = "", frames: int = DEFAULT_FRAMES) -> tuple[bool, str]:
    """(ok, testo). `local_path` = file già risolto dal guard (None per un URL)."""
    from . import netcheck, vision
    san = getattr(router, "san", None)
    q = (question or "").strip() or "Cosa mostra questo fotogramma? Testo visibile, persone, schermate, errori."
    if san is not None:
        q = san.redact(q)
    if local_path is None:
        why = check_url(source)
        if why:
            return False, f"RIFIUTATO: {why}"
        if not await asyncio.to_thread(netcheck.online):
            return False, "senza internet non posso leggere un URL"
        ok, text = await asyncio.to_thread(_url_subs, source)
        text = (san.redact(text) if san is not None else text)
        return ok, text[:SUBS_CHARS + 400] + "\n" + LEGAL_NOTE
    for name in ("ffmpeg", "ffprobe"):   # ffprobe a parte: c'è chi copia solo ffmpeg, e sembrava colpa del file
        if not shutil.which(name):
            return False, _hint(name)
    dur = await asyncio.to_thread(_duration, local_path)
    if dur <= 0:
        return False, "non riesco a leggere questo file come video (ffprobe)"
    parts = [f"Video: {local_path.name}, durata {_mmss(dur)}."]
    n = 0 if dur > MAX_DURATION else frames
    with tempfile.TemporaryDirectory(prefix="vabs-video-") as d:
        tmp = Path(d)
        subs = await asyncio.to_thread(_local_subs, local_path)
        src = "sottotitoli"
        if not subs:
            subs, src = await _transcribe(local_path, tmp), "trascrizione locale (primi 10 minuti)"
        parts.append(f"Parlato ({src}):\n{subs[:SUBS_CHARS]}" if subs else
                     "Parlato: nessun sottotitolo e nessuna trascrizione (installa la voce con ./setup_voice.sh per la trascrizione).")
        if n > 0:
            seen = 0
            for i, t in enumerate(frame_times(dur, n)):
                jpg = tmp / f"f{i}.jpg"
                r = await asyncio.to_thread(_run, ["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(local_path),
                                                   "-frames:v", "1", "-vf", "scale=768:-2", "-q:v", "4", str(jpg)], 60)
                if r.returncode != 0 or not jpg.exists():
                    continue
                ok, txt, used = await vision.describe(router, jpg, f"Fotogramma a {_mmss(t)} di un video. {q} Rispondi in 2-3 frasi.")
                if not ok:
                    parts.append(f"[{_mmss(t)}] (nessun modello con visione: {txt[:200]})")
                    break
                seen += 1
                parts.append(f"[{_mmss(t)}] {txt[:600]}")
            if not seen and len(parts) < 3:
                parts.append("Nessun fotogramma descritto.")
    text = "\n".join(parts)
    if san is not None:
        text = san.redact(text)
    return True, text
