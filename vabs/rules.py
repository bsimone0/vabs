"""
vabs/rules.py — Le regole di Claude Code valgono anche per V.A.B.S (decisione dell'utente, 2026-12-04).

V.A.B.S legge le stesse istruzioni che legge Claude Code:
  1. globali:   ~/.claude/CLAUDE.md                 (VABS_RULES_GLOBAL per cambiarlo, "" = nessuno)
  2. progetto:  CLAUDE.md nella cartella di lavoro e nelle cartelle sopra (fino a /), come Claude Code
  3. import:    le righe `@file` (es. @STATO.md) vengono incluse, relative al file che le cita (max 2 livelli)

Il testo finisce nel system prompt dei modelli gratuiti e, all'inizio di ogni chat, nel primo messaggio al cervello Claude
(vabs/core.py resta isolato dalla memoria dell'utente: riceve SOLO queste regole, già tagliate).
Budget: MAX_CHARS caratteri in tutto (gli slot gratuiti piccoli hanno ~6000 token): ciò che avanza viene troncato con
l'indicazione del file da leggere. Il conteggio delle risposte (limite TURN_LIMIT per chat) lo fa il codice (agent.py),
non il modello: è deterministico e non costa token.
"""
from __future__ import annotations

import asyncio
import difflib
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from . import oscompat
from .agentignore import AgentIgnore, case_insensitive_fs

TURN_LIMIT = 10
WARN_FROM = 8                 # avviso alla 8ª e alla 9ª risposta
MAX_CHARS = 9000              # regole in tutto (≈ 2600 token)
MAX_FILE = 64_000             # CLAUDE.md più grandi = ignorati (non sono istruzioni); degli import si legge la FINE
_IMPORT = re.compile(r"(?:(?<=\s)|^)@((?:~|\.{1,2})?/?[\w./-]+\.\w+)")


IGNORED = "(import ignorato"


def global_file() -> Path | None:
    env = os.getenv("VABS_RULES_GLOBAL")
    if env is not None:
        return Path(env).expanduser() if env.strip() else None
    return Path.home() / ".claude" / "CLAUDE.md"


def project_files(cwd: str | Path) -> list[Path]:
    """CLAUDE.md da / verso la cartella di lavoro (le regole più vicine vengono per ultime, come in Claude Code)."""
    cwd = Path(cwd).resolve()
    found = [f for d in [cwd, *cwd.parents] if (f := d / "CLAUDE.md").is_file() or _held(f)]   # anche se un comando l'ha tolto
    return list(reversed(found))


def _big(p: Path) -> bool:
    try:
        return p.stat().st_size > MAX_FILE
    except OSError:
        return False


def _read(p: Path, tail: bool = False) -> str:
    try:
        if p.is_file() and p.stat().st_size <= MAX_FILE:
            return p.read_text(encoding="utf-8", errors="replace").strip()
        if tail and p.is_file():   # un STATO.md cresciuto spariva in silenzio; il lavoro recente è in fondo
            with p.open("rb") as fh:
                fh.seek(-MAX_FILE, os.SEEK_END)
                fh.readline()      # la prima riga è quasi sempre a metà
                return fh.read().decode("utf-8", errors="replace").strip()
    except OSError:
        pass
    return ""


def _expand(p: Path, seen: set[Path], depth: int = 0, guard: AgentIgnore | None = None, within: Path | None = None) -> list[tuple[Path, str]]:
    """[(file, testo)] del file e dei suoi import @file, in ordine. `within`: niente file fuori da quella cartella, link compresi (il CLAUDE.md di un progetto scaricato poteva mettere nel prompt «@~/Documenti/privato.txt», che read_file nega)."""
    rp = p.resolve()
    if rp in seen:
        return []
    held = _held(p) or _held(rp)
    if held is None and within is not None and not rp.is_relative_to(within):
        return [(rp, f"{IGNORED}: {p.name} è fuori dal progetto; spostalo dentro o importalo dal CLAUDE.md globale)")] if rp.is_file() else []
    seen.add(rp)
    text = (held["old"] and HELD_NOTE + held["old"]) if held else _read(rp, tail=depth > 0)
    if not text:
        return []
    out = [(rp if within is None or rp.is_relative_to(within) else Path(os.path.abspath(p)), text)]
    if depth < 2 and not _big(rp):   # nella coda di un file grande «@x» è storia, non un import
        for m in _IMPORT.finditer(text):
            ref = Path(m.group(1)).expanduser()
            ref = ref if ref.is_absolute() else rp.parent / ref
            if guard is not None and guard.is_ignored(ref):   # «@.env» non deve portare segreti nel prompt
                continue
            out += _expand(ref, seen, depth + 1, guard, within)
    return out


