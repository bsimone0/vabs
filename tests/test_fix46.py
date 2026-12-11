"""
test_fix46 — G9c: la chiavetta riconosce il PC principale (build_usb.write_home → casa.json con l'impronta hash di
machine-id) e start.py avvia il V.A.B.S installato invece dell'installazione temporanea. Niente rete, niente chiavetta vera.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "portable"))
import build_usb  # noqa: E402
import start  # noqa: E402


def _install(d: Path) -> Path:
    home = d / "vabs"
    (home / ".venv" / "bin").mkdir(parents=True)
    (home / "main.py").write_text("")
    py = home / ".venv" / "bin" / "python"
    py.write_text("")
    py.chmod(0o755)
    return home


def test_impronta():
    fp = start.machine_fingerprint()
    if Path("/etc/machine-id").exists():
        mid = Path("/etc/machine-id").read_text().strip()
        assert len(fp) == 32 and mid not in fp                  # solo l'hash, mai il valore vero
        assert fp == start.machine_fingerprint()                # stabile


def test_write_home_e_riconoscimento():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        usb = d / "vabs-usb"
        usb.mkdir()
        home = _install(d)
        assert build_usb.write_home(usb, home, fp="f" * 32)
        assert json.loads((usb / "casa.json").read_text()) == {"id": "f" * 32, "path": str(home)}
        assert start.home_install(usb, "f" * 32) == home
        assert start.home_install(usb, "a" * 32) is None        # altro computer
        assert start.home_install(usb, "") is None              # impronta non disponibile (Windows, Mac…)
        (home / ".venv" / "bin" / "python").unlink()
        assert start.home_install(usb, "f" * 32) is None        # installazione rotta: si usa la chiavetta
        assert start.home_install(d, "f" * 32) is None          # niente casa.json


def test_start_sul_pc_principale_e_temp():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        usb = d / "vabs-usb"
        (usb / "app").mkdir(parents=True)
        (usb / "app" / "main.py").write_text("")
        home = _install(d)
        build_usb.write_home(usb, home, fp="f" * 32)
        (usb / "app" / "requirements.lock").write_text("\n")
        start.write_manifest(usb)   # fix115: la chiavetta temporanea parte solo con il manifesto a posto
        runs = []

        class R:
            returncode = 0
        with mock.patch.object(start, "ROOT", usb), mock.patch.object(start, "machine_fingerprint", lambda: "f" * 32), \
                mock.patch.object(start.subprocess, "run", lambda cmd, **k: (runs.append(cmd), R())[1]), \
                mock.patch.object(start, "tmp_base", lambda: d / "temp"):
            assert start.main(["--dir", str(d)]) == 0
            assert runs[0][:2] == [str(home / ".venv" / "bin" / "python"), str(home / "main.py")] and "--tui" in runs[0]
            assert not (d / "temp").exists()                        # niente installazione temporanea
            runs.clear()
            start.main(["--dir", str(d), "--temp"])                  # forzata: crea il venv temporaneo
            assert runs and runs[0][1:3] == ["-m", "venv"]


def main() -> int:
    tests = [test_impronta, test_write_home_e_riconoscimento, test_start_sul_pc_principale_e_temp]
    ok = 0
    for fn in tests:
        try:
            fn()
            ok += 1
            print(f"  PASS  {fn.__name__}")
        except Exception:
            print(f"  FAIL  {fn.__name__}")
            print("      " + traceback.format_exc().replace("\n", "\n      "))
    print(f"\n{ok}/{len(tests)} test superati")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
