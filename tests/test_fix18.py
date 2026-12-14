"""
Test fix18: escalation a Claude Code (vabs/escalate.py) per le richieste troppo difficili. Usa un `claude` FINTO
(script Python che emette stream-json come `claude -p --output-format stream-json`): niente rete, niente abbonamento.
Esecuzione:   python -m tests.test_fix18
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_step11 import FakeRouter, env, run, yes  # noqa: E402  (installa gli stub di openai/httpx)

from vabs.agent import UI, Agent  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.escalate import DENY_TOOLS, TOOL_NAME, ClaudeBridge, child_env, is_hard  # noqa: E402
from vabs.sessions import SessionStore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402

FAKE = r'''#!{py}
import json, os, sys, time
rec = {{"argv": sys.argv[1:], "stdin": sys.stdin.read(), "cwd": os.getcwd(), "groq": os.getenv("GROQ_API_KEY"), "path": bool(os.getenv("PATH"))}}
open({out!r}, "w").write(json.dumps(rec))
mode = {mode!r}
if mode == "sleep":
    open({out!r} + ".pid", "w").write(str(os.getpid()))
    time.sleep(60)
if mode == "fail":
    sys.stderr.write("Invalid API key · Please run /login\n"); sys.exit(1)
def p(o): print(json.dumps(o), flush=True)
p({{"type": "system", "subtype": "init"}})
p({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": "Analizzo il progetto."}}]}}}})
p({{"type": "assistant", "message": {{"content": [{{"type": "tool_use", "name": "Edit", "input": {{"file_path": "a.py"}}}}]}}}})
p({{"type": "user", "message": {{"content": [{{"type": "tool_result", "content": "ok"}}]}}}})
p({{"type": "result", "subtype": "success", "is_error": False, "num_turns": 3, "total_cost_usd": 0.01, "result": "Fatto: corretto a.py, test verdi."}})
'''


class RecUI(UI):
    def __init__(self) -> None:
        self.notices: list[str] = []
        self.texts: list[str] = []

    def notice(self, message: str) -> None:
        self.notices.append(message)

    def text(self, delta: str) -> None:
        self.texts.append(delta)


def fake_claude(root: Path, mode: str = "ok") -> tuple[str, Path]:
    out = root / f"claude_{mode}.json"
    f = root / f"claude_{mode}"
    f.write_text(FAKE.format(py=sys.executable, out=str(out), mode=mode), encoding="utf-8")
    f.chmod(0o755)
    return str(f), out


def _agent(e, scripts, mode="ok", **kw):
    binary, out = fake_claude(e.root, mode)
    br = ClaudeBridge(e.data, e.root / "logs" / "claude.jsonl", binary=binary)
    fr = FakeRouter(scripts)
    store = SessionStore(e.data)
    tb = ToolBox(e.work, AgentIgnore(e.work), yes, router=None, free=e.free, data=e.data)
    ui = RecUI()
    ag = Agent(fr, tb, ui, e.work, free=e.free, store=store, session=store.new(e.work), pivot_log=e.root / "piv.jsonl",
               claude=br, **kw)
    return ag, fr, ui, br, out


# ---------------------------------------------------------------------- unità
def test_is_hard_heuristic():
    assert is_hard("fai un refactoring di tutto il modulo agent") and "refactoring" in is_hard("fai un refactoring del modulo agent")
    assert is_hard("riscrivi il progetto da zero in modo pulito")
    assert is_hard("chiedi a claude di sistemare i test") == "l'hai chiesto tu"
    assert is_hard("parola " * 200).startswith("richiesta lunga")
    for easy in ("ciao", "leggi main.py", "che ore sono?", "refactoring?", "correggi l'errore di battitura in README"):
        assert is_hard(easy) == "", easy


def test_child_env_drops_vabs_keys_but_keeps_claude_login():
    with mock.patch.dict(os.environ, {"GROQ_API_KEY": "gsk_x", "GEMINI_API_KEYS": "a,b", "GITHUB_MODELS_TOKEN": "t",
                                      "ANTHROPIC_API_KEY": "keep", "CLAUDE_CONFIG_DIR": "/c", "VABS_AUTOSTART": "1"}):
        e = child_env()
    assert "GROQ_API_KEY" not in e and "GEMINI_API_KEYS" not in e and "GITHUB_MODELS_TOKEN" not in e
    assert e["ANTHROPIC_API_KEY"] == "keep" and e["CLAUDE_CONFIG_DIR"] == "/c" and "PATH" in e and "VABS_AUTOSTART" not in e


def test_state_on_off_persists_and_env_override():
    tmp = Path(tempfile.mkdtemp())
    br = ClaudeBridge(tmp, None, binary=sys.executable)
    assert br.active
    br.set_enabled(False)
    assert not ClaudeBridge(tmp, None, binary=sys.executable).active
    ClaudeBridge(tmp, None, binary=sys.executable).set_enabled(True)
    with mock.patch.dict(os.environ, {"VABS_CLAUDE": "off"}):
        assert not ClaudeBridge(tmp, None, binary=sys.executable).active
    assert not ClaudeBridge(tmp, None, binary=str(tmp / "manca")).available


# ---------------------------------------------------------------------- agente


def test_diagnostica_reports_claude_without_calling_it():
    """Stato e comandi del cervello con l'accesso consentito (la politica di accesso è in test_fix127)."""
    from unittest import mock as _mock
    from vabs import claude_access as _ca
    with _mock.patch.object(_ca, "SUBSCRIPTION_LOGIN_ALLOWED", True):
        _test_diagnostica_reports_claude_without_calling_it_impl()


def _test_diagnostica_reports_claude_without_calling_it_impl():
    from vabs import diagnostics
    tmp = Path(tempfile.mkdtemp())
    with mock.patch.dict(os.environ, {"VABS_CLAUDE_BIN": str(tmp / "manca")}):
        assert diagnostics.check_claude(tmp)[0].level == diagnostics.WARN
        ClaudeBridge(tmp).set_enabled(False)
        assert diagnostics.check_claude(tmp)[0].level == diagnostics.OK
    with mock.patch.dict(os.environ, {"VABS_CLAUDE_BIN": sys.executable}):
        ClaudeBridge(tmp).set_enabled(True)
        c = diagnostics.check_claude(tmp)[0]
        assert c.level == diagnostics.OK and "acceso" in c.msg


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


def test_legacy_bridge_never_runs_claude():
    """fix92 (audit): il vecchio ponte avviava claude con --dangerously-skip-permissions. Ora non parte mai: senza
    cervello (core) le richieste difficili restano ai gratuiti, e run() rifiuta senza avviare processi."""
    with env() as e:
        e.free.attest("groq")
        ag, fr, ui, br, out = _agent(e, [{"text": "risposta dei gratuiti", "calls": []}])
        run(ag.run_turn("fai un refactoring di tutto il progetto separando i moduli"))
        assert not out.exists(), "il ponte legacy ha avviato claude"
        res = run(br.run("x", e.work, RecUI()))
        assert not res.ok and "disattivato" in res.text and not out.exists()

if __name__ == "__main__":
    sys.exit(main())
