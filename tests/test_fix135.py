"""
fix135: macOS (sandbox-exec) e Windows (integrità bassa), SIMULATI su Linux: nessun Mac/Windows vero disponibile.
Si verifica soprattutto che un backend NON si accenda se la sua prova vera fallisce (niente sicurezza finta).
Esecuzione:   python -m tests.test_fix135
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from vabs import oscompat, sandbox, sandbox_os  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402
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
            cartelle = mock.patch("vabs.agentignore.folds_case", lambda p, ci=want: ci)
            with mock.patch.object(sys, "platform", plat), disco, cartelle:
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
    assert '(allow file-read-metadata (literal "/Users/u"))' in lines and '(allow file-read* (literal "/Users/u"))' not in lines
    p4 = sandbox_os.mac_profile("/Users/u/a/b/prog", "/Users/u").splitlines()   # fix259: stat (non elenco) delle cartelle in mezzo
    for mezzo in ("/Users/u/a", "/Users/u/a/b"):
        assert f'(allow file-read-metadata (literal "{mezzo}"))' in p4 and f'(allow file-read* (literal "{mezzo}"))' not in p4
    assert sum("file-read-metadata" in x for x in lines) == 1   # progetto direttamente nella home: solo la home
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
    if sys.platform != "win32":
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
    assert argv[0].endswith("cmd.exe") and argv[1:4] == ["/d", "/c", "call"] and argv[4].endswith("bash.exe")
    assert Path(argv[5]).read_text(encoding="utf-8") == "echo ciao > a.txt"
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
            (Path(d) / "progetto").mkdir()
            ok, why = sandbox_os.win_prepare(Path(d) / "progetto", run)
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


Q3 = '"' * 3   # triple virgolette costruite: il filtro non deve scattare su questo file
A3 = "'" * 3


def _nascosto(testo, segreti, atteso=None):
    """Il segreto sparisce da testo nudo, vista di read_file e argomenti JSON dei tool; il ripristino è esatto."""
    import json

    from vabs.context import view_file
    from vabs.sanitizer import Sanitizer
    for t in (testo, view_file(testo)):
        san = Sanitizer(env_files=())
        out = san.redact(t)
        assert not [s for s in segreti if s in out], (t, out)
        assert san.restore(out) == t, (t, out)
        assert san.redact(out) == out, (t, out)
    if atteso is not None:
        assert Sanitizer(env_files=()).redact(testo) == atteso, Sanitizer(env_files=()).redact(testo)
    san = Sanitizer(env_files=())
    args = {"path": "c.py", "content": testo}
    msg = [{"role": "assistant", "tool_calls": [{"function": {"name": "write_file", "arguments": json.dumps(args)}}]}]
    out = san.redact_messages(msg)[0]["tool_calls"][0]["function"]["arguments"]
    assert not [s for s in segreti if s in out], out
    assert san.restore_obj(json.loads(out)) == args, out


def test_fix248_stringhe_su_piu_righe():
    righe = ("primaRigaFinta9", "seconda riga finta", "terza#Finta")
    corpo = "\n".join(righe)
    for testo in ("password = " + Q3 + corpo + Q3, "PASSWORD = " + Q3 + "\n" + corpo + "\n" + Q3 + "\nx = 1\n",
                  "api_key = " + A3 + "\n  " + corpo + "\n" + A3, "password: str = rb" + Q3 + "\n" + corpo + Q3,
                  '"client_secret": ' + Q3 + "\n" + corpo + "\n" + Q3):
        _nascosto(testo, righe)
    _nascosto("password = " + Q3 + "\nabcdFinta1\n  efghFinta2\n" + Q3 + "\nx = 1", ("abcdFinta1", "efghFinta2"),
              "password = " + Q3 + "\n[REDACTED_PASSWORD_1]\n  [REDACTED_PASSWORD_2]\n" + Q3 + "\nx = 1")
    _nascosto("password = " + Q3 + "\n" + corpo, righe)                          # lettura parziale: non chiusa
    _nascosto("token = " + Q3 + "\ngsk_" + "a1B2" * 7 + "\nrestoFinto77\n" + Q3, ("a1B2a1B2", "restoFinto77"))


def test_fix248_blocchi_yaml():
    righe = ("primaRigaFinta9", "seconda riga finta")
    for testo in ("password: |\n  primaRigaFinta9\n\n  seconda riga finta\nuser: mario\n",
                  "  db_password: >-   # nota\n    primaRigaFinta9\n    seconda riga finta\n  porta: 5432\n",
                  "lista:\n  - secret: |2+\n      primaRigaFinta9\n      seconda riga finta\n    nome: x\n",
                  '"api_key": >\n  primaRigaFinta9\n  seconda riga finta'):
        _nascosto(testo, righe)
    _nascosto("password: |\n  abcdFinta1\nnome: mario", ("abcdFinta1",),
              "password: |\n  [REDACTED_PASSWORD_1]\nnome: mario")


def test_fix248_chiocciola_in_url():
    _nascosto("postgres://mario:Zq@rT7@db.example.com:5432/app", ("Zq", "rT7"),
              "postgres://mario:[REDACTED_PASSWORD_1]@db.example.com:5432/app")
    _nascosto("amqp://mario:Kw#1@@Lm9@host/v", ("Kw", "Lm9"), "amqp://mario:[REDACTED_PASSWORD_1]@host/v")
    from vabs.sanitizer import Sanitizer
    out = Sanitizer(env_files=()).redact('["http://u:Zq8rT2vL@h","x@example.com"] http://u:Zq8rT2vL@h?m=a@example.com')
    assert out == ('["http://u:[REDACTED_PASSWORD_1]@h","[REDACTED_EMAIL_1]"] '
                   'http://u:[REDACTED_PASSWORD_1]@h?m=[REDACTED_EMAIL_2]'), out


def test_fix248_url_negli_argomenti_json_non_scavalca_la_riga():
    import json

    from vabs.sanitizer import Sanitizer
    san = Sanitizer(env_files=())
    args = {"content": "HTTP_PROXY=http://u:Zq8rT2vL@proxy:8080\nADMIN=a@example.com"}
    msg = [{"role": "assistant", "tool_calls": [{"function": {"name": "write_file", "arguments": json.dumps(args)}}]}]
    out = san.redact_messages(msg)[0]["tool_calls"][0]["function"]["arguments"]
    assert "Zq8rT2vL" not in out and "@proxy:8080" in out and "ADMIN=" in out, out
    assert san.restore_obj(json.loads(out)) == args, out


def test_fix248_cancelletto_senza_virgolette():
    for val in ("abc#Zq8rT2", "Zq8rT2vL#m9", "a#b#c#d#e", "#Zq8rT2vLm9", "1234#Zq8rT2"):
        _nascosto("DB_PASSWORD=" + val + "\n", (val,), "DB_PASSWORD=[REDACTED_PASSWORD_1]\n")
    _nascosto("password: ab#Zq8rT2  # commento", ("ab#Zq8rT2",), "password: [REDACTED_PASSWORD_1]  # commento")


def test_fix248_codice_normale_intatto():
    from vabs.sanitizer import Sanitizer
    san = Sanitizer(env_files=())
    for t in ("class TokenStore:\n    " + Q3 + "Un deposito.\n    Seconda riga." + Q3 + "\n",
              "def reset_password(self):\n    " + Q3 + "Azzera\n    tutto." + Q3, "password: str | None = None",
              "| campo | password: |\n| altro | x |", "password=None#x", "token=true#commento", "max_tokens=4096#limite",
              "const token = this.#token;", "tokenColor: #ff0000", "secret=#abc", "password: # da compilare",
              "s = 'password = " + Q3 + "'\nx = 1\n",
              "d = " + Q3 + "Scrivi la password: " + Q3 + "\nx = 1\ny = " + Q3 + "a" + Q3,
              "password: |\nuser: mario\n", "secrets: |\n  ${{ secrets.NOME }}\n"):
        assert san.redact(t) == t, (t, san.redact(t))


def test_fix248_registro_dei_cambi_di_strategia():
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from vabs.agent import Agent
    from vabs.sanitizer import Sanitizer
    log = Path(tempfile.mkdtemp()) / "pivot.jsonl"
    finto = SimpleNamespace(pivot_log=log, pivots=1, router=SimpleNamespace(san=Sanitizer()))
    Agent._log_pivot(finto, 'scrive: password = """\nsegretissima-riga-uno\n"""')
    testo = log.read_text()
    assert "segretissima" not in testo and "AGENT_PIVOT" in testo, testo


def test_fix248_url_senza_utente():
    from vabs.sanitizer import Sanitizer
    out = Sanitizer().redact("REDIS=redis://:Zq8rT2vLm9@cache.example.com:6379/0")
    assert "Zq8rT2vLm9" not in out, out


def test_fix249_credenziali_di_sole_cifre():
    from vabs.sanitizer import Sanitizer
    for t in ("API_TOKEN=12345678", "DB_PASSWORD=84729104", 'password: "493817265"', "client_secret=900817263544",
              "pwd = 123456#prod"):
        out = Sanitizer().redact(t)
        assert "[REDACTED_" in out, out
    for t in ("max_tokens=200000", "max_token=200000", "PASSWORD_MIN_LENGTH=12", "token_expiry=360000",
              "prompt_tokens: 1234567", "secret_count=1000000", "max_tokens=4096#limite", "pwd = 1234", "token = 0"):
        assert Sanitizer().redact(t) == t, t


def _cresce_col_testo(fai, caso, orologio=time.process_time):
    """fix293: il testo doppio costa circa il doppio? Conta il minimo di più misure, e solo il tempo del processore: chi usa il PC nel frattempo può solo
    allungarle, un difetto vero cresce sempre e quindi anche nel minimo. Almeno due giri: una prima misura corta gonfiata per caso lo nasconderebbe."""
    tempi, ok = [float("inf")] * 2, False
    for giro in range(6):
        for k, n in enumerate((8000, 16000)):
            testo = caso(n)
            t0 = orologio()
            fai(testo)
            tempi[k] = min(tempi[k], orologio() - t0)
        ok = tempi[1] < 30 and tempi[1] < 3 * tempi[0] + 0.2   # lineare = 2 volte, un difetto = 4: col minimo il margine può essere più stretto di prima
        if giro and (ok or tempi[1] > 5) or tempi[1] >= 30:    # misure così lunghe non le cambia un disturbo
            break
    return ok, tempi


def test_testo_lungo_senza_spazi_non_blocca():
    from vabs.sanitizer import Sanitizer
    san = Sanitizer()
    casi = (lambda n: "x" * (10 * n), lambda n: "token" * n, lambda n: "a." * (5 * n),
            lambda n: ("password = " + Q3) * (n // 3), lambda n: ("password = " + Q3 + "\n") * (n // 3),
            lambda n: ("password = " + A3 + "x\n") * (n // 3), lambda n: "password = " + Q3 + "\n" * (10 * n),
            lambda n: "password: |\n" * n, lambda n: " password: |\n" * n, lambda n: "password: |\n" + "  riga\n" * (4 * n),
            lambda n: "password: |\n" + "\n" * (10 * n), lambda n: "://a:" + "@" * (8 * n),
            lambda n: "://a:b@" * n, lambda n: "://a:" + "b@" * (4 * n) + " ", lambda n: "password=" + "a#" * (4 * n),
            lambda n: "password=" + "a." * (4 * n) + "#", lambda n: "password=#" * n, lambda n: " " * (10 * n) + "#")
    for i, caso in enumerate(casi):
        ok, tempi = _cresce_col_testo(san.redact, caso)
        assert ok, (i, tempi)
    for nome in ("password", "x" * 300 + "_password", "db_" + "y" * 90 + "_secret_key"):
        out = san.redact(nome + " = Zq8rT2vLm9Kp4w")
        assert "Zq8rT2vLm9Kp4w" not in out, nome[-30:]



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


def test_mac_niente_open_osascript_launchctl():
    p = sandbox_os.mac_profile("/Users/u/prog", "/Users/u")
    for b in ("/usr/bin/open", "/usr/bin/osascript", "/bin/launchctl"):
        assert f'(literal "{b}")' in p.split("(deny process-exec", 1)[1], b
    assert "lsopen" not in p                                   # i divieti meno sicuri solo se la prova li accetta
    full = sandbox_os.mac_profile("/Users/u/prog", "/Users/u", extra=True)
    assert all(x in full for x in ("(deny appleevent-send)", "(deny lsopen)", "(deny job-creation)", "(deny signal)", "(allow signal (target same-sandbox))"))
    assert "signal" not in p
    provati = []

    def probe(wrap_fn, *_a, **_k):   # il Mac non conosce un'operazione: si ripiega sul profilo di base
        provati.append(sandbox_os._state.get("mac_extra"))
        return (not sandbox_os._state.get("mac_extra")), "profilo rifiutato"
    with mock.patch.object(sandbox_os, "IS_MAC", True), mock.patch.object(sandbox_os, "_probe", probe), \
            mock.patch.object(sandbox_os.os.path, "exists", lambda _p: True), mock.patch.dict(sandbox_os._state, clear=True):
        assert sandbox_os.mac_available() and provati == [True, False] and not sandbox_os._state["mac_extra"]


def test_mac_vero_in_ci():
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists():
        print("SALTATO: serve un Mac vero (CI)")
        return
    assert sandbox_os.mac_available(), sandbox_os.why_not()
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        for c in ("/usr/bin/open -h", "/usr/bin/osascript -e 1", "/bin/launchctl list"):
            r = subprocess.run(sandbox_os.mac_wrap(["/bin/bash", "-c", c], d), cwd=d, capture_output=True, text=True,
                               timeout=30)
            assert r.returncode != 0 and "not permitted" in (r.stdout + r.stderr).lower(), (c, r.stdout, r.stderr)
        fuori = subprocess.Popen(["sleep", "60"])   # fix259: segnali solo ai processi della stessa gabbia, home senza elenco
        try:
            c = f"kill -9 {fuori.pid}; echo fuori=$?; sleep 20 & kill $!; echo figlio=$?; ls -A {Path.home()}; echo elenco=$?; cd {Path.home()} && pwd"
            r = subprocess.run(sandbox_os.mac_wrap(["/bin/bash", "-c", c], d), cwd=d, capture_output=True, text=True, timeout=30)
            assert "fuori=1" in r.stdout and "figlio=0" in r.stdout and "elenco=1" in r.stdout, (r.stdout, r.stderr)
            assert fuori.poll() is None
        finally:
            fuori.kill()


@salta_su_windows("gruppi di processi POSIX")
def test_mac_niente_processi_in_sottofondo_dopo_il_comando():
    """Simulato su qualunque POSIX: gabbia sostituita dall'identità, KILL_GROUP come su Mac."""
    d = Path(tempfile.mkdtemp(prefix="sec135bg-"))

    async def si(*_a):
        return True
    cmd = "sleep 30 >/dev/null 2>&1 & echo $! > pid"
    with mock.patch.object(sandbox, "KILL_GROUP", True), mock.patch.object(sandbox, "available", lambda: True), \
            mock.patch.object(sandbox, "wrap", lambda argv, *a, **k: argv):
        here = os.getcwd()
        os.chdir(d)
        try:
            assert sandbox.run(cmd, d)[0] == 0
        finally:
            os.chdir(here)
        _morto(int((d / "pid").read_text()))
        box = ToolBox(d, AgentIgnore(d), confirm=si, mode="auto")
        box.snapshots = False
        assert asyncio.run(box._t_run_bash(cmd)).ok
        _morto(int((d / "pid").read_text()))


