"""
fix135: macOS (sandbox-exec) e Windows (integrità bassa), SIMULATI su Linux: nessun Mac/Windows vero disponibile.
Si verifica soprattutto che un backend NON si accenda se la sua prova vera fallisce (niente sicurezza finta).
Esecuzione:   python -m tests.test_fix135
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import sandbox_os  # noqa: E402
from tests import salta_su_windows   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


@salta_su_windows("percorsi POSIX del profilo macOS")
def test_fix231_profilo_mac_protegge_le_regole():
    """CI macOS: `rm -f .agentignore` riusciva nella gabbia; su Linux quei file sono in sola lettura."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve() / "prog"
        (root / ".git" / "hooks").mkdir(parents=True)
        (root / ".git" / "config").write_text("")
        (root / ".claude").mkdir()
        (root / ".agentignore").write_text("")
        for git_rw in (False, True):
            p = sandbox_os.mac_profile(root, "/Users/u", git_rw=git_rw)
            for name in (".agentignore", ".git/config", ".git/hooks", ".claude"):
                line = f"(deny file-write* (subpath {sandbox_os._q(str(root / name))}))"
                assert line in p, (git_rw, name)
                assert p.index(line) > p.index(f"(allow file-write* (subpath {sandbox_os._q(str(root))}))")
            assert ".envrc" in p   # fix235: anche se non esiste (un processo in sottofondo lo creerebbe dopo la pulizia)
            assert ".git/modules" not in p   # dentro .git solo gli esistenti: git init deve riuscire
        assert f"(deny file-write* (literal {sandbox_os._q(str(root / '.git'))}))" in p   # git_rw: .git non si sposta


def test_fix231_ollama_riconosciuto_senza_proc():
    from unittest import mock

    from vabs import local_models as m

    def fake(out):
        return lambda *a, **k: mock.Mock(stdout=out, returncode=0)

    for plat, good, bad in (("darwin", "ollama /tmp/x/srv.py serve\n", "/usr/bin/vim ollama serve.txt\n"),
                            ("win32", '"ollama.exe","42","Console","1","10 K"\n', "INFO: nessuna attivita.\n")):
        with mock.patch.object(sys, "platform", plat):
            with mock.patch.object(m.subprocess, "run", fake(good)):
                assert m._is_ollama_pid(42), plat
            with mock.patch.object(m.subprocess, "run", fake(bad)):
                assert not m._is_ollama_pid(42), plat


def test_fix231_protetti_senza_badare_alle_maiuscole():
    from unittest import mock

    from vabs import sandbox
    with tempfile.TemporaryDirectory() as d:
        for plat, want in (("darwin", True), ("win32", True), ("linux", False)):   # su Linux sono file diversi
            # sul disco del runner Windows/macOS le maiuscole si confondono davvero: il caso «linux» va finto per intero
            disco = mock.patch("vabs.agentignore.case_insensitive_fs", lambda p, ci=want: ci)
            with mock.patch.object(sys, "platform", plat), disco:
                assert sandbox.is_protected(d, ".GIT/hooks/pre-commit") is want, plat
                assert sandbox.is_protected(d, ".Claude/settings.json") is want, plat
                assert sandbox.is_protected(d, ".git/config") and not sandbox.is_protected(d, "src/a.py")
        with mock.patch("vabs.agentignore.case_insensitive_fs", lambda p: True):   # fix233: Linux su disco FAT/exFAT
            assert sandbox.is_protected(d, ".AGENTIGNORE") and sandbox.is_protected(d, ".GIT/hooks/x")


