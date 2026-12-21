"""
test_fix94 — verifica d'integrazione reale 2026-12-09: Claude Code approvava da solo Bash «di sola lettura» (cat, head, grep,
ls) e Read dentro la cartella, senza chiamare il permesso MCP di V.A.B.S → giravano sull'host fuori dalla sandbox. Ora il
cervello parte con regole «ask» che obbligano a passare SEMPRE da core.decide(). Niente rete: si controlla l'avvio.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from vabs import clicheck, core  # noqa: E402


def test_argv_obbliga_a_chiedere_sempre():
    a = core.ClaudeCore(Path(tempfile.mkdtemp()), binary="claude").argv()
    st = json.loads(a[a.index("--settings") + 1])
    ask = set(st["permissions"]["ask"])
    assert {"Bash", "Read", "Edit", "Write"} <= ask and {"Glob", "Grep", "NotebookEdit", "MultiEdit"} <= ask
    assert st["permissions"]["disableBypassPermissionsMode"] == "disable"
    assert a[a.index("--permission-mode") + 1] == "default" and a[a.index("--permission-prompt-tool") + 1] == core.PERM_TOOL
    assert "--dangerously-skip-permissions" not in a and "bypassPermissions" not in a
    assert a[a.index("--setting-sources") + 1] == ""          # niente regole allow/hook del progetto
    assert set(core.BUILTIN_TOOLS.split(",")) <= ask | {"Task"}  # ogni strumento abilitato è coperto (Task: i suoi passano da qui)


def test_controllo_avvio_esige_settings():
    assert "--settings" in clicheck.FLAGS and "--permission-prompt-tool" in clicheck.FLAGS


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests_:
        t()
    print(f"test_fix94: {len(tests_)}/{len(tests_)} OK")
