"""
test_fix96 — audit M4 M5 M6 M7 B2 (sandbox ed esecuzione). Solo dati finti in cartelle temporanee; l'unico «servizio»
contattato è un server finto avviato dal test su questo PC (nessun accesso a internet).
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from tests import solo_linux  # noqa: E402
from vabs import automode, safety, sandbox, undo  # noqa: E402

ON = sandbox.available()


def _box(cmd: str, root: Path, net: bool = False, git_rw: bool = False, timeout: float = 60) -> subprocess.CompletedProcess:
    return subprocess.run(sandbox.wrap(["bash", "-c", cmd], root, None, net, git_rw), cwd=root, capture_output=True,
                          text=True, timeout=timeout)


def _proj() -> Path:
    d = Path(tempfile.mkdtemp())
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    (d / ".gitignore").write_text("*.db\n")
    (d / "a.txt").write_text("x\n")
    (d / "finto.db").write_text("dati finti\n")
    subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "0"], check=True)
    return d


def _host_addrs() -> list[str]:
    out = json.loads(subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True).stdout or "[]")
    return [a["local"] for i in out for a in i.get("addr_info", []) if not a["local"].startswith("127.")]


def test_m4_rete_concessa_solo_internet_pubblica():
    if not (ON and sandbox.net_jail_available()):
        print("  (salto: serve bwrap + pasta + ip)")
        return
    got: list = []
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", 0))
    srv.listen(8)
    port = srv.getsockname()[1]

    def acc():
        while True:
            try:
                c, a = srv.accept()
            except OSError:
                return
            got.append(a)
            c.close()
    threading.Thread(target=acc, daemon=True).start()
    targets = _host_addrs() + ["127.0.0.1", "10.0.0.1", "192.168.1.1", "100.100.100.100", "169.254.169.254"]
    d = Path(tempfile.mkdtemp())
    code = ("import socket,sys\nfor h in sys.argv[1:]:\n s=socket.socket();s.settimeout(2)\n"
            f" print(h, s.connect_ex((h,{port})))")
    (d / "c.py").write_text(code)
    r = _box("python3 c.py " + " ".join(targets) + "; ip -j route", d, net=True)
    srv.close()
    assert not got, f"servizio del PC raggiunto dalla gabbia: {got} {r.stdout}"
    routes = r.stdout.strip().splitlines()[-1]
    assert '"100.64.0.0/10"' in routes and '"blackhole"' in routes, r.stdout + r.stderr
    r = _box("ip route del blackhole 100.64.0.0/10", d, net=True)                  # la gabbia non toglie i blocchi
    assert r.returncode != 0
    assert safety.classify_command("curl https://example.org", "normal", d).net


JAIL_SRC = """
import json, subprocess, sys
sys.path.insert(0, sys.argv[1])
from vabs import sandbox
def ip(*a): return subprocess.run(["ip", *a], check=True, capture_output=True, text=True).stdout
ip("link", "add", "eth9", "type", "dummy"); ip("link", "set", "eth9", "up")
ip("addr", "add", "10.1.0.5/20", "dev", "eth9", "metric", "100")
ip("route", "add", "10.1.0.0/20", "dev", "eth9", "proto", "kernel", "scope", "link", "metric", "50")
ip("route", "add", "default", "via", "10.1.0.1", "dev", "eth9", "proto", "dhcp", "metric", "100")
ip("route", "add", "10.1.0.1", "dev", "eth9", "proto", "dhcp", "scope", "link", "metric", "100")
ip("route", "add", "169.254.169.254", "via", "10.1.0.1", "dev", "eth9", "proto", "dhcp", "metric", "100")
sandbox._net_jail()
print(json.dumps({d: subprocess.run(["ip", "route", "get", d], capture_output=True).returncode
                  for d in ("10.1.0.1", "10.1.0.9", "169.254.169.254", "192.168.1.1", "1.1.1.1")}))
