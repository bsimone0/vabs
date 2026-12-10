"""
test_fix29 — TUI: il testo della chat si riadatta quando la finestra si allarga/stringe (ChatLog). Textual senza schermo.
"""
from __future__ import annotations

import asyncio
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rich.text import Text  # noqa: E402
from textual.app import App  # noqa: E402

from vabs.tui import ChatLog  # noqa: E402

LONG = "parola " * 60   # ~420 caratteri


class A(App):
    def compose(self):
        yield ChatLog(id="chat", wrap=True, markup=False, highlight=False, min_width=20)


def test_chat_reflows_on_resize():
    async def go():
        app = A()
        async with app.run_test(size=(50, 40)) as pilot:
            log = app.query_one(ChatLog)
            log.write(Text(LONG))
            await pilot.pause()
            narrow = len(log.lines)
            await pilot.resize_terminal(150, 40)
            await pilot.pause()
            await pilot.pause()
            wide = len(log.lines)
            assert wide < narrow and wide <= 4, (narrow, wide)
            await pilot.resize_terminal(50, 40)
            await pilot.pause()
            await pilot.pause()
            assert len(log.lines) == narrow and len(log._items) == 1     # nessun duplicato
            log.clear()
            assert log._items == []
    asyncio.run(go())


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
