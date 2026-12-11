"""
Test fix19: chiavetta portatile — chiavi cifrate (vabs/vault.py), lanciatore portable/start.py (installazione temporanea),
build_usb.py (solo file tracciati) e ripieghi per Windows (niente bash / niente killpg).
Esecuzione:   python -m tests.test_fix19
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_step11 import run, yes  # noqa: E402  (installa gli stub di openai/httpx)

from vabs import vault  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402

PROJECT = Path(__file__).resolve().parent.parent
FAKE_KEY = "gsk_" + "Z9y8X7w6V5u4T3s2R1q0P9o8"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# ---------------------------------------------------------------------- vault
def test_vault_roundtrip_wrong_password_and_tamper():
    blob = vault.encrypt(b"GROQ_API_KEY=" + FAKE_KEY.encode(), "password-lunga")
    assert FAKE_KEY.encode() not in blob and blob.startswith(vault.MAGIC)
    assert vault.decrypt(blob, "password-lunga").endswith(FAKE_KEY.encode())
    for bad, pw in ((blob, "sbagliata!!"), (blob[:-1] + bytes([blob[-1] ^ 1]), "password-lunga"), (b"ciao", "password-lunga")):
        try:
            vault.decrypt(bad, pw)
            raise AssertionError("doveva fallire")
        except vault.VaultError:
            pass
    try:
        vault.encrypt(b"x", "corta")
        raise AssertionError("password corta accettata")
    except vault.VaultError:
        pass


def test_vault_create_and_load_into_environ_returns_only_names():
    tmp = Path(tempfile.mkdtemp())
    env = tmp / ".env"
    env.write_text(f"# commento\nGROQ_API_KEY={FAKE_KEY}\nGEMINI_API_KEY='AIza{'k' * 35}'\nVUOTA=\n", encoding="utf-8")
    out = tmp / "usb" / "chiavi.vault"
    assert vault.create(env, out, "password-lunga") == 2
    assert FAKE_KEY.encode() not in out.read_bytes()
    with mock.patch.dict(os.environ, {}, clear=False):
        os.environ.pop("GROQ_API_KEY", None)
        names = vault.load_into_environ(out, "password-lunga")
        assert names == ["GEMINI_API_KEY", "GROQ_API_KEY"] and os.environ["GROQ_API_KEY"] == FAKE_KEY
        assert os.environ["GEMINI_API_KEY"] == "AIza" + "k" * 35


def test_vault_create_on_unmounted_stick_gives_clear_error():
    tmp = Path(tempfile.mkdtemp())
    env = tmp / ".env"
    env.write_text(f"GROQ_API_KEY={FAKE_KEY}\n", encoding="utf-8")
    try:
        vault.create(env, tmp / "media" / "CHIAVETTA" / "vabs-usb" / "chiavi.vault", "password-lunga")
        raise AssertionError("doveva fallire")
    except vault.VaultError as e:
        assert "montata" in str(e)
    assert vault.create(env, tmp / "nuova" / "chiavi.vault", "password-lunga") == 1, "crea solo l'ultima cartella"
    with mock.patch("getpass.getpass", lambda *_: "password-lunga"):
        assert vault.cli_create(env, tmp / "media" / "X" / "vabs-usb" / "chiavi.vault") == 2


def test_main_unlocks_vault_before_sanitizer_and_router():
    src = (PROJECT / "main.py").read_text(encoding="utf-8")
    i = src.index("if args.vault:")
    assert i < src.index("san = Sanitizer(") < src.index("router = LLMRouter(")
    assert '"--vault-create"' in src and 'vault.cli_create(HERE / ".env"' in src
    assert "cryptography" in (PROJECT / "requirements.txt").read_text()


# ---------------------------------------------------------------------- start.py
def test_start_helpers():
    st = _load(PROJECT / "portable" / "start.py", "vabs_start")
    tmp = Path(tempfile.mkdtemp())
    py, lock, wh = tmp / "py", tmp / "requirements.lock", tmp / "wheels"
    lock.write_text("x==1\n")
    assert len(st.pip_install_cmds(py, lock, wh, False)) == 1 and "--no-index" not in st.pip_install_cmds(py, lock, wh, False)[0]
    wh.mkdir()
    (wh / "x.whl").write_bytes(b"")
    c = st.pip_install_cmds(py, lock, wh, False)
    assert len(c) == 1 and "--no-index" in c[0] and "--require-hashes" in c[0]
    assert len(st.pip_install_cmds(py, lock, wh, True)) == 2, "--online: prima offline, poi da internet"
    e = st.child_env(tmp / "data")
    assert e["XDG_DATA_HOME"] == str(tmp / "data") and e["VABS_PORTABLE"] == "1"
    app = tmp / "app"
    (app / "vabs").mkdir(parents=True)
    (app / "main.py").write_text("x")
    (app / ".env").write_text("SEGRETO=1")
    (app / "vabs" / "__pycache__").mkdir()
    st.copy_app(app, tmp / "copia")
    assert (tmp / "copia" / "main.py").exists() and not (tmp / "copia" / ".env").exists()
    assert not (tmp / "copia" / "vabs" / "__pycache__").exists()


def test_start_end_to_end_with_fake_app_cleans_up():
    """Chiavetta finta: app/main.py stampa argomenti e ambiente. Verifica venv, cartella di lavoro, vault e pulizia finale."""
    tmp = Path(tempfile.mkdtemp())
    usb = tmp / "usb" / "vabs-usb"
    (usb / "app").mkdir(parents=True)
    (usb / "start.py").write_text((PROJECT / "portable" / "start.py").read_text(encoding="utf-8"), encoding="utf-8")
    (usb / "app" / "requirements.txt").write_text("\n")
    report = tmp / "report.json"
    (usb / "app" / "main.py").write_text(
        "import json, os, sys\n"
        f"json.dump({{'argv': sys.argv[1:], 'xdg': os.getenv('XDG_DATA_HOME'), 'exe': sys.executable}}, open({str(report)!r}, 'w'))\n")
    (usb / "chiavi.vault").write_bytes(b"finto")
    (usb / "app" / "requirements.lock").write_text("\n")   # fix115: solo il lock con hash (qui vuoto)
    _load(PROJECT / "portable" / "start.py", "vabs_start_m").write_manifest(usb)   # fix115: manifesto della chiavetta
    work = tmp / "progetto"
    work.mkdir()
    sysroot = tmp / "systmp"
    sysroot.mkdir()
    env = dict(os.environ, TMPDIR=str(sysroot), TEMP=str(sysroot), TMP=str(sysroot))
    r = subprocess.run([sys.executable, str(usb / "start.py"), "--dir", str(work)], env=env, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr
    rep = json.loads(report.read_text())
    assert rep["argv"][:3] == ["--dir", str(work), "--tui"] and rep["argv"][3:] == ["--vault", str(usb / "chiavi.vault")]
    assert str(sysroot) in rep["exe"], "deve girare nel venv TEMPORANEO, non nel Python di sistema"
    assert rep["xdg"].startswith(str(sysroot)), "cronologia nella cartella temporanea"
    assert not any(sysroot.iterdir()), "all'uscita l'installazione temporanea va cancellata"
    assert "cancellata" in r.stdout


def test_start_refuses_incomplete_stick():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "start.py").write_text((PROJECT / "portable" / "start.py").read_text(encoding="utf-8"))
    r = subprocess.run([sys.executable, str(tmp / "start.py")], capture_output=True, text=True, timeout=30)
    assert r.returncode == 2 and "incompleta" in r.stdout


def test_build_usb_exports_only_tracked_files():
    bu = _load(PROJECT / "portable" / "build_usb.py", "vabs_build_usb")
    dest = Path(tempfile.mkdtemp()) / "app"
    bu.export_app(dest)
    assert (dest / "main.py").is_file() and (dest / "vabs" / "agent.py").is_file()
    assert not (dest / ".env").exists() and not (dest / "logs").exists() and not (dest / ".venv").exists()
    for f in bu.LAUNCHERS:
        assert (PROJECT / "portable" / f).is_file(), f


# ---------------------------------------------------------------------- ripieghi Windows
def test_run_bash_without_bash_explains_instead_of_crashing():
    tmp = Path(tempfile.mkdtemp())
    box = ToolBox(tmp, AgentIgnore(tmp), yes)
    from vabs import tools
    with mock.patch.object(tools.shutil, "which", lambda n: None):
        r = run(box.execute("run_bash", {"command": "echo ciao"}))
    assert not r.ok and "bash non è disponibile" in r.text


def test_kill_helpers_survive_without_killpg():
    from vabs import escalate
    src = (PROJECT / "vabs" / "tools.py").read_text(encoding="utf-8")
    assert 'hasattr(os, "killpg")' in src

    class P:
        returncode = None
        pid = 999999
        killed = False

        def kill(self):
            self.killed = True

    p = P()
    import types
    with mock.patch.object(escalate, "os", types.SimpleNamespace()):   # come su Windows: niente os.killpg
        escalate._kill(p)
    assert p.killed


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
