"""
test_fix65 (P4) — offline, «ciao» al 3B locale: rispondeva solo «Turno 1/10» (ripeteva la nota del contatore nel prompt).
Ora: niente nota del turno nelle chiacchiere, nota senza il contatore letterale, e una risposta che è solo il contatore
si scarta e si riprova una volta. Il contatore [Turno N/10] resta a ogni turno, anche tornati in linea (P5). Niente rete.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_fix40 import offline, with_local  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import core, rules  # noqa: E402
from vabs.agent import is_counter_echo  # noqa: E402


def test_riconosce_eco_del_contatore():
    for t in ("Turno 1/10", "[Turno 2/10]", " turno 3 / 10. ", "Risposta 1 di 10"):
        assert is_counter_echo(t), t
    for t in ("Ciao! Turno 1/10 fatto", "Ciao", ""):
        assert not is_counter_echo(t), t
    assert "[Turno" not in rules.turn_note(1)


def test_offline_ciao_riprova_e_contatore_resta():
    with env() as e:
        with_local(e)
        (e.work / "CLAUDE.md").write_text("regola di prova\n")
        ag, fr, _ = _agent(e, FakeCore(core.Outcome(True, "Claude")), [{"text": "Turno 1/10"}, {"text": "Ciao!"}])
        assert "## Turno" not in ag._system_text(chat=True)
        with offline():
            run(ag.run_turn("ciao"))
        assert ag.last_reply == "Ciao!" and "[Turno 1/10]" in ag.ui.notices
        assert any("ripetuto solo il contatore" in n for n in ag.ui.notices)
        assert "## Turno" not in ag.ctx.system_prompt
        ag.ui.notices.clear()
        fr.scripts = [{"text": "Ciao di nuovo"}]
        run(ag.run_turn("ciao"))                       # tornati in linea (P5): il contatore c'è
        assert ag.ui.notices[0] == "[Turno 2/10]" and ag.last_reply


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix65: {len(tests)}/{len(tests)} OK")
