"""
Annulla automatico (G1): istantanea git PRIVATA della cartella di lavoro prima di ogni modifica (write/edit/bash
del vecchio agente, Edit/Write/Bash di Claude). «annulla l'ultima modifica» (a parole) o /annulla la ripristina.

Il repo è separato (data_dir()/undo/<hash>.git con work-tree = cartella): indice, ref e stash dell'utente non si toccano.
Istantanee uguali alla precedente non si ripetono. Prima di annullare, lo stato attuale va in refs/vabs/redo
(nulla si perde). VABS_UNDO=off le spegne.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from .config import data_dir

__all__ = ["begin_turn", "snapshot", "asnapshot", "preview", "restore", "history", "undo_last", "is_undo_request"]

REF, REDO = "refs/vabs/undo", "refs/vabs/redo"
AFTER = "refs/vabs/after"   # com'era la cartella a fine richiesta (per non attribuirle quello che cambia dopo)
SHOW_MAX = 300_000          # byte: oltre, un file non si mostra nel diff
EXCLUDES = ["allegati/incognito-*/", ".git/", ".venv/", "venv/", "node_modules/", "__pycache__/", "*.pyc", ".vabs/", "logs/",
            ".env", ".env.*", "*.vault", ".mypy_cache/", ".pytest_cache/"]   # niente segreti né roba rigenerabile
MAX_FILES = 20000
_TURN: dict[str, tuple[str, str]] = {}   # cartella -> (id, testo) della richiesta in corso (si annulla la richiesta intera)


def _turn_file(root: Path) -> Path:
    return git_dir(root).with_suffix(".turn")


def begin_turn(root: Path | str, text: str) -> None:
    """Nuova richiesta dell'utente: le istantanee che seguono appartengono a lei. Scritta anche su file:
    le deleghe di Claude girano nel processo MCP e devono finire nella STESSA richiesta."""
    turn = (f"{time.time():.6f}", " ".join((text or "").split())[:80])
    _TURN[str(Path(root).resolve())] = turn
    try:
        f = _turn_file(Path(root))
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(turn[0] + "\n" + turn[1], encoding="utf-8")
    except OSError:
        pass


def _turn_of(root: Path) -> tuple[str, str]:
    try:
        tid, _, text = _turn_file(root).read_text(encoding="utf-8").partition("\n")
        if tid:
            return tid, text
    except OSError:
        pass
    return _TURN.get(str(root.resolve()), ("", ""))


_UNDO_RX = re.compile(r"\b(annulla|annullare|disfa|ripristina|torna\s+indietro)\b.{0,40}\b(modific\w*|cambiament\w*)"
                      r"|\b(undo|revert|roll\s+back)\b.{0,40}\b(change|changes|edit|edits)\b", re.I)   # anche in inglese


def enabled() -> bool:
    return os.getenv("VABS_UNDO", "").lower() not in ("off", "0", "no") and shutil.which("git") is not None


def covered(root: Path | str, path: Path | str) -> bool:
    """«annulla» potrà rimettere questo file com'è ora? No per .git, file esclusi dalle istantanee
    (EXCLUDES, .gitignore), istantanee spente o git assente. Nel dubbio: no."""
    if not enabled():
        return False
    root = Path(root).resolve()
    p = Path(path)
    p = (p if p.is_absolute() else root / p).resolve()
    if p != root and root not in p.parents:
        return False
    rel = p.relative_to(root).as_posix() if p != root else "."
    if rel == ".git" or rel.startswith(".git/"):
        return False
    try:
        _init(root)
        g = git_dir(root)   # check-ignore non accetta --literal-pathspecs (usato da _git)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_DIR=str(g), GIT_WORK_TREE=str(root), LC_ALL="C")
        r = subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, "check-ignore", "-q", "--no-index", "--", rel],
                           cwd=root, env=env, capture_output=True, timeout=30)
        return r.returncode == 1
    except Exception:  # noqa: BLE001
        return False


def uncovered_in(root: Path | str, path: Path | str, limit: int = 3) -> list[str]:
    """File (o sottocartelle .git) dentro path che «annulla» NON recupera — al massimo limit."""
    root = Path(root).resolve()
    p = Path(path)
    p = p if p.is_absolute() else root / p
    if not p.exists() and not p.is_symlink():
        return []
    if p.is_symlink() or not p.is_dir():
        return [] if covered(root, p) else [str(p)]
    if ".git" in p.parts or not enabled():
        return [str(p)]
    found: list[str] = []
    try:
        for d, dirs, _files in os.walk(p):
            if ".git" in dirs:
                found.append(os.path.join(d, ".git"))
                dirs.remove(".git")
            if len(found) >= limit:
                return found
        _init(root)
        rel = p.resolve().relative_to(root).as_posix() if p.resolve() != root else "."
        out = _git(root, "ls-files", "-z", "-o", "-i", "--exclude-standard", "--directory", "--", rel, check=False).stdout
        found += [x for x in out.decode(errors="replace").split("\0") if x][: limit - len(found)]
    except Exception:  # noqa: BLE001
        return [str(p)]
    return found


def undo_base() -> Path:
    """cartella degli archivi di annullamento. VABS_UNDO_DIR la sposta (i test la mettono nella loro cartella
    temporanea); senza, resta data_dir/undo come sempre."""
    custom = os.getenv("VABS_UNDO_DIR", "").strip()
    return Path(custom).expanduser() if custom else data_dir() / "undo"


def git_dir(root: Path) -> Path:
    return undo_base() / (hashlib.sha1(str(Path(root).resolve()).encode(), usedforsecurity=False).hexdigest()[:16] + ".git")


def _git(root: Path, *args: str, inp: bytes | None = None, check: bool = True) -> subprocess.CompletedProcess:
    root = Path(root).resolve()
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_DIR=str(git_dir(root)), GIT_WORK_TREE=str(root), GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    cmd = ["git", "-c", "user.name=vabs", "-c", "user.email=vabs@localhost", "-c", "commit.gpgsign=false",
           "-c", "core.hooksPath=" + os.devnull, "-c", "core.autocrlf=false", "--literal-pathspecs", *args]
    p = subprocess.run(cmd, cwd=root, env=env, input=inp, capture_output=True, timeout=30)
    if check and p.returncode != 0:
        raise RuntimeError(p.stderr.decode(errors="replace").strip()[:300] or f"git {args[0]} fallito")
    return p


def _ok_root(root: Path) -> bool:
    root = Path(root).resolve()
    return root.is_dir() and root not in (Path("/"), Path.home().resolve())


def _init(root: Path) -> None:
    g = git_dir(root)
    if (g / "HEAD").exists():
        ex, want = g / "info" / "exclude", "\n".join(EXCLUDES) + "\n"   # le esclusioni nuove valgono anche per le istantanee già cominciate
        if not ex.is_file() or ex.read_text(encoding="utf-8") != want:
            (g / "info").mkdir(exist_ok=True)
            ex.write_text(want, encoding="utf-8")
        return
    g.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "--git-dir", str(g), "init", "-q"], capture_output=True, timeout=30, check=True)
    subprocess.run(["git", "--git-dir", str(g), "config", "core.bare", "false"], capture_output=True, timeout=30, check=True)
    (g / "info").mkdir(exist_ok=True)
    (g / "info" / "exclude").write_text("\n".join(EXCLUDES) + "\n", encoding="utf-8")
    (g / "vabs-root").write_text(str(Path(root).resolve()), encoding="utf-8")


def _rev(root: Path, ref: str) -> str:
    p = _git(root, "rev-parse", "-q", "--verify", ref + "^{commit}", check=False)
    return p.stdout.decode().strip() if p.returncode == 0 else ""


def _current_tree(root: Path) -> str:
    files = _git(root, "ls-files", "-z", "-c", "-o", "--exclude-standard").stdout.count(b"\0")
    if files > MAX_FILES:
        raise RuntimeError(f"cartella troppo grande per le istantanee ({files} file)")
    _git(root, "add", "-A")
    return _git(root, "write-tree").stdout.decode().strip()


def snapshot(root: Path | str, label: str) -> str | None:
    """Istantanea dello stato attuale (prima di una modifica). None = spento/non possibile (mai un errore)."""
    root = Path(root)
    if not enabled() or not _ok_root(root):
        return None
    try:
        _init(root)
        tree, head = _current_tree(root), _rev(root, REF)
        turn, ttext = _turn_of(root)
        if head and _git(root, "rev-parse", head + "^{tree}").stdout.decode().strip() == tree \
                and _info(root, head)[2] == turn:
            return head
        msg = f"{int(time.time())} {label[:200]}" + (f"\n\nturn: {turn} {ttext}" if turn else "")
        args = ["commit-tree", tree, "-m", msg] + (["-p", head] if head else [])
        sha = _git(root, *args).stdout.decode().strip()
        _git(root, "update-ref", REF, sha)
        return sha
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return None


async def asnapshot(root: Path | str, label: str) -> str | None:
    return await asyncio.to_thread(snapshot, root, label)


def _info(root: Path, sha: str) -> tuple[float, str, str, str]:
    """(quando, etichetta, id richiesta, testo richiesta)."""
    msg = _git(root, "log", "-1", "--format=%B", sha).stdout.decode().strip()
    first, _, rest = msg.partition("\n")
    ts, _, label = first.partition(" ")
    turn, ttext = "", ""
    for line in rest.splitlines():
        if line.startswith("turn: "):
            turn, _, ttext = line[6:].partition(" ")
    return (float(ts) if ts.isdigit() else 0.0), label, turn, ttext


def _changes(root: Path, sha: str, tree: str) -> list[tuple[str, str]]:
    """(stato, file) per tornare da `tree` (attuale) a `sha`: A = file nuovo da togliere, M/D = da ripristinare."""
    out = _git(root, "diff-tree", "-r", "--no-renames", "--name-status", "-z", sha + "^{tree}", tree).stdout.decode(errors="replace")
    parts = out.split("\0")
    return [(parts[i], parts[i + 1]) for i in range(0, len(parts) - 1, 2) if parts[i]]


def preview(root: Path | str) -> dict[str, Any] | None:
    """L'ultima istantanea diversa dallo stato attuale (quella che /annulla ripristinerebbe), o None."""
    root = Path(root)
    if not enabled() or not _ok_root(root) or not (git_dir(root) / "HEAD").exists():
        return None
    tree, sha = _current_tree(root), _rev(root, REF)
    while sha:
        ch = _changes(root, sha, tree)
        if ch:
            ts, label, turn, ttext = _info(root, sha)
            if turn:   # la richiesta intera: si risale alla prima istantanea della stessa richiesta
                while (par := _rev(root, sha + "^")) and _info(root, par)[2] == turn:
                    sha = par
                ts, label = _info(root, sha)[:2]
                ch = _changes(root, sha, tree)
            return {"sha": sha, "when": ts, "label": label, "changes": ch, "tree": tree, "request": ttext}
        sha = _rev(root, sha + "^")
    return None


