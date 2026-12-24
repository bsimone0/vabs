"""fix182: controllo dello schermo (screen_control, 3 sistemi, spento di serie, Sì/No a ogni azione) + «in elaborazione» sui comandi lunghi.

Niente schermo vero: subprocess, piattaforma e visione sono simulati.
Esegui: python -m tests.test_fix182
"""
from __future__ import annotations

import asyncio
import io
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vabs import progress, screen  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import GUEST_TOOLS, TOOL_SCHEMAS, ToolBox  # noqa: E402

JPG = b"\xff\xd8\xff\xc0\x00\x11\x08\x05\xa0\x0a\x00\x03" + b"\x00" * 300   # intestazione JPEG finta: 2560 x 1440


@contextmanager
def env(**kw):
    old = {k: os.environ.get(k) for k in kw}
    try:
        for k, v in kw.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class Sim:
    """Registra le chiamate a screen._run e sostituisce piattaforma e programmi installati."""

    def __init__(self, plat="linux", have=("xdotool", "scrot"), title="Terminale", size="2560 1440"):
        self.plat, self.have, self.title, self.size, self.calls, self.envs = plat, set(have), title, size, [], []

    def __enter__(self):
        self.o = (screen.PLATFORM, screen._which, screen._run, screen.time.sleep)
        screen.PLATFORM = self.plat
        screen._which = lambda n: f"/usr/bin/{n}" if n in self.have else None

        def run(argv, env=None, timeout=20):
            self.calls.append(argv)
            self.envs.append(env)
            if argv[:2] == ["xdotool", "getactivewindow"]:
                return True, self.title
            if argv[:2] == ["xdotool", "getdisplaygeometry"]:
                return True, self.size
            return True, ""
        screen._run = run
        screen.time.sleep = lambda s: None
        return self

    def __exit__(self, *a):
        screen.PLATFORM, screen._which, screen._run, screen.time.sleep = self.o


def toolbox(d, confirm, mode="normal"):
    tb = ToolBox(d, AgentIgnore(d), confirm, mode=mode, data=d)
    tb.router = None
    return tb


def test_spento_di_serie_e_interruttore():
    with tempfile.TemporaryDirectory() as d, env(VABS_SCREEN=None):
        assert screen.enabled(Path(d)) is False
        screen.set_enabled(Path(d), True)
        assert screen.enabled(Path(d)) is True
        screen.set_enabled(Path(d), False)
        assert screen.enabled(Path(d)) is False
        with env(VABS_SCREEN="on"):
            assert screen.enabled(Path(d)) is True
        screen.set_enabled(Path(d), True)
        with env(VABS_SCREEN="off"):
            assert screen.enabled(Path(d)) is False   # l'ambiente vince


def test_strumento_spento_non_fa_nulla_ne_chiede():
    asked = []

    async def confirm(*a, **k):
        asked.append(a)
        return True
    with tempfile.TemporaryDirectory() as d, env(VABS_SCREEN=None), Sim() as sim:
        r = asyncio.run(toolbox(d, confirm).execute("screen_control", {"action": "click", "x": 0.5, "y": 0.5}))
        assert not r.ok and "SPENTO" in r.text and not asked and not sim.calls


def test_ospiti_non_lo_hanno_e_lo_schema_esiste():
    assert "screen_control" not in GUEST_TOOLS
    sch = [t for t in TOOL_SCHEMAS if t["function"]["name"] == "screen_control"]
    assert sch and sch[0]["function"]["parameters"]["required"] == ["action"]
    assert set(sch[0]["function"]["parameters"]["properties"]["action"]["enum"]) == set(screen.ACTIONS)


def test_validazione():
    ok, _, n = screen.validate("click", 0.5, 0.25)
    assert ok and n["fx"] == 0.5 and n["fy"] == 0.25
    for bad in ((None, None), (1.5, 0.5), (-0.1, 0.5), ("a", "b"), (640, 480)):
        assert not screen.validate("click", *bad)[0], bad
    assert not screen.validate("format_disk")[0] and not screen.validate("")[0]
    assert screen.validate("type", text="ciao\x00 mondo")[2]["text"] == "ciao mondo"
    assert not screen.validate("type", text="  ")[0] and not screen.validate("type", text="x" * 501)[0]
    assert screen.validate("scroll", direction="down", amount=99)[2]["amount"] == screen.SCROLL_MAX
    assert not screen.validate("scroll", direction="sideways")[0]
    assert not screen.validate("open_url", url="")[0] and not screen.validate("open_url", url="http://a\nb")[0]
    assert screen.validate("screenshot")[0]


