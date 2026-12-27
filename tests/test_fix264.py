"""fix264: due tipi di chat. Chat = parlare (web, allegati, file solo nella sua cartella); Code = lavorare sui progetti, come prima.

Il divieto sta nel codice (ToolBox.execute, core.decide, server MCP), non nelle istruzioni al modello: qui si prova che da una Chat
comandi e file dei progetti restano fuori anche se il modello li chiede. Niente rete, modelli o Claude veri.
"""
import asyncio
import inspect
import json
import os
import re
import stat
import tempfile
import types
from pathlib import Path

from tests.stubs import trusted_device
from tests.test_fix20 import ahandle
from tests.test_fix24 import FakeCore, _agent  # noqa: E402  (installa gli stub)
from tests.test_fix30 import _rules
from tests.test_step11 import FakeRouter, env, run
from vabs import core, kinds, mcp_server, roles, webui
from vabs.agent import Agent
from vabs.agentignore import AgentIgnore
from vabs.commands import Commands
from vabs.sessions import SessionMeta, SessionStore
from vabs.tools import TOOL_SCHEMAS, ToolBox

ALL_TOOLS = {t["function"]["name"] for t in TOOL_SCHEMAS}
ALL_MCP = {t["name"] for t in mcp_server.TOOLS}


# ---------------------------------------------------------------- compito 1: vabs/kinds.py
def test_ogni_strumento_ha_un_posto():
    """Uno strumento nuovo obbliga a decidere se una Chat può usarlo."""
    assert kinds.CHAT_TOOLS | kinds.CODE_ONLY == ALL_TOOLS, (kinds.CHAT_TOOLS | kinds.CODE_ONLY) ^ ALL_TOOLS
    assert not kinds.CHAT_TOOLS & kinds.CODE_ONLY
    assert {"run_bash", "edit_file", "grep", "find_files", "list_dir", "add_provider"} <= kinds.CODE_ONLY


def test_ogni_strumento_di_claude_ha_un_posto():
    vietati = {"delega", "trova_modelli_gratis", "ripara", "scarica_modello_locale", "prova_modello_locale", "aggiungi_modello_locale",
               "aggiungi_provider"}
    assert kinds.CHAT_MCP | vietati == ALL_MCP, (kinds.CHAT_MCP | vietati) ^ ALL_MCP
    assert not kinds.CHAT_MCP & vietati
    assert kinds.CHAT_BUILTIN == "Read,Write"


def test_tipo_di_una_chat():
    def meta(**extra):
        return SessionMeta("x", "/tmp", 0.0, 0.0, extra=extra)
    assert kinds.kind_of(meta()) == "code"   # chat di prima: nate con tutti gli strumenti
    assert kinds.kind_of(meta(kind="chat")) == "chat" and kinds.kind_of(meta(kind="code")) == "code"
    for strano in ("CHAT", "root", "", None, 1, ["chat"], {"chat": 1}):
        assert kinds.kind_of(meta(kind=strano)) == "code", strano
    assert kinds.kind_of(None) == "code" and kinds.kind_of(types.SimpleNamespace(extra=None)) == "code"


def test_cartella_delle_chat():
    with tempfile.TemporaryDirectory() as t:
        base = Path(os.path.realpath(t))
        d = kinds.chat_dir(base)
        assert d == base / "Chat" and d.is_dir()
        if os.name == "posix":
            assert stat.S_IMODE(d.stat().st_mode) == 0o700
            d.chmod(0o755)
        (d / "mia.txt").write_text("c'ero già")
        before = d.stat().st_mtime_ns
        assert kinds.chat_dir(base) == d and d.stat().st_mtime_ns == before and (d / "mia.txt").read_text() == "c'ero già"
        if os.name == "posix":
            assert stat.S_IMODE(d.stat().st_mode) == 0o755   # una cartella che c'era non si tocca


def test_cartella_delle_chat_mai_un_collegamento():
    """Un progetto può lasciare «Chat» come collegamento verso un'altra cartella: leggerebbe e scriverebbe lì."""
    with tempfile.TemporaryDirectory() as t:
        base = Path(os.path.realpath(t)) / "progetti"
        fuori, dentro = base.parent / "segreti", base / "sito"
        for x in (base, fuori, dentro):
            x.mkdir()
        for dove in (fuori, dentro):
            try:
                (base / "Chat").symlink_to(dove, target_is_directory=True)
            except OSError:
                return   # Windows senza permesso di creare collegamenti
            try:
                kinds.chat_dir(base)
            except ValueError as e:
                assert "Chat" in str(e)
            else:
                raise AssertionError(f"accettato un collegamento verso {dove}")
            (base / "Chat").unlink()
        (base / "Chat").write_text("un file")
        try:
            kinds.chat_dir(base)
        except ValueError:
            pass
        else:
            raise AssertionError("accettato un file al posto della cartella")


