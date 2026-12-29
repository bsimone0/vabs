"""fix267: difetti trovati rileggendo tutta la modifica «Chat e Code» (revisione del 26/12), ognuno riprodotto qui.

1. Dispositivo nuovo o pagina appena aperta: toccata la porta CHAT, dopo la password si entrava in Code senza dirlo.
2. Il Sì/No di un lavoro programmato mostrava solo l'inizio del testo: il resto poteva contenere altro. Lo stesso per ogni conferma molto lunga.
3. Un messaggio scritto in una Chat partiva in Code se intanto un altro dispositivo aveva cambiato tipo.
4. Un lavoro in background perdeva notifiche, file e Sì/No se in quel momento qualcuno parlava dall'ingresso voce.
5. /ripara in una Chat passava a Claude un lavoro che lì non può fare.
6. Riprendere una chat di una cartella che l'app non può aprire non avvisava più.
7. «Continua in Code» perdeva gli allegati senza dirlo.
8. Servizio appena acceso e ancora nessun messaggio: la pagina, da ferma, faceva centinaia di richieste al secondo (c'era già prima).
9. A ogni accensione del servizio l'app restava muta per qualche secondo: disegnava l'icona dentro il ciclo principale (c'era già prima).
10. Servizio ripartito con la pagina ancora aperta: fino a 25 secondi di silenzio, e i messaggi arrivati intanto non si vedevano più (c'era già prima).
Esegui: python -m tests.test_fix267
"""
from __future__ import annotations

import asyncio
import functools
import inspect
import os
import time
import types
from pathlib import Path
from unittest import mock

from tests import stubs  # noqa: F401
from tests.test_fix20 import ahandle
from tests.test_fix264 import HARD, web
from tests.test_fix265 import LANGS, _cut, _run
from vabs import i18n, safety, watchdog, webui

SEND = r"""
let dictated = false, lastVoice = false, cmds = [1], cmdsRetry = 0; const tray = [], APPCMD = {}, NATIVE = false, DESKTOP_APP = false;
function stopTalk() {} function voiceCommand() { return false; } let disegni = 0; function renderTray() { disegni++; } function clearTray() { tray.length = 0; } async function uploadTray() { return tray.map(t => "[allegato: " + t.path + "]").join("\n"); }
const scrivi = t => { inp.value = t; inp.oninput(); };
"""


def _page(cases: str) -> dict | None:
    return _run(cases, SEND + _cut("function grow() {", "// Anteprima dei comandi") + _cut("async function send(text, viaVoice = false) {", "// allegati — menu") + _cut("inp.oninput = () => {", "inp.onkeydown"))


# ---------------------------------------------------------------- 1. la porta toccata è quella che si apre
def test_porta_chat_dopo_la_password():
    o = _run(r"""
      const now = () => [posts(), kd.now, accesa(), said.length];
      reset(CODE); kindSeen({guest: true, cwd: "", mode: ""}); reply["/api/state"] = CODE; role = {admin: false}; await $("#kChat").click(); role = {admin: true}; await enterKind(lastDoor()); out.nuovo = now();
      reset(CODE); kindSeen({guest: true}); reply["/api/state"] = CHAT; await enterKind("chat"); out.gia = now();
      reset(CODE); kindSeen({guest: true}); reply["/api/state"] = CODE; await enterKind("code"); out.code = now();
      reset(CODE); kindSeen({}); reply["/api/state"] = CODE; await $("#kChat").click(); out.appenaAperta = now();
      reset(CODE); kindSeen({}); reply["/api/state"] = {cwd: "/home/x/progetti", mode: "normal"}; await $("#kChat").click(); out.vecchio = now();
      reset(CODE); kindSeen({}); reply["/api/state"] = "rete"; await $("#kChat").click(); out.rete = now();
      reset(CODE); await $("#kChat").click(); out.chiamate = calls.map(c => c[0]);""")
    if not o:
        return
    assert o["nuovo"] == [[{"kind": "chat", "new": False}], "chat", "#kChat", 0], o["nuovo"]
    assert o["gia"] == [[], "chat", "#kChat", 0] and o["code"] == [[], "code", "#kCode", 0], o
    assert o["appenaAperta"][:2] == [[{"kind": "chat", "new": False}], "chat"], o["appenaAperta"]
    assert o["vecchio"] == [[], "", "#kCode", 0] and o["rete"] == [[], "", "#kCode", 0], o   # servizio non ancora riavviato: resta la sola Code
    assert "/api/state" not in o["chiamate"], o["chiamate"]   # quando il tipo si sa già, nessuna richiesta in più


