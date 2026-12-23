"""fix238: ai modelli piccoli (<12000 token) strumenti ridotti + altri_strumenti, senza perdere funzioni; Ollama a 8192."""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
from dataclasses import replace
from pathlib import Path

from tests import stubs

state = stubs.install()

from vabs import lean_tools, local_models  # noqa: E402
from vabs.llm_router import LLMRouter  # noqa: E402
from vabs.tools import GUEST_TOOLS, TOOL_SCHEMAS  # noqa: E402

run = asyncio.run


def _names(tools):
    return [t["function"]["name"] for t in tools]


def _tok(tools):
    return len(json.dumps(tools, ensure_ascii=False)) // 3


def test_compact_keeps_every_function():
    lean = lean_tools.compact(TOOL_SCHEMAS, None)
    altri = next(t for t in lean if t["function"]["name"] == lean_tools.ALTRI)
    listed = altri["function"]["description"]
    for name in _names(TOOL_SCHEMAS):
        assert name in _names(lean) or f"{name} (" in listed, name
    assert len(lean) <= 14
    assert _tok(lean) <= 1200, _tok(lean)


def test_compact_keeps_arguments():
    full = {t["function"]["name"]: t["function"]["parameters"] for t in TOOL_SCHEMAS}
    for t in lean_tools.compact(TOOL_SCHEMAS, None):
        f = t["function"]
        if f["name"] == lean_tools.ALTRI:
            continue
        assert set(f["parameters"]["properties"]) == set(full[f["name"]]["properties"])
        assert f["parameters"]["required"] == full[f["name"]]["required"]


def test_claude_tool_stays_direct_and_unknown_pass_through():
    from vabs.escalate import TOOL_SCHEMA as CLAUDE_SCHEMA
    lean = lean_tools.compact(TOOL_SCHEMAS + [CLAUDE_SCHEMA], None)
    assert CLAUDE_SCHEMA["function"]["name"] in _names(lean), _names(lean)
    mine = {"type": "function", "function": {"name": "mio", "description": "x" * 200, "parameters": {"type": "object", "properties": {}}}}
    assert lean_tools.compact([mine], None) is None
    assert mine in lean_tools.compact(TOOL_SCHEMAS + [mine], None)


def test_keywords_preload_the_tool():
    """Prova vera su qwen3: senza questo non chiedeva lo strumento (ripiegava su search_notes, find_files…)."""
    cases = {"guarda l'immagine docs/x.png e dimmi cosa mostra": "view_image", "mandami il file README.md sul telefono": "offer_file",
             "cosa è cambiato nei file rispetto all'ultimo commit?": "check_changes", "chiama il numero 3331234567": "phone_action",
             "guarda il video docs/demo.mp4 e riassumilo": "analyze_video", "ogni giorno alle 9 controlla git": "schedule_job",
             "clicca sul pulsante OK sullo schermo": "screen_control", "esporta il report sulla Scrivania": "export_file",
             "analizza il binario prova.exe": "analyze_binary", "quali provider ho?": "list_providers"}
    for text, tool in cases.items():
        msgs = [{"role": "user", "content": text}, {"role": "user", "content": "NOTA DI SISTEMA: continua"}]
        assert tool in _names(lean_tools.compact(TOOL_SCHEMAS, lean_tools.extra_from(msgs))), (text, tool)
    plain = lean_tools.compact(TOOL_SCHEMAS, lean_tools.extra_from([{"role": "user", "content": "correggi il bug in app.py"}]))
    assert _names(plain) == _names(lean_tools.compact(TOOL_SCHEMAS, None))


def test_follow_up_and_continue_keep_the_preload():
    from vabs.agent import CONTINUE_NOTE
    first = {"role": "user", "content": "mandami il file README.md sul telefono"}
    for later in ("sì, fallo", "riprova", "quello nella cartella docs", CONTINUE_NOTE):
        msgs = [first, {"role": "assistant", "content": "quale?"}, {"role": "user", "content": later}]
        assert "offer_file" in lean_tools.extra_from(msgs), later
    msgs = [first, {"role": "user", "content": "adesso correggi il bug che c'è nella funzione di lettura del file app.py"}]
    assert "offer_file" not in lean_tools.extra_from(msgs)


def test_every_tool_is_classified():
    """Uno strumento nuovo va messo in ESSENTIAL o in HINTS: altrimenti questo test fallisce."""
    missing = [n for n in _names(TOOL_SCHEMAS) if n not in lean_tools.ESSENTIAL and n not in lean_tools.HINTS]
    assert not missing, missing


