"""test_fix168 — lingua web per browser (cookie vabs_lang), scelta con bandiere nella home, catalogo EN della home."""
from __future__ import annotations

import contextvars
import os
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
    from unittest import mock
    keep = {k: os.environ.pop(k, None) for k in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG")}
    try:
        with mock.patch.object(i18n, "_windows_lang", return_value="it"):   # fix259: Windows italiano, senza LANG
            assert i18n._from_locale() == "it"
            os.environ["LANG"] = "de_DE.UTF-8"; assert i18n._from_locale() == "en"   # la variabile, se c'è, vince
    finally:
        os.environ.pop("LANG", None)
        os.environ.update({k: v for k, v in keep.items() if v is not None})
    assert i18n._windows_lang() in (("it", "en") if os.name == "nt" else ("",))
    with mock.patch.object(i18n, "_windows_lang", return_value=""):
        _lingua_dalle_variabili()


def _lingua_dalle_variabili():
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
    assert i18n.from_accept("it-IT,it;q=0.9,en;q=0.8") == "it" and i18n.from_accept("fr-FR") == "fr" and i18n.from_accept("nl-NL") == "en" and i18n.from_accept("") == ""


def test_risposte_dei_modelli_seguono_il_browser():
    """Il task del turno (create_task in handle) eredita la lingua della richiesta; il prompt si rifà a ogni turno."""
    import asyncio

    async def richiesta(code):
        i18n.use(code)
        t = asyncio.get_running_loop().create_task(_turno())
        return await t

    async def _turno():
        await asyncio.sleep(0)
        return i18n.reply_rule()
    os.environ.pop("VABS_LANG", None)
    a = contextvars.copy_context().run(asyncio.run, richiesta("it"))
    b = contextvars.copy_context().run(asyncio.run, richiesta("en"))
    assert "italiano" in a and "italiano" not in b.split("Italian")[0], (a, b)
    assert a != b
    src = (ROOT / "vabs/agent.py").read_text(encoding="utf-8")
    assert "self.ctx.system_prompt = self._system_now(chat=self.is_chat(user_text))" in src and "return self._system_text(chat=chat)" in src   # a ogni turno


def test_altezza_area_visibile():
    assert "height:var(--ah,100dvh)" in HTML and "visualViewport" in HTML and "max-height:min(22dvh,170px)" in HTML


def test_webui_legge_il_cookie():
    src = (ROOT / "vabs/webui.py").read_text(encoding="utf-8")
    assert 'i18n.use(req.cookie("vabs_lang") or i18n.from_accept(' in src


def test_scelta_lingua_con_bandiere():
    assert 'id="langs"' in HTML and 'data-l="en"' in HTML and 'data-l="it"' in HTML and "🇬🇧" not in HTML   # bandiere SVG: le emoji-bandiera non esistono in molti font Linux
    assert "vabs_lang=" in HTML and "SameSite=Lax" in HTML


def test_home_tradotta():
    for k in ("Parla", "Chat", "Code", "Chiedi a V.A.B.S…", "Cosa cambio nel progetto?", "Pronto", "stato e consumi", "a voce: tocca e parla",
              "scrivi: domande, testi, ricerche, foto e file", "lavora sui tuoi progetti e ne cambia i file", "Invia", "💾 salva", "App telefono", "Nuova chat"):
        assert k in WEB and k in HTML, k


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
