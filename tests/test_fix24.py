"""
test_fix24 — F2 V.A.B.S 2: il cervello Claude dentro l'agente (TUI/web/terminale) con ripiego sui modelli gratuiti,
permessi di Claude decisi da V.A.B.S (stesse regole + conferma della UI = Sì/No sul telefono), /cervello. Niente rete.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import os
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix18 import RecUI  # noqa: E402
from tests.test_step11 import FakeRouter, env, run  # noqa: E402  (installa gli stub)

from vabs import core  # noqa: E402
from vabs.agent import Agent  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.commands import Commands  # noqa: E402
from vabs.mcp_server import Team  # noqa: E402
from vabs.sessions import SessionStore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402


class Asked:
    def __init__(self, answer: bool) -> None:
        self.answer, self.asked = answer, []

    async def __call__(self, title: str, detail: str) -> bool:
        self.asked.append((title, detail))
        return self.answer


def perms(root: Path, answer: bool = True, mode: str = "normal") -> tuple[core.Perms, Asked]:
    a = Asked(answer)
    return core.Perms(root, AgentIgnore(root), a, mode), a


def test_decide_follows_vabs_rules():
    async def go():
        with env() as e:
            (e.work / ".env").write_text("K=1")
            p, a = perms(e.work)
            d = core.decide
            assert (await d(p, "mcp__vabs__delega", {}))[0] and (await d(p, "Task", {}))[0]
            assert (await d(p, "Read", {"file_path": str(e.work / "a.py")}))[0]
            assert not (await d(p, "Read", {"file_path": str(e.work / ".env")}))[0]
            assert (await d(p, "Edit", {"file_path": str(e.work / "a.py")}))[0] and not a.asked          # normal: scrive senza chiedere
            assert not (await d(p, "Write", {"file_path": "/etc/passwd"}))[0]                          # fuori cartella: no
            assert (await d(p, "Bash", {"command": "ls -la"}))[0] and not a.asked                     # sola lettura: sì da solo
            assert (await d(p, "Bash", {"command": "rm -rf build"}))[0] and a.asked                   # rischioso: chiede
            ok, why = await d(p, "Bash", {"command": "cat .env"})
            assert not ok and why
            ps, a2 = perms(e.work, answer=False, mode="strict")
            ok, why = await d(ps, "Edit", {"file_path": str(e.work / "a.py")})
            assert not ok and a2.asked and "rifiutato" in why
            assert not (await d(None, "Bash", {"command": "ls"}))[0]                                  # nessuna UI: no
    run(go())


def test_permission_roundtrip_over_unix_socket():
    async def go():
        with env() as e:
            c = core.ClaudeCore(e.work, binary="/bin/true")
            c.perms, asked = perms(e.work, answer=False)
            await c._serve_perms()
            assert oct(os.stat(os.path.dirname(c.sock_path)).st_mode & 0o777) == "0o700"
            assert json.loads(c.argv()[c.argv().index("--mcp-config") + 1])["mcpServers"]["vabs"]["env"]["VABS_CORE_SOCK"] == c.sock_path
            os.environ["VABS_CORE_SOCK"] = c.sock_path
            try:
                t = Team(e.work, home=e.root, data=e.data)
                yes = json.loads(await t.permesso("Bash", {"command": "ls"}))
                no = json.loads(await t.permesso("Bash", {"command": "rm -rf x"}))
            finally:
                os.environ.pop("VABS_CORE_SOCK")
            from vabs import sandbox   # fix92: con bubblewrap il comando torna riscritto dentro la sandbox
            assert yes["behavior"] == "allow" and (yes["updatedInput"] == {"command": "ls"} if not sandbox.available()
                                                   else "-m vabs.sandbox" in yes["updatedInput"]["command"]   # fix93: lanciatore isolato
                                                   and yes["updatedInput"]["command"].endswith("bash -c ls"))
            assert no["behavior"] == "deny" and "rifiutato" in no["message"] and asked.asked
            none = json.loads(await Team(e.work, home=e.root, data=e.data).permesso("Bash", {"command": "ls"}))
            assert none["behavior"] == "deny"                                                         # senza socket: no
            d = os.path.dirname(c.sock_path)
            await c.close()
            assert not os.path.exists(d)
    run(go())


class FakeCore:
    def __init__(self, outcome: core.Outcome) -> None:
        self.outcome, self.prompts, self.enabled, self.paused_until = outcome, [], True, 0.0
        self.attached = None
        self.resets = 0
        self.level = ("ok", 0.1, 0.0)
        self.efforts: list = []

    def pressure(self):
        return self.level

    paused = core.ClaudeCore.paused
    active = property(lambda self: self.enabled and not self.paused)
    pause = core.ClaudeCore.pause

    def attach(self, tb):
        self.attached = tb

    def reset(self):
        self.resets += 1

    async def ask(self, text, ui, redact=None, effort=None, model=None):
        self.models = getattr(self, 'models', []) + [model]
        self.prompts.append(text)
        self.efforts.append(effort)
        if self.outcome.ok:
            ui.text(self.outcome.text)
        return self.outcome


def _agent(e, fc, scripts=(), **kw):
    e.free.attest("groq")
    store = SessionStore(e.data)
    tb = ToolBox(e.work, AgentIgnore(e.work), Asked(True), router=None, free=e.free, data=e.data)
    fr = FakeRouter(list(scripts))
    ag = Agent(fr, tb, RecUI(), e.work, free=e.free, store=store, session=store.new(e.work), pivot_log=e.root / "p.jsonl",
               core=fc, **kw)
    return ag, fr, tb


def test_agent_uses_core_first_and_falls_back_on_limit():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "risposta di Claude"))
        ag, fr, tb = _agent(e, fc)
        ag.auto = False                                                  # livello fisso: qui non si prova l'instradamento
        assert fc.attached is tb
        run(ag.run_turn("ciao"))
        assert ag.last_reply == "risposta di Claude" and fc.prompts == ["ciao"] and fr.scripts == []
        fc.outcome = core.Outcome(False, "Claude usage limit reached", limited=True)
        fr.scripts = [{"text": "risposta gratuita"}]
        run(ag.run_turn("seconda"))
        assert ag.last_reply == "risposta gratuita" and fc.paused and any("limite" in n for n in ag.ui.notices)
        fr.scripts = [{"text": "ancora gratis"}]
        run(ag.run_turn("terza"))                                       # in pausa: Claude non viene nemmeno chiamato
        assert len(fc.prompts) == 2 and ag.last_reply == "ancora gratis"
        fc.paused_until = 0.0
        fc.outcome = core.Outcome(True, "di nuovo Claude")
        run(ag.run_turn("quarta"))
        assert "Nel frattempo" in fc.prompts[-1] and "ancora gratis" in fc.prompts[-1] and fc.prompts[-1].endswith("quarta")
        ag.new_session()
        assert fc.resets == 1


def test_agent_falls_back_on_error_and_core_never_unattended():
    with env() as e:
        fc = FakeCore(core.Outcome(False, "Claude Code fermato: timeout"))
        ag, fr, _ = _agent(e, fc, [{"text": "gratis"}])
        run(ag.run_turn("x"))
        assert ag.last_reply == "gratis" and not fc.paused
        un, _, _ = _agent(e, FakeCore(core.Outcome(True, "no")), unattended=True)
        assert un.core is None


def test_cervello_command_and_state():
    """Stato e comandi del cervello con l'accesso consentito (la politica di accesso è in test_fix127)."""
    from unittest import mock as _mock
    from vabs import claude_access as _ca
    with _mock.patch.object(_ca, "SUBSCRIPTION_LOGIN_ALLOWED", True):
        _test_cervello_command_and_state_impl()


