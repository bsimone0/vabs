"""
vabs/renew.py — Il servizio dell'app si riavvia da solo quando il suo codice cambia.

Prima, dopo un aggiornamento, restava acceso il programma vecchio con la pagina nuova: parti vuote e pulsanti rifiutati finché
non lo si riavviava a mano. Ora chi è acceso guarda ogni mezzo minuto i propri file: se sono cambiati e stanno fermi, se non sta
lavorando e l'utente non sta facendo niente, prova il codice nuovo con gli stessi controlli dell'avvio e si spegne; vabs-web.socket
lo riaccende alla richiesta dopo, con la stessa chat. Se i controlli non passano resta acceso quello vecchio e lo dice.
Vale solo per il servizio avviato da systemd (Linux): altrove nessuno lo riaccenderebbe.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any, Callable, Iterator

__all__ = ["Renewer", "back", "leave", "quiet"]

HOME = Path(__file__).resolve().parent.parent
QUIET = 60.0                     # secondi senza che l'utente faccia niente
QUIET_JOB = 900.0                # un lavoro in background appena finito: il risultato (/bg N, dalla notifica) sta in memoria, si lascia il tempo di aprirlo
CHECK_MAX = 120.0
RETRY = (300.0, 900.0, 3600.0)   # codice che non passa i controlli: forse manca ancora un pezzo (pip a metà), si riprova sempre più di rado
BACK = "web_back.json"
BACK_MAX = 1800.0                # come lo spegnimento da fermo: dopo mezz'ora si comincia comunque una chat nuova
FAILED = "Il codice nuovo non passa i controlli: resto acceso con quello di prima. Dal PC: ./vabs.sh --controlli"
DONE = "V.A.B.S si è aggiornato da solo: la chat continua da qui"
AUTO_OFF = "Col riavvio la modalità auto si è spenta: riaccendila se ti serve"
# la prova usa una copia dei dati. È l'elenco di ciò che SI copia, così un file nuovo con dentro una chiave non ci finisce da solo.
# Fuori apposta: chiavi, password, token, dispositivi, notifiche, ChatGPT; lavori programmati e controlli a tempo; collegamenti e condizioni dei
# fornitori (senza, la prova non può usare nessun modello). Questi ultimi li legge già `--controlli`, che guarda i dati veri.
TRIAL = "vabs-prova-"
WIPE_WAIT = 2.0                  # secondi per cancellare la copia se un file è ancora aperto (Windows)
COPY = ("lang", "web_kind", "web_think", "web_search", "web_folders.json", "wake.json", "permits.json", "orchestrator.json", "triage.json", "claude.json", "claude_cli.json",
        "claude_models.json", "core_quota.json", "skills_off.json", "skills_learned.json", "memory_done.json", "models_discovered.json", "free_live.json")
COPY_MAX, COPY_FILE, COPY_TIME = 10 * 2**20, 2 * 2**20, 5.0   # in tutto, per file, secondi
COPY_CHATS = 300                 # titoli delle chat (le più recenti); per intero se ne copia una sola, quella che verrebbe riaperta


def _files(home: Path) -> list[Path]:
    """Solo il codice: providers.json, .env e i dati cambiano mentre lavora e non chiedono un riavvio."""
    pkg = home / "vabs"
    return [home / "main.py", *sorted(p for p in pkg.rglob("*.py") if "__pycache__" not in p.parts),
            *sorted(p for p in (pkg / "web_static").rglob("*") if p.is_file())]


def _look(home: Path) -> dict[str, tuple[int, int]]:
    return {str(p): ((s := p.stat()).st_mtime_ns, s.st_size) for p in _files(home)}


def _mark(home: Path) -> str:
    h = hashlib.sha256()
    for p in _files(home):
        h.update(str(p).encode() + b"\0" + hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def snapshot(home: Path) -> tuple[dict[str, tuple[int, int]], str]:
    try:
        return _look(home), _mark(home)
    except OSError:
        return {}, ""


BORN = snapshot(HOME)            # main.py importa questo modulo per primo: è il codice con cui il servizio è partito


async def _probe(home: Path) -> bool:
    """Il codice nuovo parte? Prima gli stessi controlli dell'avvio, poi il server acceso davvero (_trial). In processi a parte: non spende
    e non accende modelli."""
    p = await asyncio.create_subprocess_exec(
        sys.executable, str(home / "main.py"), "--controlli", cwd=str(home), env={**os.environ, "VABS_OLLAMA_AUTOSTART": "off"},
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    try:
        ok = await asyncio.wait_for(p.wait(), CHECK_MAX) == 0
    except asyncio.TimeoutError:
        return False
    finally:
        if p.returncode is None:
            p.kill()
            await p.wait()
    return ok and await _trial(home)


async def _get(port: int, path: str) -> bytes:
    r, w = await asyncio.open_connection("127.0.0.1", port)
    try:
        w.write(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode())
        await w.drain()
        return await r.read()
    finally:
        w.close()


def _hidden(raw: bytes, redact: Callable[[str], str]) -> bytes:
    """Lo stesso file senza segreti: la forma resta (è ciò che si prova), i testi passano dal filtro. Un JSON rovinato resta rovinato."""
    def walk(v: Any, k: str = "") -> Any:
        if isinstance(v, str):
            return "" if re.search(r"(?i)api_?key|token|secret|passw", k) else v if k in ("id", "cwd") else redact(v)   # servono a ritrovare la chat e la sua cartella
        return {a: walk(b, a) for a, b in v.items()} if isinstance(v, dict) else [walk(b) for b in v] if isinstance(v, list) else v

    def one(text: str) -> str:
        try:
            return json.dumps(walk(json.loads(text)), ensure_ascii=False)
        except (ValueError, RecursionError):
            return redact(text)
    text = raw.decode("utf-8", "surrogateescape")
    try:
        json.loads(text)
        rows = [text]
    except (ValueError, RecursionError):   # .jsonl: un pezzo per riga
        rows = text.split("\n")
    return "\n".join(one(x) if x.strip() else x for x in rows).encode("utf-8", "surrogateescape")


def _copy(src: Path, dst: Path, redact: Callable[[str], str]) -> None:
    """i dati per la prova, da `src` a `dst`. Ciò che manca, è troppo grande o non si legge si salta: al peggio la prova è quella di prima."""
    left, end = COPY_MAX, time.monotonic() + COPY_TIME

    def take(rel: str, clean: bool = True) -> bool:
        nonlocal left
        out = dst / rel
        try:
            st = (src / rel).lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_size > min(COPY_FILE, left) or time.monotonic() > end:   # mai i collegamenti: possono portare altrove
                return False
            out.parent.mkdir(mode=0o700, exist_ok=True)
            fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
            try:
                with os.fdopen(fd, "wb") as f:
                    if rel.endswith(".zip"):   # chat chiusa
                        with zipfile.ZipFile(src / rel) as z, zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as new:
                            if sum(i.file_size for i in z.infolist()) > min(COPY_FILE, left):
                                raise ValueError("troppo grande")
                            for i in z.infolist():
                                new.writestr(i.filename, _hidden(z.read(i), redact))
                    else:
                        raw = (src / rel).read_bytes()
                        f.write(_hidden(raw, redact) if clean else raw)
                left -= out.stat().st_size
                return True
            except BaseException:   # mai un file a metà: sembrerebbe un difetto del codice nuovo
                out.unlink(missing_ok=True)
                raise
        except Exception:  # noqa: BLE001
            return False

    def put(name: str, text: str) -> None:   # non atomic_write: rifarebbe la cartella appena cancellata da _wipe
        with os.fdopen(os.open(dst / name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write(text)

    def newest(pattern: str) -> list[str]:
        found = []
        for p in src.glob(pattern):
            try:
                found.append((p.lstat().st_mtime, p.relative_to(src).as_posix()))
            except OSError:
                continue
        return [rel for _, rel in sorted(found, reverse=True)]

    for rel in COPY:
        take(rel)
    for rel in newest("lingue/*.json"):
        take(rel, clean=False)          # testi dell'interfaccia, controllati uno per uno da chi li legge: non si toccano
    chat = ""
    for rel in newest("sessions/*.meta")[:COPY_CHATS]:
        sid = rel.removesuffix(".meta")
        if take(rel) and not chat and (take(sid + ".json") or take(sid + ".zip")):
            take(sid + ".transcript.jsonl")
            chat = Path(sid).name
    if chat:                            # come leave(): il codice nuovo deve anche saper riaprire la chat, nella sua cartella
        with contextlib.suppress(OSError, ValueError, TypeError, KeyError):
            put(BACK, json.dumps({"at": time.time(), "chat": chat, "cwd": "", "mode": "normal"}))
            f, cwd = dst / "web_folders.json", json.loads((dst / f"sessions/{chat}.meta").read_text(encoding="utf-8"))["cwd"]
            put(f.name, json.dumps([*(json.loads(f.read_text(encoding="utf-8")) if f.exists() else []), cwd]))


def _wipe(t: str) -> None:
    """Prima cambia nome: chi ci stesse ancora scrivendo non trova più la cartella e non la ricrea. Su Windows un file ancora aperto (la copia
    va avanti in un altro filo) non lascia né rinominare né cancellare: si riprova per WIPE_WAIT secondi, poi ci pensa `sweep`."""
    gone, end = t + "-via", time.monotonic() + WIPE_WAIT
    while True:
        try:
            os.rename(t, gone)
        except OSError:
            shutil.rmtree(t, ignore_errors=True)
        shutil.rmtree(gone, ignore_errors=True)
        if not (os.path.lexists(t) or os.path.lexists(gone)) or time.monotonic() >= end:
            return
        time.sleep(0.05)


def sweep() -> None:
    """Copie rimaste da un servizio ucciso di colpo (SIGKILL, corrente): solo le nostre, e solo se chi le ha fatte non c'è più."""
    from .oscompat import pid_alive
    with contextlib.suppress(OSError, OverflowError):
        for p in Path(tempfile.gettempdir()).glob(TRIAL + "*"):
            st, m = p.lstat(), re.match(re.escape(TRIAL) + r"(\d+)-", p.name)
            if m and stat.S_ISDIR(st.st_mode) and (os.name == "nt" or st.st_uid == os.getuid()) and not pid_alive(int(m[1])):
                _wipe(str(p))


