"""fix308 — Scheda dell'utente, secondo parere fra modelli gratuiti, pollice giù che insegna, anteprima delle pagine, lavori già pronti.

Esegui: python -m tests.test_fix308
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import httpx
import openai

from tests.test_fix278 import GROQ, ORT, casa   # prima di test_step11, come in test_fix290
from tests.test_step11 import env, run
from tests.test_fix264 import Web
from vabs import core, i18n_en, i18n_web, i18n_world, personal, selfimprove
from vabs.triage import REVIEW_PROMPT

sys.modules["httpx"], sys.modules["openai"] = httpx, openai   # quelle vere
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
JS = HTML[HTML.index("<script>"):]
SCHEDA = "Mi chiamo Zanzibar, risposte brevi"
DOMANDA = "Spiegami perché i gatti fanno le fusa quando dormono al sole"


def _tutto(f):
    return json.dumps([b for w, p, b, _ in f.log if p.startswith("POST")], ensure_ascii=False)


def _senza_claude(w):
    w.fc.enabled = False


def _pronta(h, e, *nomi):
    for n, k in nomi:
        h.collega(n, k)
    w = Web(e); w.ag.router = w.srv.router = w.cmds.router = r = h.router(); w.ag.ctx.router = r
    h.f.log.clear()
    return w


def test_scheda_arriva_solo_a_chi_deve():
    async def go():
        with env() as e, casa() as h:
            w = _pronta(h, e, ("groq", GROQ)); _senza_claude(w)
            act = lambda **b: w.req("POST", "/api/tools", b)
            s, d = await act(act="card", text=SCHEDA); assert s == 200 and d["card"] == SCHEDA, d
            f = e.data / "scheda.txt"; assert os.name == "nt" or f.stat().st_mode & 0o777 == 0o600
            await w.say(DOMANDA); assert SCHEDA in _tutto(h.f)
            for spegni in ("private", "guest", "unattended", "delegated"):
                setattr(w.ag, spegni, True); assert w.ag._card() == "" and SCHEDA not in w.ag._system_text(), spegni; setattr(w.ag, spegni, False)
            assert SCHEDA in w.ag._system_text()
            s, _ = await act(act="card", text="x" * 1201); assert s == 400 and personal.card(e.data) == SCHEDA   # rifiutata, resta quella di prima
            s, d = await act(act="card", text="  \n "); assert s == 200 and d["card"] == "" and not f.exists()
            assert (await w.req("POST", "/api/tools", {"act": "card", "text": "intruso"}, cookie=w.ck))[0] in (401, 403) and not f.exists()   # senza password admin no
    run(go())


def test_scheda_a_claude_una_volta_e_quando_cambia():
    async def go():
        with env() as e, casa() as h:
            w = _pronta(h, e, ("groq", GROQ)); visti = []
            async def ask(prompt, *_a, **_k):
                visti.append(prompt); return core.Outcome(True, "ecco")
            w.fc.ask = ask
            personal.save_card(e.data, SCHEDA)
            for t in ("Chiedi a Claude di ragionare su un problema difficile", "Chiedi a Claude di ragionare ancora su quel problema"):
                await w.say(t)
            assert len(visti) == 2 and SCHEDA in visti[0] and SCHEDA not in visti[1], [SCHEDA in v for v in visti]
            personal.save_card(e.data, "Rispondi in rima"); await w.say("Chiedi a Claude di ragionare una terza volta")
            personal.save_card(e.data, ""); await w.say("Chiedi a Claude di ragionare una quarta volta")
            assert "Rispondi in rima" in visti[2] and "vuota adesso" in visti[3] and "Rispondi in rima" not in visti[3]
            personal.save_card(e.data, "Rispondi in due righe")            # la richiesta che la portava non è arrivata: la prossima la ridà
            async def rotto(prompt, *_a, **_k):
                visti.append(prompt); return core.Outcome(False, "rete assente")
            w.fc.ask = rotto; await w.say("Chiedi a Claude di ragionare una quinta volta"); assert "due righe" in visti[4]
            w.fc.ask = ask; await w.say("Chiedi a Claude di ragionare una sesta volta"); assert len(visti) == 6 and "due righe" in visti[5], visti[5][:200]
    run(go())


def test_secondo_parere_solo_se_acceso_e_da_un_altro():
    async def go():
        with env() as e, casa() as h:
            w = _pronta(h, e, ("groq", GROQ), ("openrouter", ORT)); _senza_claude(w)
            chi = lambda: [n for n in ("groq", "openrouter", "gemini") for b in h.f.chieste(n) if REVIEW_PROMPT[:40] in json.dumps(b, ensure_ascii=False)]
            await w.say(DOMANDA); assert chi() == []                      # spento di serie
            autore = w.ag._by[0]; assert autore in ("groq", "openrouter")
            s, d = await w.req("POST", "/api/tools", {"act": "second_on"}); assert s == 200 and d["second"] is True
            await w.say(DOMANDA + "?"); assert chi() == [{"groq": "openrouter", "openrouter": "groq"}[w.ag._by[0]]], (w.ag._by, chi())
            n = len(chi()); await w.say("ciao"); assert len(chi()) == n     # un saluto non si ricontrolla
            for spegni in ("private", "guest", "unattended", "delegated"):
                setattr(w.ag, spegni, True); assert not w.ag._second_on(), spegni; setattr(w.ag, spegni, False)
            w.fc.enabled = True; assert not w.ag._second_on() or not w.ag._claude_on()   # con Claude ricontrolla Haiku
    run(go())


def test_secondo_parere_che_dice():
    slot = lambda n, paid=False: SimpleNamespace(provider=SimpleNamespace(name=n, paid=paid), model="m", local=False)

    async def go():
        from vabs.llm_router import EXCLUDE
        for testo, atteso in (('{"ok": false, "motivo": "la data è sbagliata"}', "la data è sbagliata"), ('```json\n{"ok":false}\n```', "risposta non affidabile"),
                              ('Ecco {"ok": false, "motivo": "manca } qui"} (vedi {esempio})', "manca } qui"), ('{"nota": {}} {"ok": false, "motivo": "x"}', "x"),
                              ('{"ok": true}', ""), ("non saprei", ""), ("[1]", ""), ('{"ok": false', ""), ("", "")):
            fuori = []
            async def chat(messages, **k):
                fuori.append(EXCLUDE.get()); return {"text": testo}
            r = SimpleNamespace(chat=chat, slots=[slot("a"), slot("b"), slot("caro", True)])
            assert await personal.second_opinion(r, "a", "d", "r") == atteso, testo
            assert {"a", "local", "caro"} <= fuori[0] and "b" not in fuori[0] and EXCLUDE.get() == frozenset()   # né chi ha risposto, né a pagamento, né il PC
        async def rotto(*_a, **_k): raise RuntimeError("quota finita")
        assert await personal.second_opinion(SimpleNamespace(chat=rotto, slots=[]), "a", "d", "r") == ""
    asyncio.run(go())


def test_pollice_giu():
    async def go():
        with env() as e, casa() as h:
            w = _pronta(h, e, ("groq", GROQ)); _senza_claude(w)
            giu = lambda: w.req("POST", "/api/tools", {"act": "dislike"})
            s, d = await giu(); assert s == 400, d                         # niente da valutare
            await w.say(DOMANDA); prima = len(h.f.log)
            tipi = lambda: [x.get("type") for x in w.hub.events]; assert "can_learn" in tipi()   # la pagina mostra «Impara» solo se serve
            conta = lambda: selfimprove.provider_stats(selfimprove.read_events(h.d / "r.jsonl")).get("groq", {}).get("fail", 0)
            n = conta(); s, d = await giu(); assert s == 200 and "segnato" in d["text"] and conta() == n + 1, d
            s, d = await giu(); assert "già segnato" in d["text"] and conta() == n + 1   # due tocchi valgono uno
            assert len(h.f.log) == prima and "gatti" not in (h.d / "r.jsonl").read_text(encoding="utf-8")   # niente esce, e la domanda non finisce nel registro
            w.ag.private = True; assert (await giu())[0] == 400; w.ag.private = False
            # con Claude acceso le parole della domanda vanno a lui
            presi = []; w.fc.enabled = True; w.ag._disliked = False
            w.ag.triage = SimpleNamespace(punish=lambda t: presi.append(t) or ["gatti"])
            s, d = await giu(); assert s == 200 and "Claude" in d["text"] and presi == [DOMANDA], (d, presi)
            async def ask(*_a, **_k): return core.Outcome(True, "da claude")
            w.fc.ask, w.ag.triage = ask, None; w.hub.events.clear(); await w.say("Chiedi a Claude di ragionare su un problema difficile")
            assert "can_learn" not in tipi() and (await giu())[0] == 400   # l'ha scritta Claude: niente da cambiare
    run(go())


def _nodo(js):
    if not shutil.which("node"):
        print("  (node assente: prova saltata)"); return None
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def test_anteprima_chiusa():
    """Il riquadro non ha nessun permesso, la sua regola viene PRIMA del codice del modello, e quella della pagina resta chiusa ai riquadri."""
    corpo = JS[JS.index("const PAGE_LIKE"):JS.index("async function dislike()")]
    assert 'f.setAttribute("sandbox", "")' in corpo and "allow-" not in corpo and "innerHTML = t" not in corpo
    # fix310: dns-prefetch e preconnect non passano dalle regole, si tolgono prima (provato in Chrome: nessuna connessione, nessun nome al DNS)
    assert all(x in corpo.split("PV_OUT = ")[1].split(";")[0] for x in ("link", "base", "script", "template", "iframe", "object", "embed", "meta[http-equiv]")) and "srcdoc" in corpo
    assert re.search(r"f\.srcdoc = `<!doctype html><meta http-equiv=\"x-dns-prefetch-control\" content=\"off\"><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:\">` \+ sealed\(t\);", corpo)
    from vabs import webui
    csp = webui.csp_for(HTML.encode()); assert "frame-src 'none'" in csp and "child-src 'none'" in csp
    si = ["<!DOCTYPE html><html></html>", "\n  <html lang=it>", "<svg xmlns='x'></svg>", "<?xml version='1.0'?>\n<svg>", "<!-- nota -->\n<!doctype html>"]
    no = ["print('<html>')", "<div>ciao</div>", "const a = '<svg>'", "", "<htmlx>", "# <html>"]
    o = _nodo(corpo[:corpo.index("\n")] + f"\nconsole.log(JSON.stringify([{json.dumps(si)}, {json.dumps(no)}].map(a => a.map(t => PAGE_LIKE.test(t)))))")
    assert o is None or o == [[True] * len(si), [False] * len(no)], o


def test_pronti_non_partono_da_soli():
    corpo = JS[JS.index("const READY = "):JS.index("function toolsPaint()")]
    voci = re.findall(r'\["([^"]+)", "([^"]+)"\]', corpo); assert len(voci) == 5
    tocco = next(r for r in JS.splitlines() if 'a === "ready"' in r); assert "inp.value" in tocco and "send(" not in tocco and "toolDo" not in tocco
    for cat in (i18n_en.WEB, i18n_web.ES, i18n_web.FR, i18n_web.DE, i18n_web.PT, i18n_world.ZH, i18n_world.HI, i18n_world.AR):
        assert all(x in cat for v in voci for x in v)


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t(); ok += 1; print(f"OK   {t.__name__}")
        except Exception:  # noqa: BLE001
            print(f"FAIL {t.__name__}"); traceback.print_exc()
    print(f"test_fix308: {ok}/{len(tests)}")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
