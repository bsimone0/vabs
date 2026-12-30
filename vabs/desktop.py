"""vabs/desktop.py —/184: l'APP DESKTOP di V.A.B.S (Linux, macOS, Windows), ingresso predefinito dopo l'installazione.

È un guscio attorno alla stessa web app del telefono (come l'app Android), in una finestra senza schede né barra dell'indirizzo.
Motore (engine): di serie il browser Chromium già installato (Chrome, Chromium, Edge, Brave) in «modalità app» con un profilo SUO e
isolato — ha il riconoscimento vocale del browser e su Windows Edge c'è sempre; ripiego: finestra nativa pywebview (WebKitGTK /
WKWebView / WebView2, SENZA voce del browser su Linux); ultimo ripiego: il browser predefinito. VABS_APP_ENGINE=chromium|webview|browser
ne forza uno. Due ruoli, senza scelte inutili:
  · PC CHE OSPITA V.A.B.S (host): l'app apre SEMPRE questo PC. All'avvio fa i controlli d'integrità e la diagnostica (come la riga di
    comando, vedi desktop_start.py), li mostra, avvia il servizio su 127.0.0.1 e entra. Nessun selettore, nessun indirizzo.
  · ALTRO PC (client, `--app-client`): si collega al V.A.B.S di un altro PC (https, di solito Tailscale) con l'indirizzo o il link di /collega.
Il dispositivo è del canale «pc» (user-agent «VabsDesktop»): nel pannello dispositivi è la terza categoria, con un principale per canale.

Sicurezza: il server resta su 127.0.0.1 (invarianti); l'ingresso locale usa un codice di collegamento USA-E-GETTA di 5 minuti
(websession.new_pair_code), mai il token principale nell'URL; il dispositivo si registra come tutti gli altri. Fiducia: chi lancia
l'app è lo stesso utente del sistema che può già leggere data/web_token (stessa fiducia, nessun endpoint admin nuovo). Il client accetta solo
https. La finestra di scelta dell'indirizzo è un mini server su 127.0.0.1 con percorso segreto, un solo uso, controllo di Host/Origin.
Il permesso al microfono è dato SOLO all'origine di V.A.B.S. Mac e Windows: scritti dalla documentazione, NON ancora provati su macchine vere.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

PLATFORM = sys.platform          # i test lo sostituiscono
DEFAULT_PORT = 8765
CONFIG = "desktop.json"
PAIR_TTL = 300                   # secondi: il codice serve solo per aprire la finestra
READY_WAIT = 45.0
START_WAIT = 240.0   # il servizio lo ha acceso l'app ed è vivo: su un PC occupato si aspetta (se muore si smette subito)
MODES = ("local", "remote")   # «local» = vecchio valore di sull'host è implicito
ENV_PORT = "VABS_DESKTOP_PORT"


# ---------------------------------------------------------------------- scelta dell'ingresso
def has_display() -> bool:
    if PLATFORM.startswith("linux"):
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return not (os.environ.get("SSH_CONNECTION") and not os.environ.get("DISPLAY"))


def wanted(argv: list[str], env: dict[str, str] | None = None) -> bool:
    """True se `vabs` senza argomenti deve aprire l'app: schermo disponibile, un browser adatto e nessuna richiesta di altro."""
    env = os.environ if env is None else env
    if argv or env.get("VABS_UI", "").strip().lower() in ("tui", "cli", "classic", "classica", "terminal"):
        return False
    return has_display() and (webview_available() or find_browser() is not None)


def webview_available() -> bool:
    """pywebview installato (la finestra nativa può comunque non partire: allora si ripiega)."""
    if os.environ.get("VABS_APP_ENGINE", "").strip().lower() in ("chromium", "browser"):
        return False
    return _webview_installed()


def _webview_installed() -> bool:
    import importlib.util
    return importlib.util.find_spec("webview") is not None


def is_host(root: Path, data: Path) -> bool:
    """True se QUESTO PC ospita V.A.B.S (c'è il token web o il file .env con le chiavi): l'app apre sempre questo PC."""
    return (Path(data) / "web_token").is_file() or (Path(root) / ".env").is_file()


UA_TOKEN = "VabsDesktop/1"


def desktop_ua() -> str:
    """User-agent completo con «VabsDesktop»: devices.channel lo riconosce come canale «pc»; il nome del dispositivo resta quello del sistema."""
    if PLATFORM == "darwin":
        plat = "Macintosh; Intel Mac OS X 10_15_7"
    elif PLATFORM.startswith("win"):
        plat = "Windows NT 10.0; Win64; x64"
    else:
        plat = "X11; Linux x86_64"
    return f"Mozilla/5.0 ({plat}) AppleWebKit/605.1.15 (KHTML, like Gecko) {UA_TOKEN} Safari/605.1.15"


# ---------------------------------------------------------------------- configurazione
def config_path(data: Path) -> Path:
    return Path(data) / CONFIG


def profile_dir(data: Path) -> Path:
    d = Path(data) / "desktop-profile"
    d.mkdir(parents=True, exist_ok=True)
    try:
        d.chmod(0o700)
    except OSError:
        pass
    return d


def load_config(data: Path) -> dict[str, Any]:
    try:
        c = json.loads(config_path(data).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(c, dict) or c.get("mode") not in MODES:
        return {}
    if c["mode"] == "remote" and not validate_remote(str(c.get("remote", "")))[0]:
        return {}
    return c


def save_config(data: Path, mode: str, remote: str = "") -> None:
    if mode not in MODES:
        raise ValueError("modo sconosciuto")
    p = config_path(data)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"mode": mode, **({"remote": remote} if mode == "remote" else {})}, f)
    os.replace(tmp, p)


def validate_remote(address: str) -> tuple[bool, str, str]:
    """(ok, origine o motivo, codice di collegamento eventuale). Solo https, nessuna credenziale, nessun IP numerico."""
    a = str(address or "").strip()
    if not a or len(a) > 300 or re.search(r"[\x00-\x20\x7f]", a):
        return False, "indirizzo vuoto o non valido", ""
    if "://" not in a:
        a = "https://" + a
    try:
        u = urlsplit(a)
        port = u.port
    except ValueError:
        return False, "indirizzo non valido", ""
    if u.scheme != "https":
        return False, "serve un indirizzo https (di solito https://nome-pc.tuarete.ts.net)", ""
    if u.username or u.password or not u.hostname:
        return False, "indirizzo non valido (niente nome utente o password)", ""
    host = u.hostname.lower()
    if re.fullmatch(r"[0-9.]+|[0-9a-f:]+", host) or "." not in host:
        return False, "usa il nome del PC (es. nome-pc.tuarete.ts.net), non un indirizzo numerico", ""
    code = ""
    m = re.search(r"(?:^|&)t=([A-Za-z0-9_\-]{8,80})(?:&|$)", u.query)
    if m:
        code = m.group(1)
    return True, f"https://{host}" + (f":{port}" if port and port != 443 else ""), code


# ---------------------------------------------------------------------- browser
def _candidates() -> list[str]:
    if PLATFORM == "darwin":
        base = "/Applications"
        return [f"{base}/Google Chrome.app/Contents/MacOS/Google Chrome", f"{base}/Chromium.app/Contents/MacOS/Chromium",
                f"{base}/Microsoft Edge.app/Contents/MacOS/Microsoft Edge", f"{base}/Brave Browser.app/Contents/MacOS/Brave Browser"]
    if PLATFORM.startswith("win"):
        out = []
        for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            root = os.environ.get(var)
            if root:
                out += [str(Path(root) / "Google/Chrome/Application/chrome.exe"), str(Path(root) / "Microsoft/Edge/Application/msedge.exe"),
                        str(Path(root) / "BraveSoftware/Brave-Browser/Application/brave.exe")]
        return out
    return ["google-chrome-stable", "google-chrome", "chromium", "chromium-browser", "microsoft-edge-stable", "microsoft-edge",
            "brave-browser"]