def _project_root(pf: Path) -> Path:
    """Fin dove arrivano gli import di un CLAUDE.md di progetto: la radice del suo repository git, altrimenti la sua cartella (mai la casa)."""
    d, home = pf.parent.resolve(), Path.home().resolve()
    for x in (d, *d.parents):
        if x == home or x in home.parents:
            break
        if (x / ".git").exists():
            return x
    return d


def sources(cwd: str | Path) -> list[tuple[str, Path, str]]:
    """[(etichetta, file, testo)]: globali, poi progetto con i loro import."""
    seen: set[Path] = set()
    out: list[tuple[str, Path, str]] = []
    guard = AgentIgnore(cwd)
    g = global_file()
    if g is not None:
        out += [("globali" if i == 0 else "importato", f, t) for i, (f, t) in enumerate(_expand(g, seen, guard=guard))]
    for pf in project_files(cwd):
        out += [("progetto" if i == 0 else "importato", f, t) for i, (f, t) in enumerate(_expand(pf, seen, guard=guard, within=_project_root(pf)))]
    return out


_AUTO_NOTES = {"stato.md", "vabs.md"}   # li scrive V.A.B.S a fine risposta: restano automatici
_RULE_NAMES = {"claude.md", "claude.local.md"}


def rule_files(cwd: str | Path) -> list[Path]:
    """Percorsi che finiscono nelle regole: i file letti oggi e gli @import non ancora creati (senza le note)."""
    found: dict[Path, None] = {}
    for _label, f, text in sources(cwd):
        found[f] = None
        for m in _IMPORT.finditer(text):
            ref = Path(m.group(1)).expanduser()
            found[(ref if ref.is_absolute() else f.parent / ref).resolve()] = None
    found.update(dict.fromkeys((Path(cwd).resolve() / "CLAUDE.md",)))
    return [p for p in found if p.name.lower() not in _AUTO_NOTES]


def is_rule_file(cwd: str | Path, path: str | Path, known: "list[Path] | None" = None) -> bool:
    """Scrivere qui cambia le istruzioni del modello? CLAUDE.md a ogni profondità e i file @importati (link compresi).
    In modalità normal serve il Sì/No."""
    p = Path(path)
    p = p if p.is_absolute() else Path(cwd) / p
    real = p.resolve()
    if p.name.lower() in _RULE_NAMES or real.name.lower() in _RULE_NAMES:
        return True
    ci = case_insensitive_fs(Path(cwd))
    for r in rule_files(cwd) if known is None else known:
        if real == r or (ci and str(real).lower() == str(r).lower()):
            return True
        try:
            if os.path.samefile(p, r):   # hard link
                return True
        except OSError:
            pass
    return False


# ---- regole cambiate da un comando (git checkout, merge, stash… le devono poter scrivere): il file resta com'è, ma finché
# l'utente non dice sì vale il testo di prima. Se poi il file lo cambia lui (o una scrittura approvata) torna a valere da solo.
HELD_FILE, ARMED_DIR = "regole_in_attesa.json", "regole_prima"   # nella cartella dati, coperta nella gabbia
HELD_NOTE = "(un comando ha cambiato questo file e l'utente non ha ancora approvato la versione nuova: vale questa, di prima)\n"
_cache: tuple[Any, dict[str, dict[str, Any]]] = (None, {})
_refused: set[tuple[str, str]] = set()   # (file, impronta): già chiesto e rifiutato in questa chat


def _data() -> Path:
    from .config import data_dir
    custom = os.getenv("VABS_RULES_DIR", "").strip()   # i test: mai nei dati veri (come VABS_UNDO_DIR)
    return Path(custom) if custom else data_dir()


def _key(p: str | Path) -> str:
    return os.path.normcase(os.path.abspath(p))


