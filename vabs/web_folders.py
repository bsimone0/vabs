"""
vabs/web_folders.py — Cartelle di lavoro che l'admin può scegliere dall'app.

Di serie: la cartella del servizio (~/progetti) e le sue sottocartelle. Le altre si autorizzano SOLO dal PC, una per una:
  ./vabs.sh --web-cartelle                    elenco
  ./vabs.sh --web-cartelle aggiungi ~/sito    autorizza (vale anche per le sottocartelle)
  ./vabs.sh --web-cartelle togli ~/sito
Mai: la home intera, cartelle di sistema, cartelle nascoste (~/.ssh, ~/.config…), il programma V.A.B.S e i suoi dati. Il
controllo si rifà a ogni cambio, sul percorso vero: un link simbolico verso fuori non passa.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .kinds import CHAT_FOLDER

APP_HOME = Path(__file__).resolve().parent.parent


def _file(data: Path) -> Path:
    return data / "web_folders.json"


def why_not(path: Path, data: Path, home: Path | None = None) -> str:
    """Perché la cartella non può essere scelta dall'app ('' = va bene). `path` già risolto."""
    from .commands import forbidden_workdir
    from .sandbox import home_private
    home = Path(os.path.realpath(home or Path.home()))
    if not path.is_dir():
        return "cartella inesistente"
    if path == path.parent or not home_private(path, home) or forbidden_workdir(path):
        return "tutto il disco, la home intera o una cartella di sistema"
    if home in path.parents and any(x.startswith(".") for x in path.relative_to(home).parts):
        return "cartella nascosta della home (chiavi e configurazioni)"
    for own in (APP_HOME, Path(os.path.realpath(data))):
        if path == own or own in path.parents or path in own.parents:
            return "contiene V.A.B.S o i suoi dati"
    return ""


def load(data: Path) -> list[Path]:
    try:
        rows = json.loads(_file(data).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [Path(x) for x in rows if isinstance(x, str)] if isinstance(rows, list) else []


def _save(data: Path, rows: list[Path]) -> None:
    tmp = _file(data).with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump([str(p) for p in rows], f, ensure_ascii=False)
    os.replace(tmp, _file(data))


def check(path: str | Path, base: Path, data: Path) -> tuple[Path, str]:
    """(percorso vero, motivo del no o ''). I percorsi relativi partono dalla cartella del servizio."""
    base = Path(os.path.realpath(base))
    p = Path(os.path.realpath(base / os.path.expanduser(str(path))))
    if p == base:   # la cartella del servizio l'ha scelta l'utente sul PC
        return p, "" if p.is_dir() else "cartella inesistente"
    # un'autorizzazione vale per il percorso vero registrato: se al suo posto ora c'è un link, non vale più
    roots = [base] + [r for r in load(data) if Path(os.path.realpath(r)) == r]
    inside = [r for r in roots if p == r or r in p.parents]
    if not inside:
        return p, why_not(p, data) or "non autorizzata: dal PC, ./vabs.sh --web-cartelle aggiungi PERCORSO"
    if all(any(x.startswith(".") for x in p.relative_to(r).parts) for r in inside):   # sotto OGNI radice, non solo la base
        return p, "cartella nascosta"
    return p, why_not(p, data)


def choices(base: Path, data: Path, limit: int = 40) -> list[Path]:
    """Le cartelle da proporre: quella del servizio, le sue sottocartelle dirette, quelle autorizzate."""
    base = Path(os.path.realpath(base))
    try:
        subs = sorted(d for d in base.iterdir() if d.is_dir() and not d.is_symlink() and d.name not in ("allegati", CHAT_FOLDER))   # quella delle Chat non è un progetto
    except OSError:
        subs = []
    return [p for p in [base, *load(data), *subs] if not check(p, base, data)[1]][:limit]


def cli(data: Path, args: list[str], out: Any = print) -> int:
    rows = load(data)
    if not args:
        out("cartelle che l'app può usare oltre a quella del servizio (e alle sue sottocartelle):")
        for p in rows:
            bad = why_not(p, data)
            out(f"  {p}" + (f"  ✗ non più valida: {bad}" if bad else ""))
        if not rows:
            out("  nessuna")
        out("comandi: --web-cartelle aggiungi PERCORSO · togli PERCORSO")
        return 0
    act, raw = args[0], " ".join(args[1:]).strip()
    if act not in ("aggiungi", "add", "togli", "remove") or not raw:
        out("uso: --web-cartelle [aggiungi|togli PERCORSO]")
        return 1
    p = Path(os.path.realpath(os.path.expanduser(raw)))
    if act in ("togli", "remove"):
        if p not in rows:
            out(f"✗ non era autorizzata: {p}")
            return 1
        _save(data, [r for r in rows if r != p])
        out(f"✓ tolta: {p}")
        return 0
    bad = why_not(p, data)
    if bad:
        out(f"✗ {p}: {bad}")
        return 1
    if p not in rows:
        _save(data, [*rows, p])
    out(f"✓ autorizzata: {p} (con le sottocartelle). Dall'app V.A.B.S potrà leggere e scrivere lì; per toglierla: --web-cartelle togli {p}")
    return 0
