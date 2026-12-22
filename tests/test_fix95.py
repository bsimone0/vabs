"""
test_fix95 — audit M1 M2 M3 B1 (app web): sessioni lato server legate al dispositivo, logout/blocco/rotazione che
revocano davvero, cookie dei dispositivi firmati col segreto locale, fiducia ≠ admin per sempre. Solo dati finti
in cartelle temporanee; niente rete (si chiama srv.handle, come un browser).
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from tests.test_fix20 import make  # noqa: E402
from tests.test_fix32 import ahandle  # noqa: E402
from vabs import devices, funnel, push, roles, webui, websession  # noqa: E402
from tests import posix_mode   # noqa: E402

P, A = "b1b2c3d4e5f60708", "a1a1a1a1a1a1a1a1"


def _cookie(h: dict, extra: str = "") -> str:
    """Cookie restituiti dal server (Set-Cookie + cookie del dispositivo) come li rimanderebbe un browser."""
    parts = [h["Set-Cookie"].split(";")[0]] if "Set-Cookie" in h else []
    return "; ".join(parts + ([extra] if extra else []))


def _setup(d: Path):
    srv, _ = make()
    srv.data = d
    srv._token = webui.ensure_token(d)
    roles.set_password(d, "segreta123")
    push.notify_bg = lambda *a, **k: None
    return srv


async def _login(srv, dev_cookie: str = "", internet: bool = False) -> tuple[str, str, dict]:
    """Ingresso col token come fa l'app: POST /api/login → cookie di sessione + cookie del dispositivo."""
    hdr = {"cookie": dev_cookie, "x-vabs": "1"}
    if internet:
        hdr[funnel.HEADER] = "?1"
    req = webui.Request("POST", "/api/login", hdr, f'{{"token": "{srv.token}"}}'.encode())
    st, h, b = await srv.handle(req)
    dev = req.extra_cookie.split(";")[0] if req.extra_cookie else dev_cookie
    return st, (_cookie(h) + "; " + dev) if "Set-Cookie" in h else "", {"device": req.device, "body": b}


async def _admin(srv, ck: str) -> str:
    st, h, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=ck)
    assert st.startswith("200"), (st, b)
    return ck + "; " + h["Set-Cookie"].split(";")[0]


def test_m1_bloccato_non_rientra_cancellando_il_cookie():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv = _setup(Path(d))
            st, cp, _ = await _login(srv)
            cpa = await _admin(srv, cp)                                   # primo = principale
            st, cx, info = await _login(srv)
            x = info["device"]
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cx)
            assert st.startswith("200") and not b["trusted"]
            st, _, b = await ahandle(srv, "POST", "/api/devices/block", {"id": x, "ok": True}, cookie=cpa)
            assert b["ok"]
            sess_only = cx.split(";")[0]                                   # 1) cancella il cookie del dispositivo
            for ck in (cx, sess_only):
                st, _, _ = await ahandle(srv, "GET", "/api/role", cookie=ck)
                assert st.startswith(("401", "403")), (ck, st)
                st, _, _ = await ahandle(srv, "POST", "/api/send", {"text": "ciao"}, cookie=ck)
                assert st.startswith(("401", "403"))
            st, _, _ = await _login(srv, cx.split("; ", 1)[1])            # 2) token di nuovo, stesso dispositivo
            assert st.startswith("403")
            funnel.state_path(Path(d)).write_text('{"until": %f}' % (time.time() + 600))
            st, cy, info = await _login(srv, internet=True)                # 3) senza cookie, da internet: dispositivo nuovo…
            assert st.startswith("200") and info["device"] != x
            for path, body in (("/api/send", {"text": "ciao"}), ("/api/state", None)):   # …che però ASPETTA il principale
                req = webui.Request("POST" if body else "GET", path, {"cookie": cy, "x-vabs": "1", funnel.HEADER: "?1"},
                                    b'{"text": "ciao"}' if body else b"")
                st, _, b = await srv.handle(req)
                assert st.startswith("403") and b'"pending": true' in b, (path, st, b)
            st, _, b = await srv.handle(webui.Request("GET", "/api/role", {"cookie": cy, funnel.HEADER: "?1"}, b""))
            assert st.startswith("200") and b'"pending": true' in b
            st, _, b = await ahandle(srv, "POST", "/api/devices/admit", {"id": info["device"], "ok": True}, cookie=cpa)
            assert b["ok"]
            st, _, b = await srv.handle(webui.Request("GET", "/api/role", {"cookie": cy, funnel.HEADER: "?1"}, b""))
            assert b'"pending": false' in b and b'"admin": false' in b        # ammesso = ospite, non admin
    asyncio.run(go())


