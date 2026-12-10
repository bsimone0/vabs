"""
Test fix20: controllo remoto — server web (vabs/webui.py: token, cookie, CSRF, eventi, conferme, comandi),
PWA statica, setup (systemd/tailscale finti), telecomando della chiavetta (portable/remoto.py).
Niente rete esterna: solo un server locale su 127.0.0.1.
Esecuzione:   python -m tests.test_fix20
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import threading
import traceback
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_step11 import run  # noqa: E402  (installa gli stub di openai/httpx)

from vabs import webui  # noqa: E402
from vabs.results import ToolResult  # noqa: E402

PROJECT = Path(__file__).resolve().parent.parent


class FakeAgent:
    def __init__(self, ui: webui.WebUI, ask: bool = False) -> None:
        self.ui, self.ask, self.cwd, self.task_label, self.cleared = ui, ask, Path("/tmp"), "auto", False
        self.answer: bool | None = None

    async def run_turn(self, text: str) -> None:
        self.ui.provider("groq", "llama")
        self.ui.tool_start("read_file", {"path": "a.py"})
        self.ui.tool_end("read_file", ToolResult("riga1\nriga2"))
        if self.ask:
            self.answer = await self.ui.confirm("Eseguire comando", "rm -rf build")
        self.ui.text("ciao ")
        self.ui.text(text)
        self.ui.turn_end()

    def clear(self) -> None:
        self.cleared = True

    def set_task(self, t: str) -> None:
        self.task_label = t


def make(ask: bool = False) -> tuple[webui.WebServer, FakeAgent]:
    hub = webui.Hub()
    ui = webui.WebUI(hub, lambda s: s.replace("SEGRETO", "***"))
    agent = FakeAgent(ui, ask)
    tb = SimpleNamespace(mode="normal")
    srv = webui.WebServer("tok123", ui, hub, agent, None, tb, None, ui.redact)
    return srv, agent


def req(method: str, path: str, body: dict | None = None, cookie: str = "", xj: bool = True) -> webui.Request:
    h = {"cookie": cookie} if cookie else {}
    if xj and method == "POST":
        h["x-vabs"] = "1"
    return webui.Request(method, path, h, json.dumps(body).encode() if body is not None else b"")



async def ahandle(srv, *a, **k):
    st, h, b = await srv.handle(req(*a, **k))
    return st, h, (json.loads(b) if h.get("Content-Type", "").startswith("application/json") else b)


def test_token_file_private_and_stable():
    with tempfile.TemporaryDirectory() as d:
        t1 = webui.ensure_token(Path(d))
        t2 = webui.ensure_token(Path(d))
        assert t1 == t2 and len(t1) >= 24
        assert oct(os.stat(webui.token_path(Path(d))).st_mode & 0o777) == "0o600"


def test_icon_png_valid():
    png = webui.icon_png(48)
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and b"IHDR" in png and png.endswith(b"IEND\xaeB`\x82")


def test_auth_required_and_login():
    async def go():
        srv, _ = make()
        st, _, d = await ahandle(srv, "GET", "/api/state")
        assert st.startswith("401")
        st, _, _ = await ahandle(srv, "POST", "/api/login", {"token": "sbagliato"})
        assert st.startswith("401")
        st, h, d = await ahandle(srv, "POST", "/api/login", {"token": "tok123"})
        assert d["ok"] and "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
        cookie = h["Set-Cookie"].split(";")[0]
        assert "tok123" not in cookie          # il cookie non è il token
        st, _, d = await ahandle(srv, "GET", "/api/state", cookie=cookie)
        assert st.startswith("200") and d["mode"] == "normal"
    with mock.patch.object(webui, "FAIL_DELAY", 0):
        run(go())


def test_token_link_sets_cookie_and_redirects():
    async def go():
        srv, _ = make()
        st, h, _ = await srv.handle(req("GET", "/?t=tok123"))
        assert st.startswith("302") and h["Location"] == "/" and h["Set-Cookie"].startswith(webui.COOKIE + "=")
        st, h, b = await srv.handle(req("GET", "/?t=no"))
        assert st.startswith("200") and "Set-Cookie" not in h and b"<title>V.A.B.S" in b
    with mock.patch.object(webui, "FAIL_DELAY", 0):
        run(go())


def test_post_without_csrf_header_refused():
    async def go():
        srv, _ = make()
        cookie = f"{webui.COOKIE}={srv.new_session()}"
        st, _, _ = await ahandle(srv, "POST", "/api/send", {"text": "ciao"}, cookie=cookie, xj=False)
        assert st.startswith("403")
    run(go())


def test_static_and_ping_public():
    async def go():
        srv, _ = make()
        for p in ("/", "/sw.js", "/manifest.json", "/icon-192.png", "/apple-touch-icon.png"):
            st, _, _ = await srv.handle(req("GET", p))
            assert st.startswith("200"), p
        st, _, d = await ahandle(srv, "GET", "/api/ping")
        assert d["app"] == "vabs"
        st, _, _ = await srv.handle(req("GET", "/../.env"))
        assert st.startswith("404")
        json.loads((webui.STATIC / "manifest.json").read_text())   # manifest valido
    run(go())


def test_send_events_and_redaction():
    async def go():
        srv, _ = make()
        cookie = f"{webui.COOKIE}={srv.new_session()}"
        st, _, d = await ahandle(srv, "POST", "/api/send", {"text": "SEGRETO"}, cookie=cookie)
        assert st.startswith("202")
        st, _, d2 = await ahandle(srv, "POST", "/api/send", {"text": "altro"}, cookie=cookie)
        assert st.startswith("409")                       # uno alla volta
        await srv.task
        st, _, d = await ahandle(srv, "GET", "/api/events?since=0&wait=0", cookie=cookie)
        kinds = [e["type"] for e in d["events"]]
        assert kinds[0] == "user" and "tool_start" in kinds and "turn_end" in kinds and kinds[-1] == "idle"
        text = "".join(e.get("delta", "") for e in d["events"] if e["type"] == "text")
        assert text == "ciao SEGRETO"                      # la risposta dell'agente passa (il sanitizer agisce sul prompt LLM)
        te = next(e for e in d["events"] if e["type"] == "tool_end")
        assert te["ok"] and te["summary"] == "riga1"
        st, _, d = await ahandle(srv, "GET", f"/api/events?since={d['seq']}&wait=0.05", cookie=cookie)
        assert d["events"] == []                           # long-poll vuoto senza bloccare
    run(go())


def test_confirm_round_trip():
    async def go():
        srv, agent = make(ask=True)
        cookie = f"{webui.COOKIE}={srv.new_session()}"
        await ahandle(srv, "POST", "/api/send", {"text": "pulisci"}, cookie=cookie)
        for _ in range(50):
            await asyncio.sleep(0)
            if srv.ui.pending:
                break
        ev = next(e for e in srv.hub.events if e["type"] == "confirm")
        assert ev["detail"] == "rm -rf build"
        st, _, d = await ahandle(srv, "POST", "/api/confirm", {"id": ev["id"], "ok": True}, cookie=cookie)
        assert d["ok"]
        await srv.task
        assert agent.answer is True
        assert any(e["type"] == "confirm_done" for e in srv.hub.events)
        st, _, d = await ahandle(srv, "POST", "/api/confirm", {"id": ev["id"], "ok": True}, cookie=cookie)
        assert st.startswith("409")                        # già risposta
    run(go())


def test_confirm_timeout_is_no():
    async def go():
        ui = webui.WebUI(webui.Hub())
        with mock.patch.object(webui, "CONFIRM_TIMEOUT", 0.01):
            assert await ui.confirm("x", "y") is False
        assert not ui.pending
    run(go())


def test_ask_secret_never_via_web():
    async def go():
        ui = webui.WebUI(webui.Hub())
        assert await ui.ask_secret("chiave groq") is None
        assert "solo dal PC" in ui.hub.events[-1]["text"]
    run(go())


def test_stop_and_commands():
    async def go():
        srv, agent = make()
        cookie = f"{webui.COOKIE}={srv.new_session()}"

        async def slow(text):
            await asyncio.sleep(10)
        agent.run_turn = slow
        await ahandle(srv, "POST", "/api/send", {"text": "lungo"}, cookie=cookie)
        await asyncio.sleep(0)
        st, _, d = await ahandle(srv, "POST", "/api/stop", {}, cookie=cookie)
        assert d["ok"]
        await asyncio.gather(srv.task, return_exceptions=True)
        assert any(e.get("text") == "■ interrotto" for e in srv.hub.events)
        for line in ("/mode strict", "/clear", "/fast"):
            await ahandle(srv, "POST", "/api/send", {"text": line}, cookie=cookie)
            await srv.task
        assert srv.toolbox.mode == "strict" and agent.cleared and agent.task_label == "auto"   # /fast tolto (fix34)
    run(go())


def test_real_socket_roundtrip():
    async def go():
        srv, _ = make()
        port = await srv.start("127.0.0.1", 0)
        task = asyncio.create_task(srv.serve_forever())

        def fetch():
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=5) as r:
                return json.loads(r.read())
        d = await asyncio.to_thread(fetch)
        assert d["ok"]
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    run(go())


def test_setup_writes_unit_and_usb_config():
    calls = []

    def fake_run(cmd, **k):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        usb = d / "usb"
        (usb / "vabs-usb").mkdir(parents=True)
        out: list[str] = []
        ts = {"ok": True, "state": "Running", "dns": "pc.tailx.ts.net", "ips": ["100.1.2.3"], "https": True}
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(d / "cfg"), "USER": "tester"}), \
             mock.patch.object(webui, "ts_info", return_value=ts), \
             mock.patch.object(webui, "_ts", return_value=(0, "")), \
             mock.patch.object(webui, "public_url", return_value="https://pc.tailx.ts.net"), \
             mock.patch.object(webui.shutil, "which", return_value=None):
            rc = webui.setup(PROJECT, d / "data", Path.home(), 8765, usb, out=out.append, run=fake_run)
        assert rc == 0, out
        unit = (d / "cfg" / "systemd" / "user" / "vabs-web.service").read_text()
        assert "--web --web-port 8765 --web-idle 30" in unit and "[Install]" not in unit   # mai all'avvio
        sock = (d / "cfg" / "systemd" / "user" / "vabs-web.socket").read_text()
        assert "ListenStream=127.0.0.1:8765" in sock
        conf = json.loads((usb / "vabs-usb" / "remoto.json").read_text())
        assert conf["url"] == "https://pc.tailx.ts.net" and conf["token"] == webui.ensure_token(d / "data") and conf["presa"]
        assert any("?t=" in o for o in out)
        assert ["systemctl", "--user", "enable", "--now", "vabs-web.socket"] in calls
        assert not any("enable" in c and "vabs-web.service" in c and "--now" in c and "disable" not in c for c in calls)


def test_setup_explains_operator_and_https():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        out: list[str] = []
        ts = {"ok": True, "state": "Running", "dns": "pc.tailx.ts.net", "ips": ["100.1.2.3"], "https": False}
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(d / "cfg")}), \
             mock.patch.object(webui, "ts_info", return_value=ts), \
             mock.patch.object(webui, "_ts", return_value=(1, "Access denied: serve config denied")), \
             mock.patch.object(webui, "public_url", return_value=""):
            rc = webui.setup(PROJECT, d / "data", Path.home(), 8765, None, out=out.append,
                             run=lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="no"))
        text = "\n".join(out)
        assert rc == 1 and "--operator" in text and "HTTPS Certificates" in text and "socket non attivato" in text


def _remoto():
    spec = importlib.util.spec_from_file_location("remoto_t", PROJECT / "portable" / "remoto.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_remoto_stdlib_only_and_wizard():
    src = (PROJECT / "portable" / "remoto.py").read_text()
    for bad in ("import vabs", "from vabs", "import httpx", "import openai", "import rich"):
        assert bad not in src
    m = _remoto()
    with tempfile.TemporaryDirectory() as d:
        m.CONF = Path(d) / "remoto.json"
        srv = m.ThreadingHTTPServer(("127.0.0.1", 0), m.Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{port}"

        def get(p):
            with urllib.request.urlopen(base + p, timeout=5) as r:
                return r.read()

        def post(p, body, xj=True):
            rq = urllib.request.Request(base + p, data=json.dumps(body).encode(), method="POST",
                                        headers={"Content-Type": "application/json", **({"X-Vabs": "1"} if xj else {})})
            try:
                with urllib.request.urlopen(rq, timeout=5) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, {}
        try:
            assert b"Accendi la presa" in get("/")
            assert json.loads(get("/api/config"))["has_token"] is False
            assert post("/api/config", {"url": "https://pc.x.ts.net/", "token": "abc"}, xj=False)[0] == 403
            assert post("/api/config", {"url": "https://pc.x.ts.net/", "token": "abc"})[1]["ok"]
            assert json.loads(get("/api/open"))["url"] == "https://pc.x.ts.net/?t=abc"
            with mock.patch.object(m, "ts_exe", return_value=None):
                d1 = json.loads(get("/api/tailscale"))
            assert d1["installed"] is False and d1["download"].startswith("https://tailscale.com")
        finally:
            srv.shutdown()
            srv.server_close()


def test_remoto_ping_and_up_parsing():
    m = _remoto()
    assert m.ping_pc("")["online"] is False
    assert m.ping_pc("http://127.0.0.1:9", timeout=1)["online"] is False
    m.Up.output = "To authenticate, visit:\n\n\thttps://login.tailscale.com/a/abc123\n"
    assert m.Up.info()["login_url"] == "https://login.tailscale.com/a/abc123"
    m.Up.output = "Access denied: prefs write access denied"
    assert "amministratore" in m.Up.info()["hint"]
    assert "remoto.py" in (PROJECT / "portable" / "build_usb.py").read_text()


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
