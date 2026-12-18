"""test_fix168 — lingua web per browser (cookie vabs_lang), scelta con bandiere nella home, catalogo EN della home."""
from __future__ import annotations

import contextvars
import os
import re
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import i18n  # noqa: E402
from vabs.i18n_en import WEB  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")


def test_lingua_per_richiesta():
    os.environ.pop("VABS_LANG", None)

    def run(code):
        i18n.use(code)
        return i18n.lang()
    assert contextvars.copy_context().run(run, "it") == "it"
    assert contextvars.copy_context().run(run, "en") == "en"
    assert contextvars.copy_context().run(run, "xx") == i18n.lang()   # non valido: ignorato, nessun effetto globale


def test_lingua_di_sistema():
    keep = {k: os.environ.pop(k, None) for k in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG")}
    try:
        assert i18n._from_locale() == i18n.DEFAULT_LANG
        os.environ["LANG"] = "it_IT.UTF-8"; assert i18n._from_locale() == "it"
        os.environ["LANG"] = "de_DE.UTF-8"; assert i18n._from_locale() == "en"
        os.environ["LANG"] = "C.UTF-8"; assert i18n._from_locale() == i18n.DEFAULT_LANG
    finally:
        for k, v in keep.items():
            if v is not None:
                os.environ[k] = v
    assert i18n.from_accept("it-IT,it;q=0.9,en;q=0.8") == "it" and i18n.from_accept("fr-FR") == "en" and i18n.from_accept("") == ""


def test_webui_legge_il_cookie():
    src = (ROOT / "vabs/webui.py").read_text(encoding="utf-8")
    assert 'i18n.use(req.cookie("vabs_lang") or i18n.from_accept(' in src


def test_scelta_lingua_con_bandiere():
    assert 'id="langs"' in HTML and "🇬🇧" in HTML and "🇮🇹" in HTML
    assert "vabs_lang=" in HTML and "SameSite=Lax" in HTML


def test_home_tradotta():
    for k in ("PARLA", "CONTROLLO", "il tuo agente, sul tuo PC", "collegato al tuo PC", "tocca e parla con V.A.B.S",
              "chat, comandi, dispositivi, spegnimento", "➤ Invia", "💾 salva", "📲 app telefono"):
        assert k in WEB, k


if __name__ == "__main__":
    ok = 0
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in ts:
        try:
            t(); ok += 1
        except Exception:
            traceback.print_exc()
    print(f"test_fix168: {ok}/{len(ts)}" + (" OK" if ok == len(ts) else ""))
    sys.exit(0 if ok == len(ts) else 1)
