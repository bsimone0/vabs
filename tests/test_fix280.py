"""fix280 — Il servizio dell'app si riavvia da solo quando il suo codice cambia, e il controllo dello schermo si accende anche
dall'app, ma solo da un dispositivo principale aperto su questo PC. Niente rete, nessun riavvio vero."""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest import mock

from tests.test_step11 import env
from tests.test_fix20 import req
from tests.test_fix264 import Web

from vabs import devices, renew, screen, web_links, web_tools
from vabs.i18n_en import EN as EN_PC, WEB as EN
from vabs.i18n_web import catalog

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
DID = "a1a1a1a1a1a1a1a1"
QUI = {"host": "127.0.0.1:8765"}


def _casa(t):
    h = Path(t); (h / "vabs/web_static").mkdir(parents=True)
    for f, x in (("main.py", "a = 1\n"), ("vabs/uno.py", "b = 1\n"), ("vabs/web_static/index.html", "<p>")): (h / f).write_text(x)
    return h


def _tempo(p, x): os.utime(p, (x, x))


# ------------------------------------------------------------------ il codice è cambiato?
def test_quando_il_codice_e_nuovo():
    with tempfile.TemporaryDirectory() as t:
        h = _casa(t); r = renew.Renewer(h, renew.snapshot(h)); assert r.changed() == "" == r.changed()
        (h / "providers.json").write_text("{}"); (h / ".env").write_text("X=1"); (h / "vabs/__pycache__").mkdir(); (h / "vabs/__pycache__/x.py").write_text("")
        assert r.changed() == "" == r.changed()   # impostazioni, chiavi e cache non sono codice: la ricerca dei modelli non deve riavviare niente
        _tempo(h / "main.py", 1000); assert r.changed() == "" == r.changed() and r.stat == renew._look(h)   # solo la data: stesso codice
        for f in ("vabs/uno.py", "vabs/web_static/index.html", "main.py"):
            r = renew.Renewer(h, renew.snapshot(h)); (h / f).write_text("nuovo " + f)
            assert r.changed() == "" and (m := r.changed()) and m == r.changed(), f   # deve restare fermo un giro
        (h / "vabs/due.py").write_text("c = 1\n"); assert r.changed() == ""
        (h / "vabs/due.py").write_text("c = 22\n"); assert r.changed() == "" and r.changed()   # si muoveva ancora
        (h / "vabs/due.py").unlink(); (h / "main.py").unlink(); assert r.changed() == ""   # copia a metà: si aspetta
    assert renew.BORN[1] and any(Path(p).as_posix().endswith("vabs/renew.py") for p in renew.BORN[0])
    main = (ROOT / "main.py").read_text(encoding="utf-8"); assert main.index("from vabs import renew") < main.index("from vabs.agent import")   # l'impronta si prende prima di caricare il resto


class _Srv:
    def __init__(self):
        self.lavora, self.acted, self.held, self.detto = False, time.monotonic() - 999, 0.0, []
        self.guests = type("G", (), {"tasks": {}})(); self.hub = type("H", (), {"push": lambda s, k, text: self.detto.append(text)})()

    def working(self): return self.lavora