def find_browser() -> str | None:
    """Percorso di un browser Chromium. VABS_BROWSER (percorso di un eseguibile) ha la precedenza."""
    forced = os.environ.get("VABS_BROWSER", "").strip()
    if forced:
        p = Path(forced).expanduser()
        return str(p) if p.is_file() and os.access(p, os.X_OK) else None
    for c in _candidates():
        if os.path.isabs(c):
            if Path(c).is_file():
                return c
        elif found := shutil.which(c):
            return found
    return None


def browser_argv(browser: str, url: str, profile: Path, ua: str = "") -> list[str]:
    argv = [browser, f"--app={url}", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
            "--window-size=1100,820", "--disable-features=Translate"]
    if ua:
        argv.append(f"--user-agent={ua}")
    if PLATFORM.startswith("linux"):
        argv.append("--class=vabs")
    return argv


# ---------------------------------------------------------------------- server locale
def _get(host: str, port: int, path: str, https: bool = False, timeout: float = 3.0) -> tuple[int, bytes]:
    conn = (http.client.HTTPSConnection if https else http.client.HTTPConnection)(host, port, timeout=timeout)
    try:
        conn.request("GET", path, headers={"User-Agent": "vabs-desktop"})
        r = conn.getresponse()
        return r.status, r.read(4096)
    finally:
        conn.close()


def backend_ready(port: int, timeout: float = 3.0) -> bool:
    """C'è un server V.A.B.S su 127.0.0.1:porta? (manifest della web app, pubblico)"""
    try:
        status, body = _get("127.0.0.1", port, "/manifest.json", timeout=timeout)
    except (OSError, http.client.HTTPException):
        return False
    return status == 200 and b"V.A.B.S" in body


def other_server(port: int) -> bool:
    """Sulla porta RISPONDE qualcosa che non è V.A.B.S? Chi accetta e tace può essere V.A.B.S che si sveglia (systemd tiene la porta)."""
    try:
        status, body = _get("127.0.0.1", port, "/manifest.json", timeout=2.0)
    except (OSError, http.client.HTTPException):
        return False
    return not (status == 200 and b"V.A.B.S" in body)


def port_in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_backend(root: Path, port: int, workdir: Path, idle_min: float = 0) -> subprocess.Popen[bytes]:
    logs = Path(root) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    argv = [sys.executable, str(Path(root) / "main.py"), "--web", "--web-port", str(port), "--dir", str(workdir)]
    if idle_min:
        argv += ["--web-idle", str(idle_min)]
    kw: dict[str, Any] = {}
    if PLATFORM.startswith("win"):
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        kw["start_new_session"] = True
    with open(logs / "desktop-backend.log", "ab") as log:   # il figlio ne ha già la sua copia: qui lo chiudiamo (niente fd che si accumulano a ogni riavvio)
        return subprocess.Popen(argv, cwd=str(root), stdin=subprocess.DEVNULL, stdout=log, stderr=log, **kw)


def wait_ready(port: int, proc: subprocess.Popen[bytes] | None, timeout: float = READY_WAIT) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if backend_ready(port, timeout=2.0):
            return True
        if proc is not None and proc.poll() is not None:
            return False
        time.sleep(0.4)
    return False


def pair_url(data: Path, port: int) -> str:
    from . import websession
    return f"http://127.0.0.1:{port}/?t={websession.new_pair_code(Path(data), PAIR_TTL)}"


class Session:
    """Stato condiviso tra avvio e finestra di scelta: il server avviato da noi (e solo quello) si spegne alla chiusura."""

    def __init__(self, root: Path, data: Path, workdir: Path, port: int) -> None:
        self.root, self.data, self.workdir, self.port = Path(root), Path(data), Path(workdir), port
        self.proc: subprocess.Popen[bytes] | None = None
        self.lock = threading.Lock()
        self.ask: Any = None   # chi sa chiedere la prima password (le finestre con la schermata d'avvio); None = la chiede il terminale
        self.stopped = False   # chiusura richiesta: nessun avvio (nuovo o in corso) deve sopravvivere

    def ensure_local(self, idle_min: float = 0) -> tuple[bool, str]:
        with self.lock:
            if self.stopped:
                return False, "chiuso"
            if backend_ready(self.port):
                return True, ""
            if port_in_use(self.port) and self.proc is None:
                busy = f"la porta {self.port} è occupata da un altro programma (cambia con {ENV_PORT}=PORTA)"
                if other_server(self.port):
                    return False, busy
                if wait_ready(self.port, None):   # servizio systemd «dormiente»: si sveglia alla prima richiesta, a PC carico anche in 25 s
                    return True, ""
                if other_server(self.port):
                    return False, busy
                return False, (f"V.A.B.S non risponde ancora: se il PC è carico si sta avviando, premi «Riprova» tra poco. Se resta così, "
                               f"la porta {self.port} la usa un altro programma (cambia con {ENV_PORT}=PORTA)")
            if self.proc is not None and self.proc.poll() is None:   # «Riprova» dopo un timeout: stesso processo, mai un secondo sulla stessa porta
                if wait_ready(self.port, self.proc, START_WAIT):
                    return True, ""
                return False, "il server di V.A.B.S è avviato ma non risponde: vedi logs/desktop-backend.log"
            self.proc = start_backend(self.root, self.port, self.workdir, idle_min)
            if wait_ready(self.port, self.proc, START_WAIT):
                if self.stopped:   # la finestra è stata chiusa mentre il servizio partiva: lo spegniamo noi (l'abbiamo avviato noi)
                    self.stop()
                    return False, "chiuso"
                return True, ""
            return False, "il server di V.A.B.S non è partito: vedi logs/desktop-backend.log"

    def stop(self) -> None:
        self.stopped = True
        p, self.proc = self.proc, None
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(8)
            except subprocess.TimeoutExpired:
                p.kill()


# ---------------------------------------------------------------------- finestra di scelta (SOLO per l'app su un altro PC)
_TXT = {
    "it": {"title": "V.A.B.S — collega questo PC", "remote": "Indirizzo del PC con V.A.B.S",
           "remote_d": "Su quel PC scrivi /collega nella chat di V.A.B.S: incolla qui il link (o solo il nome https, es. nome-pc.tuarete.ts.net).",
           "go": "Collega", "wait": "Un momento…", "addr": "https://nome-pc.tuarete.ts.net/?t=…"},
    "en": {"title": "V.A.B.S — connect this PC", "remote": "Address of the PC running V.A.B.S",
           "remote_d": "On that PC type /collega in the V.A.B.S chat: paste the link here (or just the https name, e.g. my-pc.mynet.ts.net).",
           "go": "Connect", "wait": "One moment…", "addr": "https://my-pc.mynet.ts.net/?t=…"}}

