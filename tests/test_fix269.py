"""fix269: secondo giro delle altre IA (26/12) sulle correzioni di fix268 e sulle schermate dell'app con dati finti.

1. In Code un altro dispositivo può cambiare progetto: il messaggio scritto per il primo partiva nel secondo (contava solo Chat o Code), e due
   progetti con lo stesso nome in cartelle diverse sembravano lo stesso posto anche per gli allegati.
2. Una nota «ricorda che…» ritoccata in Obsidian non si trovava più da una Chat (contava la forma esatta della prima riga).
3. Dopo un 409 la pagina aspettava il giro successivo per sapere dov'è V.A.B.S: con la rete lenta anche il secondo Invio veniva respinto.
4. Uso: in una Chat le righe tecniche su chi risponde sembravano errori; non era chiaro cosa cambia fra Parla, Chat e Code né a cosa serve il selettore.
Esegui: python -m tests.test_fix269
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from tests import stubs  # noqa: F401
from tests.test_fix81 import _Vault
from tests.test_fix264 import HARD, web
from tests.test_fix265 import HTML, LANGS, _cut, _run
from tests.test_fix266 import HANDLE
from tests.test_fix268 import _page
from vabs import i18n, notes, webui

DOORS = {"gVoiceNote": "a voce: tocca e parla", "gChat": "scrivi: domande, testi, ricerche, foto e file", "gCode": "lavora sui tuoi progetti e ne cambia i file"}
NEXT = "apre una chat nuova in Code, che può modificare i tuoi file: la richiesta è già scritta, la invii tu"


# ---------------------------------------------------------------- 1. scritto per un progetto, arrivato in un altro
@web
async def test_messaggio_scritto_per_un_altro_progetto(w):
    a, b = w.base / "cliente-a" / "sito", w.base / "clientè-b" / "sito"
    here, there = (str(d.relative_to(w.base)) for d in (a, b))   # «\\» su Windows
    for d in (a, b):
        d.mkdir(parents=True)

    async def send(text=HARD + "la home", **k):
        s, r = await w.req("POST", "/api/send", {"text": text, **k})
        if s < 300:
            await w.srv.task
        return s, r

    async def up(cwd):
        h = {"x-filename": "a.txt", "cookie": w.admin, "x-vabs": "1", "x-kind": "code", **({"x-cwd": quote(cwd)} if cwd else {})}
        s, _, body = await w.srv.handle(webui.Request("POST", "/api/upload", h, b"dati"))
        return int(s[:3]), json.loads(body)
    await w.say("/cartella clientè-b/sito")   # da un altro dispositivo
    assert w.srv.state()["cwd"] == str(b)
    before = w.now()
    for text in (HARD + "la home", "/undo"):   # anche un comando: annullerebbe nel progetto sbagliato
        s, r = await send(text, kind="code", cwd=str(a))
        assert s == 409 and r["kind"] == "code" and here in r["error"] and there in r["error"], (s, r)
        assert w.now() == before and not w.srv.busy()
    with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
        en = str(i18n.tr(r["error"]))
        assert en != r["error"] and here in en and there in en and "press Send again" in en, en
    s, r = await up(str(a))
    assert s == 409 and r["kind"] == "code" and not (a / "allegati").exists() and not (b / "allegati").exists(), (s, r)
    for cwd in (str(b), ""):   # stesso posto, o pagina che non lo dice
        s, r = await up(cwd)
        assert s == 200 and (b / r["path"]).read_bytes() == b"dati", (cwd, s, r)
    for k in ({"cwd": str(b)}, {}, {"cwd": ""}, {"cwd": 7}, {"cwd": None}):
        s, r = await send(kind="code", **k)
        assert s < 300, (k, s, r)
    s, r = await send(kind="chat", cwd=str(a))   # se è cambiato anche il tipo, conta quello
    assert s == 409 and "Chat" in r["error"] and "Code" in r["error"], (s, r)


def test_pagina_messaggio_per_un_altro_progetto():
    o = _page(r"""
      const qui = (d, busy = false) => ({kind: "code", cwd: "/home/x/" + d + "/sito", mode: "normal", busy}), A = qui("a"), B = qui("b"), dove_ = () => mandati().filter(x => x.text[0] !== "/").map(x => x.cwd);
      const solo = c => { reply["/api/send"] = b => b.text[0] === "/" || b.cwd === c.cwd ? {ok: true} : {error: "era per l'altra", kind: "code"}; reply["/api/state"] = c; };
      pulisci(A); solo(B); scrivi("Guarda"); kindSeen(B); await send(); out.fermo = [dove_(), inp.value, said.map(x => x[1])]; await send(); out.secondo = [dove_(), inp.value];
      pulisci(A); solo(B); scrivi("Guarda"); await send(); await send(); out.tardi = dove_();   // la pagina non lo sapeva ancora
      pulisci(A); solo(B); scrivi("Guarda"); await sideCmd("/cartella ~/b/sito"); inp.oninput(); kindSeen(qui("b", true)); kindSeen(B); busy = false; await send(); out.mia = [dove_(), inp.value];   // cambiata da qui: la bozza la segue
      pulisci(A); solo(A); scrivi("Guarda"); await sideCmd("/mode auto"); kindSeen(qui("a", true)); kindSeen(A); busy = false; kindSeen(B); await send(); out.dopo = dove_();   // il comando di prima non c'entra: il cambio è di un altro
      pulisci(A); attach(file("a.jpg")); kindSeen(B); await send(); out.foto = [dove.slice(), dove_()];
      pulisci({cwd: "/home/x/sito", mode: "normal"}); scrivi("ciao"); await send(); out.vecchio = mandati();""")
    if o:
        a, b = "/home/x/a/sito", "/home/x/b/sito"
        assert o["fermo"] == [[a], "Guarda", ["era per l'altra"]] and o["secondo"] == [[a, b], ""], o
        assert o["tardi"] == [a, b] and o["mia"] == [[b], ""] and o["dopo"] == [a], o
        assert o["foto"] == [[b], [b]] and o["vecchio"] == [{"text": "ciao"}], o


@web
async def test_il_cambio_dice_la_cartella_intera(w):
    for kind in ("chat", "code"):
        s, r = await w.kind(kind)
        assert s == 200 and r["cwd"] == w.srv.state()["cwd"] == str(w.ag.cwd), r   # stesso testo dello stato: la pagina li confronta


def test_pagina_cartelle_con_lo_stesso_nome():
    o = _page(r"""
      const qui = d => ({kind: "code", cwd: d, mode: "normal"});
      pulisci(qui("/home/x/progetti/cliente-a/sito")); attach(file("a.jpg")); scrivi("Guarda"); reply["/api/send"] = {error: "aspetta"}; await send(); await send(); out.fermo = ups.length;
      kindSeen(qui("/home/x/progetti/cliente-b/sito")); await send(); out.altro = ups.length;
      pulisci(CHAT); const la = "/home/x/progetti/sito"; reply["/api/kind"] = b => ({...goes(b), cwd: la, files: [{path: "p/a.png", name: "a.png", size: 3}]}); toCode("Mettilo\n[allegato: allegati/x/a.png]"); await $("riga0 button").click();
      kindSeen(qui(la)); await send(); out.portato = inviati(); out.cartella = $("#kDir b").textContent;""")
    if o:
        assert o["fermo"] == 1 and o["altro"] == 2, o
        assert o["portato"] == [{"text": "Mettilo\n[allegato: p/a.png]", "kind": "code"}] and o["cartella"] == "sito", o


# ---------------------------------------------------------------- 2. note ritoccate a mano
def test_note_ritoccate_in_obsidian():
    with _Vault() as tmp:
        here, d = tmp / "Chat", tmp / "vault" / "casa"
        here.mkdir()
        d.mkdir(parents=True)
        good = {"accento": "\ufeff---\ntipo: nota\n---\n", "windows": "---\r\ntipo: nota\r\ndata: 2026\r\n---\r\n", "campi": "---\naliases: [x]\ntags:\n  - vabs\ntipo: \"nota\"\n---\n", "spazi": "---\ntipo:   nota  \n---\n"}
        bad = {"lavoro": "---\ntipo: chat\n---\n", "nel-testo": "---\ntipo: chat\n---\ntipo: nota\n", "senza": "tipo: nota\n", "aperta": "---\ntipo: nota\n", "simile": "---\ntipo: nota-lavoro\n---\n", "altro-campo": "---\nsottotipo: nota\n---\n"}
        for name, head in {**good, **bad}.items():
            (d / f"{name}.md").write_bytes((head + f"lampione {name}\n").encode())
        found = {p.stem for p, _, _ in notes.search("lampione", here, k=20, others="nota")}
        assert found == set(good), found
        assert notes.search("lampione", here, k=20) == [] and len(notes.search("lampione", None, k=20)) == len(good) + len(bad)


# ---------------------------------------------------------------- 3. dopo un 409
def test_pagina_dopo_un_rifiuto_chiede_dove_e():
    o = _page(r"""
      pulisci(CHAT); scrivi("Guarda"); reply["/api/state"] = CODE;   // il giro degli eventi non è ancora arrivato
      reply["/api/send"] = b => b.kind === "code" ? {ok: true} : {error: "era per Chat", kind: "code"}; await send(); await send(); out.messaggio = [inviati().map(x => x.kind), kd.now, inp.value];
      pulisci(CHAT); attach(file("a.jpg")); scrivi("Guarda"); reply["/api/state"] = CODE; upload = n => n === 1 ? {error: "era per Chat", kind: "code"} : {ok: true, path: "p"}; await send(); await send(); out.allegato = [ups.map(x => x[1]), inviati().map(x => x.kind)];
      pulisci(CHAT); scrivi("Guarda"); reply["/api/send"] = {error: "aspetta"}; await send(); out.altro = calls.filter(c => c[0] === "/api/state").length;""")
    if o:
        assert o["messaggio"] == [["chat", "code"], "code", ""], o["messaggio"]
        assert o["allegato"] == [["chat", "code"], ["code"]], o["allegato"]
        assert o["altro"] == 0, o   # gli altri errori non c'entrano con il tipo


# ---------------------------------------------------------------- 4. schermate
@web
async def test_righe_tecniche_sotto_i_dettagli(w):
    def told(seq):
        return [(x["text"], x.get("meta", False)) for x in w.hub.events if x["seq"] > seq and x["type"] == "notice" and "[Turno" not in x["text"]]
    w.ag.auto = True
    seq = w.hub.seq
    await w.say(HARD + "il sito")
    code = told(seq)
    await w.kind("chat")
    seq = w.hub.seq
    await w.say(HARD + "la luna")
    await w.say("quanto fa 17 per 23?")
    chat = told(seq)
    assert code and not any(meta for _, meta in code), code   # Code resta com'era
    assert len(chat) >= 2 and all(meta for _, meta in chat), chat
    assert any("conto" in t for t, _ in chat) and any("Claude" in t for t, _ in chat), chat
    with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
        assert not [t for t, _ in chat if str(i18n.tr(t)) == t], chat   # il testo è quello di sempre: si traduce ancora


def test_pagina_dettagli_del_turno():
    o = _run(r"""
      const riga = "Claude Sonnet, ragionamento medium (regola fissa)";
      for (const x of [{text: riga, meta: true}, {text: riga}, {text: "⚠ Claude non disponibile"}]) handle({type: "notice", ...x}); out.righe = said;""",
             HANDLE + "function addMeta(t) { said.push(['dettagli', t]); }" + _cut("function handle(e) {", "// metadati di turno"))
    if o:
        assert [x[0] for x in o["righe"]] == ["dettagli", "sys", "sys"], o


def test_pagina_spiega_porte_e_selettore():
    gate = HTML[HTML.index('<div class="doors">'):HTML.index('<div class="aspbar">')]
    for i in ("gChat", "gCode"):
        row = gate[gate.index(f'id="{i}"'):]
        assert f"<span>{DOORS[i]}</span>" in row[:row.index("</button>")], row[:300]
    assert HTML.count(DOORS["gVoiceNote"]) == 2   # nella pagina e quando arriva il ruolo
    side = HTML[HTML.index('id="kinds"'):HTML.index('id="sQ"')]
    assert re.search(r'<p id="kWhat"', side), side[:400]
    o = _page(r"""kindSeen(CHAT); out.chat = $("#kWhat").textContent; kindSeen(CODE); out.code = $("#kWhat").textContent; kindSeen({cwd: "/x", mode: "normal"}); out.vecchio = $("#kWhat").textContent;
      pulisci(CHAT); toCode("Rifai la home"); out.bottone = said[0][1];""")
    if o:
        assert (o["chat"], o["code"], o["vecchio"]) == (DOORS["gChat"], DOORS["gCode"], ""), o   # stesse parole delle porte
        assert NEXT in o["bottone"], o["bottone"]


def test_testi_nuovi_in_cinque_lingue():
    for t in (*DOORS.values(), NEXT):
        assert t in HTML, t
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
    print(f"test_fix269: {ok}/{len(ts)} OK")
    raise SystemExit(ok != len(ts))