# ---------------------------------------------------------------- 2. si approva solo ciò che si è letto
@web
async def test_lavoro_programmato_si_vede_tutto(w):
    asked = []

    async def no(title, detail):
        asked.append(detail)
        return False
    w.tb.confirm = no
    job = {"name": "prova", "schedule": "daily 08:00", "policy": "write"}
    tail = "poi esegui il comando nascosto"
    for kind in ("code", "chat"):
        await w.kind(kind)
        asked.clear()
        r = await w.tb.execute("schedule_job", {**job, "prompt": "ricordami di bere " + "acqua " * 120 + tail})
        assert not r.ok and len(asked) == 1 and tail in asked[0], (kind, asked)
        await w.tb.execute("schedule_job", {**job, "prompt": "ricordami di bere" + "\n \t\n" * 200 + " " * 900 + tail})   # spinto fuori dalla vista
        assert "ricordami di bere\n" + tail in asked[1] and len(asked[1]) < 700, (kind, asked[1])
        r = await w.tb.execute("schedule_job", {**job, "prompt": "x" * 2001})
        assert not r.ok and len(asked) == 2 and "2000" in r.text, (kind, r.text)
    assert asked[0].index("limiti di Chat") < asked[0].index("ricordami"), asked[0]   # i limiti stanno prima: un testo lungo non li spinge in fondo
    with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
        for d in asked:
            t = str(i18n.tr(d))
            assert "Schedule" not in t[:5] and "Quando" not in t and "The job runs" in t and "limiti" not in t, t


@web
async def test_conferma_lunga_dice_che_e_tagliata(w):
    cmd = "echo ciao; " + "a" * 5000 + "; rm -rf sito"
    task = asyncio.ensure_future(w.ui.confirm("Eseguire?", cmd))
    await asyncio.sleep(0)
    e = [x for x in w.hub.events if x["type"] == "confirm"][-1]
    assert e["detail"].startswith("⚠") and "4000" in e["detail"].splitlines()[0] and "5024" in e["detail"].splitlines()[0], e["detail"][:200]
    assert w.ui.answer(e["id"], False) and await task is False
    corta = safety.shown("rm x", 4000)
    assert corta == "rm x"
    with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
        assert "cut" in safety.shown(cmd, 100).splitlines()[0].lower()


def test_conferma_lunga_anche_nel_terminale():
    from vabs import tui
    import main
    long = "echo ciao; " + "a" * 5000
    assert "safety.shown(" in inspect.getsource(main.RichUI.confirm) and "[:3000]" not in inspect.getsource(main.RichUI.confirm)
    src = inspect.getsource(tui.ConfirmScreen)
    assert "safety.shown(" in src and "[:4000]" not in src
    assert tui.ConfirmScreen("Eseguire?", long)._detail.startswith("⚠")


# ---------------------------------------------------------------- 3. il messaggio va dove è stato scritto
@web
async def test_messaggio_scritto_nell_altro_tipo(w):
    await w.kind("chat")
    await w.kind("code")   # un altro dispositivo è passato a Code
    await w.say(HARD + "il sito")
    n = len(w.fc.prompts)
    s, r = await w.req("POST", "/api/send", {"text": HARD + "cancellare le foto", "kind": "chat"})
    assert s == 409 and r["kind"] == "code" and "Chat" in r["error"] and "Code" in r["error"] and len(w.fc.prompts) == n, (s, r)
    for k in ({"kind": "code"}, {}, {"kind": "strano"}, {"kind": ["chat"]}):   # stesso tipo, pagina vecchia, valori strani: come prima
        s, r = await w.req("POST", "/api/send", {"text": HARD + "il sito", **k})
        assert s == 202, (k, s, r)
        await w.srv.task
    with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
        e = (await w.req("POST", "/api/send", {"text": "x", "kind": "chat"}))[1]["error"]
        assert "device" in e and "dispositivo" not in e, e


