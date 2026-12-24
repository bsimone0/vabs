"""
test_fix100 — gli archivi di annullamento non finiscono più nella cartella dati vera per colpa di test o diagnostica.
VABS_UNDO_DIR sposta undo (senza: data_dir()/undo come prima), tests/__init__ la mette nella cartella temporanea del giro,
diagnostics.check_tools (eseguita a OGNI avvio dai controlli d'integrità) usa ToolBox(snapshots=False). Si controlla
anche dal vero che i test che prima sporcavano (fix93, fix92, fix73, fix96, step3) non aggiungano nulla a ~/.local/share/vabs/undo.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from vabs import config, diagnostics, undo  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DIRTY = ("test_fix93", "test_fix92", "test_fix73", "test_fix96", "test_step3")


def _yes():
    async def yes(_t: str, _d: str) -> bool:
        return True
    return yes


def _entries(d: Path) -> set[str]:
    return set(os.listdir(d)) if d.is_dir() else set()


def test_tests_use_temp_undo_dir():
    tmp = os.environ["VABS_TEST_TMP"]
    assert os.environ["VABS_UNDO_DIR"] == os.path.join(tmp, "undo")
    g = undo.git_dir(Path("/qualsiasi"))
    assert Path(tmp) in g.parents and g.parent == Path(tmp) / "undo"
    assert config.data_dir() not in g.parents


def test_default_unchanged_without_variable():
    with tempfile.TemporaryDirectory() as d, \
            mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
        saved = os.environ.pop("VABS_UNDO_DIR")
        try:
            assert undo.undo_base() == config.data_dir() / "undo"
            g = undo.git_dir(Path("/progetto"))
            assert g.parent == Path(d) / "vabs" / "undo" and g.name.endswith(".git") and len(g.stem) == 16
            os.environ["VABS_UNDO_DIR"] = "  "   # vuota = come non impostata
            assert undo.undo_base() == config.data_dir() / "undo"
        finally:
            os.environ["VABS_UNDO_DIR"] = saved


def test_toolbox_snapshots_default_on():
    """Comportamento normale invariato: edit/write/bash creano l'istantanea (nella cartella undo del giro di test)."""
    if not undo.enabled():
        raise AssertionError("git o VABS_UNDO non disponibili: prova obbligatoria non eseguibile")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "a.py").write_text("x = 1\n")
        box = ToolBox(root, AgentIgnore(root), _yes())
        assert box.snapshots is True
        r = asyncio.run(box.execute("edit_file", {"path": "a.py", "old_str": "x = 1", "new_str": "x = 2"}))
        assert r.ok, r.text
        g = undo.git_dir(root)
        assert (g / "HEAD").exists() and undo.history(root), "istantanea mancante"


def test_toolbox_snapshots_off():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "a.py").write_text("x = 1\n")
        box = ToolBox(root, AgentIgnore(root), _yes(), snapshots=False)
        r = asyncio.run(box.execute("edit_file", {"path": "a.py", "old_str": "x = 1", "new_str": "x = 2"}))
        assert r.ok and (root / "a.py").read_text() == "x = 2\n"
        r = asyncio.run(box.execute("write_file", {"path": "b.py", "content": "y = 1\n"}))
        assert r.ok
        assert not undo.git_dir(root).exists() and not undo.git_dir(root).with_suffix(".turn").exists()


def test_check_tools_leaves_no_undo():
    """Senza VABS_UNDO_DIR (come all'avvio vero) e con una cartella dati finta: la diagnostica non crea archivi."""
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
        saved = os.environ.pop("VABS_UNDO_DIR")
        try:
            base = undo.undo_base()
            assert base == Path(d) / "vabs" / "undo"
            checks = asyncio.run(diagnostics.check_tools())
            assert checks and checks[0].level == diagnostics.OK, checks
            assert _entries(base) == set(), _entries(base)
        finally:
            os.environ["VABS_UNDO_DIR"] = saved


def test_dirty_tests_leave_real_undo_untouched():
    """Dal vero: i test che prima sporcavano girano come nella suite; la cartella undo REALE non cambia."""
    env = {k: v for k, v in os.environ.items() if k not in ("VABS_TEST_TMP", "VABS_UNDO_DIR", "TMPDIR")}
    real = config.data_dir() / "undo"   # dove andrebbero senza VABS_UNDO_DIR (default invariato, vedi sopra)
    before = _entries(real)
    for t in DIRTY:
        r = subprocess.run([sys.executable, "-m", f"tests.{t}"], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, errors="replace", timeout=300)
        last = (r.stdout.strip().splitlines() or [""])[-1]
        print(f"    {t}: {last}")
    new = _entries(real) - before
    assert not new, f"voci nuove nella cartella undo reale: {sorted(new)}"
    assert before <= _entries(real), "voci esistenti sparite"


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests_:
        try:
            t()
            ok += 1
            print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback
            print("  FAIL ", t.__name__)
            traceback.print_exc()
    print(f"test_fix100: {ok}/{len(tests_)} OK")