def restore(root: Path | str, pv: dict[str, Any]) -> list[str]:
    """Ripristina l'istantanea di preview(); lo stato attuale resta in refs/vabs/redo. Righe di riepilogo."""
    root = Path(root).resolve()
    cur = _git(root, "commit-tree", pv["tree"], "-m", f"{int(time.time())} prima di annullare").stdout.decode().strip()
    _git(root, "update-ref", REDO, cur)
    lines = _apply(root, pv)
    parent = _rev(root, pv["sha"] + "^")
    if parent:
        _git(root, "update-ref", REF, parent)
    else:
        _git(root, "update-ref", "-d", REF)
    return lines


def _apply(root: Path, pv: dict[str, Any]) -> list[str]:
    back, gone = [], []
    for st, path in pv["changes"]:
        (gone if st == "A" else back).append(path)
    if back:
        _git(root, "checkout", pv["sha"], "--pathspec-from-file=-", "--pathspec-file-nul", inp="\0".join(back).encode())
    for path in gone:
        p = root / path
        if p.is_symlink() or p.is_file():
            p.unlink()
        d = p.parent
        while d != root and d.is_dir() and not any(d.iterdir()):
            d.rmdir()
            d = d.parent
    return [f"↩ ripristinato: {p}" for p in back] + [f"✗ tolto (era nuovo): {p}" for p in gone]