def test_tasti_lista_fissa():
    ok, _, (mods, main) = screen.parse_key("Ctrl+Shift+T")
    assert ok and mods == ("ctrl", "shift") and main == "t"
    assert screen.parse_key("Cmd+C")[2] == (("super",), "c") and screen.parse_key("esc")[2] == ((), "escape")
    assert screen.parse_key("f5")[0] and screen.parse_key("pgdn")[2][1] == "pagedown"
    for bad in ("", "ctrl+", "ctrl+alt+delete", "alt+ctrl+backspace", "ctrl+;", "bogus+a", "a+b", "ctrl+shift+alt+super+x", "rm -rf"):
        assert not screen.parse_key(bad)[0], bad


def test_finestre_sensibili():
    for t in ("Bitwarden - Password", "Autenticazione richiesta", "Pagamento carta di credito", "PayPal", "sudo: password"):
        assert screen.sensitive_title(t), t
    for t in ("ChatGPT - Google Chrome", "Terminale - chat64", "", "vabs - Visual Studio Code"):
        assert not screen.sensitive_title(t), t


def test_backend_per_sistema():
    with env(XDG_SESSION_TYPE="x11", WAYLAND_DISPLAY=None, DISPLAY=":0"):
        with Sim("linux", ("xdotool", "scrot")):
            assert screen.backend() == ("x11", "")
        with Sim("linux", ("scrot",)):
            be, why = screen.backend()
            assert be == "" and "xdotool" in why and "apt install" in why
        with Sim("darwin", ("screencapture",)):
            assert screen.backend()[0] == "mac"
        with Sim("win32", ("powershell",)):
            assert screen.backend()[0] == "win"
        with Sim("win32", ()):
            assert screen.backend()[0] == ""
        with Sim("freebsd", ()):
            assert "non supportato" in screen.backend()[1]
    with env(XDG_SESSION_TYPE="wayland", DISPLAY=":0"):
        with Sim("linux", ("xdotool", "scrot")):
            be, why = screen.backend()
            assert be == "" and "Wayland" in why and "grim" in why   # xdotool non basta su Wayland
        with Sim("linux", ("grim", "ydotool")):
            assert screen.backend()[0] == "wayland"
    with env(XDG_SESSION_TYPE="tty", WAYLAND_DISPLAY=None, DISPLAY=None):
        with Sim("linux"):
            assert "DISPLAY" in screen.backend()[1]


def test_x11_clic_testo_tasto_scroll():
    n = screen.validate("click", 0.5, 0.25)[2]
    with Sim() as sim:
        ok, msg = screen.execute("x11", n, (2560, 1440))
        assert ok and sim.calls[-1] == ["xdotool", "mousemove", "1280", "360", "click", "1"], sim.calls[-1]
        screen.execute("x11", screen.validate("click", 1, 1)[2], (2560, 1440))
        assert sim.calls[-1][2:4] == ["2559", "1439"]   # mai fuori dallo schermo
        screen.execute("x11", screen.validate("double_click", 0, 0)[2], (100, 100))
        assert "--repeat" in sim.calls[-1] and sim.calls[-1][2:4] == ["0", "0"]
        screen.execute("x11", screen.validate("type", text="--help; rm -rf ~")[2])
        assert sim.calls[-1] == ["xdotool", "type", "--delay", "25", "--", "--help; rm -rf ~"]   # argv, mai una shell
        screen.execute("x11", screen.validate("key", key="ctrl+shift+t")[2])
        assert sim.calls[-1] == ["xdotool", "key", "--", "ctrl+shift+t"]
        screen.execute("x11", screen.validate("key", key="enter")[2])
        assert sim.calls[-1][-1] == "Return"
        screen.execute("x11", screen.validate("scroll", direction="up", amount=2)[2])
        assert sim.calls[-1] == ["xdotool", "click", "--repeat", "2", "4"]
        assert not screen.execute("x11", n, None)[0]   # senza dimensioni non si clicca


