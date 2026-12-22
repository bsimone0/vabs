"""
test_fix89 — scelta utente 2026-12-09: link dell'app usabile da qualsiasi telefono senza Tailscale (Funnel) a tempo,
accessi «come oggi» (token + password), avviso al telefono principale per ogni dispositivo nuovo. Niente rete.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix20 import ahandle, make  # noqa: E402
from vabs import devices, funnel, push, roles, webui  # noqa: E402
from tests import come_linux   # noqa: E402

A = "a1b2c3d4e5f60708"


class FakeTS:
    def __init__(self, rc: int = 0, msg: str = "", funnel: bool = True) -> None:
        self.funnel = funnel
        self.calls: list[tuple] = []
        self.rc, self.msg = rc, msg

    def __call__(self, *args, timeout: float = 20):
        self.calls.append(args)
        if args[:2] == ("status", "--json"):
            caps = {"https": [], "funnel": []} if self.funnel else {"https": []}
            return 0, '{"Self": {"ID": "nABC", "CapMap": %s}}' % str(caps).replace("'", '"')
        if args[:2] == ("funnel", "status"):
            return 0, "https://pc.ts.net (Funnel on)"
        return self.rc, self.msg


def fake_run(log: list):
    def run(cmd, **k):
        log.append(cmd)
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    return run


@come_linux
def test_on_off_timer():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        ts, log = FakeTS(), []
        ok, msg = funnel.on(d, 8765, 2, ts=ts, run=fake_run(log), now=1000.0)
        assert ok and "ACCESO" in msg, msg
        assert ts.calls[1] == ("funnel", "--bg", "--yes", "http://127.0.0.1:8765")
        assert funnel.until(d) == 1000.0 + 7200 and funnel.is_on(d, now=1001) and not funnel.is_on(d, now=8300)
        sr = [c for c in log if c[0] == "systemd-run"][0]
        assert "--on-active=7200" in sr and f"--unit={funnel.UNIT}" in sr
        script = sr[-1]
        assert "funnel --https=443 off" in script and "serve --bg http://127.0.0.1:8765" in script and "funnel.json" in script
        assert funnel.on(d, 8765, 999, ts=FakeTS(), run=fake_run([]), now=0)[0] and funnel.until(d) == 24 * 3600   # tetto 24 h
        assert funnel.on(d, 8765, 1, ts=FakeTS(), run=fake_run([]), now=0)[0] and funnel.until(d) == 24 * 3600   # non accorcia
        ok, msg = funnel.off(d, 8765, ts=ts, run=fake_run(log))
        assert ok and not funnel.is_on(d) and ("funnel", "--https=443", "off") in ts.calls
        assert ts.calls[-1] == ("serve", "--bg", "http://127.0.0.1:8765")


def test_errore_funnel_spiegato():
    with tempfile.TemporaryDirectory() as d:
        ok, msg = funnel.on(Path(d), 8765, ts=FakeTS(1, "Funnel not available; \"funnel\" node attribute not set"),
                            run=fake_run([]))
        assert not ok and "admin/acls" in msg and not funnel.is_on(Path(d))


def test_internet_dopo_scadenza_rifiutato_e_avviso():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _ = make()
            srv.data = d
            sent: list = []
            old = push.notify_bg
            push.notify_bg = lambda *a, **k: sent.append((a, k))
            try:
                pub = {funnel.HEADER: "?1", "cookie": "vabs_s=" + srv.new_session()}
                st, _, b = await srv.handle(webui.Request("GET", "/api/role", dict(pub), b""))
                assert st.startswith("403") and "scaduto" in b.decode()               # Funnel spento: niente da internet
                st, _, _ = await srv.handle(webui.Request("GET", "/api/role", {"cookie": "vabs_s=" + srv.new_session()}, b""))
                assert st.startswith("200")                                            # dalla tailnet: come prima
                funnel.state_path(d).write_text('{"until": %f}' % (time.time() + 600))
                st, _, _ = await srv.handle(webui.Request("GET", "/api/role", {funnel.HEADER: "?1"}, b""))
                assert st.startswith("401")                                            # senza token: fuori
                sent.clear()
                srv.new_notes = []    # l'accesso dalla tailnet qui sopra era già un dispositivo nuovo (avviso contato)
                st, _, b = await srv.handle(webui.Request("GET", "/api/role", dict(pub), b""))
                assert st.startswith("200")
                news = [k for _, k in sent if k.get("tag") == "device-new"]
                assert len(news) == 1 and "INTERNET" in sent[0][0][2] and "ASPETTA" in sent[0][0][2], sent   # fix95
                assert any("INTERNET" in e.get("text", "") for e in srv.hub.since(0))
                # stesso dispositivo (cookie) → nessun nuovo avviso; ondata di dispositivi nuovi → al massimo 5
                cookie = pub["cookie"] + f"; {devices.COOKIE}={devices.cookie_value(srv.data, A)}"
                for _ in range(2):
                    await srv.handle(webui.Request("GET", "/api/role", {funnel.HEADER: "?1", "cookie": cookie}, b""))
                for _ in range(10):   # fix95: dispositivo nuovo = sessione nuova (la sessione resta legata al suo)
                    await srv.handle(webui.Request("GET", "/api/role", {funnel.HEADER: "?1", "cookie": "vabs_s=" + srv.new_session()}, b""))
                assert len([k for _, k in sent if k.get("tag") == "device-new"]) == 5
                assert roles.voice_enabled(d)                      # fix89b: voce senza password accesa di serie
                assert "ASPETTA" in sent[0][0][2]                    # fix95: da internet aspetta il principale
                srv.new_notes = []
                sent.clear()
                await srv.handle(webui.Request("GET", "/api/role", {"cookie": "vabs_s=" + srv.new_session()}, b""))
                assert "chat vocale ospite" in sent[0][0][2]         # dalla tailnet: come prima
                roles.set_voice(d, False)
                srv.new_notes = []
                sent.clear()
                await srv.handle(webui.Request("GET", "/api/role", {"cookie": "vabs_s=" + srv.new_session()}, b""))
                assert "non usa nulla" in sent[0][0][2]
            finally:
                push.notify_bg = old
    asyncio.run(go())


def test_funnel_non_permesso_e_timeout():
    with tempfile.TemporaryDirectory() as d:
        ts = FakeTS(funnel=False)
        ok, msg = funnel.on(Path(d), 8765, ts=ts, run=fake_run([]))
        assert not ok and "f/funnel?node=nABC" in msg and not any(c[0] == "funnel" for c in ts.calls), msg
    import subprocess
    old = subprocess.run
    def slow(*a, **k):
        raise subprocess.TimeoutExpired(a[0], 30, output=b"To enable, visit: https://x")
    subprocess.run = slow
    from vabs import osservice
    old_exe = osservice.tailscale_exe
    osservice.tailscale_exe = lambda: "/usr/bin/tailscale"   # la CI non ha Tailscale installato
    try:
        rc, out = webui._ts("funnel", "--bg", timeout=30)
    finally:
        subprocess.run = old
        osservice.tailscale_exe = old_exe
    assert rc == 124 and "https://x" in out and "30 s" in out


def test_blocca_dispositivo():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _ = make()
            srv.data = d
            old = push.notify_bg
            push.notify_bg = lambda *a, **k: None
            try:
                roles.set_password(d, "segreta123")
                P = "b1b2c3d4e5f60708"
                cp = "vabs_s=" + srv.new_session() + f"; {devices.COOKIE}={devices.cookie_value(srv.data, P)}"
                st, _, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=cp)
                assert b["device"]["primary"]
                ca = cp + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
                cx = "vabs_s=" + srv.new_session() + f"; {devices.COOKIE}={devices.cookie_value(srv.data, A)}"
                st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cx)
                assert st.startswith("200") and b["guest"]                   # voce di serie: ospite senza password
                assert any(e["type"] == "device_new" and e["id"] == A for e in srv.hub.since(0))
                st, _, b = await ahandle(srv, "POST", "/api/devices/block", {"id": A, "ok": True}, cookie=cx)
                assert st.startswith("403")                                   # solo il principale blocca
                st, _, b = await ahandle(srv, "POST", "/api/devices/block", {"id": P, "ok": True}, cookie=ca)
                assert st.startswith("409")                                   # il principale non si blocca
                st, _, b = await ahandle(srv, "POST", "/api/devices/block", {"id": A, "ok": True}, cookie=ca)
                assert b["ok"] and [x for x in b["devices"] if x["id"] == A][0]["blocked"]
                st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cx)
                assert st.startswith("401")             # fix95: il blocco ha chiuso la sessione (prima: 403 «bloccato»)
                st, _, b = await ahandle(srv, "POST", "/api/login", {"token": srv.token}, cookie=cx)
                assert st.startswith("403") and b.get("blocked")   # e col token dallo stesso dispositivo non rientra
                st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "ciao"}, cookie=cx)
                assert st.startswith(("401", "403"))   # fix95: sessione chiusa
                assert any(e["type"] == "device_done" and e["id"] == A for e in srv.hub.since(0))
            finally:
                push.notify_bg = old
    asyncio.run(go())


def test_collega_link_e_qr():
    import shutil
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        res = funnel.pair(d, 8765, 1, ts=FakeTS(), run=fake_run([]), url="https://pc.ts.net")
        assert res["ok"] and res["public"] and res["link"].startswith("https://pc.ts.net/?t="), res
        code = res["link"].split("?t=", 1)[1]   # fix105: codice usa-e-getta valido, MAI il token principale
        assert code != webui.ensure_token(d) and webui.ensure_token(d) not in res["link"]
        from vabs import websession
        assert websession.use_pair_code(d, code)
        res = funnel.pair(d, 8765, 1, ts=FakeTS(funnel=False), run=fake_run([]), url="https://pc.ts.net")
        assert res["ok"] and not res["public"] and "solo per telefoni con Tailscale" in res["msg"]
        assert not funnel.pair(d, 8765, 1, ts=FakeTS(), run=fake_run([]), url="")["ok"]
        if shutil.which("qrencode"):
            q = funnel.qr_svg("https://pc.ts.net/?t=x")
            assert q.startswith("data:image/svg+xml;base64,") and len(q) > 500
    html = (Path(webui.__file__).parent / "web_static" / "index.html").read_text()
    assert "loadCmds().then(paintSug)" in html and "cmds.length) cmdsLoaded = true" in html   # fix89d
    assert 'id="cPair"' in html and any(c.startswith("/collega") for c, _ in webui.web_rows()) and "/api/pair" in html and "\\/collega" in html

    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _ = make()
            srv.data = d
            old = push.notify_bg, funnel.pair
            push.notify_bg = lambda *a, **k: None
            funnel.pair = lambda data, port, hours: {"ok": True, "link": "L", "port": port, "hours": hours}
            try:
                roles.set_password(d, "segreta123")
                cp = "vabs_s=" + srv.new_session() + f"; {devices.COOKIE}={devices.cookie_value(srv.data, A)}"
                st, _, b = await ahandle(srv, "POST", "/api/pair", {}, cookie=cp)
                assert st.startswith("403")                                     # senza password admin: no
                await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=cp)
                ca = cp + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
                srv.port = 9999
                st, _, b = await ahandle(srv, "POST", "/api/pair", {"hours": "2"}, cookie=ca)
                offs = []
                oldoff, oldst = funnel.off, funnel.status
                funnel.off = lambda data, port: (offs.append(port), (True, "SPENTO"))[1]
                funnel.status = lambda data: "STATO"
                try:
                    st2, _, b2 = await ahandle(srv, "POST", "/api/pair", {"hours": "off"}, cookie=ca)
                    assert b2["closed"] and b2["msg"] == "SPENTO" and offs == [9999], b2
                    st2, _, b2 = await ahandle(srv, "POST", "/api/pair", {"hours": "stato"}, cookie=ca)
                    assert b2["msg"] == "STATO"
                finally:
                    funnel.off, funnel.status = oldoff, oldst
                assert b == {"ok": True, "link": "L", "port": 9999, "hours": 2.0, "status": 200} or b["port"] == 9999, b
            finally:
                push.notify_bg, funnel.pair = old
    asyncio.run(go())


def main() -> int:
    tests = [test_on_off_timer, test_errore_funnel_spiegato, test_internet_dopo_scadenza_rifiutato_e_avviso,
             test_funnel_non_permesso_e_timeout, test_blocca_dispositivo,
             test_collega_link_e_qr]
    ok = 0
    for fn in tests:
        try:
            fn()
            ok += 1
            print(f"  PASS  {fn.__name__}")
        except Exception:
            print(f"  FAIL  {fn.__name__}")
            print("      " + traceback.format_exc().replace("\n", "\n      "))
    print(f"\n{ok}/{len(tests)} test superati")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
