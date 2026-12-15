"""
test_fix52 — modelli Claude letti dal piano (claude_models), skill scelte per messaggio (skills), chiavi dei provider
gratuiti con /chiave e conferma di gratuità che si rinnova da sola (FreeGuard.observe).
"""
from __future__ import annotations

import asyncio
import json
import os
import stat
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_fix35 import fake_haiku  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import core  # noqa: E402
from vabs.claude_models import Catalog, parse_init  # noqa: E402
from vabs.skills import SkillIndex  # noqa: E402
from vabs.triage import Triage  # noqa: E402

INIT = {"account": {"subscriptionType": "Claude Max"}, "models": [
    {"value": "default", "displayName": "Default", "description": "Opus"},
    {"value": "opus", "displayName": "Opus 5.5", "description": "For complex work and everyday tasks",
     "supportedEffortLevels": ["low", "medium", "high", "xhigh", "max"]},
    {"value": "sonnet", "displayName": "Sonnet 5.5", "description": "Most efficient for simpler tasks"},
    {"value": "fable", "displayName": "Fable 5.2", "description": "For your toughest challenges"},
    {"value": "haiku", "displayName": "Haiku 5.5", "description": "Fastest for quick answers"},
    {"value": "claude-opus-4-6", "displayName": "Opus 4.6", "overflow": True, "supportedEffortLevels": ["low", "medium", "high", "max"]},
    {"value": "nova", "displayName": "Nova 1", "description": "Most capable for your hardest tasks"},
]}


def _cat(tmp: Path, info: dict) -> Catalog:
    c = Catalog(tmp)
    c.info = info
    return c


def test_plan_catalog_from_cli():
    info = parse_init(INIT)
    al = [m["alias"] for m in info["models"]]
    assert info["plan"] == "Claude Max" and al == ["haiku", "sonnet", "opus", "fable", "nova"], al   # niente default/overflow
    tiers = {m["alias"]: m["tier"] for m in info["models"]}
    assert tiers == {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4, "nova": 4}   # famiglia sconosciuta: dalla descrizione
    with env() as e:
        c = _cat(e.data, info)
        assert c.best(3) == "opus" and c.fit("fable", cap=2) == "sonnet" and c.effort("opus", "max") == "max"
        assert Catalog.cap_for(0.1) == 4 and Catalog.cap_for(0.5) == 3 and Catalog.cap_for(0.65) == 2
        # il piano cambia: niente opus/fable → si scende da soli al più vicino disponibile
        c.info = parse_init({"models": [INIT["models"][2], INIT["models"][4]]})
        assert c.fit("fable") == "sonnet" and c.fit("opus") == "sonnet" and c.best(1) == "haiku"


def test_catalog_refresh_reads_fake_cli():
    with env() as e:
        fake = e.root / "claude"
        resp = {"type": "control_response", "response": {"subtype": "success", "response": INIT}}
        fake.write_text("#!/bin/sh\ncase \"$*\" in *--model\ fable*) echo '{\"is_error\":true,\"result\":\"Fable 5.2 requires usage credits\"}'; exit 0;; "
                        "*--model*) echo '{\"is_error\":false,\"result\":\"ok\"}'; exit 0;; esac\n"
                        "read line\necho '{\"type\":\"system\"}'\necho '" + json.dumps(resp) + "'\nsleep 5\n")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        os.environ["VABS_CLAUDE_MODELS"] = "on"
        try:
            c = Catalog(e.data, str(fake))
            assert c.stale() and run(c.refresh()) is True and not c.stale()
            assert "fable" not in c.aliases() and "opus" in c.aliases() and "requires usage credits" in c.denied["fable"]   # provato: a pagamento
            assert "nova" in c.aliases() and json.loads((e.data / "claude_models.json").read_text())["plan"] == "Claude Max"
            assert Catalog(e.data).aliases() == c.aliases()                  # salvato: vale anche al riavvio
            c.invalidate()
            assert c.stale()                                                 # modello rifiutato → si rilegge
        finally:
            os.environ["VABS_CLAUDE_MODELS"] = "off"


def _skill(root: Path, name: str, desc: str, body: str = "corpo") -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n# {name}\n{body}\n")
    return d


