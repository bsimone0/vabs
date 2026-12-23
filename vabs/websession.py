"""Sessioni dell'app web lato server.

Prima: cookie vabs_s = HMAC(token) uguale per tutti e non revocabile; cookie admin firmato col token, valido fino
alla scadenza anche dopo il logout; cookie dei dispositivi firmato col token (noto a ogni ospite); un dispositivo
fidato era admin per sempre senza password.

Ora:
- ogni accesso crea un id casuale (secrets.token_urlsafe(32)); nel file si salva solo il suo SHA-256;
- data/web_sessions.json (0600): {hash: {kind: app|admin, did, tk, exp, created}}. `tk` = impronta del token con
  cui è nata la sessione: se il token cambia (rotate_token) tutte le sessioni vecchie smettono di valere;
- ogni sessione è legata al dispositivo che l'ha aperta: un cookie copiato su un altro browser porta con sé lo
  STESSO dispositivo (bloccato/non fidato resta tale) e cancellare il cookie del dispositivo non lo cambia;
- logout, blocco e revoca cancellano la sessione dal file: il cookie copiato non vale più, anche dopo un riavvio;
- scadenze: app VABS_WEB_DAYS giorni dall'ultimo uso (default 30), admin VABS_ADMIN_HOURS ore (default 12) e,
  per un dispositivo fidato, VABS_TRUST_DAYS giorni (default 7) — poi la password va ridata;
- data/web_secret (0600): segreto locale per firmare i cookie dei dispositivi (mai il token).
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

from .devices import locked, write_private

FILE = "web_sessions.json"
SECRET = "web_secret"
APP_DAYS = float(os.getenv("VABS_WEB_DAYS", "30"))
TRUST_DAYS = float(os.getenv("VABS_TRUST_DAYS", "7"))
MAX_SESSIONS = 200


def admin_hours() -> float:
    from . import roles
    return roles.ADMIN_HOURS


def _log(what: str, **kw: Any) -> None:
    """traccia (solo nel journal, mai segreti: tipo, dispositivo corto, chi ha chiamato) di chi crea/cancella sessioni.
    SPENTA di serie (rumore nei log e nei test); si accende con VABS_TRACE_SESSIONS=1 quando serve capire chi chiude una sessione."""
    if not os.environ.get("VABS_TRACE_SESSIONS"):
        return
    import sys
    import traceback
    who = " < ".join(f.name for f in traceback.extract_stack(limit=6)[:-1][::-1][:4])
    print(f"[sessioni] {what} " + " ".join(f"{k}={v}" for k, v in kw.items()) + f" · {who}", file=sys.stderr, flush=True)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_private(path, text.encode("utf-8"))


def _read_secret(p: Path) -> bytes:
    try:
        s = p.read_text().strip()
        return bytes.fromhex(s) if len(s) >= 64 else b""
    except (OSError, ValueError):
        return b""


def secret(data: Path) -> bytes:
    """Segreto locale per le firme dei dispositivi. Creato alla prima chiamata; i dispositivi già registrati
    (cookie firmati col token, prima di) vengono segnati `legacy` per UN solo passaggio al cookie nuovo."""
    p = data / SECRET
    key = _read_secret(p)
    if key:
        return key
    with locked(p):
        key = _read_secret(p)
        if key:
            return key
        key = secrets.token_bytes(32)
        _write(p, key.hex() + "\n")
    from . import devices
    devices.mark_legacy(data)
    return key


PAIR = "web_pair.json"
PAIR_USES = 3   # il QR aperto da un'app di scansione può essere «pre-caricato» una volta prima dell'apertura vera


def new_pair_code(data: Path, ttl: float, now: float | None = None) -> str:
    """codice di collegamento usa-e-getta per link/QR (al posto del token principale, che finiva nella
    cronologia del browser e valeva fino alla rotazione). Vale `ttl` secondi e PAIR_USES ingressi; si salva solo l'hash."""
    now = time.time() if now is None else now
    code = secrets.token_urlsafe(24)
    with locked(data / PAIR):
        d = _pair_load(data, now)
        d[_h(code)] = {"until": now + ttl, "uses": PAIR_USES}
        _write(data / PAIR, json.dumps(d))
    return code


def use_pair_code(data: Path, code: str, now: float | None = None) -> bool:
    """Vero se il codice è valido (non scaduto, ingressi rimasti); ne consuma un ingresso."""
    if not code or len(code) > 100:
        return False
    now = time.time() if now is None else now
    with locked(data / PAIR):
        d = _pair_load(data, now)
        rec = d.get(_h(code))
        if not rec:
            return False
        rec["uses"] = int(rec.get("uses", 1)) - 1
        if rec["uses"] <= 0:
            d.pop(_h(code), None)
        _write(data / PAIR, json.dumps(d))
    return True


def clear_pair_codes(data: Path) -> None:
    """Rotazione del token: anche i codici di collegamento ancora validi muoiono."""
    with locked(data / PAIR):
        _write(data / PAIR, "{}")


def pending_pair_codes(data: Path, now: float | None = None) -> int:
    """Quanti link/QR di collegamento sono ancora validi (non scaduti, con ingressi rimasti)."""
    d = _pair_load(data, time.time() if now is None else now)
    return sum(1 for v in d.values() if int(v.get("uses", 0)) > 0)


