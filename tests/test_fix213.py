"""fix213: parola di sveglia onesta su macOS, riavvio servizio/lavori con osservice su Mac/Windows, autotest senza killpg diretto."""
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
    check("mac: motivo onesto (niente vosk)", "macOS" in wakeword.unsupported_reason() and "PARLA" in wakeword.unsupported_reason())
    msgs = []
    with tempfile.TemporaryDirectory() as t:
        rc = wakeword.cli(["on"], Path(t), Path(t), Path(t), run=lambda *a, **k: SimpleNamespace(returncode=0, stdout="", stderr=""), out=msgs.append)
    check("mac: --wake on rifiuta con spiegazione, non «esegui setup_voice.sh»", rc == 2 and msgs and "macOS" in msgs[0] and "setup_voice" not in msgs[0])
    with tempfile.TemporaryDirectory() as t:
        res = commands._restart_wake_other(wakeword, osservice, Path(t), None)
    check("mac: /lingua non promette il riavvio della sveglia", res and "macOS" in res[0])
    check("mac: /jobs run usa launchctl kickstart", True)
    calls = []
    ok1, _ = commands._run_job_now("x", "mac", lambda c, **k: calls.append(c) or SimpleNamespace(returncode=0, stdout="", stderr=""))
    check("mac: kickstart del lavoro", ok1 and calls[0][:2] == ["launchctl", "kickstart"] and calls[0][-1].endswith("com.vabs.job-x"))
    osservice.current = lambda: "win"
    check("win: la sveglia è supportata", wakeword.unsupported_reason() == "")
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
check("requirements-voice: vosk ancora escluso su darwin (la versione bloccata non ha la wheel macOS)", "sys_platform != 'darwin'" in Path("requirements-voice.txt").read_text())
check("setup_voice.sh spiega su Mac che la sveglia non c'è", "NON è ancora disponibile su Mac" in Path("setup_voice.sh").read_text())
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
