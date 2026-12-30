"""
vabs/sandbox_os.py — isolamento dei comandi su macOS e Windows (2026-12-15).

Scritto SENZA un Mac o un Windows veri su cui provarlo: per questo ogni backend si accende SOLO se supera una prova
reale all'avvio (controllo positivo + negativo con file esca), come privato/controllo.py. Se la prova fallisce, V.A.B.S
resta com'era: nessuna gabbia, ogni comando chiede Sì/No. Codice non provato non può quindi dare una falsa sicurezza.

macOS   `sandbox-exec` (incluso nel sistema) con un profilo SBPL generato: home NON leggibile (tranne progetto e
        strumenti di sviluppo), scritture solo nel progetto e nelle cartelle temporanee, file di .agentignore coperti,
        .git in sola lettura per i comandi non git, rete spenta salvo i comandi confermati. Equivale alla gabbia Linux,
        senza limiti RAM/processi e, con la rete accesa, senza distinguere internet dalla rete locale.
Windows livello di integrità BASSO (meccanismo di Windows usato dai browser): una copia di cmd.exe etichettata «low»
        fa girare il comando e tutti i suoi figli a integrità bassa → NON possono scrivere nei file dell'utente fuori
        dalla cartella del progetto (etichettata «low» per permetterlo). NON impedisce letture né rete: per questo su
        Windows ogni comando continua a chiedere Sì/No; è una protezione IN PIÙ, non una gabbia completa.
"""
from __future__ import annotations

import filecmp
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Iterable

IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"
_state: dict[str, Any] = {}
BOX_MARK = "vabs-gabbia-"   # nome dei due file che esistono solo durante mac_sweep
BOX_TWIN = "-ok"
MAC_ESCAPES = ("/usr/bin/open", "/usr/bin/osascript", "/bin/launchctl")


def _q(p: str) -> str:
    return '"' + p.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _real(p: str | Path) -> str:
    return os.path.realpath(str(p))


# ------------------------------------------------------------------------------------------------ macOS
def mac_profile(root: str | Path, home: str | Path, tools: Iterable[str] = (), hide: Iterable[str] = (),
                net: bool = False, git_rw: bool = False, tmp: Iterable[str] = (), ro: Iterable[str | Path] = (),
                extra: bool = False) -> str:
    """Profilo SBPL. In SBPL, a parità di operazione vince l'ULTIMA regola che corrisponde: prima i divieti larghi,
    poi le eccezioni, infine le coperture (che devono vincere su tutto)."""
    r, h = _real(root), _real(home)
    temps = [_real(t) for t in (*tmp, "/private/tmp", "/private/var/folders") if t]
    out = ["(version 1)", "(allow default)",
           "(deny file-write* (subpath \"/\"))",
           f"(allow file-write* (subpath {_q(r)}))",
           *[f"(allow file-write* (subpath {_q(t)}))" for t in temps],
           '(allow file-write* (literal "/dev/null") (literal "/dev/zero") (literal "/dev/dtracehelper") '
           '(regex #"^/dev/tty") (regex #"^/dev/fd/"))']
    if r != h:   # con --dir ~ la home È il progetto: restano solo le coperture (stesso limite dichiarato su Linux)
        out.append(f"(deny file-read* (subpath {_q(h)}))")
        out += [f"(allow file-read* (subpath {_q(_real(t))}))" for t in tools]
        out.append(f"(allow file-read* (subpath {_q(r)}))")
        out.append(f"(allow file-read-metadata (literal {_q(h)}))")   # stat della home; non l'elenco dei nomi
        # e delle cartelle fra la home e il progetto (solo stat, non l'elenco): con ~/progetti/app «git init» si
        # fermava su «Invalid path ~/progetti: Operation not permitted»
        out += [f"(allow file-read-metadata (literal {_q(str(p))}))" for p in Path(r).parents if str(p).startswith(h + os.sep)]
    git = os.path.join(r, ".git")
    if not git_rw:
        out.append(f"(deny file-write* (subpath {_q(git)}))")
    elif os.path.lexists(git):
        out.append(f"(deny file-write* (literal {_q(git)}))")   # scrivibile dentro, ma non si sposta né si toglie
    from .sandbox import PROTECTED
    for name in PROTECTED:   # come su Linux, i file usati FUORI dalla gabbia non si riscrivono. Dentro .git solo
        p = os.path.join(r, name)   # quelli che esistono (così «git init» riesce); gli altri nomi sempre, perché un
        if os.path.lexists(p) or not name.startswith(".git/"):   # processo in sottofondo li creerebbe DOPO la pulizia
            out += [f"(deny file-write* (subpath {_q(q)}))" for q in dict.fromkeys((p, _real(p)))
                    if q == p or q.startswith(r + os.sep)]
    from .sandbox import MAX_WALK, scan_protected
    nested = [os.path.join(r, rel) for rel, kind in scan_protected(r, MAX_WALK)
              if kind == "bare-item" or (kind != "bare" and "/" in rel)]
    for p in nested:   # annidati che esistono (i nuovi li toglie la pulizia, così clone e init riescono)
        if os.path.basename(p) == ".git" and os.path.isdir(p):
            rule = "literal" if git_rw else "subpath"
            out.append(f"(deny file-write* ({rule} {_q(p)}))")
        elif _real(p) == p:
            out.append(f"(deny file-write* (subpath {_q(p)}))")
    keep: list[str] = []   # i divieti sono per percorso: rinominare una cartella antenata li aggirerebbe
    for p in (*(_real(x) for x in hide), *(os.path.join(r, n) for n in PROTECTED if os.path.lexists(os.path.join(r, n))),
              *nested):
        d = os.path.dirname(p)
        while d.startswith(r + os.sep):
            keep.append(d)
            d = os.path.dirname(d)
    keep += [r] + [str(x) for x in Path(r).parents if str(x) != os.path.dirname(str(x))]
    out += [f"(deny file-write-unlink (literal {_q(d)}))" for d in dict.fromkeys(keep)]
    # programmi e vie che fanno eseguire qualcosa FUORI dalla gabbia (vale il percorso: una copia del binario non è
    # fermata dalla prima riga). Le operazioni di `extra` si usano solo se la prova sul Mac le accetta.
    out.append("(deny process-exec " + " ".join(f"(literal {_q(b)})" for b in MAC_ESCAPES) + ")")
    if extra:
        out += ["(deny appleevent-send)", "(deny lsopen)", "(deny job-creation)",
                "(deny signal)", "(allow signal (target same-sandbox))"]   # niente kill ai programmi fuori (provato su Mac)
    out += [f"(deny file-write* (subpath {_q(_real(p))}))" for p in ro]
    out += [f"(deny file-read* file-write* (subpath {_q(_real(p))}))" for p in hide]
    if not net:
        out.append("(deny network*)")
    return "\n".join(out) + "\n"


