"""fix207: PARLA parte da solo — un unico ingresso autoParla (?voce=1, #ascolta, assistente Android, frase «agente svegliati» sulla home)."""
import sys
from pathlib import Path

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


h = Path("vabs/web_static/index.html").read_text()
j = Path("android/src/it/vabs/app/MainActivity.java").read_text()
check("funzione unica autoParla esposta come window.vabsAutoParla", "function autoParla(" in h and "window.vabsAutoParla = autoParla" in h)
check("?voce=1 entra in PARLA (non solo nel microfono della chat)", 'q.get("voce") === "1") autoParla(' in h)
check("#ascolta usa autoParla", 'autoParla("hash")' in h)
check("frase di sveglia sulla home entra in PARLA", 'autoParla("frase")' in h)
check("autoParla rispetta il ruolo voce e non parte se si parla/elabora", "!role.voice" in h.split("function autoParla(")[1][:600] and "!busy && !speaking()" in h)
check("interruttore opt-in sulla home solo dove c'e il riconoscimento continuo", 'id="gWake"' in h and "!SR || !window.isSecureContext || NATIVE || DESKTOP_APP" in h)
check("android: onNewIntent chiama vabsAutoParla", "window.vabsAutoParla('assistente')" in j)
check("android: avvio a freddo = ?voce=1", 'url + "?voce=1"' in j)
check("suggerimento «agente svegliati» solo dove il riconoscimento continuo esiste", h.count("((wakeOn || hudOn) && SR ? `") == 2)
check("autoParla: ruolo riletto prima di decidere, blocco fino a fine tentativo (revisione AI)", "await loadRole()" in h.split("function autoParla(")[1][:900] and "autoParlaOn = false; }, 900)" in h)
check("wakeStart non ascolta senza permesso voce", "!online || !role.voice || document.hidden" in h)
from vabs import i18n_en
check("EN: etichetta interruttore", "👂 Ascolta la frase di avvio" in i18n_en.WEB)
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
