"""
test_fix122 — Ollama dell'utente: il servizio di sistema (archivio /usr/share/ollama) non vede ~/.ollama/models, quindi
V.A.B.S avvia un `ollama serve` suo con OLLAMA_MODELS = archivio dell'utente. Un finto «ollama» (server HTTP locale
in Python, argv[0] = ollama) prova davvero avvio, ambiente, risposta, arresto. Niente Ollama vero, niente rete.
"""
from __future__ import annotations

import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import salta_su_windows, solo_linux  # noqa: E402
from vabs import integrity, local_models  # noqa: E402

FAKE = r'''
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
host, port = os.environ["OLLAMA_HOST"].rsplit(":", 1)
open(os.environ["FAKE_ENV_OUT"], "w").write(json.dumps({"OLLAMA_MODELS": os.environ.get("OLLAMA_MODELS"),
                                                       "OLLAMA_HOST": os.environ.get("OLLAMA_HOST")}))
if os.environ.get("FAKE_FAIL"):
    print("Error: listen tcp: bind: address already in use", file=sys.stderr); sys.exit(1)
models = os.environ.get("FAKE_MODELS", "").split(",")
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, obj):
        b = json.dumps(obj).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/api/version": self._send({"version": "0.0-finto"})
        elif self.path == "/api/tags": self._send({"models": [{"name": m} for m in models if m]})
        else: self.send_response(404); self.end_headers()
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        self._send({"model": req.get("model"), "choices": [{"message": {"role": "assistant", "content": "4"}}]})
import socketserver
class S(HTTPServer):
    def server_bind(self): socketserver.TCPServer.server_bind(self)
S((host, int(port)), H).serve_forever()
'''


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _setup(tmp: Path) -> tuple[Path, Path, Path]:
    """Finto eseguibile «ollama» (argv[0] = ollama, come il vero), archivio utente con qwen2.5:1.5b, cartella dati."""
    (tmp / "srv.py").write_text(FAKE)
    exe = tmp / "bin" / "ollama"
    exe.parent.mkdir()
    # fix231: il python «framework» di macOS si rilancia come Python.app e perde il nome dato da «exec -a»: si usa quello
    app = Path(sys.base_prefix) / "Resources/Python.app/Contents/MacOS/Python"
    py = app if sys.platform == "darwin" and app.exists() else sys.executable
    exe.write_text(f'#!/bin/bash\nexec -a ollama {py} {tmp / "srv.py"} "$@"\n')
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    store = tmp / "models"
    man = store / "manifests" / "registry.ollama.ai" / "library" / "qwen2.5"
    man.mkdir(parents=True)
    (man / "1.5b").write_text("{}")
    data = tmp / "data"
    data.mkdir()
    return exe, store, data


def _wait_up(base: str, t: float = 8.0) -> bool:
    end = time.monotonic() + t
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(base + "/api/version", timeout=0.5):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def test_model_found_in_user_store():
    with tempfile.TemporaryDirectory() as d:
        _, store, _ = _setup(Path(d))
        assert local_models.has_model(store, "qwen2.5:1.5b")
        assert not local_models.has_model(store, "qwen2.5:3b")
        assert local_models.store_models(store) == ["qwen2.5:1.5b"]
        with mock.patch.dict(os.environ, {"OLLAMA_MODELS": str(store)}):
            assert local_models.user_models_dir() == store
        with mock.patch.dict(os.environ, {"OLLAMA_MODELS": "qwen2.5:1.5b"}):   # override modelli del router: non è un percorso
            assert local_models.user_models_dir() == Path.home() / ".ollama" / "models"


@salta_su_windows("finto ollama in bash")
def test_start_env_answer_repeat_and_stop():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe, store, data = _setup(tmp)
        port = _free_port()
        base = f"http://127.0.0.1:{port}"
        envout = tmp / "env.json"
        popen_calls = []
        real_popen = subprocess.Popen

        def popen(*a, **k):
            popen_calls.append(a)
            return real_popen(*a, **k)
        with mock.patch.dict(os.environ, {"FAKE_ENV_OUT": str(envout), "FAKE_MODELS": "qwen2.5:1.5b"}):
            why = local_models.start_user_server(base, data, popen=popen, which=lambda n: str(exe), store=store)
            assert why == "", why
            try:
                assert _wait_up(base), "il finto ollama non risponde"
                env = json.loads(envout.read_text())
                assert env == {"OLLAMA_MODELS": str(store), "OLLAMA_HOST": f"127.0.0.1:{port}"}, env
                pid = local_models._STARTED["proc"].pid
                assert (data / local_models.USER_PID).read_text() == str(pid) and local_models._is_ollama_pid(pid), \
                    subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
                # risposta del modello (stessa via OpenAI-compatibile del router: /v1/chat/completions)
                req = urllib.request.Request(base + "/v1/chat/completions", method="POST",
                                             data=json.dumps({"model": "qwen2.5:1.5b", "messages": []}).encode())
                with urllib.request.urlopen(req, timeout=3) as r:
                    out = json.loads(r.read())
                assert out["model"] == "qwen2.5:1.5b" and out["choices"][0]["message"]["content"] == "4"
                assert local_models.missing_models(base, ["qwen2.5:1.5b"]) == []
                # avvio ripetuto: il pid salvato è un ollama vivo → nessun secondo processo
                assert local_models.start_user_server(base, data, popen=popen, which=lambda n: str(exe), store=store) == ""
                assert len(popen_calls) == 1, popen_calls
            finally:
                proc = local_models._STARTED.get("proc")
                assert local_models.stop_user_server() is True
            assert proc.poll() is not None, "processo gestito non fermato"
            assert not (data / local_models.USER_PID).exists()
            assert not local_models.port_busy("127.0.0.1", port)
            assert local_models.stop_user_server() is False   # seconda volta: niente da fermare