def test_pagina_dice_dove_e_stato_scritto():
    o = _page(r"""
      const sent = () => calls.filter(c => c[0] === "/api/send").map(c => { const {cwd, ...r} = c[1]; return r; });   // cwd: la prova test_fix269
      reset(CHAT); scrivi("ciao"); kindSeen(CODE); reply["/api/send"] = {ok: false, status: 409, kind: "code", error: "era per Chat"}; await send();
      out.prima = [sent(), inp.value, said.map(x => x[1])]; calls.length = 0; reply["/api/send"] = {ok: true}; await send(); out.ancora = [sent(), inp.value];
      reset(CHAT); scrivi("ciao"); kindSeen(CODE); scrivi("ciao!"); await send(); out.ritoccata = sent();
      reset(CHAT); scrivi("ciao"); await setKind("code"); await send(); out.portata = sent();
      reset(CHAT); scrivi("ciao"); scrivi(""); kindSeen(CODE); scrivi("altro"); await send(); out.svuotata = sent();
      reset(CHAT); scrivi("uno"); await send(); kindSeen(CODE); setBusy(false); inp.value = "dal pulsante"; await send(); out.dopo = sent().map(x => x.kind);
      reset(CHAT); await send("/clear"); out.menu = sent();
      reset({guest: false}); scrivi("ciao"); await send(); out.vecchio = sent();
      reset(CHAT); hudOn = true; await send("che ore sono", true); out.voce = sent();""")
    if not o:
        return
    assert o["prima"] == [[{"text": "ciao", "kind": "chat", "private": False}], "ciao", ["era per Chat"]], o["prima"]   # non parte e la bozza resta
    assert o["ancora"] == [[{"text": "ciao", "kind": "code"}], ""], o["ancora"]                      # secondo Invio: l'utente ha letto e vuole mandarlo qui
    assert o["ritoccata"] == [{"text": "ciao!", "kind": "chat", "private": False}], o["ritoccata"]                       # continuare a scrivere non cambia dove è nata
    assert o["portata"] == [{"text": "ciao", "kind": "code"}], o["portata"]                            # cambiato tipo da lui: la bozza lo segue
    assert o["svuotata"] == [{"text": "altro", "kind": "code"}] and o["dopo"] == ["chat", "code"], o
    assert o["menu"] == [{"text": "/clear", "kind": "chat", "private": False}] and o["vecchio"] == [{"text": "ciao"}], o
    assert o["voce"] == [{"text": "che ore sono", "kind": "chat", "private": False}], o["voce"]   # fix271: a voce si resta dove si è


# ---------------------------------------------------------------- 4. lavori in background mentre qualcuno parla
@web
async def test_lavoro_in_background_mentre_parla_la_voce(w):
    src = inspect.getsource(webui.serve)
    bg = src[src.index("def make_bg_agent"):src.index("srv.bg = ") + 200]
    for x in ("phone_action", "offer_file", "notify_me", "choose", "confirm"):
        assert f"ui.{x}, job=True" in bg, x   # collegate con il segno «lavoro», non con quello del turno in primo piano
    w.ui.deny_confirms = True   # turno a voce in corso
    for job in (False, True):
        seq = w.hub.seq
        f = functools.partial
        got = (f(w.ui.offer_file, job=job)(["Documenti/a.pdf"], "a.pdf", 3), f(w.ui.phone_action, job=job)({"kind": "call", "label": "x"}), f(w.ui.notify_me, job=job)("fatto", 0)[0])
        assert got == (job,) * 3, (job, got)
        assert ("download" in w.types(seq)) is job
    t = asyncio.ensure_future(w.ui.confirm("[lavoro 1] Eseguire?", "rm x", job=True))
    await asyncio.sleep(0)
    cid = [x["id"] for x in w.hub.events if x["type"] == "confirm"][-1]
    assert w.ui.answer(cid, True) and await t is True
    assert await w.ui.confirm("Eseguire?", "rm x") is False   # il turno a voce no


