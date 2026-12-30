"""fix266: difetti trovati usando Chat e Code dal vero (app del PC, modelli veri).

1. La risposta di un modello gratuito bocciata da Haiku restava attaccata a quella giusta di Claude: stessa nuvoletta, e la voce le leggeva tutte e due.
2. «Continua in Code» compariva due volte: scritto dal modello e nel pulsante sotto.
3. Il Sì/No di un lavoro programmato da una Chat prometteva «comandi compresi» anche per i lavori in sola lettura.
4. «Nuova chat» lasciava in cima una frase da terminale («la precedente è in /history») al posto della pagina vuota che spiega dove si è.
Esegui: python -m tests.test_fix266
"""
from __future__ import annotations

import os
import types
from unittest import mock

from tests import stubs  # noqa: F401
from tests.test_fix264 import HARD, web
from tests.test_fix265 import LANGS, _cut, _run
from vabs import background, i18n

HANDLE = r"""
let fresh = false;
let aiEl = null, aiBuf = "", thinkEl = null, lastAi = "", replay = false; const tools = [], read = [];
function stick() { return true; } function md(s) { return esc(s).replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>"); } function mdPaint(el, s) { el.innerHTML = md(s); } function plain(s) { return s; }
function copyRow() {} function say(t) { read.push(t); } function paintSub() {} function isMeta() { return false; }
const bolle = () => said.map((x, i) => [x[0], $("riga" + i).innerHTML || x[1], $("riga" + i).c.has("ko")]);
"""


def _page(cases: str) -> dict | None:
    return _run(cases, HANDLE + _cut("function handle(e) {", "// metadati di turno"))


# ---------------------------------------------------------------- 1. risposta scartata
@web
async def test_bocciata_da_haiku_lo_dice_alla_pagina(w):
    class T:
        async def review(self, q, a, redact=None):
            return a != "3.13", "versione vecchia"

        def punish(self, q):
            return []

    async def claude(text, why):
        w.ui.text("3.15")
    w.ag.triage, w.ag._escalate, w.ag._claude_on = T(), claude, (lambda: True)
    for reply, seen in (("3.13", ["text", "rejected", "notice", "text"]), ("3.15", ["text"])):
        seq = w.hub.seq
        w.ui.text(reply)
        w.ag._review_q, w.ag.last_reply = "che versione?", reply
        await w.ag._review_free("che versione?")
        assert w.types(seq) == seen, w.types(seq)   # prima si chiude la vecchia, poi si spiega, poi arriva la nuova


def test_lavoro_in_background_senza_la_risposta_scartata():
    ui = background.BgUI(types.SimpleNamespace(last_step=""), None)
    ui.text("3.13")
    ui.rejected()
    ui.text("3.15")
    assert "".join(ui.buf) == "3.15"


def test_pagina_due_nuvolette_e_la_voce_legge_quella_giusta():
    o = _page(r"""
      const turno = (...ev) => { reset(CODE); aiEl = null; aiBuf = lastAi = ""; read.length = 0; $("riga0").c.clear(); $("riga1").c.clear(); for (const e of ev) handle(e); return [bolle(), [...read]]; };
      const t = d => ({type: "text", delta: d}), fine = [{type: "turn_end"}, {type: "idle"}];
      out.scartata = turno(t("È la "), t("3.13"), {type: "rejected"}, t("È la "), t("3.15"), ...fine); out.scritta = $("riga0").dataset.t;
      out.normale = turno(t("È la "), t("3.15"), ...fine);
      out.vuota = turno({type: "rejected"}, t("ecco"), ...fine);""")
    if o:
        assert o["scartata"] == [[["msg ai", "È la 3.13", True], ["msg ai", "È la 3.15", False]], ["È la 3.15"]], o
        assert o["scritta"] == "risposta scartata", o
        assert o["normale"] == [[["msg ai", "È la 3.15", False]], ["È la 3.15"]] and o["vuota"] == [[["msg ai", "ecco", False]], ["ecco"]], o
    for lang, cat in LANGS:
        assert "risposta scartata" in cat, lang


