"""
test_fix48 — Ollama acceso all'avvio di V.A.B.S: local_models.start_service (systemctl --no-ask-password, motivi chiari),
regola polkit limitata a ollama.service e a un utente (--ollama-permesso), integrity._start_local. Niente systemctl vero.
"""
from __future__ import annotations

import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import integrity, local_models  # noqa: E402


def _run(rc, err=""):
    calls = []

    def run(cmd, **k):
        calls.append(cmd)
        return SimpleNamespace(returncode=rc, stderr=err)
    return run, calls


def test_start_service():
    with mock.patch.dict("os.environ", {"VABS_OLLAMA_AUTOSTART": "on"}):
        run, calls = _run(0)
        assert local_models.start_service(run, lambda n: "/usr/bin/" + n) == ""
        assert calls == [["systemctl", "--no-ask-password", "start", "ollama.service"]]   # mai sudo, mai password
        run, _ = _run(1, "Failed to start ollama.service: Interactive authentication required.")
        assert local_models.start_service(run, lambda n: "x") == local_models.PERM_HINT
        run, _ = _run(5, "Unit ollama.service not found.")
        assert "not found" in local_models.start_service(run, lambda n: "x")
        run, calls = _run(0)
        assert local_models.start_service(run, lambda n: None) == "Ollama non installato" and calls == []
    run, calls = _run(0)
    assert "spento" in local_models.start_service(run, lambda n: "x") and calls == []    # test: VABS_OLLAMA_AUTOSTART=off


def test_regola_polkit():
    r = local_models.polkit_rule("utente")
    assert '"ollama.service"' in r and 'subject.user == "utente"' in r and "manage-units" in r
    assert '"start", "stop", "restart"' in r and "polkit.Result.YES" in r and r.count("Result.YES") == 1
    assert 'subject.user == "a\\"b"' in local_models.polkit_rule('a"b')                 # nome sempre quotato
    with tempfile.TemporaryDirectory() as d:
        out = []
        assert local_models.cli_permission(Path(d), out.append, user="utente") == 0
        f = Path(d) / local_models.RULE_NAME
        assert f.read_text() == r and any("sudo install -m 0644" in o and "/etc/polkit-1/rules.d/" in o for o in out)


def test_integrity_avvia_e_aspetta():
    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"version": "0.9"}'
    tries = {"n": 0}

    def urlopen(url, timeout=0):
        tries["n"] += 1
        if tries["n"] < 3:
            raise OSError("spento")
        return Resp()
    with mock.patch.object(local_models, "start_local", lambda *a, **k: ""), mock.patch.object(integrity.urllib.request, "urlopen", urlopen), \
            mock.patch.object(integrity.time, "sleep", lambda s: None):
        c = integrity._start_local("http://127.0.0.1:11434")
        assert c.level == integrity.OK and "avviato ora" in c.msg, c
    with mock.patch.object(local_models, "start_local", lambda *a, **k: local_models.PERM_HINT):
        c = integrity._start_local("http://127.0.0.1:11434")
        assert c.level == integrity.WARN and "--ollama-permesso" in c.fix


def main() -> int:
    tests = [test_start_service, test_regola_polkit, test_integrity_avvia_e_aspetta]
    ok = 0
    for fn in tests:
        try:
            fn()
            ok += 1
            print(f"  PASS  {fn.__name__}")
        except Exception:
            print(f"  FAIL  {fn.__name__}")
            print("      " + traceback.format_exc().replace("\n", "\n      "))
    print(f"\n{ok}/{len(tests)} test superati")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
