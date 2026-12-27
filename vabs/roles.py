"""
vabs/roles.py — Due ingressi dell'app web (F5).

  ADMIN    password (scrypt in data/admin.json, impostata SOLO dal PC: ./vabs.sh --admin-password): comandi «/»,
           conferme Sì/No, chat completa, accende/spegne l'ingresso vocale.
  NORMALE  solo voce, schermata HUD; esiste solo se l'admin l'ha abilitato. Niente comandi «/», e ogni azione che
           chiederebbe un Sì/No viene RIFIUTATA (nessuno la può autorizzare dall'HUD).
Entrambi richiedono prima il token del dispositivo (cookie vabs_s): il ruolo admin è un secondo cookie firmato a tempo.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path
from typing import Any

FILE = "admin.json"
ADMIN_COOKIE = "vabs_a"
ADMIN_HOURS = float(os.getenv("VABS_ADMIN_HOURS", "12"))   # dopo, la password va ridata
MIN_LEN = 8
SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def _load(data: Path) -> dict[str, Any]:
    try:
        d = json.loads((data / FILE).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Path, d: dict[str, Any]) -> None:
    data.mkdir(parents=True, exist_ok=True)
    tmp = data / (FILE + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, data / FILE)


def _hash(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, maxmem=64 * 2**20, **SCRYPT).hex()


def has_password(data: Path) -> bool:
    d = _load(data)
    return bool(d.get("hash") and d.get("salt"))


def set_password(data: Path, password: str) -> None:
    if len(password) < MIN_LEN:
        raise ValueError(f"la password deve avere almeno {MIN_LEN} caratteri")
    d = _load(data)
    salt = secrets.token_bytes(16)
    d.update(salt=salt.hex(), hash=_hash(password, salt), secret=secrets.token_hex(16))
    _save(data, d)
    from . import websession
    websession.revoke_kind(data, "admin")   # password nuova = ogni sessione admin chiusa (lato server)


def check_password(data: Path, password: str) -> bool:
    d = _load(data)
    if not (d.get("hash") and d.get("salt")) or not password:
        return False
    return hmac.compare_digest(_hash(password, bytes.fromhex(d["salt"])), d["hash"])


def voice_enabled(data: Path) -> bool:
    return bool(_load(data).get("normal_voice", True))   # voce senza password accesa di serie (scelta utente)


def voice_confirm_enabled(data: Path) -> bool:
    return bool(_load(data).get("voice_confirm", False))   # Sì/No a voce SPENTI di serie (li accende l'admin)


def set_voice_confirm(data: Path, on: bool) -> None:
    d = _load(data)
    d["voice_confirm"] = bool(on)
    _save(data, d)


def set_voice(data: Path, on: bool) -> None:
    d = _load(data)
    d["normal_voice"] = bool(on)
    _save(data, d)


# il cookie admin firmato col token (valido fino alla scadenza anche dopo il logout) è stato sostituito dalle
# sessioni lato server di vabs/websession.py (casuali, legate al dispositivo, revocabili).


def cli_set(data: Path) -> int:
    import getpass
    pw = getpass.getpass(f"Nuova password ADMIN dell'app web (min {MIN_LEN} caratteri): ")
    if pw != getpass.getpass("Ripeti la password: "):
        print("✗ le password non coincidono")
        return 2
    try:
        set_password(data, pw)
    except ValueError as e:
        print(f"✗ {e}")
        return 2
    print("✓ password admin salvata (le sessioni admin già aperte sono chiuse). "
          "L'ingresso vocale si accende dall'app, in admin: pannello delle chat → Voce → «Voce normale».")
    return 0
