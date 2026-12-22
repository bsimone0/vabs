"""Prova di avvio VERO (non stub) per la CI: controlli d'integrità, diagnostica, app web su 127.0.0.1 che risponde.

Non è un test_*: la lancia cross.yml dopo la suite. Non usa rete esterna né chiavi."""
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8791


def main() -> int:
    for s in (sys.stdout, sys.stderr):   # console Windows cp1252: «→» non deve fermare la prova
        s.reconfigure(encoding="utf-8", errors="replace")
    tmp = Path(tempfile.mkdtemp(prefix="vabs-smoke-"))
    env = {**os.environ, "XDG_DATA_HOME": str(tmp / "data"), "LOCALAPPDATA": str(tmp / "data"), "PYTHONUTF8": "1", "VABS_OFFLINE": "1",
           "OPENROUTER_API_KEY": "sk-or-finta-solo-per-la-prova-di-avvio"}   # mai usata: rete spenta
    work = tmp / "lavoro"
    work.mkdir()
    bad = []

    def run(*args: str) -> int:
        r = subprocess.run([sys.executable, str(ROOT / "main.py"), *args], env=env, cwd=work, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        print(f"== {' '.join(args)} → {r.returncode}\n{(r.stdout + r.stderr)[-3000:]}", flush=True)
        return r.returncode

    if run("--controlli") != 0:
        bad.append("controlli d'integrità")
    if run("--diagnostica") not in (0, 1):   # 1 = avvisi (nessuna chiave in CI)
        bad.append("diagnostica")
    with open(tmp / "web.log", "w+", encoding="utf-8", errors="replace") as log:
        web = subprocess.Popen([sys.executable, str(ROOT / "main.py"), "--web", "--web-port", str(PORT), "--dir", str(work)],
                               env=env, cwd=work, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        status = None
        try:
            for _ in range(60):
                try:
                    status = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=2).status
                except urllib.error.HTTPError as e:
                    status = e.code
                except OSError:
                    time.sleep(1)
                    continue
                break
        finally:
            web.kill()
            web.wait(timeout=20)
        log.seek(0)
        print(f"== web → {status}\n{log.read()[-2000:]}", flush=True)
    if status not in (200, 302, 401, 403):
        bad.append("app web")
    if sys.platform == "darwin":
        from vabs import sandbox_os
        ok = sandbox_os.mac_available()
        print(f"gabbia macOS (prova vera): {ok} {sandbox_os.why_not()}", flush=True)
        if not ok:
            bad.append("gabbia macOS")
    if os.name == "nt":
        from vabs import attachments, sandbox_os
        print("cartelle utente vere:", sorted(attachments.real_dirs()), flush=True)
        print(f"integrità bassa: {sandbox_os.win_available(work)} {sandbox_os.why_not()}", flush=True)
    print("SMOKE:", "OK" if not bad else "FALLITO: " + ", ".join(bad), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    sys.exit(main())
