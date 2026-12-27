"""fix183: app desktop (ingresso predefinito, modo locale e modo remoto) — niente finestre vere: browser, rete e server simulati.

Esegui: python -m tests.test_fix183
"""
from __future__ import annotations

import http.client
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import salta_su_windows  # noqa: E402
from vabs import desktop, websession  # noqa: E402
from tests import posix_mode   # noqa: E402


@contextmanager
def env(**kw):
    old = {k: os.environ.get(k) for k in kw}
    try:
        for k, v in kw.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        yield
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


@contextmanager
def fake_manifest_server(body=b'{"name":"V.A.B.S Web"}', status=200):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):   # noqa: N802
            self.send_response(status if self.path == "/manifest.json" else 404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    srv = HTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


def test_indirizzi_remoti():
    ok, origin, code = desktop.validate_remote("https://nome-pc.tuarete.ts.net/")
    assert ok and origin == "https://nome-pc.tuarete.ts.net" and code == ""
    ok, origin, code = desktop.validate_remote("nome-pc.tuarete.ts.net")   # senza schema: https
    assert ok and origin == "https://nome-pc.tuarete.ts.net"
    ok, origin, code = desktop.validate_remote("https://pc.x.ts.net:8443/?t=AbCdEf123456_-zz")   # link di /collega
    assert ok and origin == "https://pc.x.ts.net:8443" and code == "AbCdEf123456_-zz"
    for bad in ("", "http://pc.x.ts.net", "https://u:p" + chr(64) + "pc.x.ts.net", "https://192.168.1.5", "https://[::1]", "https://localhost",
                "ftp://pc.x.ts.net", "https://pc.x.ts.net bad", "javascript:alert(1)", "file:///etc/passwd", "https://" + "a" * 400 + ".net"):
        assert not desktop.validate_remote(bad)[0], bad


def test_configurazione_0600_e_validata():
    with tempfile.TemporaryDirectory() as d:
        data = Path(d)
        assert desktop.load_config(data) == {}
        desktop.save_config(data, "local")
        assert desktop.load_config(data) == {"mode": "local"}
        desktop.save_config(data, "remote", "https://pc.x.ts.net")
        assert desktop.load_config(data) == {"mode": "remote", "remote": "https://pc.x.ts.net"}
        assert posix_mode(desktop.config_path(data), 0o600) == 0o600
        desktop.config_path(data).write_text(json.dumps({"mode": "remote", "remote": "http://evil.example"}))   # file manomesso
        assert desktop.load_config(data) == {}
        desktop.config_path(data).write_text("non json")
        assert desktop.load_config(data) == {}
        try:
            desktop.save_config(data, "root")
            assert False
        except ValueError:
            pass


def test_browser_e_argv():
    with tempfile.TemporaryDirectory() as d:
        fake = Path(d) / "chrome"
        fake.write_text("#!/bin/sh\n")
        fake.chmod(0o755)
        with env(VABS_BROWSER=str(fake)):
            assert desktop.find_browser() == str(fake)
        with env(VABS_BROWSER=str(Path(d) / "manca")):
            assert desktop.find_browser() is None   # il percorso forzato non esiste: niente ripiego silenzioso
        prof = Path(d) / "p"
        argv = desktop.browser_argv("/usr/bin/chromium", "http://127.0.0.1:8765/?t=x", prof)
        assert argv[0] == "/usr/bin/chromium" and "--app=http://127.0.0.1:8765/?t=x" in argv and f"--user-data-dir={prof}" in argv
        assert "--no-first-run" in argv and not any(a.startswith("--remote-debugging") for a in argv)
        assert posix_mode(desktop.profile_dir(Path(d)), 0o700) == 0o700
    old = desktop.PLATFORM
    try:
        desktop.PLATFORM = "win32"
        with env(PROGRAMFILES="C:/PF", **{"PROGRAMFILES(X86)": None}, LOCALAPPDATA=None, VABS_BROWSER=None):
            assert all(c.endswith((".exe",)) for c in desktop._candidates()) and any("msedge.exe" in c for c in desktop._candidates())
        desktop.PLATFORM = "darwin"
        assert any("Google Chrome" in c for c in desktop._candidates())
    finally:
        desktop.PLATFORM = old


def test_ingresso_predefinito():
    old_find, old_disp, old_wv = desktop.find_browser, desktop.has_display, desktop.webview_available
    try:
        desktop.webview_available = lambda: False
        desktop.find_browser = lambda: "/usr/bin/chromium"
        desktop.has_display = lambda: True
        with env(VABS_UI=None):
            assert desktop.wanted([]) is True
            assert desktop.wanted(["--mode", "strict"]) is False and desktop.wanted(["-p", "ciao"]) is False   # altro da fare
        for ui in ("tui", "cli", "classica"):
            with env(VABS_UI=ui):
                assert desktop.wanted([]) is False
        desktop.has_display = lambda: False   # SSH / server senza schermo → terminale
        with env(VABS_UI=None):
            assert desktop.wanted([]) is False
        desktop.has_display = lambda: True
        desktop.find_browser = lambda: None   # nessun Chromium e nessun pywebview → resta il terminale
        with env(VABS_UI=None):
            assert desktop.wanted([]) is False
            desktop.webview_available = lambda: True   # fix184: basta pywebview (finestra nativa)
            assert desktop.wanted([]) is True
    finally:
        desktop.find_browser, desktop.has_display, desktop.webview_available = old_find, old_disp, old_wv
    old = desktop.PLATFORM
    try:
        desktop.PLATFORM = "linux"
        with env(DISPLAY=None, WAYLAND_DISPLAY=None):
            assert desktop.has_display() is False
        with env(DISPLAY=":0"):
            assert desktop.has_display() is True
    finally:
        desktop.PLATFORM = old


def test_server_locale_riconosciuto_solo_se_vabs():
    with fake_manifest_server() as port:
        assert desktop.backend_ready(port)
    with fake_manifest_server(body=b'{"name":"altro"}') as port:
        assert not desktop.backend_ready(port)   # una porta occupata da altro non è V.A.B.S
    with fake_manifest_server(status=500) as port:
        assert not desktop.backend_ready(port)
    assert not desktop.backend_ready(1)


def test_codice_di_collegamento_usa_e_getta_non_il_token():
    with tempfile.TemporaryDirectory() as d:
        data = Path(d)
        (data / "web_token").write_text("TOKEN-PRINCIPALE-SEGRETO")
        url = desktop.pair_url(data, 8765)
        assert url.startswith("http://127.0.0.1:8765/?t=") and "TOKEN-PRINCIPALE" not in url
        code = url.split("?t=")[1]
        assert websession.use_pair_code(data, code) is True      # vale una volta (PAIR_USES)…
        for _ in range(10):
            websession.use_pair_code(data, code)
        assert websession.use_pair_code(data, code) is False      # …poi è esaurito
        assert websession.use_pair_code(data, "inventato-inventato-inventato") is False


def test_sessione_spegne_solo_il_server_avviato_da_noi():
    class P:
        def __init__(self):
            self.t = 0

        def poll(self):
            return None if not self.t else 0

        def terminate(self):
            self.t += 1

        def wait(self, n=None):
            return 0
    with tempfile.TemporaryDirectory() as d, fake_manifest_server() as port:
        s = desktop.Session(Path(d), Path(d), Path(d), port)
        assert s.ensure_local() == (True, "") and s.proc is None   # già attivo (es. servizio): non è nostro
        s.stop()
        started = []
        old_start, old_ready, old_use = desktop.start_backend, desktop.wait_ready, desktop.port_in_use
        p = P()
        try:
            desktop.start_backend = lambda *a, **k: started.append(a) or p
            desktop.wait_ready = lambda *a, **k: True
            desktop.port_in_use = lambda port: False
            s2 = desktop.Session(Path(d), Path(d), Path(d), 59999)   # porta libera: lo avviamo noi
            assert s2.ensure_local() == (True, "") and s2.proc is p and started
            s2.stop()
            assert p.t == 1 and s2.proc is None
            desktop.wait_ready = lambda *a, **k: False
            s3 = desktop.Session(Path(d), Path(d), Path(d), 59998)
            ok, why = s3.ensure_local()
            assert not ok and "desktop-backend.log" in why
        finally:
            desktop.start_backend, desktop.wait_ready, desktop.port_in_use = old_start, old_ready, old_use


def test_finestra_di_scelta():
    """fix184: il selettore esiste SOLO per l'app su un altro PC: nessuna voce «questo PC», solo l'indirizzo remoto."""
    with tempfile.TemporaryDirectory() as d:
        ch = desktop.Chooser(Path(d), "it")
        ch.start()
        try:
            def req(method, path, body=None, host=None, origin=None):
                c = http.client.HTTPConnection("127.0.0.1", ch.port, timeout=5)
                h = {"Host": host or f"127.0.0.1:{ch.port}", **({"Origin": origin} if origin else {}), "Content-Type": "application/json"}
                c.request(method, path, json.dumps(body) if body is not None else None, h)
                r = c.getresponse()
                return r.status, r.read().decode()
            assert req("GET", "/sbagliato")[0] == 404 and req("GET", "/")[0] == 404           # percorso segreto
            st, page = req("GET", "/" + ch.token)
            assert st == 200 and "Indirizzo del PC" in page and ch.token in page
            assert "Usa questo PC" not in page and 'value="local"' not in page                  # niente «questo PC» nel client
            assert req("GET", "/" + ch.token, host="evil.example")[0] == 404                   # anti DNS rebinding
            assert req("POST", f"/{ch.token}/save", {"address": "pc.x.ts.net"}, origin="https://evil.example")[0] == 404
            assert req("POST", f"/{ch.token}/save", {})[0] == 400                               # indirizzo vuoto
            st, body = req("POST", f"/{ch.token}/save", {"address": "http://pc.x.ts.net"})
            assert st == 400 and "https" in json.loads(body)["error"] and desktop.load_config(Path(d)) == {}
            assert desktop.load_config(Path(d)) == {} and not ch.done.is_set()
        finally:
            ch.close()


def test_finestra_di_scelta_remoto():
    with tempfile.TemporaryDirectory() as d:
        ch = desktop.Chooser(Path(d), "en")
        old = desktop.check_remote_reachable
        try:
            desktop.check_remote_reachable = lambda o: "il PC non risponde"
            assert ch.save({"address": "pc.x.ts.net"}) == {"error": "il PC non risponde"}
            assert desktop.load_config(Path(d)) == {}                                           # non si salva un PC che non risponde
            desktop.check_remote_reachable = lambda o: None
            res = ch.save({"address": "https://pc.x.ts.net/?t=AbCdEf123456_-zz"})
            assert res == {"url": "https://pc.x.ts.net/?t=AbCdEf123456_-zz"}
            assert desktop.load_config(Path(d)) == {"mode": "remote", "remote": "https://pc.x.ts.net"}   # il codice NON si salva
            assert "AbCdEf" not in desktop.config_path(Path(d)).read_text() and ch.done.is_set()
        finally:
            desktop.check_remote_reachable = old
        ch.httpd.server_close()


def test_cli_host_sempre_locale_client_con_scelta():
    """Host: SEMPRE questo PC, mai il selettore. Client (altro PC o --app-client): indirizzo remoto salvato o finestra di scelta."""
    windows = []
    names = ("engine", "find_browser", "_run_chromium", "bring_up", "check_remote_reachable", "is_host", "Starter")
    old = {n: getattr(desktop, n) for n in names}
    old_start, old_close = desktop.Chooser.start, desktop.Chooser.close
    try:
        desktop.engine = lambda: "chromium"
        desktop.find_browser = lambda: "/usr/bin/chromium"
        desktop._run_chromium = lambda browser, url, data, wait=True, holder=None: windows.append((browser, url)) or 0
        class FakeStarter:   # fix184: la finestra si apre sulla schermata di avvio, che poi porta all'app locale
            worker = type("W", (), {"join": lambda s, t=None: None, "is_alive": lambda s: False})(); state = {"phase": "open"}
            def __init__(self, sess, lang, on_quit=None): self.port = sess.port
            def start(self): pass
            def close(self): pass
            def url(self): return f"http://127.0.0.1:{self.port}/?t=abc123"
        desktop.Starter = FakeStarter
        desktop.bring_up = lambda sess, lang, report, idle_min=0: (True, f"http://127.0.0.1:{sess.port}/?t=abc123")
        desktop.Chooser.start = lambda self: None
        with tempfile.TemporaryDirectory() as d, env(VABS_DESKTOP_PORT="8765"):
            data = Path(d)
            out = []
            # HOST senza scelte salvate → app locale, nessuna finestra di scelta
            desktop.is_host = lambda root, dt: True
            assert desktop.cli(ROOT, data, data, out=out.append) == 0
            assert windows[-1][1] == "http://127.0.0.1:8765/?t=abc123" and windows[-1][0] == "/usr/bin/chromium"
            assert not desktop.config_path(data).exists()
            # HOST con un vecchio «local» salvato (fix183) → sempre locale
            desktop.save_config(data, "local")
            desktop.cli(ROOT, data, data, out=out.append)
            assert windows[-1][1].startswith("http://127.0.0.1:8765/?t=")
            # CLIENT esplicito su un host (--app-client): senza indirizzo salvato → finestra di scelta
            # (la sua porta è casuale: confronto esatto, perché «8765» sta anche in 38765 e la prova cadeva una volta ogni tanto)
            n = len(windows)
            desktop.cli(ROOT, data, data, client=True, out=out.append)
            assert len(windows) == n + 1 and windows[-1][1].split("/")[2] != "127.0.0.1:8765" and len(windows[-1][1].rsplit("/", 1)[1]) >= 16
            # CLIENT con indirizzo salvato e raggiungibile → direttamente quell'indirizzo
            desktop.save_config(data, "remote", "https://pc.x.ts.net")
            desktop.check_remote_reachable = lambda o: None
            desktop.cli(ROOT, data, data, out=out.append)   # anche senza --app-client: l'indirizzo salvato vince sull'host
            assert windows[-1][1] == "https://pc.x.ts.net/"
            # remoto che non risponde → torna alla scelta, con il motivo
            desktop.check_remote_reachable = lambda o: "il PC non risponde"
            n = len(windows)
            desktop.cli(ROOT, data, data, out=out.append)
            assert len(windows) == n + 1 and windows[-1][1].split("/")[2] != "127.0.0.1:8765"
            # --app-cambia su un HOST: cancella il collegamento a un altro PC e torna a questo PC
            desktop.cli(ROOT, data, data, change=True, out=out.append)
            assert windows[-1][1].startswith("http://127.0.0.1:8765/?t=") and not desktop.config_path(data).exists()
            # PC SENZA V.A.B.S (non è host): scelta dell'indirizzo; --app-cambia la ripropone anche con un indirizzo salvato
            desktop.is_host = lambda root, dt: False
            desktop.save_config(data, "remote", "https://pc.x.ts.net")
            desktop.check_remote_reachable = lambda o: None
            desktop.cli(ROOT, data, data, out=out.append)
            assert windows[-1][1] == "https://pc.x.ts.net/"
            n = len(windows)
            desktop.cli(ROOT, data, data, change=True, out=out.append)
            assert len(windows) == n + 1 and "?t=" not in windows[-1][1] and "pc.x.ts.net" not in windows[-1][1]
    finally:
        for n, v in old.items():
            setattr(desktop, n, v)
        desktop.Chooser.start, desktop.Chooser.close = old_start, old_close


@salta_su_windows("permessi e percorsi del Mac")
def test_lanciatori_mac_e_windows():
    old_plat, old_run = desktop.PLATFORM, subprocess.run
    calls = []
    try:
        with tempfile.TemporaryDirectory() as d:
            home = Path(d) / "home"
            home.mkdir()
            desktop.PLATFORM = "darwin"
            msg = desktop.install_launcher(Path("/opt/vabs dir"), Path(d), home=home)
            app = home / "Applications/V.A.B.S.app"
            exe = app / "Contents/MacOS/vabs"
            assert "Gatekeeper" in msg[0] and (app / "Contents/Info.plist").is_file()
            txt = exe.read_text()
            assert "--app" in txt and "'/opt/vabs dir/main.py'" in txt and os.access(exe, os.X_OK)   # percorsi con spazi tra apici
            assert "it.vabs.desktop" in (app / "Contents/Info.plist").read_text()
            desktop.PLATFORM = "win32"

            def fake_run(argv, **kw):
                calls.append((argv, kw.get("env", {})))
                return subprocess.CompletedProcess(argv, 0, "", "")
            subprocess.run = fake_run
            with env(APPDATA=str(Path(d) / "appdata")):
                msg = desktop.install_launcher(Path("C:/Programmi/vabs"), Path(d), home=home)
            argv, e = calls[-1]
            assert msg[0].startswith("✓") and "V.A.B.S.lnk" in e["VABS_LNK"] and e["VABS_ARGS"].endswith("--app")
            assert "$env:VABS_LNK" in " ".join(argv) and "Programmi" not in " ".join(argv) and "appdata" not in " ".join(argv)   # i percorsi passano da variabili, non nello script
    finally:
        desktop.PLATFORM, subprocess.run = old_plat, old_run


@salta_su_windows("lanciatore Linux")
def test_installer_e_lanciatore_linux():
    sh = (ROOT / "setup_desktop.sh").read_text()
    assert "--app" in sh and "Cambia PC" in sh and "--app-cambia" in sh and "--terminal" in sh
    assert "setup_desktop.sh" in (ROOT / "setup.sh").read_text() and "--app-installa" in (ROOT / "setup.sh").read_text()
    assert "--app-installa" in (ROOT / "install.ps1").read_text()
    assert "V.A.B.S.app" in (ROOT / "uninstall.sh").read_text() and "V.A.B.S.lnk" in (ROOT / "uninstall.ps1").read_text()
    r = subprocess.run(["bash", "-n", str(ROOT / "setup_desktop.sh")], capture_output=True)
    assert r.returncode == 0
    m = (ROOT / "main.py").read_text()
    assert '"--app"' in m and '"--classica"' in m and "desktop_default(sys.argv[1:])" in m


def test_nessun_endpoint_nuovo_sul_server_web():
    # l'app usa il server web com'è (stesse regole dei telefoni): nessuna riga nuova in webui.py per l'app desktop
    assert "desktop" not in (ROOT / "vabs" / "webui.py").read_text().lower().replace("desktop,", "")


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix183: {ok}/{len(ts)} OK")