def test_skills_index_updates_itself_and_learns():
    with env() as e:
        root = e.root / "skills"
        _skill(root, "systematic-debugging", "Use when encountering any bug, test failure, or unexpected behavior")
        _skill(root, "pptx", "Create PowerPoint presentation slide decks")
        idx = SkillIndex([root], e.data / "sk.json")
        assert set(idx.skills()) == {"systematic-debugging", "pptx"}
        assert idx.pick("il test fallisce con un bug strano") == ["systematic-debugging"]
        assert idx.pick("crea una presentazione powerpoint") == ["pptx"] and idx.pick("che tempo fa domani") == []
        _skill(root, "ricette", "Cucina: ricette italiane, dosi e tempi")             # aggiunta: l'indice si rifà da solo
        assert "ricette" in idx.skills() and idx.pick("dammi le dosi di una ricetta") == ["ricette"]
        assert idx.pick("preparami il tiramisù") == []
        idx.learn("preparami il tiramisù", ["ricette"])
        idx.learn("tiramisù veloce", ["ricette", "inesistente"])                      # nomi sconosciuti ignorati
        assert idx.pick("tiramisù per sei") == ["ricette"]                             # imparato (MIN_HITS = 2)
        assert SkillIndex([root], e.data / "sk.json").pick("tiramisù per sei") == ["ricette"]   # anche dopo il riavvio
        (root / "ricette" / "SKILL.md").unlink()
        assert "ricette" not in idx.skills() and idx.pick("tiramisù per sei") == []
        sent: set = set()
        first = idx.inject(["pptx"], sent)
        again = idx.inject(["pptx"], sent)
        assert "corpo" in first and str(root / "pptx") in first and "corpo" not in again and "già date" in again


def test_triage_picks_plan_models_and_skills():
    with env() as e:
        root = e.root / "skills"
        _skill(root, "systematic-debugging", "Use when encountering any bug or test failure")
        idx = SkillIndex([root], e.data / "sk.json")
        cat = _cat(e.data, parse_init(INIT))
        h = fake_haiku([{"chi": "fable", "ragionamento": "high", "parole": ["pagamenti"], "skill": ["systematic-debugging", "x"]},
                        {"chi": "opus", "ragionamento": "medium", "parole": []}])
        t = Triage(e.data, runner=h, catalog=cat, skills=idx)
        d = run(t.decide("analizza il modulo pagamenti"))   # fix133: le modifiche di codice non chiedono più a Haiku
        assert (d.chi, d.effort, d.skills) == ("fable", "high", ["systematic-debugging"]), d
        system = h.calls[0][0]
        assert '"chi":"gratis|haiku|sonnet|opus|fable|nova"' in system and "toughest" in system and "systematic-debugging" in system
        assert run(t.decide("rifai lo schema del database")).skills is None                # Haiku non si esprime
        assert run(t.decide("riscrivi l'architettura del sistema di code distribuite")).chi == "sonnet"   # fix86b
        assert run(t.decide("usa opus: riscrivi l'architettura del sistema di code distribuite")).chi in ("opus", "fable")


def test_agent_injects_only_chosen_skills_and_caps_by_quota():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "fatto da Claude"))
        ag, fr, _ = _agent(e, fc, [])
        root = e.root / "skills"
        _skill(root, "systematic-debugging", "Use when encountering any bug or test failure", "PASSI DI DEBUG")
        ag.skills = SkillIndex([root], e.data / "sk.json")
        ag.models = _cat(e.data, parse_init(INIT))
        ag.triage = Triage(e.data, runner=fake_haiku([
            {"chi": "fable", "ragionamento": "medium", "parole": [], "skill": ["systematic-debugging"]},
            {"chi": "fable", "ragionamento": "medium", "parole": [], "skill": ["systematic-debugging"]},
            {"chi": "sonnet", "ragionamento": "low", "parole": [], "skill": []}]), catalog=ag.models, skills=ag.skills)
        run(ag.run_turn("il modulo di login dà un errore strano quando salvo"))
        assert fc.models[-1] == "fable" and "PASSI DI DEBUG" in fc.prompts[-1]
        assert any("Fable 5.2" in n and "skill: systematic-debugging" in n for n in ag.ui.notices), ag.ui.notices
        fc.level = ("ok", 0.65, 0.0)                                                   # quota alta: niente modelli potenti
        run(ag.run_turn("e adesso il modulo di registrazione dà lo stesso errore"))
        assert fc.models[-1] == "sonnet" and "PASSI DI DEBUG" not in fc.prompts[-1] and "già date" in fc.prompts[-1]
        run(ag.run_turn("rinomina la variabile x in totale nel file conti.py"))
        assert "Skill attivate" not in fc.prompts[-1]


def test_pro_plan_never_uses_paid_models():
    with env() as e:
        pro = parse_init({**INIT, "account": {"subscriptionType": "Claude Pro"}})
        c = _cat(e.data, pro)
        assert "fable" not in c.aliases() and c.best(4) == "nova"            # Fable su Pro = crediti a pagamento (provato)
        fc = FakeCore(core.Outcome(False, "Nova 1 requires usage credits. Switch to another model"))
        ag, fr, _ = _agent(e, fc, [])
        ag.models = c
        ag.triage = Triage(e.data, runner=fake_haiku([{"chi": "nova", "ragionamento": "high", "parole": []}]), catalog=c)
        seen = []
        orig = fc.ask

        async def ask(text, ui, redact=None, effort=None, model=None):
            seen.append(model)
            if model != "nova":
                fc.outcome = core.Outcome(True, "fatto da Opus")
            return await orig(text, ui, redact, effort, model)
        fc.ask = ask
        run(ag.run_turn("analizza il modulo pagamenti"))
        assert seen == ["nova", "opus"] and ag.last_reply == "fatto da Opus", seen
        assert "nova" not in c.aliases() and "nova" in json.loads((e.data / "claude_models.json").read_text())["denied"]
        assert any("non è incluso nel tuo piano" in n for n in ag.ui.notices)


