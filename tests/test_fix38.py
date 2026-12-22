"""
test_fix38 — G2 notifiche push (vabs/push.py + webui + cli_admin.notify): cifratura aes128gcm decifrabile dal telefono
(RFC 8291), firma VAPID valida (RFC 8292), iscrizioni solo verso servizi push noti, iscrizioni scadute tolte,
API solo admin, Sì/No e risposte lente notificate. Servizio push finto: niente rete.
"""
from __future__ import annotations

import asyncio
import base64
import json
import struct
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature  # noqa: E402
from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: E402

from tests.test_fix20 import ahandle, make  # noqa: E402
from vabs import push, roles, webui  # noqa: E402
from tests import posix_mode   # noqa: E402

FCM = "https://fcm.googleapis.com/fcm/send/abc123"


def phone():
    """Il telefono: chiave P-256 e segreto auth, come PushSubscription.toJSON()."""
    k = ec.generate_private_key(ec.SECP256R1())
    pub = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    auth = b"0123456789abcdef"
    return k, {"endpoint": FCM, "keys": {"p256dh": push.b64u(pub), "auth": push.b64u(auth)}}


def decrypt(k, sub, body: bytes) -> dict:
    salt, rs, idlen = body[:16], struct.unpack(">I", body[16:20])[0], body[20]
    as_pub, ct = body[21:21 + idlen], body[21 + idlen:]
    assert rs == 4096 and idlen == 65
    ua_pub = push.unb64u(sub["keys"]["p256dh"])
    shared = k.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ikm = push._hkdf(push.unb64u(sub["keys"]["auth"]), shared, b"WebPush: info\x00" + ua_pub + as_pub, 32)
    cek = push._hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = push._hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    pt = AESGCM(cek).decrypt(nonce, ct, None)
    assert pt.endswith(b"\x02")
    return json.loads(pt[:-1])


def check_vapid(auth: str, endpoint: str) -> None:
    t, k = auth.removeprefix("vapid t=").split(", k=")
    head, claims, sig = t.split(".")
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.unb64u(k))
    raw = push.unb64u(sig)
    pub.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
               f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))
    c = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))
    assert c["aud"] == "https://fcm.googleapis.com" and c["sub"].startswith("mailto:") and c["exp"] > 0


class FakeService:
    def __init__(self, status=201):
        self.status, self.calls = status, []

    def __call__(self, url, body, headers):
        self.calls.append((url, body, headers))
        return self.status


def test_encrypt_vapid_and_send():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        k, sub = phone()
        assert push.send_all(d, "x") == 0                                  # nessuna iscrizione: niente rete
        assert push.subscribe(d, sub) == ""
        assert posix_mode((d / "push.json"), 0o600) == 0o600
        svc = FakeService()
        assert push.send_all(d, "V.A.B.S chiede un Sì/No", "Eseguire rm?", tag="confirm", urgency="high", post=svc) == 1
        url, body, h = svc.calls[0]
        assert url == FCM and h["Content-Encoding"] == "aes128gcm" and h["Urgency"] == "high" and h["Topic"] == "confirm"
        msg = decrypt(k, sub, body)
        assert msg["title"] == "V.A.B.S chiede un Sì/No" and msg["body"] == "Eseguire rm?" and msg["tag"] == "confirm"
        check_vapid(h["Authorization"], FCM)
        assert b"Eseguire" not in body                                       # cifrato davvero
        key1 = push.public_key(d)
        assert key1 == push.public_key(d) and len(push.unb64u(key1)) == 65  # chiavi stabili
        assert push.send_all(d, "x", post=FakeService(410)) == 0 and push.count(d) == 0   # scaduta → tolta