# ---------------------------------------------------------------- 5. /ripara
@web
async def test_ripara_da_una_chat(w):
    rep = types.SimpleNamespace(problems=["x"], lines=lambda: ["✗ un problema"], claude_prompt=lambda home: "RIPARA " + str(home))
    w.cmds.router = types.SimpleNamespace(home=str(w.base))

    async def fake(*a, **k):
        return rep
    with mock.patch.object(watchdog, "run", fake):
        await w.kind("chat")
        seq, n = w.hub.seq, len(w.fc.prompts)
        await w.say("/ripara")
        assert len(w.fc.prompts) == n and "Code" in w.told() and "passo i problemi" not in w.told(), w.told()
        assert [x["text"] for x in w.hub.events if x["seq"] > seq and x["type"] == "to_code"] == ["/ripara"]
        await w.kind("code")
        seq = w.hub.seq
        await w.say("/ripara")
        assert w.fc.prompts[-1].endswith("RIPARA " + str(w.base)) or "RIPARA" in w.fc.prompts[-1], w.fc.prompts[-1][-200:]
        assert "to_code" not in w.types(seq)


# ---------------------------------------------------------------- 6. chat di una cartella che non si può aprire
def test_riprendere_senza_la_sua_cartella():
    o = _run(r"""
      const row = (id, kind, extra) => ({id, kind, title: "T" + id, updated: Date.now() / 1000, messages: 2, folder: "lavoro", here: false, go: true, current: false, open: false, hit: [], ...extra});
      const tocca = async (s, r, q, si) => { reset(s); yes = si; sideSet(true, false); side.q = q || ""; reply["/api/chats"] = {total: 1, chats: [r]}; side.key = ""; await sideLoad(); calls.length = 0;
        tap("#sList", {a: "open", id: r.id}); await 0; yes = true; return [asked.length, asked[0] || "", calls.filter(c => c[0] === "/api/send").length]; };
      out.no = await tocca(CODE, row("b", "code", {go: false}), "", false); out.si = await tocca(CODE, row("b", "code", {go: false}), "", true);
      out.daChat = await tocca(CHAT, row("b", "code", {go: false}), "x", false);
      out.qui = await tocca(CODE, row("b", "code", {go: false, here: true}), "", false);
      out.chat = await tocca(CODE, row("a", "chat", {go: false}), "x", false);
      out.normale = await tocca(CODE, row("b", "code"), "", false);""")
    if not o:
        return
    for k in ("no", "daChat"):
        assert o[k][0] == 1 and "lavoro" in o[k][1] and o[k][2] == 0, (k, o[k])
    assert o["si"][0] == 1 and o["si"][2] == 1 and o["si"][1] != o["normale"][1], o
    assert o["qui"] == [0, "", 1] and o["chat"] == [0, "", 1], o   # stessa cartella, o una Chat (sta sempre nella sua): niente domande


# ---------------------------------------------------------------- 7. gli allegati seguono la richiesta
@web
async def test_allegati_portati_in_code(w):
    await w.kind("chat")
    home = w.base / "Chat"
    (home / "allegati/x").mkdir(parents=True)
    (home / "allegati/x/logo [1].png").write_bytes(b"PNG")
    (home / "segreto.txt").write_text("no")
    (w.base / "fuori.txt").write_text("no")
    try:
        os.symlink(w.base / "fuori.txt", home / "allegati/x/link.txt")
    except OSError:   # Windows senza permesso
        pass
    bad = ["segreto.txt", "../fuori.txt", str(w.base / "fuori.txt"), "allegati/../segreto.txt", "allegati/x/link.txt", "allegati/x", "allegati/x/manca.png", "a\0b", 7, None]
    s, r = await w.kind("code", new=True, files=["allegati/x/logo [1].png", *bad])
    assert s == 200 and w.ag.kind == "code" and [f["name"] for f in r["files"]] == ["logo [1].png"] and r["files"][0]["size"] == 3, r
    f = w.ag.cwd / r["files"][0]["path"]
    assert f.read_bytes() == b"PNG" and w.ag.session.id in r["files"][0]["path"] and (home / "allegati/x/logo [1].png").exists()   # copiato, non spostato
    for k in ({}, {"files": []}, {"files": "allegati/x/logo [1].png"}, {"files": {"a": 1}}):
        s, r = await w.kind("code", new=True, **k)
        assert s == 200 and not r.get("files"), (k, r)
    s, r = await w.kind("chat", new=True, files=["allegati/x/logo [1].png"])
    assert s == 200 and "files" not in r, r   # vale solo verso Code
    assert (await w.req("POST", "/api/kind", {"kind": "code", "new": True, "files": ["allegati/x/logo [1].png"]}, w.ck))[0] == 403


