"""
vabs/sessions.py — Cronologia delle chat salvata su disco, con stato attiva / chiusa / programmata.

  store = SessionStore(data_dir)
  meta  = store.new(cwd, mode, task, origin="interactive")      # origin: "interactive" | "job:<nome>"
  store.save(meta, ctx.messages, ctx.summary)                   # a fine di ogni turno
  store.mark_live(meta.id) / store.release(meta.id)             # file .live col PID: "attiva" finché il processo vive
  store.list(jobs={"report"})   store.load("ultima" | id | prefisso)

File in ~/.local/share/vabs/sessions/ (permessi 600): <id>.json (messaggi) + <id>.meta (metadati leggeri per l'elenco).
ARCHIVIO: una chat CHIUSA ha .json e .transcript.jsonl dentro <id>.zip (deflate); il .meta resta fuori, così
elenchi/ricerche per titolo non aprono nulla. Si legge dallo zip senza scompattare (load/transcript); una scrittura
(save/transcript_add, chat ripresa) scompatta prima. Si archivia a release e, all'avvio, le chiuse ferme da 10 min.
PRIVACY: i messaggi sono salvati IN CHIARO (il sanitizer lavora solo verso l'LLM e la sua mappa vive in RAM: un file con segnaposto
non sarebbe ripristinabile dopo il riavvio). La cartella è in DEFAULT_DENY di .agentignore e ha permessi 700.
"""
from __future__ import annotations

import contextlib
import functools
import json
import os
import secrets
import threading
import time
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import aimark
from .config import atomic_write

__all__ = ["SessionStore", "SessionMeta", "pid_alive"]

# lucchetto della cartella delle chat (più processi: TUI, app web, lavori, deleghe MCP). Prova di stress con 6
# processi sulla stessa chat: senza lucchetto si perdevano righe (e uno zip appena creato poteva sparire con i file in chiaro).
_TL = threading.local()
_PLOCK = threading.Lock()


def _lock_fd(fd: int, on: bool) -> None:
    try:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX if on else fcntl.LOCK_UN)
        return
    except ImportError:
        pass
    try:   # Windows
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        if not on:
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            return
        for _ in range(600):
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                time.sleep(0.05)
    except ImportError:
        pass


