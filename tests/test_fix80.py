"""
test_fix80 — AUTOCOLLAUDO PARALLELO: gira mentre l'utente fa le sue prove. Cartella propria (~/prova-vabs-auto,
passata a giro.sh e b10.py con VABS_PROVA), niente app web (webtest fa /clear sulla chat dell'utente), niente teoria
né correzioni, e MAI ripristino del backup (un test peggiorato è colpa delle modifiche dell'utente). Niente rete.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import autotest  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _fake(calls: list, suite_after_ok: bool):
    """Sostituisce processi, suite e backup: registra cosa sarebbe partito."""
    async def proc(cmd, cwd, timeout, env=None):
        calls.append((cmd, Path(cwd), dict(env or {})))
        return "B1 OK nota\n"
    state = {"n": 0}

    async def suite(root, names, par=3):
        state["n"] += 1
        calls.append(("suite", par))
        return [("test_x", state["n"] == 1 or suite_after_ok, "")]
    autotest._proc, autotest.run_suite = proc, suite
    autotest.suite_names = lambda root: ["test_x"]
    autotest.backup_project = lambda root, data: Path(data) / "finto.tar.gz"
    autotest.restore_project = lambda root, arc: calls.append(("RIPRISTINO",)) or []
    import vabs.backup as b
    b.make = lambda data: Path(data) / "dati.tar.gz"


def _run(tmp: Path, suite_after_ok: bool, **kw):
    saved = (autotest._proc, autotest.run_suite, autotest.suite_names, autotest.backup_project,
             autotest.restore_project, autotest.PROVA_PAR, autotest.PROVA)
    calls: list = []
    try:
        autotest.PROVA_PAR, autotest.PROVA = tmp / "prova-vabs-auto", tmp / "prova-vabs"
        _fake(calls, suite_after_ok)
        root = tmp / "proj"
        (root / "logs").mkdir(parents=True, exist_ok=True)
        r = asyncio.run(autotest.run(root, tmp / "data", lambda _r: (_ for _ in ()).throw(AssertionError("agente!")), **kw))
    finally:
        (autotest._proc, autotest.run_suite, autotest.suite_names, autotest.backup_project,
         autotest.restore_project, autotest.PROVA_PAR, autotest.PROVA) = saved
    return r, calls


def test_parallelo_cartella_propria_niente_web():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        r, calls = _run(tmp, True, parallel=True)
        procs = [c for c in calls if isinstance(c[0], list)]
        assert procs and all("webtest.py" not in " ".join(c[0]) for c in procs)
        assert all(c[2].get("VABS_PROVA") == str(tmp / "prova-vabs-auto") for c in procs)   # giro.sh e b10.py
        assert procs[0][1] == tmp / "prova-vabs-auto" and (tmp / "prova-vabs-auto" / ".git").exists()
        assert not (tmp / "prova-vabs").exists()   # la cartella dell'utente non si tocca
        assert ("suite", 1) in calls and any("app web non provata" in s for s in r.skipped)


def test_parallelo_mai_ripristino():
    with tempfile.TemporaryDirectory() as t:
        r, calls = _run(Path(t), False, parallel=True)
        assert ("RIPRISTINO",) not in calls and not r.restored
        assert any("NON ripristinato" in s for s in r.skipped)


def test_completo_ripristina_ancora():
    with tempfile.TemporaryDirectory() as t:
        r, calls = _run(Path(t), False, quick=True)
        assert ("RIPRISTINO",) in calls and r.restored


def test_script_e_comando():
    d = ROOT / "docs" / "collaudo-auto"
    if d.is_dir():   # fix111: gli script del collaudo con modelli veri esistono solo nell'ambiente privato
        giro = (d / "giro.sh").read_text()
        assert "P=${VABS_PROVA:-$HOME/prova-vabs}" in giro and "rm -rf ~/prova-vabs" not in giro
        assert "VABS_PROVA" in (d / "b10.py").read_text()
    from vabs.commands import HELP_ROWS
    assert any("parallelo" in c for c, _ in HELP_ROWS if c.startswith("/autocollaudo"))
    assert asyncio.run(autotest.cli("sbagliato", ROOT, Path(tempfile.gettempdir()), None)) == 1


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix80: {len(tests)}/{len(tests)} OK")
