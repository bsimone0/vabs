"""
test_fix101 — audit V2: nella gabbia entra SOLO l'ambiente in allowlist (bwrap --clearenv + jail_env). Credenziali finte
(ANTHROPIC_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_MESSAGING_TOKEN, GITHUB_TOKEN…) non arrivano a: run_bash di V.A.B.S,
Bash di Claude (lanciatore python -m vabs.sandbox), sottoprocessi, processi in background, né ai comandi approvati fuori
gabbia (lanciatore --host). Il processo `claude` riceve solo ANTHROPIC_* (non più il token OAuth). Solo valori finti.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import salta_su_windows, solo_linux  # noqa: E402
__import__("tests")  # noqa: E402,F401
from vabs import core, sandbox  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402

FAKE = "VALOREFINTO101"
SECRETS = {"ANTHROPIC_API_KEY": "sk-ant-" + FAKE, "CLAUDE_CODE_OAUTH_TOKEN": "oat-" + FAKE,
           "CLAUDE_CODE_MESSAGING_TOKEN": "msg-" + FAKE, "ANTHROPIC_AUTH_TOKEN": "auth-" + FAKE,
           "GITHUB_TOKEN": "ghp_" + FAKE, "AWS_SECRET_ACCESS_KEY": "aws-" + FAKE, "MY_PASSWORD": "pw-" + FAKE,
           "CLAUDECODE": "1-" + FAKE, "CLAUDE_CODE_SESSION_ID": "sid-" + FAKE, "VABS_CORE_SOCK": "/run/x-" + FAKE}
KEEP = {"SSH_AUTH_SOCK": "/run/finto/ssh", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/finto/bus"}


def need_bwrap() -> None:
    if not sandbox.available():
        raise AssertionError("bubblewrap assente: prova obbligatoria non eseguibile")


def test_jail_env_allowlist():
    src = {**SECRETS, **KEEP, "PATH": "/usr/bin", "LANG": "it_IT.UTF-8", "LC_ALL": "C", "CARGO_HOME": "/c",
           "http_proxy": "http://p:3128", "DISPLAY": ":0", "RANDOM_APP_VAR": "x",
           "VABS_SANDBOX_ENV_ALLOW": "http_proxy:GITHUB_TOKEN:CLAUDE_X:DISPLAY:MY_SESSION:RANDOM_APP_VAR"}
    out = sandbox.jail_env(src)
    assert {"PATH", "LANG", "LC_ALL", "CARGO_HOME", "http_proxy", "RANDOM_APP_VAR"} <= set(out)
    for k in [*SECRETS, *KEEP, "DISPLAY", "VABS_SANDBOX_ENV_ALLOW"]:
        assert k not in out, k
    assert sandbox.jail_env({}) == {}   # variabili assenti: nessun errore


def test_host_env_drops_only_credentials():
    out = sandbox.host_env({**SECRETS, **KEEP, "PATH": "/usr/bin", "HOME": "/h"})
    assert not set(SECRETS) & set(out), set(SECRETS) & set(out)
    assert KEEP.items() <= out.items() and out["PATH"] == "/usr/bin"   # push via ssh-agent, systemctl --user


def _clean(text: str) -> None:
    assert FAKE not in text, [ln for ln in text.splitlines() if FAKE in ln]
    for k in SECRETS:
        assert f"{k}=" not in text, k


@solo_linux("gabbia bubblewrap (Linux)")
def test_wrap_real_bwrap_env():
    need_bwrap()
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, SECRETS):
        root = Path(d)
        cmd = "env; echo ---; python3 -c 'import os; print(sorted(os.environ))'; (env > bg.txt &) ; sleep 0.3; cat bg.txt"
        r = subprocess.run(sandbox.wrap(["bash", "-c", cmd], root, AgentIgnore(root)), capture_output=True, text=True,
                           timeout=60, cwd=root)
        assert r.returncode == 0, r.stderr
        _clean(r.stdout + r.stderr)
        assert "PATH=" in r.stdout and "VABS_SANDBOX_ACTIVE=1" in r.stdout and "TMPDIR=/tmp" in r.stdout


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_claude_bash_launcher_env():
    """Come il Bash di Claude: la shell di Claude (con le credenziali) esegue la riga di wrap_shell."""
    need_bwrap()
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        line = sandbox.wrap_shell("env; python3 -c 'import subprocess; subprocess.run([\"env\"])'", root, AgentIgnore(root))
        r = subprocess.run(["bash", "-c", line], capture_output=True, text=True, timeout=60, cwd=root,
                           env={**os.environ, **SECRETS, **KEEP})
        assert r.returncode == 0, r.stderr
        _clean(r.stdout + r.stderr)
        assert "SSH_AUTH_SOCK" not in r.stdout and "DBUS_SESSION_BUS_ADDRESS" not in r.stdout


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_claude_host_launcher_env():
    """Comando approvato FUORI dalla gabbia: niente credenziali, ma ssh-agent e D-Bus restano (push, systemctl)."""
    line = sandbox.wrap_host_shell("env")
    r = subprocess.run(["bash", "-c", line], capture_output=True, text=True, timeout=60,
                       env={**os.environ, **SECRETS, **KEEP})
    assert r.returncode == 0, r.stderr
    _clean(r.stdout + r.stderr)
    assert "SSH_AUTH_SOCK=/run/finto/ssh" in r.stdout and "DBUS_SESSION_BUS_ADDRESS=" in r.stdout


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_run_bash_env():
    need_bwrap()

    async def yes(_t: str, _d: str) -> bool:
        return True
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, SECRETS):
        root = Path(d)
        box = ToolBox(root, AgentIgnore(root), yes)
        r = asyncio.run(box.execute("run_bash", {"command": "env"}))
        assert r.ok, r.text
        _clean(r.text)
        assert "TERM=dumb" in r.text and "GIT_TERMINAL_PROMPT=0" in r.text   # ambiente di _clean_env conservato


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_decide_full_rewrites_host_and_box():
    need_bwrap()

    async def yes(*_a, **_k) -> bool:
        return True
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        perms = core.Perms(root=root, guard=AgentIgnore(root), confirm=yes, mode="normal")
        ok, _, new = asyncio.run(core.decide_full(perms, "Bash", {"command": "sudo true"}))
        assert ok and new and "vabs.sandbox --host" in new["command"] and "sudo true" in new["command"]
        ok, _, new = asyncio.run(core.decide_full(perms, "Bash", {"command": "ls"}))
        assert ok and new and "vabs.sandbox --root" in new["command"]
        ok, _, new = asyncio.run(core.decide_full(perms, "Read", {"file_path": str(root / "a")}))
        assert new is None   # solo il Bash viene riscritto


def test_claude_process_keeps_its_login():
    """Il processo `claude` (fuori dalla gabbia) riceve ANTHROPIC_API_KEY (modalità A, chiave API). Il token OAuth
    passato da V.A.B.S invece NO (audit 2026-12-14: il login dell'abbonamento resta dentro `claude`)."""
    with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k-" + FAKE, "CLAUDE_CODE_OAUTH_TOKEN": "t-" + FAKE,
                                      "GEMINI_API_KEY": "g-" + FAKE}):
        env = core.child_env()
        assert env["ANTHROPIC_API_KEY"].endswith(FAKE) and "CLAUDE_CODE_OAUTH_TOKEN" not in env
        assert "GEMINI_API_KEY" not in env   # chiavi dei provider gratuiti: mai a claude


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests_:
        try:
            t()
            ok += 1
            print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback
            print("  FAIL ", t.__name__)
            traceback.print_exc()
    print(f"test_fix101: {ok}/{len(tests_)} OK")
