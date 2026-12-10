"""
test_fix37 — G1 annulla automatico (undo.py): istantanea git privata prima di write/edit/bash del vecchio agente e di
Edit/Write/Bash di Claude (core.decide); «annulla l'ultima modifica» a parole (niente LLM) e /annulla con Sì/No;
il repo dell'utente non viene toccato; segreti (.env) esclusi. Niente rete.
"""
from __future__ import annotations

import subprocess
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import Asked, FakeCore, _agent, perms  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import core, undo  # noqa: E402
from vabs.commands import Commands  # noqa: E402


def test_tools_snapshot_and_undo_by_words():
    with env() as e:
        (e.work / "a.txt").write_text("uno\n")
        ag, fr, tb = _agent(e, None)
        run(tb.execute("edit_file", {"path": "a.txt", "old_str": "uno", "new_str": "due"}))
        run(tb.execute("write_file", {"path": "sub/nuovo.txt", "content": "x"}))
        assert (e.work / "a.txt").read_text() == "due\n" and (e.work / "sub/nuovo.txt").exists()
        assert len(undo.history(e.work)) == 2
        run(ag.run_turn("annulla l'ultima modifica"))            # toglie il file nuovo (e la cartella vuota)
        assert not (e.work / "sub").exists() and (e.work / "a.txt").read_text() == "due\n"
        assert "annullata" in ag.last_reply and fr.scripts == [] and tb.confirm.asked
        run(ag.run_turn("per favore annulla la modifica"))        # poi riporta a.txt com'era
        assert (e.work / "a.txt").read_text() == "uno\n"
        run(ag.run_turn("annulla l'ultima modifica"))
        assert "niente da annullare" in ag.last_reply


def test_refused_and_bash_and_command():
    with env() as e:
        (e.work / "a.txt").write_text("uno\n")
        ag, fr, tb = _agent(e, None)
        run(tb.execute("run_bash", {"command": "echo tre > a.txt"}))
        assert (e.work / "a.txt").read_text() == "tre\n"
        tb.confirm.answer = False
        cm = Commands(ag, None, tb, e.free, ag.store, e.data, e.work)
        res = run(cm.run("/annulla", ""))
        assert "rifiutato" in res.text and (e.work / "a.txt").read_text() == "tre\n"
        assert "run_bash" in run(cm.run("/annulla", "lista")).text
        tb.confirm.answer = True
        res = run(cm.run("/annulla", ""))
        assert "ripristinato: a.txt" in res.text and (e.work / "a.txt").read_text() == "uno\n"


def test_claude_decide_snapshots_and_user_repo_untouched():
    with env() as e:
        subprocess.run(["git", "init", "-q", str(e.work)], check=True)
        (e.work / "a.txt").write_text("uno\n")
        (e.work / ".env").write_text("SEGRETO=1\n")
        p, _ = perms(e.work)
        assert run(core.decide(p, "Edit", {"file_path": str(e.work / "a.txt"), "old_string": "uno", "new_string": "due"}))[0]
        (e.work / "a.txt").write_text("due\n")                      # la modifica la fa Claude
        sha = undo._rev(e.work, undo.REF)
        files = undo._git(e.work, "ls-tree", "-r", "--name-only", sha).stdout.decode().split()
        assert files == ["a.txt"]                                    # .env (segreti) e .git esclusi
        user = subprocess.run(["git", "-C", str(e.work), "for-each-ref"], capture_output=True, text=True).stdout
        assert "vabs" not in user and not (e.work / ".git" / "refs" / "vabs").exists()
        pv = undo.preview(e.work)
        assert pv and pv["changes"] == [("M", "a.txt")]
        undo.restore(e.work, pv)
        assert (e.work / "a.txt").read_text() == "uno\n" and undo._rev(e.work, undo.REDO)
        assert run(core.decide(p, "Bash", {"command": "ls"}))[0]     # comando automatico: istantanea senza Sì/No


def test_phrases_and_off():
    for t in ("annulla l'ultima modifica", "Annulla le ultime modifiche", "torna indietro con le modifiche",
              "ripristina il cambiamento di prima"):
        assert undo.is_undo_request(t), t
    for t in ("annulla", "spiegami come annullare una modifica in git con un esempio lungo e dettagliato per favore " * 2,
              "modifica il file"):
        assert not undo.is_undo_request(t), t
    with env() as e:
        import os
        os.environ["VABS_UNDO"] = "off"
        try:
            assert undo.snapshot(e.work, "x") is None
        finally:
            os.environ.pop("VABS_UNDO")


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
