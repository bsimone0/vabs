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
const window = {}, matchMedia = () => ({matches: true, addEventListener() {}}), confirm = t => { asked.push(t); return yes; };
const log = $("#log"), inp = $("#in"), LOC = "it-IT", T = s => s, esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
let localStorage = {}, role = {admin: true}, busy = false, hudOn = false, cmdsLoaded = false;
async function api(p, body) { calls.push(body === undefined ? [p] : [p, body]); const r = reply[p.split("?")[0]]; if (r === "rete") throw new Error("rete"); return typeof r === "function" ? r(body) : r || {}; }
function add(cls, html) { const e = $("riga" + said.length); said.push([cls, html]); return e; }
function setBusy(b) { busy = b; } function hudMsg(t) { said.push(["hud", t]); } function toEnd() {} function grow() {} function paintSug() {} function loadCmds() {}
async function loadRole() { return role; } function paintAdmin() { sideInit(); } function enterGuest() { said.push(["ospite"]); }
const tap = (box, d) => $(box).onclick({target: {closest: () => ({dataset: d, closest: () => ({dataset: {id: d.id}, querySelector: () => null})})}, stopPropagation() {}});
const CODE = {kind: "code", cwd: "/home/x/progetti/sito", mode: "normal"}, CHAT = {kind: "chat", cwd: "/home/x/progetti/Chat", mode: "normal"};
const goes = b => ({ok: true, kind: b.kind, folder: b.kind === "chat" ? "~/progetti/Chat" : "~/progetti/sito", cwd: (b.kind === "chat" ? CHAT : CODE).cwd, mode: "normal", folders: []});
const BUSY = {ok: false, status: 409, error: "sto già rispondendo: aspetta o premi Stop"};
const reset = s => { calls.length = said.length = asked.length = 0; focused = ""; busy = false; hudOn = false; role = {admin: true}; reply = {"/api/kind": goes, "/api/send": {ok: true}, "/api/chats": {total: 0, chats: []}}; localStorage = {};
  $("#gate").c.add("show"); $("#apw").c.clear(); inp.value = ""; document.body.c.clear(); side.q = ""; side.edit = null; if (s) kindSeen(s); calls.length = 0; };
