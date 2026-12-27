"""
test_fix51 — correzioni dal collaudo (reparti A-G):
D4 `/mode strict` dato dopo l'avvio ora vale anche per Claude (Perms legge la ToolBox dal vivo) · D6 oltre la 10ª risposta
nessun modello viene chiamato · E3 «annulla» toglie TUTTE le modifiche dell'ultima richiesta · G7 i pulsanti speciali del menu
(consumi, dispositivi, notifiche…) non vengono più sovrascritti · G4 il Sì/No indica quale pezzo della catena è rischioso ·
C2 chiacchiera riconosciuta anche a metà chat · memoria: niente compiti delegati né riassunti illeggibili · C1 attesa dei
cooldown dei gratuiti limitata quando Claude può subentrare. Niente rete.
"""
from __future__ import annotations

import re
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_fix42 import SumRouter, chat, fresh  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import core, memory, undo  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.safety import risky_parts  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_d4_strict_mode_applies_to_claude_live():
    with env() as e:
        ag, _, tb = _agent(e, None)
        p = core.Perms.of(tb)
        tb.confirm.answer = False
        target = str(e.work / "x.txt")
        assert run(core.decide(p, "Write", {"file_path": target, "content": "x"}))[0]   # normal: automatica
        tb.mode = "strict"                                                              # /mode strict DOPO l'avvio
        ok, why = run(core.decide(p, "Write", {"file_path": target, "content": "x"}))
        assert not ok and "rifiutato" in why and tb.confirm.asked


def test_d6_no_model_after_turn_limit():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "risposta"))
        ag, _, _ = _agent(e, fc)
        ag.auto = False
        ag._rules_active = lambda: True
        ag.replies = 10
        run(ag.run_turn("un'altra domanda"))
        assert fc.prompts == [] and ag.replies == 10 and any("limite raggiunto" in n for n in ag.ui.notices)


def test_e3_undo_removes_whole_request():
    with env() as e:
        (e.work / "calc.py").write_text("v1\n")
        (e.work / "STATO.md").write_text("s1\n")
        ag, fr, tb = _agent(e, None)
        undo.begin_turn(e.work, "aggiungi la potenza con un test")
        run(tb.execute("edit_file", {"path": "calc.py", "old_str": "v1", "new_str": "v2"}))
        run(tb.execute("write_file", {"path": "test_calc.py", "content": "t"}))
        run(tb.execute("edit_file", {"path": "STATO.md", "old_str": "s1", "new_str": "s2"}))
        run(ag.run_turn("annulla l'ultima modifica"))
        assert (e.work / "calc.py").read_text() == "v1\n" and (e.work / "STATO.md").read_text() == "s1\n"
        assert not (e.work / "test_calc.py").exists()
        assert "aggiungi la potenza" in tb.confirm.asked[-1][1]
        assert all("turn:" not in h for h in undo.history(e.work))


def test_e3_second_request_undone_alone():
    with env() as e:
        (e.work / "a.txt").write_text("1\n")
        ag, fr, tb = _agent(e, None)
        undo.begin_turn(e.work, "prima")
        run(tb.execute("edit_file", {"path": "a.txt", "old_str": "1", "new_str": "2"}))
        undo.begin_turn(e.work, "seconda")
        run(tb.execute("edit_file", {"path": "a.txt", "old_str": "2", "new_str": "3"}))
        run(tb.execute("write_file", {"path": "b.txt", "content": "b"}))
        run(ag.run_turn("annulla l'ultima modifica"))
        assert (e.work / "a.txt").read_text() == "2\n" and not (e.work / "b.txt").exists()


def test_g7_special_chips_keep_their_handlers():
    html = (ROOT / "vabs" / "web_static" / "index.html").read_text()
    assert 'querySelectorAll("[data-cmd]")' in html
    assert not re.search(r'querySelectorAll\("#(?:tiles|opts|usage) button"\)', html)   # solo chi ha un comando: gli altri riquadri hanno la loro azione


def test_g4_confirm_names_risky_part():
    with tempfile.TemporaryDirectory() as d:
        r = Path(d)
        part = risky_parts("echo ciao > a.txt && cat a.txt && rm a.txt", "normal", r, AgentIgnore(r))
        assert "rm a.txt" in part and "echo" not in part
        assert risky_parts("rm a.txt", "normal", r, AgentIgnore(r)) == ""


def test_c2_chitchat_mid_chat():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "Claude"))
        ag, fr, _ = _agent(e, fc, [{"text": "Tutto bene, grazie!"}])
        for i in range(30):   # chat già lunga
            ag.ctx.add({"role": "user", "content": "lavoro " * 60})
        route = run(ag._core_route("ciao, come va?", ""))
        assert route[0] == "free" and "chiacchiera" in route[2]


def test_memory_skips_delegated_and_garbled():
    with tempfile.TemporaryDirectory() as d:
        data, work, _, store = fresh(d)
        memory._save_done(data, {})
        m = chat(store, work, "[claude] conta i test")
        m.origin = "claude"
        store.save(m, [{"role": "user", "content": "x"}])
        assert memory.pending(store, work, data) == []
        assert run(memory.summarize(SumRouter(["NEI​ENTE"]), "testo")) is None


def test_c1_wait_budget_when_claude_available():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "Claude"))
        ag, fr, _ = _agent(e, fc, [{"text": "ok"}])
        ag.core = None
        ag._claude_on = lambda: True
        run(ag.run_turn("domanda qualsiasi per i gratuiti"))
        assert fr.wait_budget == 20.0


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