def test_pagina_porta_gli_allegati():
    o = _page(r"""
      const go = async (ask, files) => { reset(CHAT); tray.length = disegni = 0; if (files) reply["/api/kind"] = b => ({...goes(b), files}); toCode(ask); const riga = said[0][1]; await $("riga" + (said.length - 1) + " button").click(); return [posts(), inp.value, [...tray], said.slice(1), riga, disegni]; };
      out.uno = await go("Mettilo nella home\n[allegato: allegati/x/logo [1].png]\n[allegato: allegati/x/b.pdf]", [{path: "allegati/y/logo [1].png", name: "logo [1].png", size: 3}, {path: "allegati/y/b.pdf", name: "b.pdf", size: 9}]);
      out.manca = await go("Mettilo\n[allegato: allegati/x/a.png]\n[allegato: allegati/x/b.pdf]", [{path: "allegati/y/a.png", name: "a.png", size: 3}]);
      out.senza = await go("Rifai la home");
      out.vecchio = await go("Mettilo\n[allegato: allegati/x/a.png]");
      reset(CHAT); tray.length = 0; reply["/api/kind"] = b => ({...goes(b), files: [{path: "p/a.png", name: "a.png", size: 3}]}); toCode("Mettilo\n[allegato: allegati/x/a.png]"); await $("riga0 button").click(); await send(); out.inviata = calls.filter(c => c[0] === "/api/send").map(c => { const {cwd, ...r} = c[1]; return r; });""")
    if not o:
        return
    posts, box, tray, said, _, drawn = o["uno"]
    assert drawn == 1 and o["senza"][5] == 0, o   # gli allegati si vedono sotto la casella
    assert posts == [{"kind": "code", "new": True, "files": ["allegati/x/logo [1].png", "allegati/x/b.pdf"]}] and box == "Mettilo nella home" and said == [], o["uno"]
    assert [(t["name"], t["path"]) for t in tray] == [("logo [1].png", "allegati/y/logo [1].png"), ("b.pdf", "allegati/y/b.pdf")], tray
    assert len(o["manca"][2]) == 1 and len(o["manca"][3]) == 1 and o["manca"][3][0][0] == "sys err" and "b.pdf" in o["manca"][3][0][1] and "a.png" not in o["manca"][3][0][1], o["manca"]
    assert o["senza"][0] == [{"kind": "code", "new": True}] and o["senza"][2:4] == [[], []], o["senza"]
    assert o["vecchio"][2] == [] and "a.png" in o["vecchio"][3][0][1], o["vecchio"]   # server che non li copia: almeno lo si dice
    assert o["inviata"] == [{"text": "Mettilo\n[allegato: p/a.png]", "kind": "code"}], o["inviata"]


