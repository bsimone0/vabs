"""
test_fix79 — utente: «/new e /clear devono essere lo stesso comando»: nella TUI /new non puliva lo schermo
(andava a commands.py). Ora TUI, interfaccia classica e app web: /new = /clear = chat nuova + schermo pulito. Niente rete.
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import main  # noqa: E402
from vabs import tui, webui  # noqa: E402


def test_stesso_ramo_ovunque():
    t = inspect.getsource(tui)
    i = t.index('cmd in ("/clear", "/new"):   # stesso comando')
    assert "w.clear()" in t[i:i + 500] and "self.agent.clear()" in t[i:i + 500]
    m = inspect.getsource(main)
    j = m.index('cmd in ("/clear", "/new"):   # stesso comando')
    assert "console.clear()" in m[j:j + 300] and "agent.clear()" in m[j:j + 300]
    w = inspect.getsource(webui.WebServer._command)
    assert '("/clear", "/new")' in w and 'push("cleared")' in w


if __name__ == "__main__":
    test_stesso_ramo_ovunque()
    print("test_fix79: 1/1 test superati")
