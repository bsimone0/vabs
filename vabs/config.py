"""
vabs/config.py — Percorsi e utilità di configurazione condivise.

  vabs_home()  cartella del progetto (dove stanno .env, providers.json, main.py); sostituibile con VABS_HOME
  data_dir()     dati dell'utente (sessioni, snapshot, lavori, attestazioni): ~/.local/share/vabs, permessi 700
  set_env_var()  scrive/aggiorna NOME=valore in .env (chmod 600) senza toccare le altre righe
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

__all__ = ["vabs_home", "data_dir", "set_env_var", "remove_env_var", "atomic_write"]

_ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")


def vabs_home() -> Path:
    env = os.getenv("VABS_HOME")
    return Path(env).expanduser().resolve() if env else Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    from .oscompat import data_base
    base = data_base()   # XDG su Linux, %LOCALAPPDATA% su Windows
    d, old = base / "vabs", base / "jarvis"
    if not d.exists() and old.is_dir() and not old.is_symlink():   # il progetto si chiamava JARVIS: i dati si spostano una volta
        old.rename(d)
        old.symlink_to(d)        # i vecchi riferimenti (es. guide) continuano a funzionare
    d.mkdir(parents=True, exist_ok=True)
    try:
        d.chmod(0o700)
    except OSError:
        pass
    return d


def atomic_write(path: Path, text: str, mode: int = 0o600) -> None:
    """Scrittura atomica (file temporaneo + rename) con permessi ristretti."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def set_env_var(env_path: str | Path, name: str, value: str) -> None:
    if not _ENV_NAME.match(name):
        raise ValueError(f"nome variabile non valido: {name!r}")
    if not value or re.search(r"[\s\"'#\\]", value):
        raise ValueError("valore non valido (vuoto o con spazi/virgolette/#)")
    p = Path(env_path)
    lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    pat = re.compile(rf"^\s*(?:export\s+)?{re.escape(name)}\s*=")
    out, done = [], False
    for ln in lines:
        if pat.match(ln):
            if not done:
                out.append(f"{name}={value}")
            done = True
        else:
            out.append(ln)
    if not done:
        out.append(f"{name}={value}")
    atomic_write(p, "\n".join(out) + "\n")


def remove_env_var(env_path: str | Path, name: str) -> None:
    p = Path(env_path)
    if not p.exists():
        return
    pat = re.compile(rf"^\s*(?:export\s+)?{re.escape(name)}\s*=")
    atomic_write(p, "".join(ln + "\n" for ln in p.read_text(encoding="utf-8").splitlines() if not pat.match(ln)))
