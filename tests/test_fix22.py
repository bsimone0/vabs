"""
test_fix22 — F0 bug app web: l'app installata si aggiorna (versione dei file, riconnessione al ritorno in primo piano)
e i comandi / dal web hanno /help e output leggibile sul telefono (tabelle → schede). Niente rete.
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix20 import ahandle, make  # noqa: E402  (installa anche gli stub)
from tests.test_step11 import run  # noqa: E402

from vabs import webui  # noqa: E402
from vabs.commands import CmdResult  # noqa: E402

STATIC = webui.STATIC


def test_version_substituted_in_index_and_sw():
    async def go():
        srv, _ = make()
        assert len(srv.version) == 10 and srv.version == webui.static_version()
        for path in ("/", "/sw.js"):
            st, _, body = await ahandle(srv, "GET", path)
            assert st == "200 OK" and webui.VER_MARK not in body and srv.version.encode() in body, path
        cookie = f"{webui.COOKIE}={srv.new_session()}"
        st, _, d = await ahandle(srv, "GET", "/api/events?since=0&wait=0", cookie=cookie)
        assert d["ver"] == srv.version
    run(go())


def test_sw_cache_is_versioned():
    sw = (STATIC / "sw.js").read_text()
    assert '"vabs-__VABS_VER__"' in sw and "vabs-v1" not in sw


def test_client_reconnects_and_reloads():
    js = (STATIC / "index.html").read_text()
    for needle in ('const VER = "__VABS_VER__"', "AbortController", 'addEventListener("visibilitychange", wake)',
                   'addEventListener("online", wake)', "location.reload()", "sessionStorage.reloadedFor", "r.update()"):
        assert needle in js, needle


def test_webify_tables_to_cards():
    h = f"{'SLOT':<44} {'STATO / RICARICA':<38} {'OGGI':<28} ULTIMO MINUTO"
    r1 = f"{'gemini/x':<44} {'● pronto':<38} {'3 ric · ~12k tk':<28} 0 ric · ~0 tk"
    r2 = f"{'groq/nome-lunghissimo-che-sborda-dalla-colonna-slot':<44} {'⏳ ricarica tra 5 min':<38} {'1 ric':<28} 0 ric"
    out = webui.webify("\n".join([h, r1, r2, "", "Nota finale con  spazi  doppi."]))
    assert "**gemini/x**\n  stato / ricarica: ● pronto · oggi: 3 ric · ~12k tk · ultimo minuto: 0 ric · ~0 tk" in out
    assert "**groq/nome-lunghissimo-che-sborda-dalla-colonna-slot**\n  stato / ricarica: ⏳ ricarica tra 5 min · oggi: 1 ric" in out
    assert out.endswith("Nota finale con  spazi  doppi.") and "SLOT" not in out
    assert webui.webify("testo normale\nsenza tabelle") == "testo normale\nsenza tabelle"


def test_help_and_formatted_commands_from_web():
    class Cmds:
        async def run(self, cmd, rest):
            if cmd == "/quota":
                return CmdResult([f"{'SLOT':<10} {'STATO':<10} {'OGGI':<8} MIN", f"{'a/b':<10} {'pronto':<10} {'1 ric':<8} 0"])
            return None

    async def go():
        srv, _ = make()
        srv.commands = Cmds()
        cookie = f"{webui.COOKIE}={srv.new_session()}"
        for line in ("/help", "/quota", "/boh"):
            await ahandle(srv, "POST", "/api/send", {"text": line}, cookie=cookie)
            await srv.task
        outs = [e["text"] for e in srv.hub.events if e["type"] == "command"]
        assert outs[0].startswith("**Comandi**") and "`/quota [riprova]`" in outs[0] and "/voice" not in outs[0] and "/copy" not in outs[0]
        assert outs[1] == "**a/b**\n  stato: pronto · oggi: 1 ric · min: 0"
        assert outs[2] == "comando sconosciuto — /help"
    run(go())



def test_suggest_filters_as_you_type():
    from vabs.commands import CORE_ROWS, HELP_ROWS, suggest
    rows = CORE_ROWS + HELP_ROWS
    assert len(suggest("/", rows, 99)) == len(rows)
    q = suggest("/q", rows)
    assert [r[0].split()[0] for r in q] == ["/quit", "/quota"] and all(r[1] for r in q)
    assert suggest("/quo", rows)[0][0].startswith("/quota") and len(suggest("/quo", rows)) == 1
    assert suggest("/quota ", rows) == [] and suggest("ciao", rows) == [] and suggest("/zzz", rows) == []


def test_web_commands_api():
    async def go():
        srv, _ = make()
        st, _, d = await ahandle(srv, "GET", "/api/commands")
        assert st.startswith("401")
        st, _, d = await ahandle(srv, "GET", "/api/commands", cookie=f"{webui.COOKIE}={srv.new_session()}")
        names = [x["c"].split()[0] for x in d["commands"]]
        assert "/help" in names and "/quota" in names and "/voice" not in names and "/quit" not in names
    run(go())
    js = (STATIC / "index.html").read_text()
    for needle in ('id="sug"', "function paintSug", '"/api/commands"', 'e.key === "Tab"'):
        assert needle in js, needle


def test_tui_suggest_bar_and_tab():
    from textual.app import App
    from textual.widgets import Static
    from vabs import tui

    class Mini(App):
        CSS = "#suggest { display: none; }"
        def compose(self):
            yield Static("", id="suggest")
            yield tui.PromptInput(id="prompt")
        on_input_changed = tui.VabsApp.on_input_changed

    async def go():
        app = Mini()
        async with app.run_test() as pilot:
            box = app.query_one("#suggest", Static)
            assert not box.display
            await pilot.press("slash", "q", "u", "o")
            await pilot.pause()
            assert box.display and "/quota" in str(box.render())
            await pilot.press("tab")
            await pilot.pause()
            assert app.query_one("#prompt").value == "/quota " and not box.display
    run(go())
    assert tui.suggest_text("ciao") is None and "/clear" in tui.suggest_text("/cl").plain



def test_wake_phrase_on_phone():
    from vabs import wakeword
    assert wakeword.DEFAULT_PHRASE == "agente svegliati"

    async def go():
        srv, _ = make()
        srv.wake_phrase = "agente svegliati"
        _, _, d = await ahandle(srv, "GET", "/api/commands", cookie=f"{webui.COOKIE}={srv.new_session()}")
        assert d["wake"] == "agente svegliati"
    run(go())
    js = (STATIC / "index.html").read_text()
    for needle in ('id="wake"', "function wakeStart", "wrec.continuous = true", "!online", "document.hidden ? wakeStop() : wakeStart()"):
        assert needle in js, needle



def test_old_env_names_still_work():
    import os
    from vabs import compat_env
    os.environ.pop("VABS_PROVA_X", None)
    os.environ["JARVIS_PROVA_X"] = "1"
    compat_env()
    assert os.environ["VABS_PROVA_X"] == "1"
    os.environ["JARVIS_PROVA_X"] = "2"
    compat_env()   # il nome nuovo, se c'è, vince
    assert os.environ["VABS_PROVA_X"] == "1"


def test_data_dir_moves_from_old_name():
    import os
    import tempfile
    from unittest import mock
    from vabs import config
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
        (Path(d) / "jarvis" / "sessions").mkdir(parents=True)
        (Path(d) / "jarvis" / "web_token").write_text("t")
        nd = config.data_dir()
        assert nd == Path(d) / "vabs" and (nd / "web_token").read_text() == "t" and (Path(d) / "jarvis").is_symlink()
        assert config.data_dir() == nd   # seconda volta: niente da fare


def test_migrate_old_units():
    import os
    import tempfile
    from types import SimpleNamespace
    from unittest import mock
    from vabs import autostart, migrate, scheduler, wakeword
    with tempfile.TemporaryDirectory() as d:
        cfg, data, home = Path(d) / "cfg", Path(d) / "data", Path(d) / "home"
        ud, ad = cfg / "systemd" / "user", cfg / "autostart"
        ud.mkdir(parents=True); ad.mkdir(parents=True); data.mkdir(); home.mkdir()
        (ud / "jarvis-web.service").write_text("ExecStart=py main.py --web --web-port 9999 --web-idle 30 --dir /casa\n")
        (ud / "jarvis-web.socket").write_text("x")
        (ud / "jarvis-job-notte.timer").write_text("x")
        scheduler.JobStore(data).add(scheduler.Job(name="boot", schedule="boot", prompt="x"))   # senza timer: deve restare spento
        (ad / "jarvis-wake.desktop").write_text("x")
        wakeword.save_conf(data, {"phrase": "jarvis avvia"})
        calls = []

        def run(cmd, **k):
            calls.append(cmd)
            return SimpleNamespace(returncode=0, stdout="enabled\n" if "is-enabled" in cmd else "", stderr="")
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(cfg), "VABS_DESKTOP_DIR": str(Path(d) / "desk")}), \
             mock.patch.object(scheduler, "install", return_value=["ok"]) as inst:
            out: list[str] = []
            rc = migrate.migrate(home, data, Path("/w"), run=run, out=out.append)
        assert rc == 0, out
        assert not list(ud.glob("jarvis-*")) and not (ad / "jarvis-wake.desktop").exists()
        assert ["systemctl", "--user", "disable", "--now", "jarvis-web.socket"] in calls
        assert "--web-port 9999" in (ud / "vabs-web.service").read_text() and "--dir /casa" in (ud / "vabs-web.service").read_text()
        assert ["systemctl", "--user", "enable", "--now", "vabs-web.socket"] in calls
        assert wakeword.load_conf(data)["phrase"] == "agente svegliati"
        assert not (ud / "vabs-wake.service").exists()   # l'avvio vocale non era acceso (manca il suo servizio): resta spento
        assert inst.call_count == 0   # «boot» non aveva un timer e «notte» non è nello store: niente si riaccende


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
