#!/usr/bin/env python3
"""
remoto.py — Telecomando V.A.B.S dalla chiavetta: usa il V.A.B.S del PC di casa da un computer qualsiasi.
SOLO libreria standard, niente installazione: apre nel browser una procedura guidata.

  python3 remoto.py [--no-browser] [--port N]

  1. ti ricorda di accendere la presa smart del PC (il PC si avvia e V.A.B.S web parte da solo);
  2. controlla Tailscale su questo computer: se manca ti dà il link, se è spento lo attiva (`tailscale up`);
  3. aspetta che il PC risponda (https://<pc>.ts.net/api/ping);
  4. apre l'interfaccia di V.A.B.S già autenticata (token in remoto.json, scritto da `./vabs.sh --web-setup CHIAVETTA`).
Alla fine, su un computer non tuo: «Esci da Tailscale» toglie questo computer dalla tua rete.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONF = ROOT / "remoto.json"
TS_CANDIDATES = [r"C:\Program Files\Tailscale\tailscale.exe", "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
                 "/usr/local/bin/tailscale", "/usr/bin/tailscale"]
DOWNLOAD = "https://tailscale.com/download"


def load_conf() -> dict:
    try:
        d = json.loads(CONF.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_conf(d: dict) -> None:
    CONF.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ts_exe() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    return next((c for c in TS_CANDIDATES if os.path.isfile(c)), None)


def ts_status() -> dict:
    exe = ts_exe()
    if not exe:
        return {"installed": False, "download": DOWNLOAD, "os": platform.system()}
    try:
        r = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=10)
        d = json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return {"installed": True, "state": "Errore", "error": str(e)}
    s = d.get("Self") or {}
    return {"installed": True, "state": d.get("BackendState") or "Sconosciuto", "name": (s.get("DNSName") or "").rstrip("."),
            "auth_url": d.get("AuthURL") or ""}


class Up:
    """`tailscale up` in un thread: se serve il login ne estrae il link da aprire."""
    lock = threading.Lock()
    proc: subprocess.Popen | None = None
    output = ""

    @classmethod
    def start(cls) -> dict:
        exe = ts_exe()
        if not exe:
            return {"ok": False, "error": "Tailscale non è installato", "download": DOWNLOAD}
        with cls.lock:
            if cls.proc is None or cls.proc.poll() is not None:
                cls.output = ""
                try:
                    cls.proc = subprocess.Popen([exe, "up"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                except OSError as e:
                    return {"ok": False, "error": str(e)}
                threading.Thread(target=cls._read, daemon=True).start()
        return {"ok": True}

    @classmethod
    def _read(cls) -> None:
        assert cls.proc is not None and cls.proc.stdout is not None
        for line in cls.proc.stdout:
            cls.output += line

    @classmethod
    def info(cls) -> dict:
        m = re.search(r"https://login\.tailscale\.com/\S+", cls.output)
        need_root = bool(re.search(r"access denied|permission|operator|root", cls.output, re.I))
        hint = ""
        if need_root:
            hint = "Serve l'amministratore: Linux «sudo tailscale up», Windows/Mac usa l'icona di Tailscale → Connect."
        running = cls.proc is not None and cls.proc.poll() is None
        return {"running": running, "login_url": m.group(0) if m else "", "hint": hint, "tail": cls.output[-400:]}


def ping_pc(url: str, timeout: float = 4) -> dict:
    if not url:
        return {"online": False, "error": "indirizzo del PC non configurato"}
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/ping", timeout=timeout,
                                    context=ssl.create_default_context()) as r:
            d = json.loads(r.read() or b"{}")
            return {"online": d.get("app") == "vabs", "host": d.get("host", "")}
    except Exception as e:  # noqa: BLE001 — qualunque errore = non ancora raggiungibile
        return {"online": False, "error": type(e).__name__}


def logout() -> dict:
    exe = ts_exe()
    if not exe:
        return {"ok": False, "error": "Tailscale non installato"}
    r = subprocess.run([exe, "logout"], capture_output=True, text=True, timeout=30)
    return {"ok": r.returncode == 0, "error": (r.stderr or r.stdout).strip()[:300]}


class Handler(BaseHTTPRequestHandler):
    server_version = "vabs-remoto"

    def log_message(self, *a) -> None:  # silenzio
        pass

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: dict, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode())

    def _local_only(self) -> bool:
        # niente siti terzi: solo richieste dalla pagina stessa (Host locale + header personalizzato sulle POST)
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def do_GET(self) -> None:
        if not self._local_only():
            return self._json({"error": "solo locale"}, 403)
        conf = load_conf()
        if self.path == "/":
            return self._send(200, PAGE.encode(), "text/html; charset=utf-8")
        if self.path == "/api/config":
            return self._json({"url": conf.get("url", ""), "has_token": bool(conf.get("token")), "presa": conf.get("presa", "")})
        if self.path == "/api/tailscale":
            return self._json({**ts_status(), "up": Up.info()})
        if self.path == "/api/pc":
            return self._json(ping_pc(conf.get("url", "")))
        if self.path == "/api/open":
            url, tok = conf.get("url", ""), conf.get("token", "")
            return self._json({"url": f"{url.rstrip('/')}/?t={tok}" if url and tok else url})
        return self._json({"error": "non trovato"}, 404)

    def do_POST(self) -> None:
        if not self._local_only() or self.headers.get("X-Vabs") != "1":
            return self._json({"error": "vietato"}, 403)
        n = min(int(self.headers.get("Content-Length") or 0), 8192)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            body = {}
        if self.path == "/api/config":
            conf = load_conf()
            for k in ("url", "token", "presa"):
                if isinstance(body.get(k), str) and body[k].strip():
                    conf[k] = body[k].strip().rstrip("/") if k == "url" else body[k].strip()
            try:
                save_conf(conf)
            except OSError as e:
                return self._json({"ok": False, "error": str(e)})
            return self._json({"ok": True})
        if self.path == "/api/tailscale/up":
            return self._json(Up.start())
        if self.path == "/api/tailscale/logout":
            return self._json(logout())
        if self.path == "/api/quit":
            self._json({"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return None
        return self._json({"error": "non trovato"}, 404)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Telecomando V.A.B.S (usa il PC di casa via Tailscale)")
    ap.add_argument("--port", type=int, default=0, help="porta locale (default: una libera)")
    ap.add_argument("--no-browser", action="store_true", help="non aprire il browser (stampa solo l'indirizzo)")
    a = ap.parse_args(argv)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Telecomando V.A.B.S: {url}\n(Ctrl+C o il pulsante «Chiudi» per uscire)")
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


PAGE = r"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>V.A.B.S · telecomando</title>
<style>
:root{--bg:#0a101c;--panel:#111a2b;--line:#1e2a40;--txt:#dbe6f5;--dim:#7d8ba3;--cy:#00e5ff;--ok:#3ddc84;--warn:#ffb020;--err:#ff5470}
*{box-sizing:border-box}body{margin:0;min-height:100vh;background:radial-gradient(circle at 50% 0,#12203a,var(--bg) 60%);color:var(--txt);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;display:flex;justify-content:center;padding:28px 14px}
main{width:min(620px,100%);display:flex;flex-direction:column;gap:14px}
.hero{display:flex;align-items:center;gap:16px;margin-bottom:6px}
.reactor{width:54px;height:54px;border-radius:50%;border:5px solid var(--cy);box-shadow:0 0 18px var(--cy),inset 0 0 12px var(--cy);animation:p 2s ease-in-out infinite}
@keyframes p{50%{box-shadow:0 0 30px var(--cy),inset 0 0 20px var(--cy)}}
h1{margin:0;letter-spacing:4px;font-size:24px}.sub{color:var(--dim);font-size:13px}
.step{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:14px 16px;display:flex;gap:14px;transition:.2s}
.step.active{border-color:var(--cy);box-shadow:0 0 0 1px var(--cy) inset}
.step.done{opacity:.75}.step.done .n{background:var(--ok);border-color:var(--ok);color:#03200f}
.n{flex:none;width:30px;height:30px;border-radius:50%;border:2px solid var(--cy);display:grid;place-items:center;font-weight:700;color:var(--cy)}
.body{flex:1;min-width:0}.body h2{margin:2px 0 6px;font-size:16px}.st{font-size:13.5px;color:var(--dim);margin-top:6px}
.st.ok{color:var(--ok)}.st.err{color:var(--err)}.st.warn{color:var(--warn)}
button,a.btn{font:inherit;color:var(--txt);background:#18243a;border:1px solid var(--line);border-radius:10px;padding:8px 14px;cursor:pointer;text-decoration:none;display:inline-block;margin:6px 6px 0 0}
button.pri,a.pri{background:var(--cy);color:#00202a;border-color:var(--cy);font-weight:600}
input{width:100%;padding:9px 11px;border-radius:9px;border:1px solid var(--line);background:#0b1322;color:var(--txt);font:inherit;margin-top:6px}
.bar{height:4px;background:var(--line);border-radius:4px;overflow:hidden;margin-top:8px}.bar i{display:block;height:100%;width:30%;background:var(--cy);animation:b 1.4s linear infinite}
@keyframes b{from{margin-left:-30%}to{margin-left:100%}}
.foot{display:flex;justify-content:space-between;flex-wrap:wrap;color:var(--dim);font-size:12.5px;margin-top:6px}
</style></head><body><main>
<div class="hero"><div class="reactor"></div><div><h1>V.A.B.S</h1><div class="sub">telecomando dalla chiavetta · PC di casa via Tailscale</div></div></div>

<div class="step" id="s0" style="display:none"><div class="n">⚙</div><div class="body"><h2>Prima configurazione</h2>
<div class="st">Sul PC di casa esegui <code>./vabs.sh --web-setup /percorso/chiavetta</code>: compila tutto da solo. Oppure inserisci qui:</div>
<input id="cu" placeholder="https://nome-pc.tailXXXX.ts.net"><input id="ct" type="password" placeholder="token (file ~/.local/share/vabs/web_token sul PC)">
<button class="pri" id="csave">Salva sulla chiavetta</button><div class="st" id="cst"></div></div></div>

<div class="step" id="s1"><div class="n">1</div><div class="body"><h2>Accendi la presa del PC</h2>
<div id="presa">Accendi la presa smart del PC dalla sua app.</div>
<button class="pri" id="b1">Fatto, l'ho accesa</button><button id="b1skip">Il PC è già acceso</button></div></div>

<div class="step" id="s2"><div class="n">2</div><div class="body"><h2>Tailscale su questo computer</h2>
<div class="st" id="tst">controllo…</div><div id="tact"></div></div></div>

<div class="step" id="s3"><div class="n">3</div><div class="body"><h2>Attendo il PC</h2>
<div class="st" id="pst">in attesa dei passi precedenti</div><div class="bar" id="pbar" style="display:none"><i></i></div></div></div>

<div class="step" id="s4"><div class="n">4</div><div class="body"><h2>Usa V.A.B.S</h2>
<div class="st" id="ost">si sblocca quando il PC risponde</div><div id="oact"></div></div></div>

<div class="foot"><span>Su un computer non tuo, finito il lavoro: <button id="blogout">Esci da Tailscale</button></span><button id="bquit">Chiudi telecomando</button></div>
</main>
<script>
"use strict";
const $=s=>document.querySelector(s);
const get=p=>fetch(p,{cache:"no-store"}).then(r=>r.json());
const post=(p,b={})=>fetch(p,{method:"POST",headers:{"Content-Type":"application/json","X-Vabs":"1"},body:JSON.stringify(b)}).then(r=>r.json());
let step=1,conf={},tries=0,pollT=null;
function mark(n){step=n;[1,2,3,4].forEach(i=>{const s=$("#s"+i);s.classList.toggle("active",i===n);s.classList.toggle("done",i<n);});}
function st(id,txt,cls=""){const e=$(id);e.textContent=txt;e.className="st "+cls;}
async function loadConf(){conf=await get("/api/config");$("#s0").style.display=(conf.url&&conf.has_token)?"none":"flex";if(conf.presa)$("#presa").textContent=conf.presa;if(conf.url)$("#cu").value=conf.url;}
$("#csave").onclick=async()=>{const d=await post("/api/config",{url:$("#cu").value,token:$("#ct").value});st("#cst",d.ok?"salvato ✓":"errore: "+d.error,d.ok?"ok":"err");await loadConf();};
$("#b1").onclick=$("#b1skip").onclick=()=>{mark(2);checkTs();};
async function checkTs(){
  const d=await get("/api/tailscale");const act=$("#tact");act.innerHTML="";
  if(!d.installed){st("#tst","Tailscale non è installato su questo computer.","err");
    act.innerHTML=`<a class="btn pri" href="${d.download}" target="_blank" rel="noopener">Scarica Tailscale</a><button id="tre">Ricontrolla</button>`;
    $("#tre").onclick=checkTs;return;}
  if(d.state==="Running"){st("#tst",`attivo ✓ ${d.name||""}`,"ok");if(step===2){mark(3);waitPc();}return;}
  const up=d.up||{};
  if(up.login_url||d.auth_url){const u=up.login_url||d.auth_url;st("#tst","Accedi con il tuo account Tailscale per collegare questo computer:","warn");
    act.innerHTML=`<a class="btn pri" href="${u}" target="_blank" rel="noopener">Accedi a Tailscale</a>`;}
  else if(up.hint){st("#tst",up.hint,"warn");}
  else if(up.running){st("#tst","attivazione in corso…","warn");}
  else{st("#tst",`stato: ${d.state}`,"warn");act.innerHTML=`<button class="pri" id="tup">Attiva Tailscale</button>`;
    $("#tup").onclick=async()=>{const r=await post("/api/tailscale/up");if(!r.ok)st("#tst",r.error,"err");setTimeout(checkTs,1500);};}
  setTimeout(()=>{if(step===2)checkTs();},3000);
}
async function waitPc(){
  if(!conf.url){st("#pst","manca l'indirizzo del PC: completa la prima configurazione qui sopra","err");return;}
  $("#pbar").style.display="block";tries=0;clearTimeout(pollT);
  const probe=async()=>{tries++;const d=await get("/api/pc");
    if(d.online){$("#pbar").style.display="none";st("#pst",`PC acceso ✓ (${d.host})`,"ok");ready();return;}
    st("#pst",`il PC non risponde ancora (tentativo ${tries}, ${d.error||""}). L'avvio richiede 1-3 minuti.`,tries>40?"err":"warn");
    pollT=setTimeout(probe,4000);};
  probe();
}
async function ready(){mark(4);const d=await get("/api/open");
  st("#ost","Pronto. Si apre nel browser; puoi anche installarla come app (menu del browser → Installa).","ok");
  $("#oact").innerHTML=`<a class="btn pri" href="${d.url}" target="_blank" rel="noopener">Apri V.A.B.S</a>`;
  window.open(d.url,"_blank","noopener");}
$("#blogout").onclick=async()=>{if(!confirm("Scollegare questo computer dalla tua rete Tailscale?"))return;const d=await post("/api/tailscale/logout");alert(d.ok?"Fatto: questo computer non è più nella tua rete.":"Errore: "+d.error);};
$("#bquit").onclick=async()=>{await post("/api/quit");document.body.innerHTML="<main><h1>Telecomando chiuso</h1><p class='sub'>Puoi togliere la chiavetta.</p></main>";};
loadConf().then(()=>mark(1));
</script></body></html>"""

if __name__ == "__main__":
    sys.exit(main())