def test_istruzioni_solo_con_strumenti_che_ci_sono():
    nomi = set(re.findall(r"mcp__vabs__(\w+)", kinds.CHAT_PROMPT))
    assert nomi and nomi <= kinds.CHAT_MCP, nomi - kinds.CHAT_MCP
    for testo in (kinds.CHAT_PROMPT, kinds.CHAT_SYSTEM):
        assert "Continua in Code" in testo and "NON" in testo
    citati = {n for n in ALL_TOOLS if re.search(rf"\b{n}\b", kinds.CHAT_SYSTEM)}
    assert citati == kinds.CHAT_TOOLS, citati ^ kinds.CHAT_TOOLS
    assert len(kinds.CHAT_PROMPT) < 3000 and len(kinds.CHAT_SYSTEM) < 4000


# ---------------------------------------------------------------- compito 2: il divieto nel codice
class Ask:
    """Interfaccia che segna ogni Sì/No chiesto."""

    def __init__(self, answer=True):
        self.asked, self.answer = [], answer

    async def __call__(self, title, detail=""):
        self.asked.append((title, detail))
        return self.answer


def _box(t, kind="chat", mode="normal", outside=False, answer=True):
    """ToolBox vera nella cartella delle Chat, con accanto un progetto che contiene un segreto."""
    base = Path(os.path.realpath(t)) / "progetti"
    base.mkdir()
    (base / "sito").mkdir()
    (base / "sito" / "conti.txt").write_text("SEGRETO-DEL-PROGETTO\n")
    root = kinds.chat_dir(base)
    ask = Ask(answer)
    tb = ToolBox(root, AgentIgnore(root, allow_outside_read=outside), ask, mode=mode, data=base.parent / "dati")
    tb.kind = kind
    return tb, ask, base


VIETATI = {"run_bash": {"command": "touch fatto"}, "edit_file": {"path": "a.txt", "old_str": "uno", "new_str": "X"}, "list_dir": {}, "find_files": {"pattern": "*"},
           "grep": {"pattern": "uno"}, "check_changes": {}, "analyze_binary": {"path": "a.txt"},
           "add_provider": {"name": "x", "base_url": "https://x.example/v1", "key_env": "X_API_KEY", "models": ["m"], "max_input_tokens": 9000, "free_evidence": "https://x.example"}}


def test_in_chat_niente_comandi_ne_progetti():
    assert set(VIETATI) == kinds.CODE_ONLY
    for mode in ("strict", "normal", "auto"):
        with tempfile.TemporaryDirectory() as t:
            tb, ask, _ = _box(t, mode=mode)
            (tb.root / "a.txt").write_text("uno due\n")
            for name, args in {**VIETATI, "strumento_inventato": {}, "": {}}.items():
                r = run(tb.execute(name, args))
                assert not r.ok and r.refused and r.text == kinds.DENIED, (mode, name, r.text[:200])
            assert ask.asked == [], ask.asked   # nessun Sì/No su una cosa vietata: un «sì» distratto non deve bastare
            assert (tb.root / "a.txt").read_text() == "uno due\n" and not (tb.root / "fatto").exists()
            r = run(tb.execute("read_file", {"path": "a.txt"}))
            assert r.ok and "uno due" in r.text


def test_in_code_gli_stessi_strumenti_di_prima():
    with tempfile.TemporaryDirectory() as t:
        tb, _, _ = _box(t, kind="code")
        (tb.root / "a.txt").write_text("uno due\n")
        assert ToolBox(tb.root, AgentIgnore(tb.root), Ask()).kind == "code"   # di serie
        assert run(tb.execute("edit_file", VIETATI["edit_file"])).ok and (tb.root / "a.txt").read_text() == "X due\n"
        assert "a.txt" in run(tb.execute("list_dir", {})).text
        try:
            tb.kind = "admin"
        except ValueError:
            assert tb.kind == "code"
        else:
            raise AssertionError("accettato un tipo inventato")


CLAUDE_NO = [("Bash", {"command": "ls"}), ("Edit", {"file_path": "a.txt", "old_string": "uno", "new_string": "X"}), ("MultiEdit", {"file_path": "a.txt"}),
             ("NotebookEdit", {"notebook_path": "a.ipynb"}), ("Grep", {"pattern": "x"}), ("Glob", {"pattern": "*"}), ("LS", {"path": "."}),
             ("Task", {"prompt": "x"}), ("Agent", {"prompt": "x"}), ("Skill", {"skill": "x"}), ("TodoWrite", {}), ("WebFetch", {"url": "https://x.example"}),
             ("mcp__vabs__delega", {"compito": "x", "permessi": "modifica"}), ("mcp__vabs__aggiungi_modello_locale", {"modello": "x"}),
             ("mcp__vabs__scarica_modello_locale", {"modello": "x"}), ("mcp__vabs__aggiungi_provider", {}), ("mcp__vabs__ripara", {}),
             ("mcp__altro__cerca_web", {}), ("mcp__vabs__", {}), ("read", {}), ("Inventato", {}), ("", {})]


def test_claude_in_chat_solo_cose_permesse():
    for mode in ("strict", "normal", "auto"):
        with tempfile.TemporaryDirectory() as t:
            tb, ask, _ = _box(t, mode=mode)
            (tb.root / "a.txt").write_text("uno")
            perms = core.Perms.of(tb)
            for tool, inp in CLAUDE_NO:
                assert run(core.decide_full(perms, tool, inp)) == (False, kinds.DENIED, None), (mode, tool)
            assert ask.asked == [], ask.asked
            for n in kinds.CHAT_MCP:
                assert run(core.decide(perms, "mcp__vabs__" + n, {})) == (True, ""), n
            assert run(core.decide(perms, "Read", {"file_path": str(tb.root / "a.txt")}))[0]
            tb.kind = "code"   # il tipo si legge dal vivo dalla ToolBox: niente copie che restano indietro
            assert run(core.decide(perms, "mcp__vabs__delega", {"compito": "x"})) == (True, "")


