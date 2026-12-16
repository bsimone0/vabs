"""fix148: informativa ospiti dichiara ricerca web (DuckDuckGo/SearXNG) e lettura pagine.

Esegui: python -m tests.test_fix148
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_html():
    s = (ROOT / "vabs/web_static/privacy.html").read_text()
    assert "Ricerca web" in s and "DuckDuckGo" in s and "SearXNG" in s


def test_md():
    for f in ("PRIVACY.md", "PRIVACY.it.md"):
        p = ROOT / "pubblico" / f
        p = p if p.exists() else ROOT / f   # nella copia pubblica i file stanno in radice
        assert "DuckDuckGo" in p.read_text()


def test_privacy_locale_cookie_modelli():
    import asyncio, tempfile
    from vabs import devices, webui
    h = (ROOT / "vabs/web_static/privacy.html").read_text()
    assert "vabs_d" in h and "<!--MODELLI-->" in h
    from tests.test_fix20 import make
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv, _ = make()
            srv.data = Path(d)
            req = lambda: webui.Request("GET", "/privacy.html", {}, b"")
            st, _, b = await srv.handle(req())
            assert st.startswith("200") and b"openai/gpt-oss-120b" in b and b"<!--MODELLI-->" not in b
            (Path(d) / "privacy.html").write_text("<p>TITOLARE LOCALE</p>")
            st, _, b = await srv.handle(req())
            assert b"TITOLARE LOCALE" in b
    asyncio.run(go())
    assert devices.GUEST_TERMS_VERSION


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        t(); ok += 1
    print(f"{ok}/{len(ts)} OK")
