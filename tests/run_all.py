"""Esegue tutti i test su qualsiasi sistema (CI): uno per processo, con limite di tempo; riassume i falliti."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # console Windows cp1252: senza, il riepilogo si rompe
failed = []
files = sorted((ROOT / "tests").glob("test_*.py"))
for f in files:
    try:
        r = subprocess.run([sys.executable, "-X", "utf8", "-m", f"tests.{f.stem}"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=240, stdin=subprocess.DEVNULL)
        rc, out = r.returncode, (r.stdout + r.stderr)
    except subprocess.TimeoutExpired:
        rc, out = 124, "tempo scaduto"
    if rc:
        failed.append(f.stem)
        print(f"FALLITO: {f.stem}\n" + "\n".join(out.strip().splitlines()[-8:]), flush=True)
print(f"{len(files) - len(failed)}/{len(files)} file superati")
if failed:
    print("falliti:", " ".join(failed))
sys.exit(1 if failed else 0)
