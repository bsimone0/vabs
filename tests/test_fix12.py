"""
Test delle correzioni dopo il test sul campo del 2026-12-01 (Gemini 3 senza thought_signature, 413 a ripetizione,
edit_file con numeri di riga). Esecuzione:   python -m tests.test_fix12      (niente rete: ci sono gli stub)
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_step11 import ST, env, run, yes, FakeRouter  # noqa: E402  (installa gli stub di openai/httpx)

from vabs import llm_router  # noqa: E402
from vabs.agent import Agent, UI  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.context import _msg_tokens  # noqa: E402
from vabs.llm_router import DUMMY_THOUGHT_SIGNATURE, LLMRouter  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402
from tests import come_linux   # noqa: E402

SIG = "SIGNATURE_" + "A" * 500


def _slot(router, provider, model_prefix):
    return next(s for s in router.slots if s.provider.name == provider and s.model.startswith(model_prefix))


def _router_with_gemini():
    import os
    os.environ["GEMINI_API_KEY"] = "AIza" + "B" * 35
    return LLMRouter(sanitizer=None, env_path=Path(tempfile.mkdtemp()) / ".env", log_path=Path(tempfile.mkdtemp()) / "ev.jsonl",
                     home=Path(tempfile.mkdtemp()))


def _msgs_with_call(sig=None):
    call = {"id": "c1", "type": "function", "function": {"name": "list_dir", "arguments": "{}"}}
    if sig:
        call["extra_content"] = {"google": {"thought_signature": sig}}
    return [{"role": "user", "content": "ciao"}, {"role": "assistant", "content": None, "tool_calls": [call]},
            {"role": "tool", "tool_call_id": "c1", "content": "ok"}]


def test_gemini3_gets_real_or_dummy_signature_others_get_none():
    with env():
        r = _router_with_gemini()
        g3, g25, groq = _slot(r, "gemini", "gemini-3"), _slot(r, "gemini", "gemini-3.5-flash-lite"), _slot(r, "groq", "openai/gpt-oss-120b") if any(s.provider.name == "groq" for s in r.slots) else None
        sent = r._prepare_for_slot(g3, _msgs_with_call(SIG))
        assert sent[1]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == SIG
        sent = r._prepare_for_slot(g3, _msgs_with_call())            # chiamata nata da un altro modello: firma fittizia
        assert sent[1]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == DUMMY_THOUGHT_SIGNATURE
        sent = r._prepare_for_slot(g25, _msgs_with_call())           # fix56b: ogni modello Gemini vuole la firma (400 reale)
        assert sent[1]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == DUMMY_THOUGHT_SIGNATURE
        for s in (groq,):                                               # gli altri slot non devono vedere 'extra_content'
            if s is not None:
                assert "extra_content" not in r._prepare_for_slot(s, _msgs_with_call(SIG))[1]["tool_calls"][0]
        orig = _msgs_with_call(SIG)
        r._prepare_for_slot(g25, orig)
        assert "extra_content" in orig[1]["tool_calls"][0], "la cronologia originale non va mutata"


def test_signature_captured_from_stream_and_kept_in_history():
    r = _router_with_gemini()
    slot = _slot(r, "gemini", "gemini-3")

    def tc(**kw):
        return types.SimpleNamespace(index=0, id=kw.get("id"), function=types.SimpleNamespace(name=kw.get("name"), arguments=kw.get("args")),
                                     extra_content=kw.get("extra"))

    chunks = [tc(id="call_1", name="list_dir", args=""), tc(args='{"path": "."}', extra={"google": {"thought_signature": SIG}})]

    class Stream:
        def __aiter__(self):
            async def gen():
                for t in chunks:
                    yield types.SimpleNamespace(usage=None, choices=[types.SimpleNamespace(delta=types.SimpleNamespace(
                        content=None, tool_calls=[t], reasoning_content=None, reasoning=None))])
            return gen()

    seen = {}

    async def create(**kw):
        seen.update(kw)
        return Stream()
    slot.client.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=create))

    async def go():
        return [ev async for ev in r._run_slot(slot, [{"role": "user", "content": "x"}], None, 0.2, 100)]
    evs = run(go())
    calls = next(ev["calls"] for ev in evs if ev["type"] == "tool_calls")
    assert calls[0]["extra_content"] == {"google": {"thought_signature": SIG}}
    msg = LLMRouter.assistant_message("", calls)
    assert msg["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == SIG
    json.dumps(msg)                                                      # serializzabile (sessioni salvate in JSON)
    assert _msg_tokens(msg) < 100 and llm_router.estimate_tokens([msg]) < 100, "la firma non deve gonfiare le stime di token"


def test_413_slot_is_not_retried_with_same_size_and_router_gives_up_fast():
    with env() as e:
        e.free.attest("groq")
        e.free.refresh()
        for m in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"):
            ST.script[m] = ST.openai.BadRequestError("Request too large for model on tokens per minute (TPM)", 413)
        big = [{"role": "user", "content": "x" * 30000}]

        async def go():
            return [ev async for ev in e.router.stream(big, None)]
        try:
            run(go())
            raise AssertionError("doveva fallire")
        except llm_router.AllProvidersFailed:
            pass
        n_first = len(ST.calls)
        assert n_first == 3, ST.calls                                    # una sola volta per slot, niente giri di attesa inutili
        try:
            run(go())
        except llm_router.AllProvidersFailed:
            pass
        assert len(ST.calls) == n_first, "slot già noti come troppo piccoli non vanno richiamati con la stessa richiesta"
        small = [{"role": "user", "content": "ciao"}]
        for s in e.router.slots:
            s.cooldown_until = 0.0
        ST.script.clear()
        assert any(ev["type"] == "text" for ev in run(_collect(e.router, small))), "con un contesto piccolo gli slot tornano utili"


async def _collect(router, msgs):
    return [ev async for ev in router.stream(msgs, None)]


def test_agent_compresses_and_retries_once_when_only_small_slots_remain():
    class R(FakeRouter):
        def __init__(self):
            super().__init__([])
            self.n = 0

        async def stream(self, messages, tools=None, task="smart"):
            self.n += 1
            if self.n == 1:
                raise type("AllProvidersFailed", (RuntimeError,), {})("tutti falliti")
            yield {"type": "text", "delta": "fatto"}

    with env() as e:
        e.free.attest("groq")
        e.free.refresh()
        fr = R()
        ui = types.SimpleNamespace(**{k: (lambda *a, **k: None) for k in ("text", "thinking", "provider", "status", "fallback", "reset",
                                                                            "tool_start", "tool_end", "turn_end")})
        notices = []
        ui.notice = notices.append
        tb = ToolBox(e.work, AgentIgnore(e.work), yes, router=None, free=e.free, data=e.data)
        ag = Agent(fr, tb, ui, e.work, free=e.free, pivot_log=e.root / "piv.jsonl")
        run(ag.run_turn("ciao"))
        assert fr.n == 2 and ag.last_reply == "fatto" and any("comprimo" in n for n in notices), (fr.n, notices)
        # un secondo errore nello stesso turno NON viene ritentato all'infinito
        fr2 = R()
        fr2.n = -5
        fr2.stream = lambda *a, **k: (_ for _ in ()).throw(type("AllProvidersFailed", (RuntimeError,), {})("x"))
        ag2 = Agent(fr2, tb, ui, e.work, free=e.free, pivot_log=e.root / "piv2.jsonl")
        try:
            run(ag2.run_turn("ciao"))
            raise AssertionError("doveva rilanciare")
        except RuntimeError:
            pass


def test_edit_file_accepts_read_file_line_number_prefixes():
    with env() as e:
        (e.work / "R.md").write_text("riga uno\nCose da non rifare: `audioop` e PyAV.\n", encoding="utf-8")
        box = ToolBox(e.work, AgentIgnore(e.work), yes)
        r = run(box.execute("read_file", {"path": "R.md"}))
        assert "2\tCose da non rifare" in r.text
        old = "2\tCose da non rifare: `audioop` e PyAV."                  # copiato COI numeri di riga, come fanno i modelli
        new = "2\tCose da non rifare: `audioop` e PyAV.\n- nuovo punto finale"
        r = run(box.execute("edit_file", {"path": "R.md", "old_str": old, "new_str": new}))
        assert r.ok, r.text
        assert (e.work / "R.md").read_text(encoding="utf-8") == "riga uno\nCose da non rifare: `audioop` e PyAV.\n- nuovo punto finale\n"


def test_edit_file_error_names_the_closest_line():
    with env() as e:
        (e.work / "R.md").write_text("alfa\nCose da non rifare: niente audioop, niente PyAV.\n", encoding="utf-8")
        box = ToolBox(e.work, AgentIgnore(e.work), yes)
        r = run(box.execute("edit_file", {"path": "R.md", "old_str": "Cose da non rifare: niente audioop, niente PyAv!", "new_str": "x"}))
        assert not r.ok and "più simile è la 2" in r.text, r.text
        assert (e.work / "R.md").read_text(encoding="utf-8").startswith("alfa\nCose da non rifare")


def test_orchestrator_classifies_difficulty():
    from vabs.orchestrator import classify
    for t in ("ciao", "come stai?", "chi sei?", "grazie mille"):
        assert classify(t, 1200)[0] == "fast", t
    for t in ("cambia il tuo nome", "apri main.py", "correggi il bug in `tui.py`", "implementa un comando /foo", "x" * 500, "a\nb\nc\nd\ne"):
        assert classify(t, 1200)[0] == "smart", t
    assert classify("ciao", 20000)[0] == "long"          # cronologia grande
    assert classify("ciao", 5000)[0] == "smart"          # troppo contesto per i modelli leggeri


def test_agent_auto_task_escalates_when_tools_are_needed_and_manual_overrides():
    seen = []

    class R(FakeRouter):
        async def stream(self, messages, tools=None, task="smart"):
            seen.append(task)
            async for ev in FakeRouter.stream(self, messages, tools, task):
                yield ev

    with env() as e:
        e.free.attest("groq")
        e.free.refresh()
        tb = ToolBox(e.work, AgentIgnore(e.work), yes, router=None, free=e.free, data=e.data)
        call = {"id": "c1", "name": "list_dir", "arguments": {"path": "."}, "raw_arguments": "{}"}
        ag = Agent(R([{"text": "Ciao!"}]), tb, UI(), e.work, free=e.free, pivot_log=e.root / "p.jsonl")
        run(ag.run_turn("ciao"))
        assert seen == ["fast"] and ag.task_label == "auto→fast", (seen, ag.task_label)
        seen.clear()
        ag2 = Agent(R([{"calls": [call]}, {"text": "fatto"}]), tb, UI(), e.work, free=e.free, pivot_log=e.root / "p2.jsonl")
        run(ag2.run_turn("ciao"))                              # parte fast, il modello chiede uno strumento -> smart
        assert seen == ["fast", "smart"], seen
        seen.clear()
        ag3 = Agent(R([{"text": "ok"}]), tb, UI(), e.work, free=e.free, pivot_log=e.root / "p3.jsonl")
        ag3.set_task("long")
        run(ag3.run_turn("ciao"))                              # forzato a mano: l'orchestratore non interviene
        assert seen == ["long"] and ag3.task_label == "long"
        ag3.set_task("auto")
        assert ag3.auto and ag3.task_label.startswith("auto")


def test_orchestrator_learns_words_from_misclassified_turns_and_persists():
    from vabs.orchestrator import Learner, classify
    d = Path(tempfile.mkdtemp()) / "o.json"
    lr = Learner(d)
    assert classify("mostrami il changelog", 1000, lr.active())[0] == "fast"       # parola sconosciuta: sembra chiacchiera
    assert lr.learn("mostrami il changelog") == []                                # un solo voto non basta
    assert lr.learn("mostrami il changelog") != []                                # il secondo la attiva
    assert classify("mostrami il changelog", 1000, lr.active())[0] == "smart"
    assert Learner(d).active() == lr.active(), "deve sopravvivere al riavvio"
    assert "ciao" not in Learner.words("ciao, come stai? grazie") and not Learner.words("ciao")
    d.write_text('{"counts": {}, "forgotten": ["changelog"]}')   # dimenticata (vecchio /orch forget)
    lr2 = Learner(d)
    lr2.learn("changelog changelog")
    assert "changelog" not in Learner(d).active(), "una parola dimenticata non viene reimparata"


def test_agent_learns_when_fast_turn_needed_tools():
    with env() as e:
        e.free.attest("groq")
        e.free.refresh()
        tb = ToolBox(e.work, AgentIgnore(e.work), yes, router=None, free=e.free, data=e.data)
        call = {"id": "c1", "name": "list_dir", "arguments": {"path": "."}, "raw_arguments": "{}"}
        notices = []
        ui = UI()
        ui.notice = notices.append
        ag = Agent(FakeRouter([{"calls": [call]}, {"text": "a"}, {"calls": [call]}, {"text": "b"}]), tb, ui, e.work, free=e.free, pivot_log=e.root / "p.jsonl")
        run(ag.run_turn("mostrami il changelog"))
        assert "changelog" not in ag.learner.active()
        run(ag.run_turn("mostrami il changelog"))
        assert "changelog" in ag.learner.active() and any("imparato: changelog" in n for n in notices), notices


def test_quota_report_restores_cooldowns_and_resets():
    import time as _t
    from vabs.commands import Commands
    with env() as e:
        now = _t.strftime("%Y-%m-%dT%H:%M:%S")
        old = _t.strftime("%Y-%m-%dT%H:%M:%S", _t.localtime(_t.time() - 7200))
        lines = [
            {"ts": now, "event": "ok", "slot": "groq/openai/gpt-oss-120b", "ms": 10, "tokens": 1500, "src": "api"},
            {"ts": now, "event": "ok", "slot": "groq/openai/gpt-oss-120b", "ms": 10, "tokens": 2500, "src": "stima"},
            {"ts": now, "event": "failure", "slot": "groq/openai/gpt-oss-20b", "reason": "429 rate limit (3600s)", "detail": "x"},
            {"ts": old, "event": "failure", "slot": "groq/qwen/qwen3.8-27b", "reason": "429 rate limit (60s)", "detail": "x"},
        ]
        log = e.home / "logs" / "ev.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("\n".join(json.dumps(l) for l in lines) + "\n", encoding="utf-8")
        r2 = LLMRouter(sanitizer=e.san, env_path=e.home / ".env", log_path=log, home=e.home, guard=None)   # "riavvio"
        st = {s.label: s for s in r2.slots}
        assert st["groq/openai/gpt-oss-20b"].cooldown_until > 0, "il 429 da 1 ora va ripristinato dopo il riavvio"
        assert st["groq/qwen/qwen3.8-27b"].cooldown_until == 0, "un cooldown già scaduto no"
        txt = "\n".join(r2.quota_text())
        assert "ricarica tra 59m" in txt or "ricarica tra 1h" in txt, txt
        assert "2 ric · ~4.0k tk" in txt and "pronto" in txt, txt
        class A:  # agente minimo per Commands
            learner = types.SimpleNamespace(path=1)
        cm = Commands(A(), r2, None, e.free, None, e.data, e.work)
        assert "ricarica" in run(cm.run("/quota", "")).text
        assert "1 slot" in run(cm.run("/quota", "riprova")).text and st["groq/openai/gpt-oss-20b"].cooldown_until == 0


def test_orch_command_removed_learner_persisted():
    from vabs.commands import Commands
    from vabs.orchestrator import Learner
    with env() as e:
        ag = types.SimpleNamespace(learner=Learner(None), auto=True, turn_task="fast", task="smart")
        cm = Commands(ag, e.router, None, e.free, None, e.data, e.work)
        assert ag.learner.path == e.data / "orchestrator.json"
        assert run(cm.run("/orch", "")) is None   # fix34: comando tolto, l'orchestratore resta automatico


@come_linux
def test_autostart_writes_desktop_file_and_launcher_and_removes_them():
    import os
    from unittest import mock
    from vabs import autostart
    tmp = Path(tempfile.mkdtemp())
    with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(tmp / "cfg")}):
        work, data, home = tmp / "mia cartella", tmp / "data", tmp / "jarvis-agent"
        work.mkdir()
        with mock.patch.object(autostart.shutil, "which", lambda n: "/usr/bin/" + n if n == "xfce4-terminal" else None):
            out = autostart.enable(home, work, data)
        assert out[0].startswith("✓"), out
        d = autostart.desktop_file().read_text(encoding="utf-8")
        assert "Exec=xfce4-terminal -e " in d and str(data / "autostart.sh") in d and "X-GNOME-Autostart-Delay=" in d
        sh = (data / "autostart.sh").read_text(encoding="utf-8")
        assert "cd '" + str(work) + "'" in sh and "/vabs.sh --tui\n" in sh and os.access(data / "autostart.sh", os.X_OK)
        assert autostart.status(data)[0].endswith("ACCESO")
        assert autostart.disable(data)[0].startswith("✓") and not autostart.desktop_file().exists()
        assert autostart.status(data)[0].startswith("autostart: spento")
        with mock.patch.object(autostart.shutil, "which", lambda n: None):
            assert autostart.enable(home, work, data)[0].startswith("✗ nessun terminale")
        assert autostart.cli(["boh"], home, work, data) == 2


def test_schedule_job_refuses_to_launch_vabs_and_reports_real_unit_names():
    with env() as e:
        box = ToolBox(e.work, AgentIgnore(e.work), yes, router=None, free=e.free, data=e.data)
        r = run(box.execute("schedule_job", {"name": "vabs-startup", "schedule": "boot", "prompt": "avvia da terminale ./vabs.sh"}))
        assert not r.ok and "--autostart on" in r.text, r.text
        assert not scheduler_jobs(e.data), "non deve aver creato nessun lavoro"


def scheduler_jobs(data):
    from vabs import scheduler
    return scheduler.JobStore(data).all()


def test_only_one_key_per_provider():
    import os
    with env() as e:
        old = os.environ.get("GEMINI_API_KEY")
        os.environ["GEMINI_API_KEY"] = "AIza" + "C" * 35 + ",AIza" + "D" * 35
        os.environ["GEMINI_API_KEYS"] = "AIza" + "E" * 35
        try:
            r = LLMRouter(sanitizer=e.san, env_path=e.home / ".env", log_path=e.home / "ev.jsonl", home=e.home, guard=None)
            tags = {s.key_tag for s in r.slots if s.provider.name == "gemini"}
            assert tags == {"gemini#1"}, tags                     # niente rotazione tra più chiavi
        finally:
            os.environ.pop("GEMINI_API_KEYS", None)
            if old is None:
                os.environ.pop("GEMINI_API_KEY", None)
            else:
                os.environ["GEMINI_API_KEY"] = old


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f) and f.__module__ == __name__]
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
