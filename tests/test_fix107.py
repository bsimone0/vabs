"""fix107: lock riproducibile con hash SHA-256 per Linux e Windows, usato da setup.sh, setup_voice.sh e install.ps1.

Niente rete: la verifica vera su PyPI è `python lockcheck.py` (fix128: gli strumenti dei lock non stanno più nella
chiavetta, che non esiste più).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    spec = importlib.util.spec_from_file_location(f"vabs_{name}_107", ROOT / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bu = _load("lockcheck")


def _pins(text: str) -> dict[str, str]:
    return {r.split("==")[0].lower(): r.split("==")[1] for r, _, _ in bu.lock_entries(text)}


def test_ogni_voce_dei_lock_ha_hash_e_versione_fissa():
    for lf in ("requirements.lock", "requirements-voice.lock"):
        entries = bu.lock_entries((ROOT / lf).read_text())
        assert len(entries) > 30, lf
        for req, _, hashes in entries:
            assert "==" in req and hashes and all(h.startswith("--hash=sha256:") and len(h) == 78 for h in hashes), (lf, req)


def test_lock_voce_coerente_col_lock_base():
    """fix114: la voce è solo per Python 3.11+: lì il lock voce ha le stesse versioni del lock base, su ogni piattaforma."""
    base, voice = ((ROOT / f).read_text() for f in ("requirements.lock", "requirements-voice.lock"))
    for name in bu.TARGET_ENV:
        for v in ("3.11", "3.12", "3.13"):
            b, vo = _pins(bu.lock_for(base, name, v)), _pins(bu.lock_for(voice, name, v))
            missing = [f"{k}=={x}" for k, x in b.items() if vo.get(k) != x]
            assert not missing, f"{name} py{v}: il lock voce deve avere le versioni del lock base: {missing}"


def test_lock_for_valuta_i_marcatori_della_destinazione():
    text = (ROOT / "requirements.lock").read_text()
    pins = lambda n, v: _pins(bu.lock_for(text, n, v))
    w = pins("windows-x64", "3.13")
    assert "colorama" in w and w["numpy"] == "2.5.5", "Windows: colorama sì (pip sul PC Linux non lo sceglierebbe)"
    assert "colorama" not in pins("linux-x86_64", "3.13")
    assert pins("linux-x86_64", "3.10")["numpy"] == "2.2.6", "py3.10: numpy 2.5 non lo supporta"
    assert set(bu.PLATFORMS) == {"linux-x86_64", "linux-aarch64", "windows-x64"}   # piattaforme supportate
    for name in bu.PLATFORMS:
        for v in bu.PYVERS:
            out = bu.lock_for(text, name, v)
            assert ";" not in out and "--hash=sha256:" in out, (name, v)


def test_lock_for_rifiuta_lock_senza_hash_o_doppioni():
    for bad in ("pippo==1.0\n", "pippo==1.0 \\\n    --hash=sha256:" + "a" * 64 + "\npippo==2.0 \\\n    --hash=sha256:" + "b" * 64 + "\n"):
        try:
            bu.lock_for(bad, "linux-x86_64", "3.13")
        except ValueError:
            continue
        raise AssertionError(f"doveva rifiutare: {bad!r}")


def test_verify_lock_segnala_le_piattaforme_che_falliscono():
    old = bu.subprocess.run
    bu.subprocess.run = lambda c, **k: SimpleNamespace(returncode=1 if "3.10" in c else 0, stderr="ERROR: niente")
    try:
        failed = bu.verify_lock(ROOT / "requirements.lock", {"linux-x86_64": bu.PLATFORMS["linux-x86_64"]})
    finally:
        bu.subprocess.run = old
    assert failed == ["linux-x86_64 py3.10"]


def test_script_di_installazione_usano_i_lock():
    assert "fast_install requirements.lock" in (ROOT / "setup.sh").read_text() and "--require-hashes --no-deps" in (ROOT / "setup.sh").read_text()
    assert "requirements-voice.lock" in (ROOT / "setup_voice.sh").read_text()
    gen = (ROOT / "aggiorna_lock.sh").read_text()
    assert "--generate-hashes" in gen and "--universal" in gen and "requirements-constraints.txt" in gen


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix107: {len(tests)}/{len(tests)} OK")
