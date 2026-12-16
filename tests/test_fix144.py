"""fix144: cancellazione vera dei dati ospite, allowlist provider ospiti, marcatura AI solo sul testo generato.

Esegui: python -m tests.test_fix144
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_step11 import env  # noqa: E402,F401
from vabs import provider_terms, webui  # noqa: E402


def test_allowlist_ospiti():
    ex = provider_terms.guest_exclusions(["groq", "openrouter", "cerebras", "mioprovider", "gemini"])
    assert "groq" not in ex and "openrouter" not in ex
    assert {"cerebras", "mioprovider", "gemini", "nvidia", "local", "model:gemma"} <= ex


def test_purge_cancella_tutto():
    async def go():
        hub = webui.Hub()
        g = webui.GuestChats(hub, lambda did, ui: object(), lambda s: s)
        hub.push("user", guest="d1", text="segreto")
        hub.push("user", guest="d2", text="altro")
        g.agents["d1"] = object()

        async def lungo():
            try:
                await asyncio.sleep(10)
            finally:
                pass
        g.tasks["d1"] = asyncio.get_running_loop().create_task(lungo())
        await asyncio.sleep(0)
        g.purge("d1")
        await asyncio.sleep(0)
        assert "d1" not in g.agents and "d1" not in g.tasks
        assert [e["text"] for e in hub.events if e.get("guest")] == ["altro"]
    asyncio.run(go())


def test_run_dopo_purge_non_scrive():
    async def go():
        hub = webui.Hub()
        g = webui.GuestChats(hub, None, lambda s: s)

        class A:
            async def run_turn(self, t):
                await asyncio.sleep(10)
        g.agents["d1"] = A()
        g.tasks["d1"] = asyncio.get_running_loop().create_task(g._run("d1", "ciao"))
        await asyncio.sleep(0)
        g.purge("d1")
        await asyncio.sleep(0.05)
        assert not [e for e in hub.events if e.get("guest") == "d1"]
    asyncio.run(go())


def test_intestazione_solo_su_testo():
    t = (ROOT / "vabs/webui.py").read_text()
    assert '"X-AI-Generated": "true",' not in t.split("SEC_HEADERS")[1].split("}")[0]
    assert "AI_EVENTS" in t


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(f"test_fix144: {n}/4 OK")