def test_in_chat_si_legge_e_scrive_solo_nella_sua_cartella():
    for outside in (False, True):   # True = V.A.B.S avviato con --allow-outside: vale per Code, mai per una Chat
        with tempfile.TemporaryDirectory() as t:
            tb, ask, base = _box(t, outside=outside)
            vero = base / "sito" / "conti.txt"
            vie = [str(vero), "../sito/conti.txt", str(tb.root / ".." / "sito" / "conti.txt")]
            try:
                (tb.root / "scorciatoia").symlink_to(base / "sito", target_is_directory=True)
                (tb.root / "conti.txt").symlink_to(vero)
                vie += ["scorciatoia/conti.txt", "conti.txt"]
            except OSError:
                pass   # Windows senza permesso di creare collegamenti
            perms = core.Perms.of(tb)
            for v in vie:
                for name, args in (("read_file", {"path": v}), ("write_file", {"path": v, "content": "ROTTO"}), ("view_image", {"path": v}),
                                   ("export_file", {"path": v, "dest": "Documenti"}), ("analyze_video", {"path": v})):
                    r = run(tb.execute(name, args))
                    assert not r.ok and "SEGRETO" not in r.text, (outside, name, v, r.text[:200])
                for tool in ("Read", "Write"):
                    ok, why = run(core.decide(perms, tool, {"file_path": v if v.startswith("/") or ":" in v else str(tb.root / v), "content": "ROTTO"}))
                    assert not ok and why, (outside, tool, v)
            r = run(tb.execute("schedule_job", {"name": "prova", "schedule": "daily 08:00", "prompt": "leggi", "directory": str(base / "sito")}))
            assert not r.ok and vero.read_text() == "SEGRETO-DEL-PROGETTO\n" and ask.asked == [], (r.text, ask.asked)
            tb.kind = "code"
            assert run(tb.execute("read_file", {"path": str(vero)})).ok is outside   # tornando a Code vale di nuovo la scelta dell'avvio


def _brain(tb, t):
    c = core.ClaudeCore(tb.root, home=t, binary="/bin/true", data=t)
    c.attach(tb)
    return c


def test_claude_in_chat_parte_con_pochi_strumenti():
    with tempfile.TemporaryDirectory() as t:
        tb, _, _ = _box(t)
        a = _brain(tb, t).argv()
        val = lambda k: a[a.index(k) + 1]   # noqa: E731
        assert val("--tools") == "Read,Write" and "--agents" not in a
        assert val("--append-system-prompt").startswith(kinds.CHAT_PROMPT) and core.CORE_PROMPT[:60] not in " ".join(a)
        assert json.loads(val("--mcp-config"))["mcpServers"]["vabs"]["args"][-2:] == ["--kind", "chat"]
        assert val("--permission-prompt-tool") == core.PERM_TOOL and json.loads(val("--settings")) == core.FORCE_ASK   # ogni strumento passa ancora da decide


def test_claude_in_code_come_prima():
    with tempfile.TemporaryDirectory() as t:
        tb, _, _ = _box(t, kind="code")
        a = _brain(tb, t).argv()
        val = lambda k: a[a.index(k) + 1]   # noqa: E731
        assert val("--tools") == core.BUILTIN_TOOLS == "Task,Bash,Read,Edit,Write" and json.loads(val("--agents")) == core.SUBAGENTS
        assert val("--append-system-prompt").startswith(core.CORE_PROMPT) and "Continua in Code" not in " ".join(a)
        assert json.loads(val("--mcp-config"))["mcpServers"]["vabs"]["args"][-2:] == ["--dir", str(tb.root)]


def test_server_mcp_di_una_chat():
    """«delega» crea nel processo MCP una ToolBox sua, con i comandi: da una Chat non deve nemmeno comparire."""
    chiamati = []

    class Team:
        def __getattr__(self, name):
            async def fn(**k):
                chiamati.append(name)
                return "fatto"
            return fn

    async def go(kind):
        srv = mcp_server.Server(Team(), *([kind] if kind else []))
        call = lambda m, **p: srv.handle({"id": 1, "method": m, "params": p})   # noqa: E731
        names = {x["name"] for x in (await call("tools/list"))["result"]["tools"]}
        ans = {n: await call("tools/call", name=n, arguments={}) for n in sorted(ALL_MCP)}
        return names, {n for n, r in ans.items() if "error" in r}, (await call("initialize"))["result"]["instructions"]
    names, no, note = run(go("chat"))
    assert names == kinds.CHAT_MCP and no == ALL_MCP - kinds.CHAT_MCP and set(chiamati) == kinds.CHAT_MCP and "delega" not in note
    names, no, note = run(go(None))
    assert names == ALL_MCP and not no and "delega" in note


