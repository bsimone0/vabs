"""fix297 — Mac: chi si stacca dal comando con setsid si trova e si chiude lo stesso; copiare «open» o «osascript» nel progetto non serve a uscire.

La parte vera gira solo su un Mac (in CI); altrove si prova la ricerca con un sistema finto e processi veri."""
from __future__ import annotations

import asyncio
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest import mock

import tests.stubs  # noqa: F401
from vabs import sandbox, sandbox_os

VERO = sys.platform == "darwin" and Path("/usr/bin/sandbox-exec").exists()


def _vivo(pid: int) -> bool:
    r = subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    return bool(r.stdout.strip()) and "Z" not in r.stdout


def _morto(pid: int, entro: float = 5) -> bool:
    fine = time.monotonic() + entro
    while _vivo(pid):
        if time.monotonic() > fine:
            return False
        time.sleep(0.05)
    return True


def _staccato(d: Path, secondi: int = 40) -> tuple[subprocess.Popen, int]:
    p = subprocess.Popen(["sleep", str(secondi)], cwd=d, start_new_session=True)
    return p, p.pid


def test_ogni_gabbia_ha_il_suo_segno():
    with tempfile.TemporaryDirectory() as d:
        a, b = (sandbox_os.mac_wrap(["/bin/bash", "-c", "true"], d) for _ in range(2))
        ultima = [x[x.index("-p") + 1].strip().splitlines()[-1] for x in (a, b)]
        assert ultima[0] != ultima[1] and all(re.match(r'\(deny file-read-data \(literal "[^"]*[/\\]\.cache[/\\]+vabs-gabbia-[0-9a-f]{16}"\)\)$', u) for u in ultima), ultima


def test_si_chiudono_solo_quelli_di_questa_gabbia():
    if os.name == "nt":
        print("SALTATO: processi POSIX"); return
    with tempfile.TemporaryDirectory() as d:
        argv = sandbox_os.mac_wrap(["/bin/bash", "-c", "true"], d)
        mio, pid = _staccato(Path(d)); altro, fuori = _staccato(Path(d))
        try:
            visti = []

            def dentro(p):
                visti.append(p); return p == pid and _vivo(p)
            assert sandbox_os.mac_sweep(argv, d, dentro) >= 1
            mio.wait(5); assert _morto(pid) and _vivo(fuori) and fuori in visti
            # senza segno, o se il sistema non risponde, non si tocca nessuno
            assert sandbox_os.mac_sweep(["/bin/bash", "-c", "true"], d, lambda p: True) == 0
            assert sandbox_os.mac_sweep(argv, d, lambda p: 1 / 0) == 0 and _vivo(fuori)
            assert sandbox_os.mac_sweep(argv, d, lambda p: p in (fuori, os.getpid())) == 0 and _vivo(fuori)   # fix304: segno sparito = tutti sembrano dentro
            if sys.platform != "darwin":
                assert sandbox_os.mac_sweep(argv, d) == 0
        finally:
            for p in (mio, altro):
                p.kill(); p.wait()


def test_si_cerca_dopo_ogni_comando():
    """Dagli strumenti e dal lanciatore di Claude Code, anche quando il comando scade."""
    if os.name == "nt":
        print("SALTATO: processi POSIX"); return
    from tests.test_fix135 import AgentIgnore, ToolBox
    chiamate = []
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)

        async def si(*_a):
            return True
        with mock.patch.object(sandbox, "KILL_GROUP", True), mock.patch.object(sandbox, "available", lambda: True), \
                mock.patch.object(sandbox, "wrap", lambda argv, *a, **k: argv), \
                mock.patch.object(sandbox_os, "mac_sweep", lambda argv, root, inside=None: chiamate.append((list(argv), str(root))) or 0):
            assert sandbox.run("true", d)[0] == 0 and len(chiamate) == 1 and chiamate[0][1] == str(d)
            assert sandbox.run("sleep 20", d, timeout=0.3)[0] == 124 and len(chiamate) == 2
            box = ToolBox(d, AgentIgnore(d), confirm=si, mode="auto"); box.snapshots = False
            assert asyncio.run(box._t_run_bash("true")).ok and len(chiamate) == 3 and chiamate[2][0][-1] == "true"