@salta_su_windows("percorsi POSIX del profilo macOS")
def test_profilo_mac_blocca_home_scritture_rete():
    p = sandbox_os.mac_profile("/Users/u/prog", "/Users/u", ["/Users/u/.cargo"], ["/Users/u/prog/.env"])
    lines = p.splitlines()
    i_deny_home = lines.index('(deny file-read* (subpath "/Users/u"))')
    assert lines.index('(allow file-read* (subpath "/Users/u/prog"))') > i_deny_home      # il progetto vince
    assert lines.index('(allow file-read* (subpath "/Users/u/.cargo"))') > i_deny_home
    assert lines[-2] == '(deny file-read* file-write* (subpath "/Users/u/prog/.env"))'     # coperture DOPO le eccezioni
    assert lines[-1] == "(deny network*)"
    assert '(deny file-write* (subpath "/"))' in lines and '(allow file-write* (subpath "/Users/u/prog"))' in lines
    assert '(deny file-write* (subpath "/Users/u/prog/.git"))' in lines
    p2 = sandbox_os.mac_profile("/Users/u/prog", "/Users/u", net=True, git_rw=True)
    assert "(deny network*)" not in p2 and ".git/" not in p2   # cartella inesistente: niente dentro .git
    p3 = sandbox_os.mac_profile("/Users/u", "/Users/u")    # --dir ~: la home è il progetto, non si nega tutto
    assert '(deny file-read* (subpath "/Users/u"))' not in p3
    assert sandbox_os._q('a"b\\c') == '"a\\"b\\\\c"'


class _FakeRun:
    """Simula la gabbia: esegue il comando SENZA isolamento (→ la prova deve fallire) o finge di bloccare."""
    def __init__(self, block: bool):
        self.block = block

    def __call__(self, argv, cwd=None, **kw):
        cmd = argv[-1]
        if self.block:   # gabbia che funziona: scrive solo nel progetto, non legge l'esca
            Path(cwd, "scritto.txt").write_text("s")
            return SimpleNamespace(returncode=0, stdout="ok\n", stderr="")
        r = subprocess.run(["bash", "-c", cmd], cwd=cwd, capture_output=True, text=True)
        return SimpleNamespace(returncode=r.returncode, stdout=r.stdout, stderr=r.stderr)


@salta_su_windows("usa bash")
def test_prova_vera_spegne_una_gabbia_che_non_protegge():
    with tempfile.TemporaryDirectory() as d:
        cmd = lambda bait, out: f"cat dentro.txt && echo s > scritto.txt; cat {bait} 2>&1; echo x > {out}"   # noqa: E731
        ok, why = sandbox_os._probe(lambda a, r: a, ["bash", "-c"], cmd, _FakeRun(False), Path(d))
        assert not ok and why in ("scrittura fuori dalla cartella RIUSCITA", "file della home LETTO"), why
        ok, why = sandbox_os._probe(lambda a, r: a, ["bash", "-c"], cmd, _FakeRun(True), Path(d))
        assert ok and why == "", why
        bad = lambda argv, cwd=None, **kw: SimpleNamespace(returncode=1, stdout="", stderr="sandbox_apply: denied")  # noqa: E731
        ok, why = sandbox_os._probe(lambda a, r: a, ["bash", "-c"], cmd, bad, Path(d))
        assert not ok and "controllo positivo" in why
        assert sorted(p.name for p in Path(d).iterdir()) == [], list(Path(d).iterdir())   # esche e cartelle tolte


def test_fuori_da_mac_e_windows_resta_spento():
    sandbox_os._state.clear()
    if not sandbox_os.IS_MAC:
        assert sandbox_os.mac_available() is False      # fuori dal Mac: mai acceso
    assert sandbox_os.win_available(ROOT) is False


def test_mac_ambiente_del_desktop_fuori_dalla_gabbia():
    """fix224: anche su macOS nella gabbia entra solo jail_env (niente SSH_AUTH_SOCK, DISPLAY, D-Bus)."""
    import os
    from unittest import mock
    with tempfile.TemporaryDirectory() as d:
        argv = sandbox_os.mac_wrap(["/bin/bash", "-c", "env"], d)
    assert "/usr/bin/sandbox-exec" in argv and argv[0] == sys.executable
    inner = argv[argv.index("/usr/bin/sandbox-exec"):]
    with mock.patch.dict(os.environ, {"SSH_AUTH_SOCK": "/x", "DISPLAY": ":9", "API_KEY": "k", "LANG": "it_IT"}), \
            mock.patch.object(sandbox_os.os, "execve") as ex:
        sandbox_os._mac_exec(inner)
    path, args, env = ex.call_args[0]
    assert path == "/usr/bin/sandbox-exec" and args == inner and env["LANG"] == "it_IT"
    assert not {"SSH_AUTH_SOCK", "DISPLAY", "API_KEY"} & set(env), env


