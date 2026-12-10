"""
test_fix67 (P6) — /voice (F4) nella TUI e nel terminale classico: finito di parlare il dettato parte da solo,
senza premere Invio (se un turno è in corso resta nel campo di input). Niente microfono: comando finto.
"""
from __future__ import annotations

import asyncio
import inspect
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import tui  # noqa: E402
from vabs.commands import CmdResult  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class _W:
    def __init__(self):
        self.lines, self.value = [], ""

    def write(self, t):
        self.lines.append(str(t))

    def update(self, _):
        pass

    def focus(self):
        pass


def _fake(busy: bool):
    started = []

    async def run(cmd, rest, on_level=None):
        return CmdResult(["🎤 che tempo fa"], fill="che tempo fa")

    async def turn(text):
        return text

    f = SimpleNamespace(w_chat=_W(), w_live=_W(), w_input=_W(), is_busy=busy, commands=SimpleNamespace(run=run),
                        _on_level=None, notify=lambda *a, **k: None, update_status=lambda: None, turn_worker=None)
    f._run_turn = turn
    f.run_worker = lambda coro, **k: (started.append(coro), coro.close())
    return f, started


def _app_cls():
    return next(c for _, c in inspect.getmembers(tui, inspect.isclass) if hasattr(c, "_run_command"))


def test_tui_invia_da_solo():
    f, started = _fake(False)
    asyncio.run(_app_cls()._run_command(f, "/voice", ""))
    assert len(started) == 1 and f.w_input.value == "" and any("❯ che tempo fa" in x for x in f.w_chat.lines)


def test_tui_turno_in_corso_resta_nel_campo():
    f, started = _fake(True)
    asyncio.run(_app_cls()._run_command(f, "/voice", ""))
    assert started == [] and f.w_input.value == "che tempo fa"


def test_classico_senza_invio():
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "return res.fill or None" in src and "Invio = invia" not in src


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix67: {len(tests)}/{len(tests)} OK")
