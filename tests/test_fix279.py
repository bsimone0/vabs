"""fix279 — Impostazioni in una pagina sola che scorre, ricerca dei modelli che aggiorna le impostazioni, comandi diventati pulsanti.
Modelli finti (tests/stubs.py): niente rete, nessuna chiave vera."""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import types
from pathlib import Path
from unittest import mock

from tests.test_step11 import ST, env
from tests.test_fix264 import Web

from vabs import chatgpt, collegamenti as C, diagnostics, provider_terms, scheduler, selfimprove as M, watchdog, web_tools, webui
from vabs.i18n_en import EN as EN_PC, WEB as EN
from vabs.i18n_web import catalog

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
JS = HTML[HTML.index("<script>"):]
ORDINE = ["aspetto", "lingua", "notifiche", "voce", "chat", "modelli", "collegamenti", "skill", "permessi", "lavori", "telefono", "memoria", "archivio", "privacy", "cura"]
BUONO = ("ok", "1.2 s", 1200)


def _js(prova):
    node = shutil.which("node")
    if not node: return None
    r = subprocess.run([node, "-"], input=prova, capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-900:]
    return json.loads(r.stdout)


def _groq(e, modelli, elenco, **esiti):
    """Un Groq finto già in uso: `modelli` configurati, `elenco` offerti, `esiti` = errori alla prova (nome con _ al posto di -)."""
    provider_terms.confirm_groq(e.data); e.free.attest("groq")
    os.environ["GROQ_MODELS"] = ",".join(modelli); e.router.reload()
    ST.catalog = list(elenco); ST.script.clear()
    ST.script.update({k.replace("_", "-"): v for k, v in esiti.items()})
    return lambda: next((ms for s, ms in e.router.active_providers() if s.name == "groq"), [])


def _prova(**k):
    async def probe(slot, model, timeout): return k.get(model.replace("-", "_"), BUONO)
    return mock.patch.object(M, "_probe", probe)


