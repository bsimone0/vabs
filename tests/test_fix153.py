"""fix153: app Android sottile (compilata dall'utente): permessi minimi, solo https, chiavi mai nel repository, ponte voce.

Esegui: python -m tests.test_fix153
"""
from __future__ import annotations

import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "android"
NS = "{http://schemas.android.com/apk/res/android}"


def test_manifest_permessi_minimi_e_niente_http():
    m = ET.parse(A / "AndroidManifest.xml").getroot()
    perms = {e.get(NS + "name") for e in m.iter("uses-permission")}
    assert perms == {"android.permission.INTERNET", "android.permission.RECORD_AUDIO", "android.permission.MODIFY_AUDIO_SETTINGS"}, perms
    app = m.find("application")
    assert app.get(NS + "usesCleartextTraffic") == "false" and app.get(NS + "allowBackup") == "false"
    for svc in app.iter("service"):   # i servizi assistente si legano solo con il permesso di sistema
        if svc.get(NS + "name") == ".VabsRecognitionService":
            continue   # stub che rifiuta ogni richiesta (Android non prevede un permesso di sistema per i RecognitionService)
        assert svc.get(NS + "permission") == "android.permission.BIND_VOICE_INTERACTION"


def test_codice_solo_https_e_azioni_con_tocco():
    src = (A / "src/it/vabs/app/MainActivity.java").read_text()
    assert 'equals("https")' in src and "setAllowFileAccess(false)" in src and "MIXED_CONTENT_NEVER_ALLOW" in src
    assert "ACTION_DIAL" in src and "ACTION_CALL" not in src          # compone, non chiama
    assert "CALL_PHONE" not in src and "SEND_SMS" not in src and "READ_CONTACTS" not in src
    assert "origin.equals(originOf(req.getOrigin()))" in src            # microfono solo per l'origine configurata
    sess = (A / "src/it/vabs/app/VabsSession.java").read_text()
    assert "onHandleAssist" in sess and "// volutamente vuoto" in sess   # non legge lo schermo


