"""fix146: ospiti: accettazione 18+ lato server, allowlist per ID esatto, cartella ospite cancellata, web_ok, pagina privacy.

Esegui: python -m tests.test_fix146
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_step11 import env  # noqa: E402
from vabs import devices, llm_router, provider_terms, webui  # noqa: E402


def test_allowlist_id_esatto():
    ex = provider_terms.guest_exclusions(["groq", "openrouter"])
    assert "allow:openai/gpt-oss-120b" in ex and "allow:nvidia/nemotron-3-ultra-550b-a55b:free" not in ex
    with env() as e:
        tok = llm_router.EXCLUDE.set(ex)
        try:
            seen = set()
            for _ in range(30):
                g = e.router._pick("smart", 100, seen, False)
                if g is None:
                    break
                seen.add(id(g))
                assert g.model in provider_terms.guest_models(), g.model
        finally:
            llm_router.EXCLUDE.reset(tok)


def test_modelli_extra_del_proprietario(monkeypatch=None):
    import os
    os.environ["VABS_GUEST_MODELS"] = "vendor/mio-modello:free"
    try:
        assert "allow:vendor/mio-modello:free" in provider_terms.guest_exclusions([])
    finally:
        del os.environ["VABS_GUEST_MODELS"]


def test_ack_dispositivo_e_purge_cartella():
    with tempfile.TemporaryDirectory() as d:
        data = Path(d)
        did, _ = devices.touch(data, "", "UA-test")
        assert not devices.guest_acked(data, did)
        assert devices.set_guest_ack(data, did) and devices.guest_acked(data, did)

        async def go():
            hub = webui.Hub()
            g = webui.GuestChats(hub, None, lambda s: s)
            g.guest_root = data / "guest"
            (data / "guest" / did).mkdir(parents=True)
            (data / "guest" / did / "x").write_text("1")
            g.purge(did)
            assert not (data / "guest" / did).exists()
            (data / "guest" / "altro").mkdir()
            g.purge("../guest")   # id non valido: non tocca nulla
            assert (data / "guest" / "altro").exists()
        asyncio.run(go())


def test_codice_e_pagine():
    w = (ROOT / "vabs/webui.py").read_text()
    assert "/api/guest/ack" in w and "guest_acked" in w and "tb.web_ok = True" in w and '"privacy.html"' in w
    assert (ROOT / "vabs/web_static/privacy.html").exists()
    assert "showAck" in (ROOT / "vabs/web_static/index.html").read_text()


def test_marca_ai_negli_eventi_e_ci():
    hub = webui.Hub()
    hub.push("text", delta="ciao")
    hub.push("notice", text="x")
    assert hub.events[0].get("ai_generated") is True and "ai_generated" not in hub.events[1]
    assert (ROOT / ".github/workflows/tests.yml").exists()


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(f"test_fix146: {n}/5 OK")