# ------------------------------------------------------------------ pagina
def test_pagina_unica():
    nav = HTML[(n := HTML.index('<nav id="oNav"')):HTML.index("</nav>", n)]
    assert re.findall(r'data-s="(\w+)"', nav) == ORDINE == re.findall(r'<section data-o="(\w+)"', HTML)   # i pulsanti e le parti nello stesso ordine
    assert re.findall(r"<h3>([^<]+)</h3>", nav) == ["App", "Modelli e strumenti", "Dispositivi e dati"]
    nomi = dict(re.findall(r'data-s="(\w+)">.*?<span>([^<]+)</span>', nav))
    assert dict(re.findall(r'<section data-o="(\w+)" hidden><h2 class="oh">([^<]+)</h2>', HTML)) == nomi   # ogni parte ha il suo titolo, uguale al pulsante
    assert "oBack" not in HTML and "#opts.menu" not in HTML   # niente più elenco e poi pagina
    assert re.search(r'if \(NATIVE \|\| DESKTOP_APP\) \{[^\n]*#opts \[data-o=notifiche\]\{display:none!important\}', HTML)   # nelle app le notifiche del browser non ci sono: né pulsante né parte
    assert re.search(r"#oNav\{position:sticky", HTML) and "clip-path:inset(50%)" in HTML   # di lato sempre, anche sul telefono; lì il nome resta per chi usa un lettore di schermo
    o = _js("""const el = {}, mk = q => ({style: {}, a: {}, ear: {}, textContent: "", scrollTop: 0, clientHeight: 700, scrollHeight: 3000, offsetHeight: 100, cl: new Set(), focus() {}, setAttribute(k, v) { this.a[k] = v; },
        addEventListener(t, f) { this.ear[t] = f; }, classList: null}), $ = q => { if (!el[q]) { const e = el[q] = mk(q); e.classList = {toggle(c, v) { v ? e.cl.add(c) : e.cl.delete(c); }, contains: c => e.cl.has(c)}; } return el[q]; };
      const andato = [], K = """ + json.dumps(ORDINE) + """, sez = K.map((k, i) => ({dataset: {o: k}, hidden: true, offsetHeight: 100, y: 100 + i * 400, getBoundingClientRect() { return {top: this.y - $("#opts").scrollTop}; }, scrollIntoView(x) { andato.push(k + ":" + x.behavior); }}));
      const nav = K.map(k => ({dataset: {s: k}, a: {}, setAttribute(n, v) { this.a[n] = v; }})), tasti = [], caricati = [];
      const document = {addEventListener: (t, f) => tasti.push(f), querySelector: q => sez.find(s => q.includes("=" + s.dataset.o + "]")), querySelectorAll: q => q === "#opts section" ? sez : q === "#oNav button" ? nav : []};
      const T = s => s, online = true, loadCmds = () => caricati.push("lingue"), toolsLoad = () => caricati.push("strumenti"), linksLoad = () => caricati.push("collegamenti"), skillsLoad = () => caricati.push("skill"), pasteOn = () => true, matchMedia = () => ({matches: false}); let lkWait = 0, tlWait = 0;
      """ + JS[JS.index("const OPTS = {"):JS.index("// INIZIO COLLEGAMENTI")].replace(JS[JS.index("// CERCA NELLE IMPOSTAZIONI"):JS.index("// FINE CERCA")], "const oClear = () => {};\n") + """
      const accesa = () => nav.filter(b => b.a["aria-current"]).map(b => b.dataset.s).join(), viste = () => sez.filter(s => !s.hidden).length, O = $("#opts"), out = {};
      $("#cSet").onclick(); out.apre = [viste(), accesa(), O.cl.has("solo"), $("#oT").textContent, [...caricati]];
      nav[7].onclick(); out.tocco = [accesa(), andato.slice(-1)[0]]; O.scrollTop = 500; O.ear.scroll(); out.resta = accesa(); oJump(); out.arriva = andato.slice(-1)[0];
      O.ear.wheel(); O.scrollTop = 800; O.ear.scroll(); out.scorre = accesa(); O.scrollTop = 2300; O.ear.scroll(); out.fondo = accesa(); const n = andato.length; oJump(); out.libero = andato.length - n;
      openOpts("lingua"); out.sola = [viste(), O.cl.has("solo"), $("#oT").textContent]; caricati.length = 0; openOpts("aspetto"); out.quieta = caricati.length;
      openOpts("telefono", true); out.diretta = [viste(), accesa(), andato.slice(-1)[0]];
      tasti[0]({key: "Escape", stopImmediatePropagation() {}}); out.esc = O.style.display; console.log(JSON.stringify(out));""")
    if o:
        assert o["apre"] == [15, "aspetto", False, "Impostazioni", ["lingue", "strumenti", "collegamenti", "skill"]], o
        assert o["tocco"] == ["skill", "skill:smooth"] and o["resta"] == "skill" and o["arriva"] == "skill:auto", o   # ciò che arriva dopo non sposta da dove si è andati
        assert o["scorre"] == "notifiche" and o["fondo"] == "cura" and o["libero"] == 0, o   # chi scorre da sé non viene riportato indietro
        assert o["sola"] == [1, True, "Lingua"] and o["quieta"] == 0 and o["diretta"] == [15, "telefono", "telefono:auto"] and o["esc"] == "none", o   # Aspetto e Lingua da soli, prima della password