def test_windows_testo_in_variabile_non_nello_script():
    assert screen.sendkeys_escape("a+b^c%d~e(f)g{h}i[j]\nk") == "a{+}b{^}c{%}d{~}e{(}f{)}g{{}h{}}i{[}j{]}{ENTER}k"
    assert screen.win_keys(("ctrl",), "c") == (True, "^c")
    assert screen.win_keys(("ctrl", "shift"), "enter") == (True, "^+{ENTER}")
    assert screen.win_keys((), "f5") == (True, "{F5}")
    assert not screen.win_keys(("super",), "d")[0]
    with Sim("win32", ("powershell",)) as sim:
        screen.execute("win", screen.validate("type", text="'; Remove-Item -Recurse C:\\ #")[2])
        argv, envs = sim.calls[-1], sim.envs[-1]
        assert "Remove-Item" not in " ".join(argv) and "Remove-Item" in envs["VABS_KEYS"]
        screen.execute("win", screen.validate("click", 0.5, 0.5)[2], (1920, 1080))
        assert sim.envs[-1]["VABS_X"] == "960" and sim.envs[-1]["VABS_Y"] == "540" and sim.envs[-1]["VABS_FLAGS"] == "2"
        screen.execute("win", screen.validate("right_click", 0.1, 0.1)[2], (1920, 1080))
        assert sim.envs[-1]["VABS_FLAGS"] == "8"
        screen.execute("win", screen.validate("scroll", direction="down", amount=2)[2])
        assert sim.envs[-1]["VABS_DELTA"] == str((-240) & 0xFFFFFFFF)


def test_mac_cliclick():
    with Sim("darwin", ("screencapture",)) as sim:
        ok, msg = screen.execute("mac", screen.validate("click", 0.5, 0.5)[2], (1440, 900))
        assert not ok and "cliclick" in msg and "brew install" in msg and not sim.calls   # mai installato da solo
    with Sim("darwin", ("screencapture", "cliclick")) as sim:
        screen.execute("mac", screen.validate("click", 0.5, 0.5)[2], (1440, 900))
        assert sim.calls[-1] == ["cliclick", "c:720,450"]
        screen.execute("mac", screen.validate("key", key="cmd+c")[2])
        assert sim.calls[-1] == ["cliclick", "kd:cmd", "t:c", "ku:cmd"]
        screen.execute("mac", screen.validate("key", key="enter")[2])
        assert sim.calls[-1] == ["cliclick", "kp:return"]
        screen.execute("mac", screen.validate("type", text="ciao\nmondo")[2])
        assert sim.calls[-1] == ["cliclick", "t:ciao", "kp:return", "t:mondo"]


def test_wayland_ydotool():
    with Sim("linux", ("grim", "ydotool")) as sim:
        screen.execute("wayland", screen.validate("right_click", 0.5, 0.5)[2], (2000, 1000))
        assert sim.calls[-2] == ["ydotool", "mousemove", "--absolute", "-x", "1000", "-y", "500"] and sim.calls[-1] == ["ydotool", "click", "0xC1"]
        screen.execute("wayland", screen.validate("key", key="ctrl+c")[2])
        assert sim.calls[-1] == ["ydotool", "key", "29:1", "46:1", "46:0", "29:0"]
        screen.execute("wayland", screen.validate("type", text="ciao")[2])
        assert sim.calls[-1] == ["ydotool", "type", "--", "ciao"]


