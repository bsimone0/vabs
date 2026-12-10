"""
vabs/clipboard.py — Copia negli appunti del sistema con programmi LOCALI (nessuna rete, nessun servizio esterno).

  copy_text(testo)              -> nome del programma usato ('wl-copy' | 'xclip' | 'xsel') oppure None se non ce n'è nessuno
  copy_or_save(testo, data)     -> (metodo|None, messaggio): se gli appunti non sono raggiungibili salva il testo in
                                   <data>/exports/chat-AAAAMMGG-HHMMSS.txt (permessi 600) e dice dove.

Debian + XFCE (X11):  sudo apt install xclip      ·   Wayland:  sudo apt install wl-clipboard
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

__all__ = ["copy_text", "copy_or_save", "export_text"]


def _candidates() -> list[list[str]]:
    out: list[list[str]] = []
    if os.getenv("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
        out.append(["wl-copy"])
    if os.getenv("DISPLAY"):
        if shutil.which("xclip"):
            out.append(["xclip", "-selection", "clipboard"])
        if shutil.which("xsel"):
            out.append(["xsel", "--clipboard", "--input"])
    return out


def copy_text(text: str) -> str | None:
    for cmd in _candidates():
        try:
            subprocess.run(cmd, input=text.encode("utf-8"), timeout=3, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)   # xclip resta in background: niente pipe aperte
            return cmd[0]
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def export_text(text: str, data: str | Path) -> Path:
    d = Path(data) / "exports"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    p = d / f"chat-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    return p


def copy_or_save(text: str, data: str | Path) -> tuple[str | None, str]:
    n = len(text)
    method = copy_text(text)
    if method:
        return method, f"✓ copiato negli appunti ({n} caratteri, via {method}). Incolla con Ctrl+V (nel terminale: Ctrl+Shift+V)."
    p = export_text(text, data)
    return None, (f"✓ nessun programma per gli appunti (installa: sudo apt install xclip): testo salvato in {p}  ({n} caratteri)")