def test_pulsanti_e_testi():
    blocco = JS[JS.index("const more = {};"):JS.index("// FINE STRUMENTI")]
    base = {"skills": [], "team": [{"name": f"n{i}", "local": i == 0, "paid": False, "models": ["m1"], "state": s} for i, s in enumerate(["ok", "wait", "off"] * 4)], "waiting": 2, "last": 1766900000, "claude": True, "screen": False, "done": {},
            "jobs": [{"name": "novita", "when": "daily 09:00", "what": "leggi", "action": "agent", "on": True, "next": "domani"}]}
    fatti = [{}, {"act": "search", "state": "attesa"}, {"act": "search", "state": "ok", "added": ["g/nuovo"], "gone": ["g/via"], "mute": ["g/muto"], "warn": ["scegli"], "lines": ["<b>riga</b>"]}, {"act": "search", "state": "ok", "added": [], "gone": [], "mute": [], "warn": [], "lines": []},
             {"act": "search", "state": "errore", "lines": ["x"]}, {"act": "order", "state": "ok", "ok": 1, "lines": []}, {"act": "order", "state": "ok", "ok": 0, "lines": []}, {"act": "health", "state": "attesa"}, {"act": "health", "state": "ok", "ok": 9, "bad": [], "lines": []},
             {"act": "health", "state": "ok", "ok": 9, "bad": ["rete: giù"], "lines": []}, {"act": "repair", "state": "ok", "ok": 2, "bad": ["b"], "ask": True, "lines": []}, {"act": "repair", "state": "ok", "ok": 0, "bad": [], "ask": False, "lines": []}]
    stati = [{**base, "done": d} for d in fatti] + [{**base, "jobs": [], "claude": None, "waiting": 0, "team": []}]
    o = _js("""const el = {}, $ = q => el[q] ||= {innerHTML: "", style: {display: "flex"}, a: {}, classList: {contains: () => false}, addEventListener(t, f) { (this.ear ||= {})[t] = f; }, setAttribute(k, v) { this.a[k] = v; }}, visti = new Set(), mandati = [], out = {};
      const T = s => (visti.add(s), s), oMsg = t => { visti.add(t); out.ultimo = t; }, oJump = () => {}, oFull = () => true, LANG = "it", PAGE = "it", linksLoad = () => { out.agg = (out.agg || 0) + 1; }, toChat = () => mandati.push("chat"), send = t => mandati.push(t);
      let timer = 0, risposta = null; const setTimeout = () => ++timer, clearTimeout = () => {}, api = async (p, b) => { if (b) mandati.push(b); return risposta; };
      const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;"), sw = (on, a) => `<button data-a="${a}"></button>`;
      """ + JS[JS.index("const OLD_SRV = "):JS.index("const plan = p =>")] + blocco + "const S = " + json.dumps(stati) + """, html = [], tutto = () => ["#mdBox", "#jbBox", "#cuBox"].map(q => $(q).innerHTML).join("\\n");
      const tocca = (q, a, n, on) => $(q).ear.click({target: {closest: s => s === "[data-a]" ? {dataset: {a}, getAttribute: () => String(!!on)} : n ? {dataset: {n}} : null}});
      (async () => { for (const s of S) for (const n of ["", "novita"]) { tl = s; tlOpen = tlArm = n; toolsPaint(); html.push(tutto()); }
      out.html = html.join("\\n"); out.ferma = (tl = S[1], toolsPaint(), $("#mdBox").innerHTML.match(/ disabled/g).length);
      tl = null; toolsTake(S[1]); out.chiede = timer; toolsTake(S[2]); out.poi = [timer, out.agg, out.ultimo];   // finita la ricerca si rileggono i collegamenti e non si chiede più niente
      risposta = S[0]; tlOpen = tlArm = ""; tocca("#jbBox", "job_remove", "novita"); out.armato = mandati.length; tocca("#jbBox", "job_remove", "novita"); tocca("#jbBox", "job", "novita", true); tl = S[0]; tocca("#mdBox", "claude"); tocca("#mdBox", "search"); tocca("#cuBox", "ask"); $("#cScreen").onclick();
      out.mandati = [...mandati]; out.schermo = out.ultimo;
      tl = null; risposta = {status: 404}; await toolsLoad(); out.vecchio = ["#mdBox", "#jbBox", "#cuBox"].map(q => $(q).innerHTML); $("#cScreen").onclick(); out.nonso = out.ultimo; risposta = S[0]; tocca("#cuBox", "reload"); await 0; await 0; await 0; out.torna = !!tl && !$("#cuBox").innerHTML.includes("aggiornando");
      await skillsLoad(); risposta = {status: 404}; await skillsLoad(); out.vecchio.push($("#skBox").innerHTML); console.log(JSON.stringify({...out, visti: [...visti]})); })();""")
    if not o: return
    assert "<b>riga" not in o["html"] and "&lt;b>riga" in o["html"] and o["ferma"] == 3, o["ferma"]
    assert o["chiede"] == 1 and o["poi"] == [1, 1, "finito"], o["poi"]
    assert o["armato"] == 0 and o["mandati"] == [{"act": "job_remove", "name": "novita"}, {"act": "job_off", "name": "novita"}, {"act": "claude", "on": False}, {"act": "search", "name": ""}, "chat", "/ripara"], o["mandati"]
    assert all("si sta aggiornando" in x and 'data-a="reload"' in x for x in o["vecchio"]) and len(o["vecchio"]) == 4 and "si sta aggiornando" in o["nonso"] and o["torna"], o["vecchio"]   # programma ancora vecchio (visto dall'utente): ogni parte dice cosa fare, nessuna resta vuota
    assert "se è un dispositivo principale" in o["schermo"]   # da qui no: dice da dove si può (fix280)
    h = re.sub(r'<(\w+)[^>]*class="ct"[^>]*>.*?</\1>', "", o["html"], flags=re.S)
    testi = {t.strip() for t in re.findall(r">([^<>]+)<", h)} | set(o["visti"])
    testi = {t for t in testi if re.search(r"[A-Za-zÈè]{3}", t) and not re.search(r"^(\d|Riparati: \d|Tutto a posto: \d|Mostra le altre \d|m1|trova quelli.* · )", t)}
    assert len(testi) > 35, sorted(testi)
    detti = set(re.findall(r'(?:ValueError|"error":|return) ?\(?"([^"{]{12,})"', (ROOT / "vabs/web_tools.py").read_text(encoding="utf-8"))) - {"solo admin", "serve una POST", "richiesta sconosciuta"}
    for lang, cat in [("en", EN)] + [(x, catalog(x)) for x in ("es", "fr", "de", "pt")]:
        assert not (miss := [t for t in testi | detti | {web_tools.BUSY, "avviato: lo trovi fra le chat quando finisce", "lavoro eliminato"} if t not in cat]), (lang, miss)


