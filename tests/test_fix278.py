"""fix278 — collegamenti (gratis o a pagamento, li gestisce l'utente), skill per tutti i modelli, Impostazioni, testo incollato.
I fornitori sono un finto server su 127.0.0.1: niente rete, nessuna chiave vera."""
from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

from vabs import backup, collegamenti as C, chatgpt, claude_access, freeguard, i18n, llm_router, netcheck, provider_terms, providers, safety, web_links
from vabs.agentignore import AgentIgnore
from vabs.freeguard import FreeGuard
from vabs.i18n_en import WEB as EN
from vabs.i18n_web import catalog
from vabs.llm_router import EXCLUDE, AllProvidersFailed, LLMRouter
from vabs.sanitizer import Sanitizer
from vabs.skills import SkillIndex

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
JS = HTML[HTML.index("<script>"):]
GROQ, GEM, OAI = "gsk_" + "a1B2" * 12, "AIza" + "Sy7Q" * 9, "sk-proj-" + "Zx9k" * 14
DS, CLA, ORT = "sk-" + "0a1b" * 8, "sk-ant-api03-" + "Qw3r" * 12, "sk-or-v1-" + "4f" * 32
MODELLI = {"gemini": ["models/gemini-helium-latest", "models/gemini-3.1-pro-preview", "models/gemini-embedding-001"], "groq": ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "whisper-large-v3"],
           "openai": ["gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna", "text-embedding-3-large"], "deepseek": ["deepseek-flash"], "openrouter": ["qwen/qwen3-coder:free"], "anthropic": ["claude-sonnet-5-6"],
           "cerebras": ["gpt-oss-120b"], "ollama": ["m"]}


class Finto:
    """Tutti i fornitori su una porta sola: /NOME/… `st[NOME]` = come risponde alle richieste di chat."""

    def __init__(self):
        self.st, self.log = {}, []
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): return

            def out(self, code, obj, ctype="application/json"):
                b = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
                self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_GET(self):
                who, path = self.path.strip("/").split("/", 1)
                me.log.append((who, "GET " + path, None, self.headers.get("Authorization") or self.headers.get("x-api-key") or ""))
                if "rifiutata" in me.log[-1][3]:
                    return self.out(401, {"error": {"message": "Incorrect API key provided: " + me.log[-1][3].split()[-1]}})
                if path.endswith("key"):
                    return self.out(200, {"data": {"is_free_tier": me.st.get(who) != "crediti"}})
                self.out(200, {"data": [{"id": m} for m in MODELLI[who]]})

            def do_POST(self):
                who, path = self.path.strip("/").split("/", 1)
                b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                me.log.append((who, "POST " + path, b, self.headers.get("Authorization", "")))
                st = me.st.get(who, "gratis" if who in ("gemini", "groq") else "ok")
                if st in (402, 429, 503):
                    return self.out(st, {"error": {"message": "finito", "code": "insufficient_quota" if st == 429 else "x"}})
                if st == "gratis" and who == "gemini" and b["model"] in C._GEMINI_PAID:
                    return self.out(429, [{"error": {"message": "Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 0"}}])
                if st == "gratis" and who == "groq" and b.get("max_tokens", 0) > 8000:
                    return self.out(413, {"error": {"message": "Request too large. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing"}})
                if path.endswith("responses"):
                    ev = [{"type": "response.output_text.delta", "delta": "da " + who, "item_id": "i", "output_index": 0, "content_index": 0, "sequence_number": 1},
                          {"type": "response.completed", "sequence_number": 2, "response": {"id": "r", "object": "response", "status": "completed", "output": [], "usage": {"input_tokens": 3, "output_tokens": 2, "total_tokens": 5}}}]
                    return self.out(200, b"".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode() for e in ev), "text/event-stream")
                if not b.get("stream"):
                    return self.out(200, {"choices": [{"message": {"content": "ok"}}]})
                ck = lambda d, f=None: b"data: " + json.dumps({"id": "c", "object": "chat.completion.chunk", "created": 1, "model": b["model"], "choices": [{"index": 0, "delta": d, "finish_reason": f}]}).encode() + b"\n\n"
                self.out(200, ck({"role": "assistant", "content": "da " + who}) + ck({}, "stop") + b"data: [DONE]\n\n", "text/event-stream")

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def chieste(self, who):
        return [b for w, p, b, _ in self.log if w == who and p.startswith("POST")]


class Casa:
    def __init__(self, f, d, home):
        self.f, self.d, self.home, self.env = f, d, home, home / ".env"

    def collega(self, name, key):
        C.add(name, key, C.check(name, key), self.env, self.d, FreeGuard(self.home, self.d))

    def router(self):
        return LLMRouter(env_path=self.env, log_path=self.d / "r.jsonl", home=self.home, guard=FreeGuard(self.home, self.d))


@contextlib.contextmanager
def casa(locale=False):
    old, on, cat, loc = dict(os.environ), netcheck.online, dict(C.CATALOG), providers.is_local_url
    terms = {k: getattr(provider_terms, k) for k in ("gemini_ok", "groq_ok", "nvidia_ok")}
    waits = llm_router.LOCAL_AVOID_WAIT
    with tempfile.TemporaryDirectory() as td:
        f, home = Finto(), Path(td) / "home"
        home.mkdir()
        for k in [k for k in os.environ if k.endswith(("_API_KEY", "_API_KEYS", "_MODELS", "_BASE_URL")) or k.startswith(("VABS_PROVIDER", "VABS_BUDGET", "OPENAI"))]:
            del os.environ[k]
        os.environ.update(XDG_DATA_HOME=str(Path(td) / "dati"), LOCALAPPDATA=str(Path(td) / "dati"), HOME=td, USERPROFILE=td, VABS_HOME=str(home), NO_PROXY="127.0.0.1")
        (home / ".env").write_text("")
        for n in ("gemini", "groq", "openrouter"):
            os.environ[f"{n.upper()}_BASE_URL"] = f"{f.url}/{n}/v1"
        for n in ("openai", "deepseek", "anthropic", "cerebras"):
            C.CATALOG[n] = replace(cat[n], spec=replace(cat[n].spec, base_url=f"{f.url}/{n}/v1"))
        if locale:
            providers.save_config(home, {"providers": [{"name": "ollama", "base_url": f.url + "/ollama/v1", "key_env": "OLLAMA_API_KEY", "models": ["m"], "max_input_tokens": 30000}]})
        netcheck.online = lambda *a, **k: True
        for m in (llm_router, freeguard):   # solo «ollama» è un modello di questo PC: gli altri finti fanno la parte di quelli in rete
            m.is_local_url = lambda u: "/ollama/" in u or "api.openai" in u and False
        for k in terms: setattr(provider_terms, k, lambda data=None: True)
        FreeGuard._check_packages, veri = (lambda self, force=False: []), FreeGuard._check_packages
        host, freeguard.FreeGuard._check_provider = freeguard.FreeGuard._check_provider, _controllo(f, freeguard.FreeGuard._check_provider)
        llm_router.LOCAL_AVOID_WAIT = 0
        d = C.data_dir(); d.mkdir(parents=True, exist_ok=True)
        assert str(d).startswith(td), d
        try:
            yield Casa(f, d, home)
        finally:
            C.CATALOG.clear(); C.CATALOG.update(cat)
            netcheck.online, llm_router.LOCAL_AVOID_WAIT = on, waits
            llm_router.is_local_url = freeguard.is_local_url = loc
            for k, v in terms.items(): setattr(provider_terms, k, v)
            FreeGuard._check_packages, freeguard.FreeGuard._check_provider = veri, host
            f.srv.shutdown(); f.srv.server_close()
            os.environ.clear(); os.environ.update(old)