const posts = () => calls.filter(c => c[0] === "/api/kind" && c[1]).map(c => c[1]), out = {};
"""


def _run(cases: str, more: str = "") -> dict | None:
    if not shutil.which("node"):
        print("  (node assente: comportamento della pagina non provato)")
        return None
    code = DOM + _side() + _block() + _cut("window.vabsBack = () => {", '$("#chips").style.display = "none";\n$("#tts")') + \
        more + "\n(async () => {" + cases + "\nconsole.log(JSON.stringify(out)); })().catch(e => { console.error(e); process.exit(1); });"
    with tempfile.TemporaryDirectory() as t:   # da file: su Windows la riga di comando ha un limite di lunghezza
        f = Path(t) / "pagina.js"
        f.write_text(code, encoding="utf-8")
        r = subprocess.run(["node", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------- struttura e testi
def test_tre_porte():
    gate = _cut('<div class="doors">', '<div class="aspbar">')
    assert re.findall(r'id="(g\w+)"', gate) == ["gVoice", "gVoiceNote", "gChat", "gCode"]
    assert re.findall(r"<b>([^<]+)</b>", gate) == ["PARLA", "CHAT", "CODE"]
    assert "CONTROLLO" not in HTML and "il controllo)" not in HTML and "voce/admin" not in HTML   # il vecchio nome non resta da nessuna parte


def test_solo_i_pulsanti_di_code_spariscono_in_chat():
    chips = _cut('<div class="chips" id="chips">', '<div id="sug">')
    co = [t for t in re.findall(r"<button[^>]*>", chips) if 'class="co"' in t]
    assert sorted(re.search(r'(?:id|data-cmd)="([^"]+)"', t).group(1) for t in co) == ["/mode auto", "/mode normal", "/mode strict", "cDiff"]
    assert "body[data-kind=chat] .co{display:none}" in HTML
    assert re.search(r"@media \(max-height:480px\).*?#gate \.doors\{flex-direction:row", HTML, re.S)   # telefono in orizzontale: tre porte in riga, tutte visibili
    assert "#krow{display:none}" in HTML and "body.adm[data-kind=code] #krow{display:flex" in HTML   # cartella e modalità: solo in Code, solo admin
    assert "body[data-kind=old] #gChat{display:none}" in HTML
    assert '"#krow"' in _side()   # sotto il velo della barra non si tocca


def test_testi_in_cinque_lingue():
    keys = set(re.findall(r'T\("([^"]+)"\)', _side() + _block()))
    keys |= {x for row in re.findall(r"const MODES = (\{.*?\});", _block(), re.S) for x in re.findall(r'"([^"]+)"', row)}
    html = _cut('<div class="doors">', '<div class="aspbar">') + _cut('<div class="hbar">', '<div id="core"') + _cut('<aside id="side"', "</aside>") + _cut('<div id="krow">', "<footer>") + _cut('<div class="chips" id="chips">', '<div id="sug">') \
        + re.search(r'<button[^>]*id="cHome".*?>', HTML).group(0)
    keys |= set(re.findall(r'(?:title|aria-label|placeholder)="([^"]+)"', html)) | {t.strip() for t in re.findall(r"<(?:b|span|button|p)[^>]*>([^<]+)<", html) if re.search(r"[A-Za-z]{2}", t)}
    keys -= {"V.A.B.S", "online"}   # nome e indirizzo del PC: non si traducono
    keys |= set(re.findall(r'"(voce spenta[^"]*)"', HTML)) - {"voce spenta"}
    assert {"PARLA", "CHAT", "CODE", "Chat o Code", "Continua in Code", "Le chat di prima sono in Code"} <= keys and len(keys) > 45, sorted(keys)
    for lang, cat in LANGS:
        assert not (miss := [k for k in keys if k not in cat]), (lang, miss)
        assert (cat["CHAT"], cat["CODE"], cat["Chat"], cat["Code"]) == ("CHAT", "CODE", "Chat", "Code"), lang   # i nomi delle due porte sono uguali ovunque
        assert "CONTROLLO" not in cat, lang


# ---------------------------------------------------------------- comportamento
def test_porta_salvata_non_valida():
    o = _run(r"""
      out.v = [undefined, "", "code", "chat", "CHAT", "root", "constructor"].map(v => { localStorage = v === undefined ? {} : {vabsKind: v}; return lastDoor(); });
      localStorage = new Proxy({}, {get() { throw new Error("vietato"); }, set() { throw new Error("vietato"); }}); out.vietato = lastDoor();""")
    if o:
        assert o == {"v": ["code", "code", "code", "chat", "code", "code", "code"], "vietato": "code"}, o


def test_porte():
    o = _run(r"""
      const now = () => [posts(), kd.now, document.body.dataset.kind, $("#kName").textContent, $("#gate").c.has("show"), localStorage.vabsMode || "", $("#apw").c.has("show")];
      reset(CODE); await openDoor("chat"); out.cambia = now(); out.premuti = [$("#kChat").attrs["aria-pressed"], $("#kCode").attrs["aria-pressed"]];
      reset(CHAT); await openDoor("chat"); out.stessa = now();
      reset(CODE); reply["/api/kind"] = BUSY; await openDoor("chat"); out.occupato = [now(), [...said]];
      reset(CODE); reply["/api/kind"] = "rete"; await openDoor("chat"); out.rete = [kd.now, said.length, $("#gate").c.has("show")];
      reset(CODE); role = {admin: false}; await openDoor("chat"); out.password = [now(), focused, localStorage.vabsKind];
      role = {admin: true}; await enterKind(lastDoor()); out.dopo = now();
      reset(CODE); await Promise.all([openDoor("chat"), openDoor("chat"), openDoor("code")]); out.doppio = [posts(), kd.now];""")
    if not o:
        return
    assert o["cambia"] == [[{"kind": "chat", "new": False}], "chat", "chat", "Chat", False, "admin", False] and o["premuti"] == ["true", "false"], o["cambia"]
    assert o["stessa"] == [[], "chat", "chat", "Chat", False, "admin", False], o["stessa"]
    now, said = o["occupato"]   # si entra lo stesso, dove si sta lavorando (lì c'è Stop), e si dice perché
    assert now[1:] == ["code", "code", "Code", False, "admin", False], now
    assert len(said) == 1 and said[0][0] == "sys err" and "Code" in said[0][1] and "sto già rispondendo" in said[0][1], said
    assert o["rete"] == ["code", 1, False], o["rete"]
    now, focus, door = o["password"]
    assert now[0] == [] and now[4] is True and now[6] is True and focus == "#apass" and door == "chat", o["password"]
    assert o["dopo"][0] == [{"kind": "chat", "new": False}] and o["dopo"][1] == "chat" and o["dopo"][4] is False, o["dopo"]
    assert o["doppio"] == [[{"kind": "chat", "new": False}], "chat"], o["doppio"]


def test_server_non_ancora_riavviato():
    """Pagina nuova, servizio vecchio: niente porta Chat, elenco senza tipo, Code funziona come il vecchio «Controllo»."""
    o = _run(r"""
      reset({mode: "normal", cwd: "/home/x/progetti", busy: false}); out.kind = [kd.now, document.body.dataset.kind, $("#kName").textContent];
      await openDoor("code"); out.entra = [calls.map(c => c[0]), $("#gate").c.has("show"), said];
      reset(CODE); kindSeen({guest: true, kind: "code"}); out.ospite = [kd.now, document.body.dataset.kind, $("#kName").textContent];
      reset({...CODE, kind: "constructor"}); out.strano = document.body.dataset.kind;""")
    if o:
        assert o["kind"] == ["", "old", ""] and o["ospite"] == ["", "guest", ""] and o["strano"] == "old", o
        assert o["entra"] == [["/api/state", "/api/chats?n=80"], False, []], o["entra"]   # fix267: prima chiede il tipo; se il server non lo dice, è quello vecchio


def test_elenco_per_tipo():
    o = _run(r"""
      const row = (id, kind, extra) => ({id, kind, title: "T" + id, updated: Date.now() / 1000, messages: 2, folder: kind === "chat" ? "Chat" : "sito", here: false, go: true, current: false, open: false, hit: [], ...extra});
      const open = async (s, d, q) => { reset(s); sideSet(true, false); side.q = q || ""; reply["/api/chats"] = d; calls.length = 0; side.key = ""; await sideLoad(); return [calls.map(c => c[0]), $("#sList").innerHTML]; };
      out.chat = await open(CHAT, {total: 0, chats: []}); out.code = await open(CODE, {total: 0, chats: []});
      out.cerca = await open(CHAT, {total: 2, chats: [row("a", "chat", {here: true}), row("b", "code")]}, "pippo & c");
      out.normale = await open(CODE, {total: 1, chats: [row("b", "code")]});
      await open(CHAT, {total: 2, chats: [row("a", "chat"), row("b", "code")]}, "x"); tap("#sList", {a: "open", id: "b"}); await 0; out.altro = [asked.length, calls.pop()];
      await open(CODE, {total: 1, chats: [row("b", "code")]}); yes = false; tap("#sList", {a: "open", id: "b"}); await 0; out.stesso = [asked.length, calls.filter(c => c[0] === "/api/send").length]; yes = true;
      await open(CHAT, {total: 0, chats: []}); const dopo = tap("#sList", {a: "tocode"}); await dopo; out.vai = [posts(), kd.now, document.body.c.has("side")];
      reset(CODE); sideSet(true, false); reply["/api/chats"] = {total: 0, chats: []}; await sideLoad(); const prima = $("#sList").innerHTML; await $("#kChat").click(); await new Promise(r => setTimeout(r, 5));
      out.ridipinto = [prima !== $("#sList").innerHTML, $("#sList").innerHTML.includes("tocode")];
      reset(CODE); sideSet(true, false); side.q = "abc"; $("#sQ").value = "abc"; await $("#kCode").click(); out.pulisce = [side.q, $("#sQ").value, posts()];
      reset(CODE); sideSet(true, false); busy = true; await $("#kChat").click(); out.occupato = [posts(), $("#sMsg").textContent, kd.now];
      reset(CODE); sideSet(true, false); side.edit = "a"; side.d = {chats: [], total: 0}; calls.length = 0; kindSeen(CHAT); out.rinomina = [side.edit, calls.map(c => c[0])];
      await open(CODE, {total: 1, chats: [row("b", "code")]}); calls.length = 0; kindSeen(CHAT); tap("#sList", {a: "open", id: "b"}); await 0; out.vecchiotocco = calls.filter(c => c[0] === "/api/send").length;""")
    if not o:
        return
    assert o["chat"][0] == ["/api/chats?n=80&kind=chat"] and "Le chat di prima sono in Code" in o["chat"][1] and 'data-a="tocode"' in o["chat"][1], o["chat"]
    assert o["code"][0] == ["/api/chats?n=80&kind=code"] and "tocode" not in o["code"][1], o["code"]
    url, html = o["cerca"]
    assert url == ["/api/chats?n=80&q=pippo%20%26%20c"], url   # la ricerca guarda in tutte e due
    a, b = [x for x in html.split("<li ")[1:]]
    small = [re.search(r"<small>(.*?)</small>", x, re.S).group(1) for x in (a, b)]
    assert small[0].startswith("Chat · ") and "📁" not in small[0] and small[1].startswith("Code · ") and "📁 sito" in small[1], small
    assert not re.search(r"<small>Code", o["normale"][1]), o["normale"]   # nell'elenco normale il tipo sarebbe sempre lo stesso
    assert o["altro"] == [0, ["/api/send", {"text": "/resume b"}]], o["altro"]   # passare di tipo si vede già dal risultato: nessuna domanda in più
    assert o["stesso"] == [1, 0], o["stesso"]                                    # cambiare cartella in Code: come prima si chiede
    assert o["vai"] == [[{"kind": "code", "new": False}], "code", True], o["vai"]
    assert o["ridipinto"] == [True, True], o["ridipinto"]
    assert o["pulisce"] == ["", "", []] and o["occupato"][0] == [] and "sto già rispondendo" in o["occupato"][1] and o["occupato"][2] == "code", o
    assert o["vecchiotocco"] == 0, o   # cambiato il tipo, finché non arriva l'elenco nuovo quello vecchio non si tocca
    assert o["rinomina"] == [None, ["/api/chats?n=80&kind=chat"]], o["rinomina"]   # tipo cambiato da un altro dispositivo mentre si rinomina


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


def test_a_voce_si_resta_dove_si_e():
    """fix271: la voce lavora in Chat o in Code, dove si è; il nome sta in alto nello schermo della voce e un tocco lo cambia."""
    o = _run(r"""
      const nome = () => [kd.now, $("#hkind").textContent, $("#hkind").hidden];
      reset(CODE); role = {admin: false, voice: true}; kindSeen(CODE); out.solo_voce = [nome(), $("#hkind").disabled];
      role.admin_set = true; await $("#gChat").click(); out.prima = [posts(), nome(), localStorage.vabsKind, $("#apw").c.has("show"), focused, $("#gerr").textContent];
      role = {admin: true}; await enterKind(lastDoor()); out.dopo = [posts(), nome(), $("#hkind").disabled];
      reset({guest: true}); out.ospite = $("#hkind").hidden;
      reset(CODE); hudOn = true; $("#hme").textContent = "detto prima"; await $("#hkind").click(); out.voce = [posts(), nome(), $("#hme").textContent, [...said]];
      reset(CODE); hudOn = true; $("#hme").textContent = "detto prima"; reply["/api/kind"] = BUSY; await $("#hkind").click(); out.voce_no = [kd.now, $("#hme").textContent, said];""")
    if o:
        assert o["solo_voce"] == [["code", "Code", False], True] and o["ospite"] is True, o   # chi può solo parlare vede dove va la sua voce; per cambiarlo serve la password
        assert o["prima"] == [[], ["code", "Code", False], "chat", True, "#apass", "Per scrivere o cambiare serve la password"], o["prima"]   # e dice perché la chiede
        assert o["dopo"] == [[{"kind": "chat", "new": False}], ["chat", "Chat", False], False], o["dopo"]
        assert o["voce"] == [[{"kind": "chat", "new": False}], ["chat", "Chat", False], "", [["hud", ""]]], o["voce"]
        assert o["voce_no"][:2] == ["code", "detto prima"] and "sto già rispondendo" in o["voce_no"][2][0][1], o["voce_no"]
    assert "talkInCode" not in HTML and "stay" not in _cut("async function send(text, viaVoice = false) {", "// allegati — menu")


def test_tocca_e_parla_con_un_tocco():
    """fix271: PARLA ascolta subito, senza un secondo tocco. Aperta dall'assistente o dalla frase di avvio (nessun dito) decide autoParla, che prima può salutare."""
    o = _run(r"""
      const prova = async (dito, f) => { ascolta = 0; rec = hudErr = null; busy = nega = esce = false; f && f(); await $("#gVoice").onclick({isTrusted: dito}); return ascolta; };
      $("#core").onclick = () => { ascolta++; };
      out.v = [await prova(true), await prova(false), await prova(true, () => { nega = true; }), await prova(true, () => { busy = true; }), await prova(true, () => { esce = true; }), await prova(true, () => { rec = {}; })];""",
             r"""let rec = null, hudErr = null, ascolta = 0, nega = false, esce = false;
      function enterHud() { hudOn = true; } async function voicePerms() { if (nega) hudErr = {t: "Microfono negato"}; if (esce) hudOn = false; }
      """ + _cut('$("#gVoice").onclick', '$("#doadmin").onclick'))
    if o:
        assert o["v"] == [1, 0, 0, 0, 0, 0], o   # tocco vero · senza dito · microfono negato · sta rispondendo · uscito intanto · già in ascolto


