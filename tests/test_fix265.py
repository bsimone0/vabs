"""fix265: nella pagina «Controllo» diventa due porte, Chat e Code: elenchi separati, riga con cartella e modalità in Code, «Continua in Code».

Il codice della pagina gira davvero (node, con un documento finto); senza node si provano solo testi e struttura.
Esegui: python -m tests.test_fix265
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from tests import stubs  # noqa: F401
from tests.test_fix264 import HARD, web
from vabs import core, i18n, kinds
from vabs.i18n_en import WEB as EN
from vabs.i18n_web import catalog

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
LANGS = [("en", EN)] + [(x, catalog(x)) for x in ("es", "fr", "de", "pt")]


def _cut(a: str, b: str) -> str:
    assert a in HTML and b in HTML, (a, b)
    return HTML[HTML.index(a):HTML.index(b)]


def _side() -> str:
    return _cut("// BARRA CHAT", "// FINE BARRA CHAT")


def _block() -> str:
    return _cut("// CHAT E CODE", "// FINE CHAT E CODE")


DOM = r"""
const els = {}, calls = [], said = []; let focused = "", reply = {}, asked = [], yes = true;
class El {
  constructor(n) { Object.assign(this, {n, hidden: true, textContent: "", innerHTML: "", value: "", dataset: {}, style: {}, attrs: {}, c: new Set(), isConnected: true}); const c = this.c;
    this.classList = {add: x => c.add(x), remove: x => c.delete(x), contains: x => c.has(x), toggle: (x, on) => { on = on ?? !c.has(x); on ? c.add(x) : c.delete(x); return on; }}; }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return this.attrs[k]; } removeAttribute(k) { delete this.attrs[k]; } addEventListener() {}
  focus() { focused = this.n; } select() {} remove() { this.gone = true; } closest() { return null; } querySelectorAll() { return []; }
  querySelector(s) { return $(this.n + " " + s); } click() { return this.onclick && this.onclick({target: this, stopPropagation() {}}); } }
const $ = s => els[s] = els[s] || new El(s);
const document = {body: $("body"), documentElement: $("html"), activeElement: null, addEventListener() {}, querySelectorAll: () => []};
const window = {}, matchMedia = () => ({matches: true, addEventListener() {}}), ask = async t => { asked.push(t); return yes; };
const log = $("#log"), inp = $("#in"), LOC = "it-IT", T = s => s, esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
let localStorage = {}, role = {admin: true}, busy = false, hudOn = false, cmdsLoaded = false;
async function api(p, body) { calls.push(body === undefined ? [p] : [p, body]); const r = reply[p.split("?")[0]]; if (r === "rete") throw new Error("rete"); return typeof r === "function" ? r(body) : r || {}; }
function add(cls, html) { const e = $("riga" + said.length); said.push([cls, html]); return e; }
function setBusy(b) { busy = b; } function hudMsg(t) { said.push(["hud", t]); } function toEnd() {} function grow() {} function paintSug() {} function loadCmds() {}
async function loadRole() { return role; } function paintAdmin() { sideInit(); } function enterGuest() { said.push(["ospite"]); } function paintGo() {} function paintHome() {} async function homeLoad() {} async function changes() {}
function exitHud() { hudOn = false; tabs(); } async function chooseMode() { if (role.admin) openPage(); else { document.body.c.add("locked"); $("#gate").c.add("show"); tabs(); } }
function openPage() { document.body.c.delete("locked"); $("#gate").c.delete("show"); tabs(); paintAdmin(); }
const tap = (box, d) => $(box).onclick({target: {closest: () => ({dataset: d, closest: () => ({dataset: {id: d.id}, querySelector: () => null})})}, stopPropagation() {}});
const CODE = {kind: "code", cwd: "/home/x/progetti/sito", mode: "normal"}, CHAT = {kind: "chat", cwd: "/home/x/progetti/Chat", mode: "normal"};
const goes = b => ({ok: true, kind: b.kind, folder: b.kind === "chat" ? "~/progetti/Chat" : "~/progetti/sito", cwd: (b.kind === "chat" ? CHAT : CODE).cwd, mode: "normal", folders: []});
const BUSY = {ok: false, status: 409, error: "sto già rispondendo: aspetta o premi Stop"};
const reset = s => { calls.length = said.length = asked.length = 0; focused = ""; busy = false; hudOn = false; role = {admin: true}; reply = {"/api/kind": goes, "/api/send": {ok: true}, "/api/chats": {total: 0, chats: []}}; localStorage = {};
  $("#gate").c.clear(); $("#gerr").textContent = inp.value = ""; document.body.c.clear(); side.q = ""; side.edit = null; if (s) kindSeen(s); calls.length = 0; };
