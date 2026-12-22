"""Test Step 2 — esegui con:  python -m tests.test_step2   (dalla root del progetto, venv attivo)"""
import asyncio, os, tempfile
from pathlib import Path
from vabs.agentignore import AgentIgnore, AccessDenied
from vabs.context import ContextManager, estimate_tokens, truncate_text, view_file, truncate_tool_output


def test_agentignore():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        (root / "src").mkdir()
        (root / "src/app.py").write_text("print(1)\n")
        (root / ".env").write_text("K=v\n")
        (root / ".env.example").write_text("K=\n")
        (root / "data.db").write_text("x")
        (root / ".ssh").mkdir(); (root / ".ssh/id_rsa").write_text("k")
        (root / ".agentignore").write_text("*.db\nprivate/\n")
        (root / "private").mkdir(); (root / "private/a.txt").write_text("a")
        os.symlink(root / ".env", root / "innocente.txt")           # symlink verso un segreto
        g = AgentIgnore(root)
        assert g.check("src/app.py").ok
        assert g.check(".env.example").ok, "!.env.example deve restare leggibile"
        for bad in (".env", "data.db", ".ssh/id_rsa", "private/a.txt", "innocente.txt", "src/../.env"):
            assert not g.check(bad).ok, f"deve essere bloccato: {bad}"
        assert not g.check("/etc/shadow").ok and not g.check("../fuori.txt").ok
        assert not g.check("../x.py", "write").ok and g.check("src/new.py", "write").ok
        assert g.filter_names(root, [".env", "src", "data.db", ".env.example"]) == ["src", ".env.example"]
        try: g.require(".env"); raise SystemExit("require non ha sollevato")
        except AccessDenied: pass
        assert g.command_violations("cat .env | head -n 3", root) == [".env"]
        assert g.command_violations("grep -r foo src/ > out.txt", root) == []
        assert g.command_violations("cp ~/.ssh/id_rsa /tmp/x", root), "deve vedere ~/.ssh"
        # la regola aggiunta a runtime viene riletta
        (root / ".agentignore").write_text("*.db\nsrc/\n"); os.utime(root / ".agentignore", (1, 99999999999 % 2**31))
        assert not g.check("src/app.py").ok
        # anche senza .agentignore valgono i default
        (root / ".agentignore").unlink()
        assert not AgentIgnore(root).check(".env").ok
    print("agentignore OK")


def test_cartella_genitore():
    """fix224: le regole di .agentignore valgono DENTRO il progetto: un nome nel percorso sopra la cartella di lavoro
    (macOS: /private/var/…) non deve bloccare tutto. I segreti di serie restano bloccati ovunque."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "private" / "progetto"
        (root / "src").mkdir(parents=True)
        (root / "src" / "app.py").write_text("x")
        (root / "private").mkdir()
        (root / ".agentignore").write_text("private/\n")
        g = AgentIgnore(root)
        assert g.check("src/app.py").ok
        assert not g.check("private/a.txt").ok and not g.check(".env").ok
        assert not AgentIgnore(root, allow_outside_read=True).check(str(Path(d) / "altro" / ".env")).ok


def test_regole_assolute():
    """fix227: le regole con percorso assoluto o dalla home restano valide dentro il progetto."""
    from unittest import mock
    with tempfile.TemporaryDirectory() as d:
        home = Path(d).resolve()
        root = home / "lavori" / "app"
        for n in ("segreti", "chiavi", "src"):
            (root / n).mkdir(parents=True)
        (root / ".agentignore").write_text(f"/{root.as_posix().lstrip('/')}/segreti/\nlavori/app/chiavi/\n")
        with mock.patch.object(Path, "home", classmethod(lambda cls: home)):
            g = AgentIgnore(root)
            assert not g.check("segreti/a.txt").ok and not g.check("chiavi/b.txt").ok
            assert g.check("src/app.py").ok


def test_truncation_and_view():
    big = "\n".join(f"def f{i}(x):\n    return x + {i}" for i in range(3000))
    out = view_file(big, max_tokens=1500)
    assert estimate_tokens(out) <= 1800 and "FILE GRANDE" in out and "def f0" in out and "f2999" in out
    assert "struttura del file" in out
    part = view_file(big, 100, 110)
    assert part.startswith("[righe 100-110 di 6000]") and "def f50" in part
    assert view_file("") == "[file vuoto]" and "oltre la fine" in view_file("a\nb", 5, 9)
    log = "\n".join(f"riga {i}" for i in range(5000)) + "\nTraceback: BOOM"
    t = truncate_tool_output(log, 500)
    assert "BOOM" in t and "omesse" in t and estimate_tokens(t) < 700
    assert len(truncate_text("x" * 100000, 300)) < 1400  # riga unica gigantesca
    print("troncamento OK")


class FakeRouter:
    def __init__(self, budget=3000, fail=False): self.budget, self.fail, self.calls = budget, fail, 0
    def context_budget(self, task="smart"): return self.budget
    async def chat(self, messages, tools=None, task="smart", **kw):
        self.calls += 1
        if self.fail: raise RuntimeError("tutti i provider falliti")
        return {"text": "RIASSUNTO: creato app.py, test ok"}


def _fill(cm, turns=12):
    for i in range(turns):
        cm.add({"role": "user", "content": f"richiesta {i} " + "parole " * 120})
        cm.add({"role": "assistant", "content": None, "tool_calls": [
            {"id": f"c{i}", "type": "function", "function": {"name": "read_file", "arguments": '{"path":"a.py"}'}}]})
        cm.add({"role": "tool", "tool_call_id": f"c{i}", "content": "\n".join(f"out {j}" for j in range(400))})
        cm.add({"role": "assistant", "content": f"fatto {i}"})


def _valid_pairing(msgs):
    pending = set()
    for m in msgs:
        if m["role"] == "assistant" and m.get("tool_calls"): pending = {t["id"] for t in m["tool_calls"]}
        elif m["role"] == "tool": assert m["tool_call_id"] in pending, "tool orfano"; pending.discard(m["tool_call_id"])
    assert msgs[1]["role"] == "user", "la cronologia deve iniziare da un turno utente"


async def test_context():
    cm = ContextManager("Sei V.A.B.S."); _fill(cm)
    before = cm.total_tokens(); r = FakeRouter(budget=5000)
    rep = await cm.fit(r)
    assert rep.tokens_after <= 5000 - cm.reserve_output + 1500 or rep.tokens_after < before // 2
    assert cm.summary.startswith("RIASSUNTO") and r.calls >= 1 and "Riassunto della sessione" in cm.build()[0]["content"]
    _valid_pairing(cm.build()); assert cm.messages[-1]["content"] == "fatto 11"
    # fallimento del riassunto: PIVOT su scarto dei turni vecchi, senza eccezioni né loop
    cm2 = ContextManager("Sei V.A.B.S."); _fill(cm2); r2 = FakeRouter(budget=5000, fail=True)
    rep2 = await cm2.fit(r2)
    assert rep2.dropped_messages > 0 and r2.calls <= 3 and rep2.tokens_after < rep2.tokens_before
    _valid_pairing(cm2.build())
    # sotto budget: nessuna modifica
    cm3 = ContextManager("x"); cm3.add({"role": "user", "content": "ciao"})
    assert (await cm3.fit(FakeRouter(budget=100000))).tokens_after == cm3.total_tokens() and cm3.summary == ""
    print("context OK")


if __name__ == "__main__":
    test_agentignore(); test_cartella_genitore(); test_regole_assolute(); test_truncation_and_view(); asyncio.run(test_context()); print("test_step2: 3/3")
