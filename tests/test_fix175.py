"""test_fix175 — notify_me: notifica all'utente subito o con ritardo (web: chat + Web Push; voce negata; senza UI = notifica di sistema)."""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import stubs  # noqa: F401,E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox, TOOL_SCHEMAS  # noqa: E402


def _box(d: str) -> ToolBox:
    async def conf(t, det):
        return True
    return ToolBox(Path(d), AgentIgnore(Path(d)), conf, snapshots=False)


def test_schema_e_prompt():
    names = {t["function"]["name"] for t in TOOL_SCHEMAS}
    assert "notify_me" in names
    src = Path("vabs/mcp_server.py").read_text()
    assert '"notifica"' in src and "async def notifica" in src
    assert '"notifica": "notify_me"' in Path("vabs/core.py").read_text()


def test_webui_notifica_subito_e_con_ritardo():
    from vabs import webui, push
    sent = []
    old = push.notify_bg
    push.notify_bg = lambda data, title, body="", **kw: sent.append((title, body))
    try:
        # banco di prova leggero: la UI vera dell'app web
        ui = webui.WebUI.__new__(webui.WebUI)
        ui.deny_confirms = False; ui._notify_tasks = set(); ui.push_data = Path("/nonexistent")
        pushed = []
        class Hub:
            def push(self, kind, **kw): pushed.append((kind, kw))
        ui.hub = Hub(); ui.redact = lambda t: t

        async def run():
            ok, _ = ui.notify_me("ciao", 0)
            assert ok
            ok2, _ = ui.notify_me("dopo", 1)
            assert ok2
            await asyncio.sleep(0.1)
            assert any("ciao" in str(k) for k in pushed) and not any("dopo" in str(k) for k in pushed)
            await asyncio.sleep(1.2)
            assert any("dopo" in str(k) for k in pushed)
            assert ("V.A.B.S", "ciao") in sent
            ui.deny_confirms = True
            assert ui.notify_me("x", 0)[0] is False   # voce: negato
            ui.deny_confirms = False
            for i in range(10):
                ui.notify_me("a", 30)
            assert ui.notify_me("b", 30)[0] is False   # max 10 in attesa
            for t in list(ui._notify_tasks):
                t.cancel()
        asyncio.run(run())
    finally:
        push.notify_bg = old


def test_strumento_valida_e_usa_la_ui():
    with tempfile.TemporaryDirectory() as d:
        box = _box(d)
        calls = []
        box.notify = lambda t, s: (calls.append((t, s)) or (True, ""))
        r = asyncio.run(box.execute("notify_me", {"text": "ciao", "seconds": 15}))
        assert r.ok and calls == [("ciao", 15)], (r.text, calls)
        asyncio.run(box.execute("notify_me", {"text": "x" * 500, "seconds": 99999}))
        assert len(calls[-1][0]) == 200 and calls[-1][1] == 3600
        assert not asyncio.run(box.execute("notify_me", {"text": "  "})).ok
        assert not asyncio.run(box.execute("notify_me", {"text": "a", "seconds": "abc"})).ok
        box.notify = lambda t, s: (False, "voce")
        assert not asyncio.run(box.execute("notify_me", {"text": "a"})).ok


def test_senza_ui_notifica_di_sistema():
    from vabs import osservice
    seen = []
    old = osservice.notify
    osservice.notify = lambda title, body, run=None: seen.append((title, body)) or True
    try:
        with tempfile.TemporaryDirectory() as d:
            box = _box(d)
            async def go():
                r = await box.execute("notify_me", {"text": "ciao", "seconds": 0})
                assert r.ok
                await asyncio.sleep(0.2)
            asyncio.run(go())
        assert seen == [("V.A.B.S", "ciao")], seen
    finally:
        osservice.notify = old


def test_ospiti_non_hanno_lo_strumento():
    from vabs.tools import GUEST_TOOLS
    assert "notify_me" not in GUEST_TOOLS


if __name__ == "__main__":
    fails = tot = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            tot += 1
            try:
                fn()
                print("OK", name)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("KO", name, repr(e))
    print(f"test_fix175: {tot - fails}/{tot}")
    sys.exit(1 if fails else 0)