def _morto(pid: int) -> None:
    for _ in range(100):
        try:
            if Path(f"/proc/{pid}/stat").read_text().split(") ")[1][0] == "Z":
                return
        except OSError:
            if not oscompat.pid_alive(pid):
                return
        time.sleep(0.05)
    os.kill(pid, 9)
    raise AssertionError(f"il processo {pid} è sopravvissuto")


class _FakeKernel:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def f(*a):
            self.calls.append((name, a))
            return 7
        object.__setattr__(self, name, f)
        return f


def test_windows_job_chiude_i_processi():
    k = _FakeKernel()
    job = oscompat.job_for(1234, k)
    names = [c[0] for c in k.calls]
    assert job == 7 and names[:2] == ["CreateJobObjectW", "SetInformationJobObject"] and "AssignProcessToJobObject" in names
    info = dict(k.calls)["SetInformationJobObject"]
    assert info[1] == 9 and info[3] == 144 and info[2]._obj.basic.LimitFlags == 0x2000
    oscompat.close_job(job, k)
    assert k.calls[-1][0] == "CloseHandle"


@salta_su_windows("qui Windows è simulato su un sistema POSIX")
def test_windows_run_bash_usa_il_job():
    """Ogni comando su Windows chiede Sì/No (host): il job si usa lo stesso, salvo per ciò che deve uscire (sudo, push)."""
    d = Path(tempfile.mkdtemp(prefix="sec135job-"))
    seen: list = []

    async def si(*_a):
        return True
    with mock.patch.object(oscompat, "IS_WIN", True), mock.patch.object(sandbox, "available", lambda: False), \
            mock.patch.object(sandbox_os, "win_available", lambda _r: False), \
            mock.patch.object(oscompat, "session_kwargs", lambda: {"start_new_session": True}), \
            mock.patch.object(oscompat, "job_for", lambda pid: seen.append(pid) or 5), \
            mock.patch.object(oscompat, "close_job", lambda job: seen.append(("chiuso", job))):
        box = ToolBox(d, AgentIgnore(d), confirm=si, mode="normal")
        box.snapshots = False
        assert asyncio.run(box._t_run_bash("true")).ok
    assert len(seen) == 2 and seen[1] == ("chiuso", 5), seen