const accesa = () => ["#kChat", "#kCode", "#gVoice"].filter(q => $(q).attrs["aria-pressed"] === "true").join(), piano = () => ["#kChat", "#kCode"].filter(q => $(q).c.has("soft")).join();
const posts = () => calls.filter(c => c[0] === "/api/kind" && c[1]).map(c => c[1]), out = {};
"""


def _run(cases: str, more: str = "") -> dict | None:
    if not shutil.which("node"):
        print("  (node assente: comportamento della pagina non provato)")
        return None
    code = DOM + _side() + _block() + _cut("window.vabsBack = () => {", '$("#tts").textContent = ttsOn') + \
        more + "\n(async () => {" + cases + "\nconsole.log(JSON.stringify(out)); })().catch(e => { console.error(e); process.exit(1); });"
    with tempfile.TemporaryDirectory() as t:   # da file: su Windows la riga di comando ha un limite di lunghezza
        f = Path(t) / "pagina.js"
        f.write_text(code, encoding="utf-8")
        r = subprocess.run(["node", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------- struttura e testi
def _home() -> str:
    return _cut("<header>", '<div class="screen" id="usage">')


def test_home():
    """fix272: una pagina sola. In alto Chat | Code | Parla, sempre; la home è la chat ancora vuota: cerchio, nome e una riga di stato."""
    assert re.findall(r'id="(kChat|kCode|gVoice|cSide|cNew)"', _cut("<header>", "</header>")) == ["cSide", "kChat", "kCode", "gVoice", "cNew"]
    hero = _cut('<section id="hero">', '<div id="log">')
    assert 'class="ring"' in hero and ">V.A.B.S</h1>" in hero and 'id="gStat"' in hero and "<svg" not in hero and "<button" in hero and hero.count("<button") == 1   # niente strisce attorno al cerchio, niente altri pulsanti
    assert "stroke-dasharray" in _cut('<button type="button" id="core"', '<div class="htalk">') and HTML.count("var(--violet)") == 1   # in Parla l'ingranaggio; il viola resta solo nella scritta della quota, mai attorno al cerchio
    for old in ('class="orb"', 'id="gWrite"', 'id="menu"', 'id="chips"', 'id="hkind"', 'id="hexit"', "CONTROLLO", "il controllo)", "voce/admin"):
        assert old not in HTML, old   # la vecchia home, il menu ⋯ e i vecchi nomi non restano da nessuna parte


def test_cartella_e_modalita_solo_in_code():
    assert "#krow{display:none}" in HTML and "body.adm:is([data-kind=code],[data-kind=chat]) #krow{display:flex" in HTML   # solo admin
    assert "body[data-kind=chat] :is(#kDir,#kMode)" in HTML and "body[data-kind=chat]:not([data-think]):not([data-web]) #krow{display:none!important}" in HTML   # cartella e modalità: solo in Code; in Chat ci sono pensiero e web (fix281, fix283)
    assert "body[data-kind=old] #kChat" in HTML and "body[data-kind=guest]:not(.locked) #kCode{display:none}" in HTML   # servizio vecchio: solo Code; ospiti: solo Chat
    assert '"#krow"' in _side() and '"#hud"' in _side() and '"#hero"' in _side()   # sotto il velo della barra non si tocca
    assert re.search(r"html\.short \.ring\{width:\d\dpx", HTML) and 'classList.toggle("short"' in HTML   # telefono in orizzontale o tastiera aperta: cerchio piccolo


def test_ogni_voce_del_vecchio_menu_ha_un_posto():
    """fix272: il menu ⋯ non c'è più. Le sue diciotto voci stanno nella pagina, ognuna una volta sola."""
    tiles, opts = _cut('<div id="tiles"', "</aside>"), _cut('<div class="screen" id="opts"', '<div id="now">')
    assert re.findall(r'(?:id|data-opts|data-cmd)="([^"]+)"', tiles) == ["tiles", "cNotes", "cUsage", "/help", "cOff", "cSet", "cExit"]   # fix278: le impostazioni hanno la loro scheda; fix286: lì accanto si esce da admin
    assert re.findall(r'id="(c\w+)"', opts) == ["cPush", "cVoice", "cVConf", "cPaste", "cDev", "cPhone", "cPair", "cScreen", "cLocal", "cuBox"] and 'id="gWake"' in opts and 'id="themes"' in opts and 'id="langs"' in opts
    assert 'data-cmd="/status"' in _cut('<div class="screen" id="usage">', '<div class="screen" id="devs"')
    for q in ("cNotes", "cVoice", "cVConf", "cDev", "cPhone", "cPair", "cExit", "cPush", "cPaste", "cUsage", "cOff", "cSet", "cSide", "cNew", "sNew"):
        assert HTML.count(f'id="{q}"') == 1 and re.search(r'\$\("#' + q + r'"\)(?: = \$\("#\w+"\))*\.onclick = |= \$\("#' + q + r'"\)\.onclick = ', HTML), q
    assert all(re.search(r'class="orow aa" id="' + q + '"', opts) for q in ("cVoice", "cVConf", "cDev", "cPhone", "cPair")) and "body:not(.adm) #opts .aa{display:none}" in HTML   # voci dell'admin: mai agli altri


