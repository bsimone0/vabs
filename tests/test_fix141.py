"""fix141: parere legale 2 — Gemma mai agli ospiti, «assistente IA» agli ospiti, informativa art. 13, riga Groq nelle licenze.

Esegui: python -m tests.test_fix141
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_step11 import env  # noqa: E402  (installa gli stub di openai/httpx)
from vabs import llm_router, provider_terms  # noqa: E402


def _rd(p: str) -> str:
    q = ROOT / p
    if not q.exists() and p.startswith("pubblico/"):   # nella copia pubblica i file di pubblico/ stanno nella radice
        q = ROOT / p[len("pubblico/"):]
    return q.read_text()


def test_gemma_escluso_per_gli_ospiti():
    assert "model:gemma" in provider_terms.GUEST_EXCLUDED
    with env() as e:
        slots = [s for s in e.router.slots if "gemma" in s.model.lower()]
        normale = [s for s in e.router.slots if "gemma" not in s.model.lower()]
        tok = llm_router.EXCLUDE.set(llm_router.EXCLUDE.get() | provider_terms.GUEST_EXCLUDED)
        try:
            for t in ("fast", "smart"):
                p = e.router._pick(t, 100, set(), False)
                assert p is None or "gemma" not in p.model.lower()
            if slots:
                p = e.router._pick("fast", 100, {id(s) for s in normale}, False)
                assert p is None
        finally:
            llm_router.EXCLUDE.reset(tok)


def test_avviso_assistente_ia_agli_ospiti():
    assert "assistente IA" in _rd("vabs/web_static/index.html")
    assert "assistente IA" in _rd("vabs/webui.py")
    en = _rd("vabs/i18n_en.py")
    assert "You are talking to an AI assistant" in en and "AI assistant, not a person" in en


def test_informativa_e_licenze():
    for f, k in (("pubblico/PRIVACY.md", "/privacy.html"), ("pubblico/PRIVACY.it.md", "/privacy.html")):
        s = _rd(f)
        assert k in s and "Gemma" in s
    assert "not consumer use" in _rd("pubblico/docs/en/THIRD-PARTY-LICENSES.md")
    assert "non per uso consumer" in _rd("pubblico/docs/it/LICENZE-TERZE-PARTI.md")
    assert not [l for l in _rd("pubblico/docs/en/THIRD-PARTY-LICENSES.md").splitlines() if l.startswith("| Groq | https://console") and "not for consumer use" in l]


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            print("OK  ", t.__name__)
            ok += 1
        except Exception as ex:  # noqa: BLE001
            print("FAIL", t.__name__, repr(ex))
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
