"""
test_fix127 — audit legale del 2026-12-14: Claude resta il cervello che coordina la squadra, ma solo con accessi
compatibili con le condizioni dei provider.
  A. chiave API (ANTHROPIC_API_KEY → `claude` ufficiale): sempre disponibile, anche nella copia pubblica;
  B. login fatto dentro `claude`: solo se SUBSCRIPTION_LOGIN_ALLOWED (decisione del proprietario; False nella copia
     pubblica); mai sulla chiavetta (il claude del PC ospite è l'account di un'altra persona); token OAuth mai passati.
  Gemini: nessuna richiesta senza la conferma dell'utente; mai per gli ospiti dell'app web.
Niente rete: stub di openai/httpx (test_step11), claude finto.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_step11 import env, run  # noqa: E402  (installa gli stub di openai/httpx)
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from vabs import claude_access, core, escalate, llm_router, provider_terms  # noqa: E402

FAKE = "VALOREFINTO127"


def _fake_bin(d: Path) -> str:
    exe = d / "claude"
    exe.write_text("#!/bin/sh\nexit 0\n")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return str(exe)


def _clean(**extra):
    base = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")}
    base.update(extra)
    return mock.patch.dict(os.environ, base, clear=True)


# ---------------------------------------------------------------- accesso a Claude
def test_modalita():
    with _clean():
        with mock.patch.object(claude_access, "SUBSCRIPTION_LOGIN_ALLOWED", True):
            assert claude_access.mode() == "account"
        with mock.patch.object(claude_access, "SUBSCRIPTION_LOGIN_ALLOWED", False):
            assert claude_access.mode() == "blocked" and "ANTHROPIC_API_KEY" in claude_access.reason()
    with _clean(ANTHROPIC_API_KEY="sk-ant-api03-" + FAKE), \
         mock.patch.object(claude_access, "SUBSCRIPTION_LOGIN_ALLOWED", False):
        assert claude_access.mode() == "api_key"                      # modalità A sempre disponibile


def test_nessuna_variabile_per_aggirare_il_blocco():
    src = (ROOT / "vabs" / "claude_access.py").read_text()
    names = {line.split("os.getenv(", 1)[1].split(")", 1)[0] for line in src.splitlines() if "os.getenv(" in line}
    assert names <= {"API_KEY_ENV"}, names                            # nessun interruttore nascosto
    with _clean(**{k: "1" for k in ("VABS_CLAUDE_SUBSCRIPTION", "VABS_CORE", "VABS_ALLOW_SUBSCRIPTION", "VABS_PORTABLE")}), \
         mock.patch.object(claude_access, "SUBSCRIPTION_LOGIN_ALLOWED", False):
        assert claude_access.blocked()


def test_find_claude_un_solo_punto_di_controllo():
    with tempfile.TemporaryDirectory() as d:
        exe = _fake_bin(Path(d))
        with _clean(VABS_CLAUDE_BIN=exe), mock.patch.object(claude_access, "SUBSCRIPTION_LOGIN_ALLOWED", False):
            assert escalate.find_claude() is None                     # bloccato anche con il percorso esplicito
            c = core.ClaudeCore(Path(d))
            assert not c.available and "non disponibile" in c.status_lines()[0]
        with _clean(VABS_CLAUDE_BIN=exe, ANTHROPIC_API_KEY="k-" + FAKE), \
             mock.patch.object(claude_access, "SUBSCRIPTION_LOGIN_ALLOWED", False):
            assert escalate.find_claude() == exe                      # modalità A: il cervello c'è
            assert core.ClaudeCore(Path(d)).available


def test_ambiente_di_claude():
    with _clean(ANTHROPIC_API_KEY="k-" + FAKE, CLAUDE_CODE_OAUTH_TOKEN="t-" + FAKE, GROQ_API_KEY="g-" + FAKE):
        e = core.child_env()
        assert e["ANTHROPIC_API_KEY"].endswith(FAKE)                  # A: la chiave arriva al claude ufficiale
        assert "CLAUDE_CODE_OAUTH_TOKEN" not in e and "GROQ_API_KEY" not in e


def test_orchestrazione_intatta():
    """Claude resta il capo: server MCP della squadra (delega…), subagenti, prompt del cervello, permessi via V.A.B.S."""
    with tempfile.TemporaryDirectory() as d, _clean(ANTHROPIC_API_KEY="k-" + FAKE):
        c = core.ClaudeCore(Path(d), binary=_fake_bin(Path(d)))
        a = c.argv()
        assert a[0].endswith("claude") and "-p" in a                  # il programma ufficiale, senza modifiche
        cfg = json.loads(a[a.index("--mcp-config") + 1])
        assert "vabs.mcp_server" in cfg["mcpServers"][core.MCP_NAME]["args"]
        assert json.loads(a[a.index("--agents") + 1]) == core.SUBAGENTS
        assert "SQUADRA" in a[a.index("--append-system-prompt") + 1]
        assert "--permission-prompt-tool" in a and "--dangerously-skip-permissions" not in a
    assert '_tool("delega"' in (ROOT / "vabs" / "mcp_server.py").read_text()   # la squadra che Claude coordina


def test_avviso_una_volta_se_claude_bloccato():
    """Mai un cambio di cervello silenzioso: con Claude bloccato la chat lo dice (una volta) e risponde la squadra."""
    with env() as e, mock.patch.object(claude_access, "SUBSCRIPTION_LOGIN_ALLOWED", False):
        os.environ.pop("ANTHROPIC_API_KEY", None)
        fc = FakeCore(core.Outcome(True, "Claude"))
        fc.enabled = False                                            # bloccato = cervello non attivo
        ag, fr, _ = _agent(e, fc, scripts=[{"text": "uno"}, {"text": "due"}])
        ag.auto = False
        run(ag.run_turn("ciao"))
        run(ag.run_turn("ancora"))
        told = [n for n in ag.ui.notices if "ANTHROPIC_API_KEY" in n]
        assert len(told) == 1, ag.ui.notices
        assert fc.prompts == [] and ag.last_reply == "due"


def test_niente_token_ne_chiavetta():
    assert not (ROOT / "portable").exists()                           # fix128: la chiavetta non esiste più
    from vabs import vault
    assert not hasattr(vault, "read_token") and not hasattr(vault, "test_token")


def test_copia_pubblica_spegne_l_abbonamento():
    if not (ROOT / "pubblico").is_dir():                              # siamo nella copia pubblica
        assert "SUBSCRIPTION_LOGIN_ALLOWED = False" in (ROOT / "vabs" / "claude_access.py").read_text()
        return
    sys.path.insert(0, str(ROOT / "pubblico"))
    import personalizza
    rows = [r for r in personalizza.SOSTITUZIONI if r[0] == "vabs/claude_access.py"]
    assert rows == [("vabs/claude_access.py", "SUBSCRIPTION_LOGIN_ALLOWED = True", "SUBSCRIPTION_LOGIN_ALLOWED = False", 1)]
    with tempfile.TemporaryDirectory() as d:
        dest = Path(d)
        for rel, *_ in personalizza.SOSTITUZIONI:
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            (dest / rel).write_text((ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
        personalizza.apply_sostituzioni(dest)
        assert "SUBSCRIPTION_LOGIN_ALLOWED = False" in (dest / "vabs/claude_access.py").read_text()
    pub = (ROOT / "pubblico" / "sostituiti" / "vabs" / "llm_router.py").read_text()
    assert "self._terms_ok(s.provider.name)" in pub and "provider_terms.gemini_ok()" in pub


# ---------------------------------------------------------------- Gemini e squadra gratuita
def _router_with_gemini(e):
    os.environ["GEMINI_API_KEY"] = "AIza" + FAKE
    e.free.attest("groq")
    e.free.attest("gemini")
    e.router.reload()
    return e.router


def _picked(r, n=6):
    names, tried = [], set()
    for _ in range(n):
        s = r._pick("smart", 100, tried, False)
        if s is None:
            break
        names.append(s.provider.name)
        tried.add(id(s))
    return names


def test_gemini_senza_conferma_nessuna_richiesta():
    with env() as e:
        r = _router_with_gemini(e)
        assert any(s.provider.name == "gemini" for s in r.slots)     # configurato…
        got = _picked(r)
        assert "gemini" not in got and "groq" in got, got             # …ma mai scelto; Groq lavora come prima
        assert "--gemini-terms" in provider_terms.status_line()
        provider_terms.confirm_gemini()
        assert "gemini" in _picked(r)
        tok = llm_router.EXCLUDE.set(frozenset({"gemini"}))           # chat ospite
        try:
            assert "gemini" not in _picked(r)
        finally:
            llm_router.EXCLUDE.reset(tok)
        assert provider_terms.revoke_gemini() and "gemini" not in _picked(r)
        os.environ.pop("GEMINI_API_KEY", None)


def test_ospite_esclude_gemini_solo_nel_suo_turno():
    with env() as e:
        seen = []
        ag, fr, _ = _agent(e, None, guest=True)

        async def fake(text):
            seen.append(llm_router.EXCLUDE.get())
        ag._run_turn = fake
        run(ag.run_turn("ciao"))
        assert len(seen) == 1 and {"gemini", "nvidia", "model:gemma", "local"} <= seen[0] and "openrouter" not in seen[0] and "groq" not in seen[0] and llm_router.EXCLUDE.get() == frozenset()   # fix129d: anche NVIDIA (§4.2)
        ag2, _, _ = _agent(e, None)
        ag2._run_turn = fake
        run(ag2.run_turn("ciao"))
        assert seen[-1] == frozenset()


def test_informativa_gemini():
    info = provider_terms.INFO
    for words in ("18 anni", "professionali o aziendali", "NON per uso consumer", "revisori umani", "costi",
                  "non una prova di conformità", provider_terms.TERMS_URL):
        assert words in info, words


# ---------------------------------------------------------------- documenti pubblici
def test_documenti_senza_promesse_assolute():
    pub = ROOT / "pubblico" if (ROOT / "pubblico").is_dir() else ROOT   # nella copia pubblica i documenti sono in cima
    texts = {p: p.read_text(encoding="utf-8") for p in
             [pub / "README.md", pub / "README.it.md", pub / "SECURITY.md", pub / "SECURITY.it.md"]}
    for p, t in texts.items():
        for bad in ("Everything stays on your PC", "Tutto resta sul tuo PC", "**No telemetry.**", "**Nessuna telemetria.**"):
            assert bad not in t, (p.name, bad)
    assert "1.1.1.1" in texts[pub / "SECURITY.md"] and "1.1.1.1" in texts[pub / "SECURITY.it.md"]
    assert "--gemini-terms" in texts[pub / "README.md"] and "--gemini-terms" in texts[pub / "README.it.md"]
    assert "ANTHROPIC_API_KEY" in texts[pub / "README.md"] and "ANTHROPIC_API_KEY" in texts[pub / "README.it.md"]


def main() -> int:
    tests = [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    fails = 0
    for n, f in tests:
        try:
            f()
            print(f"  ✓ {n}")
        except Exception:
            fails += 1
            print(f"  ✗ {n}")
            traceback.print_exc()
    print(f"\ntest_fix127: {len(tests) - fails}/{len(tests)} OK")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