def test_windows_integrita_bassa_e_icacls_fallito():
    argv = sandbox_os.win_wrap(["C:\\Git\\bin\\bash.exe", "-c", "echo ciao > a.txt"])
    assert argv[0].endswith("cmd.exe") and argv[1:4] == ["/d", "/s", "/c"]
    assert argv[4].startswith('"') and "bash.exe" in argv[4] and '"echo ciao > a.txt"' in argv[4]
    calls = []

    def run(a, **kw):
        calls.append(a)
        return SimpleNamespace(returncode=5, stdout="Accesso negato.", stderr="")
    with tempfile.TemporaryDirectory() as d:
        orig = sandbox_os._lowil_dir
        sandbox_os._lowil_dir = lambda: Path(d) / "lowil"   # type: ignore[assignment]
        src = Path(d) / "Windows" / "System32"
        src.mkdir(parents=True)
        (src / "cmd.exe").write_bytes(b"MZ")
        import os
        old = os.environ.get("SystemRoot")
        os.environ["SystemRoot"] = str(Path(d) / "Windows")
        try:
            ok, why = sandbox_os.win_prepare(Path(d), run)
        finally:
            sandbox_os._lowil_dir = orig   # type: ignore[assignment]
            if old is None:
                os.environ.pop("SystemRoot", None)
            else:
                os.environ["SystemRoot"] = old
        assert not ok and "Accesso negato" in why and calls[0][0] == "icacls" and calls[0][-1] == "low"


@salta_su_windows("usa bash")
def test_collegamenti_sandbox_tools_setup():
    sb = (ROOT / "vabs" / "sandbox.py").read_text()
    assert "sandbox_os.mac_available()" in sb and "sandbox_os.mac_wrap(" in sb
    tl = (ROOT / "vabs" / "tools.py").read_text()
    assert "sandbox_os.win_wrap(argv, self.root)" in tl
    st = (ROOT / "setup.sh").read_text()
    assert 'uname -s)" == "Darwin"' in st and "brew install" in st
    assert subprocess.run(["bash", "-n", str(ROOT / "setup.sh")]).returncode == 0
    mn = (ROOT / "main.py").read_text()
    assert 'not sys.platform.startswith("linux") and (bad := oscompat.linux_only(args))' in mn


@salta_su_windows("link simbolici")
def test_fix235_pulizia_non_segue_i_link_e_git_non_si_dirotta():
    import os

    from vabs import sandbox
    with tempfile.TemporaryDirectory() as d:
        fuori = Path(d) / "fuori"
        (fuori / "sub").mkdir(parents=True)
        (fuori / "importante.txt").write_text("x")
        cfg_fuori = Path(d) / "gitconfig"
        cfg_fuori.write_text("[alias]\n\tst = status\n")

        def prova(crea):
            root = Path(tempfile.mkdtemp(dir=d))
            before = sandbox.protected_state(root)
            crea(root)
            sandbox.enforce_protected(root, before)
            assert (fuori / "importante.txt").exists() and (fuori / "sub").is_dir()
            assert "alias" in cfg_fuori.read_text()
            return root

        def hooks_link(r):
            (r / ".git").mkdir()
            os.symlink(fuori, r / ".git/hooks")
            os.symlink(cfg_fuori, r / ".git/config")
        r = prova(hooks_link)
        assert not (r / ".git/hooks").is_symlink() and not (r / ".git/config").is_symlink()

        altro = Path(d) / "altro"
        (altro / "hooks").mkdir(parents=True)
        (altro / "hooks/pre-commit").write_text("#!/bin/sh\n")
        r = prova(lambda r: os.symlink(altro, r / ".git"))
        assert (altro / "hooks/pre-commit").exists() and not (r / ".git").is_symlink()

        r = prova(lambda r: (r / ".git").write_text("gitdir: e\n"))
        assert not (r / ".git").exists()

        def nuovo_repo(r):
            subprocess.run(["git", "init", "-q", str(r)], check=True)
            for k, v in (("merge.x.driver", "x"), ("filter.a b.clean", "x"), ("credential.https://h.helper", "x"),
                         ("remote.origin.url", "https://example.org/r.git")):
                subprocess.run(["git", "-C", str(r), "config", k, v], check=True)
            (r / ".git/commondir").write_text("../e\n")
            (r / ".git/config.worktree").write_text("[core]\n\tfsmonitor = x\n")
        r = prova(nuovo_repo)
        assert not (r / ".git/commondir").exists() and not (r / ".git/config.worktree").exists()
        keys = subprocess.run(["git", "config", "--file", str(r / ".git/config"), "--name-only", "--list"],
                              capture_output=True, text=True).stdout.splitlines()
        assert "remote.origin.url" in keys and "core.bare" in keys
        assert not [k for k in keys if k.startswith(("merge.", "filter.", "credential."))], keys

        def commondir_in_repo_esistente(r):
            (r / ".git/commondir").write_text("../e\n")
        root = Path(tempfile.mkdtemp(dir=d))
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        before = sandbox.protected_state(root)
        commondir_in_repo_esistente(root)
        sandbox.enforce_protected(root, before)
        assert not (root / ".git/commondir").exists()
        assert sandbox.is_protected(root, ".git/commondir") and sandbox.is_protected(root, ".git/config.worktree")