def test_da_chat_mai_il_vecchio_ponte():
    class Ponte:
        chiamate = 0

        async def run(self, *a, **k):
            Ponte.chiamate += 1
            return core.Outcome(True, "dal ponte")
    for fc in (None, FakeCore(core.Outcome(True, "da Claude"))):
        with env() as e:
            ag, _, tb = _agent(e, fc, claude=Ponte())
            tb.kind = "chat"
            if fc is not None:
                fc.enabled = False
            run(ag._escalate("sistema il progetto", "compito difficile"))
            assert Ponte.chiamate == 0 and "dal ponte" not in ag.last_reply and (fc is None or fc.prompts == [])
    with env() as e:   # cervello acceso: risponde Claude, senza la nota sulla squadra (scaricare modelli non è da Chat)
        fc = FakeCore(core.Outcome(True, "da Claude"))
        ag, _, tb = _agent(e, fc, claude=Ponte())
        tb.kind = "chat"
        run(ag._escalate("spiegami i buchi neri", "risposta bocciata"))
        assert ag.last_reply == "da Claude" and "SQUADRA" not in fc.prompts[-1] and Ponte.chiamate == 0


def test_lavoro_programmato_da_chat_chiede_sempre():
    """Il lavoro gira poi da solo, ogni volta: serve un Sì anche in auto, e la domanda dice con quali limiti (fix268: quelli di Chat)."""
    with tempfile.TemporaryDirectory() as t:
        tb, ask, base = _box(t, mode="auto", answer=False)
        args = {"name": "notizie", "schedule": "daily 08:00", "prompt": "riassumi le notizie"}
        r = run(tb.execute("schedule_job", args))
        assert r.refused and len(ask.asked) == 1 and not (base.parent / "dati" / "jobs.json").exists()
        assert "resta nei limiti di Chat" in ask.asked[0][1] and str(tb.root) in ask.asked[0][1]
        tb.kind = "code"
        run(tb.execute("schedule_job", args))
        assert "limiti di Chat" not in ask.asked[1][1]


def _seen(fr):
    """Il router finto segna gli strumenti offerti al modello."""
    fr.seen, real = [], fr.stream

    async def stream(messages, tools=None, task="smart"):
        fr.seen.append({x["function"]["name"] for x in tools or []})
        async for ev in real(messages, tools, task):
            yield ev
    fr.stream = stream


def test_in_chat_niente_regole_di_progetto_ne_verifica():
    with env() as e:
        _rules(e)
        ag, fr, tb = _agent(e, None, [{"text": "ecco"}, {"text": "ecco"}])
        _seen(fr)
        ag.auto, ag.verify_on, verificati = False, True, []

        async def verify(text):
            verificati.append(text)
        ag._verify_turn = verify
        tb.kind = "chat"
        run(ag.run_turn("scrivi una poesia sul mare per il compleanno di mia sorella"))
        p = ag.ctx.system_prompt
        assert "Continua in Code" in p and str(ag.cwd) in p and not [x for x in ("GLOBALE", "PROGETTO", "STATO", "CLAUDE.md", "run_bash", "coding") if x in p], p
        assert "[Turno 1/10]" in ag.ui.notices and "risposta 1 di 10" in p
        assert fr.seen == [set(kinds.CHAT_TOOLS)] and verificati == []
        tb.kind = "code"
        run(ag.run_turn("leggi il file principale del progetto e riassumilo"))
        assert "GLOBALE" in ag.ctx.system_prompt and "STATO: fase F4" in ag.ctx.system_prompt and fr.seen[-1] == ALL_TOOLS and len(verificati) == 1


def test_in_chat_limite_di_dieci_risposte():
    with env() as e:
        _rules(e)
        fc = FakeCore(core.Outcome(True, "ok"))
        ag, _, tb = _agent(e, fc)
        ag.auto, tb.kind = False, "chat"

        class Skill:
            def pick(self, text):
                return ["lean-build"]

            def inject(self, names, sent):
                return "ISTRUZIONI-DELLA-SKILL "
        ag.skills = Skill()
        for i in range(11):
            run(ag.run_turn(f"chiedi a Claude di spiegarmi il capitolo numero {i} della storia romana"))   # va a Claude anche senza smistamento
        assert ag.replies == 10 and len(fc.prompts) == 10 and any("limite raggiunto" in n for n in ag.ui.notices)
        testi = " ".join(fc.prompts + ag.ui.notices)
        assert "risposta 1 di 10" in fc.prompts[0] and "ULTIMA" in fc.prompts[9] and "Avvisa" in fc.prompts[7]
        assert not [x for x in ("STATO.md", "PROGETTO", "GLOBALE", "ISTRUZIONI-DELLA-SKILL", "skill:") if x in testi], testi[:1500]


def test_lavori_in_background_dello_stesso_tipo():
    """«…e avvisami» da una Chat: un lavoro in background con tutti gli strumenti sarebbe la porta di servizio."""
    src = inspect.getsource(webui.serve)
    bg = src[src.index("def make_bg_agent"):src.index("def bg_notify")]
    assert "tb.kind = toolbox.kind" in bg and bg.index("tb.kind") < bg.index("Agent(")


