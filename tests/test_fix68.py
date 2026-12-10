"""
test_fix68 (P10) — quando risponde Claude il pannello «LLM» e la riga finale mostrano il modello (prima «-» e «– – · ctx»).
Niente rete: cervello finto.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import core  # noqa: E402


def test_pannello_con_modello_claude():
    with env() as e:
        ag, _, _ = _agent(e, FakeCore(core.Outcome(True, "fatto")))
        seen = []
        ag.ui.provider = lambda name, model: seen.append((name, model))
        run(ag._via_core("spiegami il progetto", effort="high", model="sonnet"))
        assert seen and seen[0][0] == "claude" and seen[0][1].lower().startswith("sonnet") and "high" in seen[0][1]


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix68: {len(tests)}/{len(tests)} OK")
