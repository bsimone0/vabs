"""fix58, rivisto dall'audit del 2026-12-14: il token di `claude setup-token` NON entra più nel vault e non viene più
provato. I vecchi vault che lo contengono si aprono ancora (le altre chiavi funzionano), il token non viene caricato né
mostrato, `--vault-check` lo segnala e `--vault-forget-token` lo elimina con una conferma esplicita."""
from __future__ import annotations

import io
import os
import sys
import tempfile
import traceback
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vabs import vault  # noqa: E402

GOOD = "sk-ant-oat01-" + "A" * 95


def _old_vault(d: Path) -> Path:
    """Vault come lo scrivevano le versioni vecchie: chiavi + token (scritto direttamente, senza create())."""
    out = d / "chiavi.vault"
    text = f"GROQ_API_KEY='gsk_finta'\n{vault.TOKEN_ENV}='{GOOD}'\n"
    out.write_bytes(vault.encrypt(text.encode(), "password1"))
    return out


def test_niente_funzioni_per_acquisire_token():
    for name in ("read_token", "test_token", "clean_token", "token_problem"):
        assert not hasattr(vault, name), name


def test_cli_create_non_chiede_token():
    with tempfile.TemporaryDirectory() as d:
        env, out = Path(d) / ".env", Path(d) / "out" / "chiavi.vault"
        (Path(d) / "out").mkdir()
        env.write_text(f"GROQ_API_KEY=gsk\n{vault.TOKEN_ENV}={GOOD}\n")
        asked = []
        with mock.patch("getpass.getpass", side_effect=lambda p="": (asked.append(p), "password1")[1]):
            assert vault.cli_create(env, out) == 0
        assert all("oken" not in p for p in asked), asked          # solo le due password
        values = vault.parse_env(vault.decrypt(out.read_bytes(), "password1").decode())
        assert values == {"GROQ_API_KEY": "gsk"}, values            # il token del .env non va nel vault


def test_vecchio_vault_si_apre_ma_il_token_non_si_usa():
    old = os.environ.pop(vault.TOKEN_ENV, None)
    try:
        with tempfile.TemporaryDirectory() as d:
            v = _old_vault(Path(d))
            buf = io.StringIO()
            with redirect_stdout(buf):
                names = vault.load_into_environ(v, "password1")
            assert names == ["GROQ_API_KEY"], names
            assert vault.TOKEN_ENV not in os.environ
            assert "--vault-forget-token" in buf.getvalue() and GOOD not in buf.getvalue()
            assert vault.has_old_token(v, "password1")              # non cancellato in silenzio
    finally:
        os.environ.pop("GROQ_API_KEY", None)
        if old is not None:
            os.environ[vault.TOKEN_ENV] = old


def test_cli_check_segnala_senza_mostrare():
    with tempfile.TemporaryDirectory() as d:
        v = _old_vault(Path(d))
        buf = io.StringIO()
        with mock.patch("getpass.getpass", return_value="password1"), redirect_stdout(buf):
            assert vault.cli_check(v) == 1
        assert GOOD not in buf.getvalue() and "--vault-forget-token" in buf.getvalue()
        with mock.patch("getpass.getpass", return_value="sbagliata"), redirect_stdout(io.StringIO()):
            assert vault.cli_check(v) == 2


def test_forget_token_con_conferma():
    with tempfile.TemporaryDirectory() as d:
        v = _old_vault(Path(d))
        with mock.patch("getpass.getpass", return_value="password1"), mock.patch("builtins.input", return_value="n"), \
             redirect_stdout(io.StringIO()):
            assert vault.cli_forget_token(v) == 1                     # «no» = il token resta
        assert vault.has_old_token(v, "password1")
        buf = io.StringIO()
        with mock.patch("getpass.getpass", return_value="password1"), mock.patch("builtins.input", return_value="s"), \
             redirect_stdout(buf):
            assert vault.cli_forget_token(v) == 0
        assert GOOD not in buf.getvalue()
        assert not vault.has_old_token(v, "password1")
        assert vault.parse_env(vault.decrypt(v.read_bytes(), "password1").decode()) == {"GROQ_API_KEY": "gsk_finta"}
        with mock.patch("getpass.getpass", return_value="password1"), redirect_stdout(io.StringIO()):
            assert vault.cli_forget_token(v) == 0                     # già tolto: niente da fare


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
