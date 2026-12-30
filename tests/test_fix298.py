"""fix298 — «annulla» non cancella più i file che c'erano già quando la richiesta ha tolto una regola da .gitignore."""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

import tests.stubs  # noqa: F401
from vabs import undo


STRANO = {} if os.name == "nt" else {":(top)strano[1].dati": "due punti"}   # nome vietato su Windows


def _casa(d: str) -> Path:
    r = Path(d) / "progetto"; r.mkdir()
    return r


def test_annulla_lascia_i_file_che_c_erano_gia():
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d + "/dati", "LOCALAPPDATA": d + "/dati", "HOME": d}):
        r = _casa(d)
        (r / ".gitignore").write_text("*.dati\nfoto/\n/solo-qui.txt\n"); (r / "a.txt").write_text("uno")
        (r / "sotto").mkdir(); (r / "sotto/.gitignore").write_text("note.txt\n")
        prima = {"conti.dati": "miei", "foto/estate è.txt": "mare", "solo-qui.txt": "qui", "sotto/note.txt": "sotto", "sotto/altri.dati": "x", **STRANO}
        for p, t in prima.items():
            (r / p).parent.mkdir(exist_ok=True); (r / p).write_text(t)
        undo.begin_turn(r, "togli le regole"); undo.snapshot(r, "prima")
        (r / ".gitignore").write_text("# niente\n"); (r / "sotto/.gitignore").unlink()
        (r / "a.txt").write_text("due"); (r / "nuovo.txt").write_text("creato"); (r / "sotto/nuovo2.txt").write_text("creato")
        pv = undo.preview(r)
        assert {p for _, p in pv["changes"]} == {".gitignore", "sotto/.gitignore", "a.txt", "nuovo.txt", "sotto/nuovo2.txt"}, pv["changes"]
        undo.restore(r, pv)
        assert {p: (r / p).read_text() for p in prima} == prima
        assert (r / "a.txt").read_text() == "uno" and not (r / "nuovo.txt").exists() and not (r / "sotto/nuovo2.txt").exists()
        assert (r / ".gitignore").read_text().startswith("*.dati") and (r / "sotto/.gitignore").is_file()


def test_se_le_regole_non_si_leggono_non_si_toglie_niente():
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d + "/dati", "LOCALAPPDATA": d + "/dati", "HOME": d}):
        r = _casa(d); (r / ".gitignore").write_text("*.dati\n"); (r / "x.dati").write_text("miei")
        undo.begin_turn(r, "x"); undo.snapshot(r, "prima"); (r / ".gitignore").write_text("\n"); (r / "nuovo.txt").write_text("n")
        vero = undo._git

        def rotto(root, *a, **k):
            if a[0] == "check-ignore":
                return mock.Mock(returncode=128, stdout=b"")
            return vero(root, *a, **k)
        with mock.patch.object(undo, "_git", rotto):
            undo.restore(r, undo.preview(r))
        assert (r / "x.dati").read_text() == "miei" and (r / ".gitignore").read_text() == "*.dati\n"


if __name__ == "__main__":
    tests_ = [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    bad = 0
    for n, f in tests_:
        try:
            f(); print("ok", n)
        except Exception as e:  # noqa: BLE001
            bad += 1; traceback.print_exc(); print("FAIL", n, type(e).__name__, str(e)[:300])
    print(f"test_fix298: {len(tests_) - bad}/{len(tests_)}")
    sys.exit(1 if bad else 0)
