"""fix199 (audit 2026-12-21): sandbox fail-closed oltre MAX_WALK, ponte vocale con origine, log voce senza testo e 0600, saveEnd trusted()."""
import stat
import sys
import tempfile
from pathlib import Path

__import__("tests.stubs")  # noqa: F401
from vabs import desktop, sandbox
from vabs.agentignore import AgentIgnore
from tests import posix_mode   # noqa: E402

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


root = Path(tempfile.mkdtemp())
for i in range(5):
    (root / f"d{i}").mkdir()
    for j in range(5):
        (root / f"d{i}" / f"f{j}.txt").write_text("x")
(root / ".agentignore").write_text("d4/segreto.txt\n")
guard = AgentIgnore(root)

# C1: oltre il limite -> eccezione, non protezione parziale
old = sandbox.MAX_WALK
sandbox.MAX_WALK = 10
try:
    try:
        sandbox.masks(root, guard)
        check("masks oltre il limite solleva", False)
    except sandbox.SandboxIncomplete as e:
        check("masks oltre il limite solleva", "troppo grande" in str(e))
    r = sandbox.run("echo ciao", root, guard)
    check("run(): 126 senza eseguire", r[0] == 126)
finally:
    sandbox.MAX_WALK = old
src = Path("vabs/tools.py").read_text()
check("tools.py cattura SandboxIncomplete", "except sandbox.SandboxIncomplete" in src)

# I1: ponte vocale con controllo origine (sorgente)
d = Path("vabs/desktop.py").read_text()
check("ponte: allowed obbligatorio", "allowed is None or not allowed(view.get_uri()" in d)
check("ponte: passato trusted_uri", "allowed=trusted_uri" in d)

# I2: log voce senza testo, 0600/0700
check("niente testo riconosciuto nel log", "fine ascolto: {text!r}" not in d)
lr = Path(tempfile.mkdtemp())
desktop._log_app(lr, "prova")
f = lr / "logs" / "desktop-app.log"
check("log 0600", posix_mode(f, 0o600) == 0o600)
check("cartella 0700", posix_mode((lr / "logs"), 0o700) == 0o700)
f.write_text("x" * 600_000)
desktop._log_app(lr, "dopo")
check("rotazione", (lr / "logs" / "desktop-app.log.1").exists() and f.stat().st_size < 1000)

# I4: saveEnd verifica trusted()
j = Path("android/src/it/vabs/app/MainActivity.java").read_text()
i = j.index("private synchronized boolean saveEnd")
check("saveEnd con trusted()", "trusted()" in j[i:i + 400])

# SHA1 non di sicurezza
for p in ("triage", "undo", "watcher", "webui"):
    check(f"{p}: sha1 usedforsecurity=False", "sha1(" in (s := Path(f"vabs/{p}.py").read_text()) and "usedforsecurity=False" in s)

print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
