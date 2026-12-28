"""
test_fix23 — F1 V.A.B.S 2: cervello Claude (vabs/core.py) con un `claude` FINTO (script Python, niente rete)
e squadra gratuita come server MCP (vabs/mcp_server.py): protocollo, delega sicura, stdout pulito, consumi per modello.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_step11 import run  # noqa: E402  (installa anche gli stub)

from vabs import core, mcp_server  # noqa: E402
from tests import salta_su_windows   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

FAKE = textwrap.dedent(r'''
    import json, sys, os
    open(os.environ["FAKE_ARGV"], "a").write(json.dumps(sys.argv[1:]) + "\n")
    assert os.environ.get("CLAUDE_CODE_DISABLE_CLAUDE_MDS") == "1" and os.environ.get("ENABLE_TOOL_SEARCH") == "false"
    def out(ev): sys.stdout.write(json.dumps(ev) + "\n"); sys.stdout.flush()
    out({"type": "system", "subtype": "init", "session_id": "S1"})
    for line in sys.stdin:
        text = json.loads(line)["message"]["content"][0]["text"]
        if "MUORI" in text:
            sys.exit(3)
        if "LIMITE" in text:
            out({"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "Claude usage limit reached", "session_id": "S1"})
            continue
        if os.environ.get("FAKE_RLE"):
            out({"type": "rate_limit_event", "rate_limit_info": json.loads(os.environ["FAKE_RLE"])})
        u = {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100}
        out({"type": "assistant", "message": {"id": "m1", "model": "claude-sonnet", "usage": u, "content": [
            {"type": "tool_use", "id": "t1", "name": "mcp__vabs__delega", "input": {"compito": "leggi"}}]}})
        out({"type": "assistant", "message": {"id": "m1", "model": "claude-sonnet", "usage": u, "content": [
            {"type": "tool_use", "id": "t2", "name": "Task", "input": {"subagent_type": "lettore"}}]}})
        out({"type": "assistant", "parent_tool_use_id": "t2", "message": {"id": "m2", "model": "claude-haiku",
             "usage": {"input_tokens": 3, "output_tokens": 2}, "content": [{"type": "text", "text": "SEGRETO-SUBAGENTE"}]}})
        out({"type": "assistant", "message": {"id": "m3", "model": "claude-sonnet", "usage": u, "content": [
            {"type": "tool_use", "id": "t3", "name": "Read", "input": {"file_path": "x"}},
            {"type": "text", "text": "eco: " + text}]}})
        out({"type": "result", "subtype": "success", "is_error": False, "result": "eco: " + text, "num_turns": 3,
             "total_cost_usd": 0.01, "session_id": "S1"})
''')


class UI:
    def __init__(self) -> None:
        self.out: list[str] = []
        self.notes: list[str] = []

    def text(self, d: str) -> None:
        self.out.append(d)

    def notice(self, m: str) -> None:
        self.notes.append(m)


def make_core(tmp: Path) -> core.ClaudeCore:
    fake = tmp / "claude"
    fake.write_text(f"#!{sys.executable}\n" + FAKE)
    fake.chmod(0o755)
    os.environ["FAKE_ARGV"] = str(tmp / "argv.jsonl")
    return core.ClaudeCore(tmp, home=ROOT, log_path=tmp / "core.jsonl", binary=str(fake))


def test_core_argv_has_mcp_agents_and_safety():
    c = core.ClaudeCore("/tmp", home=ROOT, binary=sys.executable, effort="low")
    a = c.argv()
    assert a[a.index("--input-format") + 1] == "stream-json" and a[a.index("--model") + 1] == "sonnet"
    cfg = json.loads(a[a.index("--mcp-config") + 1])["mcpServers"]["vabs"]
    assert cfg["args"][0] == "-I" and "-m" not in cfg["args"] and "vabs.mcp_server" in cfg["args"] and cfg["env"]["PYTHONPATH"] == str(ROOT)
    agents = json.loads(a[a.index("--agents") + 1])
    assert agents["lettore"]["model"] == "haiku" and agents["esecutore"]["model"] == "haiku" and "Write" not in agents["lettore"]["tools"]
    assert "--dangerously-skip-permissions" not in a and a[a.index("--permission-prompt-tool") + 1] == "mcp__vabs__permesso"
    assert "--strict-mcp-config" in a and "Read(./.env)" in a and "Bash(git push:*)" in a and a[a.index("--effort") + 1] == "low"
    assert "--resume" not in a
    assert a[a.index("--tools") + 1] == core.BUILTIN_TOOLS and core.BUILTIN_TOOLS.startswith("Task,Bash,Read,Edit,Write") and a[a.index("--setting-sources") + 1] == ""
    assert ("--plugin-dir" in a or "--disable-slash-commands" in a) and "--setting-sources" in a and all(set(x["tools"]) <= {"Read", "Bash"} for x in agents.values())
    assert "mcp__vabs__delega" in core.CORE_PROMPT and "smistamento" in core.CORE_PROMPT


@salta_su_windows("finto claude con shebang")
def test_core_session_persists_and_logs_usage():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            c = make_core(tmp)
            ui = UI()
            o1 = await c.ask("ciao", ui)
            o2 = await c.ask("di nuovo", ui)
            await c.close()
            assert o1.ok and o1.text == "eco: ciao" and o2.text == "eco: di nuovo" and c.session_id == "S1"
            assert len((tmp / "argv.jsonl").read_text().splitlines()) == 1   # un solo processo per due richieste
            assert "SEGRETO-SUBAGENTE" not in "".join(ui.out)               # testo dei subagenti non va all'utente
            u = o1.usage
            assert u["by_model"]["claude-sonnet"]["in"] == 20 and u["by_model"]["claude-haiku"]["out"] == 2   # m1 contato una volta
            assert u["subagents"] == {"lettore": 1} and u["sub_model"] == {"lettore": "claude-haiku"}
            assert u["team"] == {"delega": 1} and u["claude_tools"] == 1
            rep = "\n".join(core.consumption(tmp / "core.jsonl"))
            assert "2 richieste" in rep and "lettore ×2" in rep and "delega ×2" in rep and "⚠" not in rep
    run(go())


@salta_su_windows("finto claude con shebang")
def test_core_restarts_with_resume_and_detects_limit():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            c = make_core(tmp)
            ui = UI()
            assert (await c.ask("uno", ui)).ok
            dead = await c.ask("MUORI", ui)
            assert not dead.ok and c.proc is None
            again = await c.ask("due", ui)
            assert again.ok and again.text == "eco: due"
            argvs = [json.loads(x) for x in (tmp / "argv.jsonl").read_text().splitlines()]
            assert len(argvs) == 2 and argvs[1][argvs[1].index("--resume") + 1] == "S1"
            lim = await c.ask("LIMITE", ui)
            await c.close()
            assert not lim.ok and lim.limited
            assert '"limited": true' in (tmp / "core.jsonl").read_text()
    run(go())


def test_core_missing_binary_falls_back():
    async def go():
        c = core.ClaudeCore("/tmp", home=ROOT, binary="/non/esiste/claude")
        o = await c.ask("x", UI())
        assert not o.ok and o.limited
    run(go())


class FakeTeam:
    def __init__(self) -> None:
        self.got: list = []

    async def delega(self, compito, livello="auto", permessi="lettura"):
        self.got.append((compito, livello, permessi))
        print("rumore che NON deve finire nel protocollo")
        return "fatto"

    async def cerca_web(self, query, n=6):
        return "ERRORE rete"

    async def cerca_note(self, query, tutti_i_progetti=False):   # fix81
        return "nessuna nota"

    async def quota(self):
        raise RuntimeError("boom")

    async def trova_modelli_gratis(self):
        return "ok"

    async def ripara(self):
        return "ok"

    async def scarica_modello_locale(self, modello):
        return "ok"

    async def prova_modello_locale(self, modello):
        return "ok"

    async def ricorda(self, *a, **k):   # fix53
        return "ok"

    async def aggiungi_modello_locale(self, modello):
        return "ok"

    async def offri_file(self, query="", path="", paths=None, folder="", newest=0):   # fix174b
        return "ok"

    async def copia_file(self, path, dest):
        return "ok"

    async def notifica(self, text, seconds=0):   # fix175
        return "ok"

    leggi_pagina = schermo = azione_telefono = programma_lavoro = aggiungi_provider = aggiungi_lingua = ricorda   # fix262, fix273

    async def permesso(self, tool_name, input=None, tool_use_id=""):
        return "{}"


def test_mcp_protocol_in_memory():
    async def go():
        t = FakeTeam()
        s = mcp_server.Server(t)
        r = await s.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        assert r["result"]["protocolVersion"] == "2025-03-26" and "tools" in r["result"]["capabilities"]
        assert await s.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
        names = [x["name"] for x in (await s.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))["result"]["tools"]]
        assert names == ["delega", "cerca_web", "ricorda", "cerca_note", "quota", "trova_modelli_gratis", "ripara", "scarica_modello_locale", "prova_modello_locale",
                         "aggiungi_modello_locale", "notifica", "offri_file", "copia_file", "leggi_pagina", "schermo",
                         "azione_telefono", "programma_lavoro", "aggiungi_provider", "aggiungi_lingua", "permesso"]   # fix262, fix273
        r = await s.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                            "params": {"name": "delega", "arguments": {"compito": "leggi README", "livello": "fast"}}})
        assert r["result"]["content"][0]["text"] == "fatto" and not r["result"]["isError"] and t.got == [("leggi README", "fast", "lettura")]
        r = await s.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "cerca_web", "arguments": {"query": "x"}}})
        assert r["result"]["isError"]
        r = await s.handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "quota", "arguments": {}}})
        assert r["result"]["isError"] and "boom" in r["result"]["content"][0]["text"]
        r = await s.handle({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "delega", "arguments": {"x": 1}}})
        assert r["result"]["isError"]
        assert (await s.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "rm"}}))["error"]["code"] == -32602
        assert (await s.handle({"jsonrpc": "2.0", "id": 8, "method": "boh"}))["error"]["code"] == -32601
        # trasporto stdio: righe JSON in, righe JSON out (stdout = solo protocollo)
        rin = io.BytesIO(b'{"jsonrpc":"2.0","id":1,"method":"ping"}\nnon json\n'
                         b'{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"delega","arguments":{"compito":"a"}}}\n')
        wout = io.BytesIO()
        await mcp_server.serve_stdio(s, rin, wout)
        lines = [json.loads(x) for x in wout.getvalue().decode().splitlines()]
        assert sorted(x["id"] for x in lines) == [1, 2] and b"rumore" not in wout.getvalue()
    run(go())


def test_mcp_delega_is_unattended_and_safe():
    import vabs.agent as agent_mod
    made: list = []

    class FakeAgent:
        def __init__(self, router, toolbox, ui, cwd, **kw):
            self.toolbox, self.ui, self.kw = toolbox, ui, kw
            self.auto, self.task, self.turn_task, self.last_reply = True, "smart", "smart", ""
            made.append(self)

        def set_task(self, task):          # come Agent.set_task
            self.auto, self.task = (True, self.task) if task == "auto" else (False, task)

        async def run_turn(self, text):
            self.turn_task = self.task if not self.auto else "smart"
            self.ui.provider("groq", "llama")
            self.ui.tool_start("read_file", {})
            ok = await self.toolbox.confirm("rm -rf", "x")
            self.last_reply = f"risposta a {text} (conferma={ok}) chiave=SEGRETA123"

    class Free:
        def refresh(self, force=False):
            return []

    class Router:
        has_providers = True

    class San:
        def redact(self, s):
            return s.replace("SEGRETA123", "***")

    async def go():
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            team = mcp_server.Team(tmp, home=tmp, data=tmp / "data")
            team.router, team.free, team.san = Router(), Free(), San()
            orig = agent_mod.Agent
            agent_mod.Agent = FakeAgent
            try:
                out = await team.delega("leggi a.py", "fast")
                await team.delega("scrivi b.py", "bogus", "modifica")
            finally:
                agent_mod.Agent = orig
            a1, a2 = made
            assert a1.kw["unattended"] is True and "claude" not in a1.kw          # niente escalation ricorsiva
            assert a1.toolbox.mode == "strict" and a1.toolbox.unattended and a2.toolbox.mode == "normal"
            assert (a1.auto, a1.task) == (False, "fast") and a2.auto is True       # livello non valido → auto
            assert "conferma=False" in out and "RIFIUTATE" in out and "rm -rf" in out
            assert "SEGRETA123" not in out and "groq/llama" in out and "read_file" in out
            log = (tmp / "logs" / "mcp_team.jsonl").read_text().splitlines()
            assert len(log) == 2 and json.loads(log[0])["level"] == "fast"

            class Locked(Free):
                def refresh(self, force=False):
                    return ["x"]

                def format(self, bad):
                    return "non gratuito"
            team.free = Locked()
            assert (await team.delega("x")).startswith("ERRORE: FreeGuard")
    run(go())


def test_mcp_server_process_stdout_clean():
    req = (b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
           b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
           b'{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n')
    p = subprocess.run([sys.executable, "-m", "vabs.mcp_server", "--dir", str(ROOT)], input=req, capture_output=True,
                       cwd=str(ROOT), timeout=30)
    lines = [json.loads(x) for x in p.stdout.decode().splitlines()]
    assert p.returncode == 0 and [x["id"] for x in lines] == [1, 2] and lines[0]["result"]["serverInfo"]["name"] == "vabs"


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