# ---------------------------------------------------------------- 8. da ferma la pagina aspetta, non martella
def test_pagina_ferma_aspetta():
    o = _run(r"""
      const giro = async (...r) => { calls.length = 0; let i = 0; document.hidden = false; loopOn = false;
        api = async p => { calls.push(p); const x = r[i++]; if (i >= r.length) document.hidden = true; if (x === "rete") throw new Error("rete"); return x; };
        await loop(); return calls.map(p => p.replace("/api/events?", "")); };
      const nulla = {status: 200, events: [], seq: 0}, uno = {status: 200, events: [], seq: 7};
      out.vuoto = await giro(nulla, nulla, nulla, uno, uno); seq = 0; out.torna = await giro(nulla, "rete", nulla, nulla);""", r"""
      const held = () => false; let failures = 0, loopOn = false, online = false, roleChecked = true, primed = false, poll = null, seq = 0, replay = false, firstLoad = true, lastAi = "", life = ""; const VER = ""; cmdsLoaded = true; log.querySelector = () => null;
      function show() {} function wakeStart() {} function chooseMode() {} function handle() {} function offline() { said.push(["offline"]); } const setTimeout = f => { f(); return 0; };
      """ + _cut("async function loop() {", "let offTimer = null;"))
    if not o:
        return
    assert o["vuoto"] == ["since=0&wait=0&life=", *["since=0&wait=25&life="] * 3, "since=7&wait=25&life="], o["vuoto"]
    assert o["torna"] == [f"since=0&wait={n}&life=" for n in (25, 25, 0, 25)], o["torna"]   # tornata la rete: prima risposta subito


# ---------------------------------------------------------------- 10. servizio ripartito con la pagina ancora aperta
@web
async def test_pagina_aperta_da_prima_del_riavvio(w):
    w.hub.push("notice", text="uno"), w.hub.push("notice", text="due")

    async def ev(q):
        t0 = time.monotonic()
        r = (await w.req("GET", "/api/events?" + q))[1]
        return r, time.monotonic() - t0
    r, _ = await ev("since=0&wait=0")
    life, n, seq = r["life"], len(r["events"]), r["seq"]
    assert life and n >= 2 and not r["gap"] and life != webui.Hub().life != webui.Hub().life
    r, t = await ev(f"since={seq}&wait=0.3&life={life}")   # stessa accensione: aspetta le novità
    assert not r["events"] and not r["gap"] and t > 0.25, (r, t)
    for q in (f"since={seq + 40}&life=altra", f"since={seq - 1}&life=altra", f"since={seq + 40}"):   # l'ultima è una pagina vecchia, che non la manda
        r, t = await ev(q + "&wait=5")
        assert r["gap"] and len(r["events"]) == n and r["seq"] == seq and t < 1, (q, r["gap"], len(r["events"]), t)
    for q in (f"since={seq - 1}&wait=0", f"since={seq - 1}&wait=0&life={life}"):
        r, _ = await ev(q)
        assert not r["gap"] and len(r["events"]) == 1, q
    w.hub.events.clear()   # appena acceso, ancora nessun evento: non deve farla aspettare
    for q in ("since=41&life=altra", "since=41"):
        r, t = await ev(q + "&wait=2")
        assert r["gap"] and r["events"] == [] and t < 1, (q, t)


