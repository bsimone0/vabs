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

import os
import re
from pathlib import Path

from .agentignore import AgentIgnore, case_insensitive_fs

TURN_LIMIT = 10
WARN_FROM = 8                 # avviso alla 8ª e alla 9ª risposta
MAX_CHARS = 9000              # regole in tutto (≈ 2600 token)
MAX_FILE = 64_000             # CLAUDE.md più grandi = ignorati (non sono istruzioni); degli import si legge la FINE
_IMPORT = re.compile(r"(?:(?<=\s)|^)@((?:~|\.{1,2})?/?[\w./-]+\.\w+)")


def global_file() -> Path | None:
    env = os.getenv("VABS_RULES_GLOBAL")
    if env is not None:
        return Path(env).expanduser() if env.strip() else None
    return Path.home() / ".claude" / "CLAUDE.md"


def project_files(cwd: str | Path) -> list[Path]:
    """CLAUDE.md da / verso la cartella di lavoro (le regole più vicine vengono per ultime, come in Claude Code)."""
    cwd = Path(cwd).resolve()
    found = [d / "CLAUDE.md" for d in [cwd, *cwd.parents] if (d / "CLAUDE.md").is_file()]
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
    if within is not None and not rp.is_relative_to(within):
        return [(rp, f"(import ignorato: {p.name} è fuori dal progetto; spostalo dentro o importalo dal CLAUDE.md globale)")] if rp.is_file() else []
    seen.add(rp)
    text = _read(rp, tail=depth > 0)
    if not text:
        return []
    out = [(rp, text)]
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
