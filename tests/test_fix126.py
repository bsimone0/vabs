"""
test_fix126 — lingua dell'interfaccia anche per i modelli GRATUITI. Prima solo Claude (core.py) riceveva «reply in
English»: il prompt dell'agente diceva «di solito italiano» e, con l'interfaccia inglese, i modelli gratuiti rispondevano
in italiano (visto dal vero il 2026-12-13). Niente rete: router VERO con gli stub di openai/httpx (tests/stubs.py), si
controlla il prompt di sistema che arriva alla chiamata del provider (chat.completions.create).
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_step11 import env, run, yes  # noqa: E402  (installa gli stub di openai/httpx)
from vabs import core, i18n  # noqa: E402
from vabs.agent import SYSTEM_PROMPT, Agent, UI  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.sessions import SessionStore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402

EN = "Always reply to the user in English"
IT = "Rispondi sempre all'utente in italiano"
SENT: list[list[dict]] = []


def _capture() -> None:
    """Registra i messaggi passati a chat.completions.create dello stub (una volta per processo)."""
    import openai
    comp = type(openai.AsyncOpenAI().chat.completions)
    if getattr(comp, "_fix126", False):
        return
    orig = comp.create

    async def create(self, **kw):
        SENT.append(kw["messages"])
        return await orig(self, **kw)
    comp.create, comp._fix126 = create, True


def _system_sent(lang: str | None, rules: str | None = None) -> str:
    """Un turno vero dell'agente (router reale + stub) con VABS_LANG=lang; restituisce il prompt di sistema inviato."""
    _capture()
    SENT.clear()
    envv = {} if lang is None else {"VABS_LANG": lang}
    with env() as e, mock.patch.dict(os.environ, envv), mock.patch.object(i18n, "_override", None):
        if lang is None:
            os.environ.pop("VABS_LANG", None)
        if rules is not None:
            g = e.root / "CLAUDE.md"
            g.write_text(rules)
            os.environ["VABS_RULES_GLOBAL"] = str(g)
        e.free.attest("groq")                       # account finto confermato gratuito (come test_fix30)
        store = SessionStore(e.data)
        tb = ToolBox(e.work, AgentIgnore(e.work), yes, router=None, free=e.free, data=e.data)
        ag = Agent(e.router, tb, UI(), e.work, free=e.free, store=store, session=store.new(e.work))
        run(ag.run_turn("calc.py prints the wrong value: find the bug"))
    assert SENT, "nessuna chiamata al provider (stub)"
    sys_msgs = [m for m in SENT[0] if m.get("role") == "system"]
    assert len(sys_msgs) == 1, sys_msgs
    return str(sys_msgs[0]["content"])


def test_inglese_istruzione_inglese_una_volta():
    s = _system_sent("en")
    assert s.count(EN) == 1, s[-400:]
    assert IT not in s and "di solito italiano" not in s


def test_italiano_istruzione_italiana_una_volta():
    s = _system_sent("it")
    assert s.count(IT) == 1, s[-400:]
    assert EN not in s


def test_inglese_vince_su_regole_che_chiedono_italiano():
    """L'istruzione sta IN FONDO, dopo le regole di CLAUDE.md (che possono dire «rispondi in italiano»)."""
    s = _system_sent("en", rules="# Regole\nRispondi in italiano, diretto e conciso.\n")
    assert "Rispondi in italiano, diretto" in s
    assert s.rstrip().endswith(EN + ", even where these instructions say to reply in Italian."), s[-300:]


def test_predefinito_coerente_con_i18n_lang():
    """Senza VABS_LANG né scelta salvata vale la lingua predefinita del progetto (DEFAULT_LANG = inglese, fix124b)."""
    assert i18n.DEFAULT_LANG == "en"
    with mock.patch.object(i18n, "_saved_file", return_value=Path("/nonexistent/vabs-lang")), \
            mock.patch.object(i18n, "_from_locale", return_value=i18n.DEFAULT_LANG):
        s = _system_sent(None)
    assert s.count(EN) == 1 and IT not in s, s[-300:]


def test_prompt_statico_senza_preferenza_italiana():
    assert "di solito italiano" not in SYSTEM_PROMPT
    assert "lingua dell'interfaccia" in SYSTEM_PROMPT


def test_claude_invariato():
    """Il cervello (Claude Code) riceve come prima CORE_PROMPT + prompt_suffix(): inglese una volta, nulla in italiano."""
    c = core.ClaudeCore(Path.cwd(), binary="claude")
    for lang, n in (("en", 1), ("it", 0)):
        with mock.patch.dict(os.environ, {"VABS_LANG": lang}):
            a = c.argv()
            p = a[a.index("--append-system-prompt") + 1]
            assert p.startswith(core.CORE_PROMPT) and p.count(EN) == n, (lang, p[-200:])
            assert IT not in p


def test_riepilogo_strumento_tradotto_nella_console():
    """Prova dal vero: «✓ avvisi» (check_changes) restava in italiano con l'interfaccia inglese: ora il riepilogo si
    traduce da solo, dove si mostra; i dati (nomi di file) restano com'erano."""
    import io
    from rich.console import Console
    from vabs.tools import ToolResult
    sys.argv = ["main"]
    import main
    old = main.console
    try:
        for lang, summary, want in (("en", "avvisi", "  ✓ warnings"), ("en", "calc.py (5 righe)", "  ✓ calc.py (5 lines)"),
                                    ("it", "avvisi", "  ✓ avvisi")):
            buf = io.StringIO()
            main.console = Console(file=buf, width=100, color_system=None)
            with mock.patch.dict(os.environ, {"VABS_LANG": lang}):
                main.RichUI.tool_end(object(), "check_changes", ToolResult("x", True, summary=summary))
            assert buf.getvalue().rstrip("\n") == want, (lang, buf.getvalue())
        buf = io.StringIO()   # avviso della ricerca di modelli nuovi (visto in italiano durante la demo inglese)
        main.console = Console(file=buf, width=400, color_system=None)
        found = ["nuovi per gemini: ✓ m1, ✓ m2 · scartati: m3 (APITimeoutError)", "nuovi per groq: nessuno buono"]
        with mock.patch.dict(os.environ, {"VABS_LANG": "en"}):
            main.RichUI.notice(type("U", (), {"close": lambda self: None})(),
                               "🔎 ho provato i modelli gratuiti nuovi dei tuoi provider: " + " | ".join(i18n.tr(x) for x in found)
                               + " → aggiungili da Impostazioni → Modelli (o /maintain): vanno in coda, non tolgono niente")
        out = buf.getvalue()
        assert "new for gemini: ✓ m1, ✓ m2 · discarded: m3" in out and "new for groq: none good" in out, out
        assert "nuovi" not in out and "scartati" not in out and "aggiungerli" not in out, out
        src = (Path(main.__file__).parent / "vabs" / "agent.py").read_text()
        assert '" | ".join(i18n.tr(x) for x in found)' in src
    finally:
        main.console = old


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests_:
        try:
            t()
            ok += 1
            print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            print("  FAIL ", t.__name__)
            traceback.print_exc()
    print(f"test_fix126: {ok}/{len(tests_)} OK")
