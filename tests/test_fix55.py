"""
test_fix55 — collaudo A4 (TUI lenta a rispondere): con le regole di Claude Code attive (chat presidiata) un «ciao» ai
gratuiti faceva 16 chiamate (list_dir, read_file STATO.md, edit_file falliti «old_str non trovato»): 32 s. Ora una
chiacchiera = una sola chiamata SENZA strumenti, e le regole dicono ai gratuiti di toccare STATO.md solo se il turno
ha modificato file. Niente rete.
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import agent as agent_mod  # noqa: E402


def _tools_seen(fr):
    seen = []
    orig = fr.stream

    async def stream(messages, tools=None, task="smart"):
        seen.append(tools)
        async for ev in orig(messages, tools=tools, task=task):
            yield ev
    fr.stream = stream
    return seen


def test_chat_is_one_call_without_tools():
    with env() as e:
        ag, fr, _ = _agent(e, None, [{"text": "Ciao! Come posso aiutarti?"}])
        ag.rules_on = True
        seen = _tools_seen(fr)
        run(ag.run_turn("ciao"))
        assert seen == [None], seen                           # una chiamata, nessuno strumento
        assert ag.last_reply.startswith("Ciao")


def test_work_still_has_tools():
    with env() as e:
        ag, fr, _ = _agent(e, None, [{"text": "ecco i file"}])
        seen = _tools_seen(fr)
        run(ag.run_turn("elenca i file .py"))
        assert seen and seen[0], "un lavoro sul progetto deve avere gli strumenti"
        assert not ag.is_chat("riprendi") and not ag.is_chat("correggi il bug") and ag.is_chat("grazie mille")


def test_rules_note_limits_stato_updates():
    assert "NON leggere e NON aggiornare STATO.md" in agent_mod.RULES_NOTE
    src = (Path(agent_mod.__file__)).read_text()
    assert "+ rt + RULES_NOTE" in src


def test_interrupted_turn_is_closed():
    import asyncio
    with env() as e:
        ag, fr, _ = _agent(e, None, [{"text": "x"}])

        async def slow(messages, tools=None, task="smart"):
            yield {"type": "text", "delta": "C'era una volta"}
            await asyncio.sleep(30)
        fr.stream = slow

        async def go():
            t = asyncio.ensure_future(ag.run_turn("scrivi un racconto di 2000 parole su un faro"))
            await asyncio.sleep(0.1)
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass
        asyncio.run(go())
        last = ag.ctx.messages[-1]
        assert last["role"] == "assistant" and "interrotta" in last["content"], last   # B10: «ciao» non continua il racconto


def test_empty_device_id_matches_nothing():
    import tempfile
    from vabs import devices
    with tempfile.TemporaryDirectory() as d:
        data = Path(d)
        did, _ = devices.touch(data, "", "Android")
        assert devices.find(data, did[:6]) == did
        assert devices.find(data, "") == "" and devices.find(data, "  ") == ""   # prima: l'unico dispositivo


def test_chiave_from_web_refused_before_confirm():
    from tests.test_fix52 import _Router
    from vabs.commands import Commands
    from vabs.sessions import SessionStore
    from vabs.webui import WebUI
    asked = []

    class W:
        async def confirm(self, *a):
            asked.append(a)
            return True
    with env() as e:
        tb = W()
        tb.ask_secret = WebUI.ask_secret.__get__(object.__new__(WebUI))   # metodo legato alla UI web
        cmds = Commands(type("A", (), {})(), _Router(e.root / ".env", True), tb, e.free, SessionStore(e.data), e.data, e.work)
        out = run(cmds.run("/chiave", "openrouter")).text
        assert "solo dal PC" in out and not asked, (out, asked)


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
