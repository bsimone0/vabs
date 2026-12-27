"""fix201: screen_control senza titolo = niente tastiera; titolo Windows; installatore veloce (uv); stile «umano» dell'app web."""
import os
import re
import sys
from pathlib import Path

__import__("tests.stubs")
from vabs import screen

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


# schermo
check("titolo Windows via GetForegroundWindow", "GetForegroundWindow" in screen._PS_TITLE and 'be == "win"' in Path("vabs/screen.py").read_text())
calls = []
old = screen._run
screen._run = lambda argv, **k: (calls.append(argv) or (True, "Finestra X\n"))
screen._powershell = lambda: "powershell"
vero = screen._win_title
check("titolo diretto solo su Windows", isinstance(vero(), str) if os.name == "nt" else vero() is None)   # fix259
screen._win_title = lambda: " Diretto \n"
check("lettura diretta senza PowerShell", screen.active_title("win") == "Diretto" and not calls)
screen._win_title = lambda: None   # ripiego via PowerShell
check("active_title win legge e ripulisce", screen.active_title("win") == "Finestra X" and calls and "-Command" in calls[0])
screen._run = old
check("active_title wayland: vuoto", screen.active_title("wayland") == "")
src = Path("vabs/tools_ext.py").read_text()
check("type/key rifiutati senza titolo", 'a in ("type", "key") and not title' in src and "non scrivo né premo tasti" in src)

# installatore veloce
sh = Path("setup.sh").read_text()
check("setup.sh: fast_install con uv e ripiego pip", "fast_install()" in sh and "uv pip install -q --require-hashes --no-deps" in sh and "pip install ${2:+-q} --require-hashes" in sh)
check("setup.sh: lock dipendenze con fast_install", "fast_install requirements.lock" in sh and "fast_install requirements-app.lock" in sh)
ps = Path("install.ps1").read_text()
check("install.ps1: uv con ripiego pip", "requirements-uv.lock" in ps and "-m uv pip install" in ps and "if (-not $done)" in ps)
lock = Path("requirements-uv.lock").read_text()
check("requirements-uv.lock: uv con hash", re.search(r"^uv==[\d.]+ \\\n\s+--hash=sha256:[0-9a-f]{64}", lock, re.M) is not None)
import lockcheck
check("lockcheck copre uv.lock", not lockcheck.check_structure(Path("requirements-uv.lock")) and "requirements-uv.lock" in Path("lockcheck.py").read_text())
check("aggiorna_lock.sh rigenera uv.lock", "requirements-uv.lock" in Path("aggiorna_lock.sh").read_text())

# stile umano
h = Path("vabs/web_static/index.html").read_text()
check("tavolozze: classico di serie + piatte scelte come la lingua", 'id="thflat" media="not all"' in h and "const THEMES" in h and 'classico: ["Classico", null]' in h and 'id="themes"' in h and "localStorage.vabsTheme" in h)
check("tavolozza umano/carta/notte/bosco", all(x in h for x in ("#d98a5f", "#b8532a", "#6ea8fe", "#7cc68a")) and "prefers-color-scheme" not in h.split('id="thflat"')[1].split("</style>")[0])
check("stati della voce: gli stessi testi in tutte le tavolozze", all(f'"{k}"' in h for k in ("Ti ascolto…", "Elaboro", "Ti rispondo", "Pronto")) and 'id="hstate"' in h and "IN ATTESA" not in h)
src_en = Path("vabs/i18n_en.py").read_text()
check("EN allineato", all(f'"{k}"' in src_en for k in ("Ti ascolto…", "Elaboro", "Ti rispondo", "tocca per parlare", "tocca per fermare", "tocca per parlare ancora", "Pronto", "Ferma")))
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
