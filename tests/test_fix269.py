"""fix269: secondo giro delle altre IA (26/12) sulle correzioni di fix268 e sulle schermate dell'app con dati finti.

1. In Code un altro dispositivo può cambiare progetto: il messaggio scritto per il primo partiva nel secondo (contava solo Chat o Code), e due
   progetti con lo stesso nome in cartelle diverse sembravano lo stesso posto anche per gli allegati.
2. Una nota «ricorda che…» ritoccata in Obsidian non si trovava più da una Chat (contava la forma esatta della prima riga).
3. Dopo un 409 la pagina aspettava il giro successivo per sapere dov'è V.A.B.S: con la rete lenta anche il secondo Invio veniva respinto.
   Dopo un altro rifiuto («sto già rispondendo») dimenticava invece per quale progetto era il messaggio.
4. Uso: in una Chat le righe tecniche su chi risponde sembravano errori; non era chiaro cosa cambia fra Parla, Chat e Code né a cosa serve il selettore.
Esegui: python -m tests.test_fix269
"""
from __future__ import annotations

import json
import os
import re
import types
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
from vabs.sessions import find_text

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
        assert s == 409 and here in r["error"] and there in r["error"] and (r["kind"], r["cwd"], r["mode"]) == ("code", str(b), w.tb.mode), (s, r)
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
      const qui = (d, busy = false) => ({kind: "code", cwd: "/home/x/" + d + "/sito", mode: "normal", busy}), A = qui("a"), B = qui("b"), chi = () => partiti.filter(x => x.text[0] !== "/").map(x => x.cwd.split("/")[3]).join(""), prove = () => mandati().filter(x => x.text[0] !== "/").length;
      pulisci(A); scrivi("Guarda"); sta(B); await send(); out.fermo = [chi(), inp.value, said.map(x => x[1])]; await send(); out.secondo = [chi(), inp.value, prove()];
      pulisci(A); scrivi("Guarda"); ora = B; await send(); await send(); out.tardi = [chi(), prove()];   // la pagina non lo sapeva ancora
      pulisci(A); scrivi("Guarda"); await sideCmd("/cartella ~/b/sito"); inp.oninput(); sta(qui("b", true)); sta(B); busy = false; await send(); out.mia = [chi(), inp.value, prove()];   // cambiata da qui: la bozza la segue
      pulisci(A); scrivi("Guarda"); await sideCmd("/mode auto"); sta(qui("a", true)); sta(A); busy = false; sta(B); await send(); out.dopo = chi();   // il comando di prima non c'entra: il cambio è di un altro
      pulisci({cwd: "/home/x/sito", mode: "normal"}); scrivi("ciao"); await send(); out.vecchio = mandati();""")
    if o:
        assert o["fermo"] == ["", "Guarda", ["era per code /home/x/a/sito"]] and o["secondo"] == ["b", "", 2], o
        assert o["tardi"] == ["b", 2] and o["mia"] == ["b", "", 1] and o["dopo"] == "", o
        assert o["vecchio"] == [{"text": "ciao"}], o


@web
async def test_il_cambio_dice_la_cartella_intera(w):
    for kind in ("chat", "code"):
        s, r = await w.kind(kind)
        assert s == 200 and r["cwd"] == w.srv.state()["cwd"] == str(w.ag.cwd), r   # stesso testo dello stato: la pagina li confronta


def test_pagina_cartelle_con_lo_stesso_nome():
    o = _page(r"""
      const qui = d => ({kind: "code", cwd: d, mode: "normal"}), A = qui("/home/x/progetti/cliente-a/sito"), B = qui("/home/x/progetti/cliente-b/sito");
      pulisci(A); attach(file("a.jpg")); scrivi("Guarda"); reply["/api/send"] = BUSY; await send(); await send(); out.fermo = ups.length; reply["/api/send"] = invio; sta(B); await send(); await send(); out.altro = [dove.slice(), partiti.length];
      pulisci(CHAT); reply["/api/kind"] = b => { ora = A; return {...goes(b), cwd: A.cwd, files: [{path: "p/a.png", name: "a.png", size: 3}]}; }; toCode("Mettilo\n[allegato: allegati/x/a.png]"); await $("riga0 button").click();
      sta(A); await send(); out.portato = [partiti.map(x => x.text), ups.length, $("#kDir b").textContent];""")
    if o:
        assert o["fermo"] == 1 and [x.split("/")[-2] for x in o["altro"][0]] == ["cliente-a", "cliente-b"] and o["altro"][1] == 1, o
        assert o["portato"] == [["Mettilo\n[allegato: p/a.png]"], 0, "sito"], o


def test_pagina_un_rifiuto_non_fa_dimenticare_per_chi_era():
    """Gemini e DeepSeek (26/12, terzo giro): dopo «sto già rispondendo», o con un testo scritto dalla pagina, il messaggio partiva dove V.A.B.S era in quel momento."""
    o = _page(r"""
      const qui = d => ({kind: "code", cwd: "/home/x/" + d + "/sito", mode: "normal"}), A = qui("a"), B = qui("b"), C = qui("c"), sigla = l => l.map(x => x.split("/")[3]).join(""), chi = () => sigla(partiti.map(x => x.cwd));
      const occupato = async () => { reply["/api/send"] = BUSY; await send(); reply["/api/send"] = invio; };
      pulisci(A); scrivi("Guarda"); await occupato(); sta(B); await send(); out.occupato = [chi(), inp.value]; await send(); out.poi = [chi(), inp.value, kd.wrote];
      pulisci(A); inp.value = "dettato"; grow(); sta(B); await send(); out.dettato = chi();   // scritto dal microfono, non dalla tastiera
      pulisci(CHAT); reply["/api/kind"] = b => { ora = A; return {...goes(b), cwd: A.cwd}; }; toCode("Rifai la home"); await $("riga0 button").click(); sta(B); await send(); out.continua = [chi(), inp.value];
      pulisci(A); scrivi("Guarda"); sta(B); await send(); sta(C); await send(); out.due = chi(); await send(); out.tre = chi();   // spostato ancora dopo l'avviso, che parlava di un altro posto
      pulisci(A); attach(file("a.jpg")); sta(B); await send(); out.foto = [sigla(dove), chi(), tray.length]; await send(); out.foto2 = [sigla(dove), chi(), tray.length];   // solo un allegato, senza testo
      pulisci(A); attach(file("a.jpg")); tray.length = 0; renderTray(); sta(B); scrivi("Nuovo"); await send(); out.tolto = chi();   // allegato tolto: quel che si scrive dopo è per dove si è
      pulisci(A); sta({}); scrivi("presto"); sta(A); await send(); out.presto = [chi(), partiti[0].kind];   // scritto prima che la pagina sapesse dov'è V.A.B.S
      pulisci(A); scrivi("bozza"); hudOn = true; sta(B); await send("che ore sono", true); out.voce = chi();""")
    if o:
        assert o["occupato"] == ["", "Guarda"] and o["poi"] == ["b", "", None], o   # si ferma prima di partire nel progetto sbagliato
        assert o["dettato"] == "" and o["continua"] == ["", "Rifai la home"] and o["due"] == "" and o["tre"] == "c", o
        assert o["foto"] == ["a", "", 1] and o["foto2"] == ["ab", "b", 0], o
        assert o["tolto"] == "b" and o["voce"] == "b" and o["presto"] == ["a", "code"], o


# ---------------------------------------------------------------- 2. note ritoccate a mano
def test_pagina_un_comando_del_menu_non_tocca_la_bozza():
    """26/12: con una bozza nella casella, toccare «stato» nel menu ⋯ la cancellava, allegati compresi."""
    o = _page(r"""
      const testi = () => partiti.map(x => x.text.split("\n")[0]);
      pulisci(CODE); attach(file("a.jpg")); scrivi("Guarda"); await send("/status"); out.menu = [testi(), inp.value, tray.length, ups.length];
      await send(); out.poi = [testi(), inp.value, tray.length, ups.length];
      pulisci(CODE); attach(file("a.jpg")); scrivi("/status"); await send(); out.scritto = [testi(), inp.value, tray.length];
      pulisci(CODE); scrivi("Guarda"); sta(ALTRO); await send("/status"); out.altrove = [testi(), inp.value]; await send(); out.fermo = [testi(), inp.value];
      pulisci(CODE); scrivi("Guarda"); ora = ALTRO; await send("/status"); out.rifiutato = [testi(), inp.value]; await send(); out.ancora = [testi(), inp.value];""")
    if o:
        assert o["menu"] == [["/status"], "Guarda", 1, 0] and o["poi"] == [["/status", "Guarda"], "", 0, 1], o
        assert o["scritto"] == [["/status"], "", 1], o["scritto"]   # con un comando gli allegati non partono: restano lì
        assert o["altrove"] == [["/status"], "Guarda"] and o["fermo"] == [["/status"], "Guarda"], o   # il pulsante vale per dove si è, la bozza per il suo progetto
        assert o["rifiutato"] == [[], "Guarda"] and o["ancora"] == [[], "Guarda"], o


def test_pagina_il_menu_si_chiude_tornando_alle_porte():
    """Uscendo da admin (o con la casa) il menu ⋯ restava aperto e ricompariva rientrando."""
    assert '$("#chips").style.display = "none"' in _cut("function gate() {", "let guestShown = false;")


def test_pagina_la_chat_resta_in_fondo_se_si_restringe():
    """Con allegati, più righe o la tastiera aperta la chat si accorciava dal basso e l'ultimo messaggio finiva coperto."""
    o = _run("""
      let fondo = 0; toEnd = () => { fondo++; }; const alta = (h, top) => { log.clientHeight = h; log.scrollTop = top; logFit(); };
      log.scrollHeight = 1000; alta(500, 500); out.prima = fondo; alta(400, 500); out.stretta = fondo; alta(500, 500); out.larga = fondo;
      alta(500, 100); alta(400, 100); out.leggendo = fondo;""", _cut("let logH = 0;", "// fine logFit"))
    if o:
        assert o == {"prima": 0, "stretta": 1, "larga": 1, "leggendo": 1}, o   # chi sta rileggendo più su non viene spostato
    assert "ResizeObserver(logFit).observe(log)" in HTML


