"""
Notifiche push PWA (G2): Web Push standard (RFC 8030/8291/8292), anche con l'app chiusa.

- Chiavi VAPID P-256 generate una volta e salvate in data/push.json (0600) insieme alle iscrizioni dei telefoni.
- Messaggio cifrato end-to-end (aes128gcm): il servizio push (Google/Mozilla/Apple/Microsoft, gratuiti) vede solo byte cifrati.
- Iscrizioni accettate solo verso servizi push noti (niente richieste del server verso indirizzi arbitrari).
- Iscrizione scaduta (404/410) = tolta da sola. Nessuna iscrizione = nessuna rete.
Usato da webui (Sì/No in attesa, risposta pronta) e cli_admin.notify (lavori programmati finiti).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from .devices import locked, write_private

__all__ = ["public_key", "subscribe", "unsubscribe", "count", "send_all", "notify_bg", "encrypt", "allowed_endpoint"]

PUSH_HOSTS = (".googleapis.com", ".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")
SUB_CONTACT = "mailto:vabs@localhost.invalid"   # obbligatorio per VAPID: generico, nessun dato dell'utente
MAX_SUBS = 10
TTL = 6 * 3600


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    s = str(s).strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _path(data: Path) -> Path:
    return Path(data) / "push.json"


def _load(data: Path) -> dict[str, Any]:
    try:
        d = json.loads(_path(data).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Path, d: dict[str, Any]) -> None:
    p = _path(data)
    p.parent.mkdir(parents=True, exist_ok=True)
    write_private(p, json.dumps(d, indent=1).encode("utf-8"))


def _keys(data: Path) -> tuple[Any, str]:
    """(chiave privata VAPID, chiave pubblica b64url) — generate al primo uso."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    with locked(_path(data)):
        d = _load(data)
        if d.get("vapid_pem"):
            priv = serialization.load_pem_private_key(d["vapid_pem"].encode(), password=None)
        else:
            priv = ec.generate_private_key(ec.SECP256R1())
            d["vapid_pem"] = priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()).decode()
            d.setdefault("subs", [])
            _save(data, d)
    pub = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return priv, b64u(pub)


def public_key(data: Path) -> str:
    return _keys(data)[1]


def allowed_endpoint(endpoint: str) -> bool:
    u = urllib.parse.urlsplit(str(endpoint))
    host = (u.hostname or "").lower()
    return u.scheme == "https" and not u.username and u.port in (None, 443) and any(host.endswith(s) for s in PUSH_HOSTS)


def subscribe(data: Path, sub: dict[str, Any], device: str = "") -> str:
    """Registra l'iscrizione del browser (PushSubscription.toJSON()). '' = ok, altrimenti il motivo del rifiuto."""
    endpoint = str(sub.get("endpoint") or "")
    keys = sub.get("keys") if isinstance(sub.get("keys"), dict) else {}
    if not allowed_endpoint(endpoint):
        return "servizio push non riconosciuto"
    try:
        p256dh, auth = unb64u(keys.get("p256dh", "")), unb64u(keys.get("auth", ""))
    except (ValueError, TypeError):
        return "chiavi dell'iscrizione non valide"
    if len(p256dh) != 65 or p256dh[0] != 4 or len(auth) < 16:
        return "chiavi dell'iscrizione non valide"
    from cryptography.hazmat.primitives.asymmetric import ec
    try:   # un punto fuori curva faceva fallire ogni invio successivo
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), p256dh)
    except ValueError:
        return "chiavi dell'iscrizione non valide"
    _keys(data)
    with locked(_path(data)):
        d = _load(data)
        subs = [s for s in d.get("subs", []) if s.get("endpoint") != endpoint]
        subs.append({"endpoint": endpoint, "p256dh": b64u(p256dh), "auth": b64u(auth), "added": int(time.time()),
                     **({"device": device} if device else {})})
        d["subs"] = subs[-MAX_SUBS:]
        _save(data, d)
    return ""


def unsubscribe(data: Path, endpoint: str) -> bool:
    with locked(_path(data)):
        d = _load(data)
        subs = d.get("subs", [])
        keep = [s for s in subs if s.get("endpoint") != endpoint]
        if len(keep) != len(subs):
            d["subs"] = keep
            _save(data, d)
            return True
        return False


def drop_unbound(data: Path, did: str) -> None:
    """Dispositivo bloccato: via le sue iscrizioni e quelle senza id (potrebbero essere sue). Le altre app si
    riscrivono da sole al prossimo avvio."""
    if not _path(data).exists():
        return
    with locked(_path(data)):
        d = _load(data)
        keep = [s for s in d.get("subs", []) if s.get("device") and s.get("device") != did]
        if len(keep) != len(d.get("subs", [])):
            d["subs"] = keep
            _save(data, d)