def test_m2_cookie_admin_copiato_non_vale_dopo_logout():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv = _setup(Path(d))
            st, cp, _ = await _login(srv)
            cpa = await _admin(srv, cp)
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cpa)
            assert b["admin"]
            copia = cpa                                                    # copia dei cookie (es. rubati dal browser)
            st, _, _ = await ahandle(srv, "POST", "/api/admin/logout", {}, cookie=cpa)
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=copia)
            assert not b["admin"] and not b["logged"], b
            st, _, _ = await ahandle(srv, "GET", "/api/commands", cookie=copia)
            cmds = (await ahandle(srv, "GET", "/api/commands", cookie=copia))[2].get("commands")
            assert not cmds
            cpa = await _admin(srv, cp)                                    # logout dell'app: anche la sessione app muore
            st, _, _ = await ahandle(srv, "POST", "/api/logout", {}, cookie=cpa)
            st, _, _ = await ahandle(srv, "GET", "/api/role", cookie=cpa)
            assert st.startswith("401")
            # una sessione admin vale solo sul SUO dispositivo
            st, cq, _ = await _login(srv)
            st, cp2, _ = await _login(srv, cp.split("; ", 1)[1])
            cpa2 = await _admin(srv, cp2)
            stolen = cq + "; " + cpa2.split("; ")[-1]
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=stolen)
            assert not b["logged"] and not b["admin"], b
    asyncio.run(go())


def test_m3_sessioni_scadute_rifiutate():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        s = websession.create(d, "tok", "app", A, now=1000.0)
        assert websession.check(d, "tok", s, "app", now=1001.0)
        assert not websession.check(d, "tok", s, "app", now=1000.0 + websession.ttl("app") + 1)
        a = websession.create(d, "tok", "admin", A, trusted=False, now=1000.0)
        assert not websession.check(d, "tok", a, "admin", now=1000.0 + roles.ADMIN_HOURS * 3600 + 1)
        t = websession.create(d, "tok", "admin", A, trusted=True, now=1000.0)
        assert websession.check(d, "tok", t, "admin", now=1000.0 + roles.ADMIN_HOURS * 3600 + 1)
        assert not websession.check(d, "tok", t, "admin", now=1000.0 + websession.TRUST_DAYS * 86400 + 1)
        assert not websession.check(d, "tok", s, "admin") and not websession.check(d, "tok", a, "app")   # tipi separati
        raw = (d / websession.FILE).read_text()
        assert s not in raw and a not in raw and posix_mode((d / websession.FILE), 0o600) == 0o600


def test_rotazione_token_invalida_le_sessioni():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv = _setup(Path(d))
            st, cp, _ = await _login(srv)
            cpa = await _admin(srv, cp)
            st, cg, _ = await _login(srv)
            vecchio = srv.token
            st, h, b = await ahandle(srv, "POST", "/api/admin/token/rotate", {}, cookie=cpa)
            assert b["ok"] and b["token"] != vecchio and srv.token == b["token"]
            for ck in (cg, cpa):
                st, _, _ = await ahandle(srv, "GET", "/api/role", cookie=ck)
                assert st.startswith("401"), ck
            st, _, _ = await ahandle(srv, "POST", "/api/login", {"token": vecchio})
            assert st.startswith("401")
            webui.rotate_token(Path(d))                                     # dal PC (--web-token-nuovo): il server lo vede
            assert srv.token != b["token"]
    asyncio.run(go())


def test_b1_ospite_non_falsifica_un_fidato():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv = _setup(Path(d))
            st, cp, info = await _login(srv)
            await _admin(srv, cp)
            fidato = info["device"]
            st, cg, _ = await _login(srv)                                  # l'ospite ha il token…
            import hashlib
            import hmac
            forged = f"{fidato}.{hmac.new(srv.token.encode(), b'device:' + fidato.encode(), hashlib.sha256).hexdigest()[:32]}"
            st, cf, _ = await _login(srv, f"{devices.COOKIE}={forged}")   # …e firma col token l'id del fidato
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cf)
            assert not b["trusted"] and b["device"]["id"] != fidato, b
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cg.split(";")[0] + f"; {devices.COOKIE}={forged}")
            assert not b["trusted"], b                                     # anche cambiando il cookie a sessione aperta
            # fidato senza sessione admin = non admin; con la password = admin per VABS_TRUST_DAYS, non per sempre
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cp)
            assert b["trusted"] and not b["admin"]
    asyncio.run(go())


def test_riavvio_persistenza_revoche():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv = _setup(Path(d))
            st, cp, _ = await _login(srv)
            cpa = await _admin(srv, cp)
            st, cx, info = await _login(srv)
            await ahandle(srv, "POST", "/api/devices/block", {"id": info["device"], "ok": True}, cookie=cpa)
            await ahandle(srv, "POST", "/api/admin/logout", {}, cookie=cpa)
            srv2, _ = make()
            srv2.data, srv2._token = Path(d), webui.ensure_token(Path(d))
            st, _, b = await ahandle(srv2, "GET", "/api/role", cookie=cpa)
            assert st.startswith("200") and not b["admin"] and b["trusted"]   # app ok, admin chiusa resta chiusa
            st, _, _ = await ahandle(srv2, "GET", "/api/role", cookie=cx)
            assert st.startswith("401")                                     # bloccato resta fuori
            st, _, _ = await _login(srv2, cx.split("; ", 1)[1])
            assert st.startswith("403")
    asyncio.run(go())


