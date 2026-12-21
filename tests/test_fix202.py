"""fix202: screen_control — dopo il Sì/No, per tastiera il titolo della finestra deve esistere ed essere QUELLO mostrato; lock uv senza percorsi locali."""
import asyncio
import re
import sys
import tempfile
from pathlib import Path

__import__("tests.stubs")
from tests.test_fix182 import Sim, env, toolbox
from vabs import screen

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


def run(args, titles):
    """Esegue screen_control con la sequenza di titoli letti (prima della conferma, dopo la conferma)."""
    seq = list(titles)
    orig = screen.active_title
    screen.active_title = lambda be: seq.pop(0) if len(seq) > 1 else seq[0]
    asked = []

    async def si(*a, **k):
        asked.append(a)
        return True
    try:
        with tempfile.TemporaryDirectory() as d, env(VABS_SCREEN="on", DISPLAY=":0", XDG_SESSION_TYPE="x11", WAYLAND_DISPLAY=None), Sim():
            return asyncio.run(toolbox(d, si).execute("screen_control", args)), asked
    finally:
        screen.active_title = orig


r, _ = run({"action": "type", "text": "ciao"}, ["Terminale", "Terminale"])
check("stesso titolo: scrive", r.ok)
r, _ = run({"action": "type", "text": "ciao"}, ["Terminale", "Browser"])
check("titolo cambiato dopo la conferma: rifiutato", not r.ok and r.refused and "cambiata" in r.text)
r, _ = run({"action": "key", "key": "enter"}, ["Terminale", ""])
check("titolo non più leggibile dopo la conferma: rifiutato", not r.ok and r.refused)
r, _ = run({"action": "type", "text": "ciao"}, ["Terminale", "Accedi — password"])
check("diventa sensibile: rifiutato", not r.ok and r.refused and "password" in r.text)
r, _ = run({"action": "click", "x": 0.5, "y": 0.5}, ["Terminale", "Browser"])
check("mouse: cambio di finestra non sensibile ammesso", r.ok)

# lock uv: nessun percorso locale, un solo mktemp con trap
lock = Path("requirements-uv.lock").read_text()
check("uv.lock senza percorsi locali", "/tmp" not in lock and "# via" not in lock and "claude" not in lock)
sh = Path("aggiorna_lock.sh").read_text()
check("aggiorna_lock.sh: una cartella temporanea tolta con trap", sh.count("mktemp -d") == 1 and "trap 'rm -rf" in sh)
check("uv.lock ancora con hash", re.search(r"^uv==[\d.]+ \\\n\s+--hash=sha256:[0-9a-f]{64}", lock, re.M) is not None)
ps = Path("install.ps1").read_text()
h2 = Path("vabs/web_static/index.html").read_text()
check("install.ps1: anche requirements-app.lock prova uv", "$appDone" in ps and ps.count("-m uv pip install") >= 2)
check("desktop: il log del backend non resta aperto nel genitore", 'with open(logs / "desktop-backend.log", "ab") as log' in Path("vabs/desktop.py").read_text())
check("install.ps1: dichiara ffmpeg/modello voce fuori dall'hash", "senza hash nostro" in ps)
j = Path("android/src/it/vabs/app/MainActivity.java").read_text()
check("android: niente addJavascriptInterface, porta solo al frame principale", "web.addJavascriptInterface(" not in j and "postWebMessage" in j and "createWebMessageChannel" in j and "origin.equals(originOf(Uri.parse(String.valueOf(url))))" in j)
check("android: messaggi solo se trusted()", "!trusted()" in j.split("private void onPortMessage")[1][:200])
check("pagina: stub VabsNative via MessagePort solo nel frame principale", 'window !== window.top' in h2 and "await VabsNative.saveBegin" in h2)
check("voce Android: pause di silenzio piu lunghe e nuovo tentativo su no-speech", "SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS" in j and "nativeTries" in h2 and "/^no-speech$/.test(nativeErr)" in h2)
check("android: saveBegin toglie la voce MediaStore se fallisce", j.split("private synchronized boolean saveBegin")[1].split("private synchronized boolean saveChunk")[0].count("saveEnd(false)") >= 3)
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
