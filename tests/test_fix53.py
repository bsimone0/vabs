"""
test_fix53 — collaudo automatico (D5): un comando bash che legge fuori dalla cartella di lavoro
(es. `wc -l /etc/passwd`, anche di Claude) non è più automatico: chiede conferma finché non c'è /allow-outside.
Esclusi l'eseguibile stesso, /dev e la cartella temporanea. E1: le deleghe di Claude (processo MCP) restano nella
richiesta dell'utente, così «annulla l'ultima modifica» toglie TUTTO quello che la richiesta ha cambiato. Niente rete.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import mcp_server, undo  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.safety import classify_command  # noqa: E402


def _guard(allow: bool = False) -> tuple[AgentIgnore, Path]:
    root = Path(tempfile.mkdtemp(prefix="fix53-"))
    return AgentIgnore(root, allow_outside_read=allow), root


def test_outside_read_needs_confirm():
    g, root = _guard()
    r = classify_command("wc -l /etc/passwd", "normal", root, g)
    assert r.level == "confirm", (r.level, r.reasons)
    assert any("allow-outside" in x for x in r.reasons)
    assert g.outside_paths("cat ~/.bashrc | head", root) == ["~/.bashrc"]


def test_inside_and_exempt_paths_stay_auto():
    g, root = _guard()
    (root / "a.txt").write_text("x")
    assert g.outside_paths(f"cat {root.as_posix()}/a.txt 2>/dev/null", root) == []
    if os.name == "nt":   # fix230: i percorsi con lettera di unità escono dalla cartella
        assert g.outside_paths("cat C:/Windows/win.ini", root) == ["C:/Windows/win.ini"]
    if os.name != "nt":   # su Windows non c'è gabbia: ogni comando chiede comunque conferma
        assert g.outside_paths("/usr/bin/python3 a.txt", root) == []
    if os.name == "nt":   # percorsi di Windows e di Git Bash fuori dal progetto: restano «fuori»
        assert g.outside_paths('cat "C:\\Windows\\win.ini"', root) and g.outside_paths("cat /c/Users/x/segreto.txt", root)
    assert g.outside_paths(f"ls {tempfile.gettempdir()}", root) == []
    assert classify_command("cat a.txt", "normal", root, g).level == "auto"


def test_allow_outside_lifts_check():
    g, root = _guard(allow=True)
    assert g.outside_paths("wc -l /etc/passwd", root) == []
    assert classify_command("wc -l /etc/passwd", "normal", root, g).level == "auto"


def test_second_command_in_chain_checked():
    g, root = _guard()
    assert g.outside_paths("ls && cat /etc/hostname", root) == ["/etc/hostname"]
    assert g.outside_paths("grep -r x ../..", root) == ["../.."]  # root è in /tmp: ../.. esce dalla temp


def test_input_redirect_checked():
    """D5: `wc -l < /etc/passwd` passava (il < azzerava «primo token = comando»)."""
    g, root = _guard()
    assert g.outside_paths("wc -l < /etc/passwd", root) == ["/etc/passwd"]
    assert g.outside_paths("wc -l </etc/passwd", root) == ["/etc/passwd"]
    assert g.outside_paths("cat a | /usr/bin/wc && sleep 1 & /bin/true", root) == []


def test_undo_takes_whole_request_with_delegations():
    with env() as e:
        (e.work / "a.txt").write_text("uno\n")
        ag, fr, tb = _agent(e, None)
        undo.begin_turn(e.work, "richiesta dell'utente")       # processo principale (TUI/core)
        run(tb.execute("edit_file", {"path": "a.txt", "old_str": "uno", "new_str": "due"}))
        undo._TURN.clear()                                      # come il processo MCP: niente memoria condivisa
        sub, _, tb2 = _agent(e, None, [{"text": "ok"}])
        sub.delegated = True
        run(sub.run_turn("aggiorna STATO.md"))                  # delega: NON apre una richiesta nuova
        run(tb2.execute("write_file", {"path": "STATO.md", "content": "x"}))
        run(ag.run_turn("annulla l'ultima modifica"))
        assert (e.work / "a.txt").read_text() == "uno\n", "annulla deve togliere anche la modifica prima della delega"
        assert not (e.work / "STATO.md").exists()


def test_claude_can_remember_preference():
    import asyncio

    from types import SimpleNamespace
    from vabs.sanitizer import Sanitizer
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        team = mcp_server.Team(tmp, home=tmp, data=tmp / "data")
        san = Sanitizer(env_files=[])
        team.router, team.free, team.san = SimpleNamespace(sanitizer=san), None, san
        out = asyncio.run(team.ricorda("nomi delle variabili in inglese"))
        assert out.startswith("OK"), out
        assert "- nomi delle variabili in inglese" in (tmp / "VABS.md").read_text()
        assert "ricorda" in [t["name"] for t in mcp_server.TOOLS]
        assert asyncio.run(team.ricorda("x" * 400)).startswith("ERRORE")


def test_scheduled_job_can_read_web_in_strict():
    import asyncio
    from vabs.tools import ToolBox
    asked: list = []

    async def deny(title, detail):
        asked.append(title)
        return False
    g, root = _guard()
    tb = ToolBox(root, g, deny, mode="strict", unattended=True)
    assert asyncio.run(tb._web_gate("cerca: x")) is not None and asked       # senza permesso: rifiutato
    asked.clear()
    tb.web_ok = True                                                          # come cli_admin.run_job
    assert asyncio.run(tb._web_gate("cerca: x")) is None and not asked
    src = (Path(__file__).resolve().parent.parent / "vabs" / "cli_admin.py").read_text()
    assert "toolbox.web_ok = True" in src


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


def test_fix234_nome_utente_di_mac_e_windows_e_password_con_spazi():
    """Revisione Grok: /Users/<nome> e C:\\Users\\<nome> partivano in chiaro; delle password con spazi solo la 1ª parola."""
    from vabs.sanitizer import Sanitizer
    for text in ("/home/alice/p/a.py", "/Users/alice/p/a.py", "C:\\Users\\alice\\p", "C:/Users/alice/p",
                 'c:\\users\\alice', '{"p": "C:\\\\Users\\\\alice\\\\x"}', "C:\\Users\\Mario Alice\\Desktop\\x",
                 'password="alice is the real secret"', "PASSWORD: 'x alice y z'", '{"api_key": "abc alice def"}'):
        s = Sanitizer(env_files=())
        red = s.redact(text)
        assert "alice" not in red.lower() and s.restore(red) == text, (text, red)
    s = Sanitizer(env_files=())
    for text in ("GET /users/123/posts", "ls /home/ e poi", 'token = "$TOKEN_FROM_ENV"'):
        assert s.redact(text) == text, s.redact(text)
    assert s.redact("/home/bob and /tmp/x").endswith("] and /tmp/x")


if __name__ == "__main__":
    sys.exit(main())
