"""fix107: lock riproducibile con hash SHA-256 per tutte le piattaforme, usato da setup.sh, setup_voice.sh e chiavetta.

Niente rete: la verifica vera su PyPI è `python portable/build_usb.py --verifica-lock`.
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    spec = importlib.util.spec_from_file_location(f"vabs_{name}_107", ROOT / "portable" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bu = _load("build_usb")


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
    mi = pins("macos-x86_64", "3.13")
    assert mi["cryptography"].startswith("48.") and mi["onnxruntime"] == "1.23.2", "Mac Intel: ultime versioni con wheel x86_64"
    assert pins("macos-arm64", "3.13")["cryptography"] == "51.0.0"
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


def test_download_wheels_usa_il_lock_filtrato_con_hash():
    seen = []

    def run(cmd, **k):
        if "-r" in cmd:
            seen.append((cmd, Path(cmd[cmd.index("-r") + 1]).read_text()))
        return SimpleNamespace(returncode=0)

    old, old_pip = bu.subprocess.run, bu.fetch_pip
    bu.subprocess.run, bu.fetch_pip = run, lambda w: True   # pip fissato: test_fix115
    try:
        with tempfile.TemporaryDirectory() as d:
            failed = bu.download_wheels(Path(d) / "w", ROOT / "requirements.txt", {"windows-x64": bu.PLATFORMS["windows-x64"]},
                                        lock=ROOT / "requirements.lock")
    finally:
        bu.subprocess.run, bu.fetch_pip = old, old_pip
    assert failed == [] and len(seen) == len(bu.PYVERS)
    for cmd, content in seen:
        assert "--require-hashes" in cmd and "--no-deps" in cmd and "win_amd64" in cmd
        assert "colorama==" in content and ";" not in content


def test_download_wheels_senza_lock_si_ferma():
    """fix115: niente più pacchetti senza hash sulla chiavetta: senza lock la build si ferma prima di scaricare."""
    seen = []
    old = bu.subprocess.run
    bu.subprocess.run = lambda c, **k: seen.append(c) or SimpleNamespace(returncode=0)
    try:
        with tempfile.TemporaryDirectory() as d:
            bu.download_wheels(Path(d) / "w", Path("req.txt"), {"linux-x86_64": ["x"]}, lock=Path(d) / "manca.lock")
    except bu.start.LockError:
        pass
    else:
        raise AssertionError("senza lock doveva fermarsi")
    finally:
        bu.subprocess.run = old
    assert seen == []


def test_verify_lock_segnala_le_piattaforme_che_falliscono():
    old = bu.subprocess.run
    bu.subprocess.run = lambda c, **k: SimpleNamespace(returncode=1 if "3.10" in c else 0, stderr="ERROR: niente")
    try:
        failed = bu.verify_lock(ROOT / "requirements.lock", {"linux-x86_64": bu.PLATFORMS["linux-x86_64"]})
    finally:
        bu.subprocess.run = old
    assert failed == ["linux-x86_64 py3.10"]


def test_start_installa_solo_dal_lock_senza_ripiego():
    """fix115: solo il lock con hash (prima offline, poi online); il ripiego sugli intervalli senza hash non c'è più."""
    st = _load("start")
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "wheels").mkdir()
        (d / "wheels" / "x.whl").write_bytes(b"")
        lock = d / "requirements.lock"
        lock.write_text("x==1\n")
        cmds = st.pip_install_cmds(d / "py", lock, d / "wheels", True)
        assert len(cmds) == 2
        assert "--require-hashes" in cmds[0] and "--no-index" in cmds[0], "prima: lock con hash, offline dalla chiavetta"
        assert "--require-hashes" in cmds[1] and "--no-index" not in cmds[1]
        assert not any("requirements.txt" in " ".join(c) for c in cmds)
        try:
            st.pip_install_cmds(d / "py", d / "manca", d / "wheels", False)
        except st.LockError:
            pass
        else:
            raise AssertionError("senza lock niente installazione")


def test_script_di_installazione_usano_i_lock():
    assert "--require-hashes --no-deps -r requirements.lock" in (ROOT / "setup.sh").read_text()
    assert "requirements-voice.lock" in (ROOT / "setup_voice.sh").read_text()
    gen = (ROOT / "aggiorna_lock.sh").read_text()
    assert "--generate-hashes" in gen and "--universal" in gen and "requirements-constraints.txt" in gen


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix107: {len(tests)}/{len(tests)} OK")