def test_riavvio_solo_da_fermo_e_se_parte():
    async def go():
        with tempfile.TemporaryDirectory() as t:
            h = _casa(t); prove, esito, volte = [], [True], [0]
            async def prova(home): prove.append(home); return esito[0]
            def nuovo():
                r = renew.Renewer(h, renew.snapshot(h), prova); volte.append(0); (h / "main.py").write_text("a = 1\n" * len(volte)); prove.clear(); return r   # lunghezza diversa: due scritture nello stesso istante hanno la stessa data
            r, s = nuovo(), _Srv(); assert not await r.ready(s) and not prove and await r.ready(s) and len(prove) == 1
            attesa = asyncio.create_task(asyncio.sleep(9))
            for nome, metti in {"lavora": lambda s: setattr(s, "lavora", True), "appena usato": lambda s: setattr(s, "acted", time.monotonic() - 5), "bozza": lambda s: setattr(s, "held", time.monotonic() + 5),
                                "ospite": lambda s: s.guests.tasks.update(x=attesa)}.items():
                r, s = nuovo(), _Srv(); metti(s); assert not await r.ready(s) and not await r.ready(s) and not prove, nome
            attesa.cancel()
            r, s = nuovo(), _Srv(); await r.ready(s)
            with mock.patch.dict(web_links._login, state="attesa"): assert not await r.ready(s) and not prove   # sta accedendo a ChatGPT
            # il codice nuovo non parte: resta acceso quello vecchio, lo dice una volta, riprova di rado
            r, s = nuovo(), _Srv(); esito[0] = False; await r.ready(s)
            assert not await r.ready(s) and len(prove) == 1 and s.detto == [] and not await r.ready(s) and len(prove) == 1
            for giro in (2, 3): r.again = 0; assert not await r.ready(s) and len(prove) == giro and s.detto == [renew.FAILED]
            assert r.again - time.monotonic() > 3000
            esito[0] = True; (h / "main.py").write_text("corretto\n"); await r.ready(s); assert await r.ready(s)   # corretto: subito, senza aspettare
            # durante i controlli arriva un messaggio, o altro codice
            for metti in (lambda s: setattr(s, "acted", time.monotonic()), lambda s: (h / "vabs/uno.py").write_text(str(time.monotonic_ns()))):
                r, s = nuovo(), _Srv()
                async def lenta(home): metti(s); return True
                r.probe = lenta; await r.ready(s); assert not await r.ready(s)
    asyncio.run(go())


def test_controlli_veri_sul_codice_nuovo():
    """Il processo a parte: passa con uscita 0, non passa con un errore, e non resta appeso."""
    async def go():
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, XDG_DATA_HOME=t + "/dati"):   # fix293: la prova copia i dati, mai quelli veri
            h = _casa(t); ok = ("import os, sys\nassert os.environ['VABS_OLLAMA_AUTOSTART'] == 'off'\nif sys.argv[1:] == ['--controlli']: sys.exit(0)\n"
                                "assert sys.argv[1:] == ['--web', '--web-port', '0'] and 'vabs-prova-' in os.environ['XDG_DATA_HOME']\n")
            serve = ok + ("from http.server import *\nclass H(BaseHTTPRequestHandler):\n    def do_GET(self):\n        self.send_response(CODICE); self.end_headers(); self.wfile.write(b'<script>')\n"
                          "s = HTTPServer(('127.0.0.1', 0), H); print(f'in ascolto su http://127.0.0.1:{s.server_port}'); s.serve_forever()\n")
            # fix281: i controlli passano ma il server non si accende, o si accende e non dà la pagina: resta quello di prima
            for testo, atteso in ((serve.replace("CODICE", "200"), True), (serve.replace("CODICE", "500"), False), (ok + "sys.exit(1)\n", False), ("def rotto(:\n", False), ("import sys\nsys.exit(2)\n", False)):
                (h / "main.py").write_text(testo); assert await renew._probe(h) is atteso, testo
            (h / "main.py").write_text("import time\ntime.sleep(60)\n")
            with mock.patch.object(renew, "CHECK_MAX", 0.5): t0 = time.monotonic(); assert not await renew._probe(h) and time.monotonic() - t0 < 10
    asyncio.run(go())


