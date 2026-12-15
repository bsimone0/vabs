"""
test_fix50 — collaudo B3: «riprendi» dopo un lavoro di Claude finiva ai gratuiti come «chiacchiera» (<25 caratteri) e il
modello locale da 3B ripeteva lo stesso riassunto una decina di volte. Ora: un breve seguito resta a chi lavorava (stesso
modello e ragionamento); una risposta che gira in tondo viene interrotta; lo smistamento interrotto (Esc) resta nel log.
"""
from __future__ import annotations

import asyncio
import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_fix35 import fake_haiku  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import core  # noqa: E402
from vabs.agent import is_followup, repeat_cut  # noqa: E402
from vabs.triage import Triage  # noqa: E402


def test_followup_words():
    for t in ("riprendi", "continua.", "sì, procedi", "ok vai avanti", "Riprova!"):
        assert is_followup(t), t
    for t in ("ciao, come va?", "come si fanno i pancake?", "riprendi " + "x" * 60, ""):
        assert not is_followup(t), t


def test_riprendi_stays_with_claude():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "fatto da Claude"))
        ag, fr, _ = _agent(e, fc, [{"text": "risposta gratuita"}])
        ag.triage = Triage(e.data, runner=fake_haiku([{"chi": "haiku", "ragionamento": "low", "parole": []}]))
        run(ag.run_turn("la divisione per zero deve restituire None: correggi e rilancia i test"))
        run(ag.run_turn("riprendi"))
        # fix72: una modifica di codice va almeno a Sonnet (medium); il seguito «riprendi» resta sullo stesso modello e livello
        assert fc.models == ["sonnet", "sonnet"] and fc.efforts == ["medium", "medium"] and fr.scripts, (fc.models, fc.efforts)
        assert any("seguito del lavoro di prima" in n for n in ag.ui.notices)
        ag.clear()
        run(ag.run_turn("riprendi"))            # chat nuova: niente lavoro da riprendere → regole normali
        assert len(fc.models) == 2 and ag.last_reply == "risposta gratuita"


def test_repetition_is_cut():
    block = "### Riepilogo del progetto\nIl progetto ora gestisce la divisione per zero restituendo None. I test sono aggiornati.\n\n"
    text = "Fatto.\n\n" + block * 10
    cut = repeat_cut(text)
    assert cut is not None and text[:cut].count("Riepilogo del progetto") <= 2
    assert repeat_cut("una risposta normale " + "diversa %d " * 1 % 1) is None
    with env() as e:
        fc = FakeCore(core.Outcome(True, "Claude"))
        ag, _, _ = _agent(e, fc, [{"text": text}])
        ag.core = None
        run(ag.run_turn("riassumi"))
        assert ag.last_reply.count("Riepilogo del progetto") <= 2, ag.last_reply
        assert any("in tondo" in n for n in ag.ui.notices)


def test_triage_cancel_is_logged():
    with env() as e:
        async def slow(system, user):
            await asyncio.sleep(10)
        t = Triage(e.data, log_path=e.root / "c.jsonl", runner=slow)

        async def go():
            task = asyncio.create_task(t.decide("spiegami la funzione divisione"))   # fix133: non codice → Haiku
            await asyncio.sleep(0.05)
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        run(go())
        rows = [json.loads(l) for l in (e.root / "c.jsonl").read_text().splitlines()]
        assert rows[-1]["error"] == "interrotto" and rows[-1]["ok"] is False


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
