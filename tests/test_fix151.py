"""fix151: app sul telefono = PWA installabile (banner, ?voce=1, «Condividi → V.A.B.S») + download admin-only dell'APK compilato dall'utente.

Esegui: python -m tests.test_fix151
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_fix20 import make  # noqa: E402
from vabs import webui  # noqa: E402

WS = ROOT / "vabs" / "web_static"


def test_manifest_condividi_e_scorciatoia_voce():
    m = json.loads((WS / "manifest.json").read_text())
    st = m["share_target"]
    assert st["method"] == "GET" and st["action"] == "/" and set(st["params"]) == {"title", "text", "url"}
    assert any(s["url"] == "/?voce=1" for s in m["shortcuts"])
    assert m["display"] == "standalone"


def test_pagina_banner_voce_e_condivisione():
    h = (WS / "index.html").read_text(encoding="utf-8")
    for k in ("beforeinstallprompt", "installHint", 'q.get("voce") === "1"', 'q.get("text")', 'id="cPhone"', "/api/telefono"):
        assert k in h, k
    assert 'q.get("voce") === "1") autoParla(' in h and "function autoParla(" in h
    # la condivisione NON invia da sola: riempie solo la casella
    seg = h[h.index("«Condividi → V.A.B.S» riempie"):h.index("$(\"#cPhone\").onclick")]
    assert "send(" not in seg


def test_privacy_dichiara_audio_del_browser():
    p = (WS / "privacy.html").read_text(encoding="utf-8")
    assert "riconoscimento vocale" in p and "speech recognition" in p


def test_apk_solo_admin_e_solo_se_compilato_dall_utente():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv, _ = make()
            srv.data = Path(d)
            anon = webui.Request("GET", "/api/telefono", {}, b"")
            st, _, _ = await srv.handle(anon)
            assert st.startswith("401") or st.startswith("403"), st
            tok = srv.new_session()
            req = lambda path: webui.Request("GET", path, {"cookie": "vabs_s=" + tok}, b"")   # noqa: E731
            st, _, out = await srv.handle(req("/api/telefono"))
            if st.startswith("200"):   # admin (test: tutti admin senza admin.json)... con data impostata resta ospite
                assert json.loads(out)["apk"] is False
            st, _, _ = await srv.handle(req("/api/telefono/apk"))
            assert not st.startswith("200")
    asyncio.run(go())


def test_telefono_serve_apk_con_hash_e_rifiuta_file_enormi():
    srv, _ = make()
    with tempfile.TemporaryDirectory() as d:
        srv.data = Path(d)
        assert json.loads(srv._telefono(False)[2])["apk"] is False
        assert srv._telefono(True)[0].startswith("404")
        (Path(d) / "android").mkdir()
        apk = Path(d) / "android" / "vabs.apk"
        apk.write_bytes(b"PK\x03\x04apk")
        info = json.loads(srv._telefono(False)[2])
        assert info["apk"] and info["sha256"] == hashlib.sha256(b"PK\x03\x04apk").hexdigest()
        st, h, body = srv._telefono(True)
        assert st.startswith("200") and h["Content-Type"] == "application/vnd.android.package-archive" and body.fh.read() == b"PK\x03\x04apk" and body.size == 7
        old = webui.Server.APK_MAX if hasattr(webui, "Server") else None
        srv.APK_MAX = 3
        assert srv._telefono(True)[0].startswith("404")
        assert old is None or old > 3


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix151: {ok}/{len(ts)} OK")
