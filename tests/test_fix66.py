"""
test_fix66 (P7) — «che ore sono?» / «che giorno è oggi?» con l'orologio del PC, senza modelli (la voce diceva un'ora
sbagliata dopo 29 s). Domande diverse (fuso di altre città, frasi più lunghe) restano ai modelli. Niente rete.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import calc, core  # noqa: E402

NOW = dt.datetime(2026, 12, 7, 17, 8)


def test_orologio():
    for t in ("Che ore sono", "che ore sono?", "Mi dici che ore sono?", "che ora è", "sai dirmi che ore sono"):
        assert calc.clock(t, NOW) == "Sono le 17:08.", t
    for t in ("che giorno è oggi?", "dimmi la data di oggi", "quanti ne abbiamo oggi"):
        assert calc.clock(t, NOW) == "Oggi è lunedì 7 dicembre 2026.", t
    for t in ("che ore sono a Tokyo?", "ciao", "a che ora apre la posta", "7 per 8"):
        assert calc.clock(t, NOW) is None, t
    assert calc.answer("7 per 8") == "56"


def test_agente_senza_modelli():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "Claude"))
        ag, fr, _ = _agent(e, fc, [{"text": "sono le 3"}])
        run(ag.run_turn("Che ore sono?"))
        assert ag.last_reply.startswith("Sono le ") and fc.prompts == [] and fr.scripts == [{"text": "sono le 3"}]


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix66: {len(tests)}/{len(tests)} OK")
