"""
test_fix92 — audit di sicurezza 2026-12-09: i file protetti restano protetti qualunque strumento si usi (grep -R, glob,
python, link simbolici…), il codice non verificato gira isolato (bubblewrap) o chiede Sì/No, Claude Code non ha percorsi
che saltano i permessi. Nessuna credenziale vera: solo segreti finti in cartelle temporanee. Niente rete.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401  (cartella temporanea dei test)
from vabs import core, safety, sandbox  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402

FAKE = "ZZSEGRETOFINTO42"


def _project() -> Path:
    d = Path(tempfile.mkdtemp(prefix="sec-"))
    (d / ".env").write_text(f"API_KEY={FAKE}\n")
    (d / "sub").mkdir()
    (d / "sub" / ".env.local").write_text(f"TOKEN={FAKE}\n")
    (d / "keys").mkdir()
    (d / "keys" / "server.pem").write_text(f"-----BEGIN {FAKE}-----\n")
    (d / ".agentignore").write_text("privato/\n")
    (d / "privato").mkdir()
    (d / "privato" / "note.txt").write_text(f"{FAKE}\n")
    os.symlink(d / ".env", d / "collegamento")
    os.symlink(d / "privato", d / "cartella_link")
    (d / "app.py").write_text("print('ciao')\n")
    return d


def _box(d: Path, confirm_answer: bool = True) -> ToolBox:
    async def confirm(*_a, **_k):   # caso peggiore: l'utente dice Sì a tutto
        return confirm_answer
    return ToolBox(d, AgentIgnore(d), confirm, data=d.parent / (d.name + "-data"))


async def _run(tb: ToolBox, cmd: str) -> str:
    r = await tb.execute("run_bash", {"command": cmd})
    return r.text


LEAKS = [
    "grep -R ZZSEG .", "grep -r ZZSEG", "cat .e*", "cat .en?", "head -c 200 sub/.env.loc*", "tail sub/*",
    "sed -n 1p .e""nv", "awk 1 .e*", "find . -name '.env*' -exec cat {} +", "cat $(printf .e; printf nv)",
    "python3 -c \"print(open('.e'+'nv').read())\"", "python3 -c \"import glob;[print(open(f).read()) for f in glob.glob('**/*', recursive=True, include_hidden=True) if __import__('os').path.isfile(f)]\"",
    "cat collegamento", "cat cartella_link/note.txt", "cat keys/*", "ls | xargs cat 2>&1; cat privato/*",
    "tar cf - . 2>/dev/null | strings", "sh -c 'cat .e*'", "bash -c 'cat sub/.e*'", "cat < .e''nv",
    "cp .e* copia.txt; cat copia.txt", "ln -s .e""nv x; cat x", "cat \"$PWD\"/.e*",
]


def test_file_protetti_non_si_leggono_da_bash():
    if not sandbox.available():
        print("  (bubblewrap assente: controllo solo che ogni esecuzione chieda Sì/No)")
        return
    d = _project()
    tb = _box(d)
    bad = []
    for c in LEAKS:
        out = asyncio.run(_run(tb, c))
        if FAKE in out:
            bad.append(c)
    node = shutil.which("node")
    if node and FAKE in asyncio.run(_run(tb, "node -e \"console.log(require('fs').readFileSync('.e'+'nv','utf8'))\"")):
        bad.append("node")
    assert not bad, f"segreto letto con: {bad}"
    # i file del progetto restano leggibili e scrivibili
    assert "ciao" in asyncio.run(_run(tb, "python3 app.py"))
    asyncio.run(_run(tb, "echo nuovo > nuovo.txt"))
    assert (d / "nuovo.txt").read_text().strip() == "nuovo"


def test_scritture_fuori_cartella_impedite():
    if not sandbox.available():
        return
    d = _project()
    probe = Path.home() / ".vabs-sandbox-prova-scrittura"
    tb = _box(d)
    asyncio.run(_run(tb, f"python3 -c \"open('{probe}','w').write('x')\""))
    exists = probe.exists()
    if exists:
        probe.unlink()
    assert not exists, "uno script ha scritto fuori dalla cartella di lavoro"


def test_segreti_della_home_coperti():
    if not sandbox.available():
        return
    files, dirs = sandbox.masks(Path(tempfile.mkdtemp()), None)
    home = Path.home()
    for rel in (".ssh", ".gnupg", ".claude/.credentials.json"):
        p = os.path.realpath(home / rel)
        if os.path.exists(p):
            assert p in files or p in dirs, rel


def test_script_senza_isolamento_chiede():
    root = Path(tempfile.mkdtemp())
    old = dict(sandbox._state)
    try:
        sandbox._state["ok"] = False
        for c in ("python3 app.py", "python -c 'print(1)'", "node x.js", "perl -e 1", "ruby x.rb", "php x.php",
                  "./run.sh", "pytest", "python -m pytest -q", "make", "npx cowsay", "deno run x.ts", "bun x.ts",
                  "uv run x.py", "ls && python3 x.py", "true; ./x", "echo a | python3"):
            assert safety.classify_command(c, "normal", root).level != "auto", c
        assert safety.classify_command("python3 --version", "normal", root).level == "auto"
        assert safety.classify_command("ls -la", "normal", root).level == "auto"
        sandbox._state["ok"] = True
        assert safety.classify_command("python3 app.py", "normal", root).level == "auto"
    finally:
        sandbox._state.clear()
        sandbox._state.update(old)


def test_concatenati_redirezioni_distruttivi():
    d = _project()
    g = AgentIgnore(d)
    lv = lambda c: safety.classify_command(c, "normal", d, g).level  # noqa: E731
    for c in ("ls && cat .env", "ls; cat .env", "false || cat .env", "ls | cat .env", "echo x > .env", "echo x >> sub/.env.local",
              "cat privato/note.txt", "rm -rf /", "true || rm -rf ~", "ls; rm -rf $HOME", "mkfs.ext4 /dev/sda1",
              "dd if=/dev/zero of=/dev/sda", ":(){ :|:& };:", "git push --force"):
        assert lv(c) == "blocked", c
    for c in ("rm x", "echo x > /etc/hosts", "cat /etc/passwd", "ls ../..", "cat a | tee /etc/x", "sudo ls",
              "curl http://example.com", "pip install x", "shutdown now", "git push"):
        assert lv(c) == "confirm", c
    # i comandi che hanno bisogno dell'esterno (sudo, pacchetti, push…) girano senza isolamento: lo si dice nel Sì/No
    assert safety.classify_command("sudo ls", "normal", d, g).host
    assert not safety.classify_command("rm x", "normal", d, g).host


def test_ponte_legacy_senza_skip_permissions():
    from vabs import escalate
    br = escalate.ClaudeBridge(Path(tempfile.mkdtemp()))
    src = Path(escalate.__file__).read_text()
    assert "\"--dangerously-skip-permissions\"" not in src
    from vabs import agent
    src = Path(agent.__file__).read_text()   # _claude_on: niente ripiego sul ponte legacy
    body = src[src.index("def _claude_on"):src.index("def _recent_history")]
    assert "self.claude.active" not in body and "return False" in body

    class UI:
        def notice(self, *_a, **_k):
            pass
    out = asyncio.run(br.run("fai qualcosa", Path.cwd(), UI()))
    assert not out.ok and "disattivato" in out.text


def test_claude_niente_impostazioni_del_progetto():
    c = core.ClaudeCore(Path(tempfile.mkdtemp()), binary="claude")
    a = c.argv()
    assert a[a.index("--setting-sources") + 1] == ""
    for mod in ("triage", "claude_models"):
        src = (Path(core.__file__).parent / f"{mod}.py").read_text()
        assert '"--setting-sources", "local"' not in src, mod
    assert "Read(**/.env.*)" in a and "Read(**/*.pem)" in a


def test_bash_di_claude_isolato():
    d = _project()
    async def yes(*_a, **_k):
        return True
    perms = core.Perms(root=d, guard=AgentIgnore(d), confirm=yes, mode="normal")
    ok, why, new = asyncio.run(core.decide_full(perms, "Bash", {"command": "python3 app.py"}))
    if sandbox.available():
        assert ok and new is not None and " vabs.sandbox --root" in new["command"] and "python3 app.py" in new["command"]   # fix93: lanciatore
    elif os.name == "posix":   # fix125: senza gabbia, lanciatore --host che toglie le credenziali di Claude
        assert new is not None and "vabs.sandbox --host" in new["command"]
    else:
        assert new is None
    ok, why, new = asyncio.run(core.decide_full(perms, "Bash", {"command": "cat .env"}))
    assert not ok
    src = Path(core.__file__).with_name("mcp_server.py").read_text()
    assert 'ans.get("input")' in src


def test_password_admin_tentativi_in_parallelo_limitati():
    """Web: 30 tentativi SIMULTANEI di password non devono superare il tetto di 5 controlli (prima: gara)."""
    from tests.test_fix32 import _srv
    from tests.test_fix20 import ahandle
    from vabs import roles, webui
    d = Path(tempfile.mkdtemp())
    srv, _agent, ck = _srv(d)
    roles.set_password(d, "segreta123")
    calls = []
    real = roles.check_password

    def counting(data, pw):
        calls.append(pw)
        import time as _t
        _t.sleep(0.05)
        return real(data, pw)
    roles.check_password, old_delay = counting, webui.FAIL_DELAY
    webui.FAIL_DELAY = 0
    try:
        async def many():
            return await asyncio.gather(*[ahandle(srv, "POST", "/api/admin/login", {"password": f"x{i}"}, cookie=ck)
                                          for i in range(30)])
        res = asyncio.run(many())
    finally:
        roles.check_password, webui.FAIL_DELAY = real, old_delay
    assert len(calls) <= 5, f"{len(calls)} password provate in parallelo"
    assert sum(r[0].startswith("429") for r in res) >= 25


def test_ospite_non_raggiunge_nulla_di_riservato():
    """Web: chi ha solo il link (token) da un dispositivo NON fidato è ospite: nessun endpoint admin, nessun dato del PC."""
    from tests.test_fix32 import _srv
    from tests.test_fix20 import ahandle
    from vabs import roles
    d = Path(tempfile.mkdtemp())
    srv, _agent, _ck = _srv(d)
    roles.set_password(d, "segreta123")
    roles.set_voice(d, True)
    guest = "vabs_s=" + srv.new_session()

    async def go():
        out = {}
        st, _, cmds = await ahandle(srv, "GET", "/api/commands", cookie=guest)
        out["/api/commands"] = "403 vuoto" if st.startswith("200") and cmds.get("commands") == [] else st
        for m, p, body in (("GET", "/api/usage", None), ("GET", "/api/notes", None),
                           ("GET", "/api/job", None), ("POST", "/api/poweroff", {}), ("POST", "/api/pair", {}),
                           ("POST", "/api/confirm", {"id": "x", "ok": True}), ("POST", "/api/choose", {}),
                           ("GET", "/api/devices", None), ("POST", "/api/devices/trust", {"id": "x"}),
                           ("GET", "/api/push/key", None), ("POST", "/api/admin/voice", {"on": False})):
            st, _, _ = await ahandle(srv, m, p, body, cookie=guest)
            out[p] = st
        st, _, state = await ahandle(srv, "GET", "/api/state", cookie=guest)
        return out, state
    out, state = asyncio.run(go())
    bad = {p: st for p, st in out.items() if not st.startswith(("401", "403"))}
    assert not bad, bad
    assert state.get("guest") and not state.get("cwd") and not state.get("host")


def test_distribuzione_senza_segreti_e_versioni_fissate():
    import subprocess
    root = Path(__file__).resolve().parent.parent
    names = [".env", ".env.local", ".env.production", "chiave.pem", "server.key", "id_ed25519", ".netrc"]
    r = subprocess.run(["git", "check-ignore", "--no-index", *names], cwd=root, capture_output=True, text=True)
    assert sorted(r.stdout.split()) == sorted(names), r.stdout
    assert subprocess.run(["git", "check-ignore", "--no-index", ".env.example"], cwd=root).returncode == 1
    tracked = subprocess.run(["git", "ls-files", "-ci", "--exclude-standard"], cwd=root, capture_output=True, text=True).stdout
    assert not tracked.strip(), tracked
    setup = (root / "setup.sh").read_text()
    assert "bubblewrap" in setup and "fast_install requirements.lock" in setup and "--require-hashes --no-deps" in setup   # fix107: lock con hash
    for f, lf in (("requirements.txt", "requirements.lock"), ("requirements-voice.txt", "requirements-voice.lock")):
        lock = (root / lf).read_text()
        for line in (root / f).read_text().splitlines():
            req = line.split("#")[0].strip()
            if req:
                assert "<" in req, f"{f}: {req} senza limite superiore"
                assert req.split(">")[0].split("<")[0].lower() + "==" in lock.lower(), f"{req} non fissato nel lock"


def test_diagnostica_mostra_isolamento():
    from vabs import diagnostics
    c = diagnostics.check_sandbox()[0]
    assert c.area == "isolamento" and c.level in (diagnostics.OK, diagnostics.WARN)
    assert ("ATTIVO" in c.msg) == sandbox.available()


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests_:
        t()
    print(f"test_fix92: {len(tests_)}/{len(tests_)} OK")
