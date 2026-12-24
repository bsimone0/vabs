"""
oscompat.py — le poche differenze tra Linux e Windows, in un posto solo.

V.A.B.S gira su Linux x86_64 (piattaforma principale, con la gabbia bubblewrap) e su Windows 10/11 x64 nativo (senza
WSL). Su Windows NON esiste la gabbia: invece di fingere un isolamento, V.A.B.S chiude (fail-closed):
- ogni comando della shell chiede Sì/No, anche in modalità auto, con l'avviso che gira senza isolamento;
- il Bash di Claude è rifiutato (Claude lavora con Read/Edit e con la squadra gratuita);
- la shell è Git Bash (Git for Windows); il bash.exe di WSL in System32 non si usa mai.

Il ponte dei permessi tra Claude (server MCP) e V.A.B.S: socket Unix in una cartella 0700 su Linux; su Windows TCP solo
su 127.0.0.1 con un segreto casuale per sessione (confronto a tempo costante), perché Python su Windows non ha AF_UNIX.
"""
from __future__ import annotations

import asyncio
import functools
import hmac
import os
import secrets
import shutil
import shlex
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any, Awaitable, Callable

IS_WIN = os.name == "nt"
TOKEN_ENV = "VABS_CORE_TOKEN"
NO_SANDBOX = ("Windows: nessun isolamento (la gabbia esiste solo su Linux): il comando può leggere e scrivere tutto "
              "ciò che puoi tu")
LOW_INTEGRITY = ("Windows: integrità bassa: il comando può leggere tutto e usare la rete, ma non scrivere nei file "
                 "fuori dalla cartella di lavoro")
CLAUDE_BASH_REFUSED = ("su Windows il Bash di Claude è spento (nessun isolamento disponibile): usa Read/Edit/Write "
                       "o la squadra gratuita (strumento delega)")

__all__ = ["IS_WIN", "TOKEN_ENV", "NO_SANDBOX", "LOW_INTEGRITY", "CLAUDE_BASH_REFUSED", "data_base", "venv_bin", "find_bash",
           "native_text", "hint", "https_context", "kill_tree", "session_kwargs", "job_for", "close_job", "perm_server", "perm_request", "lock_file", "child_limits", "LINUX_ONLY", "NOT_NEEDED",
           "linux_only"]


def data_base() -> Path:
    """Cartella che contiene i dati di V.A.B.S: XDG su Linux, %LOCALAPPDATA% su Windows."""
    if IS_WIN:
        return Path(os.getenv("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return Path(os.getenv("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))


def split_cmd(command: str, win: bool | None = None) -> list[str]:
    """Riga di comando scritta dall'utente → argv. Su Windows «\\» è il separatore dei percorsi, non un escape."""
    if not (IS_WIN if win is None else win):
        return shlex.split(command)
    return [t[1:-1] if len(t) > 1 and t[0] == t[-1] and t[0] in "\"'" else t for t in shlex.split(command, posix=False)]


def venv_bin(venv: str | Path) -> str:
    return os.path.join(str(venv), "Scripts" if IS_WIN else "bin")


def find_bash(which: Callable[[str], str | None] = shutil.which, env: dict[str, str] | None = None,
              is_win: bool | None = None) -> str | None:
    """La shell per run_bash. Su Windows: Git Bash; mai il bash.exe di System32 (lancia WSL, non richiesto)."""
    env = os.environ if env is None else env
    if not (IS_WIN if is_win is None else is_win):
        return which("bash")
    found = which("bash")
    if found and "system32" not in found.lower().replace("/", "\\"):
        return found
    git = which("git")
    candidates = []
    if git:   # ...\Git\cmd\git.exe → ...\Git\bin\bash.exe
        candidates.append(Path(git).resolve().parent.parent / "bin" / "bash.exe")
    for base in (env.get("ProgramFiles"), env.get("ProgramW6432"), env.get("LOCALAPPDATA") and
                 os.path.join(env["LOCALAPPDATA"], "Programs")):
        if base:
            candidates.append(Path(base) / "Git" / "bin" / "bash.exe")
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


def session_kwargs() -> dict[str, Any]:
    """Processo figlio in un gruppo suo, così si può fermare con tutti i suoi figli."""
    if IS_WIN:
        return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)}
    return {"start_new_session": True}