def test_mac_vero_setsid():
    if not VERO:
        print("SALTATO: serve un Mac vero (CI)"); return
    assert sandbox_os.mac_available(), sandbox_os.why_not()
    with tempfile.TemporaryDirectory(dir=Path.home()) as t:
        d = Path(t); fuori, pid_fuori = _staccato(d, 600)   # sul Mac della CI la prova dura quasi un minuto
        cmd = ("/usr/bin/perl -MPOSIX=setsid -e 'exit if fork; setsid(); open F,\">\",\"pid.tmp\"; print F $$; close F; rename \"pid.tmp\",\"pid\"; sleep 300' "
               "</dev/null >/dev/null 2>&1; while [ ! -f pid ]; do sleep 0.1; done")
        qui = os.getcwd(); os.chdir(d)
        try:
            with mock.patch.object(sandbox_os, "mac_sweep", lambda *a, **k: 0):   # senza la ricerca sopravvive davvero: la prova vale
                assert sandbox.run(cmd, d, timeout=30)[0] == 0
            pid = int((d / "pid").read_text()); assert _vivo(pid), "il processo staccato non è sopravvissuto: la prova non prova niente"
            os.kill(pid, signal.SIGKILL); (d / "pid").unlink()
            assert sandbox.run(cmd, d, timeout=30)[0] == 0
            pid = int((d / "pid").read_text())
            if not _morto(pid, 2):
                elencato = pid in sandbox_os._my_pids(); os.kill(pid, signal.SIGKILL)   # prima si guarda, poi si chiude
                raise AssertionError(("il processo staccato è sopravvissuto", elencato))
            assert not list((Path.home() / ".cache").glob("vabs-gabbia-*")), "segni rimasti nella home"
            assert _vivo(pid_fuori), "chiuso anche un processo fuori dalla gabbia"
        finally:
            os.chdir(qui); fuori.kill(); fuori.wait()


def test_mac_vero_solo_questa_gabbia():
    """fix304: più processi staccati che ne creano altri si chiudono tutti; chi è libero e chi sta in un'altra gabbia resta."""
    if not VERO:
        print("SALTATO: serve un Mac vero (CI)"); return
    with tempfile.TemporaryDirectory(dir=Path.home()) as t, tempfile.TemporaryDirectory(dir=Path.home()) as t2:
        d = Path(t).resolve(); libero, _ = _staccato(d, 600)
        altra = subprocess.Popen(sandbox_os.mac_wrap(["/bin/sleep", "600"], t2), cwd=t2, start_new_session=True)
        argv = sandbox_os.mac_wrap(["/bin/bash", "-c", "for i in 1 2 3; do /usr/bin/perl -MPOSIX=setsid -e 'exit if fork; setsid(); while (1) { "
                                    "if (!fork) { setsid(); open F,\">>\",\"pids\"; print F \"$$\\n\"; close F; sleep 300; exit } sleep 1 }' </dev/null >/dev/null 2>&1; done; sleep 2.5"], d)
        try:
            assert subprocess.run(argv, cwd=d, timeout=60).returncode == 0
            assert sandbox_os.mac_sweep(argv, d) >= 6
            time.sleep(1.5); pids = [int(x) for x in (d / "pids").read_text().split()]
            assert len(pids) >= 3 and not [p for p in pids if _vivo(p)], pids
            assert _vivo(libero.pid) and _vivo(altra.pid), "chiuso anche chi non c'entra"
        finally:
            for p in (libero, altra):
                p.kill(); p.wait()


def test_mac_vero_copie_dei_programmi():
    if not VERO:
        print("SALTATO: serve un Mac vero (CI)"); return
    assert sandbox_os.mac_available() and sandbox_os._state.get("mac_extra"), "il Mac non accetta i divieti in più"

    def calc() -> bool:
        return subprocess.run(["/usr/bin/pgrep", "-x", "Calculator"], capture_output=True).returncode == 0
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        if calc():
            print("SALTATO: la Calcolatrice è già aperta"); return
        for c in ("cp /usr/bin/open ./apri && ./apri -g -a Calculator", "cp /usr/bin/osascript ./osa && ./osa -e 'tell application \"Finder\" to get name of startup disk'",
                  "cp /usr/bin/osascript ./osa && ./osa -e 'tell application \"Calculator\" to launch'"):
            try:
                r = subprocess.run(sandbox_os.mac_wrap(["/bin/bash", "-c", c], d), cwd=d, capture_output=True, text=True, timeout=30)
                rc, detto = r.returncode, (r.stdout + r.stderr).strip()[-200:]
            except subprocess.TimeoutExpired:
                rc, detto = 124, "fermo"
            print("copia:", c[-60:], "→", rc, detto)
            assert rc != 0, (c, detto)
        time.sleep(2); assert not calc(), "una copia ha aperto un programma fuori dalla gabbia"


if __name__ == "__main__":
    tests_ = [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    bad = 0
    for n, f in tests_:
        try:
            f(); print("ok", n)
        except Exception as e:  # noqa: BLE001
            bad += 1; traceback.print_exc(); print("FAIL", n, type(e).__name__, str(e)[:300])
    print(f"test_fix297: {len(tests_) - bad}/{len(tests_)}")
    sys.exit(1 if bad else 0)