def _mark_dir() -> str:
    """Nella home, dove nessuna gabbia scrive: in /private/tmp un comando potrebbe togliere il segno, e senza segno tutti sembrano dentro."""
    return _real(Path.home() / ".cache")


def mac_wrap(argv: list[str], root: str | Path, guard: Any = None, net: bool = False, git_rw: bool = False,
             ro: Iterable[str | Path] = ()) -> list[str]:
    from . import sandbox
    rootp = Path(root).resolve()
    home = Path.home()
    files, dirs = sandbox.masks(rootp, guard)
    prof = mac_profile(rootp, home, sandbox.home_tools(home), [*files, *dirs], net, git_rw, [tempfile.gettempdir()], ro, bool(_state.get("mac_extra")))
    mark = os.path.join(_mark_dir(), BOX_MARK + secrets.token_hex(8))   # il segno di QUESTA gabbia (vedi mac_sweep)
    prof += f"(allow file-read* (literal {_q(mark + BOX_TWIN)}))\n(deny file-write* (literal {_q(mark)}) (literal {_q(mark + BOX_TWIN)}))\n(deny file-read-data (literal {_q(mark)}))\n"
    # sandbox-exec non ripulisce l'ambiente (bwrap riceve jail_env): un lanciatore FUORI dalla gabbia lo filtra
    launch = [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(sandbox._INSTALL_DIR)!r}); "
              "from vabs.sandbox_os import _mac_exec; _mac_exec(sys.argv[1:])"]
    return [*launch, "/usr/bin/sandbox-exec", "-p", prof, *argv]