def _controllo(f, vero):
    """I fornitori inclusi parlano col finto server: per la guardia contano come al loro indirizzo ufficiale."""
    def prova(self, spec, models):
        base = os.environ.pop(f"{spec.name.upper()}_BASE_URL", None)
        try: return vero(self, spec, models)
        finally:
            if base: os.environ[f"{spec.name.upper()}_BASE_URL"] = base
    return prova


def chiedi(r, testo="ciao", task="smart"):
    return asyncio.run(r.chat([{"role": "user", "content": testo}], task=task))


# ------------------------------------------------------------------ riconoscere la chiave e sapere se è gratis
def test_di_chi_e_la_chiave():
    for k, n in ((GROQ, "groq"), (GEM, "gemini"), ("AQ." + "Ab8R" * 12, "gemini"), (OAI, "openai"), (CLA, "anthropic"), (ORT, "openrouter"), ("nvapi-" + "x9Y" * 20, "nvidia"), ("csk-" + "k2" * 24, "cerebras"), ("xai-" + "p7" * 40, "xai")):
        assert C.guess(k) == ([n], True), (n, C.guess(k))
    nomi, sicuro = C.guess(DS)
    assert "deepseek" in nomi and not sicuro   # stesso inizio di altri: conferma l'utente, perché la prova manda la chiave a quel fornitore
    assert C.guess("parolasegretadicasa-1234") == ([], False)
    assert C.clean_key(f'  "{GROQ}"\n') == GROQ and C.clean_key("GROQ_API_KEY=" + GROQ) == GROQ
    for no in ("", "corta", "con spazi in mezzo alla chiave", "a" * 20 + "\nALTRA=1"):
        try: C.clean_key(no)
        except ValueError: continue
        raise AssertionError(no)


def test_gratis_o_a_pagamento():
    with casa() as c:
        e = C.check("groq", GROQ); assert (e.ok, e.plan, e.source) == (True, C.FREE, "dedotto") and "whisper-large-v3" not in e.models, e
        e = C.check("gemini", GEM); assert (e.plan, e.source) == (C.FREE, "dedotto") and e.models == ("gemini-helium-latest", "gemini-3.1-pro-preview"), e
        assert c.f.chieste("gemini")[-1]["max_tokens"] == 1   # la prova costa al massimo una parola
        c.f.st.update(groq="ok", gemini="ok")
        assert C.check("groq", GROQ).plan == C.check("gemini", GEM).plan == C.PAID
        assert C.check("openrouter", ORT).plan == C.FREE
        c.f.log.clear(); e = C.check("openai", OAI)
        assert e.plan == C.PAID and e.source == "catalogo" and not c.f.chieste("openai")   # si paga sempre: nessuna richiesta di prova
        assert C.check("cerebras", "csk-" + "k2" * 24).plan == C.UNKNOWN   # non lo dice: decide l'utente
        c.f.st["cerebras"] = 402; assert C.check("cerebras", "csk-" + "k2" * 24).plan == C.PAID
        e = C.check("openai", "sk-proj-rifiutata" + "Zx9k" * 9)
        assert not e.ok and "Zx9kZx9k" not in e.detail, e   # il motivo del fornitore, senza la chiave
        assert not c.env.read_text() and not C.load()   # provare non salva niente


# ------------------------------------------------------------------ spendere solo se l'utente lo permette
def test_la_spesa_la_decide_l_utente():
    with casa(locale=True) as c:
        c.collega("openai", OAI)
        assert OAI in c.env.read_text() and (c.d / C.FILE).stat().st_size and OAI not in (c.d / C.FILE).read_text()
        if os.name == "posix": assert (c.d / C.FILE).stat().st_mode & 0o777 == 0o600
        r = c.router()
        assert "openai" not in r._by_provider and not r.guard.stop and chiedi(r)["provider"] == "ollama" and not c.f.chieste("openai")
        for ch in ({"on": True}, {"plan": C.FREE}):   # non si accende senza il permesso, e non si dichiara gratis ciò che non lo è mai
            try: C.update("openai", **ch)
            except ValueError: continue
            raise AssertionError(ch)
        C.update("openai", spend=True)
        out = chiedi(r)   # lo stesso programma aperto se ne accorge da solo, senza riavvio
        assert "openai" in r._by_provider and out["provider"] == "openai" and C.reserve("openai"), out   # di riserva: prima dei modelli deboli di questo PC…
        c.collega("groq", GROQ); assert chiedi(r)["provider"] == "groq" and len(c.f.chieste("openai")) == 1   # …ma dopo i gratuiti in rete
        C.update("openai", first=True); out = chiedi(r)
        b = c.f.chieste("openai")[-1]
        assert out["provider"] == "openai" and out["text"] == "da openai" and b["model"] == "gpt-6.2-sol" and b["store"] is False and b["max_output_tokens"] >= 16_000, (out, b)
        assert chiedi(r, task="fast")["provider"] == "groq"   # «prima» vale solo per i lavori difficili
        assert C.used("openai") == 2
        C.update("openai", limit=1); n = len(c.f.chieste("openai"))
        assert chiedi(r)["provider"] == "groq" and len(c.f.chieste("openai")) == n   # tetto raggiunto: basta
        C.update("openai", limit=0); assert chiedi(r)["provider"] == "openai"
        n = len(c.f.chieste("openai")); assert any("non provato" in x[2] for x in asyncio.run(r.ping())) and len(c.f.chieste("openai")) == n   # la diagnostica non spende
        tok = EXCLUDE.set(provider_terms.guest_exclusions(r._by_provider))
        try: assert not r._allowed(r._by_provider["openai"][0])   # gli ospiti mai
        finally: EXCLUDE.reset(tok)
        for st in (402, 429):
            c.f.st["openai"] = st; r.reload()
            for s in r._by_provider["openai"]: s.cooldown_until = 0
            assert chiedi(r)["provider"] == "groq", st   # credito finito: si passa agli altri, il resto non si ferma
        C.remove("openai", c.env); assert OAI not in c.env.read_text()
        assert chiedi(r)["provider"] == "groq" and "openai" not in r._by_provider


