"""
test_fix88 — scelta utente 2026-12-09: V.A.B.S può fare anche git push, ma solo se richiesto e sempre con Sì/No;
push forzati o che cancellano sul remoto sono bloccati. Niente rete.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import core, safety  # noqa: E402


def test_push_chiede_forzato_bloccato():
    root = Path(".").resolve()
    lv = lambda c: safety.classify_command(c, "normal", root).level  # noqa: E731
    assert lv("git push") == "confirm" and lv("git push origin main") == "confirm"
    for c in ("git push --force", "git push -f origin main", "git push origin +main", "git push --force-with-lease",
              "git push origin :main", "git push --delete origin x", "git push --mirror"):
        assert lv(c) == "blocked", c
    assert lv("git commit -m x") != "blocked" and lv("git status") == "auto"


def test_prompt_permette_push_su_richiesta():
    p = core.CORE_PROMPT
    assert "`git push` SOLO se l'utente lo chiede" in p and "mai --force" in p and "niente git push" not in p


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix88: {len(tests)}/{len(tests)} OK")
