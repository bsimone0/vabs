"""fix145: ospiti: esclusione PER MODELLO (nvidia/… via OpenRouter), avviso 18+.

Esegui: python -m tests.test_fix145
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_step11 import env  # noqa: E402
from vabs import llm_router, provider_terms  # noqa: E402


def test_modelli_nvidia_esclusi_anche_via_openrouter():
    ex = provider_terms.guest_exclusions(["openrouter", "groq"])
    assert {"model:nvidia", "model:nemotron", "model:gemini", "model:gemma"} <= ex and "openrouter" not in ex
    with env() as e:
        tok = llm_router.EXCLUDE.set(ex)
        try:
            for s in e.router.slots:
                if "nvidia/" in s.model.lower():
                    s.available = lambda now: True
            seen = set()
            for _ in range(30):
                g = e.router._pick("smart", 100, seen, False)
                if g is None:
                    break
                seen.add(id(g))
                assert not any(x in g.model.lower() for x in ("nvidia", "nemotron", "gemini", "gemma")), g.model
        finally:
            llm_router.EXCLUDE.reset(tok)


def test_avviso_maggiorenni():
    assert "maggiorenni" in (ROOT / "vabs/web_static/index.html").read_text()
    assert "Adults only" in (ROOT / "vabs/i18n_en.py").read_text()


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(f"test_fix145: {n}/2 OK")
