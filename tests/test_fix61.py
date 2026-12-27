"""
test_fix61 — scelta del modello (prova Z):
P16: «cervello Claude, squadra…» dentro il testo faceva scattare «l'hai chiesto tu» → Opus alto per un README.
P13: parole imparate generiche («test», «file», «python») mandavano a Haiku low compiti lunghi e difficili.
Niente rete.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs.escalate import is_hard  # noqa: E402
from vabs.triage import LEARN_MAX_WORDS, MIN_HITS, Triage  # noqa: E402


def test_claude_nel_testo_non_e_una_richiesta():
    z4 = ("Aggiorna la sezione 8 del README con le aree nuove (cervello Claude, squadra MCP, app web) "
          "e stato onesto per ognuna")
    assert is_hard(z4) != "l'hai chiesto tu", is_hard(z4)


def test_vocativo_e_richieste_esplicite_restano():
    for s in ("Claude, sistema i test", "ehi claude, guarda qui", "chiedi a claude di sistemare i test",
              "usa claude per questo", "passa a Claude"):
        assert is_hard(s) == "l'hai chiesto tu", s


def test_parole_imparate_solo_per_richieste_brevi():
    t = Triage(Path(tempfile.mkdtemp(prefix="fix61-")), runner=None)
    t.learn("scrivi un test", ["test"], "haiku", "low", hits=MIN_HITS)
    assert t.match("aggiungi un test per somma") is not None            # breve: decide la parola
    lunga = "test " + " ".join(f"parola{i}" for i in range(LEARN_MAX_WORDS + 5))
    assert t.match(lunga) is None                                       # lunga: decide Haiku


def test_p19_taglio_a_fine_parola():
    from vabs.background import short
    s = short("cerca il codice morto in V.A.B.S. Per ogni file in vabs/ trova le funzioni", 60)
    assert s.endswith("…") and len(s) <= 61 and not s[:-1].endswith("tro"), s
    assert short("breve", 60) == "breve"


def test_p18_notifica_lavoro_apre_il_risultato():
    root = Path(__file__).resolve().parent.parent
    web = (root / "vabs" / "webui.py").read_text(encoding="utf-8")
    assert 'url=f"/#bg-{m.group(1)}"' in web
    html = (root / "vabs" / "web_static" / "index.html").read_text(encoding="utf-8")
    assert "function openBg()" in html and 'send("/bg " + m[1])' in html and "if (role.admin) openPage(); else gate();" in html
    assert "paintAdmin();" in html.split("function openPage() {", 1)[1].split("\n}", 1)[0] and "openBg();" in html.split("function paintAdmin() {", 1)[1].split("\n", 1)[0]   # fix272: la pagina si apre sempre, senza home in mezzo


if __name__ == "__main__":
    fails = 0
    tot = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            tot += 1
            try:
                fn()
                print("OK", name)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("KO", name, repr(e))
    print(f"test_fix61: {tot - fails}/{tot}")
    sys.exit(1 if fails else 0)
