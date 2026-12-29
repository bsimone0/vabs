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
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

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


async def _trial(home: Path) -> bool:
    """il server nuovo si accende e dà la pagina? Su una porta libera di questo PC (127.0.0.1) e con dati vuoti e temporanei, mai
    quelli dell'utente. `--controlli` guarda il codice ma non lo accende: un errore lì spegneva l'app buona e ne lasciava una che non parte."""
    with tempfile.TemporaryDirectory(prefix="vabs-prova-", ignore_cleanup_errors=True) as t:
        env = {**os.environ, "XDG_DATA_HOME": t, "PYTHONUNBUFFERED": "1", "VABS_OLLAMA_AUTOSTART": "off", "VABS_CORE": "off", "VABS_TTS": "off",
               "VABS_NOTES": "off", "VABS_MEMORY": "off"}
        p = await asyncio.create_subprocess_exec(
            sys.executable, str(home / "main.py"), "--web", "--web-port", "0", cwd=str(home), env=env,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)

        async def up() -> bool:
            assert p.stdout is not None
            while line := await p.stdout.readline():
                if m := re.search(rb"http://127\.0\.0\.1:(\d+)", line):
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
