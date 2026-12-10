"""
vabs/backup.py — Copia di sicurezza dei dati di V.A.B.S.

Cosa: la cartella dati (~/.local/share/vabs: chat, dispositivi, password admin, notifiche, memoria, smistamento imparato,
lavori programmati, impostazioni) TRANNE ciò che si riscarica o si rifà: istantanee di /annulla (undo/), voci, modello
vocale, file temporanei. Mai .env (le chiavi stanno nel vault cifrato della chiavetta).
Dove: <dati>/backups/vabs-AAAAMMGG-HHMM.tar.gz, permessi 0600, si tengono le ultime KEEP.
Quando: da sola all'avvio se l'ultima ha più di un giorno (in sottofondo), oppure `./vabs.sh --backup`.
Ripristino: `tar -xzf FILE -C ~/.local/share/vabs` a V.A.B.S chiuso.
"""
from __future__ import annotations

import os
import tarfile
import time
from pathlib import Path

__all__ = ["make", "auto", "latest", "KEEP"]

KEEP = 7
EVERY = 24 * 3600
SKIP_DIRS = {"undo", "voices", "vosk", "backups", "snapshots", "__pycache__", "tmp"}
SKIP_SUFFIX = (".pid", ".sock", ".lock", ".tmp", ".part")
MAX_FILE = 50 * 2**20   # file enormi (modelli, registrazioni) = esclusi


def _dir(data: Path) -> Path:
    return Path(data) / "backups"


def latest(data: Path | str) -> Path | None:
    files = sorted(_dir(Path(data)).glob("vabs-*.tar.gz"))
    return files[-1] if files else None


def _filter(ti: tarfile.TarInfo) -> tarfile.TarInfo | None:
    parts = Path(ti.name).parts
    if any(p in SKIP_DIRS for p in parts) or ti.name.endswith(SKIP_SUFFIX) or Path(ti.name).name.lower() == ".env":
        return None
    if ti.isfile() and ti.size > MAX_FILE:
        return None
    if not (ti.isfile() or ti.isdir()):
        return None   # link, socket, dispositivi: fuori
    return ti


def make(data: Path | str) -> Path:
    data = Path(data)
    out_dir = _dir(data)
    out_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(out_dir, 0o700)
    out = out_dir / time.strftime("vabs-%Y%m%d-%H%M%S.tar.gz")
    tmp = out.with_suffix(".part")
    old = os.umask(0o077)
    try:
        with tarfile.open(tmp, "w:gz") as tf:
            tf.add(str(data), arcname=".", filter=_filter)
        os.chmod(tmp, 0o600)
        tmp.replace(out)
    finally:
        os.umask(old)
        if tmp.exists():
            tmp.unlink()
    for f in sorted(out_dir.glob("vabs-*.tar.gz"))[:-KEEP]:
        f.unlink(missing_ok=True)
    return out


def auto(data: Path | str) -> Path | None:
    """Copia se l'ultima ha più di un giorno (VABS_BACKUP=off per spegnerla). Mai un errore."""
    if os.getenv("VABS_BACKUP", "on") == "off":
        return None
    try:
        last = latest(data)
        if last is not None and time.time() - last.stat().st_mtime < EVERY:
            return None
        return make(data)
    except (OSError, tarfile.TarError):
        return None