def _held_all() -> dict[str, dict[str, Any]]:
    global _cache
    f = _data() / HELD_FILE
    try:
        s = f.stat()
        stamp = (str(f), s.st_mtime_ns, s.st_size, s.st_ino)
        if _cache[0] != stamp:
            _cache = (stamp, {str(k): v for k, v in json.loads(f.read_text(encoding="utf-8")).items() if isinstance(v, dict) and "now" in v})
        return _cache[1]
    except (OSError, ValueError, AttributeError):
        return {}


def _mark(p: str | Path) -> str:
    """Impronta di ciò che c'è a quel percorso ("" = nessun file); per un link conta anche dove porta."""
    try:
        if not os.path.isfile(p):
            return ""
        s = os.stat(p)
        link = os.readlink(p) if os.path.islink(p) else ""
        return (f"{s.st_size}:{s.st_mtime_ns}" if s.st_size > 5_000_000 else hashlib.sha256(Path(p).read_bytes()).hexdigest()) + link
    except OSError:
        return "?"


def _held(p: str | Path) -> dict[str, Any] | None:
    got = _held_all().get(_key(p))
    return got if got and (got["now"] == _mark(p) or os.path.islink(p)) else None   # la destinazione di un link la può scrivere un altro comando


def _plain(p: Path) -> str:
    """Il testo del file come varrebbe adesso (un link che esce dal progetto non vale: vedi _expand)."""
    if os.path.islink(p) and p != global_file() and not p.resolve().is_relative_to(_project_root(p)):
        return ""
    return _read(p, tail=p.name.lower() not in _RULE_NAMES)


def _update(change: Callable[[dict[str, dict[str, Any]]], None]) -> None:
    from . import oscompat
    from .config import atomic_write
    f = _data() / HELD_FILE
    with open(f.with_suffix(".lock"), "a+", encoding="ascii") as lock:   # l'app e il lanciatore dei comandi di Claude insieme
        oscompat.lock_file(lock)
        d = {k: v for k, v in _held_all().items() if _held(k) and os.path.isdir(v.get("root", ""))}
        change(d)
        if d or f.exists():
            atomic_write(f, json.dumps(d, ensure_ascii=False))


def _watched(top: Path) -> list[Path]:
    from .sandbox import _rule_names
    outside = {f for _label, f, text in sources(top) if text.startswith(IGNORED)}   # un @import fuori dal progetto non vale: nemmeno si legge
    return [p for p in dict.fromkeys([*rule_files(top), *_rule_names(top)]) if p not in outside]


def seen(root: str | Path) -> dict[str, list[Any]]:
    """Prima di un comando che può scrivere le regole: {file: [impronta, testo in vigore]}."""
    top = Path(root).resolve()
    out = {}
    for p in _watched(top):
        held = _held(p)
        out[str(p)] = [_mark(p), held["old"] if held else _plain(p)]
    return out


def hold_changes(root: str | Path, before: dict[str, list[Any]]) -> list[str]:
    """Dopo il comando: i file di regole cambiati, creati o tolti restano in attesa del sì. I loro percorsi."""
    top = Path(root).resolve()
    todo = list(dict.fromkeys([*map(Path, before), *_watched(top)]))
    here = {_key(p) for p in rule_files(top)}
    texts = {t for _m, t in before.values() if t}
    held: dict[str, dict[str, Any]] = {}
    back: list[str] = []
    for p in todo:   # cresce: gli @import di un file cambiato, se nuovi, vanno approvati anche loro
        mark, (was, old) = _mark(p), before.get(str(p), ["", ""])
        if mark == was or _key(p) in held or (_key(p) not in here and not p.parent.is_dir()):   # sottocartella tolta: con lei le sue regole
            continue
        new = _plain(p)
        if new == old:   # `git stash pop`: è tornato com'era
            back.append(_key(p))
        elif old or _key(p) in here or new not in texts:   # «mv sub altrove»: le stesse regole, non nuove
            held[_key(p)] = {"path": str(p), "root": str(top), "now": mark, "old": old}
            todo += [r for m in _IMPORT.finditer(new) if top in (r := (p.resolve().parent / Path(m.group(1)).expanduser()).resolve()).parents
                     and r.name.lower() not in _AUTO_NOTES and str(r) not in before]
    if held or back:
        _update(lambda d: ([d.pop(k, None) for k in back], d.update(held)) and None)
    return [v["path"] for v in held.values()]