def test_testi_in_cinque_lingue():
    keys = set(re.findall(r'T\("([^"]+)"\)', HTML[HTML.index("<script>"):])) - {"Tailscale"}
    keys |= {x for row in re.findall(r"const MODES = (\{.*?\});", _block(), re.S) for x in re.findall(r'"([^"]+)"', row)} - {"auto"}   # «auto» si dice così in tutte
    keys |= {x for row in re.findall(r"const (?:M|OPTS) = (\{.*?\});", HTML, re.S) for x in re.findall(r'"([^"]+)"', row)}
    html = re.sub(r"<svg.*?</svg>", "", _cut('<aside id="side"', '<div class="screen" id="usage">') + _cut('<div class="screen" id="opts"', '<div class="screen" id="pcb"'), flags=re.S)
    keys |= set(re.findall(r'(?:title|aria-label|placeholder)="([^"]+)"', html)) | {t.strip() for t in re.findall(r"<(?:b|span|button|p|h3|small)[^>]*>([^<]+)<", html) if re.search(r"[A-Za-z]{2}", t)}
    keys |= {"1 file cambiato", "{0} file cambiati", "quota usata {0}%", "Cosa cambio nel progetto?", "Ferma", "Invia", "Elaboro"}
    keys -= {"V.A.B.S", "English", "Italiano", "Español", "Français", "Deutsch", "Português", "tuttofare", "0"}
    keys = {k for k in keys if "\\" not in k and "$" not in k}
    assert {"Parla", "Chat", "Code", "Chiedi a V.A.B.S…", "Continua in Code", "Strumenti e impostazioni", "Ti ascolto…", "Vedi", "Telefono"} <= keys and len(keys) > 100, sorted(keys)
    for lang, cat in LANGS:
        assert not (miss := [k for k in keys if k not in cat]), (lang, miss)
        assert (cat["Chat"], cat["Code"]) == ("Chat", "Code"), lang   # i due nomi sono uguali ovunque
        assert "CONTROLLO" not in cat and "⋯" not in cat[next(k for k in cat if k.startswith("Qui la voce è spenta"))], lang


# ---------------------------------------------------------------- comportamento
def test_porta_salvata_non_valida():
    o = _run(r"""
      out.v = [undefined, "", "code", "chat", "CHAT", "root", "constructor"].map(v => { localStorage = v === undefined ? {} : {vabsKind: v}; return lastDoor(); });
      localStorage = new Proxy({}, {get() { throw new Error("vietato"); }, set() { throw new Error("vietato"); }}); out.vietato = lastDoor();""")
    if o:
        assert o == {"v": ["code", "code", "code", "chat", "code", "code", "code"], "vietato": "code"}, o


