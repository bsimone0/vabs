"""fix303: nell'app Android legge il telefono quando il PC non ha una voce (cinese, hindi). Avvio: python -m tests.test_fix303"""
from __future__ import annotations

import re
import subprocess
import sys
import traceback
from pathlib import Path

QUI = Path(__file__).parent.parent
PAGINA = (QUI / "vabs/web_static/index.html").read_text(encoding="utf-8")
JAVA = (QUI / "android/src/it/vabs/app/MainActivity.java").read_text(encoding="utf-8")


def _pagina(prova: str, ua: str = "Android; wv)") -> str:
    """Il ponte vero della pagina, con un'app finta dall'altra parte."""
    ponte = re.search(r'^if \(/; wv.*?^\}\)\(\);', PAGINA, re.S | re.M).group(0)
    js = f"""globalThis.window = globalThis; window.top = window; Object.defineProperty(globalThis, "navigator", {{value: {{userAgent: "{ua}"}}}});
let onmsg, hudOn = false; const detto = [], eventi = []; globalThis.addEventListener = (n, f) => onmsg = f;
function stopTalk() {{ eventi.push("stopTalk"); }} function hudState() {{ eventi.push("hud"); }}
{ponte}
const port = {{postMessage: m => detto.push(JSON.parse(m))}}; onmsg({{data: "vabs-port", ports: [port]}}); const app = o => port.onmessage({{data: JSON.stringify(o)}});
const frase = t => {{ const u = new SpeechSynthesisUtterance(t); u.lang = "zh-CN"; for (const e of ["start", "end", "error"]) u["on" + e] = () => eventi.push(t + ":" + e); speechSynthesis.speak(u); return u; }};
{prova}"""
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr[-600:]
    return r.stdout.strip()


def test_app_vecchia_resta_senza_voce():
    assert _pagina('console.log("speechSynthesis" in window)') == "false"


def test_legge_e_dice_quando_ha_finito():
    out = _pagina('app({tts: true}); frase("月球"); app({say: 1, e: "start"}); const s = speechSynthesis.speaking; app({say: 1, e: "end"}); console.log(JSON.stringify([detto, eventi, s, speechSynthesis.speaking]))')
    assert out == '[[{"a":"say","i":1,"t":"月球","l":"zh-CN"}],["月球:start","月球:end"],true,false]', out


def test_ferma_e_risposte_in_ritardo():
    out = _pagina('app({tts: true}); frase("a"); speechSynthesis.cancel(); frase("b"); app({say: 1, e: "end"}); setTimeout(() => console.log(JSON.stringify([detto.map(x => x.a), eventi, speechSynthesis.speaking])), 20)')
    assert out == '[["say","hush","say"],["a:error"],true]', out


def test_telefonata_ferma_tutto():
    out = _pagina('app({tts: true}); frase("a"); app({say: 1, e: "stop"}); console.log(JSON.stringify([eventi, speechSynthesis.speaking]))')
    assert out == '[["stopTalk","a:error"],false]', out
    out = _pagina('hudOn = true; app({tts: true}); frase("a"); app({say: 1, e: "stop"}); console.log(JSON.stringify(eventi))')
    assert out == '["stopTalk","hud"]', out   # in Parla il microfono non si riapre da solo


def test_mai_una_voce_di_rete():
    """Una voce di rete manderebbe il testo della risposta fuori dal telefono."""
    assert "!v.isNetworkConnectionRequired()" in JAVA and "KEY_FEATURE_NOT_INSTALLED" in JAVA and "ttsReady && installedVoice(loc)" in JAVA
    assert not re.search(r'Log\.\w\([^\n]*\btext\b', JAVA)   # il testo non finisce nei registri del telefono
    assert "android.intent.action.TTS_SERVICE" in (QUI / "android/AndroidManifest.xml").read_text(encoding="utf-8")


def test_pulsante_chiudi_tradotto():
    from vabs import i18n_en, i18n_web, i18n_world
    assert "Chiudi" in i18n_en.WEB and all("Chiudi" in c for c in (i18n_web.ES, i18n_web.FR, i18n_web.DE, i18n_web.PT, *i18n_world.CATALOGS.values()))


if __name__ == "__main__":
    ok, tests = 0, [(k, f) for k, f in sorted(globals().items()) if k.startswith("test_") and callable(f)]
    for k, f in tests:
        try: f(); ok += 1; print("  PASS ", k)
        except Exception as e: traceback.print_exc(); print("  FAIL ", k, type(e).__name__, str(e)[:300])  # noqa: BLE001
    print(f"test_fix303: {ok}/{len(tests)} OK"); sys.exit(ok != len(tests))