def test_ricerca_senza_segni_markdown():
    """La ricerca mostrava gli asterischi e non trovava una frase con una parola in grassetto nel mezzo."""
    t = "La Luna è a **384.400 km** dalla `Terra`."
    assert find_text(t, "384.400") == ["La Luna è a ", "384.400", " km dalla Terra."], find_text(t, "384.400")
    assert find_text(t, "a 384.400 km dalla terra")[1] == "a 384.400 km dalla Terra"
    assert find_text("usa 2**10 e 3**2", "2**10")[1] == "2**10" and find_text(t, "**384")[1] == "**384"   # chi cerca i segni li trova
    assert "a**b**c" in "".join(find_text("ecco\n```py\nx = a**b**c\n```\nfine", "x ="))   # nel codice restano


@web
async def test_cartella_e_chat_nuova_rimandano_all_elenco(w):
    for cmd in ("/cartella sito", "/clear"):
        seq = w.hub.seq
        await w.say(cmd)
        dette = " ".join(e.get("text", "") for e in w.hub.events if e["seq"] > seq and e["type"] == "command")
        assert "nell'elenco delle chat" in dette and "/history" not in dette, (cmd, dette)
    with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
        assert "chat list" in str(i18n.tr(dette)), i18n.tr(dette)


@web
async def test_voce_dice_perche_resta_in_chat(w):
    await w.kind("chat")
    w.srv.bg = types.SimpleNamespace(running=lambda: ["lavoro"], start=None)
    r, s = w.srv.send(HARD + "che giorno è", False)
    assert r["ok"] and "background" in r.get("stay", "") and w.ag.kind == "chat", (s, r)
    await w.srv.task


