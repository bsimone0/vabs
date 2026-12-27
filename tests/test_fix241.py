"""fix241: su Groq un modello piccolo che chiama direttamente uno strumento non allegato riceve 400 tool_use_failed.
Il router allega lo strumento e riprova una volta lo stesso slot; lo strumento resta poi caricato."""
from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from tests.test_fix238 import _names, _router, state  # installa lo stub prima di importare vabs
from vabs import lean_tools, netcheck
from vabs.tools import GUEST_TOOLS, TOOL_SCHEMAS

netcheck.online = lambda *a, **k: True
run = asyncio.run
MSGS = [{"role": "user", "content": "ciao"}]


def _err(name: str, code: str = "tool_use_failed", body: bool = True):
    exc = state.openai.BadRequestError(
        f"Error code: 400 - {code}: attempted to call tool '{name}' which was not in request.tools", 400)
    if body:
        exc.body = {"code": code, "failed_generation": json.dumps({"name": name, "arguments": {}})}
    return exc


def _script(*steps):
    """Ogni richiesta consuma un passo (eccezione o testo) e registra modello e strumenti mandati."""
    from openai import AsyncOpenAI
    completions = type(AsyncOpenAI().chat.completions)
    orig, queue, seen = completions.create, list(steps), []

    async def create(self, **kw):
        seen.append((kw["model"], _names(kw.get("tools") or [])))
        state.script = {kw["model"]: queue.pop(0) if queue else "ok"}
        return await orig(self, **kw)

    completions.create = create

    def undo():
        completions.create = orig
        state.script = {}

    return seen, undo


def _small_only(d: str):
    r = _router(Path(d))
    r.slots = [s for s in r.slots if s.model == "s"]
    r._by_provider = {s.provider.name: [s] for s in r.slots}
    r.task_order = {t: ["piccolo"] for t in ("fast", "smart", "long")}
    return r


def _go(steps, tools=TOOL_SCHEMAS):
    seen, undo = _script(*steps)
    events, failed = [], False
    try:
        with tempfile.TemporaryDirectory() as d:
            r = _small_only(d)

            async def main():
                async for ev in r.stream(MSGS, tools):
                    events.append(ev)

            try:
                run(main())
            except Exception:  # noqa: BLE001
                failed = True
            log = (Path(d) / "r.jsonl").read_text() if (Path(d) / "r.jsonl").exists() else ""
            return seen, events, failed, r.slots[0], log
    finally:
        undo()


def test_hidden_tool_is_attached_and_retried():
    for body in (True, False):
        seen, events, failed, slot, log = _go([_err("offer_file", body=body), "fatto"])
        assert not failed and len(seen) == 2, (body, seen)
        assert "offer_file" not in seen[0][1] and "offer_file" in seen[1][1], seen
        assert not [e for e in events if e["type"] == "fallback"], events
        assert slot.fails == 0 and '"failure"' not in log, log


def test_unknown_or_filtered_name_is_a_normal_failure():
    for name in ("strumento_inventato", "read_file"):     # inventato, oppure già allegato (argomenti rotti)
        seen, events, failed, *_ = _go([_err(name), "mai"])
        assert failed and len(seen) == 1, (name, seen)
    reduced = [t for t in TOOL_SCHEMAS if t["function"]["name"] != "screen_control"]
    seen, *_, failed, _slot, _log = _go([_err("screen_control"), "mai"], reduced)
    assert len(seen) == 1 and "screen_control" not in seen[0][1]
    guest = [t for t in TOOL_SCHEMAS if t["function"]["name"] in GUEST_TOOLS]
    seen, *_ = _go([_err("export_file"), "mai"], guest)
    assert len(seen) == 1, seen


def test_other_400_is_unchanged():
    seen, _events, failed, *_ = _go([_err("offer_file", code="invalid_request"), "mai"])
    assert failed and len(seen) == 1, seen


def test_only_one_retry():
    seen, _events, failed, *_ = _go([_err("offer_file"), _err("view_image"), "mai"])
    assert failed and len(seen) == 2, seen


def _call(name: str, args: dict | None = None):
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args or {})}}]}