def test_loading_only_from_filtered_list():
    guest = [t for t in TOOL_SCHEMAS if t["function"]["name"] in GUEST_TOOLS]
    assert lean_tools.compact(guest, None) is None and lean_tools.compact(None, None) is None
    name, msg = lean_tools.load(guest, "screen_control")
    assert name is None and "screen_control" not in msg.split(":", 1)[-1]
    name, _ = lean_tools.load(TOOL_SCHEMAS, "schedule_job")
    assert name == "schedule_job" and "schedule_job" in _names(lean_tools.compact(TOOL_SCHEMAS, name))
    assert lean_tools.load(TOOL_SCHEMAS, "non_esiste")[0] is None


def _router(tmp: Path):
    """Uno slot piccolo PRIMO in ordine e uno grande dopo: lo stub registra gli strumenti mandati."""
    os.environ["OPENROUTER_API_KEY"] = "sk-or-" + "k" * 40
    r = LLMRouter(env_path=tmp / ".env", log_path=tmp / "r.jsonl", home=tmp)
    base = next(s for s in r.slots if s.provider.name == "openrouter")
    r.slots = [replace(base, provider=replace(base.provider, name=n, max_input_tokens=size, shared_quota=False), model=m, key_tag=n, too_big_at=0)
               for n, m, size in (("piccolo", "s", 5000), ("grande", "b", 100_000))]
    r._by_provider = {s.provider.name: [s] for s in r.slots}
    r.providers = {s.provider.name: s.provider for s in r.slots}
    r.task_order = {t: ["piccolo", "grande"] for t in ("fast", "smart", "long")}
    return r


def _capture():
    seen: list[tuple[str, list[str]]] = []
    from openai import AsyncOpenAI
    completions = type(AsyncOpenAI().chat.completions)
    orig = completions.create

    async def create(self, **kw):
        seen.append((kw["model"], _names(kw.get("tools") or [])))
        return await orig(self, **kw)

    completions.create = create
    return seen, lambda: setattr(completions, "create", orig)


def test_router_chooses_tools_per_slot():
    from vabs import netcheck
    netcheck.online = lambda *a, **k: True
    msgs = [{"role": "user", "content": "ciao"}]
    lean = lean_tools.compact(TOOL_SCHEMAS, None)
    seen, undo = _capture()
    try:
        with tempfile.TemporaryDirectory() as d:
            r = _router(Path(d))
            state.script = {}
            run(r.chat(msgs, TOOL_SCHEMAS))
            assert seen == [("b", _names(TOOL_SCHEMAS))], seen      # il grande vince, con tutto
            seen.clear()
            state.script = {"b": state.openai.RateLimitError("429", 429)}
            run(r.chat(msgs, TOOL_SCHEMAS))
            assert seen[-1] == ("s", _names(lean)), seen             # grande fuori → piccolo, ridotti
            assert not next(s for s in r.slots if s.model == "s").too_big_at
            seen.clear()                                             # strumento caricato: arriva al piccolo
            r.reset_cooldowns()
            call = {"id": "c", "type": "function", "function": {"name": lean_tools.ALTRI, "arguments": '{"nome": "schedule_job"}'}}
            run(r.chat(msgs + [{"role": "assistant", "content": None, "tool_calls": [call]},
                               {"role": "tool", "tool_call_id": "c", "content": "ok"}], TOOL_SCHEMAS))
            assert seen[-1][0] == "s" and "schedule_job" in seen[-1][1], seen
    finally:
        undo()


def test_too_big_uses_compact_estimate():
    from vabs import netcheck
    netcheck.online = lambda *a, **k: True
    lean = lean_tools.compact(TOOL_SCHEMAS, None)
    with tempfile.TemporaryDirectory() as d:
        r = _router(Path(d))
        state.script = {"b": state.openai.RateLimitError("429", 429),
                        "s": state.openai.BadRequestError("maximum context length exceeded", 400)}
        try:
            run(r.chat([{"role": "user", "content": "ciao"}], TOOL_SCHEMAS))
        except Exception:  # noqa: BLE001
            pass
        small = next(s for s in r.slots if s.model == "s")
        assert 0 < small.too_big_at < _tok(lean) + 200, small.too_big_at
        state.script = {}


def test_fit_uses_compact_weight_on_small_budget():
    from tests.test_step2 import FakeRouter
    from vabs.context import ContextManager
    cm = ContextManager("regole " * 700)
    for i in range(3):
        cm.add({"role": "user", "content": "domanda " * 60})
        cm.add({"role": "assistant", "content": "risposta " * 60})
    r = FakeRouter(budget=6000)
    rep = run(cm.fit(r, "smart", TOOL_SCHEMAS))
    assert r.calls == 0 and rep.summarized_messages == 0 and len(cm.messages) == 6


