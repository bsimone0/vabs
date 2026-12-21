"""fix172: chat della TUI selezionabile col mouse (Ctrl+C copia la selezione); /copy e F3 tolti."""
import asyncio
import sys

__import__("tests.stubs")  # noqa: F401
from rich.text import Text
from textual.app import App
from textual.geometry import Offset
from textual.selection import Selection

from vabs import commands, tui

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


class A(App):
    def compose(self):
        yield tui.ChatLog(id="c", wrap=True, markup=False)


async def go():
    app = A()
    async with app.run_test(size=(60, 12)) as pilot:
        c = app.query_one("#c")
        c.write(Text("prima riga"))
        c.write(Text("seconda riga"))
        await pilot.pause()
        got = c.get_selection(Selection.from_offsets(Offset(0, 0), Offset(5, 0)))
        check("estrae testo", got is not None and got[0] == "prima")
        strip = c.render_line(0)
        check("offset per la selezione", any("offset" in (s.style.meta if s.style else {}) for s in strip._segments))
        await pilot.mouse_down(c, offset=(0, 1))
        await pilot.hover(c, offset=(6, 1))
        await pilot.mouse_up(c, offset=(6, 1))
        await pilot.pause()
        check("selezione col mouse", (app.screen.get_selected_text() or "").startswith("second"))



async def go2():
    from unittest.mock import MagicMock
    import tempfile
    from pathlib import Path
    d = Path(tempfile.mkdtemp())
    r = MagicMock(); r.context_budget.return_value = 8000; r.slots = []
    app = tui.VabsApp(d, r, data=d, pivot_log=d / "p.jsonl")
    async with app.run_test(size=(120, 30)) as pilot:
        c = app.query_one("#chat")
        c.write(Text("riga uno"))
        c.write(Text("riga due"))
        await pilot.pause()
        await pilot.press("ctrl+a")          # campo vuoto → tutta la chat
        await pilot.pause()
        t = app.screen.get_selected_text() or ""
        check("ctrl+a campo vuoto = chat", "riga uno" in t and "riga due" in t)
        app.screen.clear_selection()
        app.w_input.value = "sto scrivendo"
        await pilot.press("ctrl+a")          # sto scrivendo → il campo
        await pilot.pause()
        check("ctrl+a con testo = campo", app.w_input.selected_text == "sto scrivendo" and not app.screen.get_selected_text())

asyncio.run(go())
asyncio.run(go2())
check("solo la chat si seleziona", 'w.ALLOW_SELECT = False' in open("vabs/tui.py").read())
check("niente F3", 'f3", "copy_last"' not in open("vabs/tui.py").read())
check("niente /copy", not hasattr(commands.Commands, "_c_copy"))
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
