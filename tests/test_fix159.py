"""test_fix159 — problemi dal telefono fuori casa: spegnimento senza timer, voce muta (403 su /api/tts), Sì/No bloccato."""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix90 import fake  # noqa: E402
from vabs import power  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_spegnimento_senza_timer_attivo():
    run, _ = fake(arm=False)   # systemd-run «riesce» ma il timer non c'è
    res = power.command("", run)
    assert not res["ok"] and not res.get("scheduled") and "NON si spegne" in res["msg"], res
    assert power.command("", fake()[0])["scheduled"]


def test_tts_anche_per_ruolo_voce():
    src = (ROOT / "vabs/webui.py").read_text()
    i = src.index('p == "/api/tts"')
    assert "self.trusted(req)" in src[i:i + 400]


def test_client_confirm_e_voce():
    h = (ROOT / "vabs/web_static/index.html").read_text()
    i = h.index('case "confirm": {')
    blk = h[i:i + 1500]
    assert "disabled = false" in blk and "25000" in blk
    assert "u.onend = u.onerror = finish" in h and "done = true; sayDone();" in h


def test_app_android_scrive_i_cookie_su_disco():
    j = (ROOT / "android/src/it/vabs/app/MainActivity.java").read_text()
    assert "CookieManager.getInstance().flush()" in j and "void onPause()" in j


def test_voce_toggle_usa_impostazione_vera():
    """fix159e: il pulsante «voce normale» per l'admin mandava sempre on:false (role.voice è vero per l'admin)."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "vabs"
    html = (root / "web_static" / "index.html").read_text(encoding="utf-8")
    assert "{on: !role.voice_on}" in html and "{on: !role.voice}" not in html
    assert '"voice_on"' in (root / "webui.py").read_text(encoding="utf-8")


def test_home_senza_logout():
    from pathlib import Path
    html = (Path(__file__).resolve().parent.parent / "vabs" / "web_static" / "index.html").read_text(encoding="utf-8")
    i = html.index('$("#cHome").onclick')
    assert "admin/logout" not in html[i:i + 160]


def test_comandi_pannello_app_e_cartella_tolta():
    from vabs import webui
    names = [c.split()[0] for c, _ in webui.web_rows()]
    for c in ("/telefono", "/dispositivi", "/notifiche", "/consumi", "/esci-admin"):
        assert c in names, c
    assert "/cartella" in names and "/copy" not in names   # fix255: dall'app si può, solo fra le cartelle autorizzate
    html = (ROOT / "vabs/web_static/index.html").read_text()
    for b in ("cPhone", "cDev", "cPush", "cUsage", "cExit"):
        assert f'id="{b}"' in html and b in html[html.index("const APPCMD"):][:200], b


def test_app_android_senza_funzioni_impossibili():
    html = (ROOT / "vabs/web_static/index.html").read_text()
    assert "const NATIVE = !!window.VabsNative" in html
    assert "#cPush{display:none}" in html          # niente Web Push nella WebView
    assert "d.apk && NATIVE" in html               # niente download APK dentro l'app
    assert 'NATIVE && am[1].toLowerCase() === "notifiche"' in html


def main() -> int:
    ok = n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            n += 1
            try:
                f(); ok += 1
            except Exception:
                traceback.print_exc()
    print(f"test_fix159: {ok}/{n}")
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