def test_divisione_chat_code():
    """Un tocco su Chat o Code: V.A.B.S si sposta, la linguetta si accende dove si è DAVVERO (lo dice il server), e se non riesce si dice perché."""
    o = _run(r"""
      const now = () => [posts(), kd.now, document.body.dataset.kind, accesa(), $("#gate").c.has("show")];
      reset(CODE); await $("#kChat").click(); out.cambia = [now(), localStorage.vabsKind, inp.placeholder];
      reset(CHAT); await $("#kChat").click(); out.stessa = now();
      reset(CODE); reply["/api/kind"] = BUSY; await $("#kChat").click(); out.occupato = [now(), [...said]];
      reset(CODE); reply["/api/kind"] = "rete"; await $("#kChat").click(); out.rete = [kd.now, said.length, accesa()];
      reset(CODE); role = {admin: false, admin_set: true}; await chooseMode(); await $("#kChat").click(); out.password = [now(), focused, localStorage.vabsKind, $("#gerr").textContent];
      role = {admin: true}; await enterKind(lastDoor()); out.dopo = now();
      reset(CODE); role = {admin: false}; await chooseMode(); await $("#kCode").click(); out.senza_password_sul_pc = [focused, $("#gerr").textContent];
      reset(CODE); await Promise.all([$("#kChat").click(), $("#kChat").click(), $("#kCode").click()]); out.doppio = [posts(), kd.now, accesa()];
      reset({guest: true}); role = {guest: true, logged: true, admin: false}; tabs(); await $("#kCode").click(); out.ospite = [posts(), accesa(), focused];""")
    if not o:
        return
    assert o["cambia"] == [[[{"kind": "chat", "new": False}], "chat", "chat", "#kChat", False], "chat", "Chiedi a V.A.B.S…"], o["cambia"]
    assert o["stessa"] == [[], "chat", "chat", "#kChat", False], o["stessa"]
    now, said = o["occupato"]   # si resta dove si sta lavorando (lì c'è Ferma), e si dice perché
    assert now[1:] == ["code", "code", "#kCode", False], now
    assert len(said) == 1 and said[0][0] == "sys err" and "Code" in said[0][1] and "sto già rispondendo" in said[0][1], said
    assert o["rete"] == ["code", 1, "#kCode"], o["rete"]
    now, focus, door, perche = o["password"]
    assert now == [[], "code", "code", "#kChat", True] and focus == "#apass" and door == "chat" and perche == "Per scrivere o cambiare serve la password", o["password"]   # accesa la scelta con cui si entrerà
    assert o["dopo"][0] == [{"kind": "chat", "new": False}] and o["dopo"][1] == "chat" and o["dopo"][4] is False, o["dopo"]
    assert o["senza_password_sul_pc"] == ["#apass", ""], o   # l'avviso «Password admin non impostata» non si copre
    assert o["doppio"] == [[{"kind": "chat", "new": False}], "chat", "#kChat"], o["doppio"]
    assert o["ospite"] == [[], "#kChat", ""], o["ospite"]


def test_server_non_ancora_riavviato():
    """Pagina nuova, servizio vecchio: niente Chat, elenco senza tipo, Code funziona come il vecchio «Controllo»."""
    o = _run(r"""
      reset({mode: "normal", cwd: "/home/x/progetti", busy: false}); out.kind = [kd.now, document.body.dataset.kind, accesa()];
      sideSet(true, false); calls.length = 0; await $("#kCode").click(); out.entra = [calls.map(c => c[0]), accesa(), said];
      calls.length = 0; await $("#cNew").onclick(); out.nuova = calls[0];
      reset(CODE); kindSeen({guest: true, kind: "code"}); out.ospite = [kd.now, document.body.dataset.kind];
      reset({...CODE, kind: "constructor"}); out.strano = document.body.dataset.kind;""")
    if o:
        assert o["kind"] == ["", "old", "#kCode"] and o["ospite"] == ["", "guest"] and o["strano"] == "old", o
        assert o["entra"] == [["/api/state"], "#kCode", []], o["entra"]   # fix267: prima chiede il tipo; se il server non lo dice, è quello vecchio
        assert o["nuova"] == ["/api/send", {"text": "/new"}], o["nuova"]