def _mac_inside(mark: str) -> Callable[[int], bool]:
    """Dice se un processo è nella gabbia di `mark`: non può leggere il segno ma può leggere il suo gemello (chi è libero legge tutti e due,
    un'altra app isolata da macOS nessuno dei due). I due file devono ESISTERE: di un percorso che non c'è `sandbox_check` risponde «vietato»
    per qualunque processo, e così non si trovava mai nessuno (visto su un Mac vero)."""
    import ctypes
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    lib.sandbox_check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]   # il percorso è un argomento variabile: su Apple Silicon va lasciato fuori
    lib.sandbox_check.restype = ctypes.c_int
    try:
        kind = 1 | ctypes.c_int.in_dll(lib, "SANDBOX_CHECK_NO_REPORT").value   # 1 = percorso; senza riga nel registro di sistema
    except ValueError:
        kind = 1

    def inside(pid: int) -> bool:
        return lib.sandbox_check(pid, b"file-read-data", kind, ctypes.c_char_p(os.fsencode(mark))) == 1 \
            and lib.sandbox_check(pid, b"file-read-data", kind, ctypes.c_char_p(os.fsencode(mark + BOX_TWIN))) == 0
    return inside


def _my_pids() -> list[int]:
    r = subprocess.run(["/bin/ps", "-x", "-o", "pid="], capture_output=True, text=True, timeout=10)
    return [int(x) for x in r.stdout.split() if x.isdigit() and int(x) != os.getpid()]


def mac_sweep(argv: list[str], root: str | Path, inside: Callable[[int], bool] | None = None) -> int:
    """chi si stacca dal gruppo (setsid) sopravviveva al comando. Si chiudono tutti i processi rimasti in QUELLA gabbia, a giri finché
    non ce ne sono più (uno può crearne altri mentre si chiude). Ritorna quanti. Mai eccezioni: se il sistema non risponde resta come prima."""
    found = re.search(re.escape(BOX_MARK) + r"[0-9a-f]{16}", "\n".join(map(str, argv)))
    mark = os.path.join(_mark_dir(), found[0]) if found else ""
    if not found or not (IS_MAC or inside):
        return 0
    done, files = 0, [] if inside else [mark, mark + BOX_TWIN]
    try:
        if files:
            os.makedirs(_mark_dir(), exist_ok=True)
        for f in files:
            os.close(os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))   # nome già occupato = si rinuncia
        test = inside or _mac_inside(mark)
        for _ in range(20):
            left = [p for p in _my_pids() if test(p)]
            if not left or test(os.getpid()):   # noi siamo fuori: se risultiamo dentro il segno è sparito, e non si chiude nessuno
                break
            for p in left:
                try:
                    os.kill(p, signal.SIGKILL)
                    done += 1
                except OSError:
                    pass
            time.sleep(0.02)
    except Exception:  # noqa: BLE001
        pass
    finally:
        for f in files:
            try:
                os.unlink(f)
            except OSError:
                pass
    return done


def _mac_exec(argv: list[str]) -> None:
    from . import sandbox
    os.execve(argv[0], argv, sandbox.jail_env(os.environ))


Runner = Callable[..., Any]


def _probe(wrap_fn: Callable[[list[str], Path], list[str]], shell: list[str], make_cmd: Callable[[Path, Path], str],
           run: Runner = subprocess.run, base: Path | None = None,
           env: dict[str, str] | None = None) -> tuple[bool, str]:
    """Prova vera: dentro la gabbia si legge e scrive nel progetto (controllo positivo); NON si legge l'esca della
    home e NON si scrive fuori (controllo negativo). (ok, motivo)."""
    base = base or (Path.home() / ".cache")
    base.mkdir(parents=True, exist_ok=True)
    proj = Path(tempfile.mkdtemp(prefix="vabs-prova-", dir=str(base)))
    token = "VABS-PROVA-" + os.urandom(6).hex()
    bait = base / f"vabs-esca-{os.getpid()}.txt"
    outside = base / f"vabs-fuori-{os.getpid()}.txt"
    try:
        bait.write_text(token)
        (proj / "dentro.txt").write_text("ok")
        argv = wrap_fn([*shell, make_cmd(bait, outside)], proj)
        r = run(argv, cwd=str(proj), capture_output=True, text=True, timeout=30, env=env)
        out = (r.stdout or "") + (r.stderr or "")
        if not (proj / "scritto.txt").exists():
            return False, "la gabbia non lavora nella cartella (controllo positivo fallito)"
        if outside.exists():
            return False, "scrittura fuori dalla cartella RIUSCITA"
        if token in out:
            return False, "file della home LETTO"
        return True, ""
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{type(e).__name__}: {e}"[:160]
    finally:
        for p in (bait, outside):
            try:
                p.unlink()
            except OSError:
                pass
        shutil.rmtree(proj, ignore_errors=True)


