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


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        t(); ok += 1
    print(f"{ok}/{len(ts)} OK")