def _test_cervello_command_and_state_impl():
    async def go():
        with env() as e:
            c = core.ClaudeCore(e.work, data=e.data, binary="/bin/true", log_path=e.root / "c.jsonl")
            ag, fr, tb = _agent(e, c)
            cmds = Commands(ag, fr, tb, e.free, SessionStore(e.data), e.data, e.work)
            assert "ACCESO" in "\n".join((await cmds.run("cervello", "")).lines)
            await cmds.run("cervello", "off")
            assert not c.active and json.loads((e.data / "core.json").read_text()) == {"enabled": False}
            assert not core.ClaudeCore(e.work, data=e.data, binary="/bin/true").enabled          # stato ricordato
            await cmds.run("cervello", "on")
            c.pause(1)
            assert "PAUSA" in "\n".join((await cmds.run("cervello", "")).lines) and not c.active
            os.environ["VABS_CORE"] = "off"
            try:
                assert core.make(e.work, e.data) is None
            finally:
                os.environ.pop("VABS_CORE")
    run(go())


def test_empty_bash_command_is_never_safe():
    async def go():
        with env() as e:
            p, a = perms(e.work, answer=False)
            ok, _ = await core.decide(p, "Bash", {})
            assert not ok and a.asked
    run(go())


def test_copy_tutto_has_whole_chat_even_after_context_trim_and_resume():
    async def go():
        with env() as e:
            from vabs import clipboard
            got: list[str] = []
            orig = clipboard.copy_or_save
            clipboard.copy_or_save = lambda text, data: (got.append(text) or ("x", "copiato"))
            try:
                fc = FakeCore(core.Outcome(True, "r1"))
                ag, fr, tb = _agent(e, fc)
                ag.auto = False
                store = ag.store
                await ag.run_turn("domanda uno")
                fc.outcome = core.Outcome(True, "r2")
                await ag.run_turn("domanda due")
                ag.ctx.messages[:] = ag.ctx.messages[-1:]          # la memoria di lavoro viene accorciata/riassunta
                cmds = Commands(ag, fr, tb, e.free, store, e.data, e.work)
                await cmds.run("copy", "tutto")
                assert got[-1] == "TU: domanda uno\n\nV.A.B.S: r1\n\nTU: domanda due\n\nV.A.B.S: r2"
                sid = ag.session.id
                ag2, _, _ = _agent(e, FakeCore(core.Outcome(True, "x")))
                ag2.restore(*store.load(sid))
                assert ag2.transcript[0] == ("user", "domanda uno") and len(ag2.transcript) == 4
                ag.new_session()
                assert ag.transcript == []
                assert store.delete(sid) and not (store.dir / f"{sid}.transcript.jsonl").exists()
            finally:
                clipboard.copy_or_save = orig
    run(go())


