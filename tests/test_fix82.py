"""
test_fix82 — «ricorda che …» si salva DAVVERO, senza modelli: in chat vera un gratuito rispose «Ricevuto» senza chiamare
remember (niente in VABS.md né nel vault). Ora V.A.B.S riconosce la frase e salva da sé (VABS.md + memoria lunga).
Non scatta per promemoria («ricordami di…»), domande, testi lunghi o su più righe.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import core  # noqa: E402
from vabs.memory import remember_request  # noqa: E402


def test_riconoscimento():
    assert remember_request("ricorda che preferisco i commenti in italiano") == "preferisco i commenti in italiano"
    assert remember_request("Ricordati: i test si lanciano con pytest -q.") == "i test si lanciano con pytest -q"
    assert remember_request("tieni a mente che la porta è 8080") == "la porta è 8080"
    for no in ("ricordami di comprare il latte", "ti ricordi che file abbiamo toccato?", "ricorda che cosa abbiamo fatto?",
               "ricorda che x\ne poi rifai i test", "ricorda che " + "a" * 400, "cosa ricordi?", "ricordo che ieri…"):
        assert remember_request(no) is None, no


def test_agente_salva_senza_modelli():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "Claude"))
        ag, fr, _ = _agent(e, fc, [{"text": "Ricevuto."}])
        run(ag.run_turn("ricorda che preferisco i commenti in italiano"))
        assert ag.last_reply.startswith("✓ Ricordato"), ag.last_reply
        assert fc.prompts == [] and fr.scripts == [{"text": "Ricevuto."}]          # nessun modello interpellato
        assert "- preferisco i commenti in italiano" in (Path(ag.tools.root) / "VABS.md").read_text()


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix82: {len(tests)}/{len(tests)} OK")