def redo_turn(root: Path | str, paths: list[str]) -> str | None:
    """ «Rigenera», a fine richiesta: "" = non ha scritto niente (scritture rifiutate); l'id della richiesta = i file si possono rimettere
    com'erano; None = qualcosa non è fra le istantanee, quindi la risposta non si rifà."""
    root = Path(root)
    try:
        if not all(covered(root, p) for p in dict.fromkeys(paths)):
            return None
        turn, head = _turn_of(root)[0], _rev(root, REF)
        return None if not turn else turn if head and _info(root, head)[2] == turn else ""
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return None


def last_turn(root: Path | str, turn: str) -> dict[str, Any] | None:
    """Ciò che quella richiesta ha cambiato, se è ancora l'ultima e da allora nella cartella non è cambiato altro (una modifica a mano
    dell'utente, o di un'altra chat, non si butta). Altrimenti None."""
    root = Path(root)
    head, after = _rev(root, REF), _rev(root, AFTER)
    if not turn or not head or not after or not (_info(root, head)[2] == _info(root, after)[2] == turn) or _changes(root, after, tree := _current_tree(root)):
        return None
    pv = preview(root)
    if pv is None or _info(root, pv["sha"])[2] != turn:   # scritti e rimessi com'erano nella stessa richiesta
        pv = {"sha": head, "changes": [], "tree": tree}
    return {**pv, "head": head, "after": after}


