"""fix268: difetti di «Chat e Code» trovati facendo rileggere la modifica pubblicata ad altre IA (26/12), ognuno riprodotto qui.

1. Un lavoro programmato da una Chat girava con gli strumenti di Code (comandi compresi): il divieto della Chat finiva lì.
2. In una Chat «cerca in tutte le note» leggeva anche i riassunti delle chat di lavoro degli altri progetti.
3. Il Sì/No sull'accensione del controllo dello schermo non riconosceva `from vabs.screen import …` e simili.
4. Un allegato scelto in una Chat finiva nella cartella del progetto se intanto un altro dispositivo era passato a Code,
   e tornando indietro il messaggio indicava un file che lì non c'era.
5. Tornando a Code con la cartella dell'ultima chat non più apribile, la chat si riapriva in un'altra senza dirlo.
6. La ricerca fra le chat si fermava a 50 risultati senza dirlo; l'eliminazione non diceva che gli allegati restano.
Esegui: python -m tests.test_fix268
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from tests import stubs  # noqa: F401
from tests.test_fix81 import _Vault
from tests.test_fix264 import HARD, _box, web
from tests.test_fix265 import LANGS, _cut, _run
from tests.test_step11 import env, run
from vabs import cli_admin, i18n, kinds, mcp_server, notes, safety, scheduler, webui
from vabs.sessions import SessionStore
from vabs.tools import ToolBox

OLD_JOB = {"name", "schedule", "prompt", "directory", "action", "policy", "fresh", "enabled", "session", "notify"}   # campi che una versione di prima conosce
JOB = {"name": "notizie", "schedule": "daily 08:00", "prompt": "riassumi le notizie", "policy": "write"}


# ---------------------------------------------------------------- 1. lavoro programmato da una Chat
def test_il_lavoro_ricorda_da_dove_viene():
    with tempfile.TemporaryDirectory() as t, mock.patch.object(scheduler, "install", lambda job: ["ok"]):
        tb, ask, base = _box(t)
        assert run(tb.execute("schedule_job", JOB)).ok
        file = tb.data / "jobs.json"
        row, = json.loads(file.read_text())
        assert row["kind"] == "chat" and scheduler.JobStore(tb.data).get("notizie").kind == "chat", row
        assert "limiti di Chat" in ask.asked[0][1] and "strumenti di Code" not in ask.asked[0][1], ask.asked[0][1]
        with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
            en = str(i18n.tr(ask.asked[0][1]))
            assert "Chat" in en and "limiti" not in en and "lavoro" not in en, en
        tb.kind = "code"
        assert run(tb.execute("schedule_job", {**JOB, "name": "report"})).ok and "Chat" not in ask.asked[1][1].replace(str(tb.root), "")
        rows = {r["name"]: r for r in json.loads(file.read_text())}
        # una versione di prima salta i lavori con campi che non conosce, e al primo salvataggio li perde: quelli di Code devono restarle leggibili
        assert set(rows["report"]) == OLD_JOB and rows["notizie"]["kind"] == "chat", rows


def _run_job(e, **job):
    """Esegue il lavoro come fa il timer e restituisce la ToolBox che ha usato."""
    made = []

    class Box(ToolBox):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            made.append(self)
    scheduler.JobStore(e.data).add(scheduler.Job("report", "daily 09:00", "dimmi ciao", str(e.work), **job))
    with mock.patch.object(cli_admin, "ToolBox", Box), mock.patch.object(cli_admin, "notify", lambda *a, **k: None):
        for _ in range(2):   # la seconda volta continua la stessa chat
            assert run(cli_admin.run_job("report", e.router, e.free, e.san, e.home, e.data)) == 0
    return made[-1]


def test_il_lavoro_di_una_chat_gira_da_chat():
    with env() as e:
        e.free.attest("groq")
        tb = _run_job(e, kind="chat", policy="write")
        r = run(tb.execute("run_bash", {"command": "touch fatto"}))
        assert r.refused and r.text == kinds.DENIED and not (e.work / "fatto").exists(), r.text
        assert tb.kind == "chat" and tb.guard.sealed
        (meta, _), = SessionStore(e.data).list({"report"})
        assert kinds.kind_of(meta) == "chat" and meta.messages >= 2   # nell'elenco delle Chat, e la seconda volta l'ha ripresa


def test_il_lavoro_di_code_resta_come_prima():
    with env() as e:
        e.free.attest("groq")
        tb = _run_job(e, policy="write")
        r = run(tb.execute("run_bash", {"command": "echo ciao"}))
        assert tb.kind == "code" and not tb.guard.sealed and r.text != kinds.DENIED and (r.ok or os.name == "nt"), r.text   # su Windows niente gabbia: ogni comando chiede conferma, e qui non c'è nessuno
        (meta, _), = SessionStore(e.data).list({"report"})
        assert kinds.kind_of(meta) == "code"
    with env() as e:   # valore strano nel file (scritto a mano o da una versione futura): nel dubbio i limiti restano
        e.free.attest("groq")
        assert _run_job(e, kind="Chat").kind == "chat"


# ---------------------------------------------------------------- 2. note degli altri progetti
def test_note_in_una_chat():
    with _Vault() as tmp, tempfile.TemporaryDirectory() as t:
        tb, _, base = _box(t)
        site = base / "sito"
        notes.write_note(site, "Rifatto il login del lampione con la libreria nuova", "chat", title="lavoro sul lampione")
        notes.write_note(site, "Il dentista dell'utente si chiama Lampione", "nota")
        notes.write_note(tb.root, "Parlato del lampione in giardino", "chat")
        (tmp / "vault" / "sito" / "scritta a mano.md").write_text("Lampione: preventivo del cliente\n")   # senza tipo: è roba del progetto
        (tmp / "vault" / "libera.md").write_text("lampione: nota libera dell'utente\n")

        async def tool(kind, every):
            tb.kind = kind
            return (await tb.execute("search_notes", {"query": "lampione", "all_projects": every})).text

        async def team(kind, every):
            tm = mcp_server.Team(tb.root, home=tb.root, data=tmp / "data")
            tm.redact = lambda x: x
            ans = await mcp_server.Server(tm, kind).handle({"id": 1, "method": "tools/call", "params": {"name": "cerca_note", "arguments": {"query": "lampione", "tutti_i_progetti": every}}})
            return ans["result"]["content"][0]["text"]
        for ask in (tool, team):
            mine, chat, code = (asyncio.run(ask(*a)) for a in (("chat", False), ("chat", True), ("code", True)))
            for text in (mine, chat, code):
                assert "giardino" in text and "nota libera" in text, (ask.__name__, text)
            assert "dentista" not in mine and "dentista" in chat and "dentista" in code, (ask.__name__, chat)   # «ricorda che…» detto altrove: si ritrova
            for secret in ("login", "preventivo"):
                assert secret not in mine and secret not in chat and secret in code, (ask.__name__, secret, chat)


# ---------------------------------------------------------------- 3. accensione dello schermo
def test_accendere_lo_schermo_importando_il_modulo():
    for c in ('python3 -c "from vabs.screen import set_enabled; set_enabled(1)"', 'python3 -c "import vabs.screen as s; s.set_enabled(1)"',
              'python3 -c "from vabs import screen as s; s.cli([])"', 'python3 -c "from vabs import kinds, screen as s"', "python3 -m vabs.screen",
              "python3 - <<'E'\nfrom vabs import (\n    kinds,\n    screen as s)\ns.switch(1)\nE", "python3 -c \"import importlib; importlib.import_module('vabs.screen')\"",
              'cd vabs && python3 -c "from screen import set_enabled"', 'python3 -c "from .screen import *"', "A=on; ./vabs.sh --schermo $A", './vabs.sh --schermo="$A"',
              "./vabs.sh --schermo $(echo on)", "./vabs.sh --screen `echo on`"):
        assert safety.turns_on_screen(c), c
    for c in ("cat vabs/screen.py", "git log -- vabs/screen.py", "python -m tests.test_fix182", 'python3 -c "from screen import draw"', "sed -n 1,40p vabs/screen.py",
              'python3 -c "from vabs import safety; print(1)"', "echo screen", "xdg-screensaver status", 'python3 -c "from vabs import kinds"; ls screen', "grep -n 'def cli' vabs/screen.py", "./vabs.sh --schermo off", "./vabs.sh --schermo stato",
              "grep -n -- '--schermo' README.md"):
        assert not safety.turns_on_screen(c), c


# ---------------------------------------------------------------- 4. allegati mentre un altro dispositivo cambia tipo
@web
async def test_allegato_scritto_per_l_altro_tipo(w):
    async def up(name, kind=None):
        h = {"x-filename": name, "cookie": w.admin, "x-vabs": "1", **({"x-kind": kind} if kind is not None else {})}
        s, _, b = await w.srv.handle(webui.Request("POST", "/api/upload", h, b"dati"))
        return int(s[:3]), json.loads(b)
    await w.say("/cartella sito")
    s, r = await up("foto.jpg", "chat")   # scelto in Chat, ma ora V.A.B.S è in un progetto
    assert s == 409 and r["kind"] == "code" and "Chat" in r["error"] and "Code" in r["error"], (s, r)
    assert not (w.base / "sito" / "allegati").exists()
    for kind in ("code", None, "", "boh"):   # stesso tipo, o pagina di prima che non lo dice
        s, r = await up("a.txt", kind)
        assert s == 200 and (w.base / "sito" / r["path"]).read_bytes() == b"dati", (kind, s, r)
    await w.kind("chat")
    s, r = await up("b.txt", "code")
    assert s == 409 and r["kind"] == "chat" and not (w.base / "Chat" / "allegati").exists(), (s, r)


UP = r"""
let dictated = false, lastVoice = false, cmds = [1], cmdsRetry = 0; const APPCMD = {}, NATIVE = false, DESKTOP_APP = false, ups = [], dove = [], URL = {revokeObjectURL() {}, createObjectURL: () => "blob:"}; let upload = () => ({ok: true, path: "p"});
function stopTalk() {} function voiceCommand() { return false; } document.createElement = t => new El(t); El.prototype.append = El.prototype.appendChild = function () {};
async function fetch(p, o) { ups.push([decodeURIComponent(o.headers["X-Filename"] || o.headers["X-From-PC"]), o.headers["X-Kind"]]); dove.push(decodeURIComponent(o.headers["X-Cwd"] || "")); const d = upload(ups.length); return {ok: !d.error, status: d.error ? 409 : 200, json: async () => d}; }
const scrivi = t => { inp.value = t; inp.oninput(); }, file = n => ({name: n, size: 3, type: ""}), mandati = () => calls.filter(c => c[0] === "/api/send").map(c => c[1]), inviati = () => mandati().map(({cwd, ...r}) => r);   // cwd: la prova test_fix269
let ora = null, partiti = []; const ALTRO = {...CODE, cwd: "/home/x/progetti/altro"};   // il servizio finto sa dove si trova e rifiuta come quello vero
const no = (k, d) => ora.kind && (k !== ora.kind || d !== ora.cwd) ? {error: "era per " + k + " " + d, ...ora} : null, sta = s => { ora = s; kindSeen(s); };   // sta = un altro dispositivo lo sposta e la pagina lo sa già
const invio = b => { const r = b.text[0] === "/" && !b.kind ? null : no(b.kind, b.cwd); if (!r) partiti.push(b); return r || {ok: true}; }, carica = n => no(ups[n - 1][1], dove[n - 1]) || {ok: true, path: ora.kind + "/" + n};
const pulisci = s => { reset(ora = s); ups.length = dove.length = tray.length = partiti.length = 0; pin(); upload = carica; reply["/api/send"] = invio; reply["/api/kind"] = b => { ora = b.kind === "chat" ? CHAT : CODE; return goes(b); }; };
"""


def _page(cases: str) -> dict | None:
    return _run(cases, UP + _cut("function grow() {", "// Anteprima dei comandi") + _cut("async function send(text, viaVoice = false) {", "// allegati — menu") + _cut("const tray = [];", 'for (const id of ["attf"') + _cut("inp.oninput = () => {", "inp.onkeydown"))


def test_pagina_allegati_e_cambio_di_tipo():
    o = _page(r"""
      const chi = () => partiti.map(({text, kind}) => [text, kind]);
      pulisci(CHAT); attach(file("a.jpg")); scrivi("Guarda"); ora = CODE;   // un altro dispositivo passa a Code e la pagina non lo sa ancora
      await send(); out.fermo = [ups.slice(), inviati(), said.map(x => x[1]), tray.length, inp.value];
      await send(); out.secondo = [ups.slice(1), chi(), tray.length];

      pulisci(CHAT); attach(file("a.jpg")); scrivi("Guarda"); reply["/api/send"] = BUSY; await send(); await send(); out.una = ups.length;   // caricato, messaggio non partito: stesso posto = non si ricarica
      sta(CODE); sta(CHAT); await send(); out.tornato = ups.length;
      reply["/api/send"] = invio; sta(CODE); await send(); await send(); out.altrove = [ups.map(x => x[1]), chi()];
      pulisci(CODE); attach(file("a.jpg")); scrivi("Guarda"); reply["/api/send"] = BUSY; await send(); reply["/api/send"] = invio; sta(ALTRO); await send(); await send(); out.cartella = [dove.slice(), chi()];   // anche un altro progetto è un altro posto

      pulisci(CHAT); reply["/api/kind"] = b => { ora = CODE; return {...goes(b), files: [{path: "p/a.png", name: "a.png", size: 3}]}; }; toCode("Mettilo\n[allegato: allegati/x/a.png]"); await $("riga0 button").click();
      out.portato = tray.length; sta(CHAT); await send(); await send(); out.perso = [chi(), said[said.length - 1][1], tray.length, ups.length]; sta(CODE); await send(); await send(); out.ritrovato = [chi(), ups.length];

      pulisci(CHAT); attach(file("a.jpg")); scrivi("Guarda"); sta(CODE); await send(); await send(); out.bozza = ups.map(x => x[1]);   // la pagina sa già del cambio, ma la bozza era per Chat
      pulisci(CODE); attach(file("a.jpg")); upload = n => { const r = carica(n); sta(CHAT); return r; }; await send(); out.solo_foto = [chi(), tray.length]; upload = carica; await send(); out.poi = [ups.map(x => x[1]), chi()];   // solo un allegato, V.A.B.S spostato DURANTE il caricamento: si ferma, e il secondo Invio lo ricarica dove serve
      pulisci(CHAT); hudOn = true; attach(file("a.jpg")); await send("guarda", true); out.voce = [ups.slice(), chi()];   // a voce: allegato e messaggio nella stessa chat (fix271)""")
    if not o:
        return
    assert o["fermo"][0] == [["a.jpg", "chat"]] and o["fermo"][1] == [] and "era per chat" in o["fermo"][2][0] and o["fermo"][3:] == [1, "Guarda"], o["fermo"]
    assert o["secondo"] == [[["a.jpg", "code"]], [["Guarda\n[allegato: code/2]", "code"]], 0], o["secondo"]
    assert o["una"] == 1 and o["tornato"] == 1, o
    assert o["altrove"] == [["chat", "code"], [["Guarda\n[allegato: code/2]", "code"]]], o["altrove"]
    assert [x.split("/")[-1] for x in o["cartella"][0]] == ["sito", "altro"] and o["cartella"][1] == [["Guarda\n[allegato: code/2]", "code"]], o["cartella"]
    assert o["portato"] == 1 and o["perso"][0] == [] and "a.png: allegato non disponibile qui" in o["perso"][1] and o["perso"][2:] == [1, 0], o["perso"]   # copiato in Code: di qua non c'è, e lo si dice
    assert o["ritrovato"] == [[["Mettilo\n[allegato: p/a.png]", "code"]], 0], o["ritrovato"]
    assert o["bozza"] == ["chat", "code"], o["bozza"]
    assert o["solo_foto"] == [[], 1] and o["poi"] == [["code", "chat"], [["Guarda gli allegati.\n[allegato: chat/2]", "chat"]]], o
    assert o["voce"] == [[["a.jpg", "chat"]], [["guarda\n[allegato: chat/1]", "chat"]]], o["voce"]


