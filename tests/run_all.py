"""Esegue i test su qualsiasi sistema (CI): uno per processo, con limite di tempo; riassume i falliti.

Senza argomenti li esegue tutti; con dei nomi (o VABS_CI_TESTS="test_a test_b") solo quelli."""
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 120
BUDGET = 30 * 60   # sotto il limite del job CI: meglio un riepilogo parziale che nessun log
# prima di essere ucciso il test scrive dove è fermo (faulthandler)
WRAP = ("import faulthandler,runpy,sys; faulthandler.dump_traceback_later(float(sys.argv[2])); "
        "runpy.run_module(sys.argv[1], run_name='__main__', alter_sys=True)")


def kill_tree(p):
    """Il test e i suoi discendenti: un nipote rimasto vivo non deve fermare il giro."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, timeout=30)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass


def run_one(module, timeout=TIMEOUT, cwd=ROOT):
    """(codice, output). Output su file e non su pipe: una pipe ereditata dai nipoti bloccherebbe la lettura."""
    with tempfile.TemporaryFile() as log:
        cmd = [sys.executable, "-X", "utf8", "-c", WRAP, module, str(max(timeout - 5, timeout * 0.8))]
        # Windows: console propria e nascosta, così un Ctrl+C mandato da un test non raggiunge il runner della CI
        p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             start_new_session=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            rc, note = p.wait(timeout=timeout), ""
        except subprocess.TimeoutExpired:
            rc, note = 124, f"\ntempo scaduto ({timeout} s)"
            kill_tree(p)
        if os.name != "nt":
            kill_tree(p)   # eventuali processi lasciati accesi dal test
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            note += "\nprocesso non terminato"
        log.seek(0)
        return rc, log.read().decode("utf-8", errors="replace") + note


def hidden_failure(out):
    """Una riga «FAIL …», oppure l'ultimo riepilogo X/Y con X diverso da Y."""
    if re.search(r"(?m)^\s*FAIL\b", out):
        return True
    xy = re.findall(r"(?m)^(?:test_\w+: )?(\d+)/(\d+)\b", out)
    return bool(xy) and xy[-1][0] != xy[-1][1]


def only_symlinks(out):
    """Windows senza diritti di amministratore (l'utente normale): ogni errore del file è «WinError 1314» nel creare un link."""
    errors = re.findall(r"(?m)^\w*(?:Error|Exception|Interrupt|Exit)\b.*", out)
    return bool(errors) and all("WinError 1314" in e for e in errors)


def main(names):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # console Windows cp1252: senza, il riepilogo si rompe
    files = [Path(n).stem for n in names] or sorted(f.stem for f in (ROOT / "tests").glob("test_*.py"))
    failed, skipped, start = [], [], time.monotonic()
    for name in files:
        if time.monotonic() - start > BUDGET:
            failed.append(name)
            print(f"NON ESEGUITO (tempo totale finito): {name}", flush=True)
            continue
        print(f"... {name} ({int(time.monotonic() - start)} s)", flush=True)
        rc, out = run_one(f"tests.{name}")
        for line in dict.fromkeys(x for x in out.splitlines() if x.startswith("SALTATO")):
            skipped.append(f"{name}: {line}")
        if not rc and hidden_failure(out):   # fix258: tanti file stampano FAIL ma escono con 0, e la CI era verde lo stesso
            rc = "0, ma con prove fallite"
        if rc and only_symlinks(out):
            skipped.append(f"{name}: SALTATO in parte: l'utente Windows non può creare link simbolici")
            rc = 0
        if rc:
            failed.append(name)
            print(f"FALLITO: {name} (codice {rc})\n" + "\n".join(out.strip().splitlines()[-200:]), flush=True)
    print(f"{len(files) - len(failed)}/{len(files)} file superati")
    if skipped:
        print(f"prove saltate ({len(skipped)}):\n  " + "\n  ".join(skipped))
    if failed:
        print("falliti:", " ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or os.environ.get("VABS_CI_TESTS", "").split()))
