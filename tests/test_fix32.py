"""
test_fix32 — F5 due ingressi dell'app web (vabs/roles.py + webui): ADMIN con password (cookie firmato a tempo, tentativi
limitati), NORMALE solo voce (se acceso dall'admin): niente comandi «/», niente conferme (rifiutate in automatico).
Niente rete: richieste costruite a mano come in test_fix20.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix20 import ahandle, make  # noqa: E402

from vabs import roles, webui  # noqa: E402
from tests import posix_mode   # noqa: E402


def _srv(d: Path, ask: bool = False):
    srv, agent = make(ask)
    srv.data = d
    from tests.stubs import trusted_device
    return srv, agent, "vabs_s=" + srv.new_session() + "; " + trusted_device(d, srv.token)


def test_password_e_cookie():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        assert not roles.has_password(d) and not roles.check_password(d, "qualcosa1")
        try:
            roles.set_password(d, "corta")
            raise AssertionError("password corta accettata")
        except ValueError:
            pass
        roles.set_password(d, "segreta123")
        assert posix_mode((d / roles.FILE), 0o600) == 0o600
        assert roles.check_password(d, "segreta123") and not roles.check_password(d, "segreta124")
        from vabs import websession    # fix95: sessioni admin lato server (prima: cookie firmato col token)
        v = websession.create(d, "tok", "admin", "a1a1a1a1a1a1a1a1", now=1000.0)
        assert websession.check(d, "tok", v, "admin", now=1001.0)
        assert not websession.check(d, "altro", v, "admin", now=1001.0)                       # token diverso
        assert not websession.check(d, "tok", v, "admin", now=1000.0 + roles.ADMIN_HOURS * 3600 + 1)   # scaduta
        assert not websession.check(d, "tok", "falso", "admin") and not websession.check(d, "tok", "", "admin")
        roles.set_password(d, "nuovapass1")                                       # cambio password = sessioni chiuse
        assert not websession.check(d, "tok", v, "admin", now=1001.0)
        assert roles.voice_enabled(d)          # fix89b: accesa di serie
        roles.set_voice(d, False)
        assert not roles.voice_enabled(d)
        roles.set_voice(d, True)
        assert roles.voice_enabled(d) and roles.check_password(d, "nuovapass1")


def test_ingresso_admin():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _, ck = _srv(d)
            roles.set_voice(d, False)   # fix89b: la voce ora è accesa di serie; qui si prova la voce spenta
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=ck)
            assert {k: b[k] for k in ("admin", "admin_set", "voice", "trusted")} == {"admin": False, "admin_set": False, "voice": False, "trusted": True}, b
            st, _, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "x"}, cookie=ck)
            assert st.startswith("409") and "--admin-password" in b["error"]
            roles.set_password(d, "segreta123")
            st, _, _ = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"})   # senza token: no
            assert st.startswith("401")
            webui.FAIL_DELAY, old = 0, webui.FAIL_DELAY
            try:
                st, _, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "sbagliata"}, cookie=ck)
                assert st.startswith("401")
                st, h, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=ck)
                assert b["ok"] and b["admin"] and h["Set-Cookie"].startswith(roles.ADMIN_COOKIE + "=") and "HttpOnly" in h["Set-Cookie"]
                ack = ck + "; " + h["Set-Cookie"].split(";")[0]
                st, _, b = await ahandle(srv, "GET", "/api/role", cookie=ack)
                assert b["admin"] and b["admin_set"]
                st, _, b = await ahandle(srv, "GET", "/api/commands", cookie=ack)
                assert b["commands"]
                st, _, b = await ahandle(srv, "POST", "/api/admin/voice", {"on": True}, cookie=ack)
                assert b["voice"] and roles.voice_enabled(d)
                st, _, _ = await ahandle(srv, "POST", "/api/admin/voice", {"on": False}, cookie="vabs_s=" + srv.new_session())    # non fidato
                assert st.startswith("403") and roles.voice_enabled(d)
                st, _, b = await ahandle(srv, "GET", "/api/role", cookie=ck)     # fix95: fidato SENZA sessione admin = non admin
                assert not b["admin"] and b["trusted"]
                for _ in range(5):
                    await ahandle(srv, "POST", "/api/admin/login", {"password": "no"}, cookie=ck)
                st, _, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=ck)
                assert st.startswith("429"), st                                       # troppi tentativi
            finally:
                webui.FAIL_DELAY = old
    asyncio.run(go())


def test_ingresso_voce_limiti():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, agent, ck = _srv(d, ask=True)
            roles.set_voice(d, False)   # fix89b: la voce ora è accesa di serie; qui si prova la voce spenta
            st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "ciao"}, cookie=ck)
            assert st.startswith("403") and "spento" in b["error"]
            roles.set_voice(d, True)
            st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "/status"}, cookie=ck)
            assert st.startswith("403") and "admin" in b["error"]
            st, _, b = await ahandle(srv, "GET", "/api/commands", cookie=ck)
            assert b["commands"] == []
            st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "cancella build"}, cookie=ck)
            assert st.startswith("202"), (st, b)
            await srv.task
            assert agent.answer is False                                              # conferma rifiutata da sola
            evs = srv.hub.since(0)
            assert not any(e["type"] == "confirm" for e in evs)
            assert any(e["type"] == "notice" and "richiede l'admin" in e["text"] for e in evs)
            assert any(e["type"] == "user" and e.get("voice") for e in evs)
            assert srv.ui.deny_confirms is False
            st, _, _ = await ahandle(srv, "POST", "/api/confirm", {"id": "x", "ok": True}, cookie=ck)
            assert st.startswith("403")
            # lo stesso turno da admin: la conferma arriva davvero
            roles.set_password(d, "segreta123")
            ack = ck + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
            st, _, _ = await ahandle(srv, "POST", "/api/send", {"text": "cancella build"}, cookie=ack)
            for _ in range(100):
                await asyncio.sleep(0.01)
                if srv.ui.pending:
                    break
            cid = next(iter(srv.ui.pending))
            st, _, b = await ahandle(srv, "POST", "/api/confirm", {"id": cid, "ok": True}, cookie=ack)
            assert b["ok"]
            await srv.task
            assert agent.answer is True
    asyncio.run(go())


def test_html_ha_i_due_ingressi():
    html = (Path(webui.STATIC) / "index.html").read_text(encoding="utf-8")
    for needle in ('id="gate"', 'id="hud"', "/api/admin/login", "/api/role", "enterHud", 'id="core"'):
        assert needle in html, needle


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