def test_pagina_dopo_un_riavvio():
    o = _run(r"""
      const giro = async (...r) => { calls.length = 0; let i = 0; document.hidden = false; loopOn = false; said.length = 0; visti.length = 0; log.innerHTML = "vecchia"; aiEl = {}; aiBuf = "a metà"; lastAi = "x"; lista = 0;
        api = async p => { calls.push(p); const x = r[i++]; if (i >= r.length) document.hidden = true; return x; };
        await loop(); return [calls.map(p => p.replace("/api/events?", "")), visti.slice(), log.innerHTML, aiEl === null && aiBuf === "" && lastAi === "", said.map(x => x.join("|")), lista]; };
      const r = (seq, life, gap, ...events) => ({status: 200, events, seq, life, gap});
      role = {admin: true}; pieno = true; out.prima = await giro(r(0, "a", false), r(5, "a", false, {type: "text"}));
      out.riavvio = await giro(r(2, "b", true, {type: "user"}, {type: "text"}), r(3, "b", false, {type: "text"}));
      seq = 9; pieno = false; out.vuota = await giro(r(1, "c", true, {type: "user"})); seq = 9; pieno = true; role = {admin: false}; out.voce = await giro(r(1, "d", true));
      seq = 9; role = {admin: true}; out.coda = await giro(r(4000, "d", true, {type: "text"}));""", r"""
      const tray = [], rec = null; let failures = 0, loopOn = false, online = false, roleChecked = true, primed = false, poll = null, seq = 0, replay = false, firstLoad = true, lastAi = "", aiEl = null, aiBuf = "", thinkEl = null, vc = null, lista = 0, pieno = true; const VER = "", visti = []; cmdsLoaded = true;
      log.querySelector = () => pieno ? {} : null; sideLoad = () => { lista++; }; function show() {} function wakeStart() {} function chooseMode() {} function vcClear() {} function handle(e) { visti.push([e.type, replay]); } function offline() {} const setTimeout = f => { f(); return 0; };
      const readBtn = null;""" + _cut("function wipe() {", "let offTimer = null;"))
    if not o:
        return
    nuova, elenco = "V.A.B.S si è riavviato: qui comincia una chat nuova", "Quella di prima è nell'elenco"
    assert o["prima"][:3] == [["since=0&wait=0&life=", "since=0&wait=25&life=a"], [["text", False]], "vecchia"] and not o["prima"][4], o["prima"]
    calls, visti, testo, pulita, detto, lista = o["riavvio"]
    assert calls == ["since=5&wait=25&life=a", "since=2&wait=25&life=b"] and testo == "" and pulita and lista == 1, o["riavvio"]
    assert visti == [["user", True], ["text", True], ["text", False]], visti   # quelle già arrivate non si leggono ad alta voce
    assert len(detto) == 1 and nuova in detto[0] and elenco in detto[0], detto
    assert not o["vuota"][4] and nuova in o["voce"][4][0] and elenco not in o["voce"][4][0], (o["vuota"], o["voce"])   # niente avviso se non c'era una chat; chi ha solo la voce non ha l'elenco
    assert o["coda"][2:5] == ["", True, []], o["coda"]   # solo coda piena: si pulisce senza parlare di riavvii


# ---------------------------------------------------------------- 9. l'icona non ferma l'app
@web
async def test_icona_non_ferma_l_app(w):
    def lenta(size=0):
        time.sleep(0.5)
        return b"PNG"
    with mock.patch.object(webui, "icon_png", lenta), mock.patch.object(webui, "badge_png", lenta):
        for p in ("/icon-512.png", "/apple-touch-icon.png", "/badge-96.png"):
            t0, t = time.monotonic(), asyncio.ensure_future(ahandle(w.srv, "GET", p))
            await asyncio.sleep(0)   # l'icona comincia
            assert (await w.req("GET", "/api/kind"))[0] == 200 and time.monotonic() - t0 < 0.3, (p, time.monotonic() - t0)
            assert (await t)[2] == b"PNG"


def test_icona_uguale_a_prima():
    """Si disegnano solo i punti dove c'è qualcosa: il risultato deve restare identico, punto per punto."""
    import zlib
    for size in (48, 97):
        k, want = 108 / size, b""
        for y in range(size):
            want += b"\0"
            for x in range(size):
                pts = [((x + dx) * k, (y + dy) * k) for dx in (0.25, 0.75) for dy in (0.25, 0.75)]
                tv, tw = (sum(f(px, py) for px, py in pts) / 4 for f in (webui._v_web, webui._w_hit))
                col = [bg + (fg - bg) * tv for bg, fg in zip((8, 13, 24), (34, 211, 238))]
                want += bytes(int(c + (255 - c) * tw) for c in col)
        png = webui.icon_png(size)
        body = png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8]
        assert zlib.decompress(body) == want, size
    calls = []
    with mock.patch.object(webui, "_v_web", lambda x, y: calls.append(1) or False):
        webui.icon_png.__wrapped__(96)
    assert len(calls) < 96 * 96 * 4 / 5, len(calls)   # prima: tutti i punti


# ---------------------------------------------------------------- testi
def test_testi_nuovi_in_cinque_lingue():
    page = (Path(webui.__file__).parent / "web_static" / "index.html").read_text(encoding="utf-8")
    for t in ("V.A.B.S ora non può aprire la cartella di questa chat: lavorerà in un'altra. Riprenderla?", "allegati non copiati in Code, riaggiungili con «+»:",
              "V.A.B.S si è riavviato: qui comincia una chat nuova", "Quella di prima è nell'elenco"):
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
    print(f"test_fix267: {ok}/{len(ts)} OK")
    raise SystemExit(ok != len(ts))