def test_elenco_unico():
    """fix272: un elenco solo, con sotto ogni titolo dove si è parlato: «Chat» oppure «Code · cartella»."""
    o = _run(r"""
      const row = (id, kind, extra) => ({id, kind, title: "T" + id, updated: Date.now() / 1000, messages: 2, folder: kind === "chat" ? "Chat" : "sito", here: false, go: true, current: false, open: false, hit: [], ...extra});
      const open = async (s, d, q) => { reset(s); sideSet(true, false); side.q = q || ""; reply["/api/chats"] = d; calls.length = 0; side.key = ""; await sideLoad(); return [calls.map(c => c[0]), $("#sList").innerHTML]; };
      const due = {total: 2, chats: [row("a", "chat", {here: true}), row("b", "code", {open: true})]};
      out.vuoto = await open(CHAT, {total: 0, chats: []}); out.normale = await open(CODE, due); out.cerca = await open(CHAT, due, "pippo & c");
      out.vecchio = await open({mode: "normal", cwd: "/x"}, {total: 1, chats: [row("b", "", {})]});
      await open(CHAT, {total: 2, chats: [row("a", "chat"), row("b", "code")]}); tap("#sList", {a: "open", id: "b"}); await 0; out.altro = [asked.length, calls.pop()];
      await open(CODE, {total: 1, chats: [row("b", "code")]}); yes = false; tap("#sList", {a: "open", id: "b"}); await 0; out.stesso = [asked.length, calls.filter(c => c[0] === "/api/send").length]; yes = true;
      await open(CODE, {total: 1, chats: [row("a", "chat")]}); hudOn = true; await tap("#sList", {a: "open", id: "a"}); await new Promise(r => setTimeout(r, 5)); out.da_parla = [hudOn, calls.filter(c => c[0] === "/api/send").length];
      reset(CODE); sideSet(true, false); side.edit = "a"; side.d = {chats: [], total: 0}; calls.length = 0; kindSeen(CHAT); out.rinomina = [side.edit, calls.length];
      await open(CODE, {total: 0, chats: []}); hudOn = true; await $("#sNew").onclick(); out.nuova = [posts(), hudOn, document.body.c.has("side")];
      reset(CODE); sideSet(true, false); busy = true; await $("#sNew").onclick(); out.occupato = [posts(), $("#sMsg").textContent, document.body.c.has("side"), said.length];
      reset(CODE); sideSet(false, false); busy = true; await $("#cNew").onclick(); out.occupato_matita = [posts(), said.length && said[0][1]];""")
    if not o:
        return
    assert o["vuoto"][0] == ["/api/chats?n=80"] and "nessuna chat salvata" in o["vuoto"][1], o["vuoto"]
    small = lambda html: re.findall(r"<small>(.*?)</small>", html, re.S)  # noqa: E731
    assert small(o["normale"][1]) == ["Chat", "Code · sito · ● in uso altrove"], small(o["normale"][1])
    assert o["cerca"][0] == ["/api/chats?n=80&q=pippo%20%26%20c"] and re.fullmatch(r"Chat · \S.*", small(o["cerca"][1])[0]) and small(o["cerca"][1])[1].startswith("Code · sito · "), o["cerca"]
    assert small(o["vecchio"][1]) == ["sito"], o["vecchio"]
    assert o["altro"] == [0, ["/api/send", {"text": "/resume b"}]], o["altro"]   # passare di tipo si vede già dalla riga: nessuna domanda in più
    assert o["stesso"] == [1, 0], o["stesso"]                                    # cambiare cartella in Code: come prima si chiede
    assert o["da_parla"] == [False, 1] and o["rinomina"] == ["a", 0], o          # la chat scelta si deve vedere; una rinomina in corso non si perde
    assert o["nuova"] == [[{"kind": "code", "new": True}], False, True], o["nuova"]   # su schermo largo la barra resta
    assert o["occupato"][0] == [] and "sto già rispondendo" in o["occupato"][1] and o["occupato"][2:] == [True, 0], o["occupato"]
    assert o["occupato_matita"][0] == [] and "sto già rispondendo" in o["occupato_matita"][1], o["occupato_matita"]