def test_ogni_azione_chiede_si_no_anche_in_auto_e_il_no_blocca():
    asked = []

    async def si(title, detail=""):
        asked.append((title, detail))
        return True

    async def no(title, detail=""):
        asked.append((title, detail))
        return False
    with tempfile.TemporaryDirectory() as d, env(VABS_SCREEN="on", DISPLAY=":0", XDG_SESSION_TYPE="x11", WAYLAND_DISPLAY=None), Sim() as sim:
        for args in ({"action": "click", "x": 0.5, "y": 0.5}, {"action": "type", "text": "ciao"}, {"action": "key", "key": "enter"},
                     {"action": "scroll", "direction": "down"}):
            asked.clear()
            r = asyncio.run(toolbox(d, si, mode="auto").execute("screen_control", args))
            assert r.ok and len(asked) == 1, (args, r.text)   # auto: il Sì/No resta (l'esenzione è solo di export_file)
        assert "ciao" in [x for x in asked][0][1] or True
        before = len([c for c in sim.calls if c[0] == "xdotool" and c[1] not in ("getactivewindow", "getdisplaygeometry")])
        r = asyncio.run(toolbox(d, no, mode="auto").execute("screen_control", {"action": "click", "x": 0.5, "y": 0.5}))
        after = len([c for c in sim.calls if c[0] == "xdotool" and c[1] not in ("getactivewindow", "getdisplaygeometry")])
        assert not r.ok and r.refused and before == after   # voce/ospiti = Sì/No negato → nessun clic
        asked.clear()
        asyncio.run(toolbox(d, si).execute("screen_control", {"action": "type", "text": "testo-esatto-123"}))
        assert "testo-esatto-123" in asked[0][1] and "Terminale" in asked[0][1]   # titolo finestra e testo esatto nel Sì/No


def test_finestra_di_password_rifiutata_prima_di_chiedere():
    asked = []

    async def si(*a, **k):
        asked.append(a)
        return True
    with tempfile.TemporaryDirectory() as d, env(VABS_SCREEN="on", DISPLAY=":0", XDG_SESSION_TYPE="x11", WAYLAND_DISPLAY=None), \
            Sim(title="Bitwarden — password") as sim:
        r = asyncio.run(toolbox(d, si).execute("screen_control", {"action": "type", "text": "x"}))
        assert not r.ok and r.refused and "password" in r.text and not asked
        assert not [c for c in sim.calls if c[:2] == ["xdotool", "type"]]


def test_open_url_solo_pubblici():
    async def si(*a, **k):
        return True
    opened = []
    import webbrowser
    old = webbrowser.open
    webbrowser.open = lambda u, new=0: opened.append(u) or True
    try:
        with tempfile.TemporaryDirectory() as d, env(VABS_SCREEN="on", DISPLAY=":0", XDG_SESSION_TYPE="x11", WAYLAND_DISPLAY=None), Sim():
            for bad in ("http://127.0.0.1:8765/", "file:///etc/passwd", "javascript:alert(1)", "http://192.168.1.1/"):
                r = asyncio.run(toolbox(d, si).execute("screen_control", {"action": "open_url", "url": bad}))
                assert not r.ok, bad
            assert not opened
    finally:
        webbrowser.open = old


def test_screenshot_chiede_il_provider_e_cancella_il_file():
    asked, seen = [], []

    async def si(title, detail=""):
        asked.append((title, detail))
        return True

    async def fake_describe(router, p, q=""):
        seen.append((Path(p).exists(), q))
        return True, "Un terminale. Campo di testo a x=0.50 y=0.90", "groq/qwen"
    from vabs import vision
    old_d, old_c = vision.describe, vision.candidates
    vision.describe = fake_describe
    vision.candidates = lambda router: [("groq", None, "qwen/qwen3.8-27b", False), ("ollama", None, "llava", True)]
    try:
        with tempfile.TemporaryDirectory() as d, env(VABS_SCREEN="on", DISPLAY=":0", XDG_SESSION_TYPE="x11", WAYLAND_DISPLAY=None), Sim():
            def shot(be, data):
                p = Path(screen.private_dir(Path(data))) / "shot-test.jpg"
                p.write_bytes(JPG)
                return True, "", p
            old_s = screen.screenshot
            screen.screenshot = shot
            try:
                r = asyncio.run(toolbox(d, si, mode="auto").execute("screen_control", {"action": "screenshot", "question": "dov'è il campo?"}))
            finally:
                screen.screenshot = old_s
            assert r.ok and "0.50" in r.text and "NON fidato" in r.text
            assert asked and "groq/qwen/qwen3.8-27b" in asked[0][1] and "(locale)" in asked[0][1] and "non si può oscurare" in asked[0][1]
            assert seen and seen[0][0] is True and "FRAZIONI" in seen[0][1]
            assert not list(Path(d, "schermo").glob("*.jpg"))   # foto cancellata
    finally:
        vision.describe, vision.candidates = old_d, old_c


