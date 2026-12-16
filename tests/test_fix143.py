"""fix143: ospiti senza modelli locali (Ollama) + informativa allineata (chat ospiti solo in RAM).

Esegui: python -m tests.test_fix143
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_step11 import env  # noqa: E402
from vabs import llm_router, provider_terms  # noqa: E402


def _rd(p: str) -> str:
    q = ROOT / p
    if not q.exists() and p.startswith("pubblico/"):
        q = ROOT / p[len("pubblico/"):]
    return q.read_text()


def test_locali_esclusi_per_gli_ospiti():
    assert "local" in provider_terms.GUEST_EXCLUDED and "X-AI-Generated" in open(ROOT / "vabs/webui.py").read()
    with env() as e:
        for s in e.router.slots[:1]:
            s.local = True
        tok = llm_router.EXCLUDE.set(llm_router.EXCLUDE.get() | provider_terms.GUEST_EXCLUDED)
        try:
            got = e.router._pick("chat", 100, set(), False)
        finally:
            llm_router.EXCLUDE.reset(tok)
        assert got is None or not got.local


def test_informativa_allineata():
    for p in ("pubblico/PRIVACY.it.md", "pubblico/PRIVACY.md"):
        t = _rd(p)
        assert "devices.json" in t and "Ollama" in t and "30 " not in t, p


if __name__ == "__main__":
    ok = 0
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); ok += 1
    print(f"test_fix143: {ok}/2 OK")
