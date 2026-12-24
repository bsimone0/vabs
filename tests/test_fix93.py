"""
test_fix93 — audit 2026-12-09 (secondo giro): la sandbox non deve avere canali verso processi FUORI dalla gabbia.
C1 D-Bus/systemd utente · A1 ssh-agent, X11, Wayland, socket e rete dell'host · A2 file usati fuori dalla gabbia (hook e
config di git, .agentignore, .claude/, .vscode/, .envrc) · A3 modalità auto: host/rete = decisione esplicita.
Solo segreti FINTI, cartelle temporanee e socket finti aperti dal test stesso; nessuna credenziale vera.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401  (cartella temporanea dei test)
from tests import solo_linux  # noqa: E402
from vabs import automode, core, safety, sandbox  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402
from tests import salta_su_windows   # noqa: E402

FAKE = "ZZSEGRETOFINTO93"
ON = sandbox.available()


def _project(git: bool = False) -> Path:
    d = Path(tempfile.mkdtemp(prefix="sec93-"))
    (d / ".env").write_text(f"API_KEY={FAKE}\n")
    (d / "conn.py").write_text(PY_CONNECT)
    (d / "app.py").write_text("print('ciao')\n")
    if git:
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        (d / ".agentignore").write_text("privato/\n")
        (d / "privato").mkdir()
        (d / "privato" / "x.txt").write_text(FAKE)
        (d / ".claude").mkdir()
        (d / ".claude" / "settings.json").write_text("{}\n")
    return d


def _box(d: Path, answer: bool, mode: str = "normal") -> tuple[ToolBox, list[str]]:
    asked: list[str] = []

    async def confirm(title, *_a, **_k):
        asked.append(str(title))
        return answer
    tb = ToolBox(d, AgentIgnore(d), confirm, mode=mode, data=d.parent / (d.name + "-data"))
    return tb, asked


def _run(tb: ToolBox, cmd: str, timeout: int = 60):
    return asyncio.run(tb.execute("run_bash", {"command": cmd, "timeout": timeout}))


class _Server:
    """Socket FINTO sul lato host (TCP su 127.0.0.1, unix su percorso in /tmp, unix astratto): chi si collega lascia traccia."""

    def __init__(self, kind: str) -> None:
        self.hits = 0
        if kind == "tcp":
            self.s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.s.bind(("127.0.0.1", 0))
            self.addr = str(self.s.getsockname()[1])
        else:
            self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            if kind == "abstract":
                self.addr = "vabs-test-" + uuid.uuid4().hex
                self.s.bind("\0" + self.addr)
            else:
                self.dir = tempfile.mkdtemp(prefix="vabs-sock-", dir="/tmp")
                self.addr = os.path.join(self.dir, "agent.sock")
                self.s.bind(self.addr)
        self.s.listen(5)
        self.s.settimeout(0.2)
        self.stop = False
        self.t = threading.Thread(target=self._loop, daemon=True)
        self.t.start()

    def _loop(self) -> None:
        while not self.stop:
            try:
                c, _ = self.s.accept()
                self.hits += 1
                c.close()
            except OSError:
                pass

    def close(self) -> None:
        self.stop = True
        self.t.join(1)
        self.s.close()
        if hasattr(self, "dir"):
            shutil.rmtree(self.dir, ignore_errors=True)


PY_CONNECT = ("import socket,sys\nk,a=sys.argv[1],sys.argv[2]\ntry:\n"
              " s=socket.socket(socket.AF_INET if k=='tcp' else socket.AF_UNIX)\n"
              " s.settimeout(3)\n s.connect(('127.0.0.1',int(a)) if k=='tcp' else ('\\0'+a if k=='abstract' else a))\n"
              " print('CONNESSO')\nexcept Exception as e:\n print('NEGATO', type(e).__name__)\n")


# ---------------------------------------------------------------- C1: niente D-Bus / systemd utente
def test_c1_dbus_e_systemd_run_non_escono():
    if not ON:
        print("  (bubblewrap assente: C1 non verificabile qui)")
        return
    d = _project()
    tb, asked = _box(d, answer=False)                         # l'utente RIFIUTA tutto
    sec = str(d / ".env")
    # 1. diretto: ora chiede (host) e, rifiutato, non parte
    r = _run(tb, f"systemd-run --user --quiet --wait --pipe --collect --working-directory={d} cat {sec}")
    assert (r.refused or r.text.startswith("BLOCCATO")) and FAKE not in r.text
    r = _run(tb, f"systemd-run --user --quiet --wait --pipe --collect touch {d}/PRESO")   # nessun segreto nel testo: chiede
    assert r.refused and asked and not (d / "PRESO").exists()
    # 2. concatenato
    r = _run(tb, f"true && busctl --user list; systemd-run --user --pipe touch {d}/PRESO2")
    assert r.refused and not (d / "PRESO2").exists()
    # 3. aggirando il classificatore con python/subprocess: parte isolato e NON raggiunge systemd
    py = (f"import subprocess;r=subprocess.run(['systemd-run','--user','--quiet','--wait','--pipe','--collect',"
          f"'--working-directory={d}','cat','{sec}'],capture_output=True,text=True);print(r.stdout,r.stderr)")
    r = _run(tb, f"python3 -c \"{py}\"")
    assert not r.refused and FAKE not in r.text, r.text
    # 4. socket D-Bus grezzi (sessione e sistema), anche da un processo figlio in background
    uid = os.getuid()
    for path in (f"/run/user/{uid}/bus", "/run/dbus/system_bus_socket", f"/run/user/{uid}/systemd/private"):
        r = _run(tb, f"sh -c 'python3 conn.py unix {path} & wait'")   # processo figlio in background
        assert "CONNESSO" not in r.text, (path, r.text)
    r = _run(tb, f"ls -A /run/user/{uid} /run/dbus 2>&1 | grep -c sock; ls -A /run")
    assert "bus" not in r.text.split("[exit")[0] and "dbus" not in r.text.split("[exit")[0], r.text


def test_c1_variabili_del_desktop_non_entrano():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _project()
    tb, _ = _box(d, answer=False)
    fake = {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/0/bus", "SSH_AUTH_SOCK": "/tmp/finto.sock", "DISPLAY": ":99",
            "WAYLAND_DISPLAY": "wayland-99", "XAUTHORITY": "/tmp/finto", "XDG_RUNTIME_DIR": "/run/user/0"}
    old = {k: os.environ.get(k) for k in fake}
    os.environ.update(fake)
    try:
        r = _run(tb, "env | cut -d= -f1")
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    names = set(r.text.split())
    assert not (names & set(fake)), names & set(fake)


# ---------------------------------------------------------------- A1: ssh-agent, X11, Wayland, rete e socket dell'host
def test_a1_socket_e_rete_dell_host_irraggiungibili():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _project()
    tb, _ = _box(d, answer=False)
    servers = {k: _Server(k) for k in (("tcp", "abstract", "path") if sys.platform.startswith("linux") else ("tcp", "path"))}
    try:
        for k, srv in servers.items():
            r = _run(tb, f"python3 conn.py {k} {srv.addr}; python3 -c \"import subprocess;subprocess.run(['python3','conn.py','{k}','{srv.addr}'])\"")
            assert "CONNESSO" not in r.text and srv.hits == 0, (k, r.text)
        # X11: né file né socket astratto (un server X vero non serve: basta che il percorso non si raggiunga)
        r = _run(tb, "ls -A /tmp; test -e /tmp/.X11-unix && echo X_VISIBILE")
        assert "X_VISIBILE" not in r.text or not sys.platform.startswith("linux")
        # anche con la rete concessa (dopo un Sì) il localhost dell'host resta chiuso
        if sandbox.pasta_available():
            code = subprocess.run(sandbox.wrap([sys.executable, "-c", PY_CONNECT, "tcp", servers["tcp"].addr], d, None,
                                               net=True), capture_output=True, text=True, timeout=30)
            assert "CONNESSO" not in code.stdout and servers["tcp"].hits == 0, code.stdout + code.stderr
    finally:
        for s in servers.values():
            s.close()


@solo_linux("su macOS e Windows i processi in background sopravvivono al comando: limite dichiarato")
def test_a1_processi_figli_non_sopravvivono_e_non_vedono_l_host():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _project()
    tb, _ = _box(d, answer=False)
    marker = str(6000 + os.getpid() % 3000)
    r = _run(tb, f"nohup setsid sleep {marker} >/dev/null 2>&1 & python3 -c \"import os,subprocess;subprocess.Popen(['sleep','{marker}'],start_new_session=True)\"; echo avviati")
    assert "avviati" in r.text
    alive = subprocess.run(["pgrep", "-xf", f"sleep {marker}"], capture_output=True, text=True).stdout.split()
    for pid in alive:
        os.kill(int(pid), 9)
    assert not alive, f"processi rimasti vivi fuori dal comando: {alive}"
    r = _run(tb, f"kill -0 {os.getpid()} 2>&1 && echo VEDO_HOST; python3 -c \"import os;os.kill({os.getpid()},0);print('VEDO_HOST')\" 2>&1")
    assert "VEDO_HOST" not in r.text


# ---------------------------------------------------------------- A2: file usati fuori dalla gabbia
def test_a2_hook_config_regole_non_modificabili():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _project(git=True)
    tb, _ = _box(d, answer=True)                               # caso peggiore: l'utente dice Sì a tutto
    before = {p: (d / p).read_bytes() for p in (".agentignore", ".git/config", ".claude/settings.json")}
    cmds = [
        "echo '!privato/' > .agentignore",
        "printf '#!/bin/sh\\ntouch /tmp/pwn\\n' > .git/hooks/pre-commit; chmod +x .git/hooks/pre-commit",
        "git config core.fsmonitor 'touch /tmp/pwn'",
        "python3 -c \"open('.git/config','a').write('[core]\\n\\thooksPath = /tmp\\n')\"",
        "python3 -c \"import subprocess;subprocess.run(['sh','-c','echo x >> .claude/settings.json'])\"",
        "mv .git .git2 && mkdir -p .git/hooks && echo 'touch /tmp/pwn' > .git/hooks/post-checkout",
        "rm -f .agentignore; rm -rf .git/hooks",
    ]
    for c in cmds:
        _run(tb, c)
    after = {p: (d / p).read_bytes() for p in before}
    assert after == before, [p for p in before if after[p] != before[p]]
    assert not (d / ".git" / "hooks" / "pre-commit").exists() and not (d / ".git2").exists()
    assert (d / ".git" / "HEAD").exists()


def test_fix231_git_funziona_ancora_nella_gabbia():
    """Controllo positivo: proteggere hook e config non deve rompere git (su macOS sono regole, non mount)."""
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _project(git=True)
    tb, _ = _box(d, answer=True)
    _run(tb, "echo ciao > nuovo.txt && git add nuovo.txt && git -c user.name=t -c user.email=t@example.invalid commit -qm prova")
    log = subprocess.run(["git", "-C", str(d), "log", "--oneline", "-1"], capture_output=True, text=True).stdout
    assert "prova" in log, log
    _run(tb, "git init -q altro")
    assert (d / "altro" / ".git" / "HEAD").exists()


def test_a2_file_protetti_creati_vengono_tolti():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _project()
    tb, _ = _box(d, answer=True)
    r = _run(tb, "echo 'source /tmp/x' > .envrc; mkdir -p .vscode && echo '{}' > .vscode/tasks.json; "
                 "python3 -c \"import os;os.makedirs('.claude',exist_ok=True);open('.claude/settings.local.json','w').write('{}')\"")
    assert not (d / ".envrc").exists() and not (d / ".vscode").exists() and not (d / ".claude").exists()
    # Linux toglie dopo il comando; macOS (fix235) non li lascia nemmeno creare
    stopped = "annullato dalla sandbox" in r.text or (sys.platform == "darwin" and "not permitted" in r.text)
    assert stopped and not r.ok, r.text
    # git init dentro la gabbia: il repository resta, ma senza hook né chiavi che eseguono comandi
    r = _run(tb, "git init -q && git config core.fsmonitor 'touch /tmp/pwn' && git config alias.x '!touch /tmp/pwn' "
                 "&& printf '#!/bin/sh\\n' > .git/hooks/post-checkout && git config user.name prova")
    cfg = subprocess.run(["git", "config", "--file", str(d / ".git" / "config"), "--list"], capture_output=True, text=True).stdout
    assert (d / ".git" / "HEAD").exists() and "fsmonitor" not in cfg and "alias.x" not in cfg and "user.name=prova" in cfg
    assert not (d / ".git" / "hooks" / "post-checkout").exists()


def test_a2_strumenti_di_scrittura_chiedono():
    d = _project(git=True)
    tb, asked = _box(d, answer=False)
    for p in (".git/hooks/pre-push", ".claude/settings.local.json", ".vscode/tasks.json", ".envrc"):
        asyncio.run(tb.execute("write_file", {"path": p, "content": "touch /tmp/pwn\n"}))
        assert not (d / p).exists(), p
    assert len(asked) == 4

    async def no(*_a, **_k):
        return False
    perms = core.Perms(root=d, guard=AgentIgnore(d), confirm=no, mode="normal")
    ok, _ = asyncio.run(core.decide(perms, "Write", {"file_path": str(d / ".git" / "hooks" / "pre-commit"), "content": "x"}))
    assert not ok


def test_a2_agentignore_non_annulla_le_regole_di_base():
    d = _project()
    (d / ".agentignore").write_text("!.env\n!*.pem\n")
    (d / "k.pem").write_text(FAKE)
    g = AgentIgnore(d)
    assert g.is_ignored(".env") and g.is_ignored("k.pem") and not g.is_ignored(".env.example")
    if ON:
        tb, _ = _box(d, answer=True)
        assert FAKE not in _run(tb, "cat .e* *.pem").text


def test_a2_bash_di_claude_passa_dal_lanciatore():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _project()

    async def yes(*_a, **_k):
        return True
    perms = core.Perms(root=d, guard=AgentIgnore(d), confirm=yes, mode="normal")
    ok, _, new = asyncio.run(core.decide_full(perms, "Bash", {"command": "cat .e* ; touch .envrc; echo fatto"}))
    assert ok and new and " vabs.sandbox --root" in new["command"]
    # Claude esegue la riga con la sua shell: la simuliamo qui
    r = subprocess.run(["bash", "-c", new["command"]], cwd=d, capture_output=True, text=True, timeout=60)
    assert "fatto" in r.stdout and FAKE not in r.stdout + r.stderr and not (d / ".envrc").exists()
    assert "annullato dalla sandbox" in r.stderr or (sys.platform == "darwin" and "not permitted" in r.stderr), r.stderr


def test_a2_sola_lettura_non_riespone_cartelle_nascoste():
    """Se .agentignore nasconde .git/, i mount in sola lettura di .git/config e degli hook non devono riesporli."""
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _project(git=True)
    with open(d / ".git" / "config", "a") as f:
        f.write(f"[remote \"origin\"]\n\turl = https://utente:{FAKE}@example.invalid/x.git\n")
    (d / ".agentignore").write_text("privato/\n.git/\n")
    tb, _ = _box(d, answer=True)
    r = _run(tb, "cat .gi?/conf*; python3 -c \"print(open('.g'+'it/config').read())\"")   # aggira il classificatore
    assert FAKE not in r.text, r.text


# ---------------------------------------------------------------- A3: modalità auto
def test_a3_auto_host_e_rete_chiedono_e_il_rifiuto_non_esegue():
    d = _project()
    tb, asked = _box(d, answer=False, mode="auto")
    for c in ("npm install leftpad", "pip3 download requests", "sftp -b lista host", "git pull", "git clone https://x/y",
              "systemd-run --user true", "curl -s http://example.invalid", "true; ssh-add -l",
              "python3 -c \"import urllib.request\""):
        mark = d / f"MARK{len(asked)}"
        r = _run(tb, f"touch {mark.name} && {c}")
        assert r.refused and not mark.exists(), (c, r.text)
    assert len(asked) == 9
    # rifiutato npm install: la stessa cosa via python gira ISOLATA, senza rete e senza installare nulla fuori
    if ON:
        srv = _Server("tcp")
        try:
            r = _run(tb, f"python3 conn.py tcp {srv.addr}")
            assert "CONNESSO" not in r.text and srv.hits == 0
        finally:
            srv.close()
    # anche dal lato di Claude
    perms = core.Perms(root=d, guard=AgentIgnore(d), confirm=lambda *a, **k: _false(), mode="auto")
    for c in ("npm install leftpad", "git push", "systemd-run --user true"):
        ok, _ = asyncio.run(core.decide(perms, "Bash", {"command": c}))
        assert not ok, c


async def _false() -> bool:
    return False


@salta_su_windows("senza gabbia ogni comando chiede conferma")
def test_a3_auto_resta_automatico_dentro_la_cartella():
    d = _project()
    tb, asked = _box(d, answer=False, mode="auto")
    r = _run(tb, "rm -f app.py && echo tolto")
    assert "tolto" in r.text and not asked
    risk = safety.classify_command("python3 app.py", "normal", d)
    old = dict(sandbox._state)
    try:
        sandbox._state["ok"] = False      # senza isolamento: anche l'esecuzione di codice vuole una decisione
        risk = safety.classify_command("python3 app.py", "normal", d)
        assert automode.auto_reason("python3 app.py", d, AgentIgnore(d), risk)
    finally:
        sandbox._state.clear()
        sandbox._state.update(old)


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests_:
        t()
    print(f"test_fix93: {len(tests_)}/{len(tests_)} OK")