def test_called_tools_stay_loaded():
    msgs = MSGS + [_call("offer_file")]
    assert "offer_file" in lean_tools.extra_from(msgs)                       # chiamato direttamente
    msgs += [_call(lean_tools.ALTRI, {"nome": "view_image"}), _call("read_file")]
    assert lean_tools.extra_from(msgs) == {"offer_file", "view_image"}       # due insieme, gli essenziali non contano
    msgs += [_call("export_file")]
    assert lean_tools.extra_from(msgs) == {"export_file", "view_image"}      # tetto: gli ultimi due
    assert lean_tools.extra_from(msgs, ("analyze_video",)) == {"export_file", "view_image", "analyze_video"}


def test_invalid_names_do_not_take_a_slot():
    msgs = MSGS + [_call("offer_file"), _call("view_image"), _call("functions.offer_file"), _call("inventato")]
    assert lean_tools.extra_from(msgs) == {"offer_file", "view_image"}


def test_rejected_request_counts_in_daily_quota():
    """Groq conta nei 100 RPD anche la richiesta rifiutata e ritentata."""
    from vabs import usage
    seen, undo = _script(_err("offer_file"), "fatto")
    try:
        with tempfile.TemporaryDirectory() as d:
            r = _small_only(d)

            async def main():
                async for _ in r.stream(MSGS, TOOL_SCHEMAS):
                    pass

            run(main())
            row = next(x for x in r.quota_text() if x.startswith("piccolo/s"))
            assert "2 ric" in row and "err" not in row, row
            assert usage.free_stats(r)["providers"]["piccolo"]["req"] == 2, usage.free_stats(r)
            day = usage.daily(None, r.log_path)[-1]
            assert day["free"] == 2, day
    finally:
        undo()


def test_functions_prefix_on_rejected_call():
    for name in ("offer_file", "read_file"):     # non allegato, oppure già allegato: un solo nuovo tentativo
        seen, events, failed, *_ = _go([_err("functions." + name), "fatto"])
        assert not failed and len(seen) == 2 and name in seen[1][1], (name, seen)
    reduced = [t for t in TOOL_SCHEMAS if t["function"]["name"] != "screen_control"]
    for name in ("functions.screen_control", "functions.inventato", "functions.functions.offer_file"):
        seen, _e, failed, *_ = _go([_err(name), "mai"], reduced)
        assert failed and len(seen) == 1, (name, seen)


def test_functions_prefix_is_normalized_only_for_offered_tools():
    from types import SimpleNamespace as NS
    from openai import AsyncOpenAI
    completions = type(AsyncOpenAI().chat.completions)
    orig = completions.create
    names = ["functions.read_file", "functions.offer_file", "functions.screen_control", "functions.altri_strumenti"]

    async def create(self, **kw):
        async def gen():
            calls = [NS(index=i, id=f"c{i}", function=NS(name=n, arguments="{}")) for i, n in enumerate(names)]
            yield NS(usage=None, choices=[NS(delta=NS(content=None, tool_calls=calls))])
        return gen()

    completions.create = create
    try:
        with tempfile.TemporaryDirectory() as d:
            r = _small_only(d)
            reduced = [t for t in TOOL_SCHEMAS if t["function"]["name"] != "screen_control"]
            got = [c["name"] for c in run(r.chat(MSGS, reduced))["tool_calls"]]
            assert got == ["read_file", "offer_file", "functions.screen_control", lean_tools.ALTRI], got
    finally:
        completions.create = orig
    name, _msg = lean_tools.load(TOOL_SCHEMAS, "functions.view_image")
    assert name == "view_image", name
    assert lean_tools.load(reduced, "functions.screen_control")[0] is None
    assert "view_image" in lean_tools.extra_from(MSGS + [_call(lean_tools.ALTRI, {"nome": "functions.view_image"})])
    from vabs.agent import text_tool_call
    tc = text_tool_call('{"name": "functions.read_file", "arguments": {}}', {"read_file"})
    assert tc and tc["name"] == "read_file", tc
    assert text_tool_call('{"name": "functions.run_bash", "arguments": {}}', {"read_file"}) is None


