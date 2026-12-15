"""
test_fix35 — smistamento con parole chiave + Haiku (triage.py): chi risponde (gratis/haiku/sonnet) e con quanto ragionamento,
parole imparate dalle scelte di Haiku (dopo 2 conferme niente più Haiku), ricontrollo delle risposte dei gratuiti
(bocciata → Claude + parole legate a Claude), cambio modello al volo (set_model), costi in /cervello. Haiku finto, niente rete.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import core  # noqa: E402
from vabs.triage import MIN_HITS, Triage  # noqa: E402


def fake_haiku(answers):
    calls = []

    async def runner(system, user):
        calls.append((system, user))
        a = answers.pop(0) if answers else {}
        return {"result": json.dumps(a), "total_cost_usd": 0.0002, "usage": {"input_tokens": 2, "output_tokens": 30,
                                                                           "cache_creation_input_tokens": 700}}
    runner.calls = calls
    return runner


def test_decide_learns_keywords_and_stops_asking_haiku():
    with env() as e:
        h = fake_haiku([{"chi": "haiku", "ragionamento": "low", "parole": ["elenca", "domanda generale"]}] * 2)
        t = Triage(e.data, log_path=e.root / "c.jsonl", runner=h)
        assert run(t.decide("mi dai la ricetta dei pancakes?")).source == "generale" and not h.calls   # fix85: niente Haiku
        d = run(t.decide("elenca i file della cartella"))
        assert (d.chi, d.source) == ("haiku", "haiku") and "domanda generale" not in d.words   # solo parole presenti
        run(t.decide("elenca i file python del progetto"))
        assert len(h.calls) == 2
        d = run(t.decide("elenca le funzioni del modulo"))   # 2 conferme: decide la parola, Haiku non serve
        assert (d.chi, d.source) == ("haiku", "imparato") and len(h.calls) == 2
        assert Triage(e.data).words["elenca"]["n"] >= MIN_HITS                                  # salvato su disco
        d = run(t.decide("rifattorizza l'architettura del progetto"))                         # regola fissa: zero token
        assert (d.chi, d.effort, d.source) == ("sonnet", "medium", "parole") and len(h.calls) == 2   # fix133: medium
        rows = [json.loads(l) for l in (e.root / "c.jsonl").read_text().splitlines()]
        assert rows[0]["event"] == "TRIAGE" and rows[0]["tokens"] == 732 and "elenca" not in json.dumps(rows)
        assert any("smistamento Haiku: 2 domande" in l for l in core.consumption(e.root / "c.jsonl"))


def test_conflicts_pick_the_more_capable_and_haiku_down_falls_back():
    with env() as e:
        t = Triage(e.data, runner=None)
        t.learn("ricetta", ["ricetta"], "gratis", "low", hits=2)
        t.learn("script", ["script"], "haiku", "medium", hits=2)
        assert run(t.decide("ricetta in uno script")).chi == "haiku"
        assert run(t.decide("chi era Garibaldi esattamente?")).source == "generale"   # fix85 (prima «ripiego»)
        broken = Triage(e.data, runner=fake_haiku([{"boh": 1}]))
        assert run(broken.decide("chi era Garibaldi esattamente?")).chi == "gratis"


def test_agent_routes_with_model_and_effort():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "risposta di Claude"))
        ag, _, _ = _agent(e, fc, [])
        ag.triage = Triage(e.data, runner=fake_haiku([{"chi": "haiku", "ragionamento": "low", "parole": ["elenca"]}]))
        run(ag.run_turn("elenca i file della cartella"))
        assert fc.models[-1] == "haiku" and fc.efforts[-1] == "low"


def test_free_answer_rejected_by_haiku_goes_to_claude_and_is_learned():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "risposta giusta di Claude"))
        ag, _, _ = _agent(e, fc, [{"text": "Garibaldi era un pittore francese del Novecento, famoso per i paesaggi."}])
        h = fake_haiku([{"ok": False, "motivo": "fatti sbagliati"}])   # fix85: domanda generale, Haiku solo per rivedere
        ag.triage = Triage(e.data, runner=h)
        run(ag.run_turn("chi era Giuseppe Garibaldi?"))
        assert ag.last_reply == "risposta giusta di Claude" and fc.models[-1] == "sonnet"
        assert any("bocciata" in p for p in fc.prompts) and "SQUADRA INSUFFICIENTE" in fc.prompts[-1]
        assert any("non affidabile" in n for n in ag.ui.notices)
        assert run(ag.triage.decide("Garibaldi e i mille")).chi == "haiku"   # la prossima volta subito a Claude


def test_free_answer_approved_stays():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "Claude"))
        ag, _, _ = _agent(e, fc, [{"text": "Farina, uova, latte: mescola e cuoci in padella due minuti per lato."}])
        ag.triage = Triage(e.data, runner=fake_haiku([{"chi": "gratis", "parole": []}, {"ok": True}]))
        run(ag.run_turn("mi dai la ricetta dei pancakes?"))
        assert ag.last_reply.startswith("Farina") and not fc.prompts


def test_set_model_line_and_core_switches_model_live():
    line = json.loads(core.ClaudeCore.set_model_line("haiku"))
    assert line["type"] == "control_request" and line["request"] == {"subtype": "set_model", "model": "haiku"}

    class Pipe:
        def __init__(self):
            self.data = b""

        def write(self, b):
            self.data += b

        async def drain(self):
            pass

    class Proc:
        returncode = None
        stdin = Pipe()

    async def go():
        with env() as e:
            c = core.ClaudeCore(e.work, data=e.data, binary="/bin/true")
            c.proc = Proc()

            async def fake_ask(text, ui, red):
                return core.Outcome(True, "ok")
            c._ask = fake_ask
            await c.ask("ciao", None, model="haiku")
            assert c.model == "haiku" and b"set_model" in c.proc.stdin.data
            n = len(c.proc.stdin.data)
            await c.ask("ciao", None, model="haiku")    # stesso modello: nessun nuovo comando
            assert len(c.proc.stdin.data) == n and "--model" in c.argv() and c.argv()[c.argv().index("--model") + 1] == "haiku"
    run(go())


def test_fix36_block_is_temporary_until_team_changes_or_expires():
    import time as _t
    from vabs import triage as tri
    with env() as e:
        team = e.root / "providers.json"
        team.write_text('{"providers": []}')
        t = Triage(e.data, runner=None, team_file=team)
        assert "garibaldi" in t.punish("chi era Giuseppe Garibaldi?")
        assert run(t.decide("Garibaldi e i mille")).chi == "haiku"              # bloccata: a Claude Haiku
        team.write_text('{"providers": [{"name": "ollama"}]}')                   # Claude ha aggiunto un modello gratuito
        assert run(t.decide("Garibaldi e i mille")).chi == "gratis" and "garibaldi" not in t.words
        t.punish("chi era Giuseppe Garibaldi?")
        orig = tri.time.time
        try:
            tri.time.time = lambda: orig() + (tri.BLOCK_DAYS + 1) * 86400          # dopo 7 giorni si riprova
            assert run(t.decide("Garibaldi e i mille")).chi == "gratis"
        finally:
            tri.time.time = orig


def test_fix36_brain_gets_only_vabs_skills():   # fix52: niente --plugin-dir, skill scelte per messaggio
    with env() as e:
        a = core.ClaudeCore(e.work, data=e.data, binary="/bin/true").argv()
        assert "--plugin-dir" not in a and "--disable-slash-commands" in a
        assert "Skill" not in a[a.index("--tools") + 1] and core.ISOLATION_ENV["CLAUDE_CODE_DISABLE_BUNDLED_SKILLS"] == "1"
        names = sorted(p.parent.name for p in core.PLUGIN_DIR.glob("skills/*/SKILL.md"))
        assert names == ["investigate-first", "lean-build", "surgical-patch", "verify-and-stop"]   # fix133: caveman
        assert (core.PLUGIN_DIR / "LICENSE-caveman-Apache-2.0").is_file() and (core.PLUGIN_DIR / "NOTICE-caveman").is_file()
        assert run(core.decide(None, "Skill", {"skill": "vabs-skills:surgical-patch"}))[0]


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
