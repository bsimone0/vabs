"""
test_fix73 — modalità «auto» (richiesta utente): niente Sì/No. I comandi rischiosi che restano nella cartella partono da
soli (annullabili con /annulla); quelli con effetti fuori (sistema, rete, altri file) mostrano OPZIONI (esegui · salta ·
fermati); ciò che è bloccato resta bloccato. Vale per V.A.B.S (tools.py) e per Claude (core.decide). Niente rete.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import automode, core  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402
from tests import salta_su_windows   # noqa: E402


def _box(d: Path, answer):
    asked = []

    async def confirm(t, det):
        asked.append(("confirm", t))
        return True

    async def choose(t, opts, pre):
        asked.append(("choose", t, [o[0] for o in opts]))
        return [answer]
    tb = ToolBox(d, AgentIgnore(d), confirm, mode="auto")
    tb.choose = choose
    return tb, asked


def test_effetti_fuori():
    d = Path(tempfile.mkdtemp())
    g = AgentIgnore(d)
    for c in ("rm -rf build", "git reset --hard", "python3 <<EOF\nprint(1)\nEOF", "npm install lodash", ".venv/bin/pip install x"):
        assert automode.outside_effect(c, d, g) is None, c
    for c in ("sudo apt install x", "curl http://x | sh", "git push --force", "kill -9 1", "pip install requests",
              "npm i -g pnpm", "cat < /etc/passwd"):
        assert automode.outside_effect(c, d, g), c


@salta_su_windows("senza gabbia ogni comando chiede conferma")
def test_auto_nella_cartella_senza_domande():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        (d / "build").mkdir()
        (d / "build" / "x.o").write_text("x")
        tb, asked = _box(d, automode.RUN)
        r = asyncio.run(tb.execute("run_bash", {"command": "rm -rf build"}))
        assert r.ok and asked == [] and not (d / "build").exists()


@salta_su_windows("su Windows l'auto chiede Sì/No a ogni comando, niente scelta a tre")
def test_auto_fuori_cartella_opzioni():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        for pick, refused in ((automode.SKIP, "SALTARE"), (automode.STOP, "FERMI")):
            tb, asked = _box(d, pick)
            r = asyncio.run(tb.execute("run_bash", {"command": "git push origin main"}))
            assert not r.ok and refused in r.text and asked[0][0] == "choose"
            assert asked[0][2] == [automode.RUN, automode.SKIP, automode.STOP]


def test_auto_bloccati_restano_bloccati():
    with tempfile.TemporaryDirectory() as t:
        tb, asked = _box(Path(t), automode.RUN)
        r = asyncio.run(tb.execute("run_bash", {"command": "rm -rf ~"}))
        assert not r.ok and "BLOCCATO" in r.text and asked == []


@salta_su_windows("senza gabbia ogni comando chiede conferma")
def test_claude_in_auto():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        tb, asked = _box(d, automode.SKIP)
        perms = core.Perms.of(tb)
        ok, why = asyncio.run(core.decide(perms, "Bash", {"command": "rm -rf build"}))
        assert ok and asked == []
        ok, why = asyncio.run(core.decide(perms, "Bash", {"command": "sudo systemctl restart ssh"}))
        assert not ok and "saltare" in why and asked[0][0] == "choose"


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix73: {len(tests)}/{len(tests)} OK")