def test_fix235_import_delle_regole_rispetta_agentignore():
    from vabs import rules
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / ".env.local").write_text("SEGRETO_FINTO=abc123")
        (Path(d) / "note.md").write_text("nota lecita")
        (Path(d) / "CLAUDE.md").write_text("regole\n@./.env.local\n@note.md\n")
        text = rules.load(d)
        assert "nota lecita" in text and "abc123" not in text


def test_fix236_filtro_segreti():
    from vabs.sanitizer import Sanitizer
    san = Sanitizer(env_files=())
    hidden = ('{"c": "password = \\"Sup3rSecretValue\\"\\n"}', '\\"password\\": \\"Sup3rSecretValue\\"',
              'd["password"] = "Sup3rSecretValue"', 'password: str = "Sup3rSecretValue"', 'password = b"Sup3rSecretValue"',
              'password = """Sup3rSecretValue"""', '"db password": "Sup3rSecretValue"', 'password = "Sup3r Secret Value"',
              'password:\n  Sup3rSecretValue\n', '"password":\n  "Sup3rSecretValue"', 'PASSWORD=Sup3rSecretValue')
    for t in hidden:
        out = san.redact(t)
        assert "Sup3r" not in out and "SecretValue" not in out, (t, out)
        assert san.restore(out) == t, t
    for t in ('print("password:", value, "end")', '"token: " + name + " mancante"', 'log("api_key: ", style="red")',
              '"chiede password": "asks for the password",', 'if not password:\n    return None', 'tokens = command.split()',
              'password = ""\nprint("ciao a tutti")'):
        assert san.redact(t) == t, (t, san.redact(t))
    for t in ("C:\\Users\\Mario Rossi", "C:\\Users\\O'Brien\\x", "C:\\Users\\Jean (PC)", r"C:\\\\Users\\\\Mario\\\\x"):
        out = san.redact(t)
        assert not any(n in out for n in ("Mario", "Rossi", "Brien", "Jean")), (t, out)


def main() -> int:
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print(f"OK   {t.__name__}")
        except Exception:  # noqa: BLE001
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


def test_testo_lungo_senza_spazi_non_blocca():
    import time
    from vabs.sanitizer import Sanitizer
    san = Sanitizer()
    for testo in ("x" * 60000, "token" * 8000, "a." * 30000):
        t0 = time.monotonic()
        san.redact(testo)
        assert time.monotonic() - t0 < 5, (testo[:10], time.monotonic() - t0)
    for nome in ("password", "x" * 300 + "_password", "db_" + "y" * 90 + "_secret_key"):
        out = san.redact(nome + " = Zq8rT2vLm9Kp4w")
        assert "Zq8rT2vLm9Kp4w" not in out, nome[-30:]


if __name__ == "__main__":
    sys.exit(main())
