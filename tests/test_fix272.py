"""fix272: una pagina sola. In alto Chat | Code | Parla, sempre; la home è la chat ancora vuota; un pulsante solo per ascoltare, inviare e fermare;
l'ingranaggio in Parla; i file cambiati sotto la risposta; il menu ⋯ non c'è più. Le funzioni vere della pagina girano con node. Uso: python -m tests.test_fix272"""
import contextvars
import json
import os
import re
import sys
from pathlib import Path
from unittest import mock

os.environ.setdefault("NO_COLOR", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import stubs  # noqa: F401
from tests.test_fix265 import HTML, LANGS, _cut, _run

ROOT = Path(__file__).resolve().parent.parent
VOCE = 'let rec = null, vc = null, SR = null, detti = 0, chiesti = 0; const tray = [], speaking = () => false; window.isSecureContext = true; $("#mic").onclick = () => { detti++; }; function stopTalk() {} function vcListen() { chiesti++; } function hudState() {}\n'


# ---------------------------------------------------------------- un pulsante solo, e l'ingranaggio
def test_un_pulsante_solo():
    """Niente da mandare = microfono; testo o allegati = invia; al lavoro = ferma; mentre ascolta resta il microfono, che lo ferma."""
    o = _run(r"""
      const go = f => { reset(CODE); tray.length = 0; rec = null; SR = class {}; window.isSecureContext = true; f && f(); paintGo(); return document.body.c.has("go"); };
      out.v = [go(), go(() => { inp.value = "ciao"; }), go(() => { inp.value = "  \n"; }), go(() => { tray.push({}); }), go(() => { busy = true; }), go(() => { rec = {}; inp.value = "dettato"; }), go(() => { rec = {}; busy = true; })];
      out.muto = [go(() => { SR = null; }), go(() => { window.isSecureContext = false; }), go(() => { SR = null; window.VabsNative = {}; })]; delete window.VabsNative;
      reset(CODE); setBusy(true); out.ferma = [$("#send").title, $("#send").attrs["aria-label"], document.body.c.has("busy")]; $("#send").onclick(); out.stop = [calls.pop(), said.length]; setBusy(false); $("#send").onclick(); out.invia = [$("#send").title, document.body.c.has("busy"), said.length, calls.length];""",
             VOCE + _cut("function setBusy(b) {", "function speaking() {") + 'function send() { said.push(["mandato"]); }\n' + re.search(r'^\$\("#send"\)\.onclick = .*$', HTML, re.M).group(0))
    if not o:
        return
    assert o["v"] == [False, True, False, True, True, False, False], o["v"]
    assert o["muto"] == [True, True, False], o   # dove non si può dettare resta «invia»: il campo non è mai senza pulsante
    assert o["ferma"] == ["Ferma", "Ferma", True] and o["stop"] == [["/api/stop", {}], 0] and o["invia"] == ["Invia", False, 1, 0], o
    assert "#send,.go #mic,.busy #send .s1,#send .s2{display:none}.go #send{display:grid}" in HTML   # se ne vede sempre uno solo, nello stesso posto


def test_ingranaggio():
    """Un tocco: ferma se ascolta, risponde se aspetta un Sì/No, ferma il lavoro; altrimenti ascolta. Il lavoro lo ferma solo un dito vero."""
    o = _run(r"""
      const tocca = async (vero, f) => { reset(CODE); rec = vc = null; detti = chiesti = 0; hudOn = true; f && f(); await $("#core").onclick({isTrusted: vero}); return [detti, chiesti, calls.map(c => c[0])]; };
      out.fermo = await tocca(true); out.ascolta = await tocca(true, () => { rec = {}; }); out.sino = await tocca(true, () => { vc = {id: "x"}; busy = true; });
      out.lavora = await tocca(true, () => { busy = true; }); out.automatico = await tocca(false, () => { busy = true; }); out.automatico_fermo = await tocca(false);""",
             VOCE + _cut('$("#core").onclick = e => {', "// ── ingresso ──"))
    if o:
        assert o["fermo"] == o["ascolta"] == o["automatico_fermo"] == [1, 0, []] and o["sino"] == [0, 1, []], o
        assert o["lavora"] == [0, 0, ["/api/stop"]], o["lavora"]
        assert o["automatico"] == [0, 0, []], o["automatico"]   # frase di avvio, assistente del telefono, app PC: cliccano il cerchio da codice e non devono interrompere un lavoro


# ---------------------------------------------------------------- la home: la chat ancora vuota
def test_home_solo_se_la_chat_e_vuota():
    o = _run(r"""
      const righe = (...c) => { log.children = c.map(x => ({className: x})); freshSeen(); return document.body.c.has("fresh"); };
      reset(CODE); out.v = [righe(), righe("sys"), righe("sys err", "tip"), righe("msg me"), righe("sys", "msg ai"), righe("card dl"), righe("tool"), righe("think"), righe("tocode"), righe()];
      role = {guest: true}; out.ospite = [righe(), righe("sys")];""", "let quota = null, online = true;\n" + _cut("let fresh = true;", "new MutationObserver(freshSeen)"))
    if o:
        assert o["v"] == [True, True, True, False, False, False, False, False, False, True], o   # un avviso non manda via la home; messaggi e schede sì; chat nuova = di nuovo la home
        assert o["ospite"] == [True, False], o   # l'ospite deve leggere subito che parla con un'IA


def test_riga_di_stato():
    """«Pronto · quota usata 34%»: la finestra più piena; niente numero se non si sa; mai chiesta a tempo né per chi non è admin."""
    o = _run(r"""
      const u = (...n) => ({claude_on: true, quota: {known: true, windows: n.map(used => ({used}))}});
      const vedi = async (r, f) => { reset(CODE); quota = null; fresh = true; online = true; reply["/api/usage"] = r; f && f(); await homeLoad(); return [$("#gPr").textContent, $("#gQ").textContent, $("#gQ").className, calls.length, $("#gStat").disabled]; };
      out.v = await vedi(u(.21, .34)); out.alta = await vedi(u(.7, .1)); out.piena = await vedi(u(.955)); out.zero = await vedi(u(0));
      out.ignota = await vedi({claude_on: true, quota: {known: false, windows: [{used: .5}]}}); out.senza = await vedi({claude_on: false}); out.errore = await vedi("rete");
      out.lavora = await vedi(u(.34), () => { busy = true; }); out.chat_piena = await vedi(u(.34), () => { fresh = false; }); out.altri = await vedi(u(.34), () => { quota = .5; role = {admin: false}; });
      out.vuota = await vedi({claude_on: false}, () => { empty = true; }); out.vuota_altri = await vedi({claude_on: false}, () => { role = {admin: false}; }); empty = false;""",
             "let online = true, fresh = true, empty = false;\n" + _cut("let quota = null;", "async function openUsage() {"))
    if not o:
        return
    assert o["v"] == ["Pronto", "quota usata 34%", "", 1, False] and o["alta"][1:3] == ["quota usata 70%", "w"] and o["piena"][1:3] == ["quota usata 96%", "e"] and o["zero"][1] == "quota usata 0%", o
    assert o["ignota"][1] == o["senza"][1] == o["errore"][1] == "" and o["lavora"][0] == "Elaboro", o
    assert o["vuota"][0] == "Collega un modello per cominciare" and o["vuota_altri"][0] == "Pronto", o   # fix296
    assert o["chat_piena"][3] == 0 and o["altri"][1:] == ["", "", 0, True], o


# ---------------------------------------------------------------- chi può entrare
def test_ingresso():
    """L'admin entra subito nella chat; gli altri trovano la password al posto del campo; in Parla si resta finché la voce è permessa."""
    o = _run(r"""
      const entra = async (r, f) => { reset(CODE); document.body.c.add("wait"); guestShown = false; role = {}; vero = r; f && f(); await chooseMode();
        return [document.body.c.has("locked"), $("#gate").c.has("show"), document.body.c.has("adm"), hudOn, document.body.c.has("wait"), $("#gerr").textContent.slice(0, 27)]; };
      out.admin = await entra({admin: true, voice: true, admin_set: true}); out.password = await entra({admin_set: true, voice: true}); out.mai_messa = await entra({});
      out.parla = await entra({voice: true, admin_set: true}, () => { hudOn = true; }); out.voce_tolta = await entra({voice: false, admin_set: true}, () => { hudOn = true; });
      out.ospite = await entra({guest: true, logged: true, voice: true}); out.nuovo = await entra({guest: true, voice: true, admin_set: true});""",
             r"""let vero = {}; const readBtn = null; async function loadRole() { return role = {status: 200, ...vero}; }
      function exitHud() { hudOn = false; } function hudState() {} document.createElement = t => new El(t); El.prototype.append = function () {}; document.body.append = () => {};
      """ + _cut("function gate() {", "function showAck() {") + _cut("async function guestAckCheck() {", "\nfunction freshStart() {") + _cut("async function chooseMode() {", "function openBg() {") + "\nfunction showAck() {}")
    if not o:
        return
    assert o["admin"] == [False, False, True, False, False, ""], o["admin"]
    assert o["password"] == [True, True, False, False, False, ""] and o["mai_messa"][:2] == [True, True] and o["mai_messa"][5] == "Password admin non impostata: "[:27], o
    assert o["parla"][3] is True and o["parla"][0] is False, o["parla"]
    assert o["voce_tolta"][:4] == [True, True, False, False], o["voce_tolta"]   # l'admin ha spento la voce: fuori da Parla, resta la password
    assert o["ospite"][:3] == [False, False, False] and o["nuovo"][:3] == [True, True, False], o


# ---------------------------------------------------------------- i file cambiati, sotto la risposta
CHG = r"""
const LANG = "it", righe = []; let ultimi = [];
document.createElement = () => { const bt = {see: {remove() { this.via = 1; }}, undo: {remove() { this.via = 1; }}}, sp = {textContent: ""}, r = {bt, sp, className: "", querySelector: q => q === "span" ? sp : q.includes("see") ? bt.see : bt.undo, querySelectorAll: () => Object.values(bt),
  set innerHTML(h) { this.h = h; sp.textContent = h.match(/<span>(.*?)<\/span>/)[1]; }}; righe.push(r); return r; };
const msg = (...c) => { const m = {c, isConnected: true, dentro: [], classList: {contains: x => c.includes(x)}, appendChild(r) { this.dentro.push(r); r.sotto = this; }}; ultimi.push(m); return m; };
log.querySelectorAll = () => ultimi; function openDiff() { said.push(["vedi"]); } const stick = () => true, setTimeout = f => { f(); };
const pronta = s => { reset(s || CODE); righe.length = 0; ultimi = []; chg.key = chg.row = null; chg.ask = ""; }, chiede = t => { chg.ask = t; msg("me"); return msg("ai"); };
const diff = (n, request, when, x) => { reply["/api/diff"] = {project: "p", when, request, files: Array.from({length: n}, (_, i) => ({path: "<b>f" + i})), ...x}; };
const vedo = () => righe.map(r => [r.sp.textContent, !r.bt.see.via && !r.bt.undo.via]);
"""


def test_file_cambiati():
    o = _run(r"""
      pronta(); const uno = chiede("Rendi verde il pulsante"); diff(1, "Rendi verde il pulsante", 1); await changes(); await changes(); out.uno = [vedo(), uno.dentro.length, righe[0].h.includes("<b>f0")];
      chiede("e adesso?"); await changes(); out.domanda = vedo();   // una domanda senza modifiche: vale ancora la riga di prima
      const due = chiede("Cambia tre file"); diff(3, "Cambia tre file", 2); await changes(); out.due = [vedo(), due.dentro.length];
      await righe[1].bt.undo.onclick(); out.annulla = calls.pop(); righe[1].bt.see.onclick(); out.vedi = said.pop();
      busy = false; chiede("/annulla"); diff(0, "", 0); await changes(); out.annullate = vedo();
      pronta(); chiede("Cambia"); diff(1, "Cambia", 1, {more: 200, hidden: 2}); await changes(); out.tanti = vedo();
      const lunga = "Rifai il menu del sito, sposta il logo a sinistra e controlla che si apra bene anche dal telefono, poi dimmi"; pronta(); chiede(lunga + "\n[allegato: a.png]"); diff(1, lunga.slice(0, 80), 1); await changes(); out.lunga = vedo().length;
      pronta(); chiede("Ciao"); diff(2, "una richiesta fatta dal terminale", 9); await changes(); out.di_altri = vedo().length;
      out.mai = []; for (const f of [() => { kindSeen(CHAT); }, () => { busy = true; }, () => { role = {admin: false}; }]) { pronta(); chiede("Cambia"); diff(1, "Cambia", 1); f(); calls.length = 0; await changes(); out.mai.push([calls.length, righe.length]); }
      pronta(); chiede("Cambia"); let volte = 0; reply["/api/diff"] = () => ++volte < 2 ? {status: 409, error: "sto già rispondendo"} : {project: "p", when: 1, request: "Cambia", files: [{path: "a"}]}; await changes(); out.occupato = [volte, righe.length];
      pronta(); chiede("Cambia"); volte = 0; reply["/api/diff"] = () => { volte++; return "x"; }; await changes(); out.rinuncia = [volte, righe.length];""",
             CHG + _cut("// FILE CAMBIATI", "// FINE FILE CAMBIATI"))
    if not o:
        return
    assert o["uno"] == [[["1 file cambiato", True]], 1, False], o["uno"]   # una riga sola, sotto la risposta giusta, senza i nomi dei file
    assert o["domanda"] == [["1 file cambiato", True]], o["domanda"]
    assert o["due"] == [[["1 file cambiato", False], ["3 file cambiati", True]], 1], o["due"]   # /annulla parte dall'ultima richiesta: solo lei ha i pulsanti
    assert o["annulla"] == ["/api/send", {"text": "/annulla"}] and o["vedi"] == ["vedi"], o   # il comando di sempre, che chiede Sì/No
    assert o["annullate"] == [["1 file cambiato", False], ["modifiche annullate", False]], o["annullate"]
    assert o["tanti"] == [["203 file cambiati", True]] and o["lunga"] == 1 and o["di_altri"] == 0, o   # contati anche quelli protetti o in più; modifiche partite da altrove non si attribuiscono a questa chat
    assert o["mai"] == [[0, 0]] * 3 and o["occupato"] == [2, 1] and o["rinuncia"] == [2, 0], o


# ---------------------------------------------------------------- la voce, in ogni lingua
def test_codice_saltato_nella_lingua_della_voce():
    """La voce salta i pezzi di codice e lo dice. La pagina li toglie PRIMA di mandare il testo al PC, e usava le parole italiane per tutti:
    «codice omesso» in mezzo a una risposta in tedesco. Pagina, voce di riserva del browser e PC dicono le stesse parole, nella lingua scelta."""
    from vabs import i18n, tts
    parole = {"it": "codice omesso", "en": "code omitted", "es": "código omitido", "fr": "code omis", "de": "Code ausgelassen", "pt": "código omitido"}
    cat = {x: {k: v for k, v in c.items() if k.startswith("codice omesso")} for x, c in [("it", {}), *LANGS]}
    o = _run("const CAT = " + json.dumps(cat) + ", v = {};\n for (const l in CAT) { const T = s => CAT[l][s] ?? s, alpc = [], dette = [];" + r"""
        let ttsLocal = true, sayId = 0, ttsAudio = null, replay = false; const voiceReply = () => true, ttsFetch = async t => { alpc.push(t); return {ok: false, status: 404}; };
        const speechSynthesis = window.speechSynthesis = {cancel() {}, speak(u) { dette.push(u.text); }}; class SpeechSynthesisUtterance { constructor(t) { this.text = t; } }
        """ + _cut("function chunks(t) {", "const ttsFetch = ") + "const readBtn = null, sayDone = () => {};" + _cut("async function sayHere(parts) {", "// ── Sì/No a voce") + r"""
        await say("Ecco. ```x = 1``` Fine."); v[l] = [alpc.join("|"), dette.join("|")].map(s => s.replace(/\s+/g, " ")); }
      out.v = v;""")
    if o:
        assert o["v"] == {x: [f"Ecco. {p}. Fine.", f"Ecco. {p} Fine."] for x, p in parole.items()}, o["v"]

    def dice(x: str) -> str:
        i18n.use(x)
        return tts.clean("Ecco. ```x = 1``` Fine.")
    with mock.patch.dict(os.environ):
        os.environ.pop("VABS_LANG", None)
        assert {x: contextvars.copy_context().run(dice, x) for x in parole} == {x: f"Ecco. {p}. Fine." for x, p in parole.items()}


# ---------------------------------------------------------------- riquadri, batteria, testi
def test_riquadri():
    o = _run(r"""
      let chiesti = 0; const online = true, loadCmds = () => { chiesti++; }; const sez = ["voce", "telefono", "aspetto", "lingua"].map(o => ({dataset: {o}, hidden: true})), bt = sez.map(s => ({dataset: {opts: s.dataset.o}})); let tasti = []; document.addEventListener = (t, f) => { if (t === "keydown") tasti.push(f); };
      document.querySelectorAll = q => q === "#opts section" ? sez : q === "[data-opts]" ? bt : [];""" + "const WIDE = {matches: false};" + _cut("const OPTS = {", "// INIZIO COLLEGAMENTI").replace(_cut("// CERCA NELLE IMPOSTAZIONI", "// FINE CERCA"), "const oClear = () => {};\n") + "const linksLoad = () => {}, skillsLoad = linksLoad, toolsLoad = linksLoad, pasteOn = () => true; let lkWait = 0, tlWait = 0;" + r"""
      out.v = bt.map(b => { b.onclick(); return [$("#oT").textContent, sez.filter(s => !s.hidden).map(s => s.dataset.o).join(), $("#opts").style.display, focused]; });
      let fermato = 0; tasti[0]({key: "Escape", stopImmediatePropagation() { fermato++; }}); tasti[0]({key: "Escape", stopImmediatePropagation() { fermato++; }}); out.esc = [$("#opts").style.display, fermato, chiesti];""")
    if o:
        assert o["v"] == [["Voce", "voce", "flex", "#oClose"], ["Telefono", "telefono", "flex", "#oClose"], ["Aspetto", "aspetto", "flex", "#oClose"], ["Lingua", "lingua", "flex", "#oClose"]], o
        assert o["esc"] == ["none", 1, 1], o   # fix273: solo «Lingua» richiede l'elenco, una lingua appena aggiunta compare subito
         # Esc chiude il riquadro e basta: il secondo va a ciò che sta sotto
    voce = HTML[HTML.index('<section data-o="voce"'):HTML.index('<section data-o="telefono"')]
    assert "Vale anche il «sì» di chi ti sta vicino" in voce and "senza password" in voce   # i due interruttori dicono il loro rischio
    for k, t in (("aspetto", "Aspetto"), ("lingua", "Lingua")):   # fix273: due pulsanti, ognuno col suo riquadro, anche prima della password e per gli ospiti (chiesto dall'utente)
        nomi = re.findall(r'<button[^>]*data-opts="' + k + r'">(?:<svg.*?</svg><span>)?([^<]+)<', HTML)
        assert nomi == [t] and HTML.count(f'data-opts="{k}"') == 2 and HTML.count(f'<button data-s="{k}"') == 1, nomi   # fix278: per chi ha la password le due voci stanno nelle Impostazioni, sempre divise
    assert "Aspetto e lingua" not in HTML
    riquadro, nome = (re.search(r"^#tiles " + q + r"\{([^}]*)\}", HTML, re.M).group(1) for q in ("button", "span"))
    assert "justify-content:flex-start" in riquadro and "nowrap" not in nome and "text-wrap:balance" in nome   # nel riquadro stretto del telefono un nome lungo va su due righe, intero, e le icone restano allineate
    for lang, cat in LANGS:
        assert cat["Lingua"] != cat["Aspetto"] and "Aspetto e lingua" not in cat, lang


def test_batteria_e_servizio():
    """Il servizio deve potersi spegnere: niente richieste a tempo. A pagina nascosta o con «meno animazioni» non gira nulla."""
    a_tempo = [r for r in HTML.splitlines() if "setInterval(" in r]
    assert len(a_tempo) == 3 and not [r for r in a_tempo if re.search(r"\bapi\(|homeLoad|changes|sideLoad|openUsage", r)], a_tempo
    assert re.search(r'addEventListener\("visibilitychange", \(\) => \{ document\.body\.classList\.toggle\("still", document\.hidden\);', HTML)
    assert ".still *,.still *::before,.still *::after{animation-play-state:paused!important}" in HTML
    assert re.search(r"@media \(prefers-reduced-motion:reduce\)\{\*,\*::after,\*::before\{transition:none!important;animation:none!important\}\}", HTML)


def test_niente_piu_menu_nei_testi():
    """Chi legge «menu ⋯» non lo trova più: il posto giusto è il pannello delle chat."""
    for f in [*(ROOT / "vabs").glob("*.py"), ROOT / "main.py"]:
        t = f.read_text(encoding="utf-8")
        assert not re.search(r"men[uuù]\s*⋯|⋯\s*(?:menu|→)|[Mm]en[uú]\w*\s⋯", t), f.name
    assert "pannello delle chat → Voce → «Voce normale»" in (ROOT / "vabs/roles.py").read_text(encoding="utf-8")
    assert ">Voce</span></button>" in HTML and "<b>Voce normale</b>" in HTML   # e il posto indicato c'è davvero
    for lang, cat in LANGS:
        assert not [k for k in cat if "⋯" in k or "⋯" in cat[k]], lang


def test_nomi_usati_da_app_e_finestra_pc():
    """L'app Android già installata e la finestra del PC chiamano la pagina con questi nomi: cambiarli le romperebbe senza un errore visibile."""
    for x in ("window.vabsBack = ", "window.vabsAutoParla = ", "window.vabsGreet = ", 'id="gVoice"', 'id="core"', 'id="mic"', 'id="hud"', 'id="gate"', 'classList.add("hudon")', "#ascolta"):
        assert x in HTML, x
    assert re.search(r'if \(NATIVE \|\| DESKTOP_APP\) \{[^\n]*"#oNav \[data-s=notifiche\]\{display:none\}"', HTML)   # lì le notifiche non funzionano: niente voce «Notifiche» nelle Impostazioni
    desktop = (ROOT / "vabs/desktop.py").read_text(encoding="utf-8")
    for q in set(re.findall(r"""querySelector\(['"]#(\w+)|getElementById\(['"](\w+)""", desktop)):
        assert f'id="{q[0] or q[1]}"' in HTML, q


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix272: {ok}/{len(ts)}")
    sys.exit(0 if ok == len(ts) else 1)
