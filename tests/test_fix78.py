"""
test_fix78 (P21) — il gratuito scriveva «[Turno 1/10]» a inizio risposta (numero sbagliato, al turno 6): il contatore lo mostra
V.A.B.S. Ora si toglie dallo stream mostrato e dalla cronologia; il resto del testo (anche «turno» a metà frase) resta. Niente rete.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import core  # noqa: E402
from tests.test_fix35 import fake_haiku  # noqa: E402
from vabs.triage import Triage  # noqa: E402
from vabs.agent import RULES_NOTE, CounterStrip, strip_counter  # noqa: E402


def _feed(chunks):
    s = CounterStrip()
    return "".join(s.feed(c) for c in chunks) + s.flush()


def test_filtro_a_pezzi():
    assert _feed(["[Tur", "no 1/", "10]\n", "Ciao!"]) == "Ciao!"
    assert _feed(["[Turno 1/10] Ciao"]) == "Ciao"
    assert _feed(["Turno 3 di 10\n\nEcco"]) == "Ecco"
    assert _feed(["Il turno 1/10 è finito"]) == "Il turno 1/10 è finito"
    assert _feed(["[link](x) testo"]) == "[link](x) testo"
    assert _feed(["Tutto ok"]) == "Tutto ok"
    assert _feed(["[Turno 2/10]"]) == ""             # solo contatore: niente
    assert strip_counter("[Turno 6/10]\nRisposta") == "Risposta"
    assert "[Turno X/10]" in RULES_NOTE


def test_agente_non_mostra_ne_salva_il_contatore():
    with env() as e:
        ag, fr, _ = _agent(e, FakeCore(core.Outcome(True, "Claude")), [{"text": "[Turno 1/10]\n"}, {"text": "Sono qui."}])
        ag.replies = 5
        run(ag.run_turn("ciao"))
        shown = "".join(ag.ui.texts)
        assert "Turno 1/10" not in shown and "Sono qui." in shown, shown
        assert ag.last_reply == "Sono qui."
        assert not any("Turno 1/10" in str(m.get("content")) for m in ag.ctx.messages if m.get("role") == "assistant")


def test_chiedi_a_claude_modello_dal_triage():   # P22: prima Opus xhigh fisso anche per «spiegami in 3 righe»
    with env() as e:
        fc = FakeCore(core.Outcome(True, "risposta di Claude"))
        ag, _, _ = _agent(e, fc, [])
        ag.triage = Triage(e.data, runner=fake_haiku([{"chi": "gratis", "ragionamento": "low", "parole": []}]))
        run(ag.run_turn("chiedi a Claude: spiegami in 3 righe cos'è un decoratore"))
        assert fc.models and fc.models[-1] not in ("opus", "fable"), fc.models   # Claude sì (mai gratis), non opus
        assert fc.efforts[-1] == "low", fc.efforts


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            n += 1
    print(f"test_fix78: {n}/{n} OK")
