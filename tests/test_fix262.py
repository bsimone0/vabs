"""fix262: il cervello Claude usa gli stessi strumenti dei modelli gratuiti (schermo, pagine web, telefono, lavori programmati,
provider) e il controllo dello schermo funziona anche quando il Sì/No si dà dallo stesso PC.

Caso vero (25/12): «aprila come controllo del computer» → Claude non aveva lo strumento, lanciava xdg-open e diceva «ho aperto».
Niente schermo, rete o Claude veri: subprocess e interfaccia sono simulati.
"""
import asyncio
import inspect
import json
import os
import sys
import tempfile
from pathlib import Path

from tests import stubs

stubs.install()
from vabs import core, i18n, mcp_server, oscompat, screen, webui  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import GUEST_TOOLS, TOOL_SCHEMAS, ToolBox  # noqa: E402

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


class Desk:
    """Scrivania X11 finta: finestre {id: titolo}, quella attiva, quella sotto il puntatore, comandi eseguiti."""

    def __init__(self, windows, active, under=None, stubborn=False):
        self.windows, self.active, self.under, self.stubborn = dict(windows), active, under, stubborn
        self.calls = []

    def run(self, argv, env=None, timeout=20):
        self.calls.append(argv)
        a = argv[1:]
        if a[:1] == ["getdisplaygeometry"]:
            return True, "1000 1000"
        if a == ["getactivewindow", "getwindowname"]:
            return True, self.windows.get(self.active, "")
        if a == ["getactivewindow", "getwindowpid"]:
            return True, "1"
        if a == ["getactivewindow"]:
            return True, str(self.active)
        if a[:1] == ["windowactivate"]:
            if not self.stubborn:
                self.active = int(a[-1])
            return True, ""
        if a[:1] == ["getwindowname"]:
            return True, self.windows.get(int(a[1]), "")
        if a[:1] == ["mousemove"] and a[-2:] == ["getmouselocation", "--shell"]:
            return True, f"X={a[1]}\nY={a[2]}\nSCREEN=0\nWINDOW={self.under or self.active}"
        return True, ""

    def did(self, verb):
        return [c for c in self.calls if verb in c[1:] and "getmouselocation" not in c]


BROWSER, VABS, SAFE = 11, 22, 33
WINS = {BROWSER: "Chat - Google Chrome", VABS: "V.A.B.S", SAFE: "Bitwarden"}


def act(desk, args, answer=True, moves_to=VABS, mode="normal"):
    """Una chiamata a screen_control: come nella realtà, per rispondere l'utente porta davanti la finestra `moves_to`."""
    asked = []

    async def confirm(title, detail=""):
        asked.append((title, detail))
        if moves_to:
            desk.active = moves_to
        return answer
    old, env = screen._run, {k: os.environ.get(k) for k in ("VABS_SCREEN", "DISPLAY", "XDG_SESSION_TYPE", "WAYLAND_DISPLAY")}
    old_which, old_plat = screen._which, screen.PLATFORM
    os.environ.update(VABS_SCREEN="on", DISPLAY=":0", XDG_SESSION_TYPE="x11")
    os.environ.pop("WAYLAND_DISPLAY", None)
    screen._run, screen._which, screen.PLATFORM = desk.run, lambda n: "/usr/bin/" + n, "linux"
    try:
        with tempfile.TemporaryDirectory() as d:
            box = ToolBox(Path(d), AgentIgnore(Path(d)), confirm, mode=mode, data=Path(d))
            return asyncio.run(box.execute("screen_control", args)), asked
    finally:
        screen._run, screen._which, screen.PLATFORM = old, old_which, old_plat
        for k, v in env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


