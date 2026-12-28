"""fix240: `delega` accetta `strumenti` (Claude dice quali caricare subito); senza, tutto come prima (fix238)."""
from __future__ import annotations

import asyncio
import json
import tempfile
from dataclasses import replace
from pathlib import Path

from tests.test_fix238 import _capture, _router, state  # installa gli stub UNA volta: due install = due client finti

from vabs import agent as agent_mod  # noqa: E402
from vabs import lean_tools, mcp_server, netcheck  # noqa: E402
from vabs.llm_router import estimate_tokens  # noqa: E402
from vabs.tools import TOOL_SCHEMAS  # noqa: E402

run = asyncio.run

PLAIN = "controlla il progetto e scrivi un riepilogo ordinato di quello che trovi"
WORDS = "descrivi l'immagine logo.png e scrivi un riepilogo ordinato di quello che vedi"


def _names(tools):
    return [t["function"]["name"] for t in tools]


def _payload(preload, text=PLAIN, more=()):
    msgs = [{"role": "user", "content": text}, *more]
    return lean_tools.compact(TOOL_SCHEMAS, lean_tools.extra_from(msgs, preload))


def test_chosen_filters_input():
    for bad in (None, "view_image", 3, {"view_image": 1}, [], [1, {}, None, ["view_image"]]):
        assert lean_tools.chosen(bad) == (), bad
    assert lean_tools.chosen(["inventato", "read_file", "view_image", "view_image", 5, "check_changes", "list_providers"]) \
        == ("view_image", "check_changes")
    for name in ("export_file", "screen_control", "schedule_job", "add_provider", "offer_file", "phone_action", "altri_strumenti"):
        assert lean_tools.chosen([name]) == (), name
    assert lean_tools.MAX_CHOSEN == 2


def test_choice_replaces_words_and_keeps_requested():
    assert "check_changes" in _names(_payload(("check_changes",)))
    got = _names(_payload(("check_changes",), WORDS))
    assert "check_changes" in got and "view_image" not in got, got
    for preload in ((), lean_tools.chosen(["inventato"]), lean_tools.chosen(["export_file"])):
        assert _payload(preload, WORDS) == _payload((), WORDS) and "view_image" in _names(_payload(preload, WORDS))
    call = {"id": "c", "type": "function", "function": {"name": lean_tools.ALTRI, "arguments": '{"nome": "schedule_job"}'}}
    got = _names(_payload(("view_image",), more=({"role": "assistant", "content": None, "tool_calls": [call]},)))
    assert "view_image" in got and "schedule_job" in got, got
    only = [t for t in TOOL_SCHEMAS if t["function"]["name"] == "web_search"]
    assert lean_tools.compact(only, {"view_image"}) is None      # fuori dall'elenco filtrato: non si aggiunge


def test_schema_lists_only_usable_tools():
    tool = next(t for t in mcp_server.TOOLS if t["name"] == "delega")
    prop = tool["inputSchema"]["properties"]["strumenti"]
    assert prop["type"] == "array" and "strumenti" not in tool["inputSchema"]["required"]
    for name in lean_tools.HINTS:
        assert (name in prop["description"]) == (name in lean_tools.PRELOADABLE), name
    assert len(prop["description"]) < 300


class Free:
    locked, stop, aside = False, [], {}

    def assert_ok(self):
        pass

    def refresh(self, force=False):
        return []


class San:
    def redact(self, s):
        return s


def _team(tmp, router):
    team = mcp_server.Team(tmp, home=tmp, data=tmp / "data")
    team.router, team.free, team.san = router, Free(), San()
    return team


def _through_delega(model_down, calls):
    """Delega vera (Agent + router vero, client finto): per ogni chiamata, (modello, strumenti inviati)."""
    netcheck.online = lambda *a, **k: True
    out = []
    seen, undo = _capture()
    try:
        for args in calls:
            with tempfile.TemporaryDirectory() as d:
                tmp = Path(d)
                router = _router(tmp)                    # 6000 = slot locale vero: ci sta anche con la scelta
                small = router.slots[0]
                router.slots[0] = replace(small, provider=replace(small.provider, max_input_tokens=6000))
                router._by_provider["piccolo"] = [router.slots[0]]
                router.providers["piccolo"] = router.slots[0].provider
                state.script = {"b": state.openai.RateLimitError("429", 429)} if model_down else {}
                seen.clear()
                run(_team(tmp, router).delega(PLAIN, "smart", "lettura", **args))
                out.append(seen[-1])
    finally:
        undo()
        state.script = {}
    return out


def test_delega_small_and_big_slot():
    calls = [{}, {"strumenti": ["view_image"]}, {"strumenti": ["export_file"]}, {"strumenti": "view_image"}, {"strumenti": None}]
    small = _through_delega(True, calls)
    assert all(m == "s" for m, _ in small), small
    assert "view_image" not in small[0][1] and "view_image" in small[1][1], small
    assert small[2] == small[3] == small[4] == small[0], small   # lettura: nessun'azione in più
    big = _through_delega(False, calls[:2])
    assert big[0] == big[1] and big[0][0] == "b" and set(_names(TOOL_SCHEMAS)) <= set(big[0][1]), big


def test_two_delegations_do_not_share_the_choice():
    seen: dict[str, set] = {}

    class FakeAgent:
        def __init__(self, router, toolbox, ui, cwd, **kw):
            self.auto, self.turn_task, self.last_reply, self.preload = True, "smart", "ok", ()

        async def run_turn(self, text):
            await asyncio.sleep(0.01)
            seen[text] = self.preload

    class Router:
        has_providers = True

    async def go():
        with tempfile.TemporaryDirectory() as d:
            team = _team(Path(d), Router())
            await asyncio.gather(team.delega("a", strumenti=["view_image"]), team.delega("b", strumenti=["check_changes"]),
                                 team.delega("c"))

    orig = agent_mod.Agent
    agent_mod.Agent = FakeAgent
    try:
        run(go())
    finally:
        agent_mod.Agent = orig
    assert seen == {"a": ("view_image",), "b": ("check_changes",), "c": ()}, seen


def test_heaviest_pair_stays_small():
    base = estimate_tokens([], lean_tools.compact(TOOL_SCHEMAS, None))
    heaviest = max(estimate_tokens([], _payload((a, b))) for a in lean_tools.PRELOADABLE for b in lean_tools.PRELOADABLE if a != b)
    assert heaviest - base <= 800 and heaviest <= 2200, (base, heaviest)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print("OK ", t.__name__)
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            print("KO ", t.__name__, e)
    print(f"{ok}/{len(tests)} test superati")
    raise SystemExit(0 if ok == len(tests) else 1)
