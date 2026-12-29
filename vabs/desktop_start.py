"""vabs/desktop_start.py — avvio dell'APP DESKTOP sul PC che ospita V.A.B.S: controlli, schermata di avvio, motivo degli errori.

All'apertura l'app fa gli STESSI controlli della riga di comando (`main.py --controlli`: integrità del codice, sicurezza, configurazione,
regole, invarianti + la diagnostica senza LLM) e li MOSTRA nella finestra: tutto a posto = si entra; avvisi = elenco, poi si entra;
errore bloccante = spiegazione e rimedio, senza entrare (con un errore V.A.B.S non parte, come in terminale).
Niente rete, niente LLM, ~2 s. Questo modulo non dipende da pywebview: si prova senza finestra.
"""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from . import oscompat

CHECK_TIMEOUT = 60
BLOCKING_CODE = 2
LOG_TAIL = 8

_TXT = {
    "it": {"title": "V.A.B.S", "check": "Controllo che tutto sia a posto…", "backend": "Avvio il servizio sul tuo PC…",
           "open": "Apro V.A.B.S…", "ok": "Tutto a posto", "warn": "Avvisi (si può continuare)", "err": "V.A.B.S non può partire",
           "retry": "Riprova", "quit": "Chiudi", "remedy": "Rimedio", "log": "Dal registro del servizio",
           "fix": "Correggi il problema indicato e premi «Riprova». Dettagli completi nel terminale: ./vabs.sh --controlli",
           "ctl_fail": "I controlli non sono partiti", "backend_fail": "Il servizio di V.A.B.S non è partito",
           "port": "la porta è occupata da un altro programma"},
    "en": {"title": "V.A.B.S", "check": "Checking that everything is in order…", "backend": "Starting the service on your PC…",
           "open": "Opening V.A.B.S…", "ok": "All good", "warn": "Warnings (you can continue)", "err": "V.A.B.S cannot start",
           "retry": "Retry", "quit": "Close", "remedy": "Fix", "log": "From the service log",
           "fix": "Fix the problem shown and press “Retry”. Full details in a terminal: ./vabs.sh --controlli",
           "ctl_fail": "The checks did not run", "backend_fail": "The V.A.B.S service did not start",
           "port": "the port is used by another program"}}


def texts(lang: str) -> dict[str, str]:
    return _TXT["en" if lang == "en" else "it"]


# ---------------------------------------------------------------------- controlli
def parse_checks(out: str) -> list[tuple[str, str]]:
    """[(livello ok|warn|err, testo)] dalle righe di `--controlli` (la prima è il riepilogo: la tolgo)."""
    items: list[tuple[str, str]] = []
    for line in out.splitlines()[1:]:
        s = line.strip()
        if not s:
            continue
        if s.startswith("dettagli:"):
            continue
        level = "ok" if s.startswith("✓") else "err" if s.startswith("✗") else "warn"
        items.append((level, " ".join(s[1:].split())))
    return items


def precheck(root: Path, py: str | None = None, timeout: float = CHECK_TIMEOUT) -> dict[str, Any]:
    """Esegue `main.py --controlli` e restituisce {code, summary, items, blocking}. code 2 = V.A.B.S non parte; 99 = non sono partiti."""
    exe = py or sys.executable
    if sys.platform.startswith("win") and exe.lower().endswith("pythonw.exe"):   # dal menu Start si parte con pythonw: per leggere l'esito serve python.exe
        exe = str(Path(exe).with_name("python.exe"))
    argv = [exe, str(Path(root) / "main.py"), "--controlli"]
    kw: dict[str, Any] = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if sys.platform.startswith("win") else {}
    try:
        r = subprocess.run(argv, cwd=str(root), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, check=False, env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}, **kw)
    except (OSError, subprocess.SubprocessError) as e:
        return {"code": 99, "summary": f"{type(e).__name__}: {e}"[:200], "items": [], "blocking": True}
    out = r.stdout or ""
    first = (out.splitlines() or [""])[0].strip()
    items = parse_checks(out)
    if r.returncode not in (0, BLOCKING_CODE) or not out.strip():
        tail = " ".join((r.stderr or out).strip().splitlines()[-3:])[:300]
        return {"code": 99, "summary": tail or f"uscita {r.returncode}", "items": items, "blocking": True}
    return {"code": r.returncode, "summary": first, "items": items, "blocking": r.returncode == BLOCKING_CODE}


