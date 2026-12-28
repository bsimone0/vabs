"""
test_fix81 — MEMORIA LUNGA in un vault compatibile Obsidian (vabs/notes.py): una nota per fatto (frontmatter + [[link]]
all'indice del progetto), ricerca BM25 locale, VABS.md importato al primo uso senza doppioni, `ricorda` di Claude e
`remember` scrivono anche lì, VABS.md pieno → nota solo nel vault, strumenti search_notes / cerca_note, /note. Niente rete.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import mcp_server, notes  # noqa: E402


class _Vault:
    """VABS_NOTES verso una cartella temporanea per la durata del test."""
    def __enter__(self) -> Path:
        self.t = tempfile.TemporaryDirectory()
        self.old = os.environ.get("VABS_NOTES")
        os.environ["VABS_NOTES"] = str(Path(self.t.name) / "vault")
        self.mem, os.environ["VABS_MEMORY"] = os.environ.get("VABS_MEMORY", ""), "on"   # fix281: spenta nasconde i riassunti delle chat
        return Path(self.t.name)

    def __exit__(self, *a: object) -> None:
        os.environ["VABS_NOTES"] = self.old if self.old is not None else "off"
        os.environ["VABS_MEMORY"] = self.mem
        self.t.cleanup()


def test_nota_formato_obsidian_e_indice():
    with _Vault() as tmp:
        proj = tmp / "calc"
        proj.mkdir()
        p = notes.write_note(proj, "i test si lanciano con pytest -q", "nota")
        q = notes.write_note(proj, "i test si lanciano con pytest -q", "nota")   # stesso titolo: mai sovrascritta
        assert p != q and p.exists() and q.exists() and p.parent == tmp / "vault" / "calc"
        text = p.read_text()
        assert text.startswith("---\ntipo: nota\n") and "progetto: calc" in text and "[[calc]]" in text
        idx = (tmp / "vault" / "calc.md").read_text()
        assert f"[[{p.stem}]]" in idx and f"[[{q.stem}]]" in idx


def test_ricerca_trova_il_giusto_e_rispetta_il_progetto():
    with _Vault() as tmp:
        a, b = tmp / "calc", tmp / "ricette"
        a.mkdir(), b.mkdir()
        notes.write_note(a, "deciso: la divisione per zero solleva ValueError, non restituisce None")
        notes.write_note(a, "il main stampa una tabella dei risultati")
        notes.write_note(b, "la carbonara si fa senza panna")
        hits = notes.search("cosa fa la divisione per zero?", a)
        assert hits and "ValueError" in hits[0][2] and "[[" not in hits[0][2] and "tipo:" not in hits[0][2]
        assert not notes.search("carbonara", a)                       # altro progetto: escluso
        assert notes.search("carbonara", None)                        # tutti i progetti
        (tmp / "vault" / "mia nota.md").write_text("divisione: voglio anche il resto")   # nota dell'utente in Obsidian
        assert any(p.name == "mia nota.md" for p, _, _ in notes.search("divisione", a))
        (tmp / "vault" / ".obsidian").mkdir()
        (tmp / "vault" / ".obsidian" / "x.md").write_text("divisione divisione")
        assert all(".obsidian" not in str(p) for p, _, _ in notes.search("divisione", None))


def test_import_vabs_md_senza_doppioni():
    with _Vault() as tmp:
        proj = tmp / "p"
        proj.mkdir()
        (proj / "VABS.md").write_text("# Memoria\n- usa python3\n\n## Chat recenti (riassunti automatici)\n"
                                      "- 2026-12-01 «prova»: corretto il bug del parser\n")
        team = mcp_server.Team(proj, home=proj, data=tmp / "data")
        from vabs.sanitizer import Sanitizer
        san = Sanitizer(env_files=[])
        team.router, team.free, team.san = SimpleNamespace(sanitizer=san), None, san
        out = asyncio.run(team.ricorda("nomi delle variabili in inglese"))
        assert out.startswith("OK") and "memoria lunga" in out, out
        files = sorted(x.read_text() for x in (tmp / "vault" / "p").glob("*.md"))
        assert len(files) == 3, files                                  # 2 importate + la nuova, nessun doppione
        assert any("tipo: chat" in f and "data: 2026-12-01" in f for f in files)
        assert "- nomi delle variabili in inglese" in (proj / "VABS.md").read_text()
        res = asyncio.run(team.cerca_note("parser"))
        assert "bug del parser" in res
        assert "cerca_note" in [t["name"] for t in mcp_server.TOOLS]


def test_vabs_md_pieno_va_solo_nel_vault_e_strumento_gratuiti():
    from vabs import tools_ext
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox

    async def yes(*_a: object) -> bool:
        return True
    with _Vault() as tmp:
        proj = tmp / "p"
        proj.mkdir()
        (proj / "VABS.md").write_text("# M\n" + "x" * tools_ext.MEMORY_MAX)
        tb = ToolBox(proj, AgentIgnore(proj), yes, mode="normal", unattended=True)
        r = asyncio.run(tb.execute("remember", {"note": "porta del server 8080"}))
        assert r.ok and "solo nella memoria lunga" in r.text, r.text
        assert "8080" not in (proj / "VABS.md").read_text()
        r = asyncio.run(tb.execute("search_notes", {"query": "porta server"}))
        assert r.ok and "8080" in r.text, r.text
        assert any(s["function"]["name"] == "search_notes" for s in tools_ext.EXT_SCHEMAS)


def test_spento_e_comando():
    os.environ["VABS_NOTES"] = "off"
    assert notes.vault_dir() is None and notes.write_note(Path("."), "x") is None and notes.search("x") == []
    from vabs.commands import HELP_ROWS, Commands
    assert any(c.startswith("/note") for c, _ in HELP_ROWS) and hasattr(Commands, "_c_note")


def test_fix229_import_grande_non_sparisce():
    """STATO.md oltre MAX_FILE veniva scartato in silenzio: né gratuiti né cervello sapevano più dove si era arrivati."""
    from unittest import mock

    from vabs import rules
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"VABS_RULES_GLOBAL": ""}):
        d = Path(d)
        (d / "CLAUDE.md").write_text("regole\n@STATO.md\n", encoding="utf-8")
        (d / "altro.md").write_text("NON IMPORTARMI", encoding="utf-8")
        (d / "STATO.md").write_text("riga vecchia\n" * 8000 + "@altro.md\nULTIMA RIGA NUOVA\n", encoding="utf-8")
        assert (d / "STATO.md").stat().st_size > rules.MAX_FILE
        for text in (rules.card(d), rules.load(d), rules.load(d, 600)):
            assert "ULTIMA RIGA NUOVA" in text and "NON IMPORTARMI" not in text, text[-300:]
        assert len(rules.load(d, 600)) <= 700
        (d / "CLAUDE.md").write_text("x" * (rules.MAX_FILE + 1), encoding="utf-8")
        assert rules.load(d) == "", "un CLAUDE.md enorme resta ignorato"


def test_fix229_riassunto_chat_tagliato_a_parola_intera():
    from vabs import memory

    class R:
        async def chat(self, *a, **k):
            return {"text": "parola " * 100}

    out = asyncio.run(memory.summarize(R(), "chat"))
    assert len(out) <= 300 and out.endswith("parola…"), out[-20:]


def test_fix270_riassunto_mozzato_si_vede():
    """Un riassunto fermato dal tetto di token finiva in VABS.md e nelle note come se fosse completo («… passa local»)."""
    from vabs import memory

    def out(text, finish):
        class R:
            async def chat(self, *a, **k):
                return {"text": text, "finish": finish}
        return asyncio.run(memory.summarize(R(), "chat"))

    assert out("Risolto bug sconti", "length") == "Risolto bug…", out("Risolto bug sconti", "length")
    assert out("Risolto bug sconti", "stop") == "Risolto bug sconti"
    lungo = out("parola " * 100, "length")
    assert len(lungo) <= 300 and lungo.endswith("parola…"), lungo[-20:]
    assert out("NIENTE", "length") is None


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix81: {len(tests)}/{len(tests)} OK")