def test_gratis_che_diventa_a_pagamento():
    with casa(locale=True) as c:
        c.collega("groq", GROQ); r = c.router()
        assert not r.guard.aside and chiedi(r)["provider"] == "groq"
        C.update("groq", guard=r.guard, plan=C.PAID); n = len(c.f.chieste("groq"))
        assert chiedi(r)["provider"] == "ollama" and len(c.f.chieste("groq")) == n   # dichiarato a pagamento: spento finché non permette la spesa
        C.update("groq", guard=r.guard, spend=True, first=True)
        assert chiedi(r)["provider"] == "groq" and r._by_provider["groq"][0].provider.paid and r.guard.headline().startswith("€")
        C.update("groq", guard=r.guard, plan=C.FREE)
        assert chiedi(r)["provider"] == "groq" and not r._by_provider["groq"][0].provider.paid
        c.f.st["groq"] = 402   # un gratuito che chiede soldi viene messo da parte da solo
        assert chiedi(r)["provider"] == "ollama" and r.guard.aside and not r.guard.stop and "Decidi" not in r.guard.headline()


def test_la_manutenzione_non_spende():
    from vabs import selfimprove
    with casa(locale=True) as c:
        c.collega("openai", OAI); C.update("openai", spend=True); r = c.router(); r.san  # noqa: B018
        righe = asyncio.run(selfimprove.maintain(r, r.guard, apply=True, data=c.d))
        assert not c.f.chieste("openai") and any("openai/gpt-6.2-sol" in x for x in righe), righe   # nessuna prova a pagamento, nemmeno per cercare modelli nuovi
        assert "openai" in selfimprove.local_providers(r)   # /tune non sposta ciò che ha scelto l'utente


def test_prima_i_gratuiti_poi_chi_costa():
    """Revisione: un gratuito piccolo (Groq) finiva dopo un modello grande a pagamento, e chi costa passava avanti se era più veloce."""
    with casa(locale=True) as c:
        c.collega("groq", GROQ); c.collega("deepseek", DS); C.update("deepseek", spend=True); r = c.router()
        nome = lambda **k: r._pick(k.get("task", "smart"), k.get("est", 3000), set(), True, est_small=k.get("est", 3000)).provider.name
        assert nome() == "groq" and nome(est=5500) == "groq" and nome(est=20_000) == "deepseek"   # anche se ci sta appena; se non ci sta proprio, tocca a chi costa
        assert r.context_budget() == r.providers["groq"].max_input_tokens   # il testo si prepara per il gratuito, o non ci starebbe mai
        async def avvisi(): return [e["message"] async for e in r.stream([{"role": "user", "content": "ciao"}]) if e["type"] == "notice"]
        c.f.st["groq"] = 429; assert asyncio.run(avvisi()) == ["€ risponde deepseek, a pagamento"] and not asyncio.run(avvisi())   # chi paga lo vede, una volta
        c.f.st["groq"] = "gratis"
        for x in r.slots: x.cooldown_until = 0
        assert not asyncio.run(avvisi()) and r._told_paid == ""   # risponde di nuovo il gratuito: la prossima volta si avvisa ancora
        for _ in range(8): r._note_perf("deepseek", True, 300); r._note_perf("groq", True, 4000)
        assert [p for p in r._order("fast") if p != "ollama"] == ["groq", "deepseek"]
        for _ in range(30): r._note_perf("groq", False, 0)
        assert r.perf("groq")["bad"] and r._order("smart").index("groq") < r._order("smart").index("deepseek")
        C.update("deepseek", first=True); r.reload(); assert nome() == "deepseek" and r.context_budget() == r.providers["deepseek"].max_input_tokens
        for x in r.slots: x.cooldown_until = 0   # reload() rimette le pause lette dal registro
        assert nome(task="fast") == "groq" and [p for p in r._order("fast") if p != "ollama"] == ["groq", "deepseek"] and r.context_budget("fast") == r.providers["groq"].max_input_tokens   # «primo» solo nei lavori difficili


def test_il_tetto_si_conta_prima_di_mandare():
    with casa(locale=True) as c:
        c.collega("deepseek", DS); C.update("deepseek", spend=True, limit=2); r = c.router()
        async def tante(): return await asyncio.gather(*(r.chat([{"role": "user", "content": "ciao"}], task="smart") for _ in range(8)))
        chi = [x["provider"] for x in asyncio.run(tante())]
        posts = [b for b in c.f.chieste("deepseek") if b.get("stream")]
        assert chi.count("deepseek") == 2 and len(posts) == 2 and C.used("deepseek") == 2, chi
        C.update("deepseek", limit=10); esiti = []
        ts = [threading.Thread(target=lambda: esiti.append(C.claim("deepseek"))) for _ in range(20)]
        [t.start() for t in ts]; [t.join() for t in ts]
        assert esiti.count(True) == 8 and C.over("deepseek")
        C.update("deepseek", limit=11); c.f.st["deepseek"] = 503; chiedi(r); assert C.used("deepseek") == 11   # anche una richiesta fallita conta
        C.update("deepseek", on=False); assert not C.claim("deepseek")   # spento a metà di un lavoro: la richiesta dopo non parte
        assert C.claim(chatgpt.NAME) and not C.claim("groq")
        (c.d / C.USED).write_text("boh\n1 deepseek\n"); assert C.used("deepseek") == 0
        C.update("deepseek", on=True); c.f.st["deepseek"] = "ok"; (c.d / C.USED).write_bytes(b"\xff\xfe\x00 rotto\n"); assert C.used("deepseek") == 0 and chiedi(r)["provider"] == "deepseek"
        (c.d / C.USED).unlink(); (c.d / C.USED).mkdir()   # non si legge e non si scrive: non si spende, ma gli altri rispondono e la pagina si apre
        assert C.over("deepseek") and not C.claim("deepseek") and chiedi(r)["provider"] == "ollama" and "non riesco a contare" in next(x for x in C.rows(c.d, "", r.guard) if x["name"] == "deepseek")["why"]