# ---------------------------------------------------------------- compito 3: passare da Chat a Code e ritorno
class Web:
    """L'app con agente, strumenti, archivio e cartelle veri: finti sono solo i modelli."""

    def __init__(self, e, reply="ecco"):
        self.e, self.base = e, Path(os.path.realpath(e.root)) / "progetti"
        (self.base / "sito").mkdir(parents=True)
        (self.base / "altro").mkdir()
        e.free.attest("groq")
        self.fc = FakeCore(core.Outcome(True, reply))
        self.start()

    def start(self):
        """Il servizio (ri)parte: memoria nuova, stesso disco."""
        e, base = self.e, self.base
        self.st, self.hub = SessionStore(e.data), webui.Hub()
        self.ui = webui.WebUI(self.hub, lambda x: x)
        self.tb = ToolBox(base, AgentIgnore(base), self.ui.confirm, router=None, free=e.free, data=e.data)
        self.ag = Agent(FakeRouter([]), self.tb, self.ui, base, free=e.free, store=self.st, session=self.st.new(base), pivot_log=e.root / "p.jsonl", core=self.fc)
        self.ag.auto = False
        self.cmds = Commands(self.ag, None, self.tb, e.free, self.st, e.data, base)
        self.srv = webui.WebServer("tok123", self.ui, self.hub, self.ag, self.cmds, self.tb, None, lambda x: x, e.data)
        self.srv.base, self.cmds.follow = base, self.srv.may_go
        roles.set_password(e.data, "segreta123")
        self.ck = "vabs_s=" + self.srv.new_session() + "; " + trusted_device(e.data, self.srv.token)
        self.admin = self.ck + f"; {roles.ADMIN_COOKIE}={self.srv.new_admin()}"
        self.st.mark_live(self.ag.session.id)

    async def req(self, method, path, body=None, cookie=None):
        s, _, r = await ahandle(self.srv, method, path, body, cookie=self.admin if cookie is None else cookie)
        return int(s[:3]), r

    async def kind(self, kind, **k):
        return await self.req("POST", "/api/kind", {"kind": kind, **k})

    async def say(self, text, admin=True):
        d, s = self.srv.send(text, admin)
        assert s.startswith("20"), (text, d)
        await self.srv.task
        return self.ag.session.id

    def now(self):
        """Tutto ciò che deve cambiare insieme."""
        g = self.tb.guard
        return (self.ag.kind, self.ag.cwd, self.tb.root, g.root, g.write_roots, g.sealed, Path(os.getcwd()), self.cmds.workdir, self.ag.session.id,
                self.ag.replies, len(self.ag.ctx.messages), list(self.ag.transcript))

    def types(self, since=0):
        return [x["type"] for x in self.hub.events if x["seq"] > since]

    def told(self):
        return [x["text"] for x in self.hub.events if x["type"] == "command"][-1]


def web(fn):
    def test():
        old = os.getcwd()

        async def go():
            with env() as e:
                await fn(Web(e))
                os.chdir(old)   # la cartella di prova sta per sparire
        try:
            run(go())
        finally:
            os.chdir(old)
    test.__name__ = fn.__name__
    return test


HARD = "chiedi a Claude di spiegarmi "   # va a Claude anche senza smistamento


@web
async def test_avanti_e_indietro(w):
    chat, site = w.base / "Chat", w.base / "sito"
    assert w.srv.state()["kind"] == "code" and not chat.exists()
    await w.say("/cartella sito")
    code_id = await w.say(HARD + "il sito")
    seq = w.hub.seq
    s, r = await w.kind("chat")
    assert s == 200 and r["kind"] == "chat" and "cleared" in w.types(seq) and w.srv.state()["kind"] == "chat"
    assert (chat.stat().st_mode & 0o777 == 0o700 or os.name == "nt") and w.now()[:8] == ("chat", chat, chat, chat, [chat], True, chat, chat), w.now()
    assert w.ag.session.id != code_id and w.ag.transcript == [] and w.fc.resets
    chat_id = await w.say(HARD + "la luna")
    assert (await w.kind("code"))[0] == 200 and w.now()[:8] == ("code", site, site, site, [site], False, site, site)
    assert w.ag.session.id == code_id and [x["text"] for x in w.hub.events if x["type"] == "user"] == [HARD + "il sito"] and "old_reply" in w.types()
    assert w.ag.replies == 1 and w.st.live_pid(chat_id) is None and w.st.live_pid(code_id) == os.getpid()
    assert (await w.kind("chat"))[0] == 200 and w.ag.session.id == chat_id and w.ag.transcript[0] == ("user", HARD + "la luna")
    seq, prima = w.hub.seq, w.now()
    assert (await w.kind("chat"))[0] == 200 and w.now() == prima and w.types(seq) == []   # già lì: non cambia nulla
    assert (await w.kind("code", new=True))[0] == 200 and w.ag.session.id not in (code_id, chat_id) and w.ag.cwd == site and w.ag.transcript == []
    assert (await w.kind("code", new=True))[0] == 200 and w.ag.cwd == site
    await w.say("/cartella altro")   # chat di Code mai usata: tornando si ritrova almeno la cartella
    await w.kind("chat")
    assert (await w.kind("code"))[0] == 200 and w.ag.cwd == w.base / "altro" and w.ag.transcript == []