_PAGE = """<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0a101c;color:#e8eefc;font:16px system-ui,sans-serif}}
main{{width:min(520px,92vw)}} h1{{font-size:22px;margin:0 0 18px}} label{{display:block;border:1px solid #2a3a5c;border-radius:14px;padding:14px 16px;margin:10px 0}}
label small{{display:block;color:#9fb0d6;margin-top:4px}} input[type=text]{{width:100%;box-sizing:border-box;margin-top:10px;padding:10px;border-radius:10px;border:1px solid #2a3a5c;background:#0e1730;color:inherit}}
button{{margin-top:14px;padding:12px 22px;border:0;border-radius:12px;background:linear-gradient(135deg,#4f8cff,#7a5cff);color:#fff;font-size:16px;cursor:pointer}}
#err{{color:#ff8a8a;margin-top:12px;min-height:1.2em}}</style><main><h1>{title}</h1>
<label><b>{remote}</b><small>{remote_d}</small>
<input type="text" id="a" placeholder="{addr}" autocomplete="off" spellcheck="false"></label>
<button id="go">{go}</button><div id="err">{err}</div></main><script>
const T="{tok}";const $=s=>document.querySelector(s);
$("#go").onclick=async()=>{{$("#err").textContent="{wait}";
 try{{const r=await fetch("/"+T+"/save",{{method:"POST",headers:{{"Content-Type":"application/json"}},body:JSON.stringify({{address:$("#a").value}})}});
 const j=await r.json();if(j.url){{location.href=j.url}}else{{$("#err").textContent=j.error||"?"}}}}catch(e){{$("#err").textContent=String(e)}}}};
$("#a").addEventListener("keydown",e=>{{if(e.key==="Enter")$("#go").click()}});
</script></html>"""


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def check_remote_reachable(origin: str) -> str | None:
    """None = risponde come un V.A.B.S; altrimenti il motivo."""
    u = urlsplit(origin)
    try:
        status, body = _get(u.hostname or "", u.port or 443, "/manifest.json", https=True, timeout=10.0)
    except (OSError, http.client.HTTPException) as e:
        return f"il PC non risponde (acceso? Tailscale attivo?): {type(e).__name__}"
    if status != 200 or b"V.A.B.S" not in body:
        return "l'indirizzo risponde, ma non è un V.A.B.S"
    return None


class Chooser:
    """Mini server su 127.0.0.1, percorso segreto, UN solo salvataggio riuscito; poi si chiude. Solo indirizzo remoto (client)."""

    def __init__(self, data: Path, lang: str = "it", error: str = "") -> None:
        self.data, self.lang, self.error = Path(data), "en" if lang == "en" else "it", error
        self.token = secrets.token_urlsafe(16)
        self.done = threading.Event()
        owner = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def _host_ok(self) -> bool:
                return _local_request_ok(self.headers, owner.port)

            def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype + "; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:   # noqa: N802
                if not self._host_ok() or self.path.rstrip("/") != "/" + owner.token:
                    return self._send(404, b"{}")
                t = _TXT[owner.lang]
                self._send(200, _PAGE.format(lang=owner.lang, tok=owner.token, err=_esc(owner.error), **{k: _esc(v) for k, v in t.items()}).encode(), "text/html")

            def do_POST(self) -> None:   # noqa: N802
                if not self._host_ok() or self.path != f"/{owner.token}/save" or owner.done.is_set():
                    return self._send(404, b"{}")
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    req = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b'{"error":"richiesta non valida"}')
                res = owner.save(req if isinstance(req, dict) else {})
                self._send(200 if "url" in res else 400, json.dumps(res).encode())

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/{self.token}"

    def start(self) -> None:
        self.thread.start()

    def close(self) -> None:
        if self.thread.is_alive():
            self.httpd.shutdown()
        self.httpd.server_close()

    def save(self, req: dict[str, Any]) -> dict[str, str]:
        ok, origin, code = validate_remote(str(req.get("address", "")))
        if not ok:
            return {"error": origin}
        if why := check_remote_reachable(origin):
            return {"error": why}
        save_config(self.data, "remote", origin)
        self.done.set()
        return {"url": origin + (f"/?t={code}" if code else "/")}


def _local_request_ok(headers: Any, port: int | None = None) -> bool:
    """Host e Origin devono essere il nostro 127.0.0.1/localhost (anti DNS rebinding e pagine di altri siti): nome, porta attesa,
    nessuna credenziale; Origin (se c'è) solo http. Valori malformati = rifiutati."""
    loop = ("127.0.0.1", "localhost")
    try:
        host = urlsplit("//" + (headers.get("Host") or ""))
        if host.hostname not in loop or host.username or host.password or (port is not None and host.port != port):
            return False
        o = headers.get("Origin")
        if o is None:
            return True
        org = urlsplit(o)
        return org.scheme == "http" and org.hostname in loop and not (org.username or org.password) and (port is None or org.port == port)
    except ValueError:
        return False


class Starter:
    """Schermata di avvio per la finestra Chromium: mini server su 127.0.0.1 (percorso segreto) che mostra i controlli e la diagnostica,
    avvia il servizio e poi porta la finestra nell'app. Come la finestra nativa, ma per il browser: Riprova / Chiudi via HTTP.
    L'indirizzo con il codice di collegamento esce UNA volta sola, quando tutto è pronto."""

    def __init__(self, sess: Session, lang: str, on_quit: Any = None) -> None:
        from . import desktop_start as ds
        self.sess, self.lang, self.on_quit = sess, "en" if lang == "en" else "it", on_quit
        t = ds.texts(self.lang)
        self.token = secrets.token_urlsafe(16)
        self.state: dict[str, Any] = {"phase": "check", "title": t["title"], "msg": t["check"], "lines": [], "note": "", "retry": False}
        self.lock = threading.Lock()
        self.retry_ev, self.quit_ev = threading.Event(), threading.Event()
        self.ask = sess.ask = ds.Ask()
        owner = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype + "; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:   # noqa: N802
                if not _local_request_ok(self.headers, owner.port):
                    return self._send(404, b"{}")
                if self.path.rstrip("/") == "/" + owner.token:
                    from . import desktop_start as ds2
                    return self._send(200, ds2.splash_html(owner.lang, "", owner.token).encode(), "text/html")
                if self.path == f"/{owner.token}/state":
                    return self._send(200, json.dumps(owner.take_state()).encode())
                self._send(404, b"{}")

            def do_POST(self) -> None:   # noqa: N802
                if not _local_request_ok(self.headers, owner.port):
                    return self._send(404, b"{}")
                if self.path == f"/{owner.token}/retry":
                    owner.retry_ev.set()
                    return self._send(200, b"{}")
                if self.path == f"/{owner.token}/password":
                    try:
                        owner.ask.put(json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 4096))))
                    except ValueError:
                        pass
                    return self._send(200, b"{}")
                if self.path == f"/{owner.token}/quit":
                    owner.quit_ev.set()
                    owner.retry_ev.set()
                    owner.ask.close()
                    if owner.on_quit:
                        owner.on_quit()
                    return self._send(200, b"{}")
                self._send(404, b"{}")

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.worker = threading.Thread(target=self._work, daemon=True)

    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/{self.token}"

    def report(self, st: dict[str, Any]) -> None:
        with self.lock:
            self.state = dict(st)

    def take_state(self) -> dict[str, Any]:
        """Stato per la schermata; l'indirizzo d'ingresso (con il codice) si consegna una volta sola."""
        with self.lock:
            st = dict(self.state)
            if "url" in self.state:
                self.state.pop("url")
                self.state["msg"] = st.get("msg", "")
            return st

    def _work(self) -> None:
        while not self.quit_ev.is_set():
            self.retry_ev.clear()   # PRIMA del tentativo: un «Riprova» premuto appena compare l'errore (prima dell'attesa) non va perso
            ok, res = bring_up(self.sess, self.lang, self.report)
            if ok:
                if os.environ.pop("VABS_WAKE", "") == "1":
                    res += "#ascolta"   # aperta dalla parola di sveglia: la pagina entra in PARLA e ascolta (il frammento sopravvive al reindirizzamento)
                with self.lock:
                    self.state = {**self.state, "phase": "open", "url": res}
                return
            self.retry_ev.wait()

    def start(self) -> None:
        self.thread.start()
        self.worker.start()

    def close(self) -> None:
        """Chiude la schermata e il lavoro di avvio: sess.stop() segna la sessione come chiusa, così un avvio ancora in corso
        non lascia il servizio acceso; poi si aspetta il worker (breve: ha finito o si ferma da solo alla prossima verifica)."""
        self.quit_ev.set()
        self.retry_ev.set()
        self.ask.close()
        self.sess.stopped = True
        if self.thread.is_alive():
            self.httpd.shutdown()
        self.httpd.server_close()
        if self.worker.is_alive():
            self.worker.join(STARTER_CLOSE_WAIT)