def backend_log_tail(root: Path, n: int = LOG_TAIL) -> list[str]:
    """Ultime righe del registro del servizio avviato dall'app (logs/desktop-backend.log): il MOTIVO se non parte."""
    try:
        lines = (Path(root) / "logs" / "desktop-backend.log").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [" ".join(x.split())[:240] for x in lines[-n:] if x.strip()]


def state_from(check: dict[str, Any], lang: str) -> dict[str, Any]:
    """Stato della schermata dopo i controlli."""
    t = texts(lang)
    items = check["items"]
    errs = [i for i in items if i[0] == "err"]
    warns = [i for i in items if i[0] == "warn"]
    if check["code"] == 99:
        return {"phase": "error", "title": t["err"], "lines": [["err", f"{t['ctl_fail']}: {check['summary']}"]], "note": oscompat.hint(t["fix"]), "retry": True}
    if check["blocking"]:
        return {"phase": "error", "title": t["err"], "lines": [["err", check["summary"]]] + [list(i) for i in errs], "note": oscompat.hint(t["fix"]), "retry": True}
    if warns:
        return {"phase": "warn", "title": t["warn"], "lines": [list(i) for i in warns], "note": check["summary"], "retry": False}
    return {"phase": "ok", "title": t["ok"], "lines": [["ok", check["summary"]]], "note": "", "retry": False}


def backend_error_state(why: str, root: Path, lang: str) -> dict[str, Any]:
    t = texts(lang)
    lines: list[list[str]] = [["err", why]]
    tail = backend_log_tail(root) if "desktop-backend.log" in why else []   # solo se il servizio l'ha avviato l'app, se no sono righe vecchie
    if tail:
        lines.append(["warn", t["log"] + ":"])
        lines += [["warn", x] for x in tail]
    return {"phase": "error", "title": t["backend_fail"], "lines": lines, "note": oscompat.hint(t["fix"]), "retry": True}


# ---------------------------------------------------------------------- schermata
_PAGE = """<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>V.A.B.S</title><style>
html,body{{margin:0;height:100%;background:#0a101c;color:#e8eefc;font:15px system-ui,sans-serif}}
body{{display:grid;place-items:center;background:radial-gradient(circle at 50% 30%,#16264a 0,#0a101c 62%)}}
main{{width:min(620px,92vw);text-align:center}}
.logo{{width:84px;height:84px;margin:0 auto 14px;filter:drop-shadow(0 0 22px #4f8cff88)}}
h1{{font-size:22px;margin:6px 0 4px}} #msg{{color:#9fb0d6;min-height:1.4em}}
.spin{{width:26px;height:26px;margin:16px auto;border:3px solid #2a3a5c;border-top-color:#7a9cff;border-radius:50%;animation:r 1s linear infinite}}
@keyframes r{{to{{transform:rotate(360deg)}}}}
ul{{list-style:none;margin:16px 0 0;padding:0;text-align:left;max-height:38vh;overflow:auto;font:13px ui-monospace,monospace}}
li{{padding:6px 10px;border-radius:8px;margin:4px 0;background:#0e1730;overflow-wrap:anywhere}}
li.err{{border-left:4px solid #ff6b6b}} li.warn{{border-left:4px solid #f2c14e}} li.ok{{border-left:4px solid #54d38a}}
#note{{color:#9fb0d6;margin-top:14px;font-size:13px}}
button{{margin:16px 6px 0;padding:11px 22px;border:0;border-radius:12px;background:linear-gradient(135deg,#4f8cff,#7a5cff);color:#fff;font-size:15px;cursor:pointer}}
button.sec{{background:#1b2744}} .hide{{display:none}}</style>
<main><svg class="logo" viewBox="0 0 24 24"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4f8cff"/><stop offset="1" stop-color="#7a5cff"/></linearGradient></defs>
<path fill="url(#g)" d="M3 4h4.2L12 15.2 16.8 4H21L13.6 21h-3.2z"/></svg>
<h1 id="ttl">V.A.B.S</h1><div id="msg"></div><div class="spin" id="spin"></div><ul id="list"></ul><div id="note"></div>
<div><button id="retry" class="hide">{retry}</button><button id="quit" class="sec hide">{quit}</button></div></main><script>
const $=s=>document.querySelector(s);
function esc(s){{return String(s).replace(/[&<>"']/g,c=>({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]))}}
window.vabsStart={{update(st){{
 $("#ttl").textContent=st.title||"V.A.B.S";$("#msg").textContent=st.msg||"";
 $("#spin").classList.toggle("hide",st.phase==="error"||st.phase==="warn");
 $("#list").innerHTML=(st.lines||[]).map(l=>'<li class="'+esc(l[0])+'">'+esc(l[1])+'</li>').join("");
 $("#note").textContent=st.note||"";
 $("#retry").classList.toggle("hide",!st.retry);$("#quit").classList.toggle("hide",st.phase!=="error");
}}}};
@@EXTRA@@
$("#retry").onclick=()=>window.vabsAct("retry");$("#quit").onclick=()=>window.vabsAct("quit");
window.vabsStart.update({init});
</script></html>"""