@contextlib.contextmanager
def _dir_lock(d: Path):  # type: ignore[no-untyped-def]
    if getattr(_TL, "depth", 0):          # già dentro (stesso thread): rientrante
        _TL.depth += 1
        try:
            yield
        finally:
            _TL.depth -= 1
        return
    with _PLOCK:
        fd = os.open(d / ".lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _lock_fd(fd, True)
            _TL.depth = 1
            try:
                yield
            finally:
                _TL.depth = 0
                _lock_fd(fd, False)
        finally:
            os.close(fd)


def _locked(fn):  # type: ignore[no-untyped-def]
    @functools.wraps(fn)
    def wrap(self, *a, **k):  # type: ignore[no-untyped-def]
        with _dir_lock(self.dir):
            return fn(self, *a, **k)
    return wrap


PACKED = ("json", "transcript.jsonl")   # dentro lo zip; .meta e .live restano fuori
IDLE_ARCHIVE = 600                       # s: all'avvio si archiviano le chiuse non toccate da almeno 10 min


@dataclass
class SessionMeta:
    id: str
    cwd: str
    created: float
    updated: float
    title: str = ""
    mode: str = "normal"
    task: str = "smart"
    origin: str = "interactive"
    messages: int = 0
    extra: dict[str, Any] = field(default_factory=dict)


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class SessionStore:
    def __init__(self, data: str | Path) -> None:
        self.dir = Path(data) / "sessions"
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            self.dir.chmod(0o700)
        except OSError:
            pass
        try:
            self.compact()
        except Exception:  # noqa: BLE001 - l'archivio non deve mai impedire l'avvio
            pass

    # ------------------------------------------------------------------ archivio zip
    def _zip(self, sid: str) -> Path:
        return self.dir / f"{sid}.zip"

    @_locked
    def _read(self, sid: str, ext: str) -> str | None:
        """Contenuto di <sid>.<ext>: file in chiaro se c'è, altrimenti dallo zip (senza scompattare)."""
        p = self.dir / f"{sid}.{ext}"
        try:
            if p.is_file():
                return p.read_text(encoding="utf-8")
            z = self._zip(sid)
            if z.is_file():
                with zipfile.ZipFile(z) as zf:
                    return zf.read(f"{sid}.{ext}").decode("utf-8")
        except (OSError, KeyError, zipfile.BadZipFile, UnicodeDecodeError):
            pass
        return None

    @_locked
    def archive(self, sid: str) -> bool:
        """Comprime .json e .transcript.jsonl della chat in <sid>.zip (600) e toglie i file in chiaro."""
        if self.live_pid(sid):
            return False
        files = [self.dir / f"{sid}.{e}" for e in PACKED if (self.dir / f"{sid}.{e}").is_file()]
        if not files:
            return False
        z = self._zip(sid)
        try:
            before = {f: (f.stat().st_mtime_ns, f.stat().st_size) for f in files}
        except OSError:
            return False
        keep: dict[str, bytes] = {}
        if z.is_file():   # zip vecchio con membri non riscritti: si conservano
            try:
                with zipfile.ZipFile(z) as zf:
                    keep = {n: zf.read(n) for n in zf.namelist() if n not in {f.name for f in files}}
            except (OSError, zipfile.BadZipFile):
                return False
        tmp = z.with_name(z.name + ".tmp")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as fh, zipfile.ZipFile(fh, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
                for n, data in keep.items():
                    zf.writestr(n, data)
                for f in files:
                    zf.write(f, f.name)
            with zipfile.ZipFile(tmp) as zf:   # verifica prima di cancellare gli originali
                if zf.testzip() is not None:
                    raise zipfile.BadZipFile("crc")
            # un altro processo ha scritto mentre si comprimeva: niente zip, restano i file in chiaro (si riprova dopo)
            if any((f.stat().st_mtime_ns, f.stat().st_size) != before[f] for f in files):
                raise OSError("chat modificata durante l'archiviazione")
            os.replace(tmp, z)
        except (OSError, zipfile.BadZipFile):
            try:
                tmp.unlink()
            except OSError:
                pass
            return False
        for f in files:
            try:
                f.unlink()
            except OSError:
                pass
        return True

    @_locked
    def unpack(self, sid: str) -> None:
        """Chat archiviata che riceve una scrittura (ripresa): torna in chiaro e lo zip sparisce."""
        z = self._zip(sid)
        if not z.is_file():
            return
        try:
            with zipfile.ZipFile(z) as zf:
                for e in PACKED:
                    name = f"{sid}.{e}"
                    if name in zf.namelist() and not (self.dir / name).exists():
                        atomic_write(self.dir / name, zf.read(name).decode("utf-8"))
            z.unlink()
        except (OSError, KeyError, zipfile.BadZipFile, UnicodeDecodeError):
            pass

    def compact(self, idle: float = IDLE_ARCHIVE) -> int:
        """Archivia le chat chiuse (nessun processo vivo) con file in chiaro fermi da almeno `idle` secondi."""
        now, n = time.time(), 0
        for p in self.dir.glob("*.live"):   # chat aperte e mai salvate da un processo ormai morto: .live orfano
            if not (self.dir / f"{p.name[:-5]}.meta").exists():
                self.live_pid(p.name[:-5])     # pid morto → toglie il file
        for p in self.dir.glob("*.meta"):
            sid = p.name[:-5]
            plain = [self.dir / f"{sid}.{e}" for e in PACKED if (self.dir / f"{sid}.{e}").is_file()]
            try:
                if not plain or now - max(f.stat().st_mtime for f in plain) < idle:
                    continue
            except OSError:
                continue
            n += self.archive(sid)
        return n

    # ------------------------------------------------------------------ creazione / salvataggio
    def new(self, cwd: str | Path, mode: str = "normal", task: str = "smart", origin: str = "interactive", title: str = "") -> SessionMeta:
        now = time.time()
        sid = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + "-" + secrets.token_hex(2)
        return SessionMeta(sid, str(cwd), now, now, title, mode, task, origin)

    @_locked
    def transcript_add(self, sid: str, role: str, text: str) -> None:
        """Trascrizione COMPLETA della chat (mai riassunta né accorciata, a differenza dei messaggi): per /copy tutto."""
        try:
            self.unpack(sid)
            with (self.dir / f"{sid}.transcript.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.time(), "role": role, "text": text, **aimark.flag(role)}, ensure_ascii=False) + "\n")   # marcatura leggibile da macchina
        except OSError:
            pass

    def transcript(self, sid: str) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for ln in (self._read(sid, "transcript.jsonl") or "").splitlines():
            try:
                r = json.loads(ln)
                out.append((str(r["role"]), str(r["text"])))
            except (ValueError, KeyError, TypeError):
                continue
        return out

    @_locked
    def save(self, meta: SessionMeta, messages: list[dict[str, Any]], summary: str = "") -> None:
        meta.updated = time.time()
        meta.messages = len(messages)
        if not meta.title:
            first = next((m.get("content") for m in messages if m.get("role") == "user" and isinstance(m.get("content"), str)), "")
            meta.title = " ".join(first.split())[:70]
        self.unpack(meta.id)
        atomic_write(self.dir / f"{meta.id}.json", json.dumps({"summary": summary, "messages": messages}, ensure_ascii=False))
        atomic_write(self.dir / f"{meta.id}.meta", json.dumps(asdict(meta), ensure_ascii=False))

    # ------------------------------------------------------------------ stato "attiva"
    def mark_live(self, sid: str) -> None:
        atomic_write(self.dir / f"{sid}.live", str(os.getpid()))

    def release(self, sid: str) -> None:
        try:
            (self.dir / f"{sid}.live").unlink()
        except OSError:
            pass
        try:
            self.archive(sid)   # chat chiusa → zip
        except Exception:  # noqa: BLE001
            pass

    def live_pid(self, sid: str) -> int | None:
        p = self.dir / f"{sid}.live"
        try:
            pid = int(p.read_text().strip())
        except (OSError, ValueError):
            return None
        if pid_alive(pid):
            return pid
        try:
            p.unlink()  # file orfano di un processo morto
        except OSError:
            pass
        return None

    def state(self, meta: SessionMeta, jobs: set[str] | frozenset[str] = frozenset()) -> str:
        if self.live_pid(meta.id):
            return "attiva"
        if meta.origin.startswith("job:") and meta.origin[4:] in jobs:
            return "programmata"
        return "chiusa"

    # ------------------------------------------------------------------ lettura
    def _metas(self) -> list[SessionMeta]:
        out = []
        for p in self.dir.glob("*.meta"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                out.append(SessionMeta(**d))
            except (OSError, ValueError, TypeError):
                continue
        return sorted(out, key=lambda m: m.updated, reverse=True)

    def list(self, jobs: set[str] | frozenset[str] = frozenset(), state: str | None = None, limit: int = 50) -> list[tuple[SessionMeta, str]]:
        rows = [(m, self.state(m, jobs)) for m in self._metas()]
        if state:
            rows = [r for r in rows if r[1] == state]
        return rows[:limit]

    def find(self, key: str) -> SessionMeta | None:
        metas = self._metas()
        if key in ("ultima", "last", ""):
            return metas[0] if metas else None
        exact = [m for m in metas if m.id == key]
        if exact:
            return exact[0]
        part = [m for m in metas if m.id.startswith(key)]
        return part[0] if len(part) == 1 else None

    def load(self, key: str) -> tuple[SessionMeta, list[dict[str, Any]], str] | None:
        meta = self.find(key)
        if meta is None:
            return None
        try:
            d = json.loads(self._read(meta.id, "json") or "")
        except ValueError:
            return None
        return meta, list(d.get("messages", [])), str(d.get("summary", ""))

    @_locked
    def delete(self, sid: str) -> bool:
        gone = False
        for ext in ("json", "meta", "live", "transcript.jsonl", "zip"):
            try:
                (self.dir / f"{sid}.{ext}").unlink()
                gone = True
            except OSError:
                pass
        return gone
