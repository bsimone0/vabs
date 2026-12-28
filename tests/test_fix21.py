"""
Test fix21: niente avvio automatico. V.A.B.S web su richiesta (socket systemd + spegnimento per inattività),
collegamento sul desktop, avvio vocale configurabile e leggero (vabs/wakeword.py: filtro di energia, grammatica ristretta).
Esecuzione:   python -m tests.test_fix21
"""
from __future__ import annotations

import json
import os
import socket
import struct
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_step11 import run  # noqa: E402  (installa gli stub di openai/httpx)

from vabs import autostart, webui, wakeword  # noqa: E402
from tests import come_linux   # noqa: E402

PROJECT = Path(__file__).resolve().parent.parent


def frame(level: int) -> bytes:
    n = wakeword.CHUNK // 2
    return struct.pack(f"<{n}h", *([level, -level] * (n // 2)))


def test_normalize_and_match():
    assert wakeword.normalize("  Agènte, SVEGLIATI! ") == "agente svegliati"
    assert wakeword.matches("ok agente svegliati adesso", "Agente svegliati")
    assert not wakeword.matches("agente", "agente svegliati")
    assert not wakeword.matches("anything", "")
    g = json.loads(wakeword.grammar("Ehi Agente"))
    assert g[0] == "ehi agente" and "[unk]" in g


def test_silence_is_never_analyzed():
    quiet = [frame(10)] * 200
    assert list(wakeword.utterances(quiet)) == []          # niente riconoscimento sul silenzio


def test_utterance_grouping_with_preroll():
    seq = [frame(10)] * 5 + [frame(3000)] * 4 + [frame(10)] * (wakeword.HANG + 3) + [frame(3000)] * 2
    utts = list(wakeword.utterances(seq))
    assert len(utts) == 2
    assert len(utts[0]) == wakeword.PREROLL + 4 + wakeword.HANG
    assert len(wakeword.utterances.__doc__) > 0


def test_listen_launches_once_with_cooldown():
    launched = []
    with tempfile.TemporaryDirectory() as d:
        wakeword.save_conf(Path(d), {"phrase": "agente svegliati"})
        heard = iter(["agente svegliati", "agente svegliati", "altro"])
        with mock.patch.object(wakeword, "recognize", side_effect=lambda m, p, c, esche=None: next(heard) if esche is None else p):   # fix273: il secondo ascolto (con le esche) conferma
            seq = ([frame(3000)] * 3 + [frame(10)] * wakeword.HANG) * 3
            wakeword.listen(Path(d), lambda: launched.append(1), frames=iter(seq), model=object(), out=lambda *_: None)
    assert launched == [1]                                   # seconda volta in cooldown, terza non corrisponde


@come_linux
@mock.patch("vabs.voice.unavailable_reason", lambda version=None: None)   # meccanica, non la politica 3.10 (test_fix114)
def test_wake_cli_phrase_and_unit():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        out: list[str] = []
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(d / "cfg")}):
            assert wakeword.cli(["frase", "vabs"], PROJECT, d, d, out=out.append) == 2      # una parola: rifiutata
            assert wakeword.cli(["frase", "ehi", "vabs"], PROJECT, d, d, out=out.append) == 0
            assert wakeword.load_conf(d)["phrase"] == "ehi vabs"
            calls = []
            fake = lambda cmd, **k: calls.append(cmd) or SimpleNamespace(returncode=0, stdout="", stderr="")
            sys.modules.setdefault("vosk", SimpleNamespace())
            with mock.patch.object(wakeword, "ensure_model", return_value=d):
                assert wakeword.cli(["on"], PROJECT, d, d, run=fake, out=out.append) == 0
            unit = wakeword.unit_path().read_text()
            assert "CPUQuota=15%" in unit and "MemoryMax=350M" in unit and "Nice=15" in unit and "[Install]" not in unit
            assert "-m vabs.wakeword run" in unit and "main.py" not in unit.split("ExecStart=")[1].split()[1]
            assert "vabs-wake.service" in wakeword.autostart_path().read_text()
            assert wakeword.cli(["off"], PROJECT, d, d, run=fake, out=out.append) == 0
            assert not wakeword.unit_path().exists() and not wakeword.autostart_path().exists()


def test_wakeword_is_free_and_offline():
    src = (PROJECT / "vabs" / "wakeword.py").read_text()
    assert "alphacephei.com/vosk/models" in src            # unico download: il modello, gratuito, una volta
    for bad in ("openai", "api_key", "httpx"):
        assert bad not in src


@come_linux
def test_desktop_shortcut():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        with mock.patch.dict(os.environ, {"VABS_DESKTOP_DIR": str(d / "Scrivania")}), \
             mock.patch.object(autostart, "find_terminal", return_value=("xterm", "-e")), \
             mock.patch.object(autostart.subprocess, "run"):
            lines = autostart.shortcut(PROJECT, d, d / "data")
        df = d / "Scrivania" / "vabs.desktop"
        assert lines[0].startswith("✓") and df.is_file() and os.access(df, os.X_OK)
        assert "Exec=xterm -e" in df.read_text() and (d / "data" / "launcher.sh").is_file()
        assert "--tui" in (d / "data" / "launcher.sh").read_text()


@come_linux
def test_launch_detached():
    with tempfile.TemporaryDirectory() as d:
        with mock.patch.object(autostart, "find_terminal", return_value=("xterm", "-e")), \
             mock.patch.object(autostart.subprocess, "Popen") as po:
            assert autostart.launch(PROJECT, Path(d), Path(d))
        assert po.call_args.kwargs["start_new_session"] is True


def test_systemd_socket_activation():
    ls = socket.socket()
    ls.bind(("127.0.0.1", 0))
    ls.listen()
    try:
        with mock.patch.dict(os.environ, {"LISTEN_PID": "1", "LISTEN_FDS": "1"}):
            assert webui.systemd_socket() is None              # PID diverso: non è per noi
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LISTEN_PID", None)
            assert webui.systemd_socket() is None

        async def go():
            srv = webui.WebServer("t", webui.WebUI(webui.Hub()), webui.Hub())
            port = await srv.start(sock=ls)
            assert port == ls.getsockname()[1]
            srv.server.close()
        run(go())
    finally:
        ls.close()


def test_idle_tracking():
    srv = webui.WebServer("t", webui.WebUI(webui.Hub()), webui.Hub())
    srv.last -= 3600
    assert srv.idle_for() > 3000
    srv.ui.pending["x"] = None                                 # conferma in attesa: mai «inattivo»
    assert srv.idle_for() == 0
    srv.ui.pending.clear()
    run(srv.handle(webui.Request("GET", "/api/ping", {}, b"")))
    assert srv.idle_for() < 5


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