# ------------------------------------------------------------------ ricerca dei modelli
def test_la_ricerca_aggiorna():
    from vabs.commands import Commands
    with env() as e:
        ora = _groq(e, ["vecchio", "tiene"], ["tiene", "nuovo-buono", "nuovo-lento", "whisper-large"], vecchio=ST.openai.NotFoundError("gone"))
        cmd = Commands(type("A", (), {})(), e.router, None, e.free, None, e.data, e.root)
        with _prova(nuovo_lento=("lento", "31 s", 31000)):
            r = asyncio.run(cmd._c_maintain("prova")).text
            assert ora() == ["vecchio", "tiene"] and "Impostazioni → Modelli" in r, r   # «prova» guarda soltanto
            r = asyncio.run(cmd._c_maintain("")).text
            assert ora() == ["tiene", "nuovo-buono"] and "vecchio tolto" in r, (ora(), r)   # il comando da solo aggiorna, come chiesto
            assert e.free.refresh() == []


def test_un_guasto_non_cambia_i_modelli():
    with env() as e, _prova():
        ora = _groq(e, ["guasto", "limite", "nascosto", "sano"], ["guasto", "limite", "sano"], guasto=ST.openai.APIConnectionError("rete"), limite=ST.openai.RateLimitError("429 daily"))
        r = "\n".join(asyncio.run(M.maintain(e.router, e.free, apply=True, data=e.data)))
        assert ora() == ["guasto", "limite", "nascosto", "sano"] and "lo lascio" in r, (ora(), r)   # «nascosto»: non è nell'elenco ma risponde, quindi funziona
        ST.script["nascosto"] = ST.openai.APIConnectionError("rete")   # fix281: fuori elenco e un guasto momentaneo: resta, o non tornerebbe più
        r = "\n".join(asyncio.run(M.maintain(e.router, e.free, apply=True, data=e.data)))
        assert ora() == ["guasto", "limite", "nascosto", "sano"], (ora(), r)
        asyncio.run(M.apply_models(e.router, e.free, "groq", ["guasto", "limite", "nascosto", "sano", "sano", "guasto"]))
        assert ora() == ["guasto", "limite", "nascosto", "sano"], ora()   # mai doppi
        with mock.patch.object(provider_terms, "groq_ok", lambda *a: False):   # condizioni non confermate: la frase «saltato: …» non è il nome di un modello
            r = "\n".join(asyncio.run(M.maintain(e.router, e.free, apply=True, data=e.data)))
        assert ora() == ["guasto", "limite", "nascosto", "sano"] and "⊘ groq/sano" in r and "✗" not in r, r