def test_migrazione_cookie_vecchio_una_volta():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        devices.touch(d, A)
        devices.set_trust(d, A, True)
        import hashlib
        import hmac
        old = f"{A}.{hmac.new(b'tok', b'device:' + A.encode(), hashlib.sha256).hexdigest()[:32]}"
        websession.secret(d)                                                # aggiornamento: segreto creato, A = legacy
        assert devices.parse_cookie(d, old) == ""
        assert devices.parse_legacy(d, "tok", old) == A                     # una volta sola…
        assert devices.parse_legacy(d, "tok", old) == ""                    # …poi solo il cookie nuovo
        devices.touch(d, "c3c3c3c3c3c3c3c3")                                # registrato DOPO: mai legacy
        forged = "c3c3c3c3c3c3c3c3." + hmac.new(b"tok", b"device:c3c3c3c3c3c3c3c3", hashlib.sha256).hexdigest()[:32]
        assert devices.parse_legacy(d, "tok", forged) == ""


def test_revoca_fiducia_dall_app_chiude_le_sessioni_admin():   # fix95b
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv = _setup(d)
            st, cp, _ = await _login(srv)
            cpa = await _admin(srv, cp)                                    # principale
            st, cx, info = await _login(srv)
            x = info["device"]
            cxa = await _admin(srv, cx)                                    # x entra con la password…
            st, _, b = await ahandle(srv, "POST", "/api/devices/trust", {"id": x, "ok": True}, cookie=cpa)
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cxa)
            assert b["admin"]                                              # …e viene reso fidato: admin
            copia = cxa
            st, cy, info_y = await _login(srv)                             # altro dispositivo fidato con sessione admin
            cya = await _admin(srv, cy)
            await ahandle(srv, "POST", "/api/devices/trust", {"id": info_y["device"], "ok": True}, cookie=cpa)
            st, _, b = await ahandle(srv, "POST", "/api/devices/trust", {"id": x, "ok": False}, cookie=cpa)   # «No»
            assert b["ok"]
            assert websession.count(d, x, "admin") == 0                    # su disco: nessuna sessione admin di x
            for ck in (cxa, copia):
                st, _, b = await ahandle(srv, "GET", "/api/role", cookie=ck)
                assert not b["admin"] and not b["logged"] and not b["trusted"], b
                st, _, b = await ahandle(srv, "GET", "/api/devices", cookie=ck)
                assert st.startswith("403")
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cx)          # solo il cookie dell'app di x:
            assert st.startswith("200") and not b["admin"] and not b["trusted"], (st, b)   # sessione app valida…
            st, _, _ = await ahandle(srv, "GET", "/api/devices", cookie=cx)
            assert st.startswith("403"), st                                # …ma solo ospite (401 = app chiusa)
            st, _, b = await ahandle(srv, "POST", "/api/devices/trust", {"id": x, "ok": True}, cookie=cpa)
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=copia)
            assert not b["admin"] and b["trusted"]                         # ridata la fiducia: la vecchia sessione NON torna
            for ck in (cpa, cya):                                          # gli altri dispositivi restano admin
                st, _, b = await ahandle(srv, "GET", "/api/role", cookie=ck)
                assert b["admin"], b
            srv2, _ = make()                                               # riavvio: la revoca resta
            srv2.data, srv2._token = d, webui.ensure_token(d)
            st, _, b = await ahandle(srv2, "GET", "/api/role", cookie=copia)
            assert not b["admin"] and not b["logged"]
    asyncio.run(go())


def test_revoca_dal_pc_uguale_all_app():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        devices.touch(d, A)
        devices.set_trust(d, A, True)
        s = websession.create(d, "tok", "admin", A, trusted=True)
        other = websession.create(d, "tok", "admin", P, trusted=True)
        app = websession.create(d, "tok", "app", A)
        assert devices.cli(d, ["revoca", A], out=lambda *a: None) == 0
        assert not websession.check(d, "tok", s, "admin") and websession.check(d, "tok", other, "admin")
        assert websession.check(d, "tok", app, "app")                    # resta ospite: l'app non si chiude


def test_cambio_password_chiude_tutte_le_sessioni_admin():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv = _setup(d)
            st, cp, _ = await _login(srv)
            cpa = await _admin(srv, cp)                                    # principale fidato (durata lunga)
            st, cx, _ = await _login(srv)
            cxa = await _admin(srv, cx)                                    # non fidato (12 h)
            roles.set_password(d, "nuovapass99")                           # come ./vabs.sh --admin-password
            assert websession.count(d, kind="admin") == 0
            for ck in (cpa, cxa):
                st, _, b = await ahandle(srv, "GET", "/api/role", cookie=ck)
                assert st.startswith("200") and not b["admin"] and not b["logged"], b
            st, _, _ = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=cp)
            assert st.startswith("401")                                    # la vecchia password non vale più
            st, _, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "nuovapass99"}, cookie=cp)
            assert b["admin"]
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
    print(f"test_fix95: {ok}/{len(tests_)} OK")