# ---------------------------------------------------------------------- finestra: pywebview → Chromium (modalità app) → browser
def engine() -> str:
    """Motore della finestra. Di serie la finestra NATIVA pywebview (un'app vera, come quella del telefono: voce di V.A.B.S tramite il ponte
    locale se il motore non ha la sua); se non è installata, Chrome/Chromium/Edge/Brave in modalità app; poi il browser predefinito."""
    forced = os.environ.get("VABS_APP_ENGINE", "").strip().lower()
    if forced == "browser":
        return "browser"
    if forced == "chromium":
        return "chromium" if find_browser() else ("webview" if _webview_installed() else "browser")
    if _webview_installed():
        return "webview"
    return "chromium" if find_browser() else "browser"


def _log_app(root: Path, text: str) -> None:
    try:
        d = Path(root) / "logs"
        d.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass
        f_ = d / "desktop-app.log"
        try:
            if f_.stat().st_size > 512_000:   # rotazione: una sola copia vecchia
                os.replace(f_, d / "desktop-app.log.1")
        except OSError:
            pass
        fd = os.open(f_, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text[:500] + "\n")
    except OSError:
        pass


def same_origin(uri: str, origin: str) -> bool:
    """Stessa origine ESATTA (schema, nome host, porta; niente credenziali): `startswith` accetterebbe https://vabs.x.attacker.com."""
    try:
        a, b = urlsplit(uri or ""), urlsplit(origin or "")
        if not a.scheme or a.scheme != b.scheme or a.username or a.password:
            return False
        default = {"http": 80, "https": 443}.get(a.scheme)
        pa = a.port if a.port is not None else default   # la porta 0 NON è «quella predefinita»
        pb = b.port if b.port is not None else default
        return a.hostname is not None and a.hostname == b.hostname and pa == pb
    except ValueError:
        return False


def _native_view(win: Any, wait: float = 20.0) -> Any:
    """La WebKitWebView di GTK, appena la finestra esiste (None se non è GTK o non compare)."""
    try:
        win.events.shown.wait(wait)
    except Exception:  # noqa: BLE001
        pass
    end = time.monotonic() + 10
    while time.monotonic() < end:
        try:
            from webview.platforms.gtk import BrowserView
            bv = BrowserView.instances.get(win.uid)
        except Exception:  # noqa: BLE001
            bv = None
        view = getattr(bv, "webview", None)
        if view is not None:
            return view
        time.sleep(0.2)
    return None


def _allow_microphone(win: Any, allowed: Any, root: Path) -> None:
    """WebKitGTK nega di serie il microfono: lo concede SOLO all'origine di V.A.B.S e SOLO per l'audio (mai la fotocamera)."""
    if not PLATFORM.startswith("linux"):
        return
    try:
        import gi
        gi.require_version("WebKit2", "4.1")
        from gi.repository import GLib, WebKit2
        view = _native_view(win)
        if view is None:
            _log_app(root, "microfono non abilitato: finestra GTK non trovata")
            return

        def on_perm(v: Any, req: Any) -> bool:
            uri = v.get_uri() or ""
            if isinstance(req, WebKit2.UserMediaPermissionRequest) and allowed(uri) \
                    and WebKit2.user_media_permission_is_for_audio_device(req) and not WebKit2.user_media_permission_is_for_video_device(req):
                req.allow()
            else:
                req.deny()
            return True

        def hook() -> bool:
            view.connect("permission-request", on_perm)
            view.get_settings().set_enable_media_stream(True)
            return False

        GLib.idle_add(hook)
    except Exception as e:  # noqa: BLE001 — niente microfono non deve impedire di usare l'app
        _log_app(root, f"microfono non abilitato: {type(e).__name__}: {e}")


# Voce nella finestra nativa senza riconoscimento del browser (WebKitGTK): stesso ponte dell'app Android (window.VabsNative.listen/stop
# → window.vabsNative.onresult/onerror/onend), ma il riconoscimento è quello LOCALE di V.A.B.S (voce.py: registrazione + Whisper sul PC).
SHIM_JS = ("(function(){if(window.VabsNative||window.SpeechRecognition||window.webkitSpeechRecognition)return;var P=null;"
           "if(window.webkit&&webkit.messageHandlers&&webkit.messageHandlers.vabs){var h=webkit.messageHandlers.vabs;P=function(o){h.postMessage(JSON.stringify(o))};}"
           "else if(window.pywebview&&pywebview.api&&pywebview.api.listen){P=function(o){if(o.a==='listen')pywebview.api.listen(o.l);else pywebview.api.stop()};}"
           "if(!P)return;window.VabsNative={listen:function(l){P({a:'listen',l:l||'it'})},stop:function(){P({a:'stop'})}};})()")


def _eval_js(win: Any, js: str) -> None:
    """Esegue JS nella pagina SENZA passare da eval() (la CSP della pagina lo vieta): API nativa su Linux, evaluate_js altrove."""
    if PLATFORM.startswith("linux"):
        try:
            from gi.repository import GLib
            view = _native_view(win, 0.1)
            if view is not None:
                GLib.idle_add(lambda: view.evaluate_javascript(js, -1, None, None, None, None, None) or False)
                return
        except Exception:  # noqa: BLE001
            pass
    try:
        win.evaluate_js(js)
    except Exception:  # noqa: BLE001
        pass


_VOSK_MODELS: dict[str, Any] = {}


def _vosk_model(data: Path, lang: str) -> Any:
    """Modello Vosk piccolo (lo stesso della parola di sveglia), caricato UNA volta per processo; None se non c'è/vosk manca.
    Solo it|en: nelle altre lingue detta Whisper, più preciso di quei modelli (la frase di avvio li usa lo stesso)."""
    from . import i18n
    if lang not in i18n.LANGS:
        return None
    if lang in _VOSK_MODELS:
        return _VOSK_MODELS[lang]
    m = None
    try:
        import vosk
        from . import wakeword
        d = Path(data) / "vosk" / wakeword.MODELS[lang][0]
        if d.is_dir():
            vosk.SetLogLevel(-1)
            m = vosk.Model(str(d))
    except Exception:  # noqa: BLE001
        m = None
    _VOSK_MODELS[lang] = m
    return m


