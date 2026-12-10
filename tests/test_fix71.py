"""
test_fix71 (P15) — risposta dei gratuiti tagliata dal limite di token in uscita (finish_reason «length»): prima la delega
tornava a Claude «a metà file». Ora l'agente fa continuare il modello (max 3 volte) e la risposta finale è intera.
Il router passa finish_reason nell'evento «done». Niente rete.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import agent as agent_mod  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_continua_dopo_taglio():
    with env() as e:
        ag, fr, _ = _agent(e, None, [{"text": "def a():\n    ret", "finish": "length"},
                                     {"text": "urn 1\n", "finish": "stop"}])
        ag.auto = False
        run(ag.run_turn("scrivimi la funzione a"))
        assert ag.last_reply == "def a():\n    return 1\n" and fr.scripts == []
        assert any("tagliata" in n for n in ag.ui.notices)
        assert any(m.get("content") == agent_mod.CONTINUE_NOTE for m in ag.ctx.messages)


def test_massimo_tre_riprese():
    with env() as e:
        ag, fr, _ = _agent(e, None, [{"text": f"p{i} ", "finish": "length"} for i in range(5)])
        ag.auto = False
        run(ag.run_turn("testo lunghissimo"))
        assert ag.last_reply == "p0 p1 p2 p3 " and len(fr.scripts) == 1


def test_router_passa_finish_reason():
    src = (ROOT / "vabs" / "llm_router.py").read_text(encoding="utf-8")
    assert '"finish": finish' in src and "finish_reason" in src


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix71: {len(tests)}/{len(tests)} OK")
