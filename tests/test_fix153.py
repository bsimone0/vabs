"""fix153: app Android sottile (compilata dall'utente): permessi minimi, solo https, chiavi mai nel repository, ponte voce.

Esegui: python -m tests.test_fix153
"""
from __future__ import annotations

import subprocess
import sys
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
        assert svc.get(NS + "permission") == "android.permission.BIND_VOICE_INTERACTION"


def test_codice_solo_https_e_azioni_con_tocco():
    src = (A / "src/it/vabs/app/MainActivity.java").read_text()
    assert 'equals("https")' in src and "setAllowFileAccess(false)" in src and "MIXED_CONTENT_NEVER_ALLOW" in src
    assert "ACTION_DIAL" in src and "ACTION_CALL" not in src          # compone, non chiama
    assert "CALL_PHONE" not in src and "SEND_SMS" not in src and "READ_CONTACTS" not in src
    assert "host.equals(req.getOrigin().getHost())" in src            # microfono solo per l'indirizzo configurato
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


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix153: {ok}/{len(ts)} OK")