# ---- la finestra giusta torna davanti dopo il Sì dato nella finestra di V.A.B.S
d = Desk(WINS, BROWSER)
r, asked = act(d, {"action": "type", "text": "ciao"})
check("type: scrive nella finestra mostrata nel Sì/No", r.ok and d.did("type") and d.active == BROWSER)
check("type: il Sì/No mostra quella finestra", "Google Chrome" in asked[0][1])
d = Desk(WINS, BROWSER, stubborn=True)
r, _ = act(d, {"action": "type", "text": "ciao"})
check("type: se la finestra non torna davanti non scrive", not r.ok and r.refused and not d.did("type"))
d = Desk(WINS, BROWSER)
r, _ = act(d, {"action": "type", "text": "ciao"}, answer=False)
check("No: niente tastiera e niente finestre spostate", r.refused and not d.did("type") and not d.did("windowactivate"))
d = Desk(WINS, BROWSER)
r, _ = act(d, {"action": "type", "text": "ciao"}, moves_to=None)
check("Sì dal telefono: nessuno spostamento inutile", r.ok and not d.did("windowactivate"))

# ---- mai nella finestra di V.A.B.S (potrebbe rispondersi da solo ai Sì/No o scrivere messaggi al posto dell'utente)
for args in ({"action": "type", "text": "/mode auto"}, {"action": "key", "key": "enter"}):
    d = Desk(WINS, VABS)
    r, asked = act(d, args)
    check(f"{args['action']}: rifiutato in V.A.B.S senza nemmeno chiedere", r.refused and not asked and "alt+tab" in r.text)
d = Desk(WINS, VABS)
r, asked = act(d, {"action": "key", "key": "alt+tab"})
check("alt+tab permesso per uscire da V.A.B.S", r.ok and len(asked) == 1 and d.did("key"))
for extra in ("ctrl+tab", "alt+f4", "tab"):
    r, asked = act(Desk(WINS, VABS), {"action": "key", "key": extra})
    check(f"{extra} in V.A.B.S resta rifiutato", r.refused and not asked)
for a in ("click", "double_click", "right_click"):
    d = Desk(WINS, BROWSER, under=VABS)
    r, _ = act(d, {"action": a, "x": 0.5, "y": 0.5})
    check(f"{a}: mai sui pulsanti di V.A.B.S", r.refused and not d.did("click"))
d = Desk(WINS, BROWSER, under=SAFE)
r, _ = act(d, {"action": "click", "x": 0.5, "y": 0.5})
check("clic: mai su una finestra di password anche se non è quella attiva", r.refused and not d.did("click"))
d = Desk(WINS, VABS, under=BROWSER)
r, _ = act(d, {"action": "click", "x": 0.5, "y": 0.5})
check("clic su un'altra finestra: funziona", r.ok and d.did("click"))
check("own_window: titolo", screen.own_window("x11", "V.A.B.S") and screen.own_window("win", "V.A.B.S - Google Chrome")
      and not screen.own_window("win", "Chat - Google Chrome"))

# ---- foto: dice cosa c'è davanti e quanto manca
from vabs import vision  # noqa: E402

old = vision.describe, vision.candidates, screen.screenshot


async def fake_describe(router, p, q=""):
    return True, "testo " * 400, "groq/x"


def shot(be, data):
    p = screen.private_dir(Path(data)) / "shot-t.jpg"
    p.write_bytes(b"\xff\xd8\xff" + b"0" * 300)
    return True, "", p


vision.describe, vision.candidates, screen.screenshot = fake_describe, lambda router: [("groq", None, "x", False)], shot
try:
    d = Desk(WINS, BROWSER)
    r, _ = act(d, {"action": "screenshot"})
    check("foto: la finestra che c'era torna davanti", r.ok and d.active == BROWSER and "Google Chrome" in r.text)
    r, _ = act(Desk(WINS, VABS), {"action": "screenshot"})
    check("foto con V.A.B.S davanti: lo dice", r.ok and "alt+tab" in r.text)
finally:
    vision.describe, vision.candidates, screen.screenshot = old


class _Msg:
    def __init__(self, text, why):
        self.choices = [type("C", (), {"message": type("M", (), {"content": text})(), "finish_reason": why})()]