def _richiesta(provider: str, model: str, max_tokens: int, text: str = "ok", finish: str = "stop"):
    """Passa da `chat` e ritorna (parametri arrivati al provider, risposta o None, registro degli eventi)."""
    from dataclasses import replace
    from types import SimpleNamespace as N

    from openai import AsyncOpenAI
    completions = type(AsyncOpenAI().chat.completions)
    orig, seen = completions.create, []

    async def create(self, **kw):
        seen.append(kw)

        async def gen():
            yield N(usage=None, choices=[N(finish_reason=finish, delta=N(content=text, tool_calls=None))])
        return gen()

    completions.create = create
    try:
        with tempfile.TemporaryDirectory() as d:
            r = _small_only(d)
            cap = 1000 if provider == "groq" else 0
            s = replace(r.slots[0], model=model, provider=replace(r.slots[0].provider, name=provider, max_output_tokens=cap))
            r.slots, r._by_provider, r.providers = [s], {provider: [s]}, {provider: s.provider}
            r.task_order = {t: [provider] for t in ("fast", "smart", "long")}
            r._terms_ok = lambda p: True
            r.wait_budget = 0
            try:
                res = run(r.chat(MSGS, None, "fast", max_tokens=max_tokens))
            except Exception:  # noqa: BLE001
                res = None
            log = (Path(d) / "r.jsonl").read_text() if (Path(d) / "r.jsonl").exists() else ""
            return seen[0], res, log
    finally:
        completions.create = orig


def test_fix270_tetto_corto_meno_ragionamento():
    """Il tetto conta anche il ragionamento: con 200 token gpt-oss e nemotron rispondevano vuoto e gemini-3-flash si fermava
    a «Risolto bug sconti». Ogni provider ha il suo parametro (provati dal vero il 27/12/2026)."""
    off = {"reasoning": {"enabled": False}}
    for prov, model, key, value in (
        ("groq", "openai/gpt-oss-20b", "reasoning_effort", "low"), ("groq", "openai/gpt-oss-120b", "reasoning_effort", "low"),
        ("gemini", "gemini-3-flash-preview", "reasoning_effort", "minimal"),
        ("gemini", "gemini-3.5-flash-lite", "reasoning_effort", "minimal"),
        ("openrouter", "nvidia/nemotron-3.5-super-vl:free", "extra_body", off),
        ("openrouter", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "extra_body", off)):
        for cap in (200, 700):
            kw, _res, _log = _richiesta(prov, model, cap)
            assert kw.get(key) == value and kw["max_tokens"] == cap, (model, cap, kw.get(key), kw["max_tokens"])
        kw, _res, _log = _richiesta(prov, model, 4096)   # i turni normali ragionano come prima
        assert "reasoning_effort" not in kw and "extra_body" not in kw, (model, sorted(kw))


def test_fix270_modelli_non_provati_senza_parametri_nuovi():
    """Un parametro sconosciuto fa rifiutare la richiesta: solo le famiglie provate lo ricevono."""
    for prov, model in (("groq", "qwen/qwen3.8-27b"), ("gemini", "gemini-3-pro-preview"), ("openrouter", "liquid/lfm-3-1.7b:free"),
                        ("openrouter", "openai/gpt-oss-20b:free"), ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b"), ("ollama", "gpt-oss:20b")):
        kw, _res, _log = _richiesta(prov, model, 200)
        assert "reasoning_effort" not in kw and "extra_body" not in kw, (prov, model, sorted(kw))


def test_fix270_risposta_vuota_dice_il_motivo_e_chat_dice_come_finisce():
    _kw, res, log = _richiesta("groq", "openai/gpt-oss-20b", 200, text="", finish="length")
    assert res is None and "tetto di token" in log, log[-300:]
    _kw, res, log = _richiesta("groq", "openai/gpt-oss-20b", 200, text="", finish="stop")
    assert res is None and "risposta vuota" in log and "tetto di token" not in log, log[-300:]
    _kw, res, _log = _richiesta("groq", "openai/gpt-oss-20b", 200, text="a metà", finish="length")
    assert res["text"] == "a metà" and res["finish"] == "length", res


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
    print(f"{ok}/{total} test_fix241")
    raise SystemExit(0 if ok == total else 1)
