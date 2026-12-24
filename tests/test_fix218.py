"""fix218: avvisi mai nascosti sotto ⓘ, memoria Apple Silicon per Ollama, cartella di lavoro della sveglia."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from tests import run_all, stubs  # noqa: F401
from vabs import commands, local_models, oscompat, osservice

assert oscompat.split_cmd(r'"C:\Program Files\py.exe" C:\x\rec.py', win=True) == [r"C:\Program Files\py.exe", r"C:\x\rec.py"]
assert oscompat.split_cmd("rec -x 'a b'", win=False) == ["rec", "-x", "a b"]

ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    if not cond:
        print("KO:", name)


h = Path("vabs/web_static/index.html").read_text(encoding="utf-8")
if shutil.which("node"):
    block = "\n".join(x for x in h.splitlines() if x.startswith(("const META_RX", "const WARN_RX", "function isMeta")))
    hidden = ["turno 2 · modello qwen · 1.2 s", "↪ smistato a haiku"]
    shown = ["modello non disponibile, riprovo", "Errore: token esaurito", "limite di $ 5 raggiunto", "accesso al modello negato", "⚠ costo alto"]
    out = subprocess.run(["node", "-e", block + "\nconsole.log(process.argv.slice(1).map(isMeta).join())", *hidden, *shown],
                         capture_output=True, text=True, timeout=30).stdout.strip()
    check("metadati nascosti, avvisi visibili", out == ",".join(["true"] * 2 + ["false"] * 5))
old = (sys.platform, local_models.platform.machine)
try:
    sys.platform, local_models.platform.machine = "darwin", lambda: "arm64"
    got = local_models.gpu_vram(run=lambda *a, **k: SimpleNamespace(stdout=str(16 * 2**30)), which=lambda n: None)
    check("Apple Silicon 16 GB → ~10 GB per il modello", got == 10.4)
    check("sysctl illeggibile → 0", local_models.gpu_vram(run=lambda *a, **k: SimpleNamespace(stdout=""), which=lambda n: None) == 0.0)
finally:
    sys.platform, local_models.platform.machine = old
w, c = Path("vabs/wakeword.py").read_text(), Path("vabs/commands.py").read_text()
check("sveglia: cartella salvata e riusata", 'conf["workdir"] = str(workdir)' in w and 'load_conf(d).get("workdir")' in c)
# runner della CI: un nipote che tiene aperto l'output non blocca il giro, e si vede dove era fermo il test
with tempfile.TemporaryDirectory() as d:
    Path(d, "appeso.py").write_text("import subprocess, sys, time\n"
                                    "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                                    "print('avviato', flush=True)\ntime.sleep(60)\n")
    t0 = time.monotonic()
    rc, out = run_all.run_one("appeso", timeout=3, cwd=d)
    check("runner: test appeso chiuso in tempo", rc == 124 and time.monotonic() - t0 < 20)
    check("runner: output e punto di blocco riportati", "avviato" in out and "appeso.py" in out and "tempo scaduto" in out)
    Path(d, "rotto.py").write_text("import sys\nsys.exit(3)\n")
    check("runner: codice di uscita conservato", run_all.run_one("rotto", timeout=30, cwd=d)[0] == 3)
# Windows: la prova «è vivo?» non deve mai usare os.kill (il segnale 0 è CTRL_C_EVENT)
def fake_k32(handle, code, err=0):
    def get(h, ref):
        ref._obj.value = code
        return 1
    fn = lambda *a: handle   # noqa: E731
    return SimpleNamespace(OpenProcess=fn, GetExitCodeProcess=get, CloseHandle=lambda h: 1, GetLastError=lambda: err)


real_kill, killed = os.kill, []
os.kill = lambda *a: killed.append(a)
try:
    check("win: processo attivo", oscompat.pid_alive(4242, win=True, kernel32=fake_k32(7, 259)))
    check("win: processo finito", not oscompat.pid_alive(4242, win=True, kernel32=fake_k32(7, 0)))
    check("win: inesistente", not oscompat.pid_alive(4242, win=True, kernel32=fake_k32(None, 0, err=87)))
    check("win: di un altro utente = vivo", oscompat.pid_alive(4242, win=True, kernel32=fake_k32(None, 0, err=5)))
    check("win: os.kill mai chiamato", not killed)
finally:
    os.kill = real_kill
check("il proprio processo è vivo (percorso del sistema in uso), pid nullo no", oscompat.pid_alive(os.getpid()) and not oscompat.pid_alive(0))
check("nessun os.kill(pid, 0) fuori da oscompat", not [p for p in Path("vabs").glob("*.py")
                                                      if p.name != "oscompat.py" and re.search(r"os\.kill\([^\n]*, 0\)", p.read_text())])
# nessun test spegne davvero la macchina (su Mac/Windows lo spegnimento è un processo staccato)
with tempfile.TemporaryDirectory() as d:
    for name in ("mac", "win"):
        try:
            osservice.delayed("poweroff", 3600, osservice.poweroff_cmds(name), Path(d))
            blocked = False
            osservice.cancel_delayed("poweroff", Path(d))
        except RuntimeError:
            blocked = True
        check(f"{name}: spegnimento vero bloccato nei test", blocked)
# macOS: /etc dopo resolve() è /private/etc e deve restare vietata come cartella di lavoro
if oscompat.IS_WIN:
    print("SALTATO: percorsi /private di macOS (Windows)")
else:
    check("mac: cartelle di sistema vietate anche col percorso reale",
          all(commands.forbidden_workdir(Path(p)) for p in ("/private/etc", "/private/etc/ssh", "/private/var/db", "/private/var/root")))
check("mac: la cartella temporanea resta usabile", not commands.forbidden_workdir(Path("/private/var/folders/x/T/progetto")))
check("fix258: un FAIL con uscita 0 si vede", run_all.hidden_failure("  PASS  a\n  FAIL  b\ntest_x: 1/2 OK") and run_all.hidden_failure("test_x: 6/8 OK")
      and not run_all.hidden_failure("  PASS  a\ntest_x: 8/8 OK\n[turno] fine") and not run_all.hidden_failure("SALTATO: x"))
check("fix258: link simbolici vietati = saltato, altri errori no", run_all.only_symlinks("x\nOSError: [WinError 1314] privilegio\n")
      and not run_all.only_symlinks("OSError: [WinError 1314] p\nAssertionError: y\n") and not run_all.only_symlinks("ok"))
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