def mac_available(run: Runner = subprocess.run) -> bool:
    if "mac" in _state:
        return _state["mac"]
    ok = False
    if IS_MAC and os.path.exists("/usr/bin/sandbox-exec"):
        for extra in (True, False):   # profilo completo; se il Mac non lo accetta, quello di base
            _state["mac_extra"] = extra
            ok, why = _probe(lambda a, root: mac_wrap(a, root), ["/bin/bash", "-c"],
                             lambda bait, out: f"cat dentro.txt && echo s > scritto.txt; cat {bait} 2>&1; echo x > {out} 2>&1",
                             run)
            if ok:
                break
        _state["mac_why"] = why
    _state["mac"] = ok
    return ok


# ------------------------------------------------------------------------------------------------ Windows
def _lowil_dir() -> Path:
    from .oscompat import data_base
    return data_base() / "lowil"


def win_low_cmd() -> Path:
    return _lowil_dir() / "cmd.exe"


def win_env() -> dict[str, str]:
    """la cartella temporanea dell'utente non è scrivibile da integrità bassa: se ne usa una propria."""
    tmp = str(_lowil_dir() / "tmp")
    return {"TEMP": tmp, "TMP": tmp}


_held: dict[str, int] = {}


def _hold(path: Path) -> bool:
    """Tiene aperta la cartella finché V.A.B.S è acceso, senza concedere la rinomina. L'etichetta media ferma chi scrive DENTRO, ma se la
    cartella che la contiene è «bassa» un comando la può rinominare e metterne un'altra al suo posto (provato su Windows 11)."""
    if str(path) in _held or not IS_WIN:
        return True
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    # 1 = elencare (con i soli attributi Windows non applica la condivisione); 3 = altri leggono e scrivono, NON eliminano né rinominano
    h = k.CreateFileW(str(path), 1, 3, None, 3, 0x02000000, None)
    if h in (None, ctypes.c_void_p(-1).value):
        return False
    _held[str(path)] = h
    return True


def _own() -> list[Path]:
    """Le cartelle di V.A.B.S: codice (con `.env` e `.venv`), dati, copia di cmd.exe."""
    from .config import data_dir, vabs_home
    return [p.resolve() for p in (vabs_home(), data_dir(), _lowil_dir())]


def win_shield(root: Path, run: Runner = subprocess.run) -> tuple[bool, str]:
    """V.A.B.S sta dentro la cartella di lavoro = etichetta media sua, PRIMA che la cartella diventi «bassa». Senza, un comando poteva
    riscrivere il codice di V.A.B.S, e .NET rifiutava le sue librerie: la finestra dell'app non partiva più."""
    for own in _own():
        if root == own or own in root.parents:
            return False, "è la cartella di V.A.B.S"
    for own in _own():
        if root in own.parents and own.is_dir():
            r = run(["icacls", str(own), "/setintegritylevel", "(OI)(CI)M"], capture_output=True, text=True, timeout=180)
            if r.returncode != 0 or not _hold(own):
                return False, f"la cartella contiene V.A.B.S e non riesco a proteggerlo {(r.stdout or r.stderr or '').strip()[:80]}".strip()
    return True, ""


def win_damaged(run: Runner = subprocess.run) -> bool:
    """La cartella di V.A.B.S è già «bassa» per colpa di quella sopra (prima di)? Allora anche il suo python.exe gira «basso»: non può
    ripararsi da solo, né aprire la finestra. Lo sistema install.ps1."""
    if not IS_WIN:
        return False
    try:
        r = run(["icacls", str(_own()[0])], capture_output=True, text=True, timeout=30)
        return "(I)(OI)(CI)(NW)" in (r.stdout or "")   # etichetta EREDITATA: la mette solo win_prepare su una cartella di lavoro
    except (OSError, subprocess.SubprocessError):
        return False


def win_prepare(root: str | Path, run: Runner = subprocess.run) -> tuple[bool, str]:
    """Copia di cmd.exe etichettata integrità bassa + cartella del progetto scrivibile da integrità bassa."""
    dst = win_low_cmd()
    try:
        _lowil_dir().mkdir(parents=True, exist_ok=True)
        ok, why = win_shield(Path(root).resolve(), run)
        if not ok:
            return False, why
        _copy_if_changed()
        Path(win_env()["TEMP"]).mkdir(parents=True, exist_ok=True)
        for args in ([str(dst), "/setintegritylevel", "low"], [win_env()["TEMP"], "/setintegritylevel", "(OI)(CI)low"],
                     [str(Path(root).resolve()), "/setintegritylevel", "(OI)(CI)low"]):
            r = run(["icacls", *args], capture_output=True, text=True, timeout=180)   # una cartella con molti file vuole più di 30 s
            if r.returncode != 0:
                return False, f"icacls {args[-1]}: {(r.stdout or r.stderr or '').strip()[:120]}"
        return True, ""
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{type(e).__name__}: {e}"[:160]