def waiting(cwd: str | Path) -> list[Path]:
    """Le regole in attesa che varrebbero in questa cartella e che l'utente non ha già rifiutato in questa chat."""
    data = _held_all()
    if not data:
        return []
    top = Path(cwd).resolve()
    here = {_key(p) for p in [*rule_files(top), *(d / "CLAUDE.md" for d in (top, *top.parents)), *filter(None, [global_file()])]}
    return [Path(v["path"]) for k, v in data.items() if k in here and _held(k) and (k, _mark(k)) not in _refused]


def held_now(paths: list[str]) -> list[str]:
    return [p for p in paths if _held(p)]


def arm(root: str | Path) -> None:
    """Per un comando che gira fuori dalla gabbia al posto del lanciatore (exec): dopo, il confronto lo fa settle()."""
    from .config import atomic_write
    folder = _data() / ARMED_DIR
    folder.mkdir(exist_ok=True, mode=0o700)
    atomic_write(folder / f"{os.getpid()}-{time.time_ns()}.json",
                 json.dumps({"root": str(Path(root).resolve()), "pid": os.getpid(), "seen": seen(root)}, ensure_ascii=False))


def settle(root: str | Path) -> list[str]:
    done: list[str] = []
    for f in sorted((_data() / ARMED_DIR).glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if d["root"] != str(Path(root).resolve()):
                continue
            if d["pid"] != os.getpid() and time.time() - f.stat().st_mtime < 86_400 and oscompat.pid_alive(int(d["pid"])):
                continue   # il comando è ancora in corso
            done += hold_changes(root, d["seen"])
            f.unlink(missing_ok=True)
        except (OSError, ValueError, KeyError, TypeError):
            f.unlink(missing_ok=True)
    return done


def again() -> None:
    """Chat nuova: ciò che era stato rifiutato si può richiedere."""
    _refused.clear()


async def ask(cwd: str | Path, confirm: Callable[[str, str], Awaitable[Any]]) -> tuple[list[str], list[str]]:
    """Chiede all'utente se le regole cambiate da un comando valgono. (approvate, rifiutate)."""
    top = Path(cwd).resolve()
    yes: list[str] = []
    no: list[str] = []
    for _ in range(8):   # un sì può portarsi dietro un @import cambiato anche lui
        files = await asyncio.to_thread(waiting, top)
        if not files:
            break
        shown = {_key(p): _mark(p) for p in files}
        same_text = {p.resolve() for p in files if os.path.islink(p)}   # CLAUDE.md → AGENTS.md: una volta sola
        files = [p for p in files if p not in same_text]
        names = [p.relative_to(top).as_posix() if top in p.parents else str(p) for p in files]
        body = []
        for p, name in zip(files, names):
            old, new = (_held(p) or {"old": ""})["old"], _plain(p)
            body.append("".join(ln.rstrip("\n") + "\n" for ln in difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{name}", f"b/{name}", n=1)))
        ok = bool(await confirm(f"Un comando ha cambiato le regole ({', '.join(names)}): seguire quelle nuove?",
                                "Con No il file resta com'è, ma continuano a valere le regole di prima.\n\n" + "\n".join(body)))
        same = {k for k, m in shown.items() if _mark(k) == m}   # cambiato mentre rispondeva: si richiede
        if ok:
            _update(lambda d: [d.pop(k, None) for k in same] and None)
        else:
            _refused.update((k, shown[k]) for k in shown)
        (yes if ok else no).extend(names)
    return yes, no


def load(cwd: str | Path, max_chars: int = MAX_CHARS) -> str:
    """Testo delle regole (vuoto se non ci sono CLAUDE.md). Troncato a max_chars con l'indicazione del file."""
    parts: list[str] = []
    left = max_chars
    for label, f, text in sources(cwd):
        head = f"### Regole {label}: {f}\n"
        if left <= len(head) + 80:
            parts.append(f"### (omesso per spazio: {f} — leggilo con read_file se serve)")
            continue
        room = left - len(head)
        if len(text) > room and label == "importato" and _big(f):   # di un file grande valgono le righe FINALI
            text = f"[… troncato l'inizio: il resto è in {f}, leggilo se serve]\n" + text[-max(room - 90, 40):]
        elif len(text) > room:
            text = text[: room - 70].rstrip() + f"\n[… troncato: il resto è in {f}, leggilo se serve]"
        parts.append(head + text)
        left -= len(head) + len(text)
    return "\n\n".join(parts)


CARD_CHARS = 10_000            # scheda progetto per il cervello Claude (≈ 2,8k token)
CARD_TAIL = 45                # righe finali dei file importati (es. STATO.md): lì c'è il lavoro recente


def card(cwd: str | Path, max_chars: int = CARD_CHARS) -> str:
    """ (proposta «più capace, pochi token»): SCHEDA PROGETTO per la sessione isolata di Claude. Regole e mappa del
    codice (CLAUDE.md) intere; dei file importati (STATO.md…) solo i titoli e le ULTIME righe, dove sta il lavoro recente
    (load ne dava la testa, cioè la storia vecchia, e tagliava il resto)."""
    parts: list[str] = []
    left = max_chars
    for label, f, text in sources(cwd):
        if label == "importato":
            lines = text.splitlines()
            heads = [ln for ln in lines[:-CARD_TAIL] if ln.startswith("#")]
            tail = lines[-CARD_TAIL:]
            text = "\n".join(heads + ([f"[… parte centrale omessa: leggi {f} se serve]"] if len(lines) > CARD_TAIL else []) + tail)
        head = f"### {'Stato/' if label == 'importato' else 'Regole '}{label}: {f}\n"
        if left <= len(head) + 80:
            parts.append(f"### (omesso per spazio: {f})")
            continue
        room = left - len(head)
        if len(text) > room:   # nei file importati si tengono le righe FINALI
            text = (f"[… inizio omesso: {f}]\n" + text[-(room - 60):]) if label == "importato" \
                else text[: room - 70].rstrip() + f"\n[… troncato: il resto è in {f}]"
        parts.append(head + text)
        left -= len(head) + len(text)
    return "\n\n".join(parts)


def turn_note(n: int, limit: int = TURN_LIMIT, project: bool = True) -> str:
    """Istruzione al modello per la risposta n della chat (il contatore lo mostra V.A.B.S, non il modello).
    project=False: una Chat, dove STATO.md non c'è."""
    s = (f"Questa è la risposta {n} di {limit} della chat: il contatore dei turni lo mostra già V.A.B.S: "
         "NON scriverlo e non citarlo, rispondi solo al messaggio dell'utente.")
    if project:
        s += (" Se in questo turno hai modificato file o preso decisioni e nella cartella esiste (o serve) STATO.md, "
              "aggiornalo alla fine con una modifica mirata (edit_file), breve, sotto le 120 righe.")
    if n >= limit:
        s += (" È l'ULTIMA risposta: completa il lavoro, aggiorna STATO.md e invita l'utente a scrivere /clear." if project
              else " È l'ULTIMA risposta: completala e invita l'utente ad aprire una chat nuova.")
    elif n >= WARN_FROM:
        s += f" Avvisa in una riga che la chat sta per raggiungere il limite di {limit} risposte."
    return s


def turn_banner(n: int, limit: int = TURN_LIMIT, project: bool = True) -> str:
    """Riga mostrata dall'interfaccia a inizio risposta."""
    if n > limit:
        return f"[Turno {n}/{limit}] limite superato: scrivi /clear per una chat nuova " + ("(il lavoro resta in STATO.md)" if project else "(questa resta nell'elenco)")
    if n == limit:
        return f"[Turno {n}/{limit}] ultima risposta: dopo scrivi /clear " + ("(il lavoro resta in STATO.md)" if project else "(questa resta nell'elenco)")
    if n >= WARN_FROM:
        return f"[Turno {n}/{limit}] ⚠ la chat sta per raggiungere il limite di {limit} risposte"
    return f"[Turno {n}/{limit}]"


__all__ = ["TURN_LIMIT", "WARN_FROM", "MAX_CHARS", "global_file", "project_files", "sources", "rule_files", "is_rule_file", "load", "card", "turn_note", "turn_banner"]