def bring_back(root: Path | str, pv: dict[str, Any]) -> None:
    """La risposta nuova non è arrivata: i file tornano com'erano prima di restore(), e con loro la storia di «annulla»."""
    root = Path(root).resolve()
    was = _git(root, "commit-tree", pv["tree"], "-m", f"{int(time.time())} risposta di prima").stdout.decode().strip()
    _apply(root, {"sha": was, "changes": _changes(root, was, _current_tree(root))})
    _git(root, "update-ref", REF, pv["head"])
    _git(root, "update-ref", AFTER, pv["after"])


def mark_after(root: Path | str) -> None:
    """fine della richiesta in corso. Si segna com'è la cartella solo se la richiesta ha fatto istantanee: una
    domanda senza modifiche non tocca il segno di quella prima. Mai un errore."""
    root = Path(root)
    try:
        if not enabled() or not _ok_root(root) or not (git_dir(root) / "HEAD").exists():
            return
        turn, text = _turn_of(root)
        head = _rev(root, REF)
        if not turn or not head or _info(root, head)[2] != turn:
            return
        sha = _git(root, "commit-tree", _current_tree(root), "-m", f"{int(time.time())} dopo\n\nturn: {turn} {text}").stdout.decode().strip()
        _git(root, "update-ref", AFTER, sha)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        pass


def _blob(root: Path, tree: str, path: str) -> bytes | None:
    """Contenuto del file in quell'albero (vuoto se non c'è), None se è oltre SHOW_MAX."""
    spec = f"{tree}:{path}"
    size = _git(root, "cat-file", "-s", spec, check=False)
    if size.returncode != 0:
        return b""
    if int(size.stdout or b"0") > SHOW_MAX:
        return None
    return _git(root, "cat-file", "blob", spec, check=False).stdout


def _file_diff(root: Path, old: str, new: str, path: str, redact: Callable[[str], str]) -> str:
    """Il filtro segreti passa sui due file INTERI e il confronto si fa dopo: in un pezzo di diff la riga con il nome
    della chiave può essere rimasta fuori."""
    a, b = _blob(root, old, path), _blob(root, new, path)
    if a is None or b is None:
        return "(file troppo grande: non mostrato)"
    if b"\0" in a or b"\0" in b or not (a or b):
        return "(file binario o vuoto)"
    ta, tb = (redact(x.decode(errors="replace")) for x in (a, b))
    if ta == tb:
        return "(cambiata solo una parte oscurata)" if a != b else "(cambiati solo i permessi)"
    with tempfile.TemporaryDirectory(prefix="vabs-diff-") as t:   # solo testo già filtrato
        fa, fb = Path(t) / "a", Path(t) / "b"
        fa.write_bytes(ta.encode(errors="replace"))
        fb.write_bytes(tb.encode(errors="replace"))
        txt = _git(root, "diff", "--no-index", "--text", "--no-color", "--no-ext-diff", "--no-textconv", "--", str(fa), str(fb),
                   check=False).stdout.decode(errors="replace")
    at = txt.find("\n@@ ")
    if at < 0:
        raise RuntimeError(f"confronto non riuscito: {path}")
    return txt[at + 1:]


