"""fix58 (M3 KO: «401 OAuth access token is invalid» sulla chiavetta): il token di `claude setup-token` si controlla
(forma + prova vera con Haiku in una config VUOTA) prima di finire nel vault; `--vault-check FILE` lo riprova dopo."""
from __future__ import annotations

import os
import stat
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vabs import vault  # noqa: E402

GOOD = "sk-ant-oat01-" + "A" * 95


def _fake_claude(d: Path, body: str) -> str:
    exe = d / "claude"
    exe.write_text("#!/bin/sh\n" + body + "\n")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return str(exe)


def test_token_problem():
    assert vault.token_problem(GOOD) == ""
    assert "corto" in vault.token_problem("sk-ant-oat01-abc")
    assert "forma" in vault.token_problem("sk-ant-api03-" + "A" * 95)   # chiave API, non token di setup-token
    assert "forma" in vault.token_problem(GOOD + "!")


def test_test_token_ok_isolated():
    d = Path(tempfile.mkdtemp())
    # stampa ok solo se il token arriva nell'ambiente e la config è vuota e diversa da quella del PC
    exe = _fake_claude(d, '[ "$CLAUDE_CODE_OAUTH_TOKEN" = "' + GOOD + '" ] && [ -z "$(ls -A "$CLAUDE_CONFIG_DIR")" ] '
                          '&& [ -z "$ANTHROPIC_API_KEY" ] && echo ok && exit 0; echo no; exit 1')
    with mock.patch.dict(os.environ, {"VABS_CLAUDE_BIN": exe, "ANTHROPIC_API_KEY": "x", "CLAUDE_CONFIG_DIR": "/tmp"}):
        assert vault.test_token(GOOD) == (True, "ok")


def test_test_token_401_hides_token():
    d = Path(tempfile.mkdtemp())
    exe = _fake_claude(d, 'echo "Failed to authenticate. API Error: 401 OAuth token $CLAUDE_CODE_OAUTH_TOKEN is invalid." >&2; exit 1')
    with mock.patch.dict(os.environ, {"VABS_CLAUDE_BIN": exe}):
        ok, why = vault.test_token(GOOD)
    assert not ok and "401" in why and GOOD not in why and "***" in why


def test_cli_create_rejects_bad_token_and_joins_lines():
    d = Path(tempfile.mkdtemp())
    env = d / ".env"
    env.write_text("GEMINI_API_KEY=k\n")
    out = d / "chiavi.vault"
    seen = []
    with mock.patch("getpass.getpass", side_effect=["password1", "password1"]), \
         mock.patch.object(vault, "_read_hidden", side_effect=[GOOD[:50] + "\n", " " + GOOD[50:] + "\n"]), \
         mock.patch.object(vault, "test_token", lambda t: (seen.append(t), (True, "ok"))[1]), \
         mock.patch.object(vault, "portable_extras", lambda: {}):
        assert vault.cli_create(env, out) == 0
    assert seen == [GOOD]
    assert vault.parse_env(vault.decrypt(out.read_bytes(), "password1").decode())[vault.TOKEN_ENV] == GOOD
    out.unlink()
    with mock.patch("getpass.getpass", side_effect=["password1", "password1"]), \
         mock.patch.object(vault, "_read_hidden", return_value=GOOD + "\n"), \
         mock.patch.object(vault, "test_token", lambda t: (False, "401")), \
         mock.patch.object(vault, "portable_extras", lambda: {}):
        assert vault.cli_create(env, out) == 2
    assert not out.exists()


def test_clean_token():
    box = "\x1b[200~  │ Your token: " + GOOD[:60] + " │\n  │ " + GOOD[60:] + " │\x1b[201~"
    assert vault.clean_token(box) == GOOD
    assert vault.clean_token(GOOD[:40] + "\r\n" + GOOD[40:]) == GOOD
    why = vault.token_problem(vault.clean_token("sk‑ant‑oat01‑" + "A" * 95))   # trattini «tipografici»
    assert "estranei" in why and GOOD[13:] not in why


def test_read_token_asks_rest():
    with mock.patch.object(vault, "_read_hidden", side_effect=[GOOD[:79] + "\n", GOOD[79:] + "\n"]) as rh:
        assert vault.read_token() == GOOD and rh.call_count == 2
    with mock.patch.object(vault, "_read_hidden", side_effect=[GOOD + "\n"]) as rh:
        assert vault.read_token() == GOOD and rh.call_count == 1
    with mock.patch.object(vault, "_read_hidden", side_effect=["\n"]):
        assert vault.read_token() == ""


def test_cli_check():
    d = Path(tempfile.mkdtemp())
    env = d / ".env"
    env.write_text("GEMINI_API_KEY=k\n")
    out = d / "chiavi.vault"
    vault.create(env, out, "password1", {vault.TOKEN_ENV: GOOD})
    with mock.patch("getpass.getpass", return_value="password1"), mock.patch.object(vault, "test_token", lambda t: (False, "401")):
        assert vault.cli_check(out) == 1
    with mock.patch("getpass.getpass", return_value="password1"), mock.patch.object(vault, "test_token", lambda t: (True, "ok")):
        assert vault.cli_check(out) == 0
    with mock.patch("getpass.getpass", return_value="sbagliata"):
        assert vault.cli_check(out) == 2


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    fails = 0
    for n, f in tests:
        try:
            f()
            print(f"  ✓ {n}")
        except Exception:
            fails += 1
            print(f"  ✗ {n}")
            traceback.print_exc()
    print(f"\n{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