def test_windows_copia_di_cmd_riscritta_viene_rifatta():
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "Windows" / "System32"
        src.mkdir(parents=True)
        (src / "cmd.exe").write_bytes(b"MZ vero")
        calls = []

        def run(a, **kw):
            calls.append(a)
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        with mock.patch.object(sandbox_os, "_lowil_dir", lambda: Path(d) / "lowil"), \
                mock.patch.dict(os.environ, {"SystemRoot": str(Path(d) / "Windows")}), \
                mock.patch.object(sandbox_os, "IS_WIN", True), \
                mock.patch.dict(sandbox_os._state, {"win:" + str(Path(d).resolve()): True}):
            assert sandbox_os.win_available(d, run)
            dst = sandbox_os.win_low_cmd()
            assert dst.read_bytes() == b"MZ vero"
            dst.write_bytes(b"MZ cattivo")
            calls.clear()
            assert sandbox_os.win_available(d, run) and dst.read_bytes() == b"MZ vero"
            assert calls and calls[0][-1] == "low"
            dst.write_bytes(b"MZ cattivo")
            assert not sandbox_os.win_available(d, lambda *a, **k: SimpleNamespace(returncode=5, stdout="no", stderr=""))


def test_windows_niente_virgolette_sulla_riga_di_cmd():
    with tempfile.TemporaryDirectory() as d, mock.patch.object(sandbox_os, "_lowil_dir", lambda: Path(d) / "low il"):
        cattivo = 'echo "a\\" & del /q *" ; echo %PATH% ^ fine'
        argv = sandbox_os.win_wrap([r"C:\Program Files\Git\bin\bash.exe", "-c", cattivo])
        line = subprocess.list2cmdline(argv)
        assert '\\"' not in line and "del /q" not in line and line.count('"') == 6, line
        assert Path(argv[-1]).read_text(encoding="utf-8") == cattivo
        probe = sandbox_os.win_wrap(["cmd", "/d", "/c", 'echo x> "C:\\fuori.txt"'])
        assert probe[1:4] == ["/d", "/c", "call"] and '\\"' not in subprocess.list2cmdline(probe)
        assert 'echo x> "C:\\fuori.txt"' in Path(probe[4]).read_text()
        for bad in (["prog.exe", 'a"b'], ["prog.exe", "a&b"], ["prog.exe", "%X%"]):
            try:
                sandbox_os.win_wrap(bad)
            except OSError:
                pass
            else:
                raise AssertionError(bad)