class VoiceApi:
    """Comandi vocali della finestra nativa (si aggiungono a Riprova/Chiudi). Ascolto LOCALE: Vosk in streaming (il testo compare mentre
    parli, come nel browser); se manca il modello, registra una frase e la trascrive con Whisper."""

    def __init__(self, base: Any, lang: str = "it", data: Any = None, root: Any = None) -> None:
        self._base, self._window, self.lang, self._data = base, None, lang, Path(data) if data else None
        self._root = Path(root) if root else None
        self._stop: Any = (None, None)
        self._stopped = threading.Event()
        self._busy = threading.Lock()

    def retry(self) -> None:
        self._base.retry()

    def quit(self) -> None:
        self._base.quit()

    def password(self, text: str = "") -> None:
        self._base.password(text)

    def stop(self) -> None:
        self._stopped.set()
        ev, loop = self._stop
        if loop is not None and ev is not None:
            loop.call_soon_threadsafe(ev.set)

    def listen(self, lang: str = "it") -> None:
        from . import languages
        lang = languages.whisper(languages.from_tag(lang))   # fuori da it/en: niente Vosk, trascrive Whisper (multilingue)
        self._log(f"richiesta di ascolto ({lang})")
        if not self._busy.acquire(blocking=False):
            self._log("già in ascolto")
            return
        self._stopped.clear()
        threading.Thread(target=self._run, args=(lang,), daemon=True).start()

    def _log(self, msg: str) -> None:
        if self._root is not None:
            _log_app(self._root, "voce: " + msg)

    def _call(self, fn: str, arg: Any = None) -> None:
        a = "" if arg is None else json.dumps(arg).replace("</", "<\\/")
        _eval_js(self._window, f"window.vabsNative&&window.vabsNative.{fn}&&window.vabsNative.{fn}({a})")

    def _stream(self, model: Any, lang: str) -> str:
        """Registra e riconosce in streaming; chiama onresult con il testo parziale. Fine frase = silenzio (Vad) o stop a mano."""
        import vosk
        from . import voice
        rec = vosk.KaldiRecognizer(model, voice.RATE)
        proc = subprocess.Popen(voice.recorder_cmd(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        vad, done, last = voice.Vad(), "", ""
        maxl, verdict = 0.0, "stop-manuale"
        try:
            assert proc.stdout is not None
            while not self._stopped.is_set():
                frame = proc.stdout.read(voice.FRAME)
                if len(frame) < voice.FRAME:
                    raise voice.VoiceError("il microfono non produce audio (controlla il dispositivo di ingresso)")
                if rec.AcceptWaveform(frame):
                    done = (done + " " + json.loads(rec.Result()).get("text", "")).strip()
                    shown = done
                else:
                    shown = (done + " " + json.loads(rec.PartialResult()).get("partial", "")).strip()
                if shown and shown != last:
                    last = shown
                    self._call("onresult", shown)
                lvl = voice.rms(frame)
                maxl = max(maxl, lvl)
                verdict = vad.feed(lvl)
                if verdict in ("stop", "nospeech"):
                    break
        finally:
            proc.kill()
            try:
                proc.wait(2)
            except Exception:  # noqa: BLE001
                pass
        self._log(f"livello max {maxl:.0f} (soglia {vad.thr:.0f}), fine: {verdict}")
        done = (done + " " + json.loads(rec.FinalResult()).get("text", "")).strip()
        if done and done != last:
            self._call("onresult", done)
        return done

    def _run(self, lang: str) -> None:
        import asyncio
        from . import voice
        try:
            model = _vosk_model(self._data, lang) if self._data else None
            self._log(f"ascolto {lang}, motore {'Vosk streaming' if model is not None else 'Whisper (modello Vosk assente)'}")
            if model is not None:
                text = self._stream(model, lang)
                self._log(f"fine ascolto: {len(text.split())} parole" if text else "fine ascolto: nessun testo")
                if not text:
                    self._call("onerror", "no-speech")
            else:
                async def go() -> str:
                    ev = asyncio.Event()
                    self._stop = (ev, asyncio.get_running_loop())
                    return await voice.listen(lang, ev)
                text = asyncio.run(go())
                if text.strip():
                    self._call("onresult", text.strip())
                else:
                    self._call("onerror", "no-speech")
        except Exception as e:  # noqa: BLE001 — manca il trascrittore/il microfono: messaggio chiaro invece di silenzio
            msg = str(e)
            self._log(f"ERRORE {type(e).__name__}: {msg}"[:300])
            self._call("onerror", "no-speech" if "nessun parlato" in msg or "vuota" in msg else f"{type(e).__name__}: {msg}"[:200])
        finally:
            self._stop = (None, None)
            self._call("onend")
            self._busy.release()


def _install_bridge(win: Any, api: Any, reload_page: bool = False, allowed: Callable[[str], bool] | None = None) -> None:
    """Linux/GTK: pywebview crea js_api con eval(), che la CSP della web app vieta → api vuota. Ponte nostro: un gestore di messaggi di WebKit
    («vabs»), con soli due comandi (listen/stop). Il messaggio vale solo se la pagina che lo manda ha l'origine fidata (`allowed(uri)`,
    stessa regola del microfono); senza regola o con pagina diversa è ignorato (fail-closed)."""
    if not PLATFORM.startswith("linux"):
        return
    try:
        from gi.repository import GLib
        view = _native_view(win)
        if view is None:
            return

        def on_msg(_m: Any, result: Any) -> None:
            try:
                if allowed is None or not allowed(view.get_uri() or ""):
                    return
                raw = result.to_string() if hasattr(result, "to_string") else result.get_js_value().to_string()
                msg = json.loads(raw)
                if msg.get("a") == "listen":
                    api.listen(str(msg.get("l", "it"))[:8])
                elif msg.get("a") == "stop":
                    api.stop()
            except Exception:  # noqa: BLE001 — messaggio malformato: ignorato
                pass

        def setup() -> bool:
            ucm = view.get_user_content_manager()
            ucm.connect("script-message-received::vabs", on_msg)
            ucm.register_script_message_handler("vabs")
            if reload_page:
                view.reload()
            return False
        GLib.idle_add(setup)
    except Exception as e:  # noqa: BLE001
        _log_app(Path("."), f"ponte vocale non installato: {type(e).__name__}: {e}")


def _check_voice(win: Any, root: Path) -> None:
    """Annota nel registro se il motore della finestra sa riconoscere la voce (WebKitGTK spesso no → VABS_APP_ENGINE=chromium).
    Si valuta dall'API nativa: evaluate_js passerebbe da eval(), vietato dalla CSP della pagina."""
    if not PLATFORM.startswith("linux"):
        return
    try:
        from gi.repository import GLib
        view = _native_view(win)
        if view is None:
            return
        time.sleep(5)

        def done(v: Any, res: Any, _d: Any = None) -> None:
            try:
                ok = int(v.evaluate_javascript_finish(res).to_double())
                _log_app(root, "riconoscimento vocale: " + {1: "del motore", 2: "locale di V.A.B.S (ponte nativo, Whisper sul PC)"}.get(ok, "ASSENTE (per la voce: VABS_APP_ENGINE=chromium)"))
            except Exception as e:  # noqa: BLE001
                _log_app(root, f"controllo voce non riuscito: {type(e).__name__}")

        def done2(v: Any, res: Any, _d: Any = None) -> None:
            try:
                _log_app(root, "funzioni esposte alla pagina: " + v.evaluate_javascript_finish(res).to_string())
            except Exception as e:  # noqa: BLE001
                _log_app(root, f"funzioni non leggibili: {type(e).__name__}")

        GLib.idle_add(lambda: view.evaluate_javascript("(window.webkit&&webkit.messageHandlers&&webkit.messageHandlers.vabs?'ponte-nativo ':'')+Object.keys((window.pywebview&&pywebview.api)||{}).join(',')", -1, None, None, None, done2, None) or False)
        GLib.idle_add(lambda: view.evaluate_javascript("(window.SpeechRecognition||window.webkitSpeechRecognition)?1:(window.VabsNative?2:0)", -1, None, None, None, done, None) or False)
    except Exception as e:  # noqa: BLE001
        _log_app(root, f"controllo voce non riuscito: {type(e).__name__}: {e}")


def bring_up(sess: Session, lang: str, report: Any, idle_min: float = 0) -> tuple[bool, str]:
    """Controlli → servizio locale → indirizzo di ingresso. report(stato) aggiorna la schermata. (True, url) | (False, motivo)."""
    from . import desktop_start as ds
    t = ds.texts(lang)
    report({"phase": "check", "title": t["title"], "msg": t["check"], "lines": [], "note": "", "retry": False})
    check = ds.precheck(sess.root, slow=lambda: report({"phase": "check", "title": t["title"], "msg": t["check"], "lines": [], "note": t["slow"], "retry": False}), stop=lambda: sess.stopped)
    st = ds.state_from(check, lang)
    if st["phase"] == "error":
        report(st)
        return False, st["lines"][0][1]
    report({**st, "msg": t["backend"]} if st["phase"] == "warn" else {"phase": "backend", "title": t["title"], "msg": t["backend"], "lines": st["lines"], "note": "", "retry": False})
    late = threading.Timer(ds.SLOW_AFTER, lambda: report({"phase": "backend", "title": t["title"], "msg": t["backend"], "lines": st["lines"], "note": t["slow"], "retry": False}))
    late.daemon = True
    late.start()
    try:
        ok, why = sess.ensure_local(idle_min=idle_min)
    finally:
        late.cancel()
    if not ok:
        report(ds.backend_error_state(why, sess.root, lang))
        return False, why
    if sess.ask is not None and not ds.first_password(sess.data, sess.ask, lang, report):
        return False, "chiuso"
    if st["phase"] == "warn":
        report({**st, "msg": t["open"]})
        time.sleep(WARN_PAUSE)
    else:
        report({"phase": "open", "title": t["title"], "msg": t["open"], "lines": st["lines"], "note": "", "retry": False})
    return True, pair_url(sess.data, sess.port)


WARN_PAUSE = 4.0
STARTER_CLOSE_WAIT = 20.0   # secondi: quanto aspettare il lavoro di avvio quando la finestra si chiude
STARTER_GRACE = 120.0   # secondi: quanto aspettare l'avvio se la finestra è stata aperta da un'istanza già in esecuzione


# ---------------------------------------------------------------------- una sola app aperta
_LOCK_FD: Any = None
_LOCK_PATH: Path | None = None


def _try_lock(fd: int) -> bool:
    try:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except ImportError:
        pass
    except OSError:
        return False
    try:   # Windows
        import msvcrt
        os.lseek(fd, 0, 0)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return True
    except (ImportError, OSError):
        return False


def _signal_path(data: Path) -> Path:
    return Path(data) / "desktop.signal"


def single_instance(data: Path, wake: bool = False, warn: Any = None) -> bool:
    """True = questa è l'unica app aperta (blocco `desktop.lock`, rilasciato dal sistema se il processo muore).
    False = ce n'è già una: le si lascia un biglietto (`desktop.signal`: in primo piano; con wake=True anche «ascolta») e questa esce.
    Niente segnali Unix: WebKit usa SIGUSR1 per i suoi thread e un SIGUSR1 nostro lo manda in crash."""
    global _LOCK_FD, _LOCK_PATH
    path = Path(data) / "desktop.lock"
    if _LOCK_FD is not None and _LOCK_PATH == path:
        return True   # già nostra (stesso processo)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as e:
        if warn:   # non si può garantire «una sola finestra»: lo si dice, l'app parte lo stesso
            warn(f"blocco «una sola finestra» non disponibile ({type(e).__name__}): possono aprirsi più finestre")
        return True
    if not _try_lock(fd):
        try:
            tmp = _signal_path(data).with_suffix(".tmp")
            tmp.write_text("wake" if wake else "raise")
            os.replace(tmp, _signal_path(data))
        except OSError:
            pass
        os.close(fd)
        return False
    if _LOCK_FD is not None:
        os.close(_LOCK_FD)   # il blocco precedente era di un'altra cartella dati
    _LOCK_FD, _LOCK_PATH = fd, path
    try:
        _signal_path(data).unlink()   # biglietti vecchi di un'app chiusa: non valgono
    except OSError:
        pass
    return True


WAKE_FRESH_JS = ("(function(){if(window.vabsAutoParla){window.vabsAutoParla('sveglia');return}"   # saluto + ascolto (saluto a voce)
                 "var b=document.body,g=document.getElementById('gVoice');if(g&&!g.disabled&&b&&!b.classList.contains('hudon'))g.click();"
                 "setTimeout(function(){var m=document.getElementById('mic'),c=document.getElementById('core');"
                 "if(b.classList.contains('hudon')&&m&&!m.classList.contains('rec')&&c)c.click()},900)})()")
WAKE_JS = ("(function(){var b=document.body;if(b&&b.classList.contains('hudon')){if(window.vabsGreet){window.vabsGreet();return}"
           "var m=document.getElementById('mic'),c=document.getElementById('core');"
           "if(m&&!m.classList.contains('rec')&&c)c.click();}})()")


def _poll_signal(data: Path, root: Path, on_raise: Any, on_wake: Any) -> None:
    """Legge il biglietto lasciato da un secondo avvio (desktop.signal): in primo piano e, con la parola di sveglia, ascolta."""
    sig = _signal_path(data)
    while True:
        time.sleep(0.4)
        try:
            kind = sig.read_text().strip()
            sig.unlink()
        except OSError:
            continue
        _log_app(root, "secondo avvio: porto la finestra in primo piano" + (" e ascolto" if kind == "wake" else ""))
        try:
            on_raise()
            if kind == "wake":
                time.sleep(0.4)
                on_wake()
        except Exception as e:  # noqa: BLE001 — il controllo della finestra non deve fermare il ciclo
            _log_app(root, f"in primo piano non riuscito: {type(e).__name__}: {e}")


WAKE_PENDING = threading.Event()


def _wake_start(win: Any) -> None:
    """Aperta dalla parola di sveglia (VABS_WAKE=1 da autostart.launch): entra in PARLA e si mette in ascolto, come su richiesta a voce."""
    if os.environ.pop("VABS_WAKE", "") == "1":
        WAKE_PENDING.set()   # il JS parte da on_loaded, a pagina finale caricata


def _watch_signals(win: Any, data: Path, root: Path) -> None:
    """Finestra nativa: in primo piano con il toolkit; «ascolta» = clic sul cerchio del modo PARLA (se aperto)."""
    def present() -> None:
        try:
            from gi.repository import GLib
            from webview.platforms.gtk import BrowserView
            w = BrowserView.instances.get(win.uid).window
            GLib.idle_add(lambda: (w.deiconify(), w.present()) and False)
        except Exception:  # noqa: BLE001 — Mac/Windows: ripiego del toolkit
            for fn in ("restore", "show"):
                try:
                    getattr(win, fn)()
                except Exception:  # noqa: BLE001
                    pass
    _poll_signal(data, root, present, lambda: _eval_js(win, WAKE_JS))


def raise_external_window(browser: str | None = None) -> bool:
    """Chromium in modalità app (non lo controlliamo come la finestra nativa): porta in primo piano la finestra come può.
    Linux: xdotool/wmctrl sulla classe «vabs»; Mac: osascript sul browser; Windows: nessun metodo senza dipendenze (False)."""
    try:
        if PLATFORM.startswith("linux"):
            if shutil.which("xdotool"):
                r = subprocess.run(["xdotool", "search", "--class", "vabs", "windowactivate", "%@"], capture_output=True, timeout=5, check=False)
                return r.returncode == 0
            if shutil.which("wmctrl"):
                return subprocess.run(["wmctrl", "-x", "-a", "vabs"], capture_output=True, timeout=5, check=False).returncode == 0
        elif PLATFORM == "darwin" and browser and ".app/" in browser:
            name = browser.split(".app/")[0].rsplit("/", 1)[-1]
            return subprocess.run(["osascript", "-e", f'tell application "{name}" to activate'], capture_output=True, timeout=5, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def _set_app_identity(root: Path) -> None:
    """Nome e icona dell'app nella barra/dock: senza, la finestra si chiama «main.py» e non ha icona (Linux/GTK)."""
    if not PLATFORM.startswith("linux"):
        return
    try:
        from gi.repository import Gdk, GLib, Gtk
        Gdk.set_program_class("vabs")   # WM_CLASS = vabs/vabs: la barra raggruppa la finestra sotto l'icona V.A.B.S (StartupWMClass=vabs)
        GLib.set_prgname("vabs")
        GLib.set_application_name("V.A.B.S")
        Gtk.Window.set_default_icon_name("vabs")
        svg = Path(root) / "assets" / "vabs.svg"
        if svg.is_file():
            Gtk.Window.set_default_icon_from_file(str(svg))
    except Exception:  # noqa: BLE001 — niente icona, ma l'app parte lo stesso
        pass


MIN_SIZE = (420, 560)


def _work_area() -> tuple[int, int, int, int] | None:
    """Lo schermo principale di Windows senza la barra: (sinistra, alto, destra, basso). None altrove: lì ci pensa il gestore delle finestre."""
    if not PLATFORM.startswith("win"):
        return None
    try:
        import ctypes
        r = (ctypes.c_long * 4)()
        if not ctypes.windll.user32.SystemParametersInfoW(0x30, 0, r, 0):   # type: ignore[attr-defined]   # SPI_GETWORKAREA
            return None
        return int(r[0]), int(r[1]), int(r[2]), int(r[3])
    except Exception:  # noqa: BLE001 — senza misure si apre com'è sempre stato
        return None


def _window_box(area: tuple[int, int, int, int] | None = None, w: int = 1100, h: int = 820) -> dict[str, int]:
    """820 di altezza su uno schermo da 768 mettevano la casella per scrivere (e «Riprova») sotto la barra di Windows."""
    a = area or _work_area()
    if not a or a[2] - a[0] < 200 or a[3] - a[1] < 200:
        return {"width": w, "height": h}
    aw, ah = a[2] - a[0], a[3] - a[1]
    w, h = min(w, max(aw - 16, MIN_SIZE[0])), min(h, max(ah - 16, MIN_SIZE[1]))
    return {"width": w, "height": h, "x": a[0] + max(0, (aw - w) // 2), "y": a[1] + max(0, (ah - h) // 2)}


def run_webview(root: Path, data: Path, workdir: Path, lang: str, host: bool, start_url: str = "", port: int = DEFAULT_PORT,
                chooser_cfg: Any = None) -> int:
    """Una finestra nativa. host=True: schermata di avvio + controlli, poi l'app locale. host=False: direttamente l'URL dato."""
    import webview
    from . import desktop_start as ds
    root, data = Path(root), Path(data)
    base_api = ds.Api()
    api = VoiceApi(base_api, lang, data, root)
    sess = Session(root, data, workdir, port)
    sess.ask = base_api._ask
    origin = f"http://127.0.0.1:{port}" if host else (urlsplit(start_url).scheme + "://" + (urlsplit(start_url).netloc or ""))
    win = webview.create_window("V.A.B.S", **({"html": ds.splash_html(lang)} if host else {"url": start_url}), js_api=api,
                                **_window_box(), min_size=MIN_SIZE, background_color="#0a101c", text_select=True)
    api._window = base_api._window = win   # mai un nome pubblico (vedi desktop_start.Api)
    def on_loaded() -> None:
        _eval_js(win, SHIM_JS)
        if WAKE_PENDING.is_set():   # la sveglia parte quando la pagina FINALE è caricata (a 2,5 s fissi il JS finiva nella pagina di avvio, prima del reindirizzamento, e andava perso)
            WAKE_PENDING.clear()
            threading.Timer(1.0, lambda: _eval_js(win, WAKE_FRESH_JS)).start()
    win.events.loaded += on_loaded

    def push(st: dict[str, Any]) -> None:
        _eval_js(win, "window.vabsStart&&window.vabsStart.update(" + json.dumps(st).replace("</", "<\\/") + ")")   # senza eval(): niente errori di CSP dopo la navigazione

    def worker() -> None:
        def trusted_uri(uri: str) -> bool:
            return same_origin(uri, origin) or same_origin(uri, load_config(data).get("remote", ""))
        _install_bridge(win, api, reload_page=not host, allowed=trusted_uri)
        _allow_microphone(win, trusted_uri, root)
        if not host:
            _check_voice(win, root)
            return
        while not base_api.quit_ev.is_set():
            ok, res = bring_up(sess, lang, push)
            if ok:
                time.sleep(0.6)   # l'ultimo messaggio della schermata deve arrivare prima della navigazione
                _wake_start(win)   # PRIMA di caricare: l'evento «loaded» della pagina finale può arrivare subito
                win.load_url(res)
                _check_voice(win, root)
                return
            base_api.retry_ev.clear()
            base_api.retry_ev.wait()

    import logging
    logging.getLogger("pywebview").setLevel(logging.CRITICAL)   # il suo eval() interno è vietato dalla CSP della web app: errore innocuo, rumoroso nel terminale
    _set_app_identity(root)
    threading.Thread(target=_watch_signals, args=(win, data, root), daemon=True).start()
    try:
        webview.start(worker, user_agent=desktop_ua(), private_mode=False, storage_path=str(profile_dir(data) / "webview"))
    finally:
        sess.stop()
    return 0


def _handoff_page(url: str, data: Path) -> str:
    """Il codice di collegamento NON deve stare nella riga di comando del browser (si vede con `ps` agli altri utenti del PC):
    si apre una paginetta locale (0600, cancellata dopo pochi secondi) che porta all'indirizzo con il codice."""
    d = profile_dir(data)
    page = d / f"apri-{secrets.token_hex(6)}.html"
    fd = os.open(page, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f'<!doctype html><meta charset="utf-8"><title>V.A.B.S</title><body style="background:#0a101c"><script>location.replace({json.dumps(url)})</script>')

    def _rm() -> None:
        time.sleep(25)
        try:
            page.unlink()
        except OSError:
            pass
    threading.Thread(target=_rm, daemon=True).start()
    return page.as_uri()


def _run_chromium(browser: str | None, url: str, data: Path, wait: bool = True, holder: list[Any] | None = None) -> int:
    if browser is None:
        webbrowser.open(url)
        return -1
    if "?t=" in url or url.startswith("http://127.0.0.1:"):   # codici e percorsi segreti non vanno nella riga di comando (visibile con `ps`)
        url = _handoff_page(url, data)
    proc = subprocess.Popen(browser_argv(browser, url, profile_dir(data), desktop_ua()), stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if holder is not None:
        holder.append(proc)
    return proc.wait() if wait else 0


def _run_host_fallback(root: Path, data: Path, workdir: Path, lang: str, port: int, eng: str, out: Any) -> int:
    """Chromium in modalità app: la finestra si apre SUBITO sulla schermata di avvio (controlli, diagnostica, motivo degli errori, Riprova).
    Browser predefinito (nessuna finestra dedicata): i controlli si fanno prima; se falliscono si apre una pagina con il motivo."""
    from . import desktop_start as ds
    sess = Session(root, data, workdir, port)
    browser = find_browser() if eng == "chromium" else None
    try:
        if browser is not None:
            holder: list[Any] = []

            def _quit() -> None:
                if holder and holder[0].poll() is None:
                    holder[0].terminate()
            st = Starter(sess, lang, on_quit=_quit)
            st.start()
            threading.Thread(target=_poll_signal, args=(data, root, lambda: raise_external_window(browser), lambda: None), daemon=True).start()
            try:
                t0 = time.monotonic()
                rc = _run_chromium(browser, st.url(), data, holder=holder)
                if time.monotonic() - t0 < 5:
                    # l'app era già aperta: Chromium ha passato la richiesta alla finestra esistente e è uscito subito. La nuova finestra
                    # ha ancora bisogno della schermata di avvio: si aspetta che finisca e che l'indirizzo sia consegnato.
                    st.worker.join(STARTER_GRACE)
                    deadline = time.monotonic() + STARTER_GRACE
                    while time.monotonic() < deadline and "url" in st.state:
                        time.sleep(0.3)
                    if not st.worker.is_alive() and "url" not in st.state and st.state.get("phase") == "open":
                        sess.proc = None   # avvio riuscito e indirizzo consegnato: il server resta acceso per la finestra che lo usa
                    # altrimenti (avvio troppo lento, errore) il finally ferma il server avviato da noi: niente servizi orfani
                return rc
            finally:
                st.close()
        # browser predefinito: nessuna finestra da aspettare → il server si spegne da solo dopo 30 minuti senza richieste
        states: list[dict[str, Any]] = []
        ok, res = bring_up(sess, lang, states.append, idle_min=30)
        if not ok:
            page = profile_dir(data) / "avvio-errore.html"
            page.write_text(ds.error_page(states[-1], lang), encoding="utf-8")
            for ln in states[-1]["lines"]:
                out(f"  {ln[1]}")
            webbrowser.open(page.as_uri())
            return 1
        webbrowser.open(res)
        sess.proc = None   # il server resta acceso (--web-idle 30): non va fermato subito
        return 0
    finally:
        sess.stop()


def cli(root: Path, data: Path, workdir: Path, change: bool = False, client: bool = False, out: Any = print) -> int:
    """Apre l'app. Sul PC che ospita V.A.B.S: sempre questo PC (controlli + finestra). client=True (o PC senza V.A.B.S): collega a un altro PC.
    change=True: client → riscegli l'indirizzo; host → torna a questo PC (cancella un vecchio collegamento a un altro PC)."""
    from . import i18n
    root, data = Path(root), Path(data)
    if not single_instance(data, wake=os.environ.get("VABS_WAKE") == "1", warn=lambda m: _log_app(root, m)):
        out("V.A.B.S è già aperta: la porto in primo piano.")
        return 0
    port = int(os.environ.get(ENV_PORT, DEFAULT_PORT) or DEFAULT_PORT)
    lang = i18n.lang()
    eng = engine()
    cfg = load_config(data)
    host = is_host(root, data) and not client and cfg.get("mode") != "remote"
    if change and is_host(root, data) and not client:
        try:
            config_path(data).unlink()
        except OSError:
            pass
        host, cfg = True, {}
        out("✓ questa app apre di nuovo questo PC.")
    if eng != "webview" and find_browser() is None:
        out("Per l'app serve pywebview, oppure Chrome, Chromium, Edge o Brave (non trovati): apro il browser predefinito. "
            "La web app funziona uguale.")
    if host:
        try:   # un SIGTERM (spegnimento, fine sessione) chiude comunque il servizio avviato dall'app, se il ciclo di Python lo vede
            import signal
            signal.signal(signal.SIGTERM, lambda *_a: sys.exit(0))
        except (ValueError, OSError, AttributeError):
            pass
        if eng == "webview":
            from . import sandbox_os
            if sandbox_os.win_damaged():   # prima si apriva una finestra bianca, senza dire niente
                text = i18n.tr("La cartella di V.A.B.S è stata aperta ai comandi e Windows ne limita i programmi. Per rimetterla a posto riesegui install.ps1, poi riapri V.A.B.S.")
                _log_app(root, text)
                out(text)
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, text, "V.A.B.S", 0x30)   # type: ignore[attr-defined]
                return 1
            try:
                return run_webview(root, data, workdir, lang, True, port=port)
            except Exception as e:  # noqa: BLE001 — finestra nativa non disponibile: ripiego
                _log_app(root, f"pywebview non parte: {type(e).__name__}: {e}")
                out(f"La finestra nativa non è partita ({type(e).__name__}): uso il browser. Dettagli: logs/desktop-app.log")
                eng = "chromium" if find_browser() else "browser"
        return _run_host_fallback(root, data, workdir, lang, port, eng, out)
    # ---- client: altro PC
    error = ""
    if not change and cfg.get("mode") == "remote":
        origin = cfg["remote"]
        error = check_remote_reachable(origin) or ""
        if not error:
            return _open_client(eng, root, data, lang, origin + "/", out)
    ch = Chooser(data, lang, error)
    ch.start()
    try:
        return _open_client(eng, root, data, lang, ch.url(), out, wait_done=ch)
    finally:
        ch.close()


def _open_client(eng: str, root: Path, data: Path, lang: str, url: str, out: Any, wait_done: Chooser | None = None) -> int:
    if eng == "webview":
        try:
            return run_webview(root, data, Path.home(), lang, False, start_url=url)
        except Exception as e:  # noqa: BLE001
            _log_app(root, f"pywebview non parte: {type(e).__name__}: {e}")
            out(f"La finestra nativa non è partita ({type(e).__name__}): uso il browser.")
            eng = "chromium" if find_browser() else "browser"
    browser = find_browser() if eng == "chromium" else None
    rc = _run_chromium(browser, url, data, wait=browser is not None)
    if browser is None and wait_done is not None:
        wait_done.done.wait(600)
    return 0 if rc in (0, -1) else rc


# ---------------------------------------------------------------------- lanciatori per sistema
def install_launcher(root: Path, data: Path, home: Path | None = None, client: bool = False) -> list[str]:
    """Crea l'icona dell'app: .app su Mac, collegamento nel menu Start su Windows, voce di menu su Linux (setup_desktop.sh)."""
    root, home = Path(root), Path(home) if home else Path.home()
    py = Path(sys.executable)
    flag = "--app-client" if client else "--app"
    if PLATFORM == "darwin":
        app = home / "Applications" / "V.A.B.S.app"
        (app / "Contents" / "MacOS").mkdir(parents=True, exist_ok=True)
        (app / "Contents" / "Info.plist").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            '<plist version="1.0"><dict><key>CFBundleName</key><string>V.A.B.S</string><key>CFBundleDisplayName</key><string>V.A.B.S</string>'
            '<key>CFBundleIdentifier</key><string>it.vabs.desktop</string><key>CFBundleExecutable</key><string>vabs</string>'
            '<key>CFBundlePackageType</key><string>APPL</string><key>CFBundleVersion</key><string>1</string>'
            '<key>LSMinimumSystemVersion</key><string>11.0</string>'
            '<key>NSMicrophoneUsageDescription</key><string>V.A.B.S usa il microfono per i comandi vocali (riconoscimento locale sul tuo Mac).</string></dict></plist>\n', encoding="utf-8")
        exe = app / "Contents" / "MacOS" / "vabs"
        q = lambda s: "'" + str(s).replace("'", "'\\''") + "'"   # noqa: E731
        exe.write_text(f"#!/bin/bash\nexport PATH=\"/opt/homebrew/bin:/usr/local/bin:$PATH\"\nexec {q(py)} {q(root / 'main.py')} {flag}\n", encoding="utf-8")
        exe.chmod(0o755)
        return [f"✓ app creata sul tuo Mac (nessun file scaricato, quindi nessun avviso di Gatekeeper): {app}"]
    if PLATFORM.startswith("win"):
        pyw = py.with_name("pythonw.exe") if py.with_name("pythonw.exe").exists() else py
        lnk = Path(os.environ.get("APPDATA", str(home))) / "Microsoft/Windows/Start Menu/Programs/V.A.B.S.lnk"
        lnk.parent.mkdir(parents=True, exist_ok=True)
        ps = shutil.which("powershell") or shutil.which("pwsh") or "powershell"
        script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:VABS_LNK); $s.TargetPath=$env:VABS_TARGET; "
                  "$s.Arguments=$env:VABS_ARGS; $s.WorkingDirectory=$env:VABS_CWD; $s.Description='V.A.B.S'; $s.Save()")
        from . import oscompat
        r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, check=False, **oscompat.native_text(),
                           env={**os.environ, "VABS_LNK": str(lnk), "VABS_TARGET": str(pyw), "VABS_ARGS": f'"{root / "main.py"}" {flag}',
                                "VABS_CWD": str(root)})
        return [f"✓ collegamento «V.A.B.S» nel menu Start: {lnk}"] if r.returncode == 0 else [f"✗ collegamento non creato: {(r.stderr or r.stdout).strip()[:200]}"]
    sh = root / "setup_desktop.sh"
    if not sh.is_file():
        return ["✗ setup_desktop.sh non trovato"]
    r = subprocess.run(["bash", str(sh), *(["--client"] if client else [])], capture_output=True, text=True, check=False)
    return [("✓ " if r.returncode == 0 else "✗ ") + ((r.stdout if r.returncode == 0 else r.stderr).strip().splitlines() or ["setup_desktop.sh"])[0]]


__all__ = ["wanted", "cli", "install_launcher", "validate_remote", "find_browser", "load_config", "save_config", "Session", "Chooser", "is_host",
           "engine", "desktop_ua", "bring_up"]