# ---------------------------------------------------------------- 5. chat riaperta in un'altra cartella
@web
async def test_tornare_a_code_senza_la_sua_cartella(w):
    def warned(seq):
        return [x["text"] for x in w.hub.events if x["seq"] > seq and x["type"] == "command" and "⚠" in x["text"]]
    await w.say("/cartella sito")
    code = await w.say(HARD + "il sito")
    await w.kind("chat")
    seq = w.hub.seq
    await w.kind("code")
    assert w.ag.session.id == code and w.ag.cwd == w.base / "sito" and warned(seq) == []
    await w.kind("chat")
    (w.base / "sito").rename(w.base / "sito-nuovo")
    seq = w.hub.seq
    assert (await w.kind("code"))[0] == 200 and w.ag.session.id == code and w.ag.cwd == w.base
    why, = warned(seq)
    assert "sito" in why and [x["type"] for x in w.hub.events if x["seq"] > seq][-1] == "command", why   # dopo la chat riaperta, o sparirebbe con lei


# ---------------------------------------------------------------- 6. ricerca ed eliminazione
@web
async def test_la_ricerca_dice_se_ce_ne_sono_altre(w):
    for i in range(4):
        await w.say(HARD + f"la luna {i}")
        w.ag.clear()
    with mock.patch.object(webui.WebServer, "CHATS_FOUND", 3):
        s, r = await w.req("GET", "/api/chats?q=luna")
        assert s == 200 and len(r["chats"]) == 3 and r["more"] is True, r
        for q, n in (("?q=luna%203", 1), ("?q=niente", 0), ("", None)):
            s, r = await w.req("GET", "/api/chats" + q)
            assert s == 200 and not r.get("more") and n in (None, len(r["chats"])), (q, r)
    with mock.patch.object(webui.WebServer, "CHATS_FOUND", 4):   # esattamente quante ce ne stanno: non ne manca nessuna
        assert not (await w.req("GET", "/api/chats?q=luna"))[1].get("more")