def diff_last(root: Path | str, skip: Callable[[str], bool] = lambda p: False, max_files: int = 40,
              max_chars: int = 20000, redact: Callable[[str], str] = lambda s: s) -> dict[str, Any]:
    """/254: cosa ha cambiato l'ultima richiesta con modifiche, file per file, fino alla sua fine (mark_after).
    `later` = file cambiati DOPO: non si mostrano, ma /annulla riporta indietro anche quelli. `exact` falso = fine della
    richiesta sconosciuta (richieste vecchie): si confronta con adesso. `skip` = file da non mostrare (.agentignore): se ne
    dice solo il numero. Sola lettura: nessun file toccato."""
    root = Path(root)
    pv = preview(root)
    if pv is None:
        return {"files": [], "request": "", "when": 0, "hidden": 0, "more": 0, "later": 0, "exact": True}
    end, later, exact = pv["tree"], 0, False
    after, turn = _rev(root, AFTER), _info(root, pv["sha"])[2]
    if after and turn and _info(root, after)[2] == turn:
        end, exact = after + "^{tree}", True
        end = _git(root, "rev-parse", end).stdout.decode().strip()
        later = len(_changes(root, after, pv["tree"]))
    changes = _changes(root, pv["sha"], end)
    base = _git(root, "rev-parse", pv["sha"] + "^{tree}").stdout.decode().strip()
    shown = [(st, p) for st, p in changes if not skip(p)]
    out = []
    for st, path in shown[:max_files]:
        body = _file_diff(root, base, end, path, redact)
        out.append({"path": path, "status": st, "diff": body[:max_chars], "cut": len(body) > max_chars})
    return {"files": out, "request": pv.get("request") or pv["label"], "when": pv["when"], "later": later, "exact": exact,
            "hidden": len(changes) - len(shown), "more": max(0, len(shown) - max_files)}


def history(root: Path | str, limit: int = 10) -> list[str]:
    root = Path(root)
    if not (git_dir(root) / "HEAD").exists() or not _rev(root, REF):
        return []
    out = _git(root, "log", f"-{limit}", "--format=%B%x00", REF).stdout.decode(errors="replace")
    rows = []
    for msg in (m.strip() for m in out.split("\0")):
        ts, _, label = msg.split("\n", 1)[0].partition(" ")
        if ts.isdigit():
            rows.append(f"{time.strftime('%d/%m %H:%M:%S', time.localtime(int(ts)))}  prima di: {label}")
    return rows


def _describe(pv: dict[str, Any]) -> str:
    when = time.strftime("%H:%M:%S", time.localtime(pv["when"])) if pv["when"] else "?"
    files = [("nuovo, verrà tolto: " if st == "A" else "torna com'era: ") + p for st, p in pv["changes"][:30]]
    more = len(pv["changes"]) - 30
    head = f"richiesta «{pv['request']}» (tutte le sue modifiche), iniziata alle {when}" if pv.get("request") \
        else f"istantanea delle {when}, prima di: {pv['label']}"
    return head + "\n" + "\n".join(files) + (f"\n… e altri {more}" if more > 0 else "")


async def undo_last(root: Path | str, confirm: Callable[[str, str], Awaitable[bool]]) -> str:
    """Annulla l'ultima modifica con Sì/No dell'utente. Testo per la UI."""
    if not enabled():
        return "annullamento spento (VABS_UNDO=off) o git non installato"
    try:
        pv = await asyncio.to_thread(preview, root)
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        return f"✗ annullamento non possibile: {e}"
    if pv is None:
        return "niente da annullare: nessuna modifica registrata in questa cartella"
    detail = _describe(pv)
    if not await confirm("Annullare l'ultima modifica?", detail):
        return "annullamento rifiutato: nulla è cambiato"
    try:
        lines = await asyncio.to_thread(restore, root, pv)
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        return f"✗ annullamento fallito: {e}"
    return "\n".join(["✓ ultima modifica annullata", *lines, "(lo stato di prima è conservato: refs/vabs/redo)"])


def is_undo_request(text: str) -> bool:
    t = (text or "").strip()
    return 0 < len(t) <= 100 and bool(_UNDO_RX.search(t))