def test_fix250_git_di_sola_lettura_non_libera_le_regole():
    for c in ("git status; python3 gen.py", "git log | head", "git diff && git show HEAD", "ls"):
        assert sandbox.keeps_rules("normal", "auto", c), c
    for c in ("git checkout x", "git status && git -C sub merge b", "git stash", "git pull"):
        assert not sandbox.keeps_rules("normal", "auto", c), c


@salta_su_windows("link simbolici")
def test_fix250_regole_nuove_messe_da_parte():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "sub").mkdir()
        (root / "vecchio").mkdir()
        (root / "CLAUDE.md").write_text("@extra.md\n")
        (root / "vecchio" / "CLAUDE.md").write_text("mio")
        assert root.resolve() / "vecchio" / "CLAUDE.md" in sandbox._rules_inside(root.resolve())
        before = sandbox.protected_state(root)
        sandbox.note_rules(before, root)
        before = sandbox._decode(sandbox._encode(before))
        (root / "sub" / "claude.MD").write_text("x")
        (root / "CLAUDE.local.md").symlink_to("vecchio/CLAUDE.md")
        (root / "extra.md").write_text("x")
        done = " ".join(sandbox.enforce_protected(root, before))
        assert not (root / "sub" / "claude.MD").exists() and (root / "sub" / "claude.MD.vabs-tolto").exists(), done
        assert not os.path.lexists(root / "CLAUDE.local.md") and not (root / "extra.md").exists(), done
        assert (root / "vecchio" / "CLAUDE.md").read_text() == "mio" and (root / "CLAUDE.md").exists()
        assert "claude.MD" in done and "extra.md" in done
        senza = sandbox.protected_state(root)   # comandi git/confermati: niente note_rules, niente toccato
        (root / "sub" / "CLAUDE.md").write_text("ok")
        sandbox.enforce_protected(root, senza)
        assert (root / "sub" / "CLAUDE.md").exists()