# ------------------------------------------------------------------ la chat continua
def test_la_stessa_chat_dopo_il_riavvio():
    async def go(e):
        w = Web(e); await w.kind("code"); chat = await w.say("il mio colore è il verde"); w.tb.mode = "strict"; prima = list(w.ag.transcript)
        f = e.data / renew.BACK
        def riparti(): w.st.release(w.ag.session.id); w.start()
        renew.leave(w.srv); assert f.stat().st_mode & 0o077 == 0 or os.name == "nt"; assert "verde" not in f.read_text()
        riparti(); assert w.ag.session.id != chat
        await renew.back(w.srv); ev = w.hub.events
        assert w.ag.session.id == chat and list(w.ag.transcript) == prima and w.tb.mode == "strict" and not f.exists(), ev
        assert ev[0]["type"] == "cleared" and any("verde" in e.get("text", "") for e in ev) and [x["text"] for x in ev if x["type"] in ("notice", "command")] == [renew.DONE], ev
        riparti(); await renew.back(w.srv); assert w.ag.session.id != chat and not w.hub.events   # una volta sola: poi si comincia da capo, come sempre
        await w.say("altro"); w.tb.mode = "auto"; renew.leave(w.srv); riparti(); await renew.back(w.srv)
        assert w.tb.mode != "auto" and w.hub.events[-1]["text"] == renew.AUTO_OFF   # le conferme tolte non tornano da sole
        for testo in (json.dumps({"at": time.time() - renew.BACK_MAX - 1, "chat": chat, "mode": "strict"}), json.dumps({"at": time.time() + 999, "chat": chat}), "[]", "{rotto", '{"at": "x"}', '{"at": null}'):
            riparti(); f.write_text(testo); await renew.back(w.srv); assert w.ag.session.id != chat and w.tb.mode != "strict", testo
        riparti(); f.write_text(json.dumps({"at": time.time(), "chat": "../../etc", "cwd": "/etc", "mode": "boh"})); await renew.back(w.srv); assert w.ag.cwd == w.base and w.tb.mode != "boh"
        riparti(); await w.kind("chat"); solo = await w.say("ciao, solo due parole"); renew.leave(w.srv); riparti(); w.srv.back_to_kind(); await renew.back(w.srv); assert (w.ag.session.id, w.ag.kind) == (solo, "chat")   # anche una Chat torna Chat
        riparti(); await w.kind("code"); await w.srv._folder("sito"); renew.leave(w.srv); riparti(); assert w.ag.cwd == w.base; await renew.back(w.srv); assert w.ag.cwd == w.base / "sito"   # chat vuota: almeno la cartella
    with env() as e: asyncio.run(go(e))


def test_chi_aspetta_e_chi_scrive():
    async def go(e):
        w = Web(e); s = w.srv; s.acted = s.held = 0.0
        assert (await w.req("GET", "/api/events?since=0&wait=0"))[0] == 200 and s.acted == 0 == s.held   # la pagina aperta che chiede novità non è «qualcuno che la usa»
        await w.req("GET", "/api/events?since=0&wait=0&hold=1", cookie=w.ck); assert s.held == 0   # solo admin può farlo aspettare
        await w.req("GET", "/api/events?since=0&wait=0&hold=1"); assert 20 < s.held - time.monotonic() < 40 and not renew.quiet(s)
        await w.req("GET", "/api/tools"); assert time.monotonic() - s.acted < 5
        s.acted = s.held = 0.0; assert renew.quiet(s)
        lunga = asyncio.create_task(w.req("GET", f"/api/events?since={w.hub.seq}&wait=25")); await asyncio.sleep(0.05); assert not lunga.done()
        t0 = time.monotonic(); w.hub.close(); assert (await lunga)[0] == 200 and time.monotonic() - t0 < 2   # si risponde subito a chi aspetta
    with env() as e: asyncio.run(go(e))
    src = (ROOT / "vabs/webui.py").read_text(encoding="utf-8")
    assert "renew.Renewer() if sock is not None and idle_min > 0 else None" in src and src.index("srv.server.close()   # prima") < src.index("hub.close()\n")
    assert src.index("await renew.back(srv)") < src.index("real = await srv.start(")


# ------------------------------------------------------------------ schermo
def test_schermo_solo_dal_pc_e_da_un_principale():
    async def go(e):
        w = Web(e); w.srv.router = w.cmds.router = e.router; acceso = lambda: (e.data / "screen_on").exists()
        async def T(h, act="screen_on", cookie=None):
            q = req("POST", "/api/tools", {"act": act}, cookie=cookie or w.admin); q.headers.update(h); s, x, r = await w.srv.handle(q); return int(s[:3]), json.loads(r) if x.get("Content-Type", "").startswith("application/json") else r
        assert (await T(QUI)) == (400, {"error": web_tools.SCREEN_NO}) and not acceso()   # fidato e admin, ma non principale
        assert devices.make_primary(e.data, DID)
        for h in ({"host": "pc.esempio.ts.net"}, {"host": "192.168.1.9:8765"}, {**QUI, "x-forwarded-for": "100.64.0.2"}, {**QUI, "tailscale-user-login": "x"}, {**QUI, "tailscale-funnel-request": "?1"}, {}):
            c, r = await T(h); assert c != 200 and not acceso(), h   # telefono principale, rete di casa, internet: mai
        assert (await T(QUI, cookie=w.ck))[0] == 403 and not acceso()   # principale, ma senza la password admin
        w.srv.task = asyncio.create_task(asyncio.sleep(9)); assert await T(QUI) == (400, {"error": web_tools.BUSY}) and not acceso(); w.srv.task.cancel(); w.srv.task = None   # non mentre un modello lavora
        with mock.patch.object(screen, "backend", lambda: ("x11", "")):
            c, r = await T(QUI); assert c == 200 and r["screen"] and r["screen_can"] and r["text"] == web_tools.SCREEN_ON and acceso(), r
            c, r = await T({"host": "pc.esempio.ts.net", "x-forwarded-for": "100.64.0.2"}, "screen_off"); assert c == 200 and not r["screen"] and not r["screen_can"] and not acceso(), r   # spegnerlo sì, da ovunque
        with mock.patch.object(screen, "backend", lambda: ("wayland", "")): c, r = await T(QUI); assert "NON funziona" in r["text"] and acceso(), r   # dove il blocco per le password non c'è, lo dice
        await T(QUI, "screen_off")
        with mock.patch.dict(os.environ, VABS_SCREEN="off"): c, r = await T(QUI); assert c == 400 and "VABS_SCREEN" in r["error"] and not acceso(), r
        devices.set_trust(e.data, DID, False, from_pc=True); assert (await T(QUI))[0] != 200 and not acceso()
    with env() as e, mock.patch.dict(os.environ): os.environ.pop("VABS_SCREEN", None); asyncio.run(go(e))