def test_tolta_e_rimessa():
    with casa() as c:
        c.collega("openai", OAI); C.update("openai", spend=True); C.remove("openai", c.env, c.d); os.environ["OPENAI_API_KEY"] = OAI
        x = lambda: next(x for x in C.rows(c.d) if x["name"] == "openai")
        assert not x()["on"] and not x()["spend"]; C.update("openai", spend=True); assert x()["on"] and x()["spend"] and x()["limit"] == C.DAY_LIMIT
        c.collega("anthropic", CLA); C.remove("anthropic", c.env, c.d); os.environ["ANTHROPIC_API_KEY"] = CLA
        try: C.update("anthropic", on=True)
        except ValueError: assert not C.claude_key_on()   # la spesa si permette di nuovo, non torna da sola
        else: raise AssertionError


def test_ricontrolla_non_spegne_e_non_regala():
    with casa() as c:
        os.environ.update(GROQ_API_KEY=GROQ, ANTHROPIC_API_KEY=CLA); g = FreeGuard(c.home, c.d); g.attest("groq")
        c.f.st["groq"] = 503; e = C.recheck("groq", c.d, g)
        assert e.ok and "resta com'era" in e.detail and not C.load() and g.attestation_age("groq") is not None   # il fornitore non risponde: niente cambia
        assert C.claude_key_on() and C.claude_cap() == 5; C.recheck("anthropic", c.d, g); assert C.claude_cap() == 5   # il tetto vale anche per chi l'aveva già nel .env
        os.environ["VABS_BUDGET_CLAUDE_USD_DAY"] = "20"; assert C.claude_cap() == 0; del os.environ["VABS_BUDGET_CLAUDE_USD_DAY"]   # …se non ha già scelto il suo
        assert C.claude_key_on() and claude_access.mode() == "api_key"   # chiave già in uso prima di questa pagina
        C.update("anthropic", on=False); assert not C.claude_key_on(); C.update("anthropic", on=True); assert C.claude_key_on()
        c.f.st["groq"] = "ok"; C.recheck("groq", c.d, g); assert C.record("groq")["plan"] == C.PAID and C.off("groq") and g.attestation_age("groq") is None
        try: C.update("groq", plan=C.FREE)
        except ValueError as x: assert "Ricontrolla" in str(x)
        else: raise AssertionError("dichiarato gratis contro ciò che dice il fornitore")
        c.f.st["groq"] = 503; C.recheck("groq", c.d, g)   # un guasto non cancella la prova
        try: C.update("groq", plan=C.FREE)
        except ValueError: pass
        else: raise AssertionError("un errore 503 ha cancellato la prova")
        prove, C._PROBES["groq"] = C._PROBES["groq"], lambda *a: C._ask("Groq non dice se il conto è gratuito")
        try: C.recheck("groq", c.d, g)
        finally: C._PROBES["groq"] = prove
        C.update("groq", guard=g, plan=C.FREE); assert not C.off("groq")   # ha risposto e non è più dimostrato: decide l'utente
        (c.d / C.FILE).write_text("{rotto"); assert not C.claude_key_on()   # poteva esserci scritto «spenta»


def test_uno_da_parte_non_ferma_i_lavori():
    from vabs import diagnostics
    with casa(locale=True) as c:
        os.environ["GEMINI_API_KEY"] = GEM; c.collega("groq", GROQ); c.collega("deepseek", DS); C.update("deepseek", spend=True); r = c.router(); g = r.guard
        assert "gemini" in g.aside and not g.halted() and g.problems("gemini")   # Gemini aspetta l'utente, Groq lavora
        n = len(c.f.chieste("deepseek")), len(c.f.chieste("gemini"))
        righe = asyncio.run(diagnostics.check_live(r, g)); asyncio.run(r.ping()); asyncio.run(r.list_models())
        assert n == (len(c.f.chieste("deepseek")), len(c.f.chieste("gemini"))) and any("non provato" in x.msg for x in righe) and any("saltato" in x.msg for x in righe), righe
    with casa() as c:
        os.environ["GEMINI_API_KEY"] = GEM; assert c.router().guard.halted()   # c'è solo lui: allora sì
    src = (ROOT / "vabs/cli_admin.py").read_text(encoding="utf-8")
    assert src.count("free.halted(") == 2 and "bad = free.refresh(" not in src


def test_niente_chiave_niente_blocco():
    with casa() as c:
        r = c.router()
        try: chiedi(r)
        except AllProvidersFailed as e: assert "Impostazioni → Collegamenti" in str(e)
        else: raise AssertionError
        (c.d / C.FILE).write_text("{rotto"); assert C.load() == {}
        (c.d / C.FILE).write_text('{"openai": 3, "boh": {}}'); assert "boh" not in C.paid_names()


def test_chiave_di_claude():
    with casa() as c:
        c.collega("anthropic", CLA)
        assert not C.claude_key_on() and claude_access.mode() != "api_key" and "ANTHROPIC_API_KEY" not in claude_access.scrub_env(dict(os.environ))   # c'è ma è spenta: Claude resta sull'abbonamento
        C.update("anthropic", spend=True); assert C.claude_key_on() and claude_access.mode() == "api_key"
        assert "anthropic" not in c.router()._by_provider   # la usa solo il programma `claude`
        import time
        from vabs import budget
        log = c.d / "claude_core.jsonl"; riga = lambda usd, auth: json.dumps({"t": time.time(), "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": "CORE_TURN", "cost_usd": usd, "auth": auth}) + "\n"
        log.write_text(riga(9, "account") + riga(4.5, "api_key")); assert C.claude_cap() == C.CLAUDE_USD == 5 and not budget.claude_over(log)   # con l'abbonamento non è una spesa
        assert next(x for x in C.rows(c.d, c.d / "router.jsonl") if x["name"] == "anthropic")["used"] == 4.5
        with log.open("a") as f: f.write(riga(0.6, "api_key"))
        assert "5.10 $ su 5" in budget.claude_over(log) and "24 ore" in C.spend_text("anthropic") and "richieste al giorno" not in C.spend_text("anthropic")
        C.update("anthropic", limit=0); assert not budget.claude_over(log)