@salta_su_windows("finto ollama in bash")
def test_port_conflict_and_start_errors():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe, store, data = _setup(tmp)

        def no_popen(*a, **k):
            raise AssertionError("non doveva avviare nulla")
        why = local_models.start_user_server("http://127.0.0.1:11434", data, popen=no_popen, which=lambda n: str(exe),
                                             busy=lambda h, p: True, store=store)
        assert "porta 11434 è occupata" in why, why
        why = local_models.start_user_server("http://127.0.0.1:11434", data, popen=no_popen, which=lambda n: None, store=store)
        assert "non installato" in why
        why = local_models.start_user_server("http://10.0.0.5:11434", data, popen=no_popen, which=lambda n: str(exe), store=store)
        assert "non è un indirizzo locale" in why

        def bad_popen(*a, **k):
            raise PermissionError("negato")
        why = local_models.start_user_server("http://127.0.0.1:11434", data, popen=bad_popen, which=lambda n: str(exe),
                                             busy=lambda h, p: False, store=store)
        assert "non riuscito" in why and "PermissionError" in why
        # il processo parte ma muore subito (porta presa, archivio illeggibile…): integrity lo dice senza aspettare
        port = _free_port()
        with mock.patch.dict(os.environ, {"FAKE_ENV_OUT": str(tmp / "e.json"), "FAKE_FAIL": "1"}):
            assert local_models.start_user_server(f"http://127.0.0.1:{port}", data, which=lambda n: str(exe), store=store) == ""
            local_models._STARTED["proc"].wait(timeout=5)
            msg = local_models.user_server_exited()
            assert "si è chiuso subito" in msg and "address already in use" in msg, msg
            with mock.patch.object(local_models, "start_local", lambda *a, **k: ""):
                c = integrity._start_local(f"http://127.0.0.1:{port}", wait=5)
            assert c.level == integrity.WARN and "si è chiuso subito" in c.fix, c
            local_models.stop_user_server()


