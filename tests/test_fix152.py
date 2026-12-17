"""fix152: azioni sul telefono (chiamata/SMS/mappa): validate dal PC, eseguite SOLO dal tocco dell'utente.

Esegui: python -m tests.test_fix152
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vabs import phone_actions as pa  # noqa: E402
from vabs.tools import GUEST_TOOLS, TOOL_SCHEMAS  # noqa: E402
from vabs.webui import Hub, WebUI  # noqa: E402


def test_validazione_numeri_e_tipi():
    assert pa.build("call", "+39 333 123 4567")[2]["number"] == "+393331234567"
    for bad in ("", "abc", "javascript:alert(1)", "+39+333", "12", "1234567890123456", "tel:123", "333;rm"):
        assert not pa.build("call", bad)[0], bad
    for kind in ("intent", "open_url", "", "CALL; x", "alarm"):
        assert not pa.build(kind, "+393331234567")[0], kind
    assert pa.build("CALL", "3331234567")[0]


def test_sms_e_mappa_limiti():
    ok, _, a = pa.build("sms", "+393331234567", "ciao\x00 Marco")
    assert ok and a["text"] == "ciao Marco"
    assert not pa.build("sms", "+393331234567", "")[0]
    assert not pa.build("sms", "+393331234567", "x" * 501)[0]
    assert pa.build("map", query="Via Roma 1, Milano")[0]
    assert not pa.build("map", query="")[0] and not pa.build("map", query="y" * 201)[0]


def test_ospiti_e_voce_non_possono():
    assert "phone_action" not in GUEST_TOOLS
    assert any(t["function"]["name"] == "phone_action" for t in TOOL_SCHEMAS)
    hub = Hub()
    ui = WebUI(hub)
    assert ui.phone_action({"kind": "call", "number": "+393331234567", "label": "Chiama"}) is True
    assert hub.events[-1]["type"] == "phone_action" and "ai_generated" not in hub.events[-1]
    n = len(hub.events)
    ui.deny_confirms = True   # turno chiesto dall'ingresso voce
    assert ui.phone_action({"kind": "call", "number": "+393331234567", "label": "Chiama"}) is False
    assert len(hub.events) == n


def test_strumento_usa_la_callback_e_rifiuta_senza_telefono():
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        tb = ToolBox(d, AgentIgnore(d), lambda *a, **k: True, data=d)
        r = asyncio.run(tb.execute("phone_action", {"kind": "call", "number": "+393331234567"}))
        assert not r.ok and "nessun telefono" in r.text
        got = []
        tb.phone = lambda act: got.append(act) or True
        r = asyncio.run(tb.execute("phone_action", {"kind": "call", "number": "+393331234567"}))
        assert r.ok and got and got[0]["kind"] == "call" and "non dire che è fatto" in r.text
        r = asyncio.run(tb.execute("phone_action", {"kind": "sms", "number": "xx", "text": "a"}))
        assert not r.ok
        tb.guest = True
        r = asyncio.run(tb.execute("phone_action", {"kind": "call", "number": "+393331234567"}))
        assert not r.ok and "ACCESSO NEGATO" in r.text


def test_pagina_solo_schemi_fissi_e_tocco():
    h = (ROOT / "vabs" / "web_static" / "index.html").read_text(encoding="utf-8")
    seg = h[h.index('case "phone_action"'):h.index('case "user": aiEl = null')]
    assert "/^(call|sms|map)$/" in seg and "e.kind" not in seg and "if (replay" in seg
    assert 'location.href = uri' in seg and seg.count("location.href") == 1
    assert "intent:" not in seg and "http" not in seg


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix152: {ok}/{len(ts)} OK")
