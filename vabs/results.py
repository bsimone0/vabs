"""vabs/results.py — ToolResult condiviso tra tools.py e tools_ext.py (evita import circolari)."""
from __future__ import annotations

from dataclasses import dataclass

__all__ = ["ToolResult"]


@dataclass
class ToolResult:
    text: str
    ok: bool = True
    refused: bool = False      # rifiuto dell'utente: non conta come fallimento per l'anti-stallo
    diff: str | None = None    # per la UI
    summary: str = ""          # riga breve per la UI