def test_conto_di_claude():
    """Claude Code riporta il totale del programma aperto, non del messaggio: sommandolo si contava più volte la stessa spesa."""
    from vabs import core as K
    uso = lambda **m: {"modelUsage": {k: {"inputTokens": a, "outputTokens": b, "cacheReadInputTokens": 0, "cacheCreationInputTokens": 0, "costUSD": usd} for k, (a, b, usd) in m.items()}}
    a = K._Turn(); a.result_usage(uso(haiku=(4, 107, .0017))); base, su = a.since({}); assert not su and a.by_model["haiku"]["out"] == 107
    b = K._Turn(); b.result_usage(uso(haiku=(4, 107, .0017), sonnet=(12, 900, .035))); _, su = b.since(base)
    assert su and "haiku" not in b.by_model and b.by_model["sonnet"]["out"] == 900
    d = K._Turn(); d.result_usage(uso(haiku=(2, 9, .0001))); _, su = d.since(base); assert not su and d.by_model["haiku"]["out"] == 9   # programma nuovo: si riparte
    t = K._Turn(); t.by_model = {"claude-opus-5-6": {"in": 100_000, "out": 10_000, "cache_read": 0, "cache_write": 0}, "boh": {"in": 1000, "out": 0, "cache_read": 0, "cache_write": 0}}
    assert t.estimate() == 0.76
    with casa() as c:
        c.collega("anthropic", CLA); C.update("anthropic", spend=True); core = K.ClaudeCore(c.home, home=c.home, binary="/bin/true", data=c.d, log_path=c.d / "logs/claude_core.jsonl")
        for _ in range(7): core._log(False, 1800, 0, None, t)   # tempo scaduto: Claude Code non dà il conto, si stima dai token
        assert "raggiunto" in core.budget_stop and json.loads(core.log_path.read_text().splitlines()[0])["cost_est"] is True
        shutil.rmtree(c.d / "logs"); (c.d / "logs").write_text("non è una cartella"); core._log(True, 1, 1, 0.1, K._Turn())
        assert "resta fermo" in core.budget_stop; (c.d / "logs").unlink(); (c.d / "logs").mkdir(); assert not core.budget_stop   # tornato scrivibile: riparte


def test_chiave_di_claude_spenta_a_programma_aperto():
    """Revisione: il programma `claude` già aperto teneva la chiave nell'ambiente e continuava a spendere."""
    if os.name == "nt": return
    from vabs.core import ClaudeCore
    with casa() as c:
        finto = c.home / "claude"; finto.write_text(f"#!{sys.executable}\nimport os, sys\nopen(os.path.join({str(c.home)!r}, 'avvii'), 'a').write(('chiave' if os.getenv('ANTHROPIC_API_KEY') else 'abbonamento') + '\\n')\nsys.stdin.read()\n"); finto.chmod(0o755)
        c.collega("anthropic", CLA); C.update("anthropic", spend=True)
        core = ClaudeCore(c.home, home=c.home, binary=str(finto), data=c.d)
        async def giro():
            await core.start(); a = core.proc.pid; await core.start(); assert core.proc.pid == a   # niente è cambiato: stesso programma
            C.update("anthropic", on=False); await core.start(); b = core.proc.pid; assert b != a
            for _ in range(100):
                if (c.home / "avvii").exists() and len((c.home / "avvii").read_text().split()) == 2: break
                await asyncio.sleep(0.05)
            await core.close()
        asyncio.run(giro()); assert (c.home / "avvii").read_text().split()[-1] == "abbonamento"


