"""
test_fix64 (P3) — messaggio breve che non è un saluto («Frase dal telefono»): lo fanno i gratuiti ma Haiku ricontrolla
(prima un 3B rispose «Chiamata in corso.» senza controllo). I saluti veri restano senza revisione. Niente rete.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import core, triage  # noqa: E402
from vabs.orchestrator import is_greeting  # noqa: E402


def test_saluti_riconosciuti():
    for t in ("ciao", "ciao, come va?", "Grazie mille!", "buongiorno vabs", "ok", "come stai?", "a dopo"):
        assert is_greeting(t), t
    for t in ("Frase dal telefono", "che ore sono", "dimmi una barzelletta", "ciao frase"):
        assert not is_greeting(t), t


def test_breve_ambiguo_rivisto_saluto_no():
    with env() as e:
        ag, _, _ = _agent(e, FakeCore(core.Outcome(True, "Claude")), [{"text": "ok"}])
        r = run(ag._core_route("Frase dal telefono", ""))
        assert r[0] == "free" and "Haiku ricontrolla" in r[2] and ag._review_q == "Frase dal telefono"
        ag._review_q = ""
        r = run(ag._core_route("ciao, come va?", ""))
        assert r[0] == "free" and "chiacchiera" in r[2] and ag._review_q == ""


def test_prompt_revisione_ambigue():
    assert "ambigua" in triage.REVIEW_PROMPT


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix64: {len(tests)}/{len(tests)} OK")
