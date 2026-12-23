"""fix114: Python 3.10 resta supportato per il programma base; la voce (faster-whisper, Vosk) richiede Python 3.11+.

Su 3.10 il lock della voce non esiste (servirebbe filelock 4.1.0, con vulnerabilità note corrette solo per 3.11+):
setup_voice.sh si ferma prima di installare qualsiasi cosa, /voice e --wake on spiegano il motivo, la diagnostica lo
dice senza errori. Nessun ripiego senza hash né in setup.sh né in setup_voice.sh.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import lockcheck as bu  # noqa: E402
from vabs import diagnostics, voice, wakeword  # noqa: E402
from tests import salta_su_windows   # noqa: E402

BASE = (ROOT / "requirements.lock").read_text()
VOICE = (ROOT / "requirements-voice.lock").read_text()
SUPPORTED = ("3.11", "3.12", "3.13")


def _pkgs(text: str) -> dict[str, str]:
    return {r.split("==")[0].lower(): r.split("==")[1] for r in (l.split(" \\")[0] for l in text.splitlines()) if "==" in r}


def test_base_installabile_su_python_310():
    """1. Il lock base ha tutto per 3.10 su ogni piattaforma; setup.sh accetta 3.10 e avvisa solo per la voce."""
    for name in bu.TARGET_ENV:
        pk = _pkgs(bu.lock_for(BASE, name, "3.10"))
        assert {"openai", "httpx", "rich", "textual"} <= set(pk), name
        assert "filelock" not in pk, "il programma base non usa filelock"
    sh = (ROOT / "setup.sh").read_text()
    assert "sys.version_info >= (3, 10)" in sh
    assert "la voce (./setup_voice.sh) richiede Python 3.11" in sh


def test_lock_voce_senza_filelock_vulnerabile_e_senza_voci_310():
    """4. Nessuna voce del lock voce vale per 3.10: niente filelock 4.1.0, niente marcatori < 3.11."""
    assert "filelock==4.1.0" not in VOICE and "python_full_version < '3.11'" not in VOICE
    for name in bu.TARGET_ENV:
        assert "filelock" not in _pkgs(bu.lock_for(VOICE, name, "3.10")), name
    assert "--python-version 3.11" in (ROOT / "aggiorna_lock.sh").read_text()


def test_lock_voce_completo_sulle_versioni_supportate():
    """3. Su 3.11-3.13 (ogni piattaforma) il lock voce ha faster-whisper e filelock corretto, tutto con hash."""
    for name in bu.TARGET_ENV:
        for v in SUPPORTED:
            pk = _pkgs(bu.lock_for(VOICE, name, v))   # lock_for verifica anche gli hash e i doppioni
            assert pk.get("faster-whisper") and pk.get("filelock") == "4.3.2", (name, v)
            if name != "macos-arm64" and name != "macos-x86_64":
                assert "vosk" in pk, (name, v)


def _fake_python(d: Path, version: str) -> Path:
    log = d / "calls.log"
    py = d / "python"
    py.write_text(f"""#!/bin/sh
echo "$@" >> {log}
case "$*" in
  *version_info*) python3 -c 'import sys; sys.exit({tuple(int(x) for x in version.split('.'))} < (3, 11))' ;;
  *python_version*) echo {version}.0 ;;
  *"-m pip install"*) [ -f {d}/pip_fail ] && exit 1; exit 0 ;;
  *) cat >/dev/null; exit 0 ;;
esac
""")
    py.chmod(0o755)
    for tool in ("arecord", "sudo", "brew"):   # niente apt né brew veri (su Mac brew scaricava ffmpeg: oltre 60 s)
        t = d / tool
        t.write_text(f"#!/bin/sh\necho {tool} \"$@\" >> {log}\n")
        t.chmod(0o755)
    return py


def _setup_voice(d: Path, version: str) -> tuple[subprocess.CompletedProcess, str]:
    py = _fake_python(d, version)
    env = {**os.environ, "VABS_PYTHON": str(py), "PATH": f"{d}:{os.environ['PATH']}"}
    r = subprocess.run(["bash", str(ROOT / "setup_voice.sh")], capture_output=True, text=True, env=env, timeout=60,
                       stdin=subprocess.DEVNULL)
    log = d / "calls.log"
    return r, log.read_text() if log.exists() else ""


@salta_su_windows("setup_voice.sh è per Linux/macOS")
def test_setup_voice_si_ferma_su_310_prima_di_installare():
    """2. Su 3.10: uscita 3, messaggio chiaro, nessun pip, nessun apt."""
    with tempfile.TemporaryDirectory() as d:
        r, log = _setup_voice(Path(d), "3.10")
    assert r.returncode == 3, r.stdout + r.stderr
    assert "richiede Python 3.11" in r.stderr and "3.10" in r.stderr
    assert "pip" not in log and "sudo" not in log


@salta_su_windows("setup_voice.sh è per Linux/macOS")
def test_setup_voice_installa_dal_lock_con_hash_su_312():
    with tempfile.TemporaryDirectory() as d:
        r, log = _setup_voice(Path(d), "3.12")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "--require-hashes --no-deps -r" in log and "requirements-voice.lock" in log
    assert "requirements-voice.txt" not in log


@salta_su_windows("setup_voice.sh è per Linux/macOS")
def test_setup_voice_senza_ripiego_senza_hash():
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "pip_fail").write_text("")
        r, log = _setup_voice(Path(d), "3.12")
    assert r.returncode == 1 and "Non installo versioni senza hash" in r.stderr
    assert "requirements-voice.txt" not in log and log.count("-m pip install") == 1


def test_setup_sh_senza_ripiego_senza_hash():
    sh = (ROOT / "setup.sh").read_text()
    assert "pip install -r requirements.txt" not in sh and "--upgrade pip" not in sh
    assert "fast_install requirements.lock" in sh and "--require-hashes --no-deps" in sh and "-r requirements-pip.lock" in sh
    pin = (ROOT / "requirements-pip.lock").read_text()
    assert "pip==" in pin and "--hash=sha256:" in pin


def test_voce_non_disponibile_su_310_con_spiegazione():
    assert voice.unavailable_reason((3, 11)) is None and voice.unavailable_reason((3, 13)) is None
    why = voice.unavailable_reason((3, 10))
    assert "Python 3.11" in why and "3.10" in why and "funziona normalmente" in why
    with mock.patch.object(voice, "unavailable_reason", lambda version=None: why):
        try:
            voice.stt_cmd("it")
        except voice.VoiceError as e:
            assert "Python 3.11" in str(e)
        else:
            raise AssertionError("/voice doveva fermarsi")
        try:   # /voice si ferma PRIMA di registrare
            asyncio.run(voice.listen("it"))
        except voice.VoiceError as e:
            assert "Python 3.11" in str(e)
        else:
            raise AssertionError("listen doveva fermarsi")
        out = []
        with tempfile.TemporaryDirectory() as d:
            rc = wakeword.cli(["on"], Path(d), Path(d), Path(d), run=lambda *a, **k: None, out=out.append)
            assert rc == 2 and "Python 3.11" in out[0] and not wakeword.conf_path(Path(d)).exists()
        c = diagnostics.check_voice()
        assert len(c) == 1 and c[0].level == diagnostics.OK and "3.11" in c[0].msg
    with mock.patch.object(voice, "unavailable_reason", lambda version=None: None):
        assert all(c.area.startswith("voce") and "3.11" not in c.msg for c in diagnostics.check_voice())   # fix210: su 3.11+ controlli veri


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix114: {len(tests)}/{len(tests)} OK")