def test_riga_di_code():
    o = _run(r"""
      reset(CODE); out.riga = [$("#kDir b").textContent, $("#kMode b").textContent];
      reset({...CODE, cwd: "C:\\Users\\x\\progetti\\mio sito\\", mode: "auto"}); out.windows = [$("#kDir b").textContent, $("#kMode b").textContent, document.body.dataset.mode];
      const rows = [{name: "progetti", path: "~/progetti", here: false}, {name: "<sito>", path: "~/progetti/sito", here: true}, {name: "annulla", path: "~/progetti/annulla", here: false}];
      const open = async () => { reset(CODE); reply["/api/kind"] = b => b ? goes(b) : {kind: "code", mode: "normal", folder: "~/progetti/sito", folders: rows}; popClose(); await $("#kDir").click(); };
      await open(); out.cartelle = [$("#kpop").hidden, $("#kpop").innerHTML, $("#kDir").attrs["aria-expanded"]]; await tap("#kpop", {i: "2"}); out.scelta = [calls.pop(), $("#kpop").hidden, $("#kDir").attrs["aria-expanded"]];
      await open(); calls.length = 0; await tap("#kpop", {i: "1"}); out.attuale = [calls.length, $("#kpop").hidden];
      await open(); $("#gate").c.clear(); out.indietro = [window.vabsBack(), $("#kpop").hidden]; await open(); await $("#kDir").click(); out.richiude = $("#kpop").hidden;
      reset(CODE); popClose(); await $("#kMode").click(); out.modi = $("#kpop").innerHTML; await tap("#kpop", {i: "2"}); out.modo = calls.pop();
      reset(CODE); await $("#kMode").click(); busy = true; await tap("#kpop", {i: "0"}); out.occupato = [calls.length, [...said]];
      reset(CODE); popClose(); reply["/api/kind"] = {error: "solo admin"}; await $("#kDir").click(); out.no = [$("#kpop").hidden, [...said]];
      reset(CODE); await $("#kMode").click(); kindSeen(CHAT); out.sparisce = $("#kpop").hidden;""")
    if not o:
        return
    assert o["riga"] == ["sito", "✅ normale"] and o["windows"] == ["mio sito", "⚡ auto", "auto"], o
    hidden, html, exp = o["cartelle"]
    assert hidden is False and exp == "true" and "&lt;sito>" in html and "<sito>" not in html and html.count('aria-checked="true"') == 1, html
    assert html.count('class="ct"') >= 3 and "chat nuova" in html, html   # .ct = nomi dell'utente: mai tradotti
    assert o["scelta"] == [["/api/send", {"text": "/cartella ~/progetti/annulla"}], True, "false"], o["scelta"]
    assert o["attuale"] == [0, True] and o["indietro"] == [True, True] and o["richiude"] is True, o
    assert all(x in o["modi"] for x in ("👁 sola lettura", "✅ normale", "⚡ auto")) and o["modo"] == ["/api/send", {"text": "/mode auto"}], o["modi"]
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