@contextlib.contextmanager
def _room(kids: list[Any]) -> Iterator[str]:
    """Una cartella temporanea solo nostra (0700), cancellata sempre: anche se il servizio viene fermato (SIGTERM) a metà prova."""
    t = tempfile.mkdtemp(prefix=f"{TRIAL}{os.getpid()}-")

    def bye(sig: int, _frame: Any) -> None:
        for p in kids:                  # prima il server di prova: finché è vivo può riscrivere i suoi file
            if p.returncode is None:
                with contextlib.suppress(OSError):
                    os.kill(p.pid, getattr(signal, "SIGKILL", signal.SIGTERM))
        _wipe(t)
        signal.signal(sig, old or signal.SIG_DFL)
        os.kill(os.getpid(), sig)
    old: Any = None
    try:
        old = signal.signal(signal.SIGTERM, bye)
        ours = True
    except ValueError:                  # non è il filo principale
        ours = False
    try:
        yield t
    finally:
        if ours:
            signal.signal(signal.SIGTERM, old or signal.SIG_DFL)
        _wipe(t)


async def _trial(home: Path) -> bool:
    """il server nuovo si accende e dà la pagina? Su una porta libera di questo PC (127.0.0.1) e mai sui dati dell'utente. `--controlli`
    guarda il codice ma non lo accende: un errore lì spegneva l'app buona e ne lasciava una che non parte.
    con una copia temporanea dei dati, senza segreti (_copy): con dati vuoti un errore su un file vecchio non si vedeva."""
    from .config import data_dir
    from .sanitizer import Sanitizer
    sweep()
    kids: list[Any] = []
    with _room(kids) as t:
        data, here = Path(t) / "vabs", Path(t) / "lavoro"   # lavoro: anche la cartella delle Chat nasce lì, non accanto al programma
        data.mkdir(mode=0o700)
        here.mkdir(mode=0o700)
        try:
            await asyncio.to_thread(lambda: _copy(data_dir(), data, Sanitizer(env_files=[home / ".env"]).redact))
        except Exception:  # noqa: BLE001 — senza copia si prova come prima, coi dati vuoti
            pass
        env = {**os.environ, "XDG_DATA_HOME": t, **({"LOCALAPPDATA": t} if os.name == "nt" else {}), "PYTHONUNBUFFERED": "1", "VABS_OLLAMA_AUTOSTART": "off", "VABS_CORE": "off",
               "VABS_TTS": "off", "VABS_NOTES": "off", "VABS_MEMORY": "off", "VABS_BACKUP": "off"}
        p = await asyncio.create_subprocess_exec(
            sys.executable, str(home / "main.py"), "--web", "--web-port", "0", cwd=str(here), env=env,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        kids.append(p)

        async def up() -> bool:
            assert p.stdout is not None
            while line := await p.stdout.readline():
                # non gli avvisi nel riquadro: «http://127.0.0.1:11434 spento» (Ollama) passava per il server nuovo e la prova falliva sempre
                if not line.lstrip().startswith("│".encode()) and (m := re.search(rb"http://127\.0\.0\.1:(\d+)", line)):
                    page, ping = await _get(int(m[1]), "/"), await _get(int(m[1]), "/api/ping")
                    return b" 200 " in page[:20] and b"<script" in page and b" 200 " in ping[:20]
            return False
        try:
            return await asyncio.wait_for(up(), CHECK_MAX)
        except (asyncio.TimeoutError, OSError, ValueError):
            return False
        finally:
            if p.returncode is None:
                p.kill()
            await p.wait()


def quiet(srv: Any) -> bool:
    """Niente a metà: risposte, conferme, lavori, ospiti, accesso a ChatGPT, bozze, allegati o voce in corso."""
    from . import web_links
    now = time.monotonic()
    if any(j.ended and time.time() - j.ended < QUIET_JOB for j in getattr(getattr(srv, "bg", None), "jobs", None) or []):
        return False
    if getattr(getattr(srv, "agent", None), "private", False) and srv.agent.transcript:   # riavviarsi cancellerebbe la chat in incognito sotto gli occhi di chi la usa
        return False
    return not srv.working() and not any(not t.done() for t in srv.guests.tasks.values()) and web_links._login["state"] != "attesa" \
        and now - srv.acted >= QUIET and now >= srv.held


class Renewer:
    def __init__(self, home: Path = HOME, born: tuple[dict[str, tuple[int, int]], str] | None = None, probe: Any = _probe) -> None:
        self.home, self.probe = home, probe
        self.stat, self.mark = born or BORN
        sweep()
        self.seen: dict[str, tuple[int, int]] | None = None
        self.bad, self.fails, self.again = "", 0, 0.0

    def changed(self) -> str:
        """Impronta del codice nuovo; "" se è quello in uso o se i file si stanno ancora muovendo."""
        try:
            stat = _look(self.home)
            if stat == self.stat:
                self.seen = None
                return ""
            if stat != self.seen:       # deve restare uguale per un giro intero
                self.seen = stat
                return ""
            mark = _mark(self.home)
        except OSError:                 # un file sparito a metà copia
            self.seen = None
            return ""
        if mark == self.mark:           # stessi contenuti, data diversa
            self.stat = stat
            return ""
        return mark

    async def ready(self, srv: Any) -> bool:
        mark = await asyncio.to_thread(self.changed)
        if not mark or not quiet(srv) or (mark == self.bad and time.monotonic() < self.again):
            return False
        if not await self.probe(self.home):
            self.fails = self.fails + 1 if mark == self.bad else 1
            self.bad, self.again = mark, time.monotonic() + RETRY[min(self.fails, len(RETRY)) - 1]
            if self.fails == 2:         # la prima volta può essere un aggiornamento a metà
                srv.hub.push("notice", text=FAILED)
            return False
        try:
            return quiet(srv) and _look(self.home) == self.seen   # nel frattempo può essere arrivato un messaggio, o altro codice
        except OSError:
            return False


def leave(srv: Any) -> None:
    """Prima di spegnersi: quale chat era aperta. Solo l'indicazione, i messaggi stanno già nell'archivio."""
    from .config import atomic_write
    a = srv.agent
    try:
        atomic_write(srv.data / BACK, json.dumps({"at": time.time(), "chat": a.session.id if a.transcript and not getattr(a, "private", False) else "", "cwd": str(a.cwd), "mode": srv.toolbox.mode}))
    except OSError:
        pass                            # si comincia una chat nuova, come sempre


async def back(srv: Any) -> None:
    """All'avvio, prima di ascoltare: di nuovo nella chat di prima. Una volta sola, e solo se il riavvio è di poco fa."""
    p = srv.data / BACK
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        p.unlink()
        if not isinstance(d, dict) or not 0 <= time.time() - float(d.get("at", 0)) < BACK_MAX:
            return
    except (OSError, ValueError, TypeError):
        return
    chat, cwd = str(d.get("chat", "")), str(d.get("cwd", ""))
    if d.get("mode") == "strict":       # più prudente: si tiene. «auto» no: toglie le conferme e la riaccende solo l'utente
        srv.toolbox.mode = "strict"
    if chat:
        await srv._command(f"/resume {chat}")
        srv.hub.forget(lambda e: e["type"] == "command")
        if srv.agent.session.id == chat:
            srv.hub.push("notice", text=DONE)
    elif cwd and cwd != str(srv.agent.cwd):
        await srv._folder(cwd)
    if d.get("mode") == "auto":
        srv.hub.push("notice", text=AUTO_OFF)