def count(data: Path) -> int:
    return len(_load(data).get("subs", []))


# ── cifratura RFC 8291 (aes128gcm) ──
def _hkdf(salt: bytes, ikm: bytes, info: bytes, n: int) -> bytes:
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:n]


def encrypt(payload: bytes, p256dh: bytes, auth: bytes, *, salt: bytes | None = None, eph: Any = None) -> bytes:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    eph = eph or ec.generate_private_key(ec.SECP256R1())
    as_pub = eph.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    ua = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), p256dh)
    shared = eph.exchange(ec.ECDH(), ua)
    ikm = _hkdf(auth, shared, b"WebPush: info\x00" + p256dh + as_pub, 32)
    salt = salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    body = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack(">IB", 4096, len(as_pub)) + as_pub + body


def _vapid(priv: Any, pub: str, endpoint: str) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    u = urllib.parse.urlsplit(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": SUB_CONTACT},
                             separators=(",", ":")).encode())
    r, s = decode_dss_signature(priv.sign(f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256())))
    sig = b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={head}.{claims}.{sig}, k={pub}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """un 3xx del servizio push non porta altrove la richiesta (fuori dall'allowlist)."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _post(url: str, body: bytes, headers: dict[str, str]) -> int:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=15) as r:   # noqa: S310 — solo servizi push in allowlist  # nosec B310 - servizi push in allowlist
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError):
        return 0


def _targets(data: Path, subs: list[dict[str, Any]], only: set[str] | None) -> list[dict[str, Any]]:
    """G9: solo i dispositivi FIDATI (devices.json) ricevono le notifiche; only = sottoinsieme scelto (es. un lavoro).
    Iscrizioni di prima (senza dispositivo) = del telefono principale: valgono finché non vengono ri-legate,
    ma mai se c'è un dispositivo bloccato (potrebbero essere sue)."""
    from . import devices
    if not (data / devices.FILE).exists():
        return subs if only is None else []
    devs = devices.all_devices(data)
    trusted = {k for k, v in devs.items() if v.get("trusted")}
    unbound = only is None and not any(v.get("blocked") for v in devs.values())
    want = trusted if only is None else trusted & set(only)
    return [s for s in subs if (s.get("device") in want) or (not s.get("device") and unbound)]


def send_all(data: Path, title: str, body: str = "", *, tag: str = "", url: str = "/", urgency: str = "normal",
             post: Callable[[str, bytes, dict[str, str]], int] | None = None, only: set[str] | None = None) -> int:
    """Invia ai dispositivi fidati iscritti (only = solo questi id). Ritorna quanti l'hanno accettata. Mai eccezioni."""
    try:
        d = _load(data)
        subs = _targets(data, d.get("subs", []), only)
        if not subs:
            return 0
        priv, pub = _keys(data)
        msg = json.dumps({"title": title[:120], "body": body[:300], "tag": tag[:40], "url": url[:200]},
                         ensure_ascii=False).encode()
        ok, gone = 0, []
        for s in subs:
            try:   # un'iscrizione rotta non ferma le altre
                if not allowed_endpoint(s.get("endpoint", "")):
                    gone.append(s.get("endpoint"))
                    continue
                enc = encrypt(msg, unb64u(s["p256dh"]), unb64u(s["auth"]))
                st = (post or _post)(s["endpoint"], enc, {"Authorization": _vapid(priv, pub, s["endpoint"]), "TTL": str(TTL),
                                                          "Content-Encoding": "aes128gcm", "Urgency": urgency,
                                                          "Content-Type": "application/octet-stream",
                                                          **({"Topic": tag[:32]} if tag.isalnum() else {})})
                if 200 <= st < 300:
                    ok += 1
                elif st in (404, 410):
                    gone.append(s["endpoint"])
            except Exception:  # noqa: BLE001
                continue
        if gone:
            with locked(_path(data)):
                d = _load(data)
                d["subs"] = [s for s in d.get("subs", []) if s.get("endpoint") not in gone]
                _save(data, d)
        return ok
    except Exception:  # noqa: BLE001 — una notifica non deve mai rompere un turno o un lavoro
        return 0


def notify_bg(data: Path | None, title: str, body: str = "", **kw: Any) -> None:
    """Dal loop asyncio: invio in un thread, senza aspettare."""
    if data is None or not _path(data).exists():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        send_all(data, title, body, **kw)
        return
    task = loop.create_task(asyncio.to_thread(send_all, data, title, body, **kw))
    _BG.add(task)
    task.add_done_callback(_BG.discard)


_BG: set[asyncio.Task[Any]] = set()
