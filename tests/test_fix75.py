"""
test_fix75 — AUTOCOLLAUDO: V.A.B.S rifà da solo tutte le prove (backup, suite, collaudo automatico, controllo teorico,
correzioni in modalità auto, ripristino se peggiora) + verifica: un test già rotto PRIMA della richiesta non è colpa
della modifica (B7 «non creare il modulo»). Niente rete: script, suite e agente finti.
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_step11 import env, run  # noqa: E402
from vabs import autotest, undo, verify  # noqa: E402
from tests import posix_mode   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_catalogo_e_prove_automatiche():
    if autotest.missing_private(ROOT):   # fix110: copia pubblica, il collaudo vero non c'è (test_fix110 prova l'assenza)
        print("  (collaudo privato assente: catalogo reale non verificabile in questa copia)")
        return
    items = autotest.catalog(ROOT)
    ids = [i.id for i in items]
    assert len(items) >= 116 and {"A1", "P4", "N4", "O14", "Z5"} <= set(ids) and "M1" not in ids   # la chiavetta è ritirata da fix128
    p2 = next(i for i in items if i.id == "P2")
    assert p2.sec.startswith("P") and "prova.txt" in p2.how and "<code>" not in p2.how
    sc = autotest.scripted_ids(ROOT)
    assert {"B1", "D5", "G2", "J3", "A4", "B10", "A1", "C8"} <= sc and "P2" not in sc
    assert "test_fix75" in autotest.suite_names(ROOT)


def test_lettura_risultati():
    r = autotest.parse_results("B1 OK Claude Sonnet\nB2 KO test rossi\nA4 pronta: True in 3.1s · risposta: True in 1.6s\nB2 OK\n")
    assert r["B1"][0] and not r["B2"][0] and r["A4"] == (True, "risposta in 1.6 s")
    t = autotest.parse_theory("bla\nM1 | OK | start.py:120 home_install\n- H3: DUBBIO — push.py:88\nZ5 | ko | manca url\n")
    assert t == {"M1": ("OK", "start.py:120 home_install"), "H3": ("DUBBIO", "push.py:88"), "Z5": ("KO", "manca url")}


def _repo(d: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=d, check=True)
    (d / ".gitignore").write_text(".env\n")
    (d / "a.py").write_text("A = 1\n")
    (d / ".env").write_text("SEGRETO=1\n")
    subprocess.run(["git", "add", "-A"], cwd=d, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"], cwd=d, check=True)
    (d / "b.py").write_text("B = 1\n")   # non ancora in git: deve finire nel backup
    return d


def test_backup_e_ripristino():
    with tempfile.TemporaryDirectory() as t1, tempfile.TemporaryDirectory() as t2:
        root, data = _repo(Path(t1)), Path(t2)
        arc = autotest.backup_project(root, data)
        assert posix_mode(arc, 0o600) == 0o600
        import tarfile
        names = tarfile.open(arc).getnames()
        assert "a.py" in names and "b.py" in names and ".env" not in names and any(n.startswith(".git") for n in names)
        (root / "a.py").write_text("A = 2\n")
        (root / "nuovo.py").write_text("x\n")
        (root / ".env").write_text("SEGRETO=2\n")
        gone = autotest.restore_project(root, arc)
        assert (root / "a.py").read_text() == "A = 1\n" and not (root / "nuovo.py").exists() and gone == ["nuovo.py"]
        assert (root / ".env").read_text() == "SEGRETO=2\n"   # .env mai toccato


class FakeAgent:
    def __init__(self, root: Path):
        self.root, self.replies, self.last_reply, self.prompts, self.core = root, 0, "", [], None

    async def run_turn(self, prompt):
        self.prompts.append(prompt)
        if "correzioni" in prompt:
            (self.root / "a.py").write_text("A = 'rotto'\n")   # una «correzione» che rompe la suite
            self.last_reply = "X1 | CORRETTO | a.py:1"
        else:
            self.last_reply = "\n".join(f"{i} | OK | file.py:1" for i in __import__("re").findall(r"- ([A-Z]\d+) ", prompt))

    def clear(self):
        pass


def test_giro_completo_torna_al_backup_se_peggiora():
    with tempfile.TemporaryDirectory() as t1, tempfile.TemporaryDirectory() as t2:
        root, data = _repo(Path(t1)), Path(t2)
        (root / "docs").mkdir()
        (root / "docs" / "collaudo.html").write_text('const S = [\n {k:"M",t:"Chiavetta",pre:"",items:[\n'
                                                    '  ["M1",1,"Sul PC","<code>sh avvia.sh</code>","Si apre"],\n'
                                                    '  ["M2",1,"Altro PC","x","y"]]}];\nconst Z = [\n ["Z1","Funzione nuova"]\n];\n')
        (root / "CLAUDE.md").write_text("Test: for t in test_x test_y; do x; done\n")
        calls = {"suite": 0}

        async def fake_suite(r, names, par=3):
            calls["suite"] += 1
            ok = (r / "a.py").read_text() == "A = 1\n"
            return [("tests/test_x.py", True, ""), ("tests/test_y.py", ok, "" if ok else "AssertionError")]

        async def fake_scripts(r, only=None):
            r.scripts.update({"M2": (False, "chiavetta non trovata")})
        real = autotest.run_suite, autotest.run_scripts
        autotest.run_suite, autotest.run_scripts = fake_suite, fake_scripts
        notes = []
        try:
            r = asyncio.run(autotest.run(root, data, FakeAgent, notify=lambda t, b: notes.append(t)))
        finally:
            autotest.run_suite, autotest.run_scripts = real
        assert r.theory.get("M1", ("", ""))[0] == "OK" and r.theory.get("Z1", ("", ""))[0] == "OK"
        assert r.fixes and r.restored and (root / "a.py").read_text() == "A = 1\n"   # peggiorava: backup ripristinato
        assert r.report_path.exists() and "MODIFICHE ANNULLATE" in r.report_path.read_text() and notes
        assert len(list((data / "backups").glob("progetto-*.tar.gz"))) == 2      # backup + versione modificata salvata


def test_verifica_ignora_test_gia_rotti_prima():
    from vabs import sandbox
    if not sandbox.available():   # fix260: senza gabbia (Windows) i test collegati non partono da soli, e si dice
        with env() as e:
            t = e.work / "test_z.py"
            t.write_text("raise SystemExit('eseguito fuori dalla gabbia')\n")
            rep = verify.Report(tests=run(verify.run_tests(e.work, [t])))
            assert not rep.failed and "NON eseguiti" in rep.summary(), rep.summary()
        return
    with env() as e:
        root = e.work
        (root / "tests").mkdir()
        (root / "tests" / "__init__.py").write_text("")
        (root / "mod.py").write_text("X = 1\n")
        (root / "tests" / "test_mod.py").write_text("import sys\nsys.path.insert(0,'.')\nimport mod\nimport inesistente_xyz\n")
        undo.begin_turn(root, "fai passare il test senza creare il modulo")
        undo.snapshot(root, "prima")
        (root / "mod.py").write_text("X = 2\n")
        rep = run(verify.verify(root))
        assert not rep.failed and rep.before == ["tests/test_mod.py"] and "già rotti" in rep.summary()
        (root / "tests" / "test_ok.py").write_text("import sys\nsys.path.insert(0,'.')\nimport mod\nassert mod.X == 2\n")
        undo.begin_turn(root, "seconda richiesta")
        undo.snapshot(root, "prima")
        (root / "mod.py").write_text("X = 3\n")   # rompe test_ok, che prima andava: questa è colpa della modifica
        rep = run(verify.verify(root))
        assert rep.failed and "tests/test_ok.py" in rep.summary()


def test_comando_in_chat():
    from vabs.commands import HELP_ROWS, Commands
    assert any(c.startswith("/autocollaudo") for c, _ in HELP_ROWS) and hasattr(Commands, "_c_autocollaudo")


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix75: {len(tests)}/{len(tests)} OK")