def pid_alive(pid: int, win: bool | None = None, kernel32: Any = None) -> bool:
    """Il processo esiste ancora? Su Windows MAI os.kill(pid, 0): il segnale 0 è CTRL_C_EVENT e interrompe la console."""
    if pid <= 0:
        return False
    if IS_WIN if win is None else win:
        import ctypes
        k = kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)   # type: ignore[attr-defined]
        k.OpenProcess.restype = ctypes.c_void_p   # HANDLE a 64 bit
        handle = k.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            err = getattr(ctypes, "get_last_error", lambda: 0)() if kernel32 is None else k.GetLastError()
            return err == 5   # accesso negato: esiste ma è di un altro utente
        try:
            code = ctypes.c_ulong()
            ok = k.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
            return not ok or code.value == 259   # STILL_ACTIVE
        finally:
            k.CloseHandle(ctypes.c_void_p(handle))
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def https_context() -> Any:
    """certificati del sistema PIÙ quelli di certifi. Un Windows nuovo scarica le autorità solo quando servono a
    un programma Windows: Python non le trovava e lo scaricamento delle voci falliva (CERTIFICATE_VERIFY_FAILED)."""
    import ssl
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass   # restano quelli del sistema: la verifica non si spegne mai
    return ctx


def hint(text: str) -> str:
    """i consigli nominano gli script Linux; su Windows gli equivalenti che esistono davvero."""
    if not IS_WIN:
        return text
    return text.replace("./setup_voice.sh", "install.ps1 -Voice").replace("./vabs.sh", ".\\vabs.cmd")


def native_text() -> dict[str, Any]:
    """come leggere il testo dei comandi di sistema. Windows scrive nella codepage della console (cp850 in Italia:
    «attività» → 0x85), non in UTF-8: subprocess lasciava stdout=None e chi lo leggeva andava in errore."""
    return {"encoding": "oem", "errors": "replace"} if os.name == "nt" else {"text": True, "errors": "replace"}


def kill_tree(pid: int, hard: bool = False, run: Callable[..., Any] = subprocess.run) -> None:
    """Ferma il processo e i suoi figli. Mai eccezioni."""
    try:
        if IS_WIN:
            run(["taskkill", "/PID", str(pid), "/T"] + (["/F"] if hard else []),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False)
        else:
            os.killpg(pid, signal.SIGKILL if hard else signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        pass


def job_for(pid: int, kernel32: Any = None) -> Any:
    """Windows: mette il processo in un Job Object che, chiuso, termina lui e TUTTI i discendenti (anche quelli rimasti
    in sottofondo dopo di lui, che taskkill /T non trova più). None se non riesce. I figli nati prima dell'assegnazione
    (pochi millisecondi) restano fuori."""
    import ctypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]
    try:
        k = kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)   # type: ignore[attr-defined]
        k.CreateJobObjectW.restype = ctypes.c_void_p
        k.OpenProcess.restype = ctypes.c_void_p
        job = k.CreateJobObjectW(None, None)
        if not job:
            return None
        info = Extended()
        info.basic.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = k.SetInformationJobObject(ctypes.c_void_p(job), 9, ctypes.byref(info), ctypes.sizeof(info))
        process = k.OpenProcess(0x0101, False, pid) if ok else None   # SET_QUOTA | TERMINATE
        if process:
            ok = k.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(process))
            k.CloseHandle(ctypes.c_void_p(process))
        if not process or not ok:
            k.CloseHandle(ctypes.c_void_p(job))
            return None
        return job
    except (OSError, AttributeError, ValueError):
        return None


def close_job(job: Any, kernel32: Any = None) -> None:
    if not job:
        return
    import ctypes
    k = kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)   # type: ignore[attr-defined]
    k.CloseHandle(ctypes.c_void_p(job))


# parità. Lavori programmati, avvio all'accesso, voce, app web, link pubblico, spegnimento e autocollaudo
# funzionano anche su macOS (launchd) e Windows (Utilità di pianificazione), vedi vabs/osservice.py. Restano solo
# due opzioni che riguardano cose che esistono SOLO su Linux (e altrove non servono): si spiega perché.
LINUX_ONLY = {"ollama_permesso": "--ollama-permission"}
NOT_NEEDED = {"--ollama-permission": "su Linux dà il permesso polkit al servizio di sistema di Ollama; su macOS e "
                                     "Windows Ollama è un'app dell'utente e non serve alcun permesso"}


def linux_only(args: Any) -> str:
    """Il nome della prima opzione chiesta che esiste solo su Linux, o ''."""
    for attr, flag in LINUX_ONLY.items():
        v = getattr(args, attr, None)
        if v is not None and v is not False and v != []:   # "" = opzione data senza valore
            return flag
    return ""


