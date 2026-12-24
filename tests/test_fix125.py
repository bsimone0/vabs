"""
test_fix125 — audit di sicurezza del sandbox (2026-12-13). Solo cartelle temporanee e variabili finte.

Categorie (stampate accanto a ogni prova):
  [unità]      logica pura, nessun processo esterno;
  [mock]       componenti finti (pasta assente, architettura diversa, bwrap assente): NON provano l'isolamento del SO;
  [bwrap]      gabbia VERA (bubblewrap/pasta/systemd-run di questo PC): saltata, e detto, se mancano.
Non eseguite qui (servono hardware o servizi esterni): ARM/aarch64 vero, macOS, Windows, telefoni veri.
"""
from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import salta_su_windows, solo_linux  # noqa: E402
__import__("tests")  # noqa: E402,F401
from vabs import core, diagnostics, sandbox  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402

ON = sandbox.available()
NET = ON and sandbox.net_jail_available()
SKIPPED: list[str] = []


def _skip(name: str, why: str) -> None:
    SKIPPED.append(f"{name}: {why}")
    print(f"  (salto {name}: {why})")


def _alive(tag: str) -> list[str]:
    return subprocess.run(["pgrep", "-f", tag], capture_output=True, text=True).stdout.split()


@solo_linux("gabbia bubblewrap (Linux)")
def test_unita_rete_senza_pasta_rifiuta():
    """[mock] net=True senza pasta: prima rete DELL'HOST (niente --unshare-net); ora il comando è rifiutato."""
    with tempfile.TemporaryDirectory() as d, mock.patch.object(sandbox, "pasta_available", return_value=False):
        argv = sandbox.wrap(["bash", "-c", "true"], d, None, True)
        assert "--refuse-net" in argv, argv[:12]
        with mock.patch.dict(os.environ, {"VABS_SANDBOX_NET": "on"}):
            argv = sandbox.wrap(["bash", "-c", "true"], d, None, False)
            assert "--refuse-net" in argv
            assert "RIFIUTATO" in sandbox.status() or not ON


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_unita_jail_refuse_non_esegue():
    """[unità] _jail con --refuse-net esce con 126 senza fare exec (processo figlio, nessuna gabbia necessaria)."""
    code = ("import sys; sys.path.insert(0, %r); from vabs.sandbox import _jail; "
            "_jail(['--refuse-net', '--', '/bin/sh', '-c', 'echo ESEGUITO'])") % str(Path(sandbox.__file__).parent.parent)
    r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=30)
    assert r.returncode == 126 and "ESEGUITO" not in r.stdout and "pasta" in r.stderr, (r.returncode, r.stdout, r.stderr)


@solo_linux("gabbia bubblewrap (Linux)")
def test_mock_architettura_non_x86():
    """[mock] su un'architettura diversa niente filtro x86_64 (negherebbe ogni syscall) e lo stato lo dichiara."""
    fake = os.uname_result(("Linux", "h", "6", "v", "aarch64"))
    with mock.patch.object(os, "uname", return_value=fake):
        assert not sandbox.seccomp_supported()
        if ON:
            assert "SENZA seccomp" in sandbox.status()
            assert any("seccomp" in x for x in sandbox.degraded())
            c = diagnostics.check_sandbox()[0]
            assert c.level == diagnostics.WARN, c
    assert sandbox.seccomp_supported() == (os.uname().machine in ("x86_64", "amd64"))


@solo_linux("gabbia bubblewrap (Linux)")
def test_mock_stato_cpu_non_e_un_tetto_e_limiti_mancanti():
    """[mock] status(): CPUWeight descritto come peso relativo; senza systemd-run lo dice e la diagnostica avvisa."""
    if not ON:
        return _skip("stato", "bubblewrap assente")
    with mock.patch.object(sandbox, "limits_available", return_value=True):
        assert "non un tetto" in sandbox.status()
    with mock.patch.object(sandbox, "limits_available", return_value=False):
        assert "SENZA limiti" in sandbox.status()
        assert diagnostics.check_sandbox()[0].level == diagnostics.WARN
    with mock.patch.object(sandbox, "net_jail_available", return_value=False):
        assert any("rete isolata" in x for x in sandbox.degraded())


def test_mock_claude_senza_gabbia_senza_credenziali():
    """[mock] bwrap assente: il Bash di Claude passa dal lanciatore --host (toglie ANTHROPIC_*/CLAUDE_*/…KEY)."""
    async def yes(*_a, **_k) -> bool:
        return True
    with tempfile.TemporaryDirectory() as d, mock.patch.object(sandbox, "available", return_value=False):
        root = Path(d)
        perms = core.Perms(root=root, guard=AgentIgnore(root), confirm=yes, mode="normal")
        ok, _, new = asyncio.run(core.decide_full(perms, "Bash", {"command": "ls"}))
        if os.name == "posix":
            assert ok and new and "vabs.sandbox --host" in new["command"] and new["command"].endswith("ls")
        else:
            assert new is None


