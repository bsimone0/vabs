"""fix208: app Android: onDestroy pulisce ponte/executor/download; tetto sul totale dei byte salvati.

Esegui: python -m tests.test_fix208
"""
from __future__ import annotations

import re
from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / "android/src/it/vabs/app/MainActivity.java").read_text()


def _body(sig: str, n: int = 1500) -> str:
    return SRC[SRC.index(sig):][:n]


def test_ondestroy_chiude_ponte_executor_download_webview():
    b = _body("protected void onDestroy()")
    for k in ("nativePort.close()", "setWebMessageCallback(null)", "io.shutdownNow()", "discardDownload()",
              "web.destroy()", "removeView(web)", "rec.destroy()"):
        assert k in b, k


def test_discard_download_toglie_la_voce_parziale():
    b = _body("private synchronized void discardDownload()", 600)
    assert "dlOut.close()" in b and "getContentResolver().delete(dlUri" in b and "dlBytes = 0" in b


def test_tetto_totale_download():
    assert re.search(r"MAX_DOWNLOAD\s*=\s*600L\s*\*\s*1024\s*\*\s*1024", SRC)
    b = _body("private synchronized boolean saveChunk", 1200)
    assert "dlBytes + raw.length > MAX_DOWNLOAD" in b and "saveEnd(false)" in b and "dlBytes += raw.length" in b


def test_salvataggi_sincronizzati_con_ondestroy():
    for f in ("saveBegin", "saveChunk", "saveEnd"):
        assert f"private synchronized boolean {f}(" in SRC, f


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix208: {ok}/{len(ts)} OK")
