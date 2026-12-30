"""
test_fix56 — chat chiuse archiviate in <id>.zip (il .meta resta fuori): elenco senza aprire lo zip, load/transcript
letti dallo zip, ripresa = scompatta, compact all'avvio solo per le chiuse ferme, permessi 600. Niente rete.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import traceback
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs.sessions import SessionStore  # noqa: E402
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import core, llm_router, tools_ext  # noqa: E402
from tests import posix_mode   # noqa: E402
from tests import salta_su_windows   # noqa: E402

MSGS = [{"role": "user", "content": "ciao zip " * 50}, {"role": "assistant", "content": "ok " * 200}]


def _chat(store):
    meta = store.new("/tmp", title="")
    store.mark_live(meta.id)
    store.save(meta, MSGS, "riassunto")
    store.transcript_add(meta.id, "user", "ciao zip")
    store.transcript_add(meta.id, "assistant", "ok")
    return meta


def test_release_archives_and_reads():
    with tempfile.TemporaryDirectory() as d:
        st = SessionStore(d)
        meta = _chat(st)
        assert (st.dir / f"{meta.id}.json").is_file()            # attiva: in chiaro
        st.release(meta.id)
        names = sorted(p.name for p in st.dir.iterdir() if p.name != ".lock")
        assert names == [f"{meta.id}.meta", f"{meta.id}.zip"], names
        assert posix_mode((st.dir / f"{meta.id}.zip"), 0o600) == 0o600
        with zipfile.ZipFile(st.dir / f"{meta.id}.zip") as zf:
            assert sorted(zf.namelist()) == [f"{meta.id}.json", f"{meta.id}.transcript.jsonl"]
        assert st.list()[0][0].title.startswith("ciao zip")          # elenco dal .meta
        m, msgs, summ = st.load(meta.id)
        assert msgs == MSGS and summ == "riassunto"
        assert st.transcript(meta.id) == [("user", "ciao zip"), ("assistant", "ok")]
        assert not (st.dir / f"{meta.id}.json").exists()          # letto senza scompattare


def test_resume_unpacks_then_rearchives():
    with tempfile.TemporaryDirectory() as d:
        st = SessionStore(d)
        meta = _chat(st)
        st.release(meta.id)
        m, msgs, _ = st.load(meta.id)
        st.mark_live(m.id)
        st.transcript_add(m.id, "user", "riprendo")
        assert not (st.dir / f"{m.id}.zip").exists()
        st.save(m, msgs + [{"role": "user", "content": "riprendo"}], "")
        assert [r for r, _ in st.transcript(m.id)] == ["user", "assistant", "user"]
        st.release(m.id)
        assert st.load(m.id)[1][-1]["content"] == "riprendo"
        assert len(st.transcript(m.id)) == 3


def test_compact_on_start_only_idle_and_closed():
    with tempfile.TemporaryDirectory() as d:
        st = SessionStore(d)
        old, fresh, live = _chat(st), _chat(st), _chat(st)
        for x in (old, fresh):
            (st.dir / f"{x.id}.live").unlink()
        past = time.time() - 3600
        for e in ("json", "transcript.jsonl"):
            os.utime(st.dir / f"{old.id}.{e}", (past, past))
            os.utime(st.dir / f"{live.id}.{e}", (past, past))
        SessionStore(d)                                               # avvio
        assert (st.dir / f"{old.id}.zip").is_file()
        assert (st.dir / f"{fresh.id}.json").is_file()                # chiusa da poco: forse un altro processo
        assert (st.dir / f"{live.id}.json").is_file()                 # attiva: mai
        (st.dir / "orfana.live").write_text("999999999")                # pid inesistente, nessun .meta
        SessionStore(d)
        assert not (st.dir / "orfana.live").exists() and (st.dir / f"{live.id}.live").exists()
        assert st.delete(old.id) and not list(st.dir.glob(f"{old.id}.*"))


def test_corrupt_zip_is_harmless():
    with tempfile.TemporaryDirectory() as d:
        st = SessionStore(d)
        meta = _chat(st)
        st.release(meta.id)
        (st.dir / f"{meta.id}.zip").write_bytes(b"rotto")
        assert st.load(meta.id) is None and st.transcript(meta.id) == []
        SessionStore(d)                                               # l'avvio non si rompe


def test_b_gemini25_gets_thought_signature():
    """fix56b: gemini-2.5-flash rispondeva 400 «missing a thought_signature» al secondo passo con strumenti."""
    class P:
        base_url = "https://generativelanguage.googleapis.com/v1beta/openai/"
    class S:
        provider, model = P(), "gemini-2.5-flash"
    msgs = [{"role": "user", "content": "x"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": "f", "arguments": "{}"}}]}]
    sent = llm_router.LLMRouter._prepare_for_slot(S(), msgs)
    assert sent[1]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == llm_router.DUMMY_THOUGHT_SIGNATURE
    assert "extra_content" not in msgs[1]["tool_calls"][0]


def test_b_web_results_ask_for_source():
    assert "fonte" in tools_ext.CITE_NOTE


def test_b_chitchat_label_under_quota_pressure_but_followup_wins():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "Claude"))
        fc.level = ("high", 0.84, 0.1)
        ag, _, _ = _agent(e, fc, [{"text": "ok"}])
        assert "chiacchiera" in run(ag._core_route("ciao, come va?", ""))[2]
        fc.level = ("ok", 0.1, 0.0)
        ag._last_core = ("medium", "sonnet")
        assert run(ag._core_route("riprendi", ""))[0] == "claude"   # fix50: un seguito NON è una chiacchiera


def test_b_tune_keeps_local_last_and_ignores_400():
    from vabs import selfimprove
    ev = ([{"event": "ok", "slot": "ollama/q", "ms": 9000}] * 20
          + [{"event": "ok", "slot": "gemini/g", "ms": 1500}] * 20
          + [{"event": "failure", "slot": "gemini/g", "reason": "errore BadRequestError"}] * 15
          + [{"event": "ok", "slot": "groq/x", "ms": 1000}] * 20 + [{"event": "failure", "slot": "groq/x", "reason": "429"}] * 2)
    new, _ = selfimprove.propose_order(ev, {"smart": ["gemini", "groq", "ollama"], "long": ["gemini", "groq", "ollama"]})
    assert new["smart"] == ["gemini", "groq", "ollama"], new   # 400 ignorati → gemini 100%; ollama resta ultimo


def test_c_waits_for_remote_instead_of_local_3b():
    """fix56c (collaudo C7/F4/J2): Gemini a fine quota, Groq in pausa 11-26 s → rispondeva qwen 3B locale, conti sbagliati."""
    from tests.test_fix40 import collect, offline, with_local
    from tests.test_step11 import ST
    with env() as e:
        with_local(e)
        now = time.monotonic()
        for s in e.router.slots:
            if not s.local:
                s.cooldown_until = now + 1.0          # tutti i remoti in pausa per 1 s
        ST.calls.clear()
        evs = run(collect(e.router))
        assert ST.calls and ST.calls[0] != "qwen-local", ST.calls
        assert any("migliore di quello locale" in str(ev.get("message", "")) for ev in evs)
        for s in e.router.slots:
            if not s.local:
                s.cooldown_until = time.monotonic() + 3600   # remoti fermi per ore: subito il locale, niente attesa
        ST.calls.clear()
        t0 = time.monotonic()
        run(collect(e.router))
        assert ST.calls == ["qwen-local"] and time.monotonic() - t0 < 5
        ST.calls.clear()
        with offline():
            run(collect(e.router))
        assert ST.calls == ["qwen-local"]


def test_c_haiku_reviews_short_answers_too():
    """fix56c: le risposte sotto i 40 caratteri non venivano ricontrollate («5.75» per 7×8)."""
    with env() as e:
        ag, _, _ = _agent(e, FakeCore(core.Outcome(True, "Claude")), [{"text": "ok"}])
        seen, esc = [], []

        class T:
            async def review(self, q, a, redact=None):
                seen.append(a)
                return False, "conto sbagliato"

            def punish(self, q):
                return []

        async def escalate(text, why):
            esc.append(why)
        ag.triage, ag._escalate, ag._claude_on = T(), escalate, (lambda: True)
        ag._review_q, ag.last_reply = "quanto fa 7 per 8? solo il numero", "5.75"
        run(ag._review_free("quanto fa 7 per 8? solo il numero"))
        assert seen == ["5.75"] and esc and "conto sbagliato" in esc[0]


def test_c_near_fit_remote_before_local():
    """fix56c (collaudo F4): stima appena sopra il limite di Groq → si prova Groq, non il 3B locale; troppo grande → locale."""
    import json as _json
    from tests.test_fix40 import OLLAMA
    with env() as e:
        e.free.attest("groq")
        (e.home / "providers.json").write_text(_json.dumps({"providers": [{**OLLAMA, "max_input_tokens": 10**6}]}))
        r = e.router
        r.reload()
        remote_max = max(s.provider.max_input_tokens for s in r.slots if not s.local)
        local_max = 10**6
        est = int(remote_max * 1.1)
        assert not r._pick("smart", est, set(), False).local
        for s in r.slots:
            if not s.local:
                s.too_big_at = est                       # il remoto ha risposto «troppo grande»
        assert r._pick("smart", est, set(), False).local
        assert r._pick("smart", int(remote_max * 1.4), set(), False).local if local_max >= remote_max * 1.4 else True


def test_c_short_chat_not_compressed_on_groq_budget():
    """fix56c: budget = ingresso − 4096 → 1500 token: ogni turno riassumeva tutta la chat (B10 TUI, F4)."""
    from tests.test_step2 import FakeRouter
    from vabs.context import ContextManager
    from vabs.tools import TOOL_SCHEMAS
    cm = ContextManager("regole " * 430)                      # prompt di sistema ~1000 token come quello vero
    for i in range(2):
        cm.add({"role": "user", "content": f"domanda {i}"})
        cm.add({"role": "assistant", "content": f"risposta {i}"})
    r = FakeRouter(budget=5000)
    rep = run(cm.fit(r, "fast", TOOL_SCHEMAS))
    assert r.calls == 0 and rep.summarized_messages == 0 and len(cm.messages) == 4
    for i in range(40):                                        # chat lunga: si comprime ancora
        cm.add({"role": "user", "content": "lavoro " * 80})
        cm.add({"role": "assistant", "content": "fatto " * 80})
    run(cm.fit(r, "fast", TOOL_SCHEMAS))
    assert r.calls >= 1


def test_c_arithmetic_without_models():
    """fix56c: con le quote gratuite finite il 3B locale sbagliava i conti (7×8 «5.75»): li fa V.A.B.S, zero chiamate."""
    from vabs import calc
    cases = {"quanto fa 7 per 8? solo il numero": "56", "quanto fa 17 per 23? rispondi solo col numero": "391",
             "12 diviso 5": "2,4", "2,5 + 1": "3,5", "(3+4)*2": "14", "2^10": "1024", "dimmi quanto fa 100 meno 1": "99",
             "3 x 4": "12", "-5 + 2": "-3", "2 + 2 = ?": "4", "1.000 + 1": "1001", "1.500,5 + 0,5": "1501",
             "quanto fa 1/2": "0,5", "quanto fa 3 - 4": "-1", "1.234.567 * 2": "2469134"}
    for q, want in cases.items():
        assert calc.answer(q) == want, (q, calc.answer(q))
    for q in ("10 / 0", "2**999999", "ciao", "10:30", "12/05", "1-2", "3-4", "1/2", "ho 2 + 2 mele", "2x", "alle 10:30", "scrivi una funzione che moltiplica",
              "quanti file ci sono in ~/vabs/tests? rispondi con il numero", "__import__('os')", "9" * 200):
        assert calc.answer(q) is None, q
    with env() as e:
        ag, fr, _ = _agent(e, None, [{"text": "SBAGLIATO"}])
        from tests.test_fix55 import _tools_seen
        seen = _tools_seen(fr)
        run(ag.run_turn("quanto fa 12 per 13? solo il numero"))
        assert ag.last_reply == "156" and seen == [] and ag.transcript[-1] == ("assistant", "156")


def test_archive_aborts_if_chat_changes_meanwhile():
    """Un altro processo scrive mentre si comprime: niente zip, nessuna riga persa."""
    with tempfile.TemporaryDirectory() as d:
        st = SessionStore(d)
        meta = _chat(st)
        (st.dir / f"{meta.id}.live").unlink()
        real = zipfile.ZipFile.write

        def write_and_touch(self, filename, arcname=None, *a, **k):
            real(self, filename, arcname, *a, **k)
            if str(filename).endswith(".transcript.jsonl"):
                st.transcript_add(meta.id, "user", "scritta durante lo zip")
        zipfile.ZipFile.write = write_and_touch
        try:
            assert st.archive(meta.id) is False
        finally:
            zipfile.ZipFile.write = real
        assert not (st.dir / f"{meta.id}.zip").exists() and not list(st.dir.glob("*.tmp"))
        assert st.transcript(meta.id)[-1] == ("user", "scritta durante lo zip")
        assert st.archive(meta.id) and len(st.transcript(meta.id)) == 3


def test_c_voice_reads_source_names_not_urls():
    from vabs import tts
    t = tts.clean("È la **3.15.2**. Fonte: [Python.org](https://www.python.org/downloads/). Vedi https://www.docs.python.org/3/")
    assert t == "È la 3.15.2 . Fonte: Python.org. Vedi docs.python.org", t


class _Exc(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.status_code = code


def _disc_router(behaviour, current=("gemini-a",)):
    """Router finto per selfimprove.discover: behaviour[modello] = 'ok' | 'zero' | 'quota' | 'slow' | 'wrong' | '404'."""
    import types

    class Comp:
        async def create(self, model, messages, max_tokens=0, tools=None):
            b = behaviour[model]
            if b == "zero":
                raise _Exc(429, "Quota exceeded for metric: generate_content_free_tier_requests, limit: 0, model: x")
            if b == "quota":
                raise _Exc(429, "You exceeded your current quota, please check your plan and billing details. limit: 20")
            if b == "404":
                raise _Exc(404, "This model models/x is no longer available to new users")
            if b == "slow":
                import vabs.selfimprove as si
                si.DISCOVER_SLOW_MS = -1
            if b == "thinker" and max_tokens < 1000 or b in ("endless", "empty"):   # fix271: pensa e basta, oppure un guasto del momento
                return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="", tool_calls=None),
                                                                           finish_reason="stop" if b == "empty" else "length")])
            msg = types.SimpleNamespace(content="Non so" if b == "wrong" else "42", tool_calls=None)
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])

    cli = types.SimpleNamespace(chat=types.SimpleNamespace(completions=Comp()))
    cli.with_options = lambda **k: cli
    spec = types.SimpleNamespace(name="gemini", base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                                 model_pattern="", supports_tools=True)
    slot = types.SimpleNamespace(provider=spec, client=cli)

    class R:
        slots = [slot]

        async def list_models(self):
            return {"gemini#1": ["models/" + m for m in list(current) + list(behaviour)]}

        def active_providers(self):
            return [(spec, list(current))]
    return R()


def test_e_discover_tries_new_models_and_keeps_only_good_free_ones():
    from vabs import selfimprove
    with tempfile.TemporaryDirectory() as d:
        r = _disc_router({"gemini-ok": "ok", "gemini-zero": "zero", "gemini-quota": "quota", "gemini-wrong": "wrong",
                          "gemini-old": "404", "gemini-embedding-1": "ok"})
        lines = run(selfimprove.discover(r, None, Path(d)))
        txt = "\n".join(lines)
        assert "✓ gemini-ok" in txt and "Impostazioni → Modelli" in txt, txt
        assert "gemini-zero (quota gratuita 0" in txt and "gemini-quota (gratuito ma quota finita" in txt
        assert "gemini-wrong (risposta sbagliata" in txt and "gemini-old (errore 404)" in txt
        assert "embedding" not in txt                                   # modelli inutilizzabili per la chat: mai provati
        cache = json.loads((Path(d) / selfimprove.DISCOVER_FILE).read_text())
        assert cache["found"] == {"gemini": ["gemini-ok"]} and not selfimprove.discover_due(Path(d))
        lines = run(selfimprove.discover(r, None, Path(d)))           # «non gratuito»/404 non si riprovano per 7 giorni
        assert "gemini-zero" not in "\n".join(lines) and "gemini-old" not in "\n".join(lines)


def test_e_chi_ragiona_molto_non_e_scarso():
    """fix271: con 200 token di tetto chi ragiona li finiva prima di rispondere e veniva scartato con «risposta sbagliata ('')»."""
    from vabs import selfimprove
    with tempfile.TemporaryDirectory() as d:
        r = _disc_router({"gemini-pensa": "thinker", "gemini-infinito": "endless", "gemini-muto": "empty"})
        txt = "\n".join(run(selfimprove.discover(r, None, Path(d))))
        assert "✓ gemini-pensa" in txt and "gemini: non lo so, li lascio dove sono" in txt and "): gemini-infinito" in txt and "gemini-muto (risposta vuota)" in txt, txt   # fix293: chi non finisce neanche con più spazio non è «scartato»
        txt = "\n".join(run(selfimprove.discover(r, None, Path(d))))
        assert "gemini-muto" in txt and "gemini-infinito" not in txt, txt   # il guasto del momento si riprova al prossimo giro, chi non finisce mai fra una settimana
        txt = "\n".join(run(selfimprove.discover(r, None, Path(d))))
        assert "gemini-muto" not in txt, txt   # muto due giri di fila non è un guasto: anche lui fra una settimana, non un tentativo al giorno per sempre


def test_e_quota_429_is_not_a_broken_model():
    from vabs.selfimprove import ModelCheck
    c = ModelCheck("gemini", "gemini-2.5-flash", True, False, "429 rate limit (34166s) — Error code: 429")
    assert c.limited and not c.broken
    assert ModelCheck("gemini", "x", True, False, "modello non disponibile — 404").broken


def test_e_chiave_explains_how_to_activate_each_key():
    import os
    from tests.test_fix52 import _Router, _TB
    from vabs.commands import KEY_HOWTO, Commands
    with env() as e:
        envp = e.root / ".env"
        envp.write_text("")
        for k in ("OPENROUTER_API_KEY", "NVIDIA_API_KEY"):
            os.environ.pop(k, None)
        tb = _TB("")
        cmds = Commands(type("A", (), {})(), _Router(envp, True), tb, e.free, SessionStore(e.data), e.data, e.work)
        out = run(cmds.run("/chiave", "")).text
        assert "1. apri https://openrouter.ai" in out and "1. apri https://build.nvidia.com" in out and "github" in out
        for name in ("gemini", "groq", "openrouter", "nvidia"):
            assert len(KEY_HOWTO[name]) >= 3 and f"/chiave {name}" in KEY_HOWTO[name][-1]
            assert f"Come attivare la chiave gratuita di {name}" in run(cmds.run("/chiave", f"{name} come")).text
        assert envp.read_text() == "" and tb.asked == []                # «come» non chiede né salva niente


def _stress_worker(d, w, sids, n):
    import random
    st = SessionStore(d)
    random.seed(w)
    for i in range(n):
        sid = random.choice(sids)
        st.transcript_add(sid, "user", f"w{w}-{i}")
        r = random.random()
        if r < 0.3:
            st.archive(sid)
        elif r < 0.4:
            st.compact(idle=0)
        elif r < 0.5:
            st.load(sid)


@salta_su_windows("fork")
def test_e_many_processes_same_chats_lose_nothing():
    """fix56e: 6 processi sulla stessa chat perdevano 438 righe su 1800 senza lucchetto."""
    import multiprocessing as mp
    with tempfile.TemporaryDirectory() as d:
        st = SessionStore(d)
        sids = []
        for _ in range(3):
            m = st.new("/tmp")
            st.save(m, [{"role": "user", "content": "x"}])
            sids.append(m.id)
        ps = [mp.get_context("fork").Process(target=_stress_worker, args=(d, w, sids, 80)) for w in range(4)]
        [p.start() for p in ps]
        [p.join(90) for p in ps]
        got = {t for sid in sids for _, t in st.transcript(sid)}
        want = {f"w{w}-{i}" for w in range(4) for i in range(80)}
        assert want <= got, len(want - got)
        assert all(st.load(x) is not None for x in sids) and posix_mode((st.dir / ".lock"), 0o600) == 0o600


def test_e_refresh_from_catalog_replaces_vanished_free_models():
    import types
    from vabs import selfimprove
    spec = types.SimpleNamespace(name="openrouter", model_pattern=r":free$")
    saved = []

    class R:
        providers = {"openrouter": spec}

        async def list_models(self):
            return {"openrouter#1": ["liquid/lfm-3-1.7b:free", "google/gemma-4-31b-it:free", "x/paid-model",
                                     "nvidia/nemotron-3-ultra-550b-a55b:free", "nvidia/nemotron-3.5-lightning:free",
                                     "openai/gpt-oss-120b:free"]}

        def active_providers(self):
            return [(spec, ["qwen/qwen3-coder:free", "openai/gpt-oss-120b:free"])]

    async def fake_apply(router, free, prov, models):
        saved.append(models)
        return ["salvati"]
    orig = selfimprove.apply_models
    selfimprove.apply_models = fake_apply
    try:
        out = run(selfimprove.refresh_from_catalog(R(), None, "openrouter"))
    finally:
        selfimprove.apply_models = orig
    assert saved == [["openai/gpt-oss-120b:free", "nvidia/nemotron-3-ultra-550b-a55b:free", "google/gemma-4-31b-it:free"]], saved
    assert "qwen/qwen3-coder:free" in out[0] and "x/paid-model" not in str(saved)


def test_f_nvidia_builtin_and_gemini_preview():
    import types
    from vabs import diagnostics, providers, selfimprove
    from vabs.commands import KEY_HOWTO, KEY_PAGES
    sp = providers.BUILTIN["nvidia"]
    assert sp.base_url == "https://integrate.api.nvidia.com/v1" and sp.key_env == "NVIDIA_API_KEY" and sp.needs_attestation
    assert all(t[-1] == "nvidia" for t in providers.BUILTIN_ORDER.values())          # ultimo ripiego
    assert "nvapi-" in " ".join(KEY_HOWTO["nvidia"]) and "/chiave nvidia" in KEY_HOWTO["nvidia"][-1] and "nvidia" in KEY_PAGES
    for junk in ("nvidia/nemotron-3.5-content-safety", "nvidia/llama-3.1-nemoguard-8b-topic-control", "nvidia/nvclip",
                 "nvidia/nemotron-3.5-embed-8b", "fastino/gliner2-pii", "nvidia/ai-synthetic-video-detector"):
        assert selfimprove._UNUSABLE.search(junk), junk
    assert not selfimprove._UNUSABLE.search("nvidia/nemotron-3-ultra-550b-a55b")
    cfg = json.loads((Path(__file__).resolve().parents[1] / "providers.json").read_text())
    assert "gemini-3.5-flash-lite" in next(e for e in cfg["providers"] if e["name"] == "gemini")["models"]

    class Comp:
        async def create(self, **k):
            raise _Exc(429, "Error code: 429 - You exceeded your current quota")
    slot = types.SimpleNamespace(key_tag="gemini#1", dead=False, label="gemini/x", model="x",
                                 client=types.SimpleNamespace(chat=types.SimpleNamespace(completions=Comp())))
    router = types.SimpleNamespace(slots=[slot], san=None)
    [c] = run(diagnostics.check_live(router, None))
    assert c.level == diagnostics.WARN and "aspetta" in c.fix, c                      # quota finita ≠ errore


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    print(f"test_fix56: {ok}/{len(tests)} OK")
    sys.exit(0 if ok == len(tests) else 1)
