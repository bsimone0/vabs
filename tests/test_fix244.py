"""fix244: dispositivi, notifiche push, vault e server web più robusti.

Esegui: python -m tests.test_fix244
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import posix_mode  # noqa: E402
from tests.test_fix20 import make  # noqa: E402,F401
from vabs import devices, funnel, push, roles, vault, webui, websession  # noqa: E402

UA_APP = "Android; wv)"


def _tmp() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory()


def _server(d: Path) -> webui.WebServer:
    webui.FAIL_DELAY = 0
    hub = webui.Hub()
    return webui.WebServer(webui.ensure_token(d), webui.WebUI(hub, lambda s: s), hub, data=d)


def _sub(name: str, p256dh: bytes) -> dict:
    return {"endpoint": f"https://fcm.googleapis.com/{name}", "keys": {"p256dh": push.b64u(p256dh), "auth": push.b64u(b"a" * 16)}}


def _point() -> bytes:
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(s.Encoding.X962, s.PublicFormat.UncompressedPoint)


# 1
def test_cli_revoca_blocca_toglie_il_principale_web_no():
    for act in ("revoca", "blocca", "togli"):
        with _tmp() as t:
            d = Path(t)
            a, _ = devices.touch(d, "", UA_APP)
            assert devices.bootstrap(d, a)
            assert not devices.set_trust(d, a, False) and not devices.set_blocked(d, a, True) and not devices.remove(d, a)
            out: list[str] = []
            assert devices.cli(d, [act, a], out=out.append) == 0, (act, out)
            assert not devices.is_trusted(d, a)
            dev = devices.get(d, a)
            assert dev is None if act == "togli" else not dev["primary"], (act, dev)
            if act != "togli":   # revocato/bloccato: non torna principale col prossimo accesso admin
                assert not devices.bootstrap(d, a)
            if act == "blocca":
                assert any("--web-token-nuovo" in x and "--admin-password" in x for x in out), out
            n, _ = devices.touch(d, "", UA_APP)   # lo stesso telefono senza cookie: id nuovo, niente promozione
            assert not devices.bootstrap(d, n), act
            assert any("--dispositivi principale" in x for x in out), out


# 2
def test_chiave_fuori_curva_rifiutata_e_una_iscrizione_rotta_non_ferma_le_altre():
    with _tmp() as t:
        d = Path(t)
        assert push.subscribe(d, _sub("bad", b"\x04" + b"\x01" * 64))
        assert push.subscribe(d, _sub("good", _point())) == ""
        x = push._load(d)   # iscrizioni già salvate e rotte
        x["subs"].insert(0, {"endpoint": "https://fcm.googleapis.com/vecchia", "p256dh": push.b64u(b"\x04" + b"\x01" * 64),
                             "auth": push.b64u(b"a" * 16)})
        x["subs"].insert(0, {"endpoint": "https://fcm.googleapis.com:abc/porta"})
        push._save(d, x)
        sent: list[str] = []
        assert push.send_all(d, "t", post=lambda u, b, h: sent.append(u) or 201) == 1, sent
        assert sent == ["https://fcm.googleapis.com/good"]


# 3
def test_iscrizioni_concorrenti_nessuna_persa():
    with _tmp() as t:
        d = Path(t)
        push.public_key(d)
        key, errs, lost = _point(), [], 0
        for _ in range(15):
            push._save(d, {**push._load(d), "subs": []})

            def one(i: int) -> None:
                try:
                    push.subscribe(d, _sub(str(i), key))
                except Exception as e:  # noqa: BLE001
                    errs.append(e)
            ts = [threading.Thread(target=one, args=(i,)) for i in range(6)]
            [x.start() for x in ts]
            [x.join() for x in ts]
            lost += 6 - push.count(d)
        assert not errs and lost == 0, (lost, errs[:2])


# 4 + 8
def test_vault_forget_token_con_apostrofo_e_permessi():
    with _tmp() as t:
        d = Path(t)
        env, v = d / "env", d / "v.vault"
        env.write_text("A=\"o'hara\"\nB=due\n")
        old = os.umask(0o022)
        try:
            vault.create(env, v, "passwordfinta")
            assert posix_mode(v, 0o600) == 0o600
            v.write_bytes(vault.encrypt(b"A=\"o'hara\"\nM=\"riga1\nriga2\"\nexport CLAUDE_CODE_OAUTH_TOKEN=finto\nB=due",
                                        "passwordfinta"))
            os.chmod(v, 0o644)
            assert vault.forget_token(v, "passwordfinta")
            assert posix_mode(v, 0o600) == 0o600
        finally:
            os.umask(old)
        assert vault._read_values(v, "passwordfinta") == {"A": "o'hara", "M": "riga1\nriga2", "B": "due"}
        assert not list(d.glob("*.tmp"))


# 5
def test_blocco_dalla_cli_non_annullato_dal_server():
    with _tmp() as t:
        d = Path(t)
        x, _ = devices.touch(d, "", "x", now=1)
        orig, procs = devices._load, []

        def load(p: Path):
            r = orig(p)
            if not procs:   # un ALTRO processo (la CLI) blocca mentre il server ha già letto il file
                procs.append(subprocess.Popen(
                    [sys.executable, "-c", "import sys; from pathlib import Path; from vabs import devices; "
                     "devices.set_blocked(Path(sys.argv[1]), sys.argv[2], True)", str(d), x], cwd=ROOT))
                try:
                    procs[0].wait(3)   # senza lock finisce qui; col lock aspetta che il server abbia salvato
                except subprocess.TimeoutExpired:
                    pass
            return r
        with mock.patch.object(devices, "_load", load):
            devices.touch(d, x, "x", now=1000)
        assert procs[0].wait(30) == 0
        assert devices.is_blocked(d, x)


# 6
def test_bloccato_non_sfrattato_dal_tetto():
    with _tmp() as t:
        d = Path(t)
        b, _ = devices.touch(d, "", "x", now=1)
        devices.set_blocked(d, b, True)
        for i in range(devices.MAX_DEVICES + 5):
            devices.touch(d, "", "y", now=100 + i)
        assert devices.is_blocked(d, b) and len(devices.all_devices(d)) == devices.MAX_DEVICES


# 7
def test_non_ascii_non_solleva():
    with _tmp() as t:
        d = Path(t)
        srv = _server(d)
        assert devices.parse_cookie(d, "0123456789abcdef.è") == ""
        assert not srv._token_ok("è") and not srv._token_ok("\ud800")
        srv2 = _server(d)
        srv2.data = None
        assert not srv2.authed(webui.Request("GET", "/", {"cookie": f"{webui.COOKIE}=è"}, b""))


# limiti chiusi dopo fix247: web_sessions.json senza lock
def test_sessioni_concorrenti_nessuna_persa_e_revoca_non_annullata():
    with _tmp() as t:
        d = Path(t)
        orig = websession._load

        def slow(p: Path):
            r = orig(p)
            time.sleep(0.05)
            return r
        old = websession.create(d, "tk", "app", "a")
        sids: list[str] = []
        with mock.patch.object(websession, "_load", slow):
            ts = [threading.Thread(target=lambda: sids.append(websession.create(d, "tk", "app", "a"))) for _ in range(6)]
            ts.append(threading.Thread(target=websession.revoke, args=(d, old)))
            [x.start() for x in ts]
            [x.join() for x in ts]
        assert sum(1 for x in sids if websession.check(d, "tk", x, "app")) == 6
        assert websession.check(d, "tk", old, "app") is None
        codes: list[str] = []
        orig_pair = websession._pair_load

        def slow_pair(p: Path, now: float):
            r = orig_pair(p, now)
            time.sleep(0.05)
            return r
        with mock.patch.object(websession, "_pair_load", slow_pair):
            ts = [threading.Thread(target=lambda: codes.append(websession.new_pair_code(d, 60))) for _ in range(6)]
            [x.start() for x in ts]
            [x.join() for x in ts]
        assert websession.pending_pair_codes(d) == 6


def test_rinnovo_non_resuscita_una_sessione_revocata():
    with _tmp() as t:
        d = Path(t)
        old = time.time() - websession.ttl("app") * 0.75   # oltre metà vita: check la allunga
        sid = websession.create(d, "tk", "app", "a", now=old)
        orig, procs = websession._load, []

        def load(p: Path):
            r = orig(p)
            if not procs:   # un ALTRO processo revoca mentre questo ha già letto il file
                procs.append(subprocess.Popen(
                    [sys.executable, "-c", "import sys; from pathlib import Path; from vabs import websession; "
                     "websession.revoke(Path(sys.argv[1]), sys.argv[2])", str(d), sid], cwd=ROOT))
                try:
                    procs[0].wait(3)
                except subprocess.TimeoutExpired:
                    pass
            return r
        with mock.patch.object(websession, "_load", load):
            websession.check(d, "tk", sid, "app")
        assert procs[0].wait(30) == 0
        assert websession.check(d, "tk", sid, "app") is None


# limiti chiusi dopo fix247: iscrizioni push senza id dopo un blocco
def test_dopo_un_blocco_le_iscrizioni_senza_dispositivo_non_ricevono():
    with _tmp() as t:
        d = Path(t)
        a, _ = devices.touch(d, "", UA_APP)
        assert devices.bootstrap(d, a)
        b, _ = devices.touch(d, "", "x")
        assert push.subscribe(d, _sub("vecchia", _point())) == ""
        assert push.subscribe(d, _sub("principale", _point()), a) == ""
        sent: list[str] = []

        def send() -> list[str]:
            sent.clear()
            push.send_all(d, "t", post=lambda u, h, x: sent.append(u.rsplit("/", 1)[1]) or 201)
            return sorted(sent)
        assert send() == ["principale", "vecchia"]
        assert devices.set_blocked(d, b, True)
        assert send() == ["principale"]
        for undo in (lambda: devices.set_blocked(d, b, False), lambda: devices.remove(d, b)):
            assert undo() and send() == ["principale"]   # sbloccare o togliere non la risuscita
        # blocco fatto prima di questa correzione: l'iscrizione senza id è ancora nel file
        c, _ = devices.touch(d, "", "y")
        devices.set_blocked(d, c, True)
        for undo in (lambda: devices.set_blocked(d, c, False), lambda: devices.remove(d, c)):
            devices.set_blocked(d, c, True)
            assert push.subscribe(d, _sub("rimasta", _point())) == ""
            assert send() == ["principale"]
            assert undo() and send() == ["principale"]


# 9
def test_push_non_segue_redirect():
    import http.server
    hits: list[str] = []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):  # noqa: ANN002
            pass

        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/interno")
            self.end_headers()

        def do_GET(self):  # noqa: N802
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with mock.patch.dict(os.environ, {"no_proxy": "*"}):
            st = push._post(f"http://127.0.0.1:{srv.server_port}/x", b"z", {"Authorization": "vapid finto"})
    finally:
        srv.shutdown()
        srv.server_close()
    assert st == 302 and hits == [], (st, hits)


# 10
def test_devices_corrotto_fallisce_chiuso():
    async def go():
        for bad in ("", "[1]", '{"devices": 3}', '{"devices": {"a": 1}}'):
            with _tmp() as t:
                d = Path(t)
                srv = _server(d)
                sid = srv.new_session()
                (d / devices.FILE).write_text(bad)
                st, _, _ = await srv.handle(webui.Request("GET", "/api/role", {"cookie": f"{webui.COOKIE}={sid}"}, b""))
                assert st.startswith("503"), (bad, st)
                out: list[str] = []
                assert devices.cli(d, [], out=out.append) == 1 and out, bad
                assert devices.targets(d)[0] == [devices.targets(d)[0][0]]
                assert (d / devices.FILE).read_text() == bad   # nessuno lo sovrascrive
                assert push.send_all(d, "t", post=lambda *a: 201) == 0
    asyncio.run(go())


# 11
async def _raw(srv: webui.WebServer, head: str, body: bytes = b"") -> bytes:
    s = await asyncio.start_server(srv._client, "127.0.0.1", 0)
    try:
        r, w = await asyncio.open_connection("127.0.0.1", s.sockets[0].getsockname()[1])
        w.write(head.encode("latin-1") + b"\r\n\r\n" + body)
        await w.drain()
        got = await asyncio.wait_for(r.readline(), 5)
        w.close()
        return got
    finally:
        s.close()


def test_upload_corpo_letto_solo_dopo_autenticazione():
    async def go():
        with _tmp() as t, _tmp() as wd:
            d = Path(t)
            srv = _server(d)
            srv.agent = mock.Mock(cwd=wd)
            big = "POST /api/upload HTTP/1.1\r\nX-Vabs: 1\r\nX-Filename: a.txt\r\nContent-Length: 9000000"
            assert b" 401 " in await _raw(srv, big)   # niente corpo inviato: la risposta arriva lo stesso
            assert b" 401 " in await _raw(srv, big + "\r\nCookie: vabs_s=falso")
            assert b" 403 " in await _raw(srv, big + f"\r\nCookie: {webui.COOKIE}={srv.new_session()}")
            get = "GET /api/upload HTTP/1.1\r\nContent-Length: 9000000"
            assert await _raw(srv, get) == b""   # il tetto grande vale solo per il POST
            roles.set_password(d, "passwordfinta")
            a, _ = devices.touch(d, "", UA_APP)
            devices.bootstrap(d, a)
            cookie = f"{webui.COOKIE}={srv.new_session(a)}; {roles.ADMIN_COOKIE}={srv.new_admin(a)}"
            ok = await _raw(srv, f"POST /api/upload HTTP/1.1\r\nX-Vabs: 1\r\nX-Filename: a.txt\r\nContent-Length: 4\r\nCookie: {cookie}", b"ciao")
            assert b" 200 " in ok, ok
            assert [p.read_bytes() for p in Path(wd).rglob("a.txt")] == [b"ciao"]
    asyncio.run(go())


# parse_legacy: il token web è noto agli ospiti → col vecchio cookie niente dal link pubblico, né per revocati/bloccati
def test_vecchio_cookie_ristretto():
    from tests.test_fix97 import _legacy
    with _tmp() as t:
        d = Path(t)
        srv = _server(d)
        a, _ = devices.touch(d, "", UA_APP)
        devices.bootstrap(d, a)
        devices.mark_legacy(d)
        forged = f"{devices.COOKIE}={_legacy(srv.token, a)}"
        req = webui.Request("GET", "/", {"cookie": forged, funnel.HEADER: "?1"}, b"")
        assert srv._device_of(req)[0] == "", "dal link pubblico il vecchio cookie non vale"
        assert srv._device_of(webui.Request("GET", "/", {"cookie": forged}, b""))[0] == a   # tailnet: come prima
        b, _ = devices.touch(d, "", "x")
        c, _ = devices.touch(d, "", "y")
        devices.mark_legacy(d)
        devices.set_blocked(d, c, True)
        for net in (False, True):   # bloccato: riconosciuto (quindi rifiutato), segno non consumato
            assert devices.parse_legacy(d, srv.token, _legacy(srv.token, c), internet=net) == c


def test_vecchio_cookie_di_un_bloccato_rifiutato():
    from tests.test_fix97 import _legacy

    async def go():
        for head in ({}, {funnel.HEADER: "?1"}):
            with _tmp() as t:
                d = Path(t)
                srv = _server(d)
                c, _ = devices.touch(d, "", "y")
                devices.mark_legacy(d)
                devices.set_blocked(d, c, True)
                req = webui.Request("POST", "/api/login", {"x-vabs": "1", "cookie": f"{devices.COOKIE}={_legacy(srv.token, c)}", **head},
                                    json.dumps({"token": srv.token}).encode())
                with mock.patch.object(funnel, "is_on", lambda data: True):
                    st, _, _ = await srv.handle(req)
                assert st.startswith("403") and len(devices.all_devices(d)) == 1, (head, st)
    asyncio.run(go())


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    fails = 0
    for n, f in tests:
        try:
            f()
            print(f"ok   {n}")
        except Exception as e:  # noqa: BLE001
            fails += 1
            print(f"FAIL {n}: {type(e).__name__}: {str(e)[:300]}")
    print(f"{len(tests) - fails}/{len(tests)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
