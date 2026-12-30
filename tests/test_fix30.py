"""
test_fix30 — Le regole di Claude Code valgono anche per V.A.B.S (vabs/rules.py: CLAUDE.md globale + progetto + @import,
contatore [Turno X/10] e avvisi, regole passate anche al cervello Claude) e controlli d'integrità a ogni avvio
(vabs/integrity.py: con un errore V.A.B.S non parte). Niente rete.
"""
from __future__ import annotations

import asyncio
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402  (installa gli stub)

from vabs import core, integrity, rules  # noqa: E402
from vabs.diagnostics import ERR, OK, WARN, Check  # noqa: E402
from tests import posix_mode   # noqa: E402
from tests import salta_su_windows   # noqa: E402

HERE = Path(__file__).resolve().parent.parent


def _rules(e, global_text="GLOBALE: rispondi in italiano"):
    g = e.root / "globale.md"
    g.write_text(global_text, encoding="utf-8")
    os.environ["VABS_RULES_GLOBAL"] = str(g)
    (e.work / "CLAUDE.md").write_text("PROGETTO: tutto gratuito\n@STATO.md\n", encoding="utf-8")
    (e.work / "STATO.md").write_text("STATO: fase F4\n", encoding="utf-8")


def test_rules_load_global_project_and_imports_with_budget():
    with env() as e:
        assert rules.load(e.work) == "" and rules.project_files(e.work) == []
        _rules(e)
        t = rules.load(e.work)
        assert t.index("GLOBALE") < t.index("PROGETTO") < t.index("STATO: fase F4"), t
        (e.work / "STATO.md").write_text("x" * 20_000, encoding="utf-8")
        t = rules.load(e.work, 3000)
        assert len(t) <= 3100 and "troncato" in t and "STATO.md" in t
        (e.work / "CLAUDE.md").write_text("@CLAUDE.md ciclo su se stesso, mail a@b.it non è un import", encoding="utf-8")
        assert len(rules.sources(e.work)) == 2       # globale + progetto, nessun ciclo, nessun import finto
        assert "ULTIMA" in rules.turn_note(10) and "Avvisa" in rules.turn_note(8) and "Avvisa" not in rules.turn_note(3)
        assert rules.turn_banner(3) == "[Turno 3/10]" and "⚠" in rules.turn_banner(9) and "/clear" in rules.turn_banner(10)


def test_agent_applies_rules_counts_turns_and_resets_on_clear():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "ok"))
        ag, fr, _ = _agent(e, fc, [{"text": "a"}])
        ag.auto = False
        fc.enabled = False                                               # gratuiti: niente regole se non c'è CLAUDE.md
        run(ag.run_turn("uno"))
        assert ag.replies == 0 and not any("Turno" in n for n in ag.ui.notices)
        _rules(e)
        for i in range(9):
            fr.scripts.append({"text": f"r{i}"})
            run(ag.run_turn(f"leggi il file numero {i} del progetto e riassumilo"))   # fix65: le chiacchiere non hanno la nota del turno
        assert ag.replies == 9 and "[Turno 1/10]" in ag.ui.notices and any("⚠" in n and "9/10" in n for n in ag.ui.notices)
        assert "GLOBALE" in ag.ctx.system_prompt and "STATO: fase F4" in ag.ctx.system_prompt
        assert "risposta 9 di 10" in ag.ctx.system_prompt
        fc.enabled = True                                                # cervello: regole nel primo messaggio, poi solo il turno
        run(ag.run_turn("dieci"))
        assert "PROGETTO" in fc.prompts[-1] and "ULTIMA" in fc.prompts[-1] and fc.prompts[-1].endswith("dieci")
        n = len(fc.prompts)
        run(ag.run_turn("undici"))                                       # fix51 (scelta utente): oltre il limite niente modelli
        assert len(fc.prompts) == n and ag.replies == 10 and any("limite raggiunto" in x for x in ag.ui.notices)
        ag.clear()
        assert ag.replies == 0
        run(ag.run_turn("nuova chat"))
        assert ag.replies == 1 and "PROGETTO" in fc.prompts[-1]
        un, _, _ = _agent(e, None, unattended=True)                     # lavori senza presidio: niente regole né contatore
        assert not un._rules_active() and "GLOBALE" not in un.ctx.system_prompt


def test_integrity_passes_on_real_project():
    checks = []
    for fn in (integrity.check_code, integrity.check_security, integrity.check_config):
        checks += fn(HERE)
    assert all(c.level == OK for c in checks), [c.line() for c in checks]


