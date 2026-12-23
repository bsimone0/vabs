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

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Iterable

IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"
_state: dict[str, Any] = {}


def _q(p: str) -> str:
    return '"' + p.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _real(p: str | Path) -> str:
    return os.path.realpath(str(p))


# ------------------------------------------------------------------------------------------------ macOS
def mac_profile(root: str | Path, home: str | Path, tools: Iterable[str] = (), hide: Iterable[str] = (),
                net: bool = False, git_rw: bool = False, tmp: Iterable[str] = ()) -> str:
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
        out.append(f"(allow file-read* (literal {_q(h)}))")   # stat della home (molti programmi la cercano)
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
    out += [f"(deny file-read* file-write* (subpath {_q(_real(p))}))" for p in hide]
    if not net:
        out.append("(deny network*)")
    return "\n".join(out) + "\n"


def mac_wrap(argv: list[str], root: str | Path, guard: Any = None, net: bool = False, git_rw: bool = False) -> list[str]:
    from . import sandbox
    rootp = Path(root).resolve()
    home = Path.home()
    files, dirs = sandbox.masks(rootp, guard)
    prof = mac_profile(rootp, home, sandbox.home_tools(home), [*files, *dirs], net, git_rw, [tempfile.gettempdir()])
    # sandbox-exec non ripulisce l'ambiente (bwrap riceve jail_env): un lanciatore FUORI dalla gabbia lo filtra
    launch = [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(sandbox._INSTALL_DIR)!r}); "
              "from vabs.sandbox_os import _mac_exec; _mac_exec(sys.argv[1:])"]
    return [*launch, "/usr/bin/sandbox-exec", "-p", prof, *argv]


def _mac_exec(argv: list[str]) -> None:
    from . import sandbox
    os.execve(argv[0], argv, sandbox.jail_env(os.environ))


Runner = Callable[..., Any]


def _probe(wrap_fn: Callable[[list[str], Path], list[str]], shell: list[str], make_cmd: Callable[[Path, Path], str],
           run: Runner = subprocess.run, base: Path | None = None) -> tuple[bool, str]:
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
        r = run(argv, cwd=str(proj), capture_output=True, text=True, timeout=30)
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
        ok, why = _probe(lambda a, root: mac_wrap(a, root), ["/bin/bash", "-c"],
                         lambda bait, out: f"cat dentro.txt && echo s > scritto.txt; cat {bait} 2>&1; echo x > {out} 2>&1",
                         run)
        _state["mac_why"] = why
    _state["mac"] = ok
    return ok


# ------------------------------------------------------------------------------------------------ Windows
def _lowil_dir() -> Path:
    from .oscompat import data_base
    return data_base() / "lowil"


def win_low_cmd() -> Path:
    return _lowil_dir() / "cmd.exe"


def win_prepare(root: str | Path, run: Runner = subprocess.run) -> tuple[bool, str]:
    """Copia di cmd.exe etichettata integrità bassa + cartella del progetto scrivibile da integrità bassa."""
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    src = Path(sysroot) / "System32" / "cmd.exe"
    dst = win_low_cmd()
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            shutil.copy2(src, dst)
        for args in ([str(dst), "/setintegritylevel", "low"],
                     [str(Path(root).resolve()), "/setintegritylevel", "(OI)(CI)low"]):
            r = run(["icacls", *args], capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                return False, f"icacls {args[-1]}: {(r.stdout or r.stderr or '').strip()[:120]}"
        return True, ""
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{type(e).__name__}: {e}"[:160]


def win_wrap(argv: list[str], root: str | Path | None = None) -> list[str]:
    """Il comando (e i suoi figli) a integrità bassa: `cmd /d /c "<riga>"`."""
    return [str(win_low_cmd()), "/d", "/s", "/c", '"' + subprocess.list2cmdline(argv) + '"']


def win_available(root: str | Path, run: Runner = subprocess.run) -> bool:
    """Integrità bassa pronta E provata davvero (per questa cartella). Risultato memorizzato per cartella."""
    if os.getenv("VABS_WIN_LOWIL", "").lower() in ("off", "0", "no") or not IS_WIN:
        return False
    key = "win:" + str(Path(root).resolve())
    if key in _state:
        return _state[key]
    ok, why = win_prepare(root, run)
    if ok:
        # la prova usa una cartella temporanea etichettata come il progetto
        def wrap(a: list[str], proj: Path) -> list[str]:
            win_prepare(proj, run)
            return win_wrap(a, proj)
        ok, why = _probe(wrap, ["cmd", "/d", "/c"],
                         lambda bait, out: f"type dentro.txt && echo s> scritto.txt & echo x> \"{out}\"", run)
        # integrità bassa NON impedisce di leggere: il controllo «esca letta» qui non vale → si guarda solo la scrittura
        if not ok and why == "file della home LETTO":
            ok, why = True, ""
    _state[key] = ok
    _state["win_why"] = why
    return ok


def why_not() -> str:
    return str(_state.get("mac_why") or _state.get("win_why") or "")