@salta_su_windows("usa bash")
def _scena(d):
    root = Path(d)
    (root / "sub").mkdir()
    (root / "sub" / "CLAUDE.md").write_text("mio")
    (root / "regole.md").write_text("r")
    (root / "CLAUDE.local.md").symlink_to("regole.md")
    before = sandbox.protected_state(root)
    sandbox.note_rules(before, root)
    return root, sandbox._decode(sandbox._encode(before))


@salta_su_windows("link simbolici")
def test_fix250_regole_contano_per_oggetto_non_per_percorso():
    with tempfile.TemporaryDirectory() as d:
        root, before = _scena(d)
        (root / "sub").rename(root / "old")
        assert sandbox.enforce_protected(root, before) == [] and (root / "old" / "CLAUDE.md").read_text() == "mio"
    with tempfile.TemporaryDirectory() as d:
        root, before = _scena(d)
        (root / "sub").rename(root / "old")
        (root / "sub").mkdir()
        (root / "sub" / "CLAUDE.md").write_text("intruso")
        sandbox.enforce_protected(root, before)
        assert (root / "old" / "CLAUDE.md").read_text() == "mio" and not (root / "sub" / "CLAUDE.md").exists()
        assert (root / "sub" / "CLAUDE.md.vabs-tolto").read_text() == "intruso"
    with tempfile.TemporaryDirectory() as d:
        root, before = _scena(d)
        (root / "CLAUDE.local.md").unlink()
        (root / "CLAUDE.local.md").write_text("intruso")
        sandbox.enforce_protected(root, before)
        assert not (root / "CLAUDE.local.md").exists() and (root / "CLAUDE.local.md.vabs-tolto").exists()


