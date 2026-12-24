"""test_fix128 — niente più chiavetta USB; Linux + Windows nativi con un modulo comune (vabs/oscompat.py).

Windows qui è SIMULATO (oscompat.IS_WIN forzato, DPAPI finto): nessuna prova su un Windows vero. Niente rete.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
__import__("tests.stubs")  # noqa: E402,F401
from vabs import oscompat, vault  # noqa: E402
from tests import salta_su_windows   # noqa: E402

run = asyncio.run


# ---------------------------------------------------------------- chiavetta tolta
def test_niente_chiavetta_nel_codice():
    assert not (ROOT / "portable").exists() and not (ROOT / "vabs" / "usbwatch.py").exists()
    hits = []
    for f in [ROOT / "main.py", *(ROOT / "vabs").glob("*.py")]:
        if f.name == "i18n_en.py":
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"chiavett|usbwatch|build_usb|VABS_PORTABLE|portable_extras|remoto\.json|sync_dirs", line, re.I):
                hits.append(f"{f.name}:{i}")
    assert not hits, hits
    en = (ROOT / "vabs" / "i18n_en.py").read_text(encoding="utf-8")
    assert not re.search(r"chiavett", en, re.I), "voci di traduzione della chiavetta rimaste"


def test_opzioni_e_funzioni_della_chiavetta_sparite():
    from vabs import claude_access, notes, webui
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "--usb-watch" not in src and "CHIAVETTA" not in src
    import inspect
    assert "usb" not in inspect.signature(webui.setup).parameters
    assert not hasattr(webui, "write_remote_config") and not hasattr(notes, "sync_dirs")
    assert not hasattr(vault, "portable_extras") and not hasattr(vault, "ATTEST_ENV")
    with mock.patch.dict(os.environ, {"VABS_PORTABLE": "1"}), \
         mock.patch.object(claude_access, "SUBSCRIPTION_LOGIN_ALLOWED", True):
        os.environ.pop("ANTHROPIC_API_KEY", None)
        assert claude_access.mode() == "account"                 # la vecchia variabile non cambia più niente


def test_freeguard_ignora_le_conferme_portate():
    from vabs.freeguard import FreeGuard
    with tempfile.TemporaryDirectory() as d, \
         mock.patch.dict(os.environ, {"VABS_FREE_ATTESTATIONS": '{"groq": {"at": "x"}}'}):
        fg = FreeGuard(Path(d), Path(d))
        assert fg._read("free_attestations.json") == {}


def test_pip_fissato_in_un_file_comune():
    pin = (ROOT / "requirements-pip.lock").read_text()
    assert re.search(r"^pip==\S+ --hash=sha256:[0-9a-f]{64}$", pin, re.M)
    assert "-r requirements-pip.lock" in (ROOT / "setup.sh").read_text()
    assert "requirements-pip.lock" in (ROOT / "install.ps1").read_text()


# ---------------------------------------------------------------- adattatori
def test_find_bash_windows_mai_wsl():
    with tempfile.TemporaryDirectory() as d:
        git_bash = Path(d) / "Git" / "bin" / "bash.exe"
        git_bash.parent.mkdir(parents=True)
        git_bash.write_text("")
        (Path(d) / "Git" / "cmd").mkdir()
        sys32 = r"C:\Windows\System32\bash.exe"
        which = {"bash": sys32, "git": str(Path(d) / "Git" / "cmd" / "git.exe")}.get
        assert oscompat.find_bash(which, {}, is_win=True) == str(git_bash.resolve())
        assert oscompat.find_bash(lambda n: sys32 if n == "bash" else None, {}, is_win=True) is None
        assert oscompat.find_bash(lambda n: None, {"ProgramFiles": d}, is_win=True) == str(git_bash)
        assert oscompat.find_bash(lambda n: "/usr/bin/bash", {}, is_win=False) == "/usr/bin/bash"


@salta_su_windows("simulazione pensata per girare fuori da Windows")
def test_processi_e_cartelle_su_windows_simulato():
    calls = []
    with mock.patch.object(oscompat, "IS_WIN", True):
        oscompat.kill_tree(1234, hard=True, run=lambda c, **k: calls.append(c))
        assert calls == [["taskkill", "/PID", "1234", "/T", "/F"]]
        assert "creationflags" in oscompat.session_kwargs() and "start_new_session" not in oscompat.session_kwargs()
        assert oscompat.child_limits(lambda: None) == {}
        assert oscompat.venv_bin("v").endswith("Scripts")
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": r"C:\Users\u\AppData\Local"}):
            assert str(oscompat.data_base()).endswith("Local")
    assert oscompat.session_kwargs() == {"start_new_session": True}
    assert "preexec_fn" in oscompat.child_limits(lambda: None)


def test_opzioni_solo_linux_rifiutate_su_windows():
    # fix135b: parità → web-public, wake, jobs, autostart ora valgono anche su Windows/macOS; resta solo
    # l'opzione che altrove non serve (con il perché)
    ns = argparse.Namespace(wake=None, web_pubblico="", autostart=None, ollama_permesso=False)
    assert oscompat.linux_only(ns) == ""
    assert oscompat.linux_only(argparse.Namespace(wake=["on"], jobs=True)) == ""
    assert oscompat.linux_only(argparse.Namespace(ollama_permesso="")) == "--ollama-permission"   # senza valore = chiesta
    assert set(oscompat.NOT_NEEDED) == set(oscompat.LINUX_ONLY.values())
    src = (ROOT / "main.py").read_text()
    assert "oscompat.linux_only(args)" in src


def test_ponte_permessi_tcp_con_segreto_e_unix():
    async def handle(req):
        return {"ok": True, "message": req["tool_name"]}

    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv, addr, tok = await oscompat.perm_server(handle, d, use_tcp=True)
            try:
                assert addr.startswith("tcp:127.0.0.1:") and len(tok) > 30
                good = await oscompat.perm_request(addr, {"tool_name": "Edit"}, 5, tok)
                bad = await oscompat.perm_request(addr, {"tool_name": "Edit"}, 5, "sbagliato")
                assert good == {"ok": True, "message": "Edit"} and bad["ok"] is False
            finally:
                srv.close()
            if os.name != "nt":   # socket Unix: su Windows il ponte è solo TCP
                srv, addr, tok = await oscompat.perm_server(handle, d, use_tcp=False)
                try:
                    assert tok == "" and addr.endswith("permessi.sock")
                    assert (await oscompat.perm_request(addr, {"tool_name": "Read"}, 5))["ok"] is True
                finally:
                    srv.close()
        try:
            await oscompat.perm_request("tcp:10.0.0.1:80", {}, 1)
            raise AssertionError("indirizzo non locale accettato")
        except OSError:
            pass
    run(go())


def test_lock_file_esclusivo():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.lock"
        with open(p, "w") as a:
            oscompat.lock_file(a, blocking=False)
            r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]);"
                                "from vabs import oscompat; oscompat.lock_file(open(sys.argv[2], 'a'), blocking=False)",
                                str(ROOT), str(p)], capture_output=True)
            assert r.returncode != 0                              # un secondo processo non lo prende


# ---------------------------------------------------------------- Windows: fail-closed
def _toolbox(root: Path, mode: str, answers: list[bool]):
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox
    asked: list[str] = []

    async def confirm(q, detail=""):
        asked.append(detail)
        return answers.pop(0) if answers else False
    tb = ToolBox(root, AgentIgnore(root), mode=mode, confirm=confirm)
    tb.snapshots = False
    return tb, asked


def test_windows_shell_sempre_confermata():
    bash = shutil.which("bash") or oscompat.find_bash()   # fix258: su Windows vero Git Bash non è nel PATH
    with tempfile.TemporaryDirectory() as d, mock.patch.object(oscompat, "IS_WIN", True), \
         mock.patch.object(oscompat, "find_bash", lambda: bash), \
         mock.patch.object(oscompat, "session_kwargs", lambda: {"start_new_session": True}), \
         mock.patch("vabs.sandbox_os.win_available", lambda root: False):   # fix250: qui il caso senza integrità bassa
        for mode in ("normal", "auto"):
            tb, asked = _toolbox(Path(d), mode, [False])
            r = run(tb._t_run_bash("echo ciao"))
            assert r.refused and len(asked) == 1 and "nessun isolamento" in asked[0], (mode, asked)
        tb, asked = _toolbox(Path(d), "auto", [True])
        r = run(tb._t_run_bash("echo ciao"))
        assert r.ok and "ciao" in r.text and len(asked) == 1


def test_windows_bash_di_claude_rifiutato():
    from vabs import core
    from vabs.agentignore import AgentIgnore

    async def yes(*a, **k):
        return True
    with tempfile.TemporaryDirectory() as d:
        perms = core.Perms(Path(d), AgentIgnore(Path(d)), yes, "auto")
        with mock.patch.object(oscompat, "IS_WIN", True):
            ok, why, new = run(core.decide_full(perms, "Bash", {"command": "ls"}))
        assert not ok and "Windows" in why and new is None
        ok, _, _ = run(core.decide_full(perms, "Read", {"file_path": str(Path(d) / "a")}))
        assert ok                                                  # gli altri strumenti restano


# ---------------------------------------------------------------- DPAPI (finto su Linux)
@salta_su_windows("sul vero Windows DPAPI c'è")
def test_vault_dpapi_senza_password():
    from vabs import dpapi
    assert not dpapi.available()
    try:
        dpapi.protect(b"x")
        raise AssertionError("DPAPI su Linux")
    except dpapi.DpapiError:
        pass
    fake_p, fake_u = (lambda b, **k: b"W" + b[::-1]), (lambda b, **k: b[1:][::-1])
    with tempfile.TemporaryDirectory() as d, mock.patch.object(dpapi, "protect", fake_p), \
         mock.patch.object(dpapi, "unprotect", fake_u), mock.patch.object(dpapi, "available", lambda: True), \
         mock.patch.dict(os.environ, {}, clear=False):
        env, out = Path(d) / ".env", Path(d) / "k.vault"
        env.write_text("GROQ_API_KEY=gsk_finta\n")
        with mock.patch("getpass.getpass", side_effect=AssertionError("non deve chiedere password")):
            assert vault.cli_create(env, out, use_dpapi=True) == 0
            assert vault.is_dpapi(out) and b"gsk_finta" not in out.read_bytes()
            os.environ.pop("GROQ_API_KEY", None)
            assert vault.unlock_interactive(out) == ["GROQ_API_KEY"] and os.environ["GROQ_API_KEY"] == "gsk_finta"
            assert vault.cli_check(out) == 0
    with tempfile.TemporaryDirectory() as d:
        env = Path(d) / ".env"
        env.write_text("A_KEY=1\n")
        assert vault.cli_create(env, Path(d) / "v", use_dpapi=True) == 2   # su Linux: rifiutato, niente file
        assert not (Path(d) / "v").exists()


# ---------------------------------------------------------------- script
def test_script_windows_e_linux():
    ps = (ROOT / "install.ps1").read_text()
    code = re.sub(r"(?m)^\s*#.*$", "", ps)
    # fix135b: la quarta installazione con hash è la voce (la terza: finestra nativa, opzionale) (-Voice, requirements-voice.lock), mai senza hash
    assert code.count("--require-hashes") == 7 and "-r requirements-voice.lock" in code and "-r requirements-app.lock" in code and "Set-ExecutionPolicy" not in code and "wsl" not in code.lower()
    assert "icacls" in ps and "--ff-only" in ps and "[switch]$Autostart" in ps
    un = (ROOT / "uninstall.ps1").read_text()
    assert ".env" not in re.sub(r"#.*", "", un).replace("Restano il codice e .env", "")   # .env mai cancellato
    cmd = (ROOT / "vabs.cmd").read_bytes()
    assert b"\r\n" in cmd and b".venv\\Scripts\\python.exe" in cmd
    for sh in ("uninstall.sh", "update.sh"):
        assert subprocess.run([oscompat.find_bash() or "bash", "-n", (ROOT / sh).as_posix()]).returncode == 0, sh   # mai il bash di WSL
    ush = re.sub(r"(?m)^\s*#.*$", "", (ROOT / "uninstall.sh").read_text())
    assert "rm -rf -- \"$DATA\"" in ush and "read -r -p" in ush and "/.env" not in ush and "sudo" not in ush
    assert "--ff-only" in (ROOT / "update.sh").read_text()
    pwsh = shutil.which("pwsh") or ("/snap/bin/pwsh" if Path("/snap/bin/pwsh").exists() else None)
    if pwsh:   # parser vero di PowerShell (sintassi), non un'esecuzione su Windows
        for f in ("install.ps1", "uninstall.ps1"):
            code = ("$e=$null;$t=$null;[System.Management.Automation.Language.Parser]::ParseFile("
                    f"'{ROOT / f}',[ref]$t,[ref]$e)|Out-Null; if($e){{'PARSE-ERR'; $e}} else {{'PARSE-OK'}}")
            r = subprocess.run([pwsh, "-NoProfile", "-Command", code], capture_output=True, text=True, timeout=120)
            if "PARSE-" not in r.stdout:   # pwsh non parte (es. sotto ulimit -v della suite): controllo saltato
                print(f"  (pwsh non avviabile qui: sintassi di {f} non controllata)")
                continue
            assert "PARSE-OK" in r.stdout, (f, r.stdout)


def test_fix258_windows_vero():
    """Difetti trovati su un PC Windows 11 reale: uscita cp1252, libreria nativa che fa crollare Python, installatore."""
    code = "from vabs import osservice; osservice.ensure_streams('x'); print('\u2713 fatto')"
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert r.returncode == 0 and "\u2713 fatto" in r.stdout.decode("utf-8"), r.stderr[-300:]
    from vabs import diagnostics, oscompat, tts
    old = oscompat.IS_WIN, oscompat.native_loads, oscompat.module_available
    with tempfile.TemporaryDirectory() as t:
        Path(t, "vabs_crolla.py").write_text("import os; os._exit(5)")
        path = os.environ.get("PYTHONPATH")
        os.environ["PYTHONPATH"] = t
        try:
            oscompat.IS_WIN = True
            old[1].cache_clear()
            assert oscompat.native_loads("vabs_crolla") is False and oscompat.native_loads("json") is True
            oscompat.native_loads = lambda n: False
            oscompat.module_available = lambda n: n == "onnxruntime" or old[2](n)
            assert tts._installed() is False                     # non la importa: V.A.B.S resta in piedi
            c = [c for c in diagnostics.check_voice() if c.area == "voce: sintesi"]
            assert len(c) == 1 and c[0].level == diagnostics.WARN and "vc_redist" in c[0].fix, c
        finally:
            oscompat.IS_WIN, oscompat.native_loads, oscompat.module_available = old
            old[1].cache_clear()
            os.environ.pop("PYTHONPATH") if path is None else os.environ.__setitem__("PYTHONPATH", path)
    import socket
    from types import SimpleNamespace as NS
    with mock.patch("shutil.which", lambda n, **k: None), socket.create_server(("127.0.0.1", 0)) as srv:   # Ollama non installato
        slot = lambda port: NS(provider=NS(base_url=f"http://127.0.0.1:{port}/v1"))   # noqa: E731
        port = srv.getsockname()[1]
        assert diagnostics._ollama_here([slot(port)]) is True
        srv.close()
        assert diagnostics._ollama_here([slot(port)]) is False
    from vabs.i18n_en import EN
    assert all(k in EN for k in ("voce: sintesi", "la libreria della voce (onnxruntime) non si carica su questo PC"))
    ps = (ROOT / "install.ps1").read_bytes()
    assert ps.isascii()                                          # PowerShell 5.1 senza BOM: «» diventavano Â«
    assert b"$LASTEXITCODE -lt 0" in ps and b'PYTHONUTF8 = "1"' in ps


def test_fix259_test_innocui_ed_errore_voce():
    """I test non lasciano avvii automatici né processi Tailscale veri; l'errore della voce non viene coperto da wave."""
    from vabs import oscompat, osservice, tts
    base = Path(os.environ["VABS_TEST_TMP"]).resolve()
    assert osservice.startup_dir().resolve().is_relative_to(base)
    with mock.patch("subprocess.Popen", side_effect=AssertionError("processo vero avviato")), tempfile.TemporaryDirectory() as t:
        osservice.delayed("funnel-off", 3600, [["C:/x/tailscale.exe", "serve", "--bg", "http://127.0.0.1:1"]], Path(t))
        assert osservice.pending_delayed("funnel-off", Path(t)) and osservice.cancel_delayed("funnel-off", Path(t))
    r = osservice._run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'attivit\\x85 pronta')"], capture_output=True, text=True)
    assert r.stdout and r.stdout.startswith("attivit") and r.stdout.endswith("pronta"), r.stdout   # cp850: mai None
    from vabs.diagnostics import WARN, Check
    riga = Check("voce", WARN, "x", "facoltativo: ./setup_voice.sh; ./vabs.sh --controlli")
    with mock.patch.object(oscompat, "IS_WIN", True):
        assert "install.ps1 -Voice" in riga.line() and ".\\vabs.cmd --controlli" in riga.line() and ".sh" not in riga.line()
    with mock.patch.object(oscompat, "IS_WIN", False):
        assert "./setup_voice.sh" in riga.line()
    import ssl
    ctx = oscompat.https_context()       # certificati anche di certifi, verifica sempre accesa
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname and ctx.cert_store_stats()["x509_ca"] > 50
    src = (ROOT / "vabs" / "tts.py").read_text(encoding="utf-8") + (ROOT / "vabs" / "freeguard.py").read_text(encoding="utf-8")
    assert src.count("context=https_context()") == 2
    visti: list[dict] = []   # ffmpeg e lo script del titolo scrivono in UTF-8: la codepage rovinerebbe i nomi

    def finto(argv, **k):
        visti.append(k)
        testo = '[dshow] "Microfono (Intel® Smart)" (audio)\n'.encode()
        return subprocess.CompletedProcess(argv, 0, testo.decode(k.get("encoding") or "cp850"), testo.decode(k.get("encoding") or "cp850"))
    from vabs import screen
    with mock.patch.object(oscompat, "native_text", lambda: {"encoding": "cp850", "errors": "replace"}), mock.patch("subprocess.run", finto):
        assert osservice.win_mic("ffmpeg") == "Microfono (Intel® Smart)"
        assert "Intel®" in screen._run(["powershell", "-Command", screen._PS_TITLE])[1]
        screen._run(["powershell", "-Command", screen._PS_SIZE])
        osservice._run(["schtasks"], text=True)
    assert [k["encoding"] for k in visti] == ["utf-8", "utf-8", "cp850", "cp850"], visti
    err = ImportError("onnxruntime non si carica")
    with mock.patch.object(tts, "available", lambda v=None: True), mock.patch.object(tts, "_piper", side_effect=err):
        try:
            tts.synth("ciao")
        except Exception as e:  # noqa: BLE001
            assert e is err, repr(e)
        else:
            raise AssertionError("errore nascosto")


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix128: {len(tests)}/{len(tests)} OK")