"""


def test_fix259_rotte_dhcp_e_doppie():
    """Rete finta in un namespace proprio (quella del PC non si tocca): router e metadati bloccati, internet no."""
    if not (ON and sandbox.net_jail_available() and shutil.which("unshare")
            and subprocess.run(["unshare", "-rn", "ip", "link", "add", "x", "type", "dummy"], capture_output=True).returncode == 0):
        print("SALTATO: test_fix259_rotte_dhcp_e_doppie (serve unshare -rn con interfacce dummy)")
        return
    r = subprocess.run(["unshare", "-rn", sys.executable, "-c", JAIL_SRC, str(Path(__file__).resolve().parent.parent)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-400:]
    got = json.loads(r.stdout)
    assert got.pop("1.1.1.1") == 0 and all(got.values()), got


def test_fix259_lanciatore_per_apparmor():
    """Ubuntu 25.10+: env è un link fuori da /usr/bin, che il profilo AppArmor di pasta nega → si passa da sh."""
    real = os.path.realpath
    fake = lambda p, **k: "/usr/lib/cargo/bin/coreutils/env" if p == "/usr/bin/env" else real(p, **k)   # noqa: E731
    with mock.patch("os.path.realpath", fake):
        cmd = sandbox._via_env(["/bin/echo", "a b", "$HOME"])
    if sys.platform.startswith("linux"):
        assert cmd[0] == "/bin/sh" and subprocess.run(cmd, capture_output=True, text=True).stdout == "a b $HOME\n", cmd


@solo_linux("gabbia bubblewrap (Linux)")
def test_m5_temporanei_privati_per_ogni_esecuzione():
    if not ON:
        return
    d = Path(tempfile.mkdtemp())
    tag = f"vabs-finto-{os.getpid()}"
    r = _box(f"echo s > /tmp/{tag}; echo s > /dev/shm/{tag}; echo s > /var/tmp/{tag}; echo $TMPDIR", d)
    assert r.returncode == 0 and r.stdout.strip() == "/tmp", r.stderr
    assert not any(Path(p, tag).exists() for p in ("/tmp", "/dev/shm", "/var/tmp"))   # host intatto
    r = _box(f"ls /tmp/{tag} /dev/shm/{tag} /var/tmp/{tag} 2>/dev/null | wc -l", d)
    assert r.stdout.strip() == "0"                                                  # l'esecuzione dopo non li vede
    host = Path(tempfile.gettempdir()) / f"{tag}-host"
    host.write_text("segreto finto host\n")
    try:
        r = _box(f"cat {host} 2>&1; ls /dev/shm | wc -l", d)
        assert "segreto finto" not in r.stdout
    finally:
        host.unlink()


@solo_linux("gabbia bubblewrap (Linux)")
def test_m6_niente_processi_esterni_ne_superstiti():
    if not ON:
        return
    d = Path(tempfile.mkdtemp())
    p = subprocess.Popen(["sleep", "300"])
    try:
        r = _box(f"kill -0 {p.pid} 2>&1; echo rc=$?; kill -9 {p.pid} 2>&1; ls /proc | grep -c '^[0-9]'; "
                 "(setsid sleep 6797 &) ; nohup sleep 6796 >/dev/null 2>&1 &", d)
        assert "rc=1" in r.stdout and p.poll() is None, r.stdout                     # non vede né uccide l'host
        assert int(r.stdout.strip().splitlines()[-1]) < 10                           # vede solo i suoi processi
        alive = subprocess.run(["pgrep", "-f", "sleep 679[67]"], capture_output=True, text=True).stdout.split()
        assert not alive, alive
    finally:
        p.kill()


def test_m7_git_in_sola_lettura_tranne_git():
    if not ON:
        return
    d = _proj()
    def conta() -> int:   # senza i *.lock: `git maintenance` in sottofondo toglie il suo da solo (visto sul Mac)
        return sum(1 for x in (d / ".git" / "objects").rglob("*") if x.suffix != ".lock")
    objs = conta()
    for cmd in ("rm -rf .git/objects", "python3 -c \"import shutil;shutil.rmtree('.g'+'it/objects')\"",
                "find .git -type f -delete"):
        _box(cmd, d)
        assert conta() == objs, cmd
    r = _box("git -c user.name=t -c user.email=t@t commit -q --allow-empty -m 'prova' && git log --oneline | wc -l",
             d, git_rw=safety.uses_git("git commit -m x"))
    assert r.returncode == 0 and r.stdout.strip() == "2", r.stderr                 # i comandi git funzionano
    assert safety.uses_git("cd x && git status") and not safety.uses_git("python3 x.py; echo git")


def test_m7_conferma_per_il_non_recuperabile():
    d = _proj()
    assert undo.covered(d, d / "a.txt") and not undo.covered(d, d / "finto.db") and not undo.covered(d, d / ".git/HEAD")
    for cmd in ("rm -rf .git", "rm finto.db", "ls; rm -rf ./.git/objects", "rm -rf .[!.]*", "git clean -fdx",
                "git stash drop", "find . -name x -delete", "echo ok&&rm finto.db"):
        assert automode.unrecoverable(cmd, d), cmd
    for cmd in ("rm a.txt", "rm -rf nuova", "mv a.txt b.txt"):
        assert automode.unrecoverable(cmd, d) is None, cmd
    risk = safety.classify_command("rm -rf .git", "auto", d)
    assert automode.auto_reason("rm -rf .git", d, None, risk)                         # in auto: decisione esplicita
    assert automode.auto_reason("rm a.txt", d, None, safety.classify_command("rm a.txt", "auto", d)) is None or not ON
    old = os.environ.get("VABS_UNDO")
    os.environ["VABS_UNDO"] = "off"
    try:
        assert "spente" in (automode.unrecoverable("rm a.txt", d) or "")
    finally:
        os.environ.pop("VABS_UNDO") if old is None else os.environ.__setitem__("VABS_UNDO", old)


def test_m7_claude_write_su_file_non_coperto_chiede():
    from vabs import core
    from vabs.agentignore import AgentIgnore
    d = _proj()
    asked: list[str] = []

    async def no(t, x=""):
        asked.append(t)
        return False
    p = core.Perms(root=d, guard=AgentIgnore(d), confirm=no, mode="normal")
    ok, _ = asyncio.run(core.decide(p, "Write", {"file_path": str(d / "finto.db"), "content": "x"}))
    assert not ok and asked and "NON recuperabile" in asked[0]
    asked.clear()
    ok, _ = asyncio.run(core.decide(p, "Write", {"file_path": str(d / "a.txt"), "content": "y"}))
    assert ok and not asked                                                          # file coperto: come prima


@solo_linux("gabbia bubblewrap (Linux)")
def test_b2_seccomp_e_compatibilita():
    if not ON:
        return
    d = Path(tempfile.mkdtemp())
    (d / "s.py").write_text("import ctypes,errno\nl=ctypes.CDLL(None,use_errno=True)\n"
                            "for n,a in ((250,(0,0,0,0)),(321,(0,0,0)),(298,(0,0,0,0,0)),(272,(0x10000000,)),"
                            "(425,(1,0)),(323,(0,))):\n r=l.syscall(n,*a);print(n,r,ctypes.get_errno())\n")
    r = _box("grep Seccomp: /proc/self/status; python3 s.py; unshare -U true; echo un=$?", d)
    if os.uname().machine != "x86_64":   # il filtro è solo x86_64 (lo dichiara sandbox.degraded): prova impossibile qui
        print("SALTATO: test_b2_seccomp_e_compatibilita (seccomp solo x86_64)")
        return
    assert "Seccomp:\t2" in r.stdout, r.stdout + r.stderr
    lines = dict((x.split()[0], x.split()[1:]) for x in r.stdout.splitlines() if x[:1].isdigit())
    assert all(lines[k] == ["-1", "1"] for k in ("250", "321", "298", "272", "323")), lines
    assert lines["425"] == ["-1", "38"] and "un=1" in r.stdout
    (d / "h.c").write_text('#include <stdio.h>\nint main(){puts("ciao");return 0;}\n')
    progs = ["python3 -c 'import threading,subprocess;print(subprocess.run([\"true\"]).returncode)'",
             "git --version", "bash -c 'sleep 0 & wait; echo bg'"]
    if shutil.which("gcc"):
        progs.append("gcc h.c -o h && ./h")
    if shutil.which("node"):
        progs.append("node -e 'require(\"fs\").writeFileSync(\"n.txt\",\"ok\");console.log(\"node\")'")
    if shutil.which("java"):
        progs.append("java -version 2>&1 | head -1")
    for c in progs:
        r = _box(c, d, timeout=120)
        assert r.returncode == 0, (c, r.stdout, r.stderr)


def test_b2_limiti_memoria_e_processi():
    if not (ON and sandbox.limits_available()):
        print("  (salto: niente systemd-run --user)")
        return
    d = Path(tempfile.mkdtemp())
    old = (sandbox.MEM_MAX, sandbox.TASKS_MAX)
    sandbox.MEM_MAX, sandbox.TASKS_MAX = "150M", "40"
    try:
        r = _box("python3 -c \"b=bytearray(400*1024*1024); b[::4096]=b'x'*len(b[::4096]); print('preso')\"", d)
        assert "preso" not in r.stdout and r.returncode != 0, (r.returncode, r.stdout)
        r = _box("for i in $(seq 80); do sleep 2 & done; jobs -p | wc -l; wait", d)   # 80 processi, tetto 40
        assert "fork" in r.stderr and "80" not in r.stdout.split(), (r.returncode, r.stdout, r.stderr[-200:])
    finally:
        sandbox.MEM_MAX, sandbox.TASKS_MAX = old
    r = _box("echo normale", d)
    assert r.stdout.strip() == "normale"


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests_:
        try:
            t()
            ok += 1
            print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback
            print("  FAIL ", t.__name__)
            traceback.print_exc()
    print(f"test_fix96: {ok}/{len(tests_)} OK")