def _pair_load(data: Path, now: float) -> dict[str, Any]:
    try:
        d = json.loads((data / PAIR).read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in d.items() if isinstance(v, dict) and float(v.get("until", 0)) > now} if isinstance(d, dict) else {}


def _h(sid: str) -> str:
    return hashlib.sha256(sid.encode()).hexdigest()


def token_mark(token: str) -> str:
    return hashlib.sha256(b"vabs-token:" + token.encode()).hexdigest()[:24]


def _load(data: Path) -> dict[str, dict[str, Any]]:
    try:
        d = json.loads((data / FILE).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Path, d: dict[str, dict[str, Any]]) -> None:
    _write(data / FILE, json.dumps(d, indent=1))


def _prune(d: dict[str, dict[str, Any]], now: float) -> None:
    for k in [k for k, v in d.items() if not isinstance(v, dict) or v.get("exp", 0) < now]:
        _log("scaduta", kind=(d[k] or {}).get("kind") if isinstance(d[k], dict) else "?")
        del d[k]
    if len(d) > MAX_SESSIONS:   # le più vecchie lasciano il posto
        for k in sorted(d, key=lambda k: d[k].get("created", 0))[: len(d) - MAX_SESSIONS]:
            del d[k]


def ttl(kind: str, trusted: bool = False) -> float:
    if kind == "app":
        return APP_DAYS * 86400
    return TRUST_DAYS * 86400 if trusted else admin_hours() * 3600


def create(data: Path, token: str, kind: str, did: str, trusted: bool = False, now: float | None = None) -> str:
    now = time.time() if now is None else now
    sid = secrets.token_urlsafe(32)
    life = ttl(kind, trusted)
    with locked(data / FILE):
        d = _load(data)
        _prune(d, now)
        _log("crea", kind=kind, did=did[:6])
        d[_h(sid)] = {"kind": kind, "did": did, "tk": token_mark(token), "created": int(now), "exp": int(now + life)}
        _save(data, d)
    return sid


def check(data: Path, token: str, sid: str, kind: str, now: float | None = None) -> dict[str, Any] | None:
    """La sessione se valida (esiste, del tipo giusto, nata col token attuale, non scaduta), altrimenti None.
    Una sessione app usata a metà vita si allunga (scadenza = ultimo uso + VABS_WEB_DAYS)."""
    if not sid or len(sid) > 100:
        return None
    now = time.time() if now is None else now
    d = _load(data)
    rec = d.get(_h(sid))
    if not rec or rec.get("kind") != kind or rec.get("tk") != token_mark(token) or rec.get("exp", 0) < now:
        return None
    if kind == "app" and rec["exp"] - now < ttl("app") / 2:
        with locked(data / FILE):   # riletto sotto lock: una sessione revocata nel frattempo non torna
            d = _load(data)
            rec = d.get(_h(sid))
            if rec:
                rec["exp"] = int(now + ttl("app"))
                _save(data, d)
    return rec


def bind(data: Path, sid: str, did: str) -> None:
    """Lega al dispositivo una sessione che ancora non lo ha (solo sessioni create senza dispositivo)."""
    with locked(data / FILE):
        d = _load(data)
        rec = d.get(_h(sid))
        if rec is not None and not rec.get("did"):
            rec["did"] = did
            _save(data, d)


def revoke(data: Path, sid: str) -> bool:
    with locked(data / FILE):
        d = _load(data)
        gone = d.pop(_h(sid), None)
        if gone is None:
            return False
        _log("revoca", kind=gone.get("kind"), did=str(gone.get("did", ""))[:6])
        _save(data, d)
    return True


def revoke_device(data: Path, did: str, kind: str | None = None) -> int:
    with locked(data / FILE):
        d = _load(data)
        gone = [k for k, v in d.items() if v.get("did") == did and (kind is None or v.get("kind") == kind)]
        for k in gone:
            del d[k]
        if gone:
            _log("revoca_dispositivo", n=len(gone), did=did[:6], kind=kind)
            _save(data, d)
    return len(gone)


def revoke_kind(data: Path, kind: str) -> int:
    with locked(data / FILE):
        d = _load(data)
        gone = [k for k, v in d.items() if v.get("kind") == kind]
        for k in gone:
            del d[k]
        if gone:
            _log("revoca_tipo", n=len(gone), kind=kind)
            _save(data, d)
    return len(gone)


def revoke_all(data: Path) -> int:
    with locked(data / FILE):
        n = len(_load(data))
        _log("revoca_tutte", n=n)
        _save(data, {})
    return n


def extend_admin(data: Path, did: str, trusted: bool, now: float | None = None) -> None:
    """Fiducia data/tolta: le sessioni admin del dispositivo prendono la durata nuova (contata dalla loro nascita)."""
    now = time.time() if now is None else now
    life = ttl("admin", trusted)
    with locked(data / FILE):
        d = _load(data)
        for v in d.values():
            if v.get("did") == did and v.get("kind") == "admin":
                v["exp"] = int(min(v.get("created", now) + life, now + life))
        _save(data, d)


def count(data: Path, did: str | None = None, kind: str | None = None) -> int:
    now = time.time()
    return sum(1 for v in _load(data).values() if v.get("exp", 0) >= now
               and (did is None or v.get("did") == did) and (kind is None or v.get("kind") == kind))
