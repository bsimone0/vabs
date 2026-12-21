"""fix218: avvisi mai nascosti sotto ⓘ, memoria Apple Silicon per Ollama, cartella di lavoro della sveglia."""
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from tests import stubs  # noqa: F401
from vabs import local_models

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
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
