"""fix57: chiavetta su Debian/Ubuntu di serie (manca python3-venv → ensurepip assente): start.make_venv ripiega su
venv --without-pip + pip della chiavetta (wheels/pip-*.whl); build_usb scarica anche pip.
fix115: il pip della chiavetta è solo quello fissato in start.py, con SHA-256 verificato (dettagli in test_fix115)."""
from __future__ import annotations

import hashlib

import importlib.util
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"_t57_{name}", ROOT / "portable" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_venv_ok_uses_venv_pip():
    st = _load("start")
    calls = []
    d = Path(tempfile.mkdtemp())
    assert st.make_venv(d / "venv", d / "wheels", run=lambda c, **k: calls.append(c) or SimpleNamespace(returncode=0)) is None
    assert len(calls) == 1 and "--without-pip" not in calls[0]


def test_no_ensurepip_falls_back_to_usb_pip():
    st = _load("start")
    d = Path(tempfile.mkdtemp())
    (d / "wheels").mkdir()
    (d / "wheels" / st.PIP_WHEEL).write_bytes(b"x")
    st.PIP_SHA256 = hashlib.sha256(b"x").hexdigest()
    calls = []
    run = lambda c, **k: calls.append(c) or SimpleNamespace(returncode=1 if len(calls) == 1 else 0)
    pip = st.make_venv(d / "venv", d / "wheels", run=run)
    assert "--without-pip" in calls[1]
    assert pip[1].endswith(f"{st.PIP_WHEEL}/pip")
    (d / "requirements.lock").write_text("x==1\n")
    cmd = st.pip_install_cmds(Path("py"), d / "requirements.lock", d / "wheels", False, pip)[0]
    assert cmd[:2] == pip and cmd[2] == "install" and "--no-index" in cmd and "--require-hashes" in cmd


def test_no_ensurepip_no_pip_wheel_clear_error():
    st = _load("start")
    d = Path(tempfile.mkdtemp())
    try:
        st.make_venv(d / "venv", d / "wheels", run=lambda c, **k: SimpleNamespace(returncode=1))
    except RuntimeError as e:
        assert "python3-venv" in str(e)
    else:
        raise AssertionError("doveva fallire con un messaggio chiaro")


def test_build_downloads_pip():
    bu = _load("build_usb")
    seen = []
    old = bu.subprocess.run
    bu.subprocess.run = lambda c, **k: seen.append(c) or SimpleNamespace(returncode=0)
    old_lock_for = bu.lock_for
    bu.lock_for = lambda text, name, v: text
    try:
        assert bu.download_wheels(Path(tempfile.mkdtemp()), Path("req"), {"linux": ["x"]},
                                  lock=ROOT / "requirements.lock") == ["pip"], "pip non verificato = mancante"
    finally:
        bu.subprocess.run, bu.lock_for = old, old_lock_for
    pip_cmd = seen[0]
    assert "--require-hashes" in pip_cmd and "--no-deps" in pip_cmd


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
