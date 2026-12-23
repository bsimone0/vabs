"""
test_fix33 — risparmio dell'abbonamento: domande generali (ricette, cultura) ai modelli gratuiti, lavoro sul PC a Claude;
/quota mostra anche la quota Claude; Claude scarica da solo un modello locale (Ollama via API, sempre Sì/No). Niente rete.
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent, perms  # noqa: E402
from tests.test_fix28 import HW, fake_http  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import core, local_models as lm  # noqa: E402
from vabs.commands import Commands  # noqa: E402
from vabs.mcp_server import TOOLS  # noqa: E402
from vabs.orchestrator import is_general  # noqa: E402
from vabs.sessions import SessionStore  # noqa: E402


def test_is_general():
    for t in ("mi dai la ricetta dei pancakes?", "chi ha vinto i mondiali del 2006?", "traduci in inglese buongiorno a tutti"):
        assert is_general(t), t
    for t in ("correggi il bug in agent.py", "lancia i test", "e perché?", "installa un modello più capace",
              "riassumi `README.md`", "come va la quota di claude?", "x" * 500):
        assert not is_general(t), t


def test_general_question_goes_to_free_models():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "risposta di Claude"))
        ag, _, _ = _agent(e, fc, [{"text": "gratis"}])
        ag.turn_task = "smart"
        r = lambda t, h="": run(ag._core_route(t, h))[0]  # noqa: E731
        assert r("mi dai la ricetta dei pancakes per 4 persone?") == "free"   # senza Haiku: regola fissa
        assert r("modifica il file main.py") == "claude"
        assert r("chiedi a claude la ricetta dei pancakes") == "claude"      # a parole, niente /claude


def test_quota_command_shows_claude_quota():
    async def go():
        with env() as e:
            c = core.ClaudeCore(e.work, data=e.data, binary=sys.executable, log_path=e.root / "c.jsonl")
            ag, fr, tb = _agent(e, c)
            fr.quota_text = lambda: ["gratuiti: ok"]
            cmds = Commands(ag, fr, tb, e.free, SessionStore(e.data), e.data, e.work)
            out = "\n".join((await cmds.run("quota", "")).lines)
            assert "gratuiti: ok" in out and "Abbonamento Claude" in out and "ancora sconosciuta" in out
            c.quota = {"windows": {"five_hour": {"utilization": 0.4, "resetsAt": 4102444800}}}
            out = "\n".join((await cmds.run("quota", "")).lines)
            assert "5 ore 40%" in out and "Cervello Claude: 0 richieste" in out
    run(go())


def test_pull_local_model():
    hw = lambda: HW  # noqa: E731
    assert "non attivo" in lm.pull("qwen2.5:1.5b", fake_http(fail=True), hw)
    assert lm.pull("x; rm -rf /", fake_http(), hw).startswith("ERRORE")
    assert "già scaricato" in lm.pull("qwen2.5:1.5b", fake_http(tags={"qwen2.5:1.5b": 1.9}), hw)
    big = max(lm.CATALOG, key=lambda c: c[2])[0]
    small = lambda: {**HW, "ram_total": 2.0, "ram_free": 1.0}  # noqa: E731
    assert "oltre il budget" in lm.pull(big, fake_http(), small)
    h = fake_http()
    out = lm.pull("qwen2.5:1.5b", h, hw)
    assert out.startswith("✓") and ("POST", "/api/pull", {"model": "qwen2.5:1.5b", "stream": False}) in h.calls


def test_download_tool_always_asks_and_is_offered():
    async def go():
        with env() as e:
            assert any(t["name"] == "scarica_modello_locale" for t in TOOLS)
            p, a = perms(e.work, answer=False)
            ok, _ = await core.decide(p, "mcp__vabs__scarica_modello_locale", {"modello": "qwen2.5:1.5b"})
            assert not ok and a.asked
            assert not (await core.decide(None, "mcp__vabs__scarica_modello_locale", {}))[0]   # senza utente: mai
            assert "scarica_modello_locale" in core.CORE_PROMPT and "DELEGA sempre" not in core.CORE_PROMPT
    run(go())


def test_fix34_free_failures_go_to_brain_with_squad_rule():
    from vabs.agent import SQUAD_NOTE
    with env() as e:
        fc = FakeCore(core.Outcome(True, "risposta di Claude"))
        ag, _, _ = _agent(e, fc)
        ag.claude = None                       # anche senza il vecchio ponte: col cervello acceso si scala a lui
        assert ag._claude_on()
        run(ag._escalate("ricetta difficile", "anti-stallo"))
        assert fc.prompts[-1].endswith(SQUAD_NOTE) and "SQUADRA INSUFFICIENTE" in core.CORE_PROMPT
        assert ag.last_reply == "risposta di Claude"
        ag._core_failed = True                 # il cervello ha già fallito in questo turno: non richiamarlo
        assert not ag._claude_on()


def test_fix34_commands_cleaned_and_one_switch():
    """Stato e comandi del cervello con l'accesso consentito (la politica di accesso è in test_fix127)."""
    from unittest import mock as _mock
    from vabs import claude_access as _ca
    with _mock.patch.object(_ca, "SUBSCRIPTION_LOGIN_ALLOWED", True):
        _test_fix34_commands_cleaned_and_one_switch_impl()


def _test_fix34_commands_cleaned_and_one_switch_impl():
    async def go():
        with env() as e:
            c = core.ClaudeCore(e.work, data=e.data, binary=sys.executable, log_path=e.root / "c.jsonl")
            ag, fr, tb = _agent(e, c)
            cmds = Commands(ag, fr, tb, e.free, SessionStore(e.data), e.data, e.work)
            for gone in ("orch", "fast", "smart", "long", "auto"):
                assert await cmds.run(gone, "") is None, gone
            assert await cmds.run("claude", "") is None   # fix35: tolto
            assert "ACCESO" in "\n".join((await cmds.run("cervello", "")).lines)
    run(go())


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