def test_agent_loads_tool_and_calls_it():
    """Il modello piccolo chiama altri_strumenti, poi lo strumento: compare nella richiesta successiva ed è eseguito."""
    from tests.test_fix12 import Agent, AgentIgnore, FakeRouter, ToolBox, UI, env, yes
    seen: list[list[str]] = []

    class R(FakeRouter):
        async def stream(self, messages, tools=None, task="smart"):
            seen.append(_names(lean_tools.compact(tools, lean_tools.extra_from(messages)) or []))
            async for ev in FakeRouter.stream(self, messages, tools, task):
                yield ev

    def call(i, name, args):
        return {"calls": [{"id": i, "name": name, "arguments": args, "raw_arguments": json.dumps(args)}]}

    with env() as e:
        e.free.attest("groq")
        e.free.refresh()
        tb = ToolBox(e.work, AgentIgnore(e.work), yes, router=None, free=e.free, data=e.data)
        script = [call("c1", lean_tools.ALTRI, {"nome": "check_changes"}), call("c2", "check_changes", {"path": "."}), {"text": "fatto"}]
        ag = Agent(R(script), tb, UI(), e.work, free=e.free, pivot_log=e.root / "p.jsonl")
        run(ag.run_turn("controlla lo stato del progetto e scrivi un riepilogo ordinato"))
        assert "check_changes" not in seen[0] and "check_changes" in seen[1], seen
        replies = {m["tool_call_id"]: m["content"] for m in ag.ctx.messages if m["role"] == "tool"}
        assert set(replies) == {"c1", "c2"} and "sconosciuto" not in replies["c2"] and ag.last_reply == "fatto", replies


def test_small_slot_keeps_history_with_full_system_prompt():
    """Memoria e regole lunghe: allo slot da 6000 il prompt si accorcia e la chat breve non viene riassunta."""
    from tests.test_fix12 import Agent, AgentIgnore, FakeRouter, ToolBox, UI, env, yes
    from tests.test_step2 import FakeRouter as Budget
    with env() as e:
        (e.work / "VABS.md").write_text("nota di progetto\n" * 800, encoding="utf-8")
        (e.work / "CLAUDE.md").write_text("regola del progetto\n" * 800, encoding="utf-8")
        r = FakeRouter([])
        r.context_budget = lambda task="smart": 6000
        tb = ToolBox(e.work, AgentIgnore(e.work), yes, router=None, free=e.free, data=e.data)
        ag = Agent(r, tb, UI(), e.work, free=e.free, pivot_log=e.root / "p.jsonl")
        system = ag._system_text()
        assert len(system) // 3 <= 2900, len(system) // 3
        ag.ctx.system_prompt = system
        for i in range(2):
            ag.ctx.add({"role": "user", "content": f"che cosa fa il file numero {i}?"})
            ag.ctx.add({"role": "assistant", "content": "Gestisce il ciclo tra modello e strumenti. " * 6})
        ag.ctx.add({"role": "user", "content": "mandami il file README.md sul telefono"})
        b = Budget(budget=6000)
        rep = run(ag.ctx.fit(b, "smart", TOOL_SCHEMAS))
        assert b.calls == 0 and rep.summarized_messages == 0 and rep.dropped_messages == 0, (b.calls, rep, len(system) // 3)


def test_ollama_user_server_has_context():
    with tempfile.TemporaryDirectory() as d:
        store = Path(d) / "models"
        (store / "manifests").mkdir(parents=True)
        (store / "manifests" / "m").write_text("x")
        seen: dict = {}

        class P:
            pid = 999999

            def poll(self):
                return None

        def popen(*a, **k):
            seen.update(k["env"])
            return P()

        old = os.environ.pop("OLLAMA_CONTEXT_LENGTH", None)
        why = local_models.start_user_server("http://127.0.0.1:1", Path(d), popen=popen, which=lambda n: "/usr/bin/true", busy=lambda h, p: False, store=store)
        if old is not None:
            os.environ["OLLAMA_CONTEXT_LENGTH"] = old
        assert seen.get("OLLAMA_CONTEXT_LENGTH") == "8192", (why, seen.get("OLLAMA_CONTEXT_LENGTH"))


if __name__ == "__main__":
    ok = total = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            total += 1
            try:
                fn()
                ok += 1
            except Exception as e:  # noqa: BLE001
                print(f"KO {name}: {type(e).__name__}: {str(e)[:200]}")
    print(f"{ok}/{total} test_fix238")
    raise SystemExit(0 if ok == total else 1)
