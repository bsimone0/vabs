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
