"""
C'è internet? (G4 modalità offline) — connessione TCP a resolver pubblici (niente DNS, niente dati inviati), risultato
in cache: 30 s se in linea, 10 s se no. VABS_OFFLINE=1 forza offline, =0 forza in linea (test, reti strane).
"""
from __future__ import annotations

import os
import socket
import time

__all__ = ["online", "last_known"]

PROBES = (("1.1.1.1", 443), ("8.8.8.8", 53), ("9.9.9.9", 443))
TIMEOUT = 1.5
_cache: dict[str, float | bool] = {"at": 0.0, "ok": True}


def _forced() -> bool | None:
    v = os.getenv("VABS_OFFLINE", "").strip().lower()
    return False if v in ("1", "on", "si", "sì", "yes", "true") else True if v in ("0", "off", "no", "false") else None


def online(force: bool = False) -> bool:
    f = _forced()
    if f is not None:
        return f
    now = time.monotonic()
    ttl = 30.0 if _cache["ok"] else 10.0
    if not force and _cache["at"] and now - float(_cache["at"]) < ttl:
        return bool(_cache["ok"])
    ok = False
    for host, port in PROBES:
        try:
            with socket.create_connection((host, port), timeout=TIMEOUT):
                ok = True
                break
        except OSError:
            continue
    _cache.update(at=time.monotonic(), ok=ok)
    return ok


def last_known() -> bool:
    f = _forced()
    return f if f is not None else bool(_cache["ok"])