def test_subscribe_validation():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        _, sub = phone()
        for ep in ("http://fcm.googleapis.com/x", "https://evil.example/x", "https://127.0.0.1/x",
                   "https://fcm.googleapis.com.evil.example/x", "https://u@fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x"):
            assert push.subscribe(d, {**sub, "endpoint": ep}) == "servizio push non riconosciuto", ep
        assert "non valide" in push.subscribe(d, {**sub, "keys": {"p256dh": "AAAA", "auth": "x"}})
        for ep in (FCM, "https://updates.push.services.mozilla.com/wpush/v2/x", "https://web.push.apple.com/x",
                   "https://wns2-par02p.notify.windows.com/w/?token=x"):
            assert push.subscribe(d, {**sub, "endpoint": ep}) == "", ep
        assert push.subscribe(d, sub) == "" and push.count(d) == 4            # stessa iscrizione: niente doppioni
        assert push.unsubscribe(d, FCM) and push.count(d) == 3


def test_web_api_admin_only_and_confirm_notified():
    sent = []
    real = push.send_all
    push.send_all = lambda data, title, body="", **kw: sent.append((title, body, kw)) or 1

    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, agent = make()
            srv.data = srv.ui.push_data = d
            from tests.stubs import trusted_device
            ck = "vabs_s=" + srv.new_session() + "; " + trusted_device(d, srv.token)
            st, _, _ = await ahandle(srv, "GET", "/api/push/key", cookie=ck)
            assert st.startswith("403")                                       # non admin
            roles.set_password(d, "segreta123")
            ack = ck + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
            st, _, b = await ahandle(srv, "GET", "/api/push/key", cookie=ack)
            assert b["key"] and b["devices"] == 0
            _, sub = phone()
            st, _, b = await ahandle(srv, "POST", "/api/push/subscribe", {"sub": {**sub, "endpoint": "https://evil.example/"}}, cookie=ack)
            assert st.startswith("400")
            st, _, b = await ahandle(srv, "POST", "/api/push/subscribe", {"sub": sub}, cookie=ack)
            assert b["ok"] and b["devices"] == 1
            st, _, b = await ahandle(srv, "POST", "/api/push/test", {}, cookie=ack)
            assert b["ok"] and sent[-1][2]["tag"] == "test"
            fut = asyncio.ensure_future(srv.ui.confirm("Eseguire SEGRETO?", "dettaglio"))
            await asyncio.sleep(0.05)
            await asyncio.sleep(0.05)
            assert sent[-1][0] == "V.A.B.S chiede un Sì/No" and sent[-1][1] == "Eseguire ***?" and sent[-1][2]["urgency"] == "high"
            srv.ui.answer(next(iter(srv.ui.pending)), True)
            assert await fut
            n = len(sent)
            old = webui.PUSH_AFTER
            webui.PUSH_AFTER = 0
            try:
                agent.last_reply = "risposta lunga"
                await srv._run("domanda")
                await asyncio.sleep(0.05)
                assert sent[-1][0] == "V.A.B.S ha risposto" and len(sent) == n + 1
                await srv._run("/status")                                     # comandi: niente notifica
                await asyncio.sleep(0.05)
                assert len(sent) == n + 1
            finally:
                webui.PUSH_AFTER = old
    try:
        asyncio.run(go())
    finally:
        push.send_all = real


def test_job_notify_pushes():
    import os
    from vabs import cli_admin
    with tempfile.TemporaryDirectory() as d:
        os.environ["XDG_DATA_HOME"] = d
        sent = []
        real = push.send_all
        push.send_all = lambda data, title, body="", **kw: sent.append((Path(data), title, kw)) or 1
        try:
            cli_admin.notify("V.A.B.S · backup", "finito")
        finally:
            push.send_all = real
            os.environ.pop("XDG_DATA_HOME")
        assert sent and sent[0][0] == Path(d) / "vabs" and sent[0][2]["tag"] == "job"


def test_static_app_has_push():
    html = (webui.STATIC / "index.html").read_text()
    sw = (webui.STATIC / "sw.js").read_text()
    assert 'id="cPush"' in html and "pushManager.subscribe" in html and "/api/push/subscribe" in html
    assert 'addEventListener("push"' in sw and "showNotification" in sw and "notificationclick" in sw


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f) and f.__module__ == __name__]
    fails = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
        except Exception:  # noqa: BLE001
            fails += 1
            print(f"  FAIL  {name}\n" + "".join("      " + l for l in traceback.format_exc().splitlines(True)))
    print(f"\n{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