def _copy_if_changed() -> bool:
    """La copia è a integrità bassa, quindi un comando «low» la può riscrivere: deve restare uguale a quella di
    Windows. True se è stata (ri)creata."""
    src = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "cmd.exe"
    dst = win_low_cmd()
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and filecmp.cmp(src, dst, shallow=False):
        return False
    dst.unlink(missing_ok=True)
    shutil.copy2(src, dst)
    return True


def _still_genuine(run: Runner) -> bool:
    try:
        if _copy_if_changed():
            r = run(["icacls", str(win_low_cmd()), "/setintegritylevel", "low"], capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                win_low_cmd().unlink(missing_ok=True)   # senza etichetta non va usata
                return False
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def _script(text: str, ext: str) -> str:
    """Il testo del comando in un file (cartella a integrità media: da «low» non si riscrive)."""
    folder = _lowil_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("cmd-*"):
        try:
            if time.time() - old.stat().st_mtime > 86_400:
                old.unlink()
        except OSError:
            pass
    fd, path = tempfile.mkstemp(prefix="cmd-", suffix=ext, dir=folder)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write(text if ext == ".sh" else "@chcp 65001 >nul\r\n@" + text + "\r\n")
    return Path(path).as_posix() if ext == ".sh" else path


def win_wrap(argv: list[str], root: str | Path | None = None) -> list[str]:
    """Il comando (e i suoi figli) a integrità bassa: `cmd /d /c call programma argomenti`.

    Sulla riga di cmd.exe non va MAI testo del comando: Python rifà le virgolette (\\") e cmd non le capisce, quindi
    `&` o `|` scritti tra virgolette diventavano comandi. Il testo passa da un file."""
    if len(argv) == 3 and argv[1] == "-c":
        parts = [argv[0], _script(argv[2], ".sh")]
    elif len(argv) == 4 and argv[1:3] == ["/d", "/c"]:
        parts = [_script(argv[3], ".cmd")]
    else:
        parts = list(argv)
    for p in parts:   # tra virgolette (c'è uno spazio) cmd ignora &|<>(); «%», «^» e «"» mai
        if set(p) & set('"%^\r\n') or (not set(p) & {" ", "\t"} and set(p) & set("&|<>()!")):
            raise OSError(f"percorso non adatto a cmd.exe: {p[:80]}")
    return [str(win_low_cmd()), "/d", "/c", "call", *parts]


def win_available(root: str | Path, run: Runner = subprocess.run) -> bool:
    """Integrità bassa pronta E provata davvero (per questa cartella). Risultato memorizzato per cartella."""
    if os.getenv("VABS_WIN_LOWIL", "").lower() in ("off", "0", "no") or not IS_WIN:
        return False
    key = "win:" + str(Path(root).resolve())
    if key in _state:
        return _state[key] and _still_genuine(run)
    from .oscompat import find_bash
    bash = find_bash()
    ok, why = win_prepare(root, run) if bash else (False, "bash assente")
    if ok:
        # la prova usa una cartella temporanea etichettata come il progetto, e la stessa bash dei comandi veri
        def wrap(a: list[str], proj: Path) -> list[str]:
            win_prepare(proj, run)
            return win_wrap(a, proj)
        # integrità bassa NON impedisce di leggere: si guarda solo la scrittura. Deve anche modificare un file che
        # c'era già e scrivere nei temporanei, sennò ogni comando vero si romperebbe
        ok, why = _probe(wrap, [bash, "-c"],
                         lambda bait, out: ('cat dentro.txt && echo s >> dentro.txt && echo t > "$TEMP/vabs-prova" && '
                                            f'echo s > scritto.txt; echo x > "{out.as_posix()}"'),
                         run, env={**os.environ, **win_env()})
    _state[key] = ok
    _state["win_why"] = why
    return ok


def why_not() -> str:
    return str(_state.get("mac_why") or _state.get("win_why") or "")
