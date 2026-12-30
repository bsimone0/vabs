"""fix283 — Ricerca sul web scelta dall'utente (automatico, sempre, mai) e casella «Cerca» nelle Impostazioni. Modelli e web finti: niente rete."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import traceback
from pathlib import Path
from unittest import mock

from tests.test_step11 import FakeRouter, _agent, env, run
from tests.test_fix264 import Web
from tests.test_fix281 import _Notes, _web

from vabs import core, i18n_en, i18n_web, kinds, mcp_server, webtools
from vabs.agent import FOLLOWS
from vabs.tools import TOOL_SCHEMAS

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
JS = HTML[HTML.index("<script>"):]
LUNGA = "spiegami in dettaglio come sono andate le elezioni in Portogallo"


class _Rete:
    """Il web finto: tiene il conto di ciò che gli si chiede."""
    def __init__(self): self.chiesto = []
    def __enter__(self):
        def cerca(q, n=6): self.chiesto.append(q); return [{"title": "Risultati", "url": "https://esempio.org/voti", "snippet": "ha vinto la lista B"}]
        def pagina(u, n=0): self.chiesto.append(u); return webtools.UNTRUSTED + "testo della pagina"
        self.p = [mock.patch.object(webtools, "search", cerca), mock.patch.object(webtools, "fetch_text", pagina)]
        for p in self.p: p.start()
        return self
    def __exit__(self, *a):
        for p in reversed(self.p): p.stop()


def _router(*testi):
    class R(FakeRouter):
        visti: list = []
        async def stream(self, messages, tools=None, task="smart", **k):
            self.visti.append(([t["function"]["name"] for t in tools or []], [dict(m) for m in messages]))
            async for ev in super().stream(messages, tools, task): yield ev
    r = R([{"text": t, "finish": "stop"} for t in testi]); r.visti = []
    return r


# ------------------------------------------------------------------ mai
def test_mai_vale_nel_codice():
    with env() as e, _Notes(e.root / "vault"), _Rete() as rete:
        ag, _, _ = _agent(e, [])
        ag.tools.web = "off"
        for modo in ("strict", "normal", "auto"):
            ag.tools.mode = modo
            for nome, args in (("web_search", {"query": "x"}), ("web_fetch", {"url": "https://esempio.org"}), ("analyze_video", {"source": "https://esempio.org/v.mp4"})):
                r = run(ag.tools.execute(nome, args)); assert not r.ok and r.text == webtools.OFF_NOTE, (modo, nome, r.text)
        assert rete.chiesto == []
        ag.router = _router("rispondo con ciò che so"); run(ag.run_turn(LUNGA))
        nomi, msgs = ag.router.visti[0]
        assert nomi and not {"web_search", "web_fetch"} & set(nomi) and webtools.OFF_TURN in msgs[0]["content"]
        ag.tools.web = ""; ag.router = _router("ecco"); run(ag.run_turn(LUNGA))   # riacceso: torna tutto, e la nota sparisce
        nomi, msgs = ag.router.visti[0]
        assert {"web_search", "web_fetch"} <= set(nomi) and webtools.OFF_TURN not in msgs[0]["content"] and rete.chiesto == []
        assert run(ag.tools.execute("web_search", {"query": "x"})).ok
        assert webtools.TOOLS <= {t["function"]["name"] for t in TOOL_SCHEMAS}


def test_mai_vale_per_claude_e_per_la_squadra():
    with env() as e, _Notes(e.root / "vault"):
        w = Web(e); p = core.Perms.of(w.tb)
        for modo in ("normal", "auto"):
            w.tb.mode = modo; w.tb.web = ""
            for x in ("mcp__vabs__cerca_web", "mcp__vabs__leggi_pagina"): assert run(core.decide(p, x, {"query": "x"}))[0], x
            assert run(core.decide_full(p, "mcp__vabs__delega", {"compito": "leggi"}))[2] is None
            w.tb.web = "off"   # a sessione già aperta: vale dalla chiamata dopo
            for x in core.WEB_TOOLS: assert run(core.decide(p, x, {"query": "x"})) == (False, webtools.OFF_NOTE), x
            ok, _, inp = run(core.decide_full(p, "mcp__vabs__delega", {"compito": "leggi"}))
            assert ok and inp == {"compito": "leggi", "senza_web": True}
        for t in mcp_server.TOOLS:
            if t["name"] == "delega": assert "senza_web" in t["inputSchema"]["properties"]


def test_la_squadra_senza_web():
    from tests.test_fix240 import _team
    from vabs import agent
    visti = []
    async def turno(self, testo): visti.append(self.tools.web); self.last_reply = "ok"
    with env() as e, mock.patch.object(agent.Agent, "run_turn", turno):
        team = _team(Path(tempfile.mkdtemp()), e.router)
        run(team.delega("leggi", senza_web=True)); run(team.delega("leggi"))
    assert visti == ["off", ""], visti


# ------------------------------------------------------------------ sempre
def test_sempre_cerca_prima():
    with env() as e, _Notes(e.root / "vault"), _Rete() as rete:
        ag, _, _ = _agent(e, []); ag.tools.web = "on"
        ag.router = _router("ha vinto la lista B (esempio.org)", "domani si riunisce il parlamento", "sole", "ciao!")
        run(ag.run_turn(LUNGA))
        assert rete.chiesto == [LUNGA]
        _, msgs = ag.router.visti[0]
        assert msgs[-1]["role"] == "tool" and "lista B" in msgs[-1]["content"] and webtools.UNTRUSTED.strip() in msgs[-1]["content"]   # stesse cautele di una ricerca chiesta dal modello
        run(ag.run_turn("e domani?")); assert rete.chiesto[-1] == LUNGA + " e domani?"   # un seguito breve porta con sé la domanda
        run(ag.run_turn("meteo Roma")); assert rete.chiesto[-1] == "meteo Roma"   # breve ma nuova: la domanda di prima non esce, e non sporca la ricerca
        for x in ("perché?", "e a Milano", "what about Rome?", "y mañana?", "et demain ?", "wann?", "E quando?", "E?", "¿Cómo?", "Combien ?", "Por quê?", "wie viel?", "ed ora?"): assert FOLLOWS.match(x), x
        for x in ("meteo Roma", "prezzo oro oggi", "elezioni Portogallo", "Euro 2028", "news today", "quanto costa iPhone", "Ed Sheeran concerti"): assert not FOLLOWS.match(x), x
        n = len(rete.chiesto); run(ag.run_turn("ciao")); assert len(rete.chiesto) == n and not ag._web_first("continua")
        assert not ag.is_chat("meteo Roma") and ag.is_chat("ciao")   # breve ma da cercare: servono gli strumenti
        assert ag._web_first(LUNGA) and not ag._web_first(LUNGA + kinds.VOICE_NOTE)   # a voce conta la velocità
        for x in ("unattended", "guest", "delegated", "_offline"):
            with mock.patch.object(ag, x, True, create=True): assert not ag._web_first(LUNGA), x
        assert "[allegato" not in ag._web_query("cosa dice [allegato: allegati/1/a.pdf] sul bilancio di oggi?")
        ag.tools.web = ""; assert not ag._web_first(LUNGA)


def test_sempre_non_manda_fuori_segreti():
    with env() as e, _Notes(e.root / "vault"), _Rete() as rete:
        ag, _, _ = _agent(e, []); ag.tools.web = "on"
        ag.router = ag.tools.router = _router("non posso cercarlo così")
        run(ag.run_turn("controlla per favore se questa chiave funziona ancora: gsk_" + "a1B2c3D4e5" * 5))
        assert rete.chiesto == [] and "dati sensibili" in ag.router.visti[0][1][-1]["content"]


def test_haiku_non_boccia_cio_che_viene_dal_web():
    def rotto(q, n=6): raise webtools.WebError("bloccato")
    with env() as e, _Notes(e.root / "vault"), _Rete() as rete:
        for scelta, atteso in (("on", []), ("", [LUNGA]), ("on", [LUNGA])):   # senza ricerca, o se non riesce, il controllo resta
            if scelta and atteso: rete.p.append(mock.patch.object(webtools, "search", rotto)); rete.p[-1].start()
            ag, _, _ = _agent(e, []); ag.tools.web = scelta; ag.router = _router("ha vinto la lista B")
            visto = []
            async def rivedi(testo): visto.append(testo)
            async def smista(testo, hard): ag._review_q = testo; return "free", None, "", None
            with mock.patch.object(ag, "_review_free", rivedi), mock.patch.object(ag, "_core_on", lambda: True), mock.patch.object(ag, "_core_route", smista):
                run(ag.run_turn(LUNGA))
            assert visto == atteso, (scelta, visto)


def test_claude_riceve_la_scelta():
    with env() as e, _Notes(e.root / "vault"):
        w = Web(e); avuto = []
        async def ask(prompt, ui, redact=None, effort=None, model=None): avuto.append(prompt); return core.Outcome(True, "ecco")
        w.fc.ask = ask
        for scelta, testo, nota in (("", LUNGA, ""), ("on", LUNGA, webtools.ON_TURN), ("off", LUNGA, webtools.OFF_TURN),
                                    ("on", LUNGA + kinds.VOICE_NOTE, ""), ("off", LUNGA + kinds.VOICE_NOTE, webtools.OFF_TURN)):
            w.tb.web = scelta; run(w.ag._via_core(testo))
            assert (webtools.ON_TURN in avuto[-1], webtools.OFF_TURN in avuto[-1]) == (nota == webtools.ON_TURN, nota == webtools.OFF_TURN), (scelta, avuto[-1][:200])


# ------------------------------------------------------------------ app
def test_scelta_dall_app():
    with env() as e, _Notes(e.root / "vault"):
        w = _web(e)

        async def go():
            assert (await w.req("GET", "/api/kind"))[1]["web"] == "" == (await w.req("GET", "/api/state"))[1]["web"]
            assert (await w.req("POST", "/api/tools", {"act": "web", "level": "forse"}))[0] == 400
            assert (await w.req("POST", "/api/tools", {"act": "web"}))[0] == 400
            assert (await w.req("POST", "/api/tools", {"act": "web", "level": "off"}, cookie=w.ck))[0] == 403 and w.tb.web == ""   # senza password no
            assert (await w.req("POST", "/api/tools", {"act": "web", "level": "off"}))[0] == 200
            assert (await w.req("GET", "/api/state"))[1]["web"] == "off" == w.tb.web and w.ag.think == ""
        run(go())
        w.start(); assert w.tb.web == ""; w.srv.back_to_kind(); assert w.tb.web == "off"   # resta dopo un riavvio
        (e.data / "web_search").write_text("boh"); w.srv.back_to_kind(); assert w.tb.web == ""
    src = (ROOT / "vabs/webui.py").read_text(encoding="utf-8")
    assert "tb.web = toolbox.web" in src   # anche i lavori in background partiti da qui


def test_pagina():
    for x in ('id="kWeb"', 'id="oQ"', 'id="oRes"'): assert HTML.count(x) == 1, x
    # fix285, scelta dell'utente: la X nell'angolo della finestra, «Cerca» sotto il titolo e larga quanto la pagina; le ancore tengono conto della riga in più
    assert "#oClose{position:absolute;" in HTML and "#opts:not(.solo) .top h2{flex:1 0 100%" in HTML and "#opts .top .find{flex:1;" in HTML and "asking" not in HTML
    assert HTML.count("+ var(--oh) + env(safe-area-inset-top)") == 3 and "- var(--oh) - env(safe-area-inset-top)" in HTML
    assert "#opts:not(.solo){padding:0 max(12px,env(safe-area-inset-right))" in HTML   # iPhone di traverso: la X non finisce sotto la tacca
    for k in ("Web sempre", "Senza web", "Cerca nelle impostazioni", "Nessuna impostazione con «{q}»"):
        for d in (i18n_en.WEB, i18n_web.ES, i18n_web.FR, i18n_web.DE, i18n_web.PT): assert d.get(k), k
    node = shutil.which("node")
    if not node: return
    a, b = JS.index("const OKEY"), JS.index("function oFind()")
    chiavi = JS[JS.index("const OPTS"):]; chiavi = chiavi[:chiavi.index("\n")]
    prova = chiavi + """
      const riga = (n, m, via) => ({name: n, style: via ? "none" : "block", textContent: n, parentElement: null, querySelector: q => q === "b" ? {textContent: n} : m ? {textContent: m} : null});
      const sez = {memoria: [riga("Ricorda le chat precedenti", "riassume le chat finite"), riga("Dimentica i riassunti", "")], privacy: [riga("Controllo di schermo e mouse", "chiede Sì/No"), riga("Riga nascosta", "schermo", true)], aspetto: []};
      const T = s => s, $ = q => { const m = /data-o=(\\w+)/.exec(q); return m ? sez[m[1]] && {querySelectorAll: () => sez[m[1]]} : null; }, getComputedStyle = e => ({display: e.style || "block"});
      const document = {querySelectorAll: () => ["aspetto", "memoria", "privacy", "notifiche"].map(s => ({dataset: {s}, parentElement: null, style: s === "notifiche" ? "none" : "block"}))};
      """ + JS[a:b] + """
      const nomi = q => oSearch(q).map(x => x.name);
      console.log(JSON.stringify([nomi("schermo"), nomi("SCHERMO mouse"), nomi("scuro"), nomi("dimentica"), nomi("riassunti"), nomi("perche"), nomi("  "), nomi("avvisi"), nomi("si/no")]));"""
    r = subprocess.run([node, "-"], input=prova, capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-900:]
    o = json.loads(r.stdout)
    assert o[0] == ["Controllo di schermo e mouse", "Privacy"] == o[1], o   # prima il nome, poi la sezione; ciò che qui non c'è non si propone
    assert o[2] == ["Aspetto"] and o[3] == ["Dimentica i riassunti"] and o[4][0] == "Dimentica i riassunti", o
    assert o[5] == o[6] == o[7] == [] and o[8] == ["Controllo di schermo e mouse"], o   # accenti e maiuscole non contano


# ---------------------------------------------------------------- fix286: «Ascolta» e «Dai un parere» sotto ogni risposta, uscita da admin accanto a Impostazioni
def _taglia(a: str, b: str) -> str:
    return JS[JS.index(a):JS.index(b, JS.index(a))]


def _nodo(codice: str) -> dict | None:
    node = shutil.which("node")
    if not node:
        return None
    r = subprocess.run([node, "-"], input=codice, capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


VOCE = """
const T = s => s, esc = s => s, LOC = "it-IT", PAGE = "it", CP = "copia", OK = "ok", detto = [], avvisi = [], DESKTOP_APP = true, NATIVE = false;
let hudOn = false, replay = true, ttsLocal = true, sayId = 0, ttsAudio = null, stato = 200, muta = false, lento = false, rotto = false;
let finite = 0, aperta = true, parla = false, spenti = 0; const voiceReply = () => parla, $ = () => ({classList: {contains: () => aperta}}), sayDone = () => { finite++; }, tell = t => avvisi.push(t), stick = () => false, window = {speechSynthesis: 1}, URL = {createObjectURL: b => "blob:" + b, revokeObjectURL() {}};
let ttsFetch = async t => stato === 200 ? {ok: true, status: 200, blob: async () => t} : {ok: false, status: stato};
class Audio { constructor(s) { this.src = s || ""; } pause() { this.onpause && this.onpause(); } async play() { if (this.src.startsWith("blob:")) { detto.push(this.src.slice(5)); this.ended = false; this.error = rotto && detto.length === 2 ? {code: 3} : null; const fine = this.error ? this.onerror : this.onended; if (!lento) setTimeout(() => { this.ended = !this.error; fine(); }, 0); } } }
class SpeechSynthesisUtterance { constructor(t) { this.text = t; } }
let ora = null; const speechSynthesis = {cancel() { if (ora && ora.text === "Risposta a voce.") spenti++; const u = ora; ora = null; if (u && u.onerror) u.onerror(); }, speak(u) { if (muta) return u.onerror(); ora = u; detto.push("qui:" + u.text); if (u.onstart) u.onstart(); setTimeout(() => { if (ora === u) { ora = null; if (u.onend) u.onend(); } }, 3); }};
const bottone = () => ({innerHTML: "", title: "", attr: {}, setAttribute(k, v) { this.attr[k] = v; }}), attesa = (n = 5) => new Promise(ok => setTimeout(ok, n));
"""


def test_ascolta_legge_tutta_la_risposta_e_si_ferma():
    lunga = " ".join(f"Questa è la frase numero {i} di una risposta davvero molto lunga, che va letta tutta quanta fino in fondo senza saltare niente per strada e senza fermarsi a metà, qualunque cosa succeda." for i in range(20))
    o = _nodo(VOCE + _taglia("// ASCOLTA E PARERE", "// FINE ASCOLTA E PARERE") + _taglia("function chunks(t) {", "const ttsFetch = ") + _taglia("function stopTalk() {", "let lastVoice")
              + _taglia("async function sayHere(parts) {", "// ── Sì/No a voce") + "(async () => { const o = {}, lunga = " + json.dumps(lunga) + r""";
      const a = bottone(), b = bottone();
      await readAloud(a, lunga); o.tutta = [detto.length, detto.join(" ") === lunga, a.title, avvisi.length];
      detto.length = 0; lento = true; readAloud(a, lunga); await attesa(); o.legge = [a.title, a.innerHTML === HALT, detto.length];
      readAloud(b, "Altra risposta."); await attesa(); o.cambia = [a.title, b.title, detto.at(-1)];
      readAloud(b, "Altra risposta."); await attesa(); o.ferma = [b.title, readBtn, detto.length, avvisi.length];
      lento = false; detto.length = 0; await readAloud(a, "Ecco.\n|---|---|\n```x = 1```"); o.segni = detto.slice();
      o.indirizzi = chunks("Vale 3.5 euro, vedi [il sito](https://www.esempio.org/a.b?c=1). " + "Parole. ".repeat(24) + "Fonte: https://www.esempio.org/notizie/uno.html fine.");
      detto.length = 0; await readAloud(a, "|---|"); o.niente = [detto.length, avvisi.length, a.title];
      o.pezzi = [chunks("parola ".repeat(600)), chunks("x".repeat(3000))].map(c => [Math.max(...c.map(x => x.length)), c.join(" ").replace(/\s+/g, " ").length]);
      o.frasi = chunks("Vedi https://www.a.com/x. " + "Poi basta. ".repeat(20))[0].slice(0, 22); let t0 = Date.now(); chunks("[".repeat(60000) + " a"); o.svelto = Date.now() - t0 < 1000;
      detto.length = 0; const vera = ttsFetch, blocco = {}; blocco.p = new Promise(ok => blocco.vai = ok); ttsFetch = async t => ({ok: true, status: 200, blob: async () => { await blocco.p; return t; }});
      const giro = readAloud(a, "In arrivo."); await attesa(); readAloud(a, "In arrivo."); blocco.vai(); await giro; await attesa(); o.tardi = [detto.length, a.title];
      let n = 0; ttsFetch = async t => n++ ? {ok: false, status: 500} : vera(t); await readAloud(a, lunga); o.meta = [detto[0].startsWith("qui:"), detto.slice(1).every(x => x.startsWith("qui:")), detto.map(x => x.replace("qui:", "")).join(" ") === lunga, avvisi.length]; ttsFetch = vera;
      detto.length = 0; lento = true; const pausa = readAloud(a, lunga); await attesa(); ttsAudio.pause(); await pausa; await attesa(); o.pausa = [detto.length, a.title, avvisi.length]; lento = false;
      detto.length = 0; rotto = true; await readAloud(a, lunga); rotto = false; o.rotto = [detto[2] === "qui:" + detto[1], detto.length, avvisi.length];
      detto.length = 0; stato = 503; await readAloud(a, "Prima. Seconda."); o.ripiego = [detto.slice(), ttsLocal];
      stato = 404; await readAloud(a, "Prima."); o.manca = ttsLocal; detto.length = 0; muta = true; await readAloud(a, "Prima."); o.muta = [detto.length, avvisi.length, a.title];
      detto.length = 0; await say("non richiesta"); o.zitta = detto.length;
      muta = false; replay = false; aperta = false; parla = true; const lenta = readAloud(a, lunga); await attesa(1); await say("Risposta a voce."); await lenta; await attesa(20); o.voce = [detto.at(-1), detto.filter(x => x === "qui:Risposta a voce.").length, a.title, spenti];
      ttsLocal = true; stato = 200; n = 0; ttsFetch = async t => n++ ? {ok: false, status: 500} : vera(t); detto.length = finite = 0; await say(lunga.slice(0, 700)); o.voce_a_meta = [detto.map(x => x.replace("qui:", "")).join(" ") === lunga.slice(0, 700).trim(), detto.filter(x => x.startsWith("qui:")).length > 0, finite];
      delete window.speechSynthesis; ttsLocal = true; n = 0; detto.length = finite = 0; await say(lunga.slice(0, 700)); o.senza_browser = [detto.length, finite]; ttsFetch = vera;
      console.log(JSON.stringify(o)); })();""")
    if o is None:
        return
    assert o["tutta"] == [20, True, "Ascolta", 0], o   # oltre i dodici pezzi delle risposte a voce, anche con la voce spenta e la chat ricaricata
    assert o["legge"] == ["Ferma", True, 1] and o["cambia"] == ["Ascolta", "Ferma", "Altra risposta."], o   # una alla volta
    assert o["ferma"] == ["Ascolta", None, 2, 0], o   # il secondo tocco ferma, e non è un errore
    assert o["segni"] == ["Ecco.\n|---|---|\n codice omesso."] and o["niente"] == [0, 0, "Ascolta"], o
    assert o["indirizzi"][0].startswith("Vale 3.5 euro, vedi il sito. Parole.") and " esempio.org fine." in o["indirizzi"][-1] and "http" not in str(o["indirizzi"]), o   # un indirizzo si sente col nome del sito, mai a pezzi
    assert [p[0] <= 401 for p in o["pezzi"]] == [True, True] and o["pezzi"][0][1] == 4199 and o["svelto"] and o["frasi"] == "Vedi  a.com. Poi basta", o   # senza punti si divide lo stesso, senza perdere niente
    assert o["tardi"] == [0, "Ascolta"], o   # fermata mentre il pezzo arriva: non parte dopo
    assert o["meta"] == [False, True, True, 0], o   # il PC smette a metà: il resto lo legge il browser
    assert o["pausa"] == [1, "Ascolta", 0] and o["rotto"] == [True, 21, 0], o   # in pausa da fuori (telefonata, cuffie) si ferma; un pezzo rotto si rilegge col browser
    assert o["ripiego"] == [["qui:Prima. Seconda."], True] and o["manca"] is False, o   # senza la voce del PC c'è quella del browser
    assert o["voce"] == ["qui:Risposta a voce.", 1, "Ascolta", 0], o   # la risposta a voce ferma la lettura, e la lettura fermata non la interrompe
    assert o["voce_a_meta"] == [True, True, 1], o   # lo stesso per le risposte a voce, e il microfono si riapre una volta sola
    assert o["senza_browser"] == [1, 1], o   # app Android: la voce del browser non c'è, ma il microfono si riapre lo stesso
    assert o["muta"] == [0, 1, "Ascolta"] and o["zitta"] == 0, o   # nessuna voce: lo dice; il resto parla solo quando deve


def test_ascolto_si_ferma_da_solo():
    assert "if (readBtn) stopTalk();" in _taglia("function gate() {", 'classList.add("locked")')   # uscendo da admin non si sente più la risposta
    esce = _taglia('$("#cExit").onclick', "homeLoad(); };")
    assert "bad: true" in esce   # il tasto già pronto è «Annulla»
    assert esce.index("if (!d.ok) return tell(") < esce.index("role.admin = false")   # il PC non risponde: non è uscito, e lo dice
    assert "function stopTalk() { sayId++; readOff();" in JS and "function wipe() { if (readBtn) stopTalk();" in JS
    assert "if (readBtn) stopTalk();" in _taglia('$("#mic").onclick = () => {', "if (window.VabsNative)")   # il microfono non sente la lettura


def test_parere_apre_github_senza_la_chat():
    """Il parere lo scrive e lo invia la persona: nell'indirizzo ci sono solo giudizio, app, Chat o Code e lingua."""
    from urllib.parse import parse_qs, urlsplit
    corpo = _taglia("const RATE = ", "// FINE ASCOLTA E PARERE")
    assert 'up.onclick = () => feedback("up"); down.onclick = () => feedback("down", learnRow === d); flag.onclick = () => feedback("flag");' in JS and "text" not in corpo.replace("textContent", "") and "api(" not in corpo and "fetch" not in corpo and "window.open" not in corpo
    o = _nodo(VOCE.replace('$ = () => ({classList: {contains: () => aperta}})', "$ = () => d") + r"""
      const el = () => ({focus() {}}), d = {open: false, close() {}, showModal() { this.vista = true; }, querySelector: el, querySelectorAll: () => []}, document = {body: {dataset: {kind: "chat"}}};
      """ + _taglia("const icon = p", "let readBtn") + _taglia("const ISSUE = ", "// FINE ASCOLTA E PARERE") + """console.log(JSON.stringify({html: ["up", "down", "flag"].map(k => { feedback(k); return d.innerHTML; }).join(""), vista: d.vista}));""")
    if o is None:
        return
    link = re.findall(r'<a [^>]*href="([^"]+)"', o["html"])
    assert o["vista"] and len(link) == 3 and o["html"].count('rel="noopener noreferrer"') == 3 and "Annulla" in o["html"], o
    for x, v in zip(link, ("👍 Good / Buona", "👎 To improve / Da migliorare", "🚩 Problem / Problema")):
        u = urlsplit(x); q = parse_qs(u.query)
        assert (u.scheme, u.netloc, u.path) == ("https", "github.com", "/bsimone0/vabs/issues/new"), x
        assert q == {"template": ["feedback.yml"], "title": ["[Feedback] " + v], "rating": [v], "where": ["PC app · Chat · it"]}, q
    modulo = next((p for p in (ROOT / "pubblico/.github/ISSUE_TEMPLATE/feedback.yml", ROOT / ".github/ISSUE_TEMPLATE/feedback.yml") if p.exists()), None)
    assert modulo, "manca il modulo"
    m = modulo.read_text(encoding="utf-8"); campi = {b: a for a, b in re.findall(r"- type: (\w+)\n    id: (\w+)", m)}
    assert campi == {"rating": "input", "why": "textarea", "where": "input", "model": "input", "checks": "checkboxes"}   # i nomi che l'app riempie
    assert "This page is public" in m and "Questa pagina è pubblica" in m and "personal data" in m


def test_riquadri_uscita_e_spegni():
    css = HTML[:HTML.index("<body")]   # due fogli: quello di serie e quello dei temi piatti
    assert "#cOff{color" not in css and "#tiles #cExit{color:#ffb4ab}" in css and "#tiles #cExit{color:var(--err)}" in css   # «Spegni PC» bianco come gli altri, «Esci» rosso com'era lui (scelta dell'utente)
    r = HTML[HTML.index('<div id="tiles"'):HTML.index("</aside>")]
    assert r.index('id="cSet"') < r.index('id="cExit"') and 'title="Esci da admin" aria-label="Esci da admin"' in r and "<span>Esci</span>" in r


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]


def main() -> int:
    ok = 0
    for t in TESTS:
        try:
            t(); ok += 1; print("PASS", t.__name__)
        except Exception:  # noqa: BLE001
            print("FAIL", t.__name__); traceback.print_exc()
    print(f"test_fix283: {ok}/{len(TESTS)} OK")
    return 0 if ok == len(TESTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
