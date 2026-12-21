"""
test_fix97 — migrazione dei cookie dei dispositivi di prima di fix95 (firmati col token): il passaggio unico al cookie
nuovo non deve consumarsi due volte nella stessa richiesta. Prima il link del QR e /api/login riconoscevano il
dispositivo, consumavano il passaggio e poi, alla seconda ricerca, creavano un dispositivo NUOVO e non fidato: il
telefono principale diventava ospite. Solo dati finti in cartelle temporanee; niente rete (srv.handle, come un browser).
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from tests.test_fix20 import make  # noqa: E402
from vabs import devices, push, roles, webui, websession  # noqa: E402

PRI, OTH, GST = "64d5630000000000", "138dd60000000000", "e035320000000000"
UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit"


def _old_world(d: Path):
    """Stato «prima di fix95»: principale fidato, un altro fidato, un ospite; niente web_secret."""
    srv, _ = make()
    srv.data = d
    srv._token = webui.ensure_token(d)
    roles.set_password(d, "segreta123")
    push.notify_bg = lambda *a, **k: None
    old = int(time.time()) - 86400

    def dev(primary: bool, trusted: bool) -> dict:
        return {"name": "Android", "kind": "telefono", "trusted": trusted, "primary": primary,
                "created": old, "seen": old, "ua": UA, "asked": old}
    devices._save(d, {"devices": {PRI: dev(True, True), OTH: dev(False, True), GST: dev(False, False)}})
    (d / websession.SECRET).unlink(missing_ok=True)
    return srv


def _legacy(token: str, did: str) -> str:
    return f"{did}.{hmac.new(token.encode(), b'device:' + did.encode(), hashlib.sha256).hexdigest()[:32]}"


def _dev_cookie(req: webui.Request) -> str:
    """Valore del cookie del dispositivo che il server rimanda (vuoto se non lo rimanda)."""
    for c in filter(None, req.extra_cookie.split("\n")):
        name, _, rest = c.partition("=")
        if name == devices.COOKIE:
            return rest.split(";")[0]
    return ""


async def _qr(srv, cookie: str) -> tuple[str, dict, webui.Request]:
    req = webui.Request("GET", f"/?t={srv.token}", {"cookie": cookie, "user-agent": UA}, b"")
    st, h, b = await srv.handle(req)
    if st.startswith("200") and b"&amp;b=1" in b:   # fix131: senza cookie del dispositivo il browser segue il ponte
        req = webui.Request("GET", f"/?t={srv.token}&b=1", {"cookie": cookie, "user-agent": UA}, b"")
        st, h, _ = await srv.handle(req)
    return st, h, req


async def _post_login(srv, cookie: str) -> tuple[str, dict, webui.Request]:
    req = webui.Request("POST", "/api/login", {"cookie": cookie, "user-agent": UA, "x-vabs": "1"},
                        json.dumps({"token": srv.token}).encode())
    st, h, _ = await srv.handle(req)
    return st, h, req


async def _role_after(srv, h: dict, req: webui.Request, password: bool) -> dict:
    """Come il browser dopo l'ingresso: cookie di sessione + cookie del dispositivo nuovo (+ password admin)."""
    ck = f"{h['Set-Cookie'].split(';')[0]}; {devices.COOKIE}={_dev_cookie(req)}"
    if password:
        r = webui.Request("POST", "/api/admin/login", {"cookie": ck, "user-agent": UA, "x-vabs": "1"},
                          json.dumps({"password": "segreta123"}).encode())
        st, h2, _ = await srv.handle(r)
        assert st.startswith("200"), st
        ck += "; " + h2["Set-Cookie"].split(";")[0]
    r = webui.Request("GET", "/api/role", {"cookie": ck, "user-agent": UA}, b"")
    st, _, b = await srv.handle(r)
    assert st.startswith("200"), st
    return json.loads(b)


def _check_kept(d: Path, srv, req: webui.Request, did: str) -> None:
    devs = devices._load(d)["devices"]
    assert req.device == did, (req.device, did)                       # stesso dispositivo, nessun id nuovo
    assert set(devs) == {PRI, OTH, GST}, sorted(devs)
    assert not devs[did].get("legacy")                                # passaggio consumato UNA volta
    assert devices.parse_cookie(d, _dev_cookie(req)) == did           # ha ricevuto il cookie nuovo, firmato bene
    rec = websession.check(d, srv.token, srv_session(srv, req), "app")
    assert rec is not None and rec.get("did") == did, rec             # sessione app legata a lui


def srv_session(srv, req: webui.Request) -> str:
    return req.headers["cookie"].split(";")[0].partition("=")[2]