_EXTRA_WEBVIEW = "window.vabsAct=a=>window.pywebview&&pywebview.api[a]();"
_EXTRA_HTTP = """const T="@@TOK@@";window.vabsAct=a=>fetch("/"+T+"/"+a,{method:"POST"}).catch(()=>{});
(async function poll(){try{const r=await fetch("/"+T+"/state",{cache:"no-store"});const st=await r.json();window.vabsStart.update(st);
 if(st.url){location.replace(st.url);return}}catch(e){}setTimeout(poll,400)})();"""


def splash_html(lang: str, msg: str = "", token: str = "") -> str:
    """Schermata di avvio. token="" → finestra pywebview (azioni via js_api); token → servita da Starter (azioni e stato via HTTP su 127.0.0.1)."""
    t = texts(lang)
    init = json.dumps({"phase": "check", "title": t["title"], "msg": msg or t["check"], "lines": [], "note": "", "retry": False})
    page = _PAGE.format(lang="en" if lang == "en" else "it", retry=html.escape(t["retry"]), quit=html.escape(t["quit"]),
                        init=init.replace("</", "<\\/"))
    return page.replace("@@EXTRA@@", _EXTRA_HTTP.replace("@@TOK@@", token) if token else _EXTRA_WEBVIEW)


def error_page(state: dict[str, Any], lang: str) -> str:
    """Pagina statica con lo stesso contenuto (per i ripieghi senza pywebview: finestra Chromium o browser). Niente pulsanti: senza
    la finestra nativa non c'è nessuna API da chiamare; si chiude la finestra, si corregge e si riapre l'app."""
    t = texts(lang)
    li = "".join(f'<li class="{html.escape(str(k))}">{html.escape(str(v))}</li>' for k, v in state.get("lines", []))
    page = splash_html(lang, "")
    page = re.sub(r'<div><button id="retry".*?</button></div>', "", page, flags=re.S)
    page = re.sub(r"<script>.*?</script>", "", page, flags=re.S)   # pagina statica: nessuno script
    note = html.escape(str(state.get("note", ""))).replace("«Riprova»", "…").replace("premi …", "poi riapri l'app")
    return (page.replace('<ul id="list"></ul>', f'<ul id="list">{li}</ul>').replace('<div class="spin" id="spin"></div>', "")
            .replace('<div id="note"></div>', f'<div id="note">{note}</div>')
            .replace('<h1 id="ttl">V.A.B.S</h1>', f'<h1 id="ttl">{html.escape(str(state.get("title", t["err"])))}</h1>'))


class Api:
    """Esposta alla schermata (pywebview js_api): Riprova / Chiudi. Solo questi due comandi.
    Ciò che non è un comando comincia con «_»: pywebview esplora ogni attributo pubblico, e con la finestra lì dentro su Windows
    percorreva senza fine gli oggetti di sistema e l'app restava ferma su «Controllo che tutto sia a posto…»."""

    def __init__(self) -> None:
        self.retry_ev = threading.Event()
        self.quit_ev = threading.Event()
        self._window: Any = None

    def retry(self) -> None:
        self.retry_ev.set()

    def quit(self) -> None:
        self.quit_ev.set()
        self.retry_ev.set()
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:  # noqa: BLE001
                pass


__all__ = ["precheck", "parse_checks", "backend_log_tail", "state_from", "backend_error_state", "splash_html", "error_page", "texts", "Api"]