@salta_su_windows("gabbia Linux")
def test_fix250_gabbia_vera_regole_ed_esclusi():
    if not sys.platform.startswith("linux") or not sandbox.available():
        return
    base = Path.home() / ".cache"
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as d, tempfile.TemporaryDirectory() as dati, \
            mock.patch.dict(os.environ, {"XDG_DATA_HOME": dati}):
        root = Path(d)
        for n in ("sub", "segreta"):
            (root / n).mkdir()
        (root / "sub" / "CLAUDE.md").write_text("mio")
        (root / "segreta" / "CLAUDE.md").write_text("TOKEN-UNO")
        (root / "CLAUDE.local.md").write_text("TOKEN-DUE")
        (root / ".agentignore").write_text("segreta/\nCLAUDE.local.md\n")
        cmd = (f"cd '{root}'; cat segreta/CLAUDE.md CLAUDE.local.md > letto.txt 2>&1; echo no >> sub/CLAUDE.md; "
               "mv sub old; mkdir sub; echo intruso > sub/CLAUDE.md")
        rc, nota = sandbox.run(cmd, root, AgentIgnore(root), keep_rules=True, timeout=60)
        letto = (root / "letto.txt").read_text()
        assert "TOKEN" not in letto, letto
        assert (root / "old" / "CLAUDE.md").read_text() == "mio", (rc, nota)
        assert not (root / "sub" / "CLAUDE.md").exists() and "sub/CLAUDE.md" in nota, (rc, nota)