def test_continua_in_code():
    o = _run(r"""
      const go = async (ask, draft) => { toCode(ask); await $("riga" + (said.length - 1) + " button").click(); return [posts(), inp.value, focused, calls.filter(c => c[0] === "/api/send").length]; };
      reset(CHAT); out.nuova = await go("Cancella i file\n[allegato: allegati/x/foto [1.png]\n del sito"); out.riga = said[0];
      reset(CHAT); inp.value = "la mia bozza"; out.bozza = await go("Rifai la home");
      reset(CHAT); inp.value = "Rifai la home "; out.uguale = await go("Rifai la home");
      reset(CHAT); inp.value = "bozza"; reply["/api/kind"] = BUSY; out.no = [await go("Rifai la home"), said.pop(), kd.now];
      reset(CHAT); busy = true; out.occupato = [await go("Rifai la home"), said.pop()[1]];""")
    if not o:
        return
    posts, box, focus, sent = o["nuova"]
    assert posts == [{"kind": "code", "new": True, "files": ["allegati/x/foto [1.png"]}] and "allegato" not in box and box.startswith("Cancella i file") and box.endswith("del sito") and focus == "#in" and sent == 0, o["nuova"]
    assert "Continua in Code" in o["riga"][1] and "Cancella" not in o["riga"][1], o["riga"]
    assert o["bozza"][1] == "Rifai la home\n\nla mia bozza" and o["uguale"][1] == "Rifai la home", o
    assert o["no"][0][1] == "bozza" and o["no"][1][0] == "sys err" and o["no"][2] == "chat", o["no"]
    assert o["occupato"][0][0] == [] and o["occupato"][0][1] == "" and "sto già rispondendo" in o["occupato"][1], o["occupato"]


def test_da_parla_a_chat_o_code():
    """fix272: in Parla resta acceso piano il posto in cui lavora la voce; toccando Chat o Code si torna a scrivere, lì."""
    o = _run(r"""
      const parla = () => { hudOn = true; tabs(); };
      reset(CODE); parla(); out.parla = [accesa(), piano(), $("#gVoice").attrs["aria-pressed"]];
      kindSeen(CHAT); out.altrove = [accesa(), piano()];
      reset(CODE); parla(); await $("#kCode").click(); out.torna = [posts(), hudOn, accesa(), piano()];
      reset(CODE); parla(); await $("#kChat").click(); out.cambia = [posts(), hudOn, kd.now, accesa(), piano()];
      reset(CODE); parla(); reply["/api/kind"] = BUSY; await $("#kChat").click(); out.occupato = [hudOn, kd.now, accesa(), said.length];
      reset(CODE); role = {admin: false, admin_set: true, voice: true}; parla(); out.solo_voce = piano(); await $("#kChat").click(); out.password = [posts(), hudOn, $("#gate").c.has("show"), focused, accesa()];
      reset(CODE); role = {admin: false, voice: false, status: 200}; tabs(); out.spenta = $("#gVoice").attrs["aria-disabled"]; role.voice = true; tabs(); out.accesa = $("#gVoice").attrs["aria-disabled"];""")
    if o:
        assert o["parla"] == ["#gVoice", "#kCode", "true"] and o["altrove"] == ["#gVoice", "#kChat"], o
        assert o["torna"] == [[], False, "#kCode", ""] and o["cambia"] == [[{"kind": "chat", "new": False}], False, "chat", "#kChat", ""], o
        assert o["occupato"] == [False, "code", "#kCode", 1], o["occupato"]
        assert o["solo_voce"] == "#kCode" and o["password"] == [[], False, True, "#apass", "#kChat"], o
        assert (o["spenta"], o["accesa"]) == ("true", "false"), o
    assert "talkInCode" not in HTML and "stay" not in _cut("async function send(text, viaVoice = false) {", "// allegati — menu")