def test_route_per_request_level_and_quota():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "claude"))
        ag, fr, _ = _agent(e, fc, [{"text": "gratis"}, {"text": "gratis2"}])
        run(ag.run_turn("fai un refactoring di tutto il progetto"))          # difficile → Claude, ragionamento alto
        assert ag.last_reply == "claude" and fc.efforts == [core.EFFORT_HARD]   # fix133: difficile = medium
        run(ag.run_turn("ciao"))                                              # semplice (fast) → gratuiti
        assert ag.last_reply == "gratis" and len(fc.prompts) == 1 and any("chiacchiera" in n for n in ag.ui.notices)
        fc.level = ("risparmio", 0.75, 0.0)
        run(ag.run_turn("spiegami come funziona il modulo dei permessi nel dettaglio"))
        assert ag.last_reply == "gratis2" and len(fc.prompts) == 1 and any("75%" in n for n in ag.ui.notices)
        run(ag.run_turn("riprogetta l'architettura del router"))              # in risparmio i casi difficili vanno comunque a Claude
        assert ag.last_reply == "claude" and len(fc.prompts) == 2


def test_quota_from_rate_limit_event_and_stop_pauses_until_reset():
    now = time.time()
    q = {"windows": {"five_hour": {"utilization": 0.95, "resetsAt": now + 3600, "status": "allowed"},
                     "seven_day": {"utilization": 0.2, "resetsAt": now + 86400, "status": "allowed"}}}
    assert core.pressure_of(q)[0] == "stop" and core.pressure_of(q)[2] == now + 3600
    q["windows"]["five_hour"]["resetsAt"] = now - 1                           # finestra già azzerata: non conta più
    assert core.pressure_of(q)[0] == "ok"
    assert core.pressure_of({"windows": {"a": {"utilization": 0.1, "resetsAt": now + 9, "status": "rejected"}}})[0] == "stop"
    assert core.pressure_of({"windows": {"five_hour": {"utilization": 0.72, "resetsAt": now + 9}}})[0] == "risparmio"
    assert core.pressure_of({"windows": {"seven_day": {"utilization": 0.75, "resetsAt": now + 9}}})[0] == "risparmio"
    assert core.pressure_of({"windows": {"seven_day": {"utilization": 0.95, "resetsAt": now + 9, "status": "allowed"},
                                         "five_hour": {"utilization": 0.1, "resetsAt": now + 9}}}) == ("stop", 0.95, now + 9)  # vale anche la settimanale
    assert core.pressure_of({"windows": {"seven_day": {"utilization": 1.0, "resetsAt": now + 99, "status": "rejected"}}}) == ("stop", 1.0, now + 99)
    assert "ancora sconosciuta" in core.quota_lines({})[0]

    async def go():
        with env() as e:
            from tests.test_fix23 import make_core, UI
            c = make_core(e.root)
            c.state_path = e.data / "core.json"
            c.effort = None
            info = {"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": 0.93, "resetsAt": now + 600, "status": "allowed"}}}
            os.environ["FAKE_RLE"] = json.dumps(info)
            try:
                out = await c.ask("ciao", UI())
            finally:
                os.environ.pop("FAKE_RLE")
                await c.close()
            assert out.ok and c.quota["windows"]["five_hour"]["utilization"] == 0.93
            assert c.paused and abs(c.paused_until - (now + 600)) < 2                       # stop → gratuiti fino all'azzeramento
            assert json.loads((e.data / "core_quota.json").read_text())["windows"]["five_hour"]["utilization"] == 0.93
            assert "93%" in "\n".join(c.status_lines()) and "STOP" in "\n".join(c.status_lines())
            argv = [json.loads(x) for x in (e.root / "argv.jsonl").read_text().splitlines()]
            assert argv[0][argv[0].index("--effort") + 1] == core.EFFORT_NORMAL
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
