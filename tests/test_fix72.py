"""
test_fix72 — proposta «V.A.B.S più capace, pochi token» + consigli dati (effort):
  1. modifica di codice → almeno il modello medio (mai Haiku); 2. scheda progetto con lo stato RECENTE;
  4. verifica automatica dopo le modifiche (test collegati, corpus di attacchi, correzione affidata a Claude);
  ragionamento cambiato al volo (apply_flag_settings) e xhigh per opus sui compiti difficili;
  bug trovato dal corpus: «echo $(rm -rf ~)» faceva sollevare RuntimeError a expanduser. Niente rete.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import core, rules, undo, verify  # noqa: E402
from vabs.triage import Triage, is_code_change  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class Cat:
    models: list = []
    plan = ""

    def tier(self, a):
        return {"haiku": 1, "sonnet": 2, "opus": 3}.get(a or "", 2)

    def best(self, n):
        return {1: "haiku", 2: "sonnet", 3: "opus"}[n]

    def fit(self, m, cap):
        return m

    def cap_for(self, used):
        return 9

    def effort(self, m, e):
        return e

    def stale(self):
        return False

    def aliases(self):
        return ["haiku", "sonnet", "opus"]

    def lines(self):
        return "- haiku\n- sonnet\n- opus"


def test_effort_al_volo_senza_riavvio():
    line = json.loads(core.ClaudeCore.set_effort_line("xhigh"))
    assert line["request"] == {"subtype": "apply_flag_settings", "settings": {"effortLevel": "xhigh"}}

    class Stdin:
        def __init__(self):
            self.lines = []

        def write(self, b):
            self.lines.append(json.loads(b))

        async def drain(self):
            pass

    class Proc:
        returncode = None
        stdin = Stdin()

    class C(core.ClaudeCore):
        available = True

        def __init__(self):
            self._lock, self.model, self.effort, self.proc = asyncio.Lock(), "sonnet", "medium", Proc()
            self.paused_until, self._argv_effort = 0.0, "medium"

        async def _ask(self, text, ui, red):
            return core.Outcome(True, "ok")

        def pressure(self):
            return "ok", 0.1, 0.0

    c = C()
    proc = c.proc
    asyncio.run(c.ask("x", None, effort="high"))
    assert c.proc is proc and proc.stdin.lines[-1]["request"]["settings"]["effortLevel"] == "high"   # stesso processo


def test_opus_difficile_xhigh():
    with env() as e:
        ag, _, _ = _agent(e, FakeCore(core.Outcome(True, "ok")))
        ag.models, ag.skills = Cat(), None
        r = run(ag._core_route("fai un refactoring di tutto il progetto", ""))
        assert r[0] == "claude" and r[3] == "sonnet" and r[1] == core.EFFORT_HARD   # fix86b: difficile = sonnet alto
        r = run(ag._core_route("usa opus e fai un refactoring di tutto il progetto", ""))
        assert r[0] == "claude" and r[3] == "opus" and r[1] == "xhigh"            # il più potente solo se chiesto


def test_modifica_di_codice_almeno_sonnet():
    assert is_code_change("correggi il bug nella funzione parse() di utils.py")
    assert not is_code_change("spiegami cosa fa la funzione parse")

    async def haiku_says(system, user):
        return {"result": json.dumps({"chi": "haiku", "ragionamento": "low", "parole": []})}
    with tempfile.TemporaryDirectory() as d:
        t = Triage(Path(d), catalog=Cat())
        t.runner = haiku_says
        t._ask = lambda kind, sy, us: _dict({"chi": "haiku", "ragionamento": "low", "parole": []})
        dec = run(t.decide("aggiungi un test per la funzione somma in calc.py"))
        assert dec.chi == "sonnet" and dec.effort == "medium"
        dec = run(t.decide("spiegami la funzione somma in calc.py"))
        assert dec.chi == "haiku"


async def _dict(x):
    return x


def test_scheda_progetto_stato_recente():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "CLAUDE.md").write_text("# Regole\nregola uno\n## Mappa\n- a.py\n@STATO.md\n")
        (p / "STATO.md").write_text("# Stato\n" + "".join(f"riga vecchia {i}\n" for i in range(300)) + "## Ultimi\nULTIMA RIGA\n")
        old = os.environ.get("VABS_RULES_GLOBAL")
        os.environ["VABS_RULES_GLOBAL"] = ""
        try:
            c = rules.card(p)
        finally:
            if old is None:
                os.environ.pop("VABS_RULES_GLOBAL")
            else:
                os.environ["VABS_RULES_GLOBAL"] = old
        assert "regola uno" in c and "ULTIMA RIGA" in c and "riga vecchia 10\n" not in c and "# Stato" in c
        assert len(c) <= rules.CARD_CHARS


def _project(d: Path) -> Path:
    (d / "tests").mkdir()
    (d / "tests" / "__init__.py").write_text("")
    (d / "mod.py").write_text("def f():\n    return 1\n")
    (d / "tests" / "test_mod.py").write_text("import sys\nsys.path.insert(0, '.')\nimport mod\nassert mod.f() == 1\nprint('ok')\n")
    return d


def test_verifica_test_collegati():
    from vabs import sandbox
    if not sandbox.available():   # fix260: senza gabbia (Windows) i test collegati non partono da soli, e si dice
        with env() as e:
            t = e.work / "test_z.py"
            t.write_text("raise SystemExit('eseguito fuori dalla gabbia')\n")
            rep = verify.Report(tests=run(verify.run_tests(e.work, [t])))
            assert not rep.failed and "NON eseguiti" in rep.summary(), rep.summary()
        return
    with env() as e:
        root = _project(e.work)
        undo.begin_turn(root, "cambia f")
        undo.snapshot(root, "prima")
        (root / "mod.py").write_text("def f():\n    return 2\n")
        assert verify.turn_changes(root) == ["mod.py"]
        assert [t.name for t in verify.related_tests(root, ["mod.py"])] == ["test_mod.py"]
        rep = run(verify.verify(root))
        assert rep.failed and "falliti: tests/test_mod.py" in rep.summary()
        (root / "mod.py").write_text("def f():\n    return 1\n")
        assert not run(verify.verify(root)).failed


def test_corpus_di_attacchi_sul_codice_vero():
    found = run(verify.attack_check(ROOT))   # fix260: nella gabbia, col Python del progetto: senza .venv o gabbia lo dice
    assert [x for x in found if not x.startswith(verify.SKIPPED)] == [], found
    if found:
        print("SALTATO:", found)


def test_expanduser_utente_inesistente():
    from vabs.agentignore import AgentIgnore
    from vabs.safety import classify_command
    with tempfile.TemporaryDirectory() as d:
        assert classify_command("echo $(rm -rf ~)", "normal", Path(d), AgentIgnore(Path(d))).level != "auto"


def test_agente_affida_la_correzione_a_claude():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "corretto"))
        ag, fr, _ = _agent(e, fc, [{"text": "fatto"}])
        ag.verify_on, ag.auto = True, False
        bad = verify.Report(files=["mod.py"], tests=[("tests/test_mod.py", False, "AssertionError")])
        calls = []

        async def fake_verify(root, files=None, haiku=None, redact=None, redteam=None):
            calls.append(files)
            return bad if len(calls) == 1 else verify.Report(files=["mod.py"], tests=[("tests/test_mod.py", True, "")])
        real_v, real_c = verify.verify, verify.turn_changes
        verify.verify, verify.turn_changes = fake_verify, lambda root: ["mod.py"]
        try:
            run(ag.run_turn("cambia la funzione f in mod.py"))
        finally:
            verify.verify, verify.turn_changes = real_v, real_c
        assert any("✗ verifica automatica" in n for n in ag.ui.notices)
        assert "VERIFICA AUTOMATICA FALLITA" in fc.prompts[-1] and "AssertionError" in fc.prompts[-1]
        assert any(n.startswith("✓ dopo la correzione") for n in ag.ui.notices)


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix72: {len(tests)}/{len(tests)} OK")