def test_build_non_mette_chiavi_nel_repository():
    sh = (A / "build.sh").read_text()
    assert ".local/share/vabs}/android" in sh and "vabs.keystore" in sh and "umask 077" in sh
    gi = (ROOT / ".gitignore").read_text()
    assert all(x in gi for x in ("*.keystore", "*.keypass", "*.apk"))
    tracked = subprocess.run(["git", "ls-files", "android"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert not [t for t in tracked if t.endswith((".keystore", ".keypass", ".apk", ".jks"))]


def test_pagina_usa_il_ponte_voce_nativo():
    h = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
    assert "window.VabsNative" in h and "function nativeMic" in h and "window.vabsNative = {" in h
    assert 'if (window.VabsNative) { nativeMic(); return; }' in h


def test_icona_e_indirizzo_nel_pannello():
    root = Path(__file__).resolve().parent.parent
    assert "ic_launcher" in (root / "android/AndroidManifest.xml").read_text()
    assert (root / "android/res/drawable/ic_launcher.xml").is_file()
    h = (root / "vabs/web_static/index.html").read_text()
    assert 'id="phUrl"' in h and "dal 2027" not in h
    # add(cls, html, raw): raw=true mostra i tag come testo → le card con HTML non devono passarlo
    assert "pwaNow" not in h   # fix154c: pulsante «suggerimento» tolto
    assert 'case "device_ask": case "device_new": break;' in h   # niente card in chat, resta la notifica push
    assert 'T("Annulla")}</button></div>`);' in h
    import re as _re
    assert not _re.search(r'add\("card", `[^;]*`, true\);', h), 'card con HTML e raw=true'
    assert "overflow-wrap:anywhere" in h
    assert "flex-wrap:nowrap;overflow-x:auto" in h and 'id="phTok"' in h   # fix154: chips su una riga, token nel pannello


def test_assistente_ha_recognition_service():
    m = (A / "AndroidManifest.xml").read_text()
    x = (A / "res/xml/interaction_service.xml").read_text()
    assert "VabsRecognitionService" in m and "android.speech.RecognitionService" in m
    assert 'android:recognitionService="it.vabs.app.VabsRecognitionService"' in x
    assert "supportsLaunchVoiceAssistFromKeyguard" in x
    assert (A / "src/it/vabs/app/VabsRecognitionService.java").exists()


def test_webview_fidata_solo_origine_completa():
    j = (A / "src/it/vabs/app/MainActivity.java").read_text()
    assert "host.equals" not in j and "getOrigin().getHost()" not in j      # mai il solo nome host
    assert "static String originOf" in j and "getPort()" in j               # schema+host+porta
    assert "RESOURCE_AUDIO_CAPTURE" in j and "req.grant(req.getResources())" not in j   # solo microfono
    assert "shouldInterceptRequest" in j and "403" in j                    # niente iframe/sottorisorse esterne col ponte
    assert j.count("trusted()") >= 3                                       # il ponte controlla la pagina corrente
    m = (A / "AndroidManifest.xml").read_text()
    assert "category.DEFAULT" in m and "@xml/recognition_service" in m
    assert (A / "res/xml/recognition_service.xml").exists()
    assert "frame-src 'none'" in (ROOT / "vabs/webui.py").read_text()          # il ponte è visibile ai frame: la pagina non ne ha
    assert "NON è un riconoscitore" in (A / "README.md").read_text()


def test_icona_web_e_la_v_dell_app():
    """L'icona della PWA è la stessa «V» azzurra dell'app Android (vettoriale), centrata e nella zona sicura."""
    from vabs import webui
    import struct, zlib
    png = webui.icon_png(192)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and webui.icon_png(192) is png      # in cache
    raw = zlib.decompress(b"".join(png[i + 8:i + 8 + struct.unpack(">I", png[i:i + 4])[0]] for i in range(8, len(png)) if png[i + 4:i + 8] == b"IDAT"))
    px = lambda x, y: tuple(raw[y * (192 * 3 + 1) + 1 + x * 3:][:3])
    assert px(2, 2) == (8, 13, 24)                                    # sfondo scuro negli angoli
    assert px(96, 118) == (34, 211, 238)                              # punta della V (azzurro; fix165: V più piccola + «w» sotto)
    assert (webui._V_POLY[0], webui._V_POLY[-1]) == ((30, 32), (48, 82))
    xml = (ROOT / "android/res/drawable/ic_launcher.xml").read_text()
    assert "M30,32 L42,32 L54,68 L66,32 L78,32 L60,82 L48,82 Z" in xml

def test_ponte_non_chiama_webview_dal_thread_del_ponte():
    """Il ponte (saveBegin/saveChunk/saveEnd) gira sul thread JavaBridge: WebView.getUrl() lì lancia un'eccezione e il download falliva.
    trusted() deve usare l'ultimo indirizzo visto quando NON è sul thread dell'interfaccia."""
    src = next(Path(__file__).resolve().parent.parent.glob("android/src/**/MainActivity.java")).read_text()
    i = src.index("private boolean trusted()")
    body = src[i:i + 600]
    assert "getMainLooper" in body and "seenUrl" in body, body
    for hook in ("onPageStarted", "doUpdateVisitedHistory", "onPageFinished"):
        assert hook in src
    assert src.count("seenUrl = ") >= 3

def test_badge_notifiche_e_trasparente():
    """La barra di stato di Android usa solo il canale alfa: il badge deve essere RGBA con sfondo trasparente (non un quadrato pieno)."""
    import zlib
    from vabs import webui
    b = webui.badge_png(96)
    assert b[:8] == b"\x89PNG\r\n\x1a\n" and b[25] == 6, "serve colore RGBA (tipo 6)"
    raw = zlib.decompress(b[b.index(b"IDAT") + 4:b.index(b"IEND") - 8])
    st = 96 * 4 + 1
    al = [raw[y * st + 1 + x * 4 + 3] for y in range(96) for x in range(96)]
    assert al[0] == 0 and al[-1] == 0, "gli angoli devono essere trasparenti"
    assert 0.03 < sum(a > 0 for a in al) / len(al) < 0.35, "la «V» occupa solo una parte"
    sw = (Path(webui.__file__).parent / "web_static" / "sw.js").read_text()
    assert 'badge: "/badge-96.png"' in sw and 'badge: "/icon-192.png"' not in sw


def test_fix232_schermate_android_anche_in_inglese():
    """Emulatore in inglese: la schermata di collegamento era solo in italiano."""
    import re
    j = next(Path(__file__).resolve().parent.parent.glob("android/src/**/MainActivity.java")).read_text()
    shown = re.findall(r"(?:makeText\([^,]+,|setText\(|askAddress\()\s*(.*)", j)
    assert shown and 'getLanguage()) ? it : en' in j
    for code in shown:
        if re.search(r'"[^"]*[a-zà-ù]{3} [a-zà-ù]', code):
            assert "tr(" in code, code[:120]


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix153: {ok}/{len(ts)} OK")
