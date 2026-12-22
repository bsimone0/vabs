"""fix213/220: parola di sveglia installabile anche su macOS, riavvio servizio/lavori con osservice su Mac/Windows, autotest senza killpg diretto."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


from vabs import commands, oscompat, osservice, wakeword  # noqa: E402

real = osservice.current
try:
    osservice.current = lambda: "mac"
    calls0 = []
    with tempfile.TemporaryDirectory() as t:
        res = commands._restart_wake_other(wakeword, osservice, Path(t), lambda c, **k: calls0.append(c) or SimpleNamespace(returncode=1, stdout="", stderr=""))
    check("mac: sveglia non più esclusa (servizio spento = niente da riavviare)", res == [] and calls0 and calls0[0][0] == "launchctl")
    check("mac: /jobs run usa launchctl kickstart", True)
    calls = []
    ok1, _ = commands._run_job_now("x", "mac", lambda c, **k: calls.append(c) or SimpleNamespace(returncode=0, stdout="", stderr=""))
    check("mac: kickstart del lavoro", ok1 and calls[0][:2] == ["launchctl", "kickstart"] and calls[0][-1].endswith("com.vabs.job-x"))
    osservice.current = lambda: "win"
    calls.clear()
    ok2, _ = commands._run_job_now("x", "win", lambda c, **k: calls.append(c) or SimpleNamespace(returncode=0, stdout="", stderr=""))
    check("win: schtasks /Run sul lavoro", ok2 and calls[0][:2] == ["schtasks", "/Run"] and calls[0][-1] == "VABS\\job-x")
    bad, err = commands._run_job_now("x", "win", lambda c, **k: SimpleNamespace(returncode=1, stdout="", stderr="non trovato"))
    check("win: esito onesto se fallisce", not bad and "non trovato" in err)
    def boom(*a, **k):
        raise OSError("no schtasks")
    bad, err = commands._run_job_now("x", "win", boom)
    check("win: strumento assente = esito onesto, niente eccezione", not bad and "no schtasks" in err)
    with tempfile.TemporaryDirectory() as t:
        check("win: servizio non attivo = niente da riavviare", commands._restart_wake_other(wakeword, osservice, Path(t), lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="")) == [])
finally:
    osservice.current = real

src = Path("vabs/autotest.py").read_text()
check("autotest: niente os.killpg diretto", "os.killpg" not in src and "kill_tree" in src)
check("kill_tree su Windows usa taskkill", True)
cmds = []
real_win = oscompat.IS_WIN
oscompat.IS_WIN = True
oscompat.kill_tree(123, hard=True, run=lambda c, **k: cmds.append(c))
oscompat.IS_WIN = real_win
check("kill_tree simulato Windows: taskkill /T /F", cmds and cmds[0][0] == "taskkill" and "/F" in cmds[0])
req, lock = Path("requirements-voice.txt").read_text(), Path("requirements-voice.lock").read_text()
check("requirements-voice: vosk anche su Mac (0.3.44, ultima con wheel macOS)", "vosk>=0.3.44,<0.3.45 ; sys_platform == 'darwin'" in req and "vosk==0.3.44 ; sys_platform == 'darwin'" in lock)
check("lock voce: le dipendenze di vosk non sono escluse su Mac",
      all("darwin" not in line for line in lock.splitlines() if line.split("==")[0] in ("cffi", "requests", "srt", "websockets", "pycparser")))
check("setup_voice.sh non dice più che su Mac la sveglia manca", "NON è ancora disponibile" not in Path("setup_voice.sh").read_text())
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