def test_free_attestation_renews_itself():
    with env() as e:
        from vabs.llm_router import LLMRouter  # noqa: F401 - router vero non serve: basta active_providers
        from vabs.providers import BUILTIN

        class R:
            def active_providers(self):
                return [(BUILTIN["groq"], ["openai/gpt-oss-20b"]), (BUILTIN["gemini"], ["gemini-2.5-flash"])]
            config_errors: list = []
        free = e.free
        free.router = R()
        now = free.clock()
        free.clock = lambda: now - 30 * 86400
        free.attest("groq")
        free.clock = lambda: now
        msg = ("Rate limit reached for model `openai/gpt-oss-20b` service tier `on_demand` on tokens per minute (TPM): "
               "Limit 8000. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing")
        assert free.attestation_age("groq") > 29
        assert free.observe("groq", msg) is True and free.attestation_age("groq") < 0.01
        assert "automatica" in free.report() or free.violations
        assert free.observe("groq", msg) is False                                     # già rinnovata oggi
        assert free.observe("gemini", "Quota exceeded for metric: generate_content_free_tier_requests") is False   # mai confermato
        assert free.observe("groq", "Rate limit reached ... Limit 250000") is False   # niente segnale = niente rinnovo


class _TB:
    def __init__(self, key):
        self.key, self.asked = key, []

    async def confirm(self, title, detail):
        self.asked.append(title)
        return True

    async def ask_secret(self, prompt):
        return self.key


class _San:
    @staticmethod
    def redact(s):
        return s


class _Router:
    def __init__(self, env_path, ok):
        self.env_path, self.ok, self.san, self.reloads = env_path, ok, _San(), 0

    def reload(self):
        self.reloads += 1

    async def ping(self, every_model=False, provider=None):
        return [(f"{provider}/m1", self.ok, "ok" if self.ok else "401 unauthorized")]


def test_chiave_saves_or_rolls_back():
    from vabs.commands import Commands
    from vabs.sessions import SessionStore
    with env() as e:
        envp = e.root / ".env"
        envp.write_text("GROQ_API_KEY=abc\n")
        os.environ.pop("NVIDIA_API_KEY", None)
        tb = _TB("nvapi-123")
        cmds = Commands(type("A", (), {})(), _Router(envp, True), tb, e.free, SessionStore(e.data), e.data, e.work)
        out = run(cmds.run("/chiave", "")).text
        assert "github     ✗ chiuso" in out and "openrouter" in out and "mistral    ✗ chiuso" in out   # fix56d/e: GitHub Models chiuso
        out = run(cmds.run("/chiave", "nvidia")).text
        assert "✓ nvidia" in out and "NVIDIA_API_KEY=nvapi-123" in envp.read_text()
        assert "GROQ_API_KEY=abc" in envp.read_text()
        run(cmds.run("/chiave", "nvidia togli"))
        assert "NVIDIA" not in envp.read_text() and "NVIDIA_API_KEY" not in os.environ
        assert "tolto da V.A.B.S" in run(cmds.run("/chiave", "mistral")).text and envp.read_text() == "GROQ_API_KEY=abc\n"   # Mistral chiuso
        cmds.router.ok = False                                                         # chiave sbagliata: tutto come prima
        out = run(cmds.run("/chiave", "openrouter")).text
        assert "NON salvata" in out and envp.read_text() == "GROQ_API_KEY=abc\n" and "OPENROUTER_API_KEY" not in os.environ
        assert e.free.attestation_age("openrouter") is None
        out = run(cmds.run("/chiave", "github")).text                                  # fix56d: chiuso, nessuna prova
        assert "chiuso" in out and envp.read_text() == "GROQ_API_KEY=abc\n"
        cmds.toolbox = type("W", (), {"ask_secret": None, "confirm": tb.confirm})()     # niente campo segreto (web/lavori)
        assert "solo dal PC" in run(cmds.run("/chiave", "openrouter")).text


def test_core_has_no_fixed_skills_or_opus_ban():
    with env() as e:
        a = core.ClaudeCore(e.work, data=e.data, binary="/bin/true").argv()
        assert "--plugin-dir" not in a and "Skill" not in a[a.index("--tools") + 1]
        assert "opus MAI" not in core.CORE_PROMPT and "Skill" in core.CORE_PROMPT


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f) and f.__module__ == __name__]
    fails = 0
    for n, f in tests:
        try:
            f()
            print(f"OK   {n}")
        except Exception:  # noqa: BLE001
            fails += 1
            print(f"FAIL {n}")
            traceback.print_exc()
    print(f"{len(tests) - fails}/{len(tests)} passati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