def test_tocca_e_parla_con_un_tocco():
    """fix271/272: «Parla» ascolta subito. Aperta dall'assistente o dalla frase di avvio (nessun dito) decide autoParla, che prima può salutare."""
    o = _run(r"""
      const prova = async (dito, f) => { ascolta = 0; rec = hudErr = null; hudOn = busy = nega = esce = false; role = {admin: true, voice: true}; f && f(); await $("#gVoice").onclick({isTrusted: dito}); return ascolta; };
      $("#core").onclick = () => { ascolta++; };
      out.v = [await prova(true), await prova(false), await prova(true, () => { nega = true; }), await prova(true, () => { busy = true; }), await prova(true, () => { esce = true; }), await prova(true, () => { rec = {}; }), await prova(true, () => { hudOn = true; })];
      role = {admin: true}; hudOn = false; await $("#gVoice").onclick({isTrusted: true}); out.spenta = [hudOn, $("#gerr").textContent, said.length];
      role = {guest: true, logged: true}; $("#gerr").textContent = ""; await $("#gVoice").onclick({isTrusted: true}); out.ospite = [hudOn, $("#gerr").textContent, said.length && said[said.length - 1][1]];""",
             r"""let rec = null, hudErr = null, ascolta = 0, nega = false, esce = false;
      function enterHud() { hudOn = true; } async function voicePerms() { if (nega) hudErr = {t: "Microfono negato"}; if (esce) hudOn = false; }
      """ + _cut('$("#gVoice").onclick', '$("#doadmin").onclick'))
    if o:
        assert o["v"] == [1, 0, 0, 0, 0, 0, 0], o   # tocco vero · senza dito · microfono negato · sta rispondendo · uscito intanto · già in ascolto · già in Parla
        assert o["spenta"][0] is False and "la accende l'admin" in o["spenta"][1] and o["spenta"][2] == 0, o
        assert o["ospite"][:2] == [False, ""] and "la accende l'admin" in o["ospite"][2], o   # ospite già dentro: lo si dice in chat, dove si vede


def test_riga_di_code():
    o = _run(r"""
      reset(CODE); out.riga = [$("#kDir b").textContent, $("#kMode b").textContent];
      reset({...CODE, cwd: "C:\\Users\\x\\progetti\\mio sito\\", mode: "auto"}); out.windows = [$("#kDir b").textContent, $("#kMode b").textContent, document.body.dataset.mode];
      const rows = [{name: "progetti", path: "~/progetti", here: false}, {name: "<sito>", path: "~/progetti/sito", here: true}, {name: "annulla", path: "~/progetti/annulla", here: false}];
      const open = async () => { reset(CODE); reply["/api/kind"] = b => b ? goes(b) : {kind: "code", mode: "normal", folder: "~/progetti/sito", folders: rows}; popClose(); await $("#kDir").click(); };
      await open(); out.cartelle = [$("#kpop").hidden, $("#kpop").innerHTML, $("#kDir").attrs["aria-expanded"]]; await tap("#kpop", {i: "2"}); out.scelta = [calls.pop(), $("#kpop").hidden, $("#kDir").attrs["aria-expanded"]];
      await open(); calls.length = 0; await tap("#kpop", {i: "1"}); out.attuale = [calls.length, $("#kpop").hidden];
      await open(); $("#gate").c.clear(); out.indietro = [window.vabsBack(), $("#kpop").hidden]; await open(); await $("#kDir").click(); out.richiude = $("#kpop").hidden;
      reset(CODE); popClose(); await $("#kMode").click(); out.modi = $("#kpop").innerHTML; await tap("#kpop", {i: "3"}); out.modo = calls.pop();
      reset(CODE); await $("#kMode").click(); busy = true; await tap("#kpop", {i: "0"}); out.occupato = [calls.length, [...said]];
      reset(CODE); popClose(); reply["/api/kind"] = {error: "solo admin"}; await $("#kDir").click(); out.no = [$("#kpop").hidden, [...said]];
      reset(CODE); await $("#kMode").click(); kindSeen(CHAT); out.sparisce = $("#kpop").hidden;""")
    if not o:
        return
    assert o["riga"] == ["sito", "normale"] and o["windows"] == ["mio sito", "auto", "auto"], o
    hidden, html, exp = o["cartelle"]
    assert hidden is False and exp == "true" and "&lt;sito>" in html and "<sito>" not in html and html.count('aria-checked="true"') == 1, html
    assert html.count('class="ct"') >= 3 and "chat nuova" in html, html   # .ct = nomi dell'utente: mai tradotti
    assert o["scelta"] == [["/api/send", {"text": "/cartella ~/progetti/annulla"}], True, "false"], o["scelta"]
    assert o["attuale"] == [0, True] and o["indietro"] == [True, True] and o["richiude"] is True, o
    assert all(x in o["modi"] for x in ("piano", "sola lettura", "normale", "personalizzato", ">auto<")) and o["modo"] == ["/api/tools", {"act": "perm_setup", "level": "auto"}], o["modi"]
    assert o["occupato"][0] == 0 and "sto già rispondendo" in o["occupato"][1][0][1], o["occupato"]
    assert o["no"][0] is True and o["no"][1][0][0] == "sys err" and o["sparisce"] is True, o