def lock_file(f: Any, blocking: bool = True) -> None:
    """Lock esclusivo su un file aperto (fcntl su Linux, msvcrt su Windows). OSError se è già preso e blocking=False."""
    if IS_WIN:
        import msvcrt
        f.seek(0)
        mode = msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK   # LK_LOCK riprova per ~10 s, poi OSError
        msvcrt.locking(f.fileno(), mode, 1)
    else:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))


def child_limits(fn: Callable[[], None] | None) -> dict[str, Any]:
    """preexec_fn (limiti nel figlio) solo dove esiste: su Windows non c'è."""
    return {} if IS_WIN or fn is None else {"preexec_fn": fn}


Handler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


async def perm_server(handle: Handler, sock_dir: str, use_tcp: bool | None = None
                      ) -> tuple[asyncio.AbstractServer, str, str]:
    """(server, indirizzo, segreto). Una richiesta = una riga JSON, una risposta = una riga JSON."""
    tcp = IS_WIN if use_tcp is None else use_tcp
    token = secrets.token_urlsafe(32) if tcp else ""

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        import json
        try:
            req = json.loads(await reader.readline())
            if tcp and not hmac.compare_digest(str(req.get("token") or ""), token):
                ans = {"ok": False, "message": "richiesta non autorizzata"}
            else:
                ans = await handle(req)
            writer.write((json.dumps(ans) + "\n").encode("utf-8"))
            await writer.drain()
        except Exception:  # noqa: BLE001 — una domanda rotta = permesso negato (il client chiude)
            pass
        finally:
            writer.close()

    if tcp:
        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        return server, f"tcp:127.0.0.1:{port}", token
    path = os.path.join(sock_dir, "permessi.sock")
    server = await asyncio.start_unix_server(serve, path=path)
    return server, path, ""


async def perm_request(address: str, req: dict[str, Any], timeout: float, token: str = "") -> dict[str, Any]:
    """Il lato del server MCP: manda la richiesta e aspetta la risposta (TimeoutError se l'utente non risponde)."""
    import json
    if address.startswith("tcp:"):
        host, _, port = address[4:].rpartition(":")
        if host not in ("127.0.0.1", "localhost"):
            raise OSError("indirizzo del ponte non locale")
        r, w = await asyncio.open_connection(host, int(port))
        req = {**req, "token": token}
    else:
        r, w = await asyncio.open_unix_connection(address)
    try:
        w.write((json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8"))
        await w.drain()
        return json.loads(await asyncio.wait_for(r.readline(), timeout) or b"{}")
    finally:
        w.close()


_INSTALL_DIR = str(Path(__file__).resolve().parent.parent)
_RUN = (f"import sys; sys.path.insert(0, {_INSTALL_DIR!r}); del sys.argv[0]; import runpy; "
        "runpy.run_module(sys.argv[0], run_name='__main__', alter_sys=True)")


def module_argv(module: str, *args: str, python: str | None = None) -> list[str]:
    """lancia un NOSTRO modulo da qualunque cartella. `python -m` e `python -c` mettono la cartella corrente davanti a
    tutto: un progetto con dentro vabs/sandbox.py (o json.py) veniva eseguito al posto nostro, FUORI dalla gabbia. Con -I no.
    -I ignora anche PYTHONUNBUFFERED e PYTHONUTF8: per questo -u e -X utf8."""
    return [python or sys.executable, "-I", "-u", "-X", "utf8", "-c", _RUN, module, *args]


@functools.lru_cache(maxsize=None)
def native_loads(name: str) -> bool:
    """importare `name` fa crollare il processo? Su Windows con un Visual C++ vecchio onnxruntime chiude Python con
    0xC0000005 (visto su un PC vero): nessun `except` lo ferma, quindi la prima prova si fa in un processo a parte."""
    if not IS_WIN or name in sys.modules:
        return True
    try:
        r = subprocess.run([sys.executable, "-I", "-c", f"import {name}"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


VCREDIST = "aggiorna Visual C++: https://aka.ms/vs/17/release/vc_redist.x64.exe"


def module_available(name: str) -> bool:
    """Il modulo è importabile (senza importarlo). Già caricato = sì; segnaposto None = no."""
    import importlib.util
    import sys
    if name in sys.modules:
        return sys.modules[name] is not None
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False