class _Client:
    def __init__(self, why):
        async def create(**k):
            return _Msg("pagina", why)
        self.chat = type("X", (), {"completions": type("Y", (), {"create": staticmethod(create)})()})()


def describe(why):
    old_c = vision.candidates
    vision.candidates = lambda router: [("groq", _Client(why), "x", False)]
    try:
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "a.png"
            p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 50)
            return asyncio.run(vision.describe(type("R", (), {})(), p, "x", offline=False))[1]
    finally:
        vision.candidates = old_c


check("visione: risposta tagliata = si dice", "TRONCATA" in describe("length") and "TRONCATA" not in describe("stop"))

# ---- open_url non dichiara più riuscito ciò che non ha visto
import webbrowser  # noqa: E402

old_open = webbrowser.open
webbrowser.open = lambda u, new=0: True
try:
    good, msg = screen.execute("x11", {"action": "open_url", "url": "https://example.com"})
finally:
    webbrowser.open = old_open
check("open_url: comando mandato, non «aperto»", good and "aperto" not in msg and "example.com" in msg)

# ---- ponte: ogni strumento MCP nuovo arriva a quello giusto della ToolBox, con le sue conferme
names = {t["name"] for t in mcp_server.TOOLS}
schemas = {t["function"]["name"]: t["function"]["parameters"] for t in TOOL_SCHEMAS}
check("gli strumenti nuovi sono nell'elenco di Claude",
      {"schermo", "leggi_pagina", "azione_telefono", "programma_lavoro", "aggiungi_provider"} <= names)
check("ogni strumento del ponte esiste nella ToolBox", all(v in schemas for v in core.BRIDGE.values()) and set(core.BRIDGE) <= names)
for mcp, tool in core.BRIDGE.items():
    params = set(next(t for t in mcp_server.TOOLS if t["name"] == mcp)["inputSchema"]["properties"])
    accepted = set(inspect.signature(getattr(ToolBox, "_t_" + tool)).parameters)
    check(f"{mcp}: argomenti accettati da {tool}", params <= accepted)
    check(f"{mcp}: mai agli ospiti (salvo il web)", tool not in GUEST_TOOLS or tool == "web_fetch")
# ogni strumento dei gratuiti è raggiungibile da Claude: direttamente, col ponte, o con una ragione scritta
check("nessuno strumento resta fuori senza motivo", set(schemas) <= set(core.BRIDGE.values()) | set(core.NATIVE))


class _Res:
    ok, text = True, "x" * 50000


class _Box:
    def __init__(self):
        self.got = []

    async def execute(self, name, args):
        self.got.append((name, args))
        return _Res()