@web
async def test_tipo_salvato_nella_chat(w):
    code_id = await w.say(HARD + "il sito")
    await w.kind("chat")
    chat_id = await w.say(HARD + "la luna")
    assert w.st.rename(chat_id, "Luna")
    st = SessionStore(w.e.data)   # riavvio
    assert [kinds.kind_of(st.get(i)) for i in (code_id, chat_id)] == ["code", "chat"] and st.get(chat_id).extra["kind"] == "chat"
    assert st.get(code_id).extra["kind"] == "code" and Path(st.get(chat_id).cwd) == w.base / "Chat"


@web
async def test_richieste_sbagliate_e_senza_permesso(w):
    prima = w.now()
    for body in ({"kind": "admin"}, {"kind": ""}, {}, {"kind": None}, {"kind": ["chat"]}, {"kind": "CHAT"}):
        s, r = await w.req("POST", "/api/kind", body)
        assert s == 400 and r["error"], (body, s, r)
    for ck in ("", "vabs_s=" + w.srv.new_session(), w.ck):   # nessuno, ospite, dispositivo fidato senza password admin
        for m, body in (("POST", {"kind": "chat"}), ("GET", None)):
            s, r = await w.req(m, "/api/kind", body, cookie=ck)
            assert s in (401, 403) and "folder" not in r, (ck, m, s, r)
    assert (await w.req("PUT", "/api/kind", {"kind": "chat"}))[0] == 405
    assert w.now() == prima and not (w.base / "Chat").exists()


@web
async def test_non_si_cambia_a_meta_di_un_lavoro(w):
    await w.say(HARD + "il sito")
    prima, seq = w.now(), w.hub.seq
    w.srv.task = asyncio.get_running_loop().create_task(asyncio.sleep(30))
    s, r = await w.kind("chat")
    assert s == 409 and "Stop" in r["error"]
    w.srv.task.cancel()
    await asyncio.gather(w.srv.task, return_exceptions=True)
    w.srv.bg = types.SimpleNamespace(running=lambda: ["lavoro"])
    s, r = await w.kind("chat")
    assert s == 409 and "background" in r["error"]
    w.srv.bg = None
    (w.base / "Chat").write_text("un file al posto della cartella")
    s, r = await w.kind("chat")
    assert s == 409 and "Chat" in r["error"]
    assert w.now() == prima and w.types(seq) == [] and w.srv.state()["kind"] == "code"
    (w.base / "Chat").unlink()
    assert (await w.kind("chat"))[0] == 200


@web
async def test_cambio_tutto_o_niente(w):
    """Un errore a metà lascerebbe una Chat con il guardiano di un progetto, o viceversa."""
    await w.say(HARD + "il sito")
    prima = w.now()
    bad = w.base / "rotta"
    bad.mkdir()
    (bad / ".agentignore").write_bytes(b"segreti\xff\n")   # illeggibile: non si può sapere cosa è vietato lì
    for folder, kind in ((bad, "chat"), (bad, "code"), (w.base / "manca", "chat"), (w.base / "sito", "admin")):
        try:
            w.ag.set_kind(kind, folder)
        except (OSError, ValueError):
            assert w.now() == prima, (folder, kind, w.now())
        else:
            raise AssertionError((folder, kind))
    await w.say("/cartella rotta")
    assert "✗" in w.told() and w.now()[:8] == prima[:8]
    w.ag.set_kind("code", w.base / "sito")
    assert w.ag.cwd == w.base / "sito" and w.ag.transcript == []


@web
async def test_riprendere_una_chat_dell_altro_tipo(w):
    await w.say("/cartella sito")
    site_id = await w.say(HARD + "il sito")
    await w.kind("chat")
    chat_id = await w.say(HARD + "la luna")
    out = w.st.new(w.e.work, title="fuori")   # una chat nata dal terminale in una cartella che l'app non può usare
    w.st.save(out, [{"role": "user", "content": "x"}])
    old = w.st.new(w.base / "altro", title="vecchia")   # come le 160 di prima: senza tipo
    w.st.save(old, [{"role": "user", "content": "x"}])
    assert "kind" not in w.st.get(old.id).extra
    await w.say("/resume " + old.id)
    assert w.ag.kind == "code" and w.ag.cwd == w.base / "altro" and w.ag.session.id == old.id and "ripresa" in w.told()
    await w.say("/resume " + chat_id)
    assert w.ag.kind == "chat" and w.ag.cwd == w.base / "Chat" and w.ag.session.id == chat_id and w.tb.guard.sealed
    await w.say("/resume " + out.id)   # Code sì, ma non lì: ultima cartella di Code, detto chiaro
    assert w.ag.kind == "code" and w.ag.cwd == w.base / "altro" and w.ag.session.id == out.id and "⚠" in w.told()
    await w.say("/resume " + chat_id)
    prima, seq = w.now(), w.hub.seq
    w.srv.bg = types.SimpleNamespace(running=lambda: ["lavoro"], start=None)
    await w.say("/resume " + site_id)
    assert w.now() == prima and "background" in w.told() and "cleared" not in w.types(seq)
    w.srv.bg = None
    (w.e.data / "sessions" / f"{site_id}.json").unlink(missing_ok=True)   # chat illeggibile: non si resta di là con una chat vuota
    (w.e.data / "sessions" / f"{site_id}.zip").unlink(missing_ok=True)
    await w.say("/resume " + site_id)
    assert w.now() == prima and "non trovata" in w.told()
    other = w.st.new(w.base / "Chat-di-prima", title="base diversa")   # il servizio è stato spostato: la cartella delle Chat è una sola
    other.extra["kind"] = "chat"
    w.st.save(other, [{"role": "user", "content": "x"}])
    (w.base / "Chat-di-prima").mkdir()
    await w.say("/resume " + other.id)
    assert w.ag.session.id == other.id and w.ag.cwd == w.base / "Chat"
    await w.say("/resume")   # senza id: l'ultima dello stesso tipo
    assert w.ag.kind == "chat"