def test_integrity_blocks_on_broken_code_and_unsafe_env():
    with env() as e:
        pkg = e.home / "vabs"
        for f in integrity.CRITICAL:
            (pkg / f).write_text("x = 1\n", encoding="utf-8")
        assert integrity.check_code(e.home)[0].level == OK
        (pkg / "safety.py").write_text("def rotto(:\n", encoding="utf-8")
        (pkg / "rules.py").unlink()
        c = integrity.check_code(e.home)[0]
        assert c.level == ERR and "safety.py" in c.msg and "rules.py" in c.msg
        env_f = e.home / ".env"
        env_f.write_text("A=1\n", encoding="utf-8")
        env_f.chmod(0o644)
        (e.home / "providers.json").write_text("{rotto", encoding="utf-8")
        cs = integrity.check_config(e.home)
        assert posix_mode(env_f, 0o600) == 0o600 and any(c.level == WARN for c in cs) == (os.name != "nt")
        assert any(c.level == ERR and "providers.json" in c.msg for c in cs)
        checks = [Check("codice", ERR, "x"), Check("RAM", ERR, "poca"), Check("slot", WARN, "y")]
        assert [c.area for c in integrity.blocking(checks)] == ["codice"]
        assert "NON parte" in integrity.summary(checks)[0]
        assert integrity.summary([Check("a", OK, "")]) == ["controlli d'integrità: 1 OK"]


def test_integrity_full_run_and_local_model_off_is_only_a_warning():
    with env() as e:
        e.free.attest("groq")
        e.free.refresh()
        class R:
            providers = {"ollama": type("P", (), {"base_url": "http://127.0.0.1:9/v1"})()}
        loc = integrity.check_local(R())
        assert loc and loc[0].level == WARN and not integrity.blocking(loc)
        checks = asyncio.run(integrity.run(e.router, e.free, e.data, HERE, e.work))
        assert not integrity.blocking(checks), [c.line() for c in integrity.blocking(checks)]


def test_ollama_dropin_limits_and_context():
    import configparser
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    txt = (HERE / "systemd" / "ollama-vabs.conf").read_text(encoding="utf-8")
    cp.read_string("\n".join(l for l in txt.splitlines() if not l.startswith("Environment=")))
    assert cp["Service"]["MemoryMax"] == "4G" and cp["Service"]["CPUQuota"] == "600%" and cp["Unit"]["Wants"]
    for k in ("OLLAMA_HOST=127.0.0.1:11434", "OLLAMA_KEEP_ALIVE=2m", "OLLAMA_MAX_LOADED_MODELS=1", "OLLAMA_CONTEXT_LENGTH=8192"):
        assert f'Environment="{k}"' in txt, k
    import json
    ctx = int(next(l for l in txt.splitlines() if "CONTEXT_LENGTH" in l).split("=")[2].rstrip('"'))
    import tempfile
    from vabs import local_models
    with tempfile.TemporaryDirectory() as d:                          # il provider locale nasce da apply() sul PC di chi lo usa
        local_models.apply(d, "qwen2.5:1.5b")
        prov = {p["name"]: p for p in json.loads((Path(d) / "providers.local.json").read_text())["providers"]}
    assert prov["ollama"]["max_input_tokens"] < ctx                    # quello che V.A.B.S manda ci sta nel contesto


@salta_su_windows("PATH di un servizio systemd")
def test_claude_found_outside_path_like_in_systemd_service():
    from unittest import mock
    from vabs import claude_access
    from vabs.escalate import find_claude
    with env() as e, mock.patch.object(claude_access, "SUBSCRIPTION_LOGIN_ALLOWED", True):   # qui conta solo la ricerca
        fake = e.root / ".local" / "bin" / "claude"
        fake.parent.mkdir(parents=True)
        fake.write_text("#!/bin/sh\n", encoding="utf-8")
        fake.chmod(0o755)
        old = {k: os.environ.get(k) for k in ("PATH", "HOME", "VABS_CLAUDE_BIN")}
        try:
            os.environ.pop("VABS_CLAUDE_BIN", None)
            os.environ["PATH"], os.environ["HOME"] = "/usr/bin:/bin", str(e.root)    # PATH del servizio vabs-web
            assert find_claude() == str(fake)
            fake.unlink()
            assert find_claude() is None
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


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