def test_pagina_ricerca_ed_eliminazione():
    o = _page(r"""
      const riga = {id: "1", kind: "chat", title: "Luna", updated: 1, messages: 2, state: "", folder: "Chat", here: true, go: false, current: false, open: false, hit: []}, vedi = (q, d) => { side.q = q; side.d = d; sidePaint(); return $("#sList").innerHTML; };
      out.tante = vedi("luna", {total: 1, more: true, chats: [riga]}); out.poche = vedi("luna", {total: 1, chats: [riga]}); out.elenco = vedi("", {total: 1, chats: [riga]});""")
    if o:
        assert "altri risultati" in o["tante"] and "altri risultati" not in o["poche"] + o["elenco"], o
    page = (Path(webui.__file__).parent / "web_static" / "index.html").read_text(encoding="utf-8")
    ask, = [x for x in page.splitlines() if "Eliminare per sempre questa chat e il suo riassunto?" in x]
    assert "gli allegati" in ask, ask


# ---------------------------------------------------------------- segnalati ma non veri: restano provati
@web
async def test_riprendere_una_chat_aperta_in_un_altro_processo(w):
    """Due IA: «/resume di una chat dell'altro tipo cambia tipo anche se poi la ripresa fallisce»."""
    await w.kind("chat")
    chat = await w.say(HARD + "la luna")
    await w.kind("code")
    prima = w.now()
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        (w.st.dir / f"{chat}.live").write_text(str(other.pid))
        for key in (chat, chat[:-1]):
            seq = w.hub.seq
            w.srv.send("/resume " + key, True)
            await w.srv.task
            assert w.now() == prima and webui.IN_USE in [x.get("text") for x in w.hub.events if x["seq"] > seq], w.now()
    finally:
        other.kill()
        other.wait()


# ---------------------------------------------------------------- testi
def test_testi_nuovi_in_cinque_lingue():
    page = (Path(webui.__file__).parent / "web_static" / "index.html").read_text(encoding="utf-8")
    for t in ("allegato non disponibile qui: riaggiungilo con «+»", "Ci sono altri risultati: aggiungi una parola per restringere la ricerca.",
              "Eliminare per sempre questa chat e il suo riassunto? I file creati, gli allegati e le note di memoria restano."):
        assert t in page, t
        for lang, cat in LANGS:
            assert cat.get(t) and cat[t] != t, (lang, t)


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix268: {ok}/{len(ts)} OK")
    raise SystemExit(ok != len(ts))