async def bridge():
    """Giro vero sul socket: MCP → processo principale → ToolBox."""
    box = _Box()
    c = core.ClaudeCore.__new__(core.ClaudeCore)
    c._sock_server, c.perms = None, type("P", (), {"box": box})()
    await c._serve_perms()
    os.environ["VABS_CORE_SOCK"], os.environ[oscompat.TOKEN_ENV] = c.sock_path, c._sock_token or ""
    try:
        with tempfile.TemporaryDirectory() as t:
            team = mcp_server.Team(Path(t), home=Path(t), data=Path(t))
            srv = mcp_server.Server(team)
            out = {}
            for name, args in {"schermo": {"action": "screenshot", "question": "q"}, "leggi_pagina": {"url": "https://example.com"},
                               "azione_telefono": {"kind": "call", "number": "+39 333 1234567"},
                               "programma_lavoro": {"name": "a", "schedule": "daily 08:00", "prompt": "p"},
                               "aggiungi_provider": {"name": "x"}, "notifica": {"text": "ciao"}}.items():
                m = await srv.handle({"id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
                out[name] = m["result"]["content"][0]["text"]
            log = [json.loads(x) for x in (Path(t) / "logs" / "mcp_team.jsonl").read_text().splitlines()]
        r1 = await oscompat.perm_request(c.sock_path, {"kind": "file_tool", "name": "run_bash", "args": {"command": "id"}}, 5, c._sock_token or "")
        return box.got, out, log, r1
    finally:
        os.environ.pop("VABS_CORE_SOCK", None)
        os.environ.pop(oscompat.TOKEN_ENV, None)
        c._sock_server.close()


got, out, log, denied = asyncio.run(bridge())
check("ponte: nomi giusti", [n for n, _ in got] == ["screen_control", "web_fetch", "phone_action", "schedule_job", "add_provider", "notify_me"])
check("ponte: argomenti intatti", got[0][1] == {"action": "screenshot", "question": "q"} and got[2][1]["number"] == "+39 333 1234567")
check("ponte: uno strumento fuori elenco è negato", not denied["ok"] and len(got) == 6)
check("ponte: testi lunghi non più tagliati a 2000 caratteri, e il taglio si dice", len(out["schermo"]) > 9000 and "TRONCATO" in out["schermo"][-80:])
check("ponte: l'esito finisce nel registro senza i contenuti", [x["tool"] for x in log][:2] == ["schermo", "leggi_pagina"]
      and "1234567" not in json.dumps(log))
check("le conferme restano nella ToolBox: schermo e lavori le chiedono sempre", all(
    "self.confirm(" in inspect.getsource(getattr(ToolBox, "_t_" + n)) for n in ("screen_control", "schedule_job", "add_provider")))

# ---- istruzioni a Claude
p = core.CORE_PROMPT
desc = {t["name"]: t["description"] for t in mcp_server.TOOLS}
check("prompt: al posto di curl e xdg-open", all(f"mcp__vabs__{n}" in p for n in ("schermo", "leggi_pagina")) and "mai xdg-open" in p
      and "Al posto di crontab" in desc["programma_lavoro"])
check("prompt: sincerità", "SINCERITÀ" in p and "partito" in p and "da qui non posso" in p)
from vabs.agent import SYSTEM_PROMPT  # noqa: E402

check("anche i gratuiti non dichiarano fatto ciò che non hanno visto", "partito" in SYSTEM_PROMPT)

# ---- accensione: solo dal PC, ma con un comando che esiste davvero; spegnere si può da ovunque
with tempfile.TemporaryDirectory() as t:
    os.environ.pop("VABS_SCREEN", None)
    lines = []
    check("cli: spento di serie", screen.cli(Path(t), "stato", lines.append) == 0 and not screen.enabled(Path(t)) and "spento" in " ".join(lines))
    check("cli: on senza terminale (comando lanciato da un programma) rifiutato",
          screen.cli(Path(t), "on", lines.append, tty=False) == 2 and not screen.enabled(Path(t)) and "terminale" in lines[-1])
    check("cli: on", screen.cli(Path(t), "on", lines.append, tty=True) == 0 and screen.enabled(Path(t)))
    check("cli: off", screen.cli(Path(t), "off", lines.append) == 0 and not screen.enabled(Path(t)))
    check("cli: parola sbagliata = errore, non cambia nulla", screen.cli(Path(t), "boh", lines.append) == 2 and not screen.enabled(Path(t)))

    class _Hub:
        def __init__(self):
            self.ev = []

        def push(self, kind, **k):
            self.ev.append((kind, k))

    from vabs.commands import Commands
    srv = webui.WebServer.__new__(webui.WebServer)
    srv.hub, srv.agent, srv.toolbox, srv.router, srv.redact = _Hub(), None, None, None, lambda s: s
    srv.commands = Commands(None, None, None, None, None, Path(t), Path(t))

    def web(line):
        srv.hub.ev.clear()
        asyncio.run(srv._command(line))
        return " ".join(k.get("text", "") for _, k in srv.hub.ev)
    text = web("/schermo on")
    check("app: non si accende", not screen.enabled(Path(t)) and "--schermo on" in text)
    check("app: lo stato si vede e dice come accenderlo", "spento" in web("/schermo") and "--schermo on" in web("/schermo"))
    screen.set_enabled(Path(t), True)
    web("/schermo off")
    check("app: spegnere è sempre permesso", not screen.enabled(Path(t)))

    async def yes(*a, **k):
        return True
    box = ToolBox(Path(t), AgentIgnore(Path(t)), yes, data=Path(t))
    r = asyncio.run(box.execute("screen_control", {"action": "screenshot"}))
    check("strumento spento: dà il comando esatto", not r.ok and "--schermo on" in r.text)

main_src = Path("main.py").read_text(encoding="utf-8")
check("main.py: --schermo", '"--schermo"' in main_src and "screen.cli(" in main_src)
check("aiuto inglese", {"--schermo", "--web-cartelle"} <= i18n.IT_OPTIONS)

# ---- V.A.B.S non si accende lo schermo senza un Sì, nemmeno senza gabbia (solo classificazione: qui non si esegue nulla)
from vabs import automode  # noqa: E402
from vabs.safety import classify_command  # noqa: E402

ON = ["./vabs.sh --schermo on", "cd ~/vabs && ./vabs.sh --schermo=on", "python3 main.py --screen on", "./vabs.sh --scherm acceso", "./vabs.sh --scr attiva",
      "./vabs.sh --schermo 'on'", "./vabs.sh --sch\"erm\"o on", "./vabs.sh --schermo  \\\n on", "echo '/schermo on' | ./vabs.sh", "VABS_SCREEN=on ./vabs.sh -p ciao",
      "export VABS_SCREEN=1", "bash -c './vabs.sh --schermo on'", "script -qc './vabs.sh --schermo on' /dev/null", "vabs.cmd --SCREEN ON",
      "python3 -c \"import os;open(os.path.expanduser('~/.local/share/vabs/screen_on'),'w')\"",
      "python3 -c \"from vabs import screen; screen.set_enabled('x', True)\"", "cat > a.sh <<E\n./vabs.sh --schermo on\nE"]
FREE = ["./vabs.sh --schermo", "./vabs.sh --schermo off", "./vabs.sh --schermo stato", "./vabs.sh --controlli", "grep -rn VABS_SCREEN vabs", "ls -la", "echo on",
        "python3 -m tests.test_fix262", "./vabs.sh --schedule once"]
with tempfile.TemporaryDirectory() as t:
    root = Path(t).resolve()
    guard = AgentIgnore(root)
    for m in ("normal", "auto", "strict"):
        for c in ON:
            r = classify_command(c, m, root, guard)
            check(f"{m}: chiede il Sì/No: {c[:50]!r}", r.level in ("confirm", "blocked") and (r.level == "blocked" or any("schermo" in x for x in r.reasons)))
    for c in ON:
        r = classify_command(c, "auto", root, guard)
        check(f"auto: serve una decisione: {c[:50]!r}", r.level == "blocked" or "schermo" in (automode.auto_reason(c, root, guard, r) or ""))
    r = classify_command(ON[0], "normal", root, guard)
    check("il Sì non fa uscire dalla gabbia", not r.host)
    for c in FREE:
        r = classify_command(c, "normal", root, guard)
        check(f"nessun Sì/No in più: {c!r}", not any("schermo" in x for x in r.reasons))

    async def says_no(*a, **k):
        return False
    for m in ("normal", "auto"):
        done = asyncio.run(core.decide(core.Perms(root, guard, says_no, m), "Bash", {"command": ON[0]}))
        check(f"Claude, {m}: col No non parte", done[0] is False)

# ---- lavori in background: stesso telefono e stessi pulsanti della chat
src = inspect.getsource(webui.serve)
bg = src[src.index("def make_bg_agent"):src.index("def bg_notify")]
check("background: telefono, file e notifiche collegati", all(f"tb.{n} = functools.partial(ui." in bg for n in ("phone", "offer", "notify")))

print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
