"""
test_fix49 — TUI: la riga di benvenuto (scritta in on_mount, prima che la chat abbia una larghezza) compariva due volte:
ChatLog la ricordava sia alla scrittura rimandata sia al recupero di RichLog al primo ridimensionamento. Textual senza schermo.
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


class T(App):
    def compose(self):
        yield ChatLog(id="chat", wrap=True, markup=False, highlight=False, auto_scroll=True, min_width=40)

    def on_mount(self):
        self.query_one(ChatLog).write(Text("V.A.B.S online. Scrivi un compito, oppure /help."))


def test_benvenuto_una_volta():
    async def go():
        app = T()
        async with app.run_test(size=(90, 24)) as pilot:
            await pilot.pause()
            log = app.query_one(ChatLog)
            log.write(Text("seconda riga"))
            await pilot.resize_terminal(120, 30)     # riadattamento alla larghezza: niente doppioni
            await pilot.pause()
            await pilot.pause()
            lines = [l.text for l in log.lines]
            assert len(log._items) == 2, log._items
            assert sum("V.A.B.S online" in t for t in lines) == 1, lines
            assert sum("seconda riga" in t for t in lines) == 1, lines
    asyncio.run(go())


def main() -> int:
    tests = [test_benvenuto_una_volta]
    ok = 0
    for fn in tests:
        try:
            fn()
            ok += 1
            print(f"  PASS  {fn.__name__}")
        except Exception:
            print(f"  FAIL  {fn.__name__}")
            print("      " + traceback.format_exc().replace("\n", "\n      "))
    print(f"\n{ok}/{len(tests)} test superati")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