@salta_su_windows("finto ollama in bash")
def test_external_processes_are_never_touched():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe, store, data = _setup(tmp)
        ext = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            assert not local_models._is_ollama_pid(ext.pid)
            # pid file che punta a un processo NON ollama (pid riusato): ignorato, si avvia il proprio
            (data / local_models.USER_PID).write_text(str(ext.pid))
            calls = []

            class P:
                pid = 999999

                def poll(self):
                    return None
            assert local_models.start_user_server("http://127.0.0.1:11434", data, popen=lambda *a, **k: calls.append(a) or P(),
                                                  which=lambda n: str(exe), busy=lambda h, p: False, store=store) == ""
            assert len(calls) == 1
            local_models._STARTED.clear()          # P non è un processo vero: niente arresto
            assert local_models.stop_user_server() is False      # nessun processo di questo V.A.B.S
            time.sleep(0.2)
            assert ext.poll() is None, "processo esterno terminato!"
            # server già attivo (es. servizio di sistema): check_local non avvia nulla e non ferma nulla
            port = _free_port()
            with mock.patch.dict(os.environ, {"FAKE_ENV_OUT": str(tmp / "x.json"), "FAKE_MODELS": "qwen2.5:1.5b"}):
                srv = subprocess.Popen([str(exe), "serve"], env=dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{port}"))
            try:
                assert _wait_up(f"http://127.0.0.1:{port}")

                class R:
                    providers = {"ollama": type("P", (), {"base_url": f"http://127.0.0.1:{port}/v1",
                                                          "default_models": ("qwen2.5:1.5b",)})()}
                with mock.patch.object(local_models, "start_local", lambda *a, **k: (_ for _ in ()).throw(AssertionError)):
                    c = integrity.check_local(R())[0]
                assert c.level == integrity.OK and "qwen2.5:1.5b" in c.msg, c
                assert local_models.stop_user_server() is False and srv.poll() is None, "server esterno fermato!"
            finally:
                srv.terminate()
                srv.wait(5)
        finally:
            ext.terminate()
            ext.wait(5)


@salta_su_windows("finto ollama in bash")
def test_missing_model_and_mode_choice():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe, store, data = _setup(tmp)
        port = _free_port()
        with mock.patch.dict(os.environ, {"FAKE_ENV_OUT": str(tmp / "x.json"), "FAKE_MODELS": "llama3.2:3b"}):
            srv = subprocess.Popen([str(exe), "serve"], env=dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{port}"))
        try:
            base = f"http://127.0.0.1:{port}"
            assert _wait_up(base)
            assert local_models.missing_models(base, ["qwen2.5:1.5b", "llama3.2:3b"]) == ["qwen2.5:1.5b"]

            class R:
                providers = {"ollama": type("P", (), {"base_url": base + "/v1", "default_models": ("qwen2.5:1.5b",)})()}
            with mock.patch.dict(os.environ, {"OLLAMA_MODELS": str(store)}):
                c = integrity.check_local(R())[0]
                assert c.level == integrity.WARN and "senza il modello qwen2.5:1.5b" in c.msg, c
                assert "archivio dell'utente" in c.fix and "servizio di sistema" in c.fix, c.fix
            assert "ollama pull qwen2.5:1.5b" in local_models.missing_hint("qwen2.5:1.5b", tmp / "vuoto")
        finally:
            srv.terminate()
            srv.wait(5)
        # scelta: archivio utente con modelli → server dell'utente; vuoto → servizio di sistema; «sistema» forzato
        seen = []
        with mock.patch.object(local_models, "start_user_server", lambda *a, **k: seen.append("utente") or ""), \
                mock.patch.object(local_models, "start_service", lambda *a, **k: seen.append("sistema") or ""), \
                mock.patch.object(local_models.shutil, "which", lambda n: "/usr/bin/" + n):
            with mock.patch.dict(os.environ, {"VABS_OLLAMA_AUTOSTART": "", "OLLAMA_MODELS": str(store)}):
                local_models.start_local("http://127.0.0.1:11434", ["qwen2.5:1.5b"])
                with mock.patch.dict(os.environ, {"VABS_OLLAMA_AVVIO": "sistema"}):
                    local_models.start_local("http://127.0.0.1:11434", ["qwen2.5:1.5b"])
            with mock.patch.dict(os.environ, {"VABS_OLLAMA_AUTOSTART": "", "OLLAMA_MODELS": str(tmp / "vuoto")}):
                local_models.start_local("http://127.0.0.1:11434", ["qwen2.5:1.5b"])
            with mock.patch.dict(os.environ, {"VABS_OLLAMA_AUTOSTART": "off"}):
                assert "spento" in local_models.start_local("http://127.0.0.1:11434", ["qwen2.5:1.5b"])
        assert seen == ["utente", "sistema", "sistema"], seen


@solo_linux("PR_SET_PDEATHSIG: se V.A.B.S è ucciso, su macOS e Windows il server resta acceso")
def test_no_orphan_when_vabs_is_killed():
    """V.A.B.S ucciso con SIGKILL (atexit non gira): PR_SET_PDEATHSIG ferma comunque il server."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe, store, data = _setup(tmp)
        port = _free_port()
        code = ("import sys, time; sys.path.insert(0, %r); from pathlib import Path; from vabs import local_models as m; "
                "print(m.start_user_server('http://127.0.0.1:%d', Path(%r), which=lambda n: %r, store=Path(%r)) or "
                "m._STARTED['proc'].pid, flush=True); time.sleep(60)"
                % (str(Path(__file__).resolve().parent.parent), port, str(data), str(exe), str(store)))
        with mock.patch.dict(os.environ, {"FAKE_ENV_OUT": str(tmp / "e.json"), "FAKE_MODELS": "qwen2.5:1.5b"}):
            parent = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        line = parent.stdout.readline().strip()
        assert line.isdigit(), f"il V.A.B.S finto non ha avviato il server: {line!r}"
        child = int(line)
        try:
            assert _wait_up(f"http://127.0.0.1:{port}", 15), "il finto ollama non risponde"
            assert local_models._is_ollama_pid(child), Path(f"/proc/{child}/cmdline").read_bytes()
            parent.kill()
            parent.wait(5)
            end = time.monotonic() + 15
            while time.monotonic() < end and (local_models._is_ollama_pid(child) or local_models.port_busy("127.0.0.1", port)):
                time.sleep(0.1)
            assert not local_models._is_ollama_pid(child), "server orfano rimasto acceso"
            assert not local_models.port_busy("127.0.0.1", port), "porta ancora occupata"
        finally:
            if parent.poll() is None:
                parent.kill()
                parent.wait(5)
            if local_models._is_ollama_pid(child):   # solo il finto server di QUESTO test (pid controllato)
                os.kill(child, 9)


def main() -> int:
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print("OK  ", t.__name__)
        except Exception:  # noqa: BLE001
            print("FAIL", t.__name__, flush=True)
            traceback.print_exc(file=sys.stdout)
    print(f"\n{ok}/{len(tests)} test superati")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
