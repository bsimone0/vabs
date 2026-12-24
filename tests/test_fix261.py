"""
tests/test_fix261.py — Windows: un programma messo nella cartella del progetto (`git.exe`) non gira al posto di quello vero.
Uso: python -m tests.test_fix261
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
ok = fail = 0


def check(name: str, cond: bool, extra: object = "") -> None:
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    if not cond:
        print("FAIL", name, extra)


PROVA = """
import os, shutil, subprocess, sys
if sys.argv[2] == "si":
    sys.path.insert(0, sys.argv[1]); import vabs
os.chdir(sys.argv[3])
try:
    r = subprocess.run(["git", "--version"], capture_output=True, text=True)
    print("VERO" if r.stdout.startswith("git version") else "FALSO")
except OSError as e:
    print("FALSO", e)
w = shutil.which("git") or ""
print("WHICH_VERO" if os.path.isabs(w) and os.path.dirname(w).lower() != os.getcwd().lower() else "WHICH_FALSO")
"""

if os.name == "nt" and shutil.which("git"):
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(Path(os.environ["SystemRoot"]) / "System32" / "hostname.exe", Path(d) / "git.exe")
        env = {k: v for k, v in os.environ.items() if k.lower() != "nodefaultcurrentdirectoryinexepath"}
        run = lambda prot: subprocess.run([sys.executable, "-I", "-c", PROVA, str(ROOT), prot, d], env=env,  # noqa: E731
                                          capture_output=True, text=True, timeout=60)
        senza, con = run("no"), run("si")
        print("senza protezione:", senza.stdout.split(), "· con:", con.stdout.split())
        check("git vero anche con un git.exe nel progetto", con.stdout.split()[:1] == ["VERO"], con.stdout + con.stderr)
        check("which non guarda nella cartella corrente", "WHICH_VERO" in con.stdout, con.stdout + con.stderr)
else:
    print("SALTATO: solo Windows")
    prima, w = dict(os.environ), shutil.which
    import vabs  # noqa: F401
    check("fuori da Windows non cambia niente", dict(os.environ) == prima and shutil.which is w)

print(f"test_fix261: {ok}/{ok + fail} {'OK' if not fail else 'KO'}")
sys.exit(1 if fail else 0)