def test_eventi_e_stato_collegati():
    """I pezzi fuori dal blocco: stato a ogni giro PRIMA della home, pulsante solo dall'evento, password → porta toccata."""
    loop = _cut("async function loop() {", "let offTimer = null;")
    assert loop.index("kindSeen(d.state)") < loop.index("chooseMode()") and loop.count("kindSeen(") == 1
    assert 'case "to_code": toCode(e.text); break;' in _cut("function handle(e) {", "// metadati")
    login = _cut('$("#doadmin").onclick', '$("#apass").onkeydown')
    assert "enterKind(lastDoor())" in login and login.index("d.guest") < login.index("enterKind")   # un ospite con la password non sceglie il tipo
    assert "/api/send" not in _block() and "clearTray" not in _block()   # nulla parte da solo, bozza e allegati restano
    assert "setKind(" not in _cut("async function chooseMode() {", "function openBg()")   # tornare in primo piano non cambia mai tipo


# ---------------------------------------------------------------- server
@web
async def test_pulsante_anche_nelle_altre_lingue(w):
    """Il modello risponde nella lingua dell'interfaccia: può scrivere il nome tradotto del pulsante."""
    def offers():
        return [x["text"] for x in w.hub.events if x["type"] == "to_code"]
    await w.kind("chat")
    for lang, cat in LANGS:
        await w.say("/clear")
        w.fc.outcome = core.Outcome(True, f"Sorry. {cat[kinds.GO_CODE]}!")
        await w.say(HARD + "come rinominare i file")
        assert offers() == [HARD + "come rinominare i file"], (lang, offers())
    await w.say("/clear")
    w.fc.outcome = core.Outcome(True, "Il codice della strada continua a cambiare: in code, a volte.")
    await w.say(HARD + "la strada")
    assert offers() == []


def test_avvisi_di_chi_risponde_in_inglese():
    """Trovato provando la pagina in tedesco: due avvisi di ogni turno restavano in italiano."""
    with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
        for why in ("conversazione lunga (~9000 tk)", "richiesta lunga", "riferimenti a file/codice/comandi", "richiesta di lavoro sul progetto", "messaggio breve senza lavoro sul progetto",
                    "parola imparata: sito"):
            t = str(i18n.tr(f"orchestratore: task fast ({why})"))
            assert t.startswith("orchestrator: task fast (") and not re.search(r"lunga|riferimenti|richiesta|messaggio|imparata", t), t
        for why in ("regola fissa", "l'hai chiesto tu", "codice di sicurezza"):
            t = str(i18n.tr(f"Claude Sonnet, ragionamento medium ({why})"))
            assert t.startswith("Claude Sonnet, reasoning medium (") and why not in t, t


@web
async def test_nomi_delle_cartelle_mai_tradotti(w):
    for n in ("annulla", "chiudi", "Chat salvate"):
        (w.base / n).mkdir()
    with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
        assert "unknown" in (e := (await w.req("POST", "/api/kind", {"kind": "x"}))[1]["error"]), e   # si parla davvero inglese
        r = (await w.req("GET", "/api/kind"))[1]
    assert {"annulla", "chiudi", "Chat salvate"} <= {x["name"] for x in r["folders"]}, r


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix265: {ok}/{len(ts)} OK")
    raise SystemExit(ok != len(ts))
