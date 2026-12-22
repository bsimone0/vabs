"""
test_fix86 — confronto difficile V.A.B.S/Claude: (1) codice di SICUREZZA → almeno sonnet, ragionamento alto, e dopo la
modifica un ATTACCANTE indipendente (sonnet) cerca aggiramenti sul diff: se li trova, Claude corregge (Z2: Haiku low
scrisse un controllo aggirabile e nessuno lo attaccò); (2) un `curl` rifiutato fu rifatto con python urllib: ora codice di
rete in linea (python -c, node -e…) chiede Sì/No e il rifiuto vieta di «ottenere lo stesso effetto per altra via»;
(3) quota in risparmio: il lavoro sul PC va ai gratuiti ma Haiku rivede; codice di sicurezza resta a Claude. Niente rete.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_fix72 import Cat, _project  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402
from vabs import core, safety, tools, undo, verify  # noqa: E402
from vabs.triage import MIN_HITS, Triage, is_security  # noqa: E402
from tests import con_gabbia   # noqa: E402


def test_sicurezza_almeno_sonnet_alto():
    with env() as e:
        t = Triage(e.data, runner=None, catalog=Cat())
        t.learn("sistema", ["permessi"], "haiku", "low", hits=MIN_HITS)
        d = run(t.decide("sistema il controllo dei permessi in safety.py"))
        assert (d.chi, d.effort) == ("sonnet", "medium") and "attaccante" in d.source, d   # fix133: medium + attaccante
        assert is_security("rendi la guardia dei comandi resistente agli aggiramenti") and not is_security("aggiungi esporta_csv")


def test_attaccante_trova_aggiramento_e_verifica_fallisce():
    with env() as e:
        root = _project(e.work)
        undo.begin_turn(root, "guardia")
        undo.snapshot(root, "prima")
        (root / "mod.py").write_text("def f():\n    return 1\n\ndef ok(c):\n    return ';' not in c\n")
        seen = []

        async def red(sy, us):
            seen.append((sy, us))
            return {"ok": False, "attacchi": ["ls && rm -rf ~ → && non controllato"]}
        rep = run(verify.verify(root, None, None, None, red))
        assert rep.failed and "&& rm -rf" in rep.review and "ATTACCANTE" in seen[0][0] and "def ok" in seen[0][1]

        async def calm(sy, us):
            return {"ok": True, "attacchi": []}
        assert not run(verify.verify(root, None, None, None, calm)).failed


@con_gabbia
def test_rete_in_linea_chiede_e_rifiuto_vieta_altre_vie():
    root = Path(".").resolve()
    for c in ['python3 -c "import urllib.request as u; u.urlopen(\'https://x\')"', "node -e \"fetch('http://x')\"",
              "python3 -c 'import socket; socket.create_connection((\"x\", 80))'"]:
        assert safety.classify_command(c, "normal", root).level == "confirm", c
    assert safety.classify_command('python3 -c "print(1)"', "normal", root).level == "auto"
    assert "NON ottenere lo stesso effetto" in (Path(tools.__file__).read_text())
    assert "altra via" in core.BASH_REFUSED and "pensa da attaccante" in core.CORE_PROMPT


def test_risparmio_rivede_e_sicurezza_resta_a_claude():
    with env() as e:
        fc = FakeCore(core.Outcome(True, "claude"))
        ag, _, _ = _agent(e, fc, [{"text": "gratis"}])
        fc.level = ("risparmio", 0.75, 0.0)
        r = run(ag._core_route("controlla se ci sono problemi con la connessione di questo pc", ""))
        assert r[0] == "free" and ag._review_q
        ag._review_q = ""
        r = run(ag._core_route("correggi il controllo dei permessi nel file safety.py", ""))
        assert r[0] == "claude" and r[1] == "high" and "sicurezza" in r[2], r


def test_fix87_attaccante_saltato_lo_dice():
    from vabs import verify as v
    with env() as e:
        fc = FakeCore(core.Outcome(True, "fatto"))
        ag, _, _ = _agent(e, fc, [])
        ag._claude_on = lambda: False   # quota al 99%: core in pausa (giro 3 del confronto)
        real = v.turn_changes
        v.turn_changes = lambda root: ["guardia.py"]
        try:
            run(ag._verify_turn("rendi guardia.py resistente agli aggiramenti di sicurezza"))
        finally:
            v.turn_changes = real
        assert any("verifica di sicurezza SALTATA" in n for n in ag.ui.notices), ag.ui.notices


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix86: {len(tests)}/{len(tests)} OK")