# ---------------------------------------------------------------- 2. «Continua in Code» una volta sola
def test_continua_in_code_non_si_ripete():
    o = _page(r"""
      const T0 = [["Qui non posso.\n\nContinua in Code", "Qui non posso."], ["Serve Code. **Continua in Code**.", "Serve Code."], ["Non posso.\n«Continua in Code»", "Non posso."],
        ["Continua in Code", "Continua in Code"], ["Per farlo premi Continua in Code", "Per farlo premi Continua in Code"], ["Continua in Code: poi scrivi la richiesta.", "Continua in Code: poi scrivi la richiesta."]];
      out.v = T0.map(([scritto]) => { const b = new El("b"); b.innerHTML = md(scritto); document.querySelectorAll = q => q.includes(".msg.ai") ? [b] : []; reset(CHAT); toCode("x"); return b.innerHTML.trim(); });
      out.attesi = T0.map(x => x[1]);""")
    if o:
        assert o["v"] == o["attesi"], o


# ---------------------------------------------------------------- 3. lavoro programmato da una Chat
@web
async def test_avviso_del_lavoro_dice_il_vero(w):
    asked = []

    async def no(title, detail):
        asked.append(detail)
        return False
    w.tb.confirm = no
    await w.kind("chat")
    for policy in ("readonly", "write"):
        await w.tb.execute("schedule_job", {"name": "prova", "schedule": "daily 08:00", "prompt": "leggi", "policy": policy})
    assert all("resta nei limiti di Chat: niente comandi né progetti." in x and "strumenti di Code" not in x for x in asked), asked   # fix268
    with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
        for d in asked:
            assert "The job runs on its own and stays within the limits of Chat" in (t := str(i18n.tr(d))) and "limiti" not in t, t


# ---------------------------------------------------------------- 4. «Nuova chat»
@web
async def test_nuova_chat_dello_stesso_tipo(w):
    await w.say("/cartella sito")
    first = await w.say(HARD + "il sito")
    w.srv.bg = types.SimpleNamespace(running=lambda: ["lavoro"], start=None)   # come /new: un lavoro in background non la impedisce
    seq = w.hub.seq
    s, r = await w.kind("code", new=True)
    assert s == 200 and r["kind"] == "code" and w.ag.session.id != first and w.ag.cwd == w.base / "sito" and w.ag.transcript == [], r
    assert w.types(seq) == ["cleared"] and w.fc.resets, w.types(seq)   # nessuna frase: resta la pagina vuota con la spiegazione
    assert (await w.kind("chat"))[0] == 409   # cambiare tipo invece sì: cambia cartella


def test_pulsante_nuova_chat():
    o = _run(r"""
      const premi = async () => { await $("#sNew").onclick(); return [calls.map(c => [c[0], c[1]]), $("#sMsg").textContent]; };
      reset(CHAT); inp.value = "bozza"; out.chat = await premi(); out.bozza = inp.value;
      reset(CODE); out.code = await premi();
      reset(CODE); reply["/api/kind"] = BUSY; out.no = await premi();
      reset(CODE); busy = true; out.occupato = await premi();
      reset({guest: false}); out.vecchio = await premi();""")
    if o:
        assert o["chat"] == [[["/api/kind", {"kind": "chat", "new": True}]], ""] and o["code"][0] == [["/api/kind", {"kind": "code", "new": True}]] and o["bozza"] == "bozza", o
        assert "Stop" in o["no"][1] and o["occupato"][0] == [] and "Stop" in o["occupato"][1], o
        assert o["vecchio"][0] == [["/api/send", {"text": "/new"}]], o   # server non ancora riavviato


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix266: {ok}/{len(ts)} OK")
    raise SystemExit(ok != len(ts))