def test_pagina():
    riga = HTML[HTML.index('$("#cScreen").onclick'):]; riga = riga[:riga.index("6000));") + 7]; tenuta = re.search(r"const held = .*?;(?=   //)", HTML).group(0)
    for k in re.findall(r'oMsg\("([^"]+)"', riga) + [web_tools.SCREEN_NO, web_tools.SCREEN_ON, re.search(r'const OLD_SRV = "([^"]+)"', HTML).group(1), re.search(r'id="cScreen".*?<small>(.*?)</small>', HTML).group(1)]:
        assert k in EN and all(k in catalog(x) for x in ("es", "fr", "de", "pt")), k
    assert all(k in EN_PC for k in (renew.FAILED, renew.DONE, renew.AUTO_OFF, web_tools.SCREEN_ON))
    assert '${held() ? "&hold=1" : ""}' in HTML and "sessionStorage.reloadedFor !== d.ver && !held()" in HTML
    node = shutil.which("node")
    if not node: return
    r = subprocess.run([node, "-e", """const el = {"#in": {value: ""}}, $ = q => q === "#lkKey" ? el[q] : el[q] ||= {}; let tray = [], rec = null, hudOn = false, tl = null, tlErr = "", scArm = false, ora, dopo; const mandati = [], out = {};
      const oMsg = t => { ora = t; }, toolDo = b => mandati.push(b.act), setTimeout = f => { dopo = f; };
      """ + riga + tenuta + """
      const tocca = () => $("#cScreen").onclick(); tocca(); tl = {screen: false, screen_can: false}; tocca(); tocca(); out.no = [ora, mandati.length];
      tl.screen_can = true; tocca(); out.uno = [ora, mandati.length]; dopo(); tocca(); out.scaduto = mandati.length; tocca(); tl.screen = true; tocca(); out.mandati = mandati;
      const h = [held()]; el["#in"].value = " "; h.push(held()); el["#in"].value = "ciao"; h.push(held()); el["#in"].value = ""; tray = [1]; h.push(held()); tray = []; hudOn = true; h.push(held()); hudOn = false; el["#lkKey"] = {value: "k"}; h.push(held()); out.held = h;
      console.log(JSON.stringify(out));"""], capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-600:]
    o = json.loads(r.stdout); assert o["no"] == [web_tools.SCREEN_NO, 0] and "Tocca ancora" in o["uno"][0] and o["uno"][1] == 0 == o["scaduto"] and o["mandati"] == ["screen_on", "screen_off"], o
    assert o["held"] == [False, False, True, True, True, True], o


if __name__ == "__main__":
    tests = [(k, f) for k, f in list(globals().items()) if k.startswith("test_") and callable(f)]
    ok = 0
    for k, f in tests:
        try: f(); ok += 1; print("  PASS ", k)
        except Exception: traceback.print_exc(); print("  FAIL ", k)
    print(f"test_fix280: {ok}/{len(tests)} OK"); sys.exit(ok != len(tests))