def test_host_launcher_toglie_le_credenziali():
    """[unità+processo] il lanciatore --host (senza gabbia) non passa variabili finte di credenziali al comando."""
    if os.name != "posix":
        return _skip("host", "solo POSIX")
    fake = {"ANTHROPIC_API_KEY": "finto-a", "CLAUDE_CODE_OAUTH_TOKEN": "finto-b", "GROQ_API_KEY": "finto-c",
            "MY_PASSWORD": "finto-d", "VABS_TEST_OK": "visibile"}
    line = sandbox.wrap_host_shell("env")
    r = subprocess.run(["bash", "-c", line], capture_output=True, text=True, timeout=60, env={**os.environ, **fake})
    assert r.returncode == 0, r.stderr
    assert "VABS_TEST_OK=visibile" in r.stdout
    for k in ("finto-a", "finto-b", "finto-c", "finto-d"):
        assert k not in r.stdout, k


@solo_linux("gabbia bubblewrap (Linux)")
def test_bwrap_seccomp_attivo_e_comandi_normali():
    """[bwrap] il filtro è davvero installato (unshare negato) e i comandi comuni funzionano."""
    if not ON:
        return _skip("seccomp", "bubblewrap assente")
    if not sandbox.seccomp_supported():
        return _skip("seccomp", "architettura non x86_64")
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run(sandbox.wrap(["bash", "-c", "grep Seccomp: /proc/self/status; unshare -U true && echo SCAPPATO; "
                                         "echo ok > f && cat f"], d), capture_output=True, text=True, timeout=60)
        assert "SCAPPATO" not in r.stdout and "ok" in r.stdout, (r.stdout, r.stderr)
        assert "Seccomp:\t2" in r.stdout, r.stdout


@solo_linux("gabbia bubblewrap (Linux)")
def test_bwrap_rete_senza_pasta_rifiutata_davvero():
    """[bwrap] con pasta «assente» la gabbia NON parte (126) e il comando non gira."""
    if not ON:
        return _skip("rete-rifiuto", "bubblewrap assente")
    with tempfile.TemporaryDirectory() as d, mock.patch.object(sandbox, "pasta_available", return_value=False):
        argv = sandbox.wrap(["bash", "-c", "echo GIRATO > segno"], d, None, True)
        r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        assert r.returncode == 126 and not (Path(d) / "segno").exists(), (r.returncode, r.stderr)


def test_bwrap_niente_superstiti_se_muore_il_lanciatore():
    """[bwrap+pasta] prima: col lanciatore (python -m vabs.sandbox) ucciso, pasta e la gabbia con rete restavano
    vivi senza timeout. Ora muoiono con SIGKILL/SIGTERM al lanciatore e con killpg (percorso di tools.py)."""
    if not NET:
        return _skip("superstiti", "serve bwrap + pasta + ip")
    with tempfile.TemporaryDirectory() as d:
        for how in ("kill", "term", "killpg", "senza-rete"):
            tag = f"vabs_t125_{os.getpid()}_{how}"
            cmd = f"exec -a {tag} sleep 120"
            if how == "killpg":
                p = subprocess.Popen(sandbox.wrap(["bash", "-c", cmd], d, None, True), start_new_session=True)
            else:
                p = subprocess.Popen(["bash", "-c", sandbox.wrap_shell(cmd, d, net=how != "senza-rete")],
                                     start_new_session=True)
            deadline = time.time() + 20
            while not _alive(tag) and time.time() < deadline:
                time.sleep(0.2)
            assert _alive(tag), f"{how}: il comando non è partito"
            {"killpg": lambda: os.killpg(p.pid, signal.SIGKILL), "term": lambda: os.kill(p.pid, signal.SIGTERM)}.get(
                how, lambda: os.kill(p.pid, signal.SIGKILL))()
            p.wait()
            deadline = time.time() + 10
            while _alive(tag) and time.time() < deadline:
                time.sleep(0.2)
            left = _alive(tag)
            for x in left:
                os.kill(int(x), signal.SIGKILL)
            assert not left, f"{how}: processi superstiti {left}"


def test_bwrap_rete_concessa_funziona_e_codice_uscita():
    """[bwrap+pasta] il guardiano non cambia il codice d'uscita né l'output (localhost/LAN: test_fix96 M4)."""
    if not NET:
        return _skip("rete", "serve bwrap + pasta + ip")
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run(sandbox.wrap(["bash", "-c", "echo dentro; exit 7"], d, None, True), capture_output=True,
                           text=True, timeout=60)
        assert r.returncode == 7 and r.stdout.strip() == "dentro", (r.returncode, r.stdout, r.stderr)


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
    if SKIPPED:
        print("  saltate (contate come PASS senza verifica): " + "; ".join(SKIPPED))
    print(f"test_fix125: {ok}/{len(tests_)} OK")