def test_non_piu_di_otto():
    with env() as e, _prova():
        ora = _groq(e, [f"m{i}" for i in range(7)], [f"m{i}" for i in range(7)] + ["n1", "n2", "n3"])
        r = "\n".join(asyncio.run(M.maintain(e.router, e.free, apply=True, data=e.data)))
        assert len(ora()) == M.TEAM_MAX == 8 and "buoni ma non aggiunti" in r, (ora(), r)


def test_elenchi_dei_collegamenti():
    """La ricerca aggiorna l'elenco da cui sceglie l'utente; modello, piano, spesa e interruttore restano come li ha messi lui."""
    with env() as e:
        rec = {"plan": "paid", "source": "utente", "on": True, "spend": True, "model": "gpt-a", "models": ["gpt-a", "gpt-b"], "limit": 7}
        C._save({"openai": rec, "xai": {**rec, "removed": True}}, e.data)
        r = C.refresh_models({"openai": ["gpt-a", "gpt-c", "text-embedding-3"], "xai": ["z"], "groq": ["y"]}, e.data)
        assert C.load(e.data)["openai"] == {**rec, "models": ["gpt-a", "gpt-c"]} and C.load(e.data)["xai"]["models"] == ["gpt-a", "gpt-b"] and r == ["OpenAI (API): elenco dei modelli aggiornato, 1 nuovi"], r
        r = C.refresh_models({"openai": ["gpt-c"]}, e.data)
        assert C.load(e.data)["openai"]["model"] == "gpt-a" and r[-1].startswith("! OpenAI") and not C.refresh_models({"openai": []}, e.data), r
        assert chatgpt.refresh_models(e.data) == []   # non collegato: nessuna richiesta
        conto = {"client_id": "c", "refresh_token": "r", "scopes": [chatgpt.PLAN_SCOPE], "model": "g1", "models": ["g1"]}; chatgpt._save(conto, e.data)
        with mock.patch.object(chatgpt, "access_token", lambda data=None: "t"), mock.patch.object(chatgpt, "list_models", lambda a: ["g2"]):
            r = chatgpt.refresh_models(e.data)
        assert chatgpt.load(e.data) == {**conto, "models": ["g2"]} and "g1" in r[-1], r
        def giu(a): raise chatgpt.ChatGPTError("503")
        with mock.patch.object(chatgpt, "access_token", lambda data=None: "t"), mock.patch.object(chatgpt, "list_models", giu), mock.patch.object(chatgpt.httpx, "HTTPError", OSError, create=True):
            assert "non disponibile" in chatgpt.refresh_models(e.data)[0] and chatgpt.load(e.data)["models"] == ["g2"]


