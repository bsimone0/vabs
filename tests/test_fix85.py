"""
test_fix85 — confronto V.A.B.S/Claude: «spiegami lista e tupla in Python» andava a Haiku + delega (26k token) perché le
parole imparate («python», «righe») battevano is_general. Ora una domanda generale va ai gratuiti (Haiku rivede) prima
delle parole imparate; il lavoro sul progetto resta a Claude. Niente rete.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs.triage import MIN_HITS, Triage  # noqa: E402


def test_generale_ai_gratuiti_anche_con_parole_imparate():
    with tempfile.TemporaryDirectory() as t:
        tr = Triage(Path(t), runner=None)
        tr.learn("python righe", ["python", "righe"], "haiku", "low", hits=MIN_HITS)
        d = asyncio.run(tr.decide("Spiegami in massimo 6 righe la differenza tra una lista e una tupla in Python, con un esempio."))
        assert d.chi == "gratis" and d.source == "generale", d
        d2 = asyncio.run(tr.decide("Correggi il bug nel file magazzino.py e fai passare i test"))
        assert d2.chi != "gratis", d2


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix85: {len(tests)}/{len(tests)} OK")
