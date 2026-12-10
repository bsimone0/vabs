"""
vabs/clicheck.py — Compatibilità del programma `claude` dopo un aggiornamento.

V.A.B.S usa opzioni e richieste di controllo del CLI (stream-json, permessi via MCP, set_model, apply_flag_settings…):
se un aggiornamento ne toglie una, il cervello si rompe in modo silenzioso. Quando la versione CAMBIA (una volta sola,
risultato in <dati>/claude_cli.json) si controlla, a costo zero (nessun token):
  - `claude --help` deve elencare tutte le opzioni in FLAGS;
  - il programma deve contenere le richieste di controllo in CONTROLS.
"""
from __future__ import annotations

import json
import mmap
import os
import subprocess
from pathlib import Path
from typing import Any

__all__ = ["FLAGS", "CONTROLS", "check"]

FLAGS = ("--input-format", "--output-format", "--permission-prompt-tool", "--mcp-config", "--strict-mcp-config",
         "--resume", "--model", "--effort", "--setting-sources", "--append-system-prompt", "--agents", "--tools",
         "--disable-slash-commands", "--no-session-persistence", "--settings", "--disallowedTools")
CONTROLS = (b"set_model", b"apply_flag_settings", b"effortLevel")   # senza virgolette: nella 2.1.339 il codice è impacchettato diversamente


def _version(binary: str) -> str:
    out = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=20)
    return (out.stdout or out.stderr).strip().split()[0] if (out.stdout or out.stderr).strip() else ""


def _probe(binary: str) -> list[str]:
    missing: list[str] = []
    helptext = subprocess.run([binary, "--help"], capture_output=True, text=True, timeout=30).stdout
    missing += [f for f in FLAGS if f not in helptext]
    real = os.path.realpath(binary)
    try:
        with open(real, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            missing += [c.decode().strip('"') for c in CONTROLS if mm.find(c) < 0]
    except (OSError, ValueError):
        pass   # programma non leggibile (es. script): si controllano solo le opzioni
    return missing


def check(data: Path | str, binary: str | None, force: bool = False) -> dict[str, Any]:
    """{"version", "missing": [...], "checked": bool (rifatto ora)}. Rifà il controllo solo se la versione è cambiata."""
    if not binary:
        return {"version": "", "missing": [], "checked": False}
    state = Path(data) / "claude_cli.json"
    try:
        ver = _version(binary)
    except (OSError, subprocess.SubprocessError):
        return {"version": "", "missing": ["(claude non si avvia)"], "checked": False}
    try:
        old = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    if not force and old.get("version") == ver:
        return {**old, "checked": False}
    try:
        res = {"version": ver, "missing": _probe(binary), "previous": old.get("version", "")}
    except (OSError, subprocess.SubprocessError) as e:
        res = {"version": ver, "missing": [f"(controllo non riuscito: {type(e).__name__})"], "previous": old.get("version", "")}
    try:
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps(res), encoding="utf-8")
    except OSError:
        pass
    return {**res, "checked": True}