# ------------------------------------------------------------------ server
def test_api_tools():
    async def go(e):
        w = Web(e); w.srv.router = w.cmds.router = e.router
        T = lambda **b: w.req("POST", "/api/tools", b)
        async def fine():
            await w.srv.care_task; return (await w.req("GET", "/api/tools"))[1]["done"]
        c, r = await w.req("GET", "/api/tools"); assert c == 200 and r["team"][0]["models"] == ["vecchio", "tiene"] and r["done"] == {} and r["claude"] is None and not r["screen"], r
        w.srv.last = time.monotonic() - 9999
        c, r = await T(act="search"); assert c == 200 and r["done"]["state"] == "attesa" and w.srv.idle_for() == 0, r   # il servizio non si spegne a metà ricerca
        assert (await T(act="health"))[0] == 400
        d = await fine(); assert d["state"] == "ok" and d["added"] == ["groq/nuovo"] and d["gone"] == ["groq/vecchio"] and d["mute"] == [], d
        w.srv.last = time.monotonic() - 9999; assert w.srv.idle_for() > 9000
        assert (await w.req("GET", "/api/tools"))[1]["team"][0]["models"] == ["tiene", "nuovo"]
        w.srv.task = asyncio.create_task(asyncio.sleep(9))   # mentre V.A.B.S risponde i modelli non si toccano, il controllo di salute sì
        for a in ("search", "order", "repair", "claude"): c, r = await T(act=a); assert (c, r["error"]) == (400, web_tools.BUSY), a
        w.srv.task.cancel(); w.srv.task = None
        w.srv.bg = types.SimpleNamespace(running=lambda: [1], jobs=[])   # fix281: anche mentre lavora in background
        for a in ("search", "screen_on"): assert (await T(act=a))[1]["error"] == web_tools.BUSY, a
        w.srv.bg = None
        with mock.patch.object(diagnostics, "run_all", mock.AsyncMock(return_value=[diagnostics.Check("rete", diagnostics.OK, "ok"), diagnostics.Check("voce", diagnostics.WARN, "parola " * 60)])):
            await T(act="health"); d = await fine(); assert d["ok"] == 1 and len(d["bad"][0]) < 175 and d["bad"][0].endswith("…") and len(d["lines"]) == 2, d
        with mock.patch.object(watchdog, "run", mock.AsyncMock(return_value=watchdog.Report(fixed=["a"], problems=[f"{Path.home()}/x rotto"]))):
            await T(act="repair"); d = await fine(); assert d["ok"] == 1 and str(Path.home()) not in d["bad"][0] and d["ask"] is True, d
        with mock.patch.object(watchdog, "run", mock.AsyncMock(side_effect=RuntimeError("boh"))):
            await T(act="repair"); d = await fine(); assert d["state"] == "errore" and "boh" in d["lines"][0], d
        await T(act="order"); d = await fine(); assert d["state"] == "ok" and d["ok"] == 0, d
        for s in e.router.slots: s.cooldown_until = time.monotonic() + 99
        c, r = await w.req("GET", "/api/tools"); assert r["waiting"] == 2 and r["team"][0]["state"] == "wait"
        c, r = await T(act="retry"); assert r["waiting"] == 0 and r["team"][0]["state"] == "ok" and r["text"], r
        w.cmds.jobs.add(scheduler.Job("novita", "daily 09:00", "leggi")); fatto = []
        with mock.patch.object(scheduler, "next_runs", lambda: {"novita": "domani"}), mock.patch.object(scheduler, "uninstall", lambda n: fatto.append(n) or ["✓"]), mock.patch.object(scheduler, "install", lambda j: ["✗ systemd non c'è"]):
            c, r = await w.req("GET", "/api/tools"); assert r["jobs"] == [{"name": "novita", "when": "daily 09:00", "what": "leggi", "action": "agent", "write": False, "on": True, "next": "domani"}], r
            c, r = await T(act="job_off", name="novita"); assert c == 200 and not r["jobs"][0]["on"] and fatto == ["novita"], r
            c, r = await T(act="job_on", name="novita"); assert c == 400 and "systemd" in r["error"], r   # se non riesce lo dice
            assert not w.cmds.jobs.get("novita").enabled   # fix281: e non lo mostra acceso
            with mock.patch.object(scheduler, "install", lambda j: ["unità scritte", "ATTENZIONE: attivazione non riuscita (bus)"]):
                c, r = await T(act="job_on", name="novita"); assert c == 400 and "non riuscita" in r["error"] and not w.cmds.jobs.get("novita").enabled, r
            assert (await T(act="job_run", name="altro"))[0] == 400
            c, r = await T(act="job_remove", name="novita"); assert r["jobs"] == [] and r["text"] == "lavoro eliminato", r
        (e.data / "screen_on").write_text("1")
        with mock.patch.dict(os.environ): os.environ.pop("VABS_SCREEN", None); assert (await w.req("GET", "/api/tools"))[1]["screen"] is True and (await T(act="screen_off"))[1]["screen"] is False
        for a in ("screen_on", "", "rm"): assert (await T(act=a))[0] == 400 and not (e.data / "screen_on").exists(), a
        type(w.fc).available = True
        try:
            w.fc.enabled = False; w.fc.set_enabled = lambda on: setattr(w.fc, "enabled", on)
            c, r = await T(act="claude", on=True); assert r["claude"] is True, r
        finally: del type(w.fc).available
        assert (await w.req("PUT", "/api/tools", {}))[0] == 405 and (await w.req("GET", "/api/tools", cookie=w.ck))[0] == 403 and (await w.req("POST", "/api/tools", {"act": "retry"}, cookie=w.ck))[0] == 403   # chi ha l'app ma non la password: no
    with env() as e, _prova():
        _groq(e, ["vecchio", "tiene"], ["tiene", "nuovo"], vecchio=ST.openai.NotFoundError("gone"))
        asyncio.run(go(e))