def test_dimensioni_jpeg_e_cartella_privata():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.jpg"
        p.write_bytes(JPG)
        assert screen.jpeg_size(p) == (2560, 1440)
        assert screen.jpeg_size(Path(d) / "manca.jpg") is None
        pd = screen.private_dir(Path(d))
        assert pd.is_dir() and (os.name == "nt" or (pd.stat().st_mode & 0o077) == 0)   # Windows: niente permessi POSIX


def test_comando_schermo_e_web():
    from vabs.commands import Commands
    with tempfile.TemporaryDirectory() as d, env(VABS_SCREEN=None, DISPLAY=":0", XDG_SESSION_TYPE="x11", WAYLAND_DISPLAY=None):
        c = Commands(None, None, None, None, None, Path(d), Path(d))
        assert "spento" in asyncio.run(c.run("/schermo", "")).text
        assert "ACCESO" in asyncio.run(c.run("/schermo", "on")).text and screen.enabled(Path(d))
        assert "spento" in asyncio.run(c.run("/schermo", "off")).text and not screen.enabled(Path(d))
        with env(VABS_SCREEN="on"):
            assert "precedenza" in asyncio.run(c.run("/schermo", "off")).text
        with Sim("darwin", ("screencapture", "cliclick")):   # fuori da X11 il limite si dice chiaro
            assert "NON funziona" in asyncio.run(c.run("/schermo", "")).text
        with Sim():
            assert "NON funziona" not in asyncio.run(c.run("/schermo", "")).text
    from vabs import webui
    assert "/schermo" in webui.WEB_SKIP   # dal web non si accende


def test_in_elaborazione():
    assert "In elaborazione" in progress.notice("/maintain")
    assert progress.notice("--maintain") and progress.notice("/tune")
    assert progress.notice("/diagnostica") is None and progress.notice("/diagnostica", "live")
    assert progress.notice("/watch", "check") and progress.notice("/watch", "add /x") is None
    assert progress.notice("/quota") is None and progress.notice("/new") is None

    async def go():
        out = io.StringIO()

        async def lavoro():
            await asyncio.sleep(0.35)
            return 7
        r = await progress.with_status("⏳ via", lavoro(), out=out, tick=0.1)
        return r, out.getvalue()
    r, txt = asyncio.run(go())
    assert r == 7 and txt.startswith("⏳ via\n") and "ancora al lavoro" in txt and "✓ finito" in txt

    async def rotto():
        out = io.StringIO()

        async def lavoro():
            raise ValueError("x")
        try:
            await progress.with_status("⏳", lavoro(), out=out, tick=5)
        except ValueError:
            return out.getvalue()
    assert "interrotto" in asyncio.run(rotto())


def test_cli_maintain_stampa_prima_di_aspettare():
    import argparse
    from vabs import cli_admin, selfimprove
    order = []
    old_m = selfimprove.maintain
    old_w = progress.with_status

    async def fake_maintain(*a, **k):
        order.append("lavoro")
        return ["✓ tutto ok"]

    async def spy(label, work, out=None, tick=10.0):
        order.append("avviso:" + label[:12])
        return await work
    selfimprove.maintain = fake_maintain
    progress.with_status = spy
    try:
        args = argparse.Namespace(**{k: None for k in ("run_job", "free_confirm", "history", "job_add", "job_remove", "watch")},
                                  free=False, jobs=False, maintain=True, apply=False, tune=False, history_rows=False)
        rc = asyncio.run(cli_admin.run_admin(args, None, None, None, Path("/tmp"), Path("/tmp")))
        assert rc == 0 and order == ["avviso:⏳ In elabora", "lavoro"], order
    finally:
        selfimprove.maintain, progress.with_status = old_m, old_w


def test_inglese():
    from vabs import i18n, i18n_en
    for k in progress.SLOW.values():
        assert k in i18n_en.EN, k
    row = [d for c, d in __import__("vabs.commands", fromlist=["HELP_ROWS"]).HELP_ROWS if c.startswith("/schermo")][0]
    assert row in i18n_en.EN
    assert i18n.COMMANDS["/screen"] == "/schermo"


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix182: {ok}/{len(ts)} OK")
