"""fix211: saluto a voce — chiamato a voce V.A.B.S saluta e poi ascolta; con gesto/tasto assistente ascolta subito."""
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
d = Path("vabs/desktop.py").read_text()
check("saluto IT+EN e funzione greet esposta", "async function greet()" in h and "window.vabsGreet = greet" in h and "Agli ordini." in h and "At your service." in h)
check("saluto solo per sveglia/hash/frase, non per assistente/voce", 'const WAKE_SRC = ["sveglia", "hash", "frase"]' in h and 'autoParla("voce")' in h)
check("greet usa say() (poi sayDone riapre il microfono) con rete di sicurezza", "await say(t)" in h and "$(\"#core\").click()" in h.split("async function greet()")[1][:700])
check("desktop: sveglia a freddo e seconda sveglia passano dal saluto", "vabsAutoParla('sveglia')" in d and "window.vabsGreet" in d)
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