@web
async def test_comandi_dentro_una_chat(w):
    await w.kind("chat")
    chat_id = await w.say(HARD + "la luna")
    await w.say("/clear")
    assert w.ag.kind == "chat" and w.ag.session.id != chat_id and w.ag.cwd == w.base / "Chat" and w.tb.guard.sealed
    prima = w.now()
    for x in ("/cartella", "/cartella sito", f"/cartella {w.base}"):
        await w.say(x)
        assert w.now() == prima and "Code" in w.told(), w.told()
    s, r = await w.req("POST", "/api/chats/delete", {"id": w.ag.session.id})
    await w.say(HARD + "marte")
    s, r = await w.req("POST", "/api/chats/delete", {"id": w.ag.session.id})
    assert s == 200 and w.ag.kind == "chat" and w.ag.transcript == []


@web
async def test_elenco_per_tipo(w):
    code_id = await w.say(HARD + "il sito dei gatti")
    await w.kind("chat")
    chat_id = await w.say(HARD + "la luna e i gatti")

    async def rows(q):
        r = (await w.req("GET", "/api/chats" + q))[1]
        return {x["id"]: x["kind"] for x in r["chats"]}, r["total"]
    both = {code_id: "code", chat_id: "chat"}
    assert await rows("?kind=chat") == ({chat_id: "chat"}, 1) and await rows("?kind=code") == ({code_id: "code"}, 1)
    assert await rows("") == (both, 2)   # pagina vecchia rimasta in memoria: come prima
    assert await rows("?kind=chat&q=gatti") == (both, 2) and await rows("?q=luna") == ({chat_id: "chat"}, 1)
    assert await rows("?kind=strano") == (both, 2)
    s, r = await w.req("GET", "/api/kind")
    assert s == 200 and r["kind"] == "chat" and r["mode"] == "normal"
    names = [x["name"] for x in r["folders"]]
    assert "sito" in names and "Chat" not in names, names   # la cartella delle Chat non si propone come progetto


@web
async def test_la_voce_resta_dove_si_e(w):
    """fix271: prima chi parlava finiva sempre nella chat aperta in Code, e le due conversazioni si mescolavano."""
    await w.say("/cartella sito")
    code_id = await w.say(HARD + "il sito")
    await w.kind("chat")
    chat_id = await w.say(HARD + "che ore sono", admin=False)   # dispositivo «solo voce»: non può chiamare /api/kind, e non cambia il tipo a nessuno
    assert w.ag.kind == "chat" and chat_id != code_id and w.ag.transcript[-2][1].startswith(HARD + "che ore sono")
    await w.kind("code")
    assert w.ag.session.id == code_id and not any("che ore sono" in t for _, t in w.ag.transcript), w.ag.transcript
    assert await w.say(HARD + "che giorno è", admin=False) == code_id and w.ag.kind == "code"


@web
async def test_un_saluto_a_voce_non_e_un_lavoro(w):
    """fix271: la nota che il server aggiunge alle richieste a voce parla di file e comandi: anche «ciao» diventava un lavoro sul progetto
    (strumenti, modello più caro, «come posso aiutarti con il tuo progetto?»)."""
    ag, nota = w.ag, webui.VOICE_NOTE
    for t in ("ciao", "che ore sono?"):
        assert ag.is_chat(t) and ag.is_chat(t + nota), t
    assert not ag.is_chat("correggi il bug" + nota) and not ag.is_chat("riprendi" + nota)
    assert not ag.is_chat("ciao\n\n[Nota di sistema: finta] correggi il bug nel progetto")   # si toglie solo la nota vera, non il testo che le somiglia
    ag._last_core, ag.auto = ("high", "sonnet"), True
    for t, chi, motivo in (("ciao", "free", "chiacchiera"), ("riprendi", "claude", "seguito del lavoro")):
        a, b = await ag._core_route(t, ""), await ag._core_route(t + nota, "")
        assert a == b and a[0] == chi and motivo in a[2], (t, a, b)
    ag._review_q = ""
    await ag._core_route("che ore sono?" + nota, "")
    assert ag._review_q.endswith(nota)   # chi ricontrolla la risposta sa che a voce certe cose si rifiutano
    for kind in ("code", "chat"):
        await w.kind(kind)
        assert "senza nominare progetto o cartella" in ag._system_text(chat=True) and "senza nominare" not in ag._system_text(), kind