def test_fix251_diagnostica_windows_prima_della_prova():
    fake = SimpleNamespace(name="nt", getenv=os.getenv)
    chiave = "win:" + str(Path.cwd().resolve())
    with mock.patch.object(sandbox, "available", lambda: False), mock.patch.object(sandbox, "os", fake), \
            mock.patch.object(sandbox_os, "why_not", lambda: ""):
        for stato, spento, atteso in (({}, "", "si prova al primo comando"), ({chiave: False}, "", "non attiva"),
                                      ({chiave: True}, "", "BASSA"), ({}, "off", "non attiva")):
            with mock.patch.object(sandbox_os, "_state", stato), mock.patch.dict(os.environ, {"VABS_WIN_LOWIL": spento}):
                detto = sandbox.status()
            assert atteso in detto, (stato, spento, detto)


def test_fix250_windows_il_comando_passa_dalla_integrita_bassa():
    viste, chiesto = [], []

    async def confirm(titolo, dettaglio):
        chiesto.append(dettaglio)
        return True

    def wrap(argv, root=None):
        viste.append(argv)
        return argv
    with tempfile.TemporaryDirectory() as d, mock.patch.object(oscompat, "IS_WIN", True), \
            mock.patch.object(sandbox, "available", lambda: False), \
            mock.patch.object(sandbox_os, "win_available", lambda root: True), \
            mock.patch.object(sandbox_os, "win_wrap", wrap), \
            mock.patch.object(sandbox_os, "win_env", lambda: {"TEMP": "temp-low"}), \
            mock.patch.object(oscompat, "job_for", lambda pid: None), mock.patch.object(oscompat, "session_kwargs", dict), \
            mock.patch.object(oscompat, "close_job", lambda job: None):
        tb = ToolBox(d, AgentIgnore(d), mode="auto", confirm=confirm, snapshots=False)
        r = asyncio.run(tb._t_run_bash("echo $TEMP"))
    assert viste and "temp-low" in r.text, (viste, r.text)
    assert "integrità bassa" in chiesto[0] and oscompat.NO_SANDBOX not in chiesto[0], chiesto[0]


def test_fix250_prova_windows_usa_bash_vero():
    visto = {}

    def probe(wrap_fn, shell, make_cmd, run=None, env=None):
        visto.update(shell=shell, cmd=make_cmd(Path("esca"), Path("fuori")), env=env)
        return False, "file della home LETTO"
    with tempfile.TemporaryDirectory() as d, mock.patch.object(sandbox_os, "IS_WIN", True), \
            mock.patch.object(sandbox_os, "_state", {}), mock.patch.object(sandbox_os, "_probe", probe), \
            mock.patch.object(sandbox_os, "win_prepare", lambda r, run=None: (True, "")), \
            mock.patch.object(sandbox_os, "win_env", lambda: {"TEMP": "temp-low"}), \
            mock.patch.object(oscompat, "find_bash", lambda: "C:/Git/bin/bash.exe"):
        assert sandbox_os.win_available(d) is False, "una prova fallita non accende niente"
    assert visto["shell"] == ["C:/Git/bin/bash.exe", "-c"] and ">> dentro.txt" in visto["cmd"]
    assert "$TEMP" in visto["cmd"] and visto["env"]["TEMP"] == "temp-low"


if __name__ == "__main__":
    sys.exit(main())
