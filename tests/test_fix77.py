"""
test_fix77 — «agente svegliati» non si attivava: microfono della cuffia USB con rumore di fondo RMS ~4000
(soglia fissa 450) → ogni blocco era «parlato», frasi da 10 s di rumore, frase mai isolata.
Ora wakeword.utterances usa una soglia adattiva (rumore di fondo × 2). Niente rete né microfono.
"""
from __future__ import annotations

import array
import random
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import wakeword  # noqa: E402

N = wakeword.CHUNK // 2


def frame(amp: int, seed: int) -> bytes:
    r = random.Random(seed)
    return array.array("h", [r.randint(-amp, amp) for _ in range(N)]).tobytes()


def test_microfono_rumoroso_frase_isolata():
    # 5 s di rumore forte (RMS ~4000), 1,5 s di parlato (~5x), poi rumore
    noise = [frame(7000, i) for i in range(20)]
    speech = [frame(32000, 100 + i) for i in range(6)]
    tail = [frame(7000, 200 + i) for i in range(12)]
    utts = list(wakeword.utterances(noise + speech + tail, 450.0))
    assert len(utts) == 1, [len(u) for u in utts]
    assert len(utts[0]) < 20, len(utts[0])          # la frase, non 10 s di rumore


def test_microfono_silenzioso_come_prima():
    quiet = [frame(40, i) for i in range(20)]
    speech = [frame(3000, 100 + i) for i in range(6)]
    utts = list(wakeword.utterances(quiet + speech + quiet, 450.0))
    assert len(utts) == 1 and len(utts[0]) < 20


def test_soglia_minima_rispettata():
    assert wakeword.effective_threshold(450.0, [10.0] * 40) == 450.0
    assert wakeword.effective_threshold(450.0, [4000.0] * 40) == 8000.0
    assert wakeword.effective_threshold(450.0, [4000.0]) == float("inf")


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