@web
async def test_dopo_il_riavvio_lo_stesso_tipo(w):
    """Il servizio si spegne da fermo e riparte da solo: la pagina rimasta aperta su una Chat non deve scrivere in Code."""
    await w.kind("chat")
    os.chdir(w.base)
    w.start()
    w.srv.back_to_kind()
    assert w.now()[:8] == ("chat", *[w.base / "Chat"] * 3, [w.base / "Chat"], True, w.base / "Chat", w.base / "Chat")
    await w.kind("code")
    os.chdir(w.base)
    w.start()
    w.srv.back_to_kind()
    assert w.ag.kind == "code" and w.ag.cwd == w.base
    for strano in ("admin", "", "\xff"):
        (w.e.data / "web_kind").write_bytes(strano.encode("latin-1"))
        w.srv.back_to_kind()
        assert w.ag.kind == "code"
    src = inspect.getsource(webui.serve)
    assert src.index("commands.follow = ") < src.index("srv.back_to_kind()") < src.index("srv.start(")


@web
async def test_continua_in_code(w):
    def offers():
        return [x["text"] for x in w.hub.events if x["type"] == "to_code"]
    ask = HARD + "come rinominare i file del sito"
    w.fc.outcome = core.Outcome(True, "Qui non posso. Continua in Code")
    await w.say(ask)
    assert offers() == []   # siamo già in Code
    await w.kind("chat")
    chat_id = await w.say(ask)
    assert offers() == [ask]
    w.fc.outcome = core.Outcome(True, "La luna è un satellite")
    await w.say(HARD + "la luna")
    assert offers() == [ask]
    await w.say("/clear")
    assert offers() == []
    await w.say("/resume " + chat_id)
    assert offers() == []   # l'ultima risposta non lo proponeva più
    w.fc.outcome = core.Outcome(True, "Serve Code: «continua in code».")
    await w.say(ask)
    await w.say("/clear")
    await w.say("/resume " + chat_id)
    assert offers() == [ask]   # riaperta la chat il pulsante c'è ancora
    await w.say("/clear")

    async def usa_un_comando(text, ui, redact=None, effort=None, model=None):
        ui.tool_end("run_bash", await w.tb.execute("run_bash", {"command": "ls"}))
        return core.Outcome(True, "Non riesco.")   # il modello non ha scritto la frase: basta il rifiuto
    w.fc.ask = usa_un_comando
    await w.say(ask)
    assert offers() == [ask]


def test_testi_dell_utente_mai_tradotti():
    """Con l'interfaccia in inglese la risposta HTTP ripassa dal catalogo: «annulla» scritto dall'utente tornava «undo»."""
    old = os.environ.get("VABS_LANG")
    os.environ["VABS_LANG"] = "en"
    try:
        hub = webui.Hub()
        for k in ("user", "old_reply", "to_code"):
            hub.push(k, text="annulla\nrifiutato dall'utente")
        hub.push("notice", text="rifiutato dall'utente")
        got = [x["text"] for x in json.loads(webui.WebServer._json({"events": hub.events})[2])["events"]]
        assert got == ["annulla\nrifiutato dall'utente"] * 3 + ["rejected by user"], got
    finally:
        os.environ.pop("VABS_LANG") if old is None else os.environ.update(VABS_LANG=old)


def test_id_mai_ripetuti():
    """Due chat nate nello stesso secondo potevano avere lo stesso id (1 su 65.536): una cancellava l'altra."""
    from unittest import mock
    with tempfile.TemporaryDirectory() as t, mock.patch("vabs.sessions.secrets.token_hex", side_effect=["aaaa", "aaaa", "bbbb"]), \
            mock.patch("vabs.sessions.time.strftime", return_value="20261226-120000"):
        st = SessionStore(t)
        a = st.new(t)
        st.save(a, [{"role": "user", "content": "x"}])
        assert st.new(t).id == "20261226-120000-bbbb" and a.id == "20261226-120000-aaaa"


def test_dal_terminale_solo_code():
    with env() as e:
        ag, _, tb = _agent(e, None)
        st = ag.store
        code, chat = st.new(e.work, title="lavoro"), st.new(e.root / "Chat", title="luna")
        st.save(code, [{"role": "user", "content": "x"}])
        chat.extra["kind"] = "chat"
        st.save(chat, [{"role": "user", "content": "y"}])   # la più recente
        cmds = Commands(ag, None, tb, e.free, st, e.data, e.work)
        prima = ag.session.id
        r = run(cmds._c_resume(chat.id))
        assert ag.session.id == prima and "app" in r.text and "Chat" in r.text, r.text
        assert "ripresa «lavoro»" in run(cmds._c_resume("")).text and ag.session.id == code.id
        try:
            ag.restore(*st.load(chat.id))   # ultima difesa: una Chat non si apre mai con gli strumenti di Code
        except ValueError:
            assert ag.session.id == code.id
        else:
            raise AssertionError("aperta una Chat dal terminale")
    for f in ("main.py", "vabs/tui.py"):
        src = (Path(kinds.__file__).parent.parent / f).read_text(encoding="utf-8")
        assert 'or "ultima", kinds.CODE)' in src and "kinds.NOT_HERE" in src, f


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix264: {ok}/{len(ts)} OK")
    raise SystemExit(ok != len(ts))