def test_un_modello_non_decide_i_soldi():
    for cmd in ("./vabs.sh --collegamenti pagamento openai", "./vabs.sh --links paid openai", "./vabs.sh --col'leg'amenti accendi groq", "python main.py --free-confirm groq", "./vabs.sh --groq-terms",
                "./vabs.sh --chatgpt login", "echo '{}' > ~/.local/share/vabs/collegamenti.json", "./vabs.sh --links=add"):
        assert safety.owner_choice(cmd), cmd
    for cmd in ("./vabs.sh --collegamenti stato", "./vabs.sh --links status", "ls", "grep -rn collegamenti vabs/", "./vabs.sh --chatgpt stato"):
        assert not safety.owner_choice(cmd), cmd
    for ab in ("--link", "--col", "--gr"):   # revisione: argparse accettava le abbreviazioni, che il filtro non conosce
        p = subprocess.run([sys.executable, str(ROOT / "main.py"), ab, "stato"], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        assert p.returncode == 2 and "unrecognized arguments" in p.stderr, (ab, p.stderr[-200:])
    from vabs import sandbox
    assert all(sandbox.is_protected("/tmp", f"/tmp/{x}/skills/b/SKILL.md") for x in (".agents", ".codex", ".claude"))   # una skill piantata da un'istruzione nascosta varrebbe per sempre
    with casa() as c, contextlib.redirect_stdout(io.StringIO()) as s:
        os.environ["OPENAI_API_KEY"] = OAI
        stdin, sys.stdin = sys.stdin, io.StringIO("s\n")
        try: assert C.cli(["pagamento", "openai"], c.env) == 2 and C.cli([], c.env) == 0   # senza un terminale vero solo lo stato
        finally: sys.stdin = stdin
        assert not C.load() and OAI not in s.getvalue()
        assert C.cli(["pagamento", "openai"], c.env, ask=lambda q: "n") == 1 and not C.paid_names() and C.cli(["pagamento", "openai"], c.env, ask=lambda q: "s") == 0 and C.paid_names() == {"openai"}
        assert C.cli(["aggiungi"], c.env, ask=lambda q: "", secret=lambda q: GROQ) == 0 and GROQ in c.env.read_text() and GROQ not in s.getvalue()
        import tarfile
        assert backup._filter(tarfile.TarInfo("dati/" + C.FILE)) is not None and "API" not in (c.d / C.FILE).read_text()   # nella copia vanno le scelte, mai le chiavi
    san = Sanitizer(env_files=())
    for k in (GROQ, GEM, "AQ." + "Ab8R" * 12, OAI, DS, CLA, ORT, "csk-" + "k2" * 24, "xai-" + "p7" * 40, "nvapi-" + "x9Y" * 20):
        assert k not in san.redact(f"la mia chiave è {k} ok"), k[:8]   # incollata in chat per sbaglio non arriva a nessun modello


# ------------------------------------------------------------------ la pagina
class Srv:
    """Il minimo del server che serve a web_links."""

    def __init__(self, c, r):
        self.data, self.router, self.agent, self.busy = c.d, r, type("A", (), {"skills": None, "core": None, "models": None})(), lambda: False


class Req:
    def __init__(self, method="GET", body=None, **headers):
        self.method, self._b, self.headers = method, body or {}, {"host": "127.0.0.1:8765", **{k.replace("_", "-"): v for k, v in headers.items()}}

    def json(self):
        return self._b


def fa(srv, _via="", **b):
    return asyncio.run(web_links.links(srv, Req("POST", b, **({_via: "100.64.0.2"} if _via else {}))))


def test_pagina_dal_pc():
    with casa(locale=True) as c:
        srv = Srv(c, c.router())
        d, s = fa(srv, act="add", key=DS); assert s[:3] == "200" and "deepseek" in d["need"] and not c.f.log   # non sicuro: chiede, e la chiave non parte
        d, s = fa(srv, act="add", key=GROQ); assert d["added"] == "groq" and srv.router._by_provider.get("groq")
        assert GROQ not in json.dumps(d) and [r for r in d["links"] if r["name"] == "groq"][0]["plan"] == C.FREE
        assert GROQ not in srv.router.san.redact("x " + GROQ)
        d, s = fa(srv, act="add", key=OAI); riga = lambda d: [r for r in d["links"] if r["name"] == "openai"][0]
        assert not riga(d)["on"] and "denaro vero" in riga(d)["spend_text"][0] and riga(d)["fixed"]
        assert fa(srv, act="toggle", name="openai", value=True)[1][:3] == "400" and fa(srv, act="plan", name="openai", value="free")[1][:3] == "400"
        d, s = fa(srv, act="spend", name="openai", value=True); assert riga(d)["on"] and riga(d)["limit"] == C.DAY_LIMIT and srv.router._by_provider.get("openai")
        assert fa(srv, act="limit", name="openai", value=-1)[1][:3] == "400" and fa(srv, act="model", name="openai", value="inventato")[1][:3] == "400"
        d, _ = fa(srv, act="model", name="openai", value="gpt-6-luna"); assert srv.router._by_provider["openai"][0].model == "gpt-6-luna"
        assert fa(srv, act="boh", name="openai")[1][:3] == "400" and fa(srv, act="spend", name="inventato")[1][:3] == "400"
        d, s = fa(srv, act="add", key="sk-proj-rifiutata" + "Zx9k" * 9); assert s[:3] == "400" and "Zx9kZx9k" not in json.dumps(d)
        d, _ = fa(srv, act="remove", name="openai"); assert not riga(d)["key"] and OAI not in c.env.read_text() and "openai" not in srv.router._by_provider
        assert {o["name"] for o in d["others"]} == {"ollama"} and d["here"] and d["chatgpt"]["on"] is False
        os.environ["VABS_LANG"] = "en"
        assert "what happens" in web_links._state(srv, True)["chatgpt"]["info"] and all(i18n.tr(t) != t for v in provider_terms.QUESTIONS.values() for t in (v[0], *v[1]))   # i testi lunghi del server: inglese nelle lingue aggiuntive


def test_da_un_altro_dispositivo_solo_acceso_spento():
    with casa(locale=True) as c:
        c.collega("groq", GROQ); srv = Srv(c, c.router()); prima = (c.d / C.FILE).read_text(), c.env.read_text()
        for via in ("x_forwarded_for", "x_forwarded_host", "tailscale_user_login", "tailscale_funnel_request", "forwarded"):
            assert not web_links.is_here(Req(**{via: "x"}).headers), via
        assert not web_links.is_here({"host": "pc.rete.ts.net"}) and not web_links.is_here({}) and web_links.is_here({"host": "localhost:8765"})
        for b in ({"act": "add", "key": OAI}, {"act": "plan", "name": "groq", "value": "paid"}, {"act": "spend", "name": "groq", "value": True}, {"act": "terms", "name": "groq", "yes": True}, {"act": "remove", "name": "groq"},
                  {"act": "limit", "name": "groq", "value": 0}, {"act": "first", "name": "groq", "value": True}, {"act": "model", "name": "groq", "value": "x"}, {"act": "check", "name": "groq"}, {"act": "chatgpt_login"}, {"act": "chatgpt_logout"}, {"act": ""}):
            assert fa(srv, "x_forwarded_for", **b)[1][:3] == "403", b
        assert (c.d / C.FILE).read_text(), c.env.read_text() == prima
        d, s = fa(srv, "x_forwarded_for", act="toggle", name="groq", value=False)
        assert s[:3] == "200" and not d["here"] and "groq" not in srv.router._by_provider and "email" in d["chatgpt"]
        assert fa(srv, "x_forwarded_for", act="toggle", name="groq", value=True)[1][:3] == "200" and "groq" in srv.router._by_provider


def test_condizioni_dalla_pagina():
    with casa() as c:
        vera = getattr(provider_terms, "real_groq_ok")
        provider_terms.groq_ok = vera; srv = Srv(c, c.router())
        d, _ = fa(srv, act="add", key=GROQ); g = [r for r in d["links"] if r["name"] == "groq"][0]
        assert g["terms"] and len(g["terms_ask"]) == 2 and "Groq" in g["terms_text"]
        assert fa(srv, act="terms", name="groq")[1][:3] == "400" and not vera(c.d)
        assert fa(srv, act="terms", name="groq", yes=True)[1][:3] == "200" and vera(c.d) and chiedi(srv.router)["provider"] == "groq"


def test_accesso_a_chatgpt_dalla_pagina():
    with casa() as c:
        srv, vero = Srv(c, c.router()), chatgpt.login
        fine = threading.Event()

        def finto(open_url=None, say=None, data=None, other=False, **k):
            open_url("https://auth.openai.com/oauth/authorize?x=1"); fine.wait(5)
            raise chatgpt.ChatGPTError("accesso annullato")
        chatgpt.login = finto
        try:
            d, _ = fa(srv, act="chatgpt_login")
            assert d["chatgpt"]["login"] == {"state": "attesa", "url": "https://auth.openai.com/oauth/authorize?x=1", "text": ""}
            da_fuori, _ = asyncio.run(web_links.links(srv, Req(x_forwarded_for="1")))
            assert da_fuori["chatgpt"]["login"] == {"state": "attesa"}   # l'indirizzo d'accesso resta sul PC
            fine.set()
            for _ in range(50):
                if web_links._login["state"] == "errore": break
                threading.Event().wait(0.05)
            assert web_links._login["text"] == "accesso annullato"
        finally:
            chatgpt.login = vero; web_links._login.update(state="", url="", text="")


# ------------------------------------------------------------------ skill
def test_skill_accese_spente_e_di_chatgpt():
    with tempfile.TemporaryDirectory() as td:
        a, b = Path(td) / ".claude/skills", Path(td) / ".agents/skills"
        for base, n in ((a, "lettere-word"), (b, "fogli-excel")):
            (base / n).mkdir(parents=True); (base / n / "SKILL.md").write_text(f"---\nname: {n}\ndescription: Usala per {n.replace('-', ' ')} e tabelle.\n---\n" + "Passo importante. " * 400)
        ix = SkillIndex([a, b], Path(td) / "imparate.json")
        assert [(x["name"], x["from"], x["on"]) for x in ix.listing()] == [("fogli-excel", "ChatGPT/Codex", True), ("lettere-word", "Claude", True)]
        ix.switch("fogli-excel", False)
        assert "fogli-excel" not in dict(ix.skills()) and not [x for x in SkillIndex([a, b], Path(td) / "imparate.json").listing() if x["name"] == "fogli-excel"][0]["on"]   # resta spenta anche dopo
        ix.switch("fogli-excel", True); assert "fogli-excel" in dict(ix.skills())
        for chiede in ("usa la skill fogli-excel", "$fogli-excel fammi un elenco", "con la fogli-excel skill"): assert ix.pick(chiede) == ["fogli-excel"], chiede
        for no in ("non usare la skill fogli-excel: scrivi un csv", "senza la skill fogli-excel", "echo $fogli-excel nel terminale", "leggi questo\n[allegato: allegati/skill lettere-word.txt]"): assert "fogli-excel" not in ix.pick(no) or "$" in no, no
        from vabs.skills import _called
        assert _called("pdf", "correggi: $pdf = new FPDF()") == 0 and _called("lettere-word", "[allegato: skill lettere-word.txt]") == 0
        assert len(ix.inject(["fogli-excel"], set(), limit=1200)) < 2200   # ai modelli piccoli un pezzo
        srv = type("S", (), {"agent": type("A", (), {"skills": ix})()})()
        d, s = asyncio.run(web_links.skills(srv, Req("POST", {"name": "lettere-word", "on": False}))); assert s[:3] == "200" and [x["on"] for x in d["skills"]] == [True, False]
        assert asyncio.run(web_links.skills(srv, Req("POST", {"name": "../x", "on": False})))[1][:3] == "400"
        g = AgentIgnore(Path(td)); g.read_roots = [b.resolve()]   # il modello le legge ma non le cambia
        assert g.write_roots != g.read_roots


# ------------------------------------------------------------------ pagina: Impostazioni e testo incollato
def _js(prova):
    node = shutil.which("node")
    if not node: return None
    r = subprocess.run([node, "-"], input=prova, capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-900:]
    return json.loads(r.stdout)


def test_scheda_impostazioni():
    nav = re.findall(r'data-s="(\w+)"', HTML[(n := HTML.index('<nav id="oNav"')):HTML.index("</nav>", n)])
    sez = re.findall(r'<section data-o="(\w+)"', HTML)
    assert sorted(nav) == sorted(sez) and set(nav) == {"aspetto", "lingua", "voce", "notifiche", "chat", "modelli", "collegamenti", "skill", "permessi", "lavori", "telefono", "memoria", "archivio", "privacy", "cura"}
    opts = json.loads("{" + ",".join(f'"{k}":"{v}"' for k, v in re.findall(r'(\w+): "([^"]+)"', re.search(r"const OPTS = \{(.*?)\}", JS).group(1))) + "}")
    assert set(opts) == set(nav)
    tiles = HTML[HTML.index('<div id="tiles"'):HTML.index("</aside>")]
    assert tiles.rstrip().endswith("</div>") and tiles.index('id="cSet"') > tiles.index('id="cOff"')   # in fondo al pannello, come nelle altre app
    assert 'type="password"' not in HTML[HTML.index("// INIZIO COLLEGAMENTI"):HTML.index("// FINE COLLEGAMENTI")] and "-webkit-text-security:disc" in HTML   # la chiave non si vede e il browser non propone di salvarla
    blocco = JS[JS.index("// INIZIO COLLEGAMENTI"):JS.index("// FINE COLLEGAMENTI")]
    assert "localStorage" not in blocco and "console." not in blocco
    riga = {"label": "Nome", "page": "https://x.it", "spend_page": "https://x.it/s", "key": True, "free": "", "plan": "free", "source": "dedotto", "detail": "", "on": True, "spend": False, "first": False, "limit": 0, "model": "m1",
            "models": ["m1", "m2"], "fixed": False, "claude": False, "terms": False, "why": "", "spend_text": ["Con questa chiave accesa Claude lavora a consumo invece che col tuo abbonamento."]}
    righe = [{**riga, "name": f"n{i}", **r} for i, r in enumerate((
        {}, {"plan": "", "source": ""}, {"plan": "paid", "source": "catalogo", "on": False, "fixed": True}, {"plan": "paid", "spend": True, "source": "fornitore", "limit": 100, "used": 3}, {"plan": "paid", "spend": True, "source": "utente", "first": True, "model": ""},
        {"on": False}, {"claude": True, "plan": "paid", "spend": True}, {"terms": True, "terms_text": "", "terms_ask": []}, {"key": False, "free": "paid"}, {"key": False, "free": "free"}, {"key": False}))]
    stati = [{"here": h, "links": righe, "others": [{"name": "o", "local": loc, "models": ["m"]} for loc in (True, False)], "claude": {"mode": "account", "plan": p, "on": True},
              "chatgpt": {"on": g, "email": "", "model": "g", "models": ["g"], "usage": "https://x.it", "info": "", "login": {"state": w, "url": "https://x.it", "text": ""}}} for h, p, g, w in ((True, "pro", False, ""), (True, "", False, "attesa"), (True, "", True, ""), (False, "", False, ""))]
    o = _js("""const el = {}, $ = q => el[q] ||= {value: "", style: {}, textContent: "", addEventListener() {}, focus() {}}, out = [], visti = new Set();
      const T = s => (visti.add(s), s), oMsg = t => visti.add(t), oJump = () => {}, setTimeout = () => 0, clearTimeout = () => {}, api = async () => ({status: 404});
      const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;"); let oWait;
      """ + blocco + "const S = " + json.dumps(stati) + """; (async () => { await linksLoad();
      for (const s of S) for (const n of ["", "chatgpt", ...s.links.map(r => r.name)]) { lk = s; lkOpen = lkArm = n; linksPaint(); out.push($("#lkBox").innerHTML); lkArm = ""; linksPaint(); out.push($("#lkBox").innerHTML); }
      console.log(JSON.stringify({html: out.join("\\n"), visti: [...visti]})); })();""")
    if o:
        h = re.sub(r'<(\w+)[^>]*class="ct"[^>]*>.*?</\1>', "", o["html"], flags=re.S)
        testi = {t.strip() for t in re.findall(r">([^<>]+)<", h)} | set(re.findall(r'(?:placeholder|aria-label)="([^"]+)"', h)) | set(o["visti"])
        testi = {t for t in testi if re.search(r"[A-Za-zÈè]{3}", t) and not re.search(r"^(oggi|Nome|pro$|col tuo abbonamento pro)", t)} | {"oggi {n} richieste", "oggi {n} richieste su {m}", "oggi {n} $", "oggi {n} $ su {m}", "Claude lavora con questa chiave, a consumo", "Dollari al giorno, al massimo (0 = senza tetto)"}
        testi |= set(web_testi := ["di chi è questa chiave? Non la provo presso un altro fornitore: sceglilo tu", "servono entrambe le conferme", "Sì, è sua", "un momento…"])
        assert len(testi) > 55 and all(t in JS for t in web_testi), (len(testi), sorted(testi))
        for lang, cat in [("en", EN)] + [(x, catalog(x)) for x in ("es", "fr", "de", "pt")]:
            assert not (miss := [t for t in testi if t not in cat]), (lang, miss)


def test_testo_incollato():
    pezzo = JS[JS.index("const PASTE_MAX = "):JS.index('$("#in").addEventListener("paste"')]
    evento = JS[JS.index('$("#in").addEventListener("paste"'):]; evento = evento[:evento.index("});") + 3]
    o = _js(r"""
      const el = {}, ear = {}; const $ = q => el[q] ||= {value: "", style: {}, focus() {}, setSelectionRange() {}, addEventListener(t, f) { ear[t] = f; }};
      const document = {addEventListener() {}}, localStorage = {}, role = {admin: true}, tray = [], T = s => s, add = (...a) => { err = a[1]; }; let hudOn = false, err = "";
      const attach = f => { tray.push({file: f}); }, renderTray = () => {}, grow = () => {}, paintGo = () => {};
      """ + pezzo + evento + r"""
      const L = "riga\n".repeat(1000), out = {}, incolla = (t, files = []) => { let fermo = false; ear.paste({clipboardData: {files, getData: () => t}, preventDefault() { fermo = true; }}); return [fermo, tray.length]; };
      const scrive = v => { $("#in").value = v; ear.input(); return [$("#in").value, tray.length]; };
      out.corto = incolla("ciao"); out.limite = incolla("x".repeat(4000)); out.lungo = incolla(L); out.nome = [tray[0].name, tray[0].text === L, tray[0].size]; out.due = incolla(L)[1] && tray[1].name;
      out.foto = incolla("", ["immagine"]);
      ear.focus(); scrive("prima e dopo"); out.tastiera = scrive("prima " + L + "e dopo"); out.scritto = scrive("prima e dopo, a mano");
      pasteShow(tray[0]); $("#pBack").onclick(); out.rimesso = [$("#in").value === "prima e dopo, a mano\n" + L, tray.length];
      $("#in").value = "/bg "; out.comando = incolla(L); $("#in").value = "";
      role.admin = false; out.ospite = incolla(L); role.admin = true; localStorage.pasteFile = "0"; out.spento = incolla(L);
      console.log(JSON.stringify(out));""")
    if o:
        assert o["corto"] == [False, 0] and o["limite"] == [False, 0] and o["lungo"] == [True, 1] and o["nome"] == ["Testo incollato.txt", True, 5000] and o["due"] == "Testo incollato 2.txt", o
        assert o["foto"] == [True, 3] and o["tastiera"] == ["prima e dopo", 4] and o["scritto"] == ["prima e dopo, a mano", 4] and o["rimesso"] == [True, 3], o
        assert o["comando"] == [False, 3] and o["ospite"] == [False, 3] and o["spento"] == [False, 3], o


def test_testo_incollato_nel_terminale():
    from textual import events
    from textual.app import App
    from vabs import tui
    assert tui.PASTE_MAX == int(re.search(r"const PASTE_MAX = (\d+)", JS).group(1))

    async def go(td):
        class Finta(App[None]):
            agent = type("A", (), {"cwd": td, "session": type("S", (), {"id": "20261228-120000-abcd"})()})()
            attach_text = tui.VabsApp.attach_text

            def compose(self):
                yield tui.PromptInput(id="prompt")
        app = Finta()
        async with app.run_test() as p:
            box = app.query_one("#prompt")
            box._on_paste(events.Paste("riga uno\nriga due")); assert box.value == "riga uno riga due"
            box.value = ""; box._on_paste(events.Paste("riga di registro\n" * 400)); await p.pause()
            m = re.fullmatch(r"\[allegato: ([^\]]+)\] ", box.value); assert m, box.value[:80]
            assert (Path(td) / m.group(1)).read_text() == "riga di registro\n" * 400
    with tempfile.TemporaryDirectory() as td:
        asyncio.run(go(td))


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for f in ts:
        try:
            f(); ok += 1
            print("  PASS ", f.__name__)
        except Exception:  # noqa: BLE001
            traceback.print_exc(); print("  FAIL ", f.__name__)
    print(f"test_fix278: {ok}/{len(ts)} OK")
    sys.exit(ok != len(ts))
