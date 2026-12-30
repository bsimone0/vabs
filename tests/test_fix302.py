"""fix302, dal telefono vero: in una chat nuova la richiesta passava per una riga della memoria e non veniva eseguita. Avvio: python -m tests.test_fix302"""
from __future__ import annotations

import subprocess
import sys
import traceback
from pathlib import Path

from tests.test_fix288 import _spy, _web
from tests.test_step11 import env, run
from vabs import agent


def _arriva(memoria: str) -> str:
    """Il testo che il cervello riceve davvero, con o senza appunti davanti."""
    from types import SimpleNamespace
    visti = []
    with env() as e:
        w = _spy(_web(e)); run(w.kind("chat"))

        async def ask(prompt, *a, **k): visti.append(prompt); raise KeyboardInterrupt
        w.ag.core = SimpleNamespace(ask=ask, keeps=lambda *_: True); w.ag._memory_text = lambda *_: memoria
        w.ag._show_claude = lambda *a: None
        try: run(w.ag._via_core("Fammi una tabella"))
        except KeyboardInterrupt: pass
    return visti[0]


def test_la_richiesta_e_distinta_dagli_appunti():
    t = _arriva("- appunto vecchio"); assert "appunto vecchio" in t and t.endswith(f"\n\n{agent.USER_SAYS}\nFammi una tabella") and t.count("Fammi una tabella") == 1, t


def test_app_android_toglie_la_tastiera_una_volta_sola():
    j = (Path(__file__).parent.parent / "android/src/it/vabs/app/MainActivity.java").read_text(encoding="utf-8")
    assert "setContentView(framed(web))" in j and "web.setOnApplyWindowInsetsListener" not in j   # sul S23 togliere la misura alla sola WebView lasciava la casella sotto la tastiera
    assert "b.setPadding(0, 0, 0, kb)" in j and "setInsets(ime, android.graphics.Insets.NONE)" in j


PAGINA = (Path(__file__).parent.parent / "vabs/web_static/index.html").read_text(encoding="utf-8")


def test_riga_del_turno_nascosta_in_ogni_lingua_ma_i_limiti_no():
    """In cinese, riaprendo la chat, si leggeva «[Turn 1/10]»: il filtro conosceva solo «Turno»."""
    js = "\n".join(x for x in PAGINA.splitlines() if x.startswith(("const META_RX", "const WARN_RX", "function isMeta")))
    nascoste, visibili = ["[Turno 1/10]", "[Turn 1/10]"], ["[Turn 11/10] limit reached: type /clear", "[Turn 8/10] ⚠ the chat is about to reach the limit", "Turn on the lamp"]
    out = subprocess.run(["node", "-e", js + "\nconsole.log(process.argv.slice(1).map(isMeta).join())", *nascoste, *visibili], capture_output=True, text=True, timeout=20).stdout.strip()
    assert out == "true,true,false,false,false", out


def test_in_arabo_i_testi_partono_da_destra():
    fissi = [x[:80] for x in PAGINA.splitlines() if "text-align:left" in x and "[dir=rtl] :is(pre,code)" not in x]
    assert not fissi and 'content:"·";margin-inline-end' in PAGINA, fissi   # solo il codice resta da sinistra


if __name__ == "__main__":
    ok, tests = 0, [(k, f) for k, f in sorted(globals().items()) if k.startswith("test_") and callable(f)]
    for k, f in tests:
        try: f(); ok += 1; print("  PASS ", k)
        except Exception as e: traceback.print_exc(); print("  FAIL ", k, type(e).__name__, str(e)[:300])  # noqa: BLE001
    print(f"test_fix302: {ok}/{len(tests)} OK"); sys.exit(ok != len(tests))
