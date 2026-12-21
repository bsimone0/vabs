"""fix219: un solo scaricamento voci per lingua; «t» isolata non è un «no»."""
import sys
import threading
from pathlib import Path

from tests import stubs  # noqa: F401
from vabs import tts

ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    if not cond:
        print("KO:", name)


go, calls = threading.Event(), []
old = (tts._installed, tts.missing, tts.ensure)
tts._installed, tts.missing = lambda: True, lambda lang: ["x"]
tts.ensure = lambda lang: (calls.append(lang), go.wait(5), [])[2]
try:
    first, second = tts.ensure_background("es"), tts.ensure_background("es")
    check("secondo scaricamento rifiutato", first and not second)
    go.set()
    for t in threading.enumerate():
        if t.name == "vabs-voices":
            t.join(5)
    check("finito: si può riprovare", tts.ensure_background("es") and len(calls) >= 1)
finally:
    tts._installed, tts.missing, tts.ensure = old
check("«t» isolata non annulla", '"don", "abort"' in Path("vabs/web_static/index.html").read_text(encoding="utf-8"))
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
