"""
test_fix69 (P9) — build_usb: pacchetti macOS. Con i soli tag 11_0 (arm64) e 10_13 (Intel) pip non trovava piper-tts
e dipendenze: mancavano arm64 py3.13 e tutte le Intel. Ora c'è anche il tag 14_0 (verificato a mano su PyPI: py3.10-3.13 ok).
Niente rete: si controlla il comando pip costruito.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from portable import build_usb  # noqa: E402


def test_tag_macos_recenti_nel_comando():
    calls = []

    class R:
        returncode = 0

    real = build_usb.subprocess.run
    build_usb.subprocess.run = lambda cmd, **k: (calls.append(cmd), R())[1]
    real_pip, build_usb.fetch_pip = build_usb.fetch_pip, lambda w: True   # pip fissato: test_fix115
    try:
        with tempfile.TemporaryDirectory() as d:
            failed = build_usb.download_wheels(Path(d) / "w", Path(d) / "r.txt",
                                               {k: build_usb.PLATFORMS[k] for k in build_usb.MAC_WHEELS},
                                               lock=build_usb.PROJECT / "requirements.lock")
    finally:
        build_usb.subprocess.run, build_usb.fetch_pip = real, real_pip
    assert failed == []
    flat = [" ".join(c) for c in calls]
    assert any("--platform macosx_14_0_x86_64" in c and "--python-version 3.13" in c for c in flat)
    assert any("--platform macosx_14_0_arm64" in c and "--python-version 3.13" in c for c in flat)


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix69: {len(tests)}/{len(tests)} OK")