# ------------------------------------------------------------------ comandi
def test_elenco_dei_comandi_piu_corto():
    tutti, scritti = [c.split()[0] for c, _ in webui.web_rows()], [c.split()[0] for c, _ in webui.web_typed()]
    con_pulsante = [c for cs in webui.WEB_BUTTONS.values() for c in cs]
    assert set(con_pulsante) <= set(tutti) and not set(con_pulsante) & set(scritti) and set(con_pulsante) | set(scritti) == set(tutti)   # nessuno sparisce: o si scrive o ha un pulsante
    assert len(scritti) <= 8 < 20 < len(con_pulsante) and len(con_pulsante) == len(set(con_pulsante)), scritti
    aiuto = webui.help_text(); assert all(f"`{c}" in aiuto for c in tutti), aiuto   # /help dice dove sono finiti
    titoli = set(re.findall(r'<h2 class="oh">([^<]+)</h2>', HTML))
    assert all(p.split(" → ")[1] in titoli for p in webui.WEB_BUTTONS if p.startswith("Impostazioni")) and all(p in EN_PC for p in webui.WEB_BUTTONS)
    assert "web_typed()]" in (ROOT / "vabs/webui.py").read_text(encoding="utf-8")


if __name__ == "__main__":
    tests = [(k, f) for k, f in list(globals().items()) if k.startswith("test_") and callable(f)]
    ok = 0
    for k, f in tests:
        try:
            f(); ok += 1
            print("  PASS ", k)
        except Exception:
            traceback.print_exc(); print("  FAIL ", k)
    print(f"test_fix279: {ok}/{len(tests)} OK")
    sys.exit(0 if ok == len(tests) else 1)