def test_pagina_voce_mostra_perche_resta_in_chat():
    o = _page(r"""
      pulisci(CHAT); role = {admin: false}; hudOn = true; reply["/api/send"] = {ok: true, stay: "lavori in corso"}; inp.value = "ciao"; await send(undefined, true);
      out.detto = said.filter(x => x[0] === "hud").map(x => x[1]);""")
    if o:
        assert o["detto"] == ["Per ora resti in Chat: lavori in corso"], o


def test_note_ritoccate_in_obsidian():
    with _Vault() as tmp:
        here, d = tmp / "Chat", tmp / "vault" / "casa"
        here.mkdir()
        d.mkdir(parents=True)
        good = {"accento": "\ufeff---\ntipo: nota\n---\n", "windows": "---\r\ntipo: nota\r\ndata: 2026\r\n---\r\n", "campi": "---\naliases: [x]\ntags:\n  - vabs\ntipo: \"nota\"\n---\n", "spazi": "---\ntipo:   nota  \n---\n", "commento": "---\ntipo: nota # promemoria mio\n---\n"}
        bad = {"lavoro": "---\ntipo: chat\n---\n", "nel-testo": "---\ntipo: chat\n---\ntipo: nota\n", "senza": "tipo: nota\n", "aperta": "---\ntipo: nota\n", "simile": "---\ntipo: nota-lavoro\n---\n", "altro-campo": "---\nsottotipo: nota\n---\n", "due-parole": "---\ntipo: nota lavoro\n---\n", "attaccato": "---\ntipo: nota#x\n---\n"}
        for name, head in {**good, **bad}.items():
            (d / f"{name}.md").write_bytes((head + f"lampione {name}\n").encode())
        found = {p.stem for p, _, _ in notes.search("lampione", here, k=20, others="nota")}
        assert found == set(good), found
        assert notes.search("lampione", here, k=20) == [] and len(notes.search("lampione", None, k=20)) == len(good) + len(bad)


# ---------------------------------------------------------------- 3. dopo un 409
def test_pagina_il_rifiuto_dice_dove_si_e():
    o = _page(r"""
      pulisci(CHAT); scrivi("Guarda"); ora = CODE; await send(); out.subito = [kd.now, $("#kDir b").textContent, inp.value]; await send(); out.poi = [partiti.map(x => x.kind), inp.value, calls.filter(c => c[0] === "/api/state").length];   // il giro degli eventi non è ancora arrivato
      pulisci(CHAT); attach(file("a.jpg")); scrivi("Guarda"); ora = CODE; await send(); await send(); out.allegato = [ups.map(x => x[1]), partiti.map(x => x.kind)];
      pulisci(CHAT); scrivi("Guarda"); reply["/api/send"] = BUSY; await send(); out.altro = [kd.now, $("#kDir b").textContent];""")
    if o:
        assert o["subito"] == ["code", "sito", "Guarda"] and o["poi"] == [["code"], "", 0], o
        assert o["allegato"] == [["chat", "code"], ["code"]], o["allegato"]
        assert o["altro"] == ["chat", "Chat"], o   # gli altri rifiuti non spostano niente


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