def _flow(entry):
    """Principale con cookie vecchio: resta principale, fidato e admin con la password."""
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv = _old_world(d)
            st, h, req = await entry(srv, f"{devices.COOKIE}={_legacy(srv.token, PRI)}")
            assert st.startswith("302") or st.startswith("200"), st
            _check_kept(d, srv, req, PRI)
            dev = devices.get(d, PRI)
            assert dev["primary"] and dev["trusted"]
            b = await _role_after(srv, h, req, password=True)
            assert b["admin"] and b["trusted"] and b["device"]["primary"], b
    asyncio.run(go())


def test_qr_principale_col_cookie_vecchio_resta_principale():
    _flow(_qr)


def test_api_login_principale_col_cookie_vecchio_resta_principale():
    _flow(_post_login)


def test_dispositivi_non_principali_tengono_il_loro_stato():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv = _old_world(d)
            st, h, req = await _qr(srv, f"{devices.COOKIE}={_legacy(srv.token, OTH)}")   # fidato, non principale
            _check_kept(d, srv, req, OTH)
            assert devices.is_trusted(d, OTH) and not devices.get(d, OTH)["primary"]
            st, h2, req2 = await _post_login(srv, f"{devices.COOKIE}={_legacy(srv.token, GST)}")   # ospite
            _check_kept(d, srv, req2, GST)
            assert not devices.is_trusted(d, GST)
            b = await _role_after(srv, h2, req2, password=True)
            assert not b["admin"] and not b["trusted"] and b["device"]["id"] == GST, b      # resta ospite
            assert devices.get(d, PRI)["primary"] and devices.is_trusted(d, PRI)          # principale intatto
            assert devices.get(d, PRI).get("legacy")                                      # il suo passaggio è ancora lì
    asyncio.run(go())


def test_passaggio_gia_consumato_non_vale_di_nuovo():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv = _old_world(d)
            old = f"{devices.COOKIE}={_legacy(srv.token, PRI)}"
            st, h, req = await _qr(srv, old)
            _check_kept(d, srv, req, PRI)
            for entry in (_qr, _post_login):                                # copia del vecchio cookie, già usato
                st, h2, req2 = await entry(srv, old)
                assert req2.device not in (PRI, OTH, GST), req2.device      # dispositivo nuovo…
                assert not devices.is_trusted(d, req2.device)               # …non fidato
                b = await _role_after(srv, h2, req2, password=True)
                assert not b["admin"] and not b["device"]["primary"], b
            assert devices.get(d, PRI)["primary"] and devices.is_trusted(d, PRI)
            st, h3, req3 = await _qr(srv, f"{devices.COOKIE}={_dev_cookie(req)}")   # col cookie nuovo: riconosciuto
            assert req3.device == PRI and not _dev_cookie(req3)              # niente cookie da riemettere
    asyncio.run(go())


def test_login_con_sessione_vecchia_ancora_valida():
    """POST /api/login con una sessione app valida già presente (passa anche da _identify prima di _open_session)."""
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv = _old_world(d)
            sid = websession.create(d, srv.token, "app", "")                 # sessione non ancora legata
            st, h, req = await _post_login(srv, f"{webui.COOKIE}={sid}; {devices.COOKIE}={_legacy(srv.token, PRI)}")
            assert st.startswith("200"), st
            _check_kept(d, srv, req, PRI)
            assert websession.check(d, srv.token, sid, "app") is None         # la vecchia sessione è chiusa
            b = await _role_after(srv, h, req, password=True)
            assert b["admin"] and b["device"]["primary"], b
    asyncio.run(go())


def test_installazione_nuova_nessun_dispositivo_legacy():
    """Il segreto locale nasce prima del primo dispositivo: nessun dispositivo nuovo è segnato «legacy» e un cookie
    firmato col token (falsificato da chi ha il token) non vale per il principale."""
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _ = make()
            srv.data, srv._token = d, webui.ensure_token(d)
            roles.set_password(d, "segreta123")
            push.notify_bg = lambda *a, **k: None
            assert not (d / websession.SECRET).exists()
            st, h, req = await _qr(srv, "")                                  # primo dispositivo in assoluto
            first = req.device
            b = await _role_after(srv, h, req, password=True)
            assert b["device"]["primary"] and b["admin"], b                  # diventa il principale
            assert not devices.get(d, first).get("legacy")                   # …ma NON è segnato legacy
            st, h2, req2 = await _qr(srv, f"{devices.COOKIE}={_legacy(srv.token, first)}")
            assert req2.device != first and not devices.is_trusted(d, req2.device)
    asyncio.run(go())


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests_:
        try:
            t()
            ok += 1
            print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback
            print("  FAIL ", t.__name__)
            traceback.print_exc()
    print(f"test_fix97: {ok}/{len(tests_)} OK")
