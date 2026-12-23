"""test_fix129 — consumi e tetti: token in entrata/uscita con la fonte (API o stima), costo di Claude etichettato come
stima, tetti giornalieri configurabili con stop controllato (vabs/budget.py). Niente rete."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests.test_step11 import env, run  # noqa: E402  (installa gli stub di openai/httpx)
from vabs import budget, core, llm_router  # noqa: E402

BUDGET_VARS = ("VABS_BUDGET_CLAUDE_USD_DAY", "VABS_BUDGET_FREE_TOKENS_DAY", "VABS_BUDGET_TOKENS_DAY_GROQ")


def _clean(**kw):
    base = {k: v for k, v in os.environ.items() if k not in BUDGET_VARS}
    base.update(kw)
    return mock.patch.dict(os.environ, base, clear=True)


def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_limiti_e_conteggi():
    now = time.time()
    with tempfile.TemporaryDirectory() as d, _clean(VABS_BUDGET_FREE_TOKENS_DAY="1000", VABS_BUDGET_TOKENS_DAY_GROQ="300",
                                                    VABS_BUDGET_CLAUDE_USD_DAY="0.5"):
        r = Path(d) / "router.jsonl"
        _write(r, [{"t": now - 10, "event": "ok", "slot": "groq/x", "tokens": 400},
                   {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now - 60)), "event": "ok", "slot": "gemini/y",
                    "tokens": 100},                                                       # riga vecchia: solo "ts"
                   {"t": now - 2 * 86400, "event": "ok", "slot": "groq/x", "tokens": 9999},   # fuori dalle 24 ore
                   {"t": now - 5, "event": "ok", "slot": "ollama/q", "tokens": 5000, "local": True},  # locale: niente quota
                   {"t": now - 5, "event": "failure", "slot": "groq/x", "tokens": 7777}])
        assert budget.free_used(r) == 500 and budget.free_used(r, "groq") == 400
        assert budget.provider_over(r, "groq") and not budget.provider_over(r, "gemini")
        assert budget.free_over(r) == ""                                                  # 500 < 1000
        c = Path(d) / "core.jsonl"
        _write(c, [{"t": now - 1, "event": "CORE_TURN", "cost_usd": 0.3}, {"t": now - 1, "event": "TRIAGE", "cost_usd": 0.25}])
        assert abs(budget.claude_spent(c) - 0.55) < 1e-9 and "0.55 $" in budget.claude_over(c)
    with _clean(VABS_BUDGET_FREE_TOKENS_DAY="abc"):
        assert budget.free_limit() == 0 and budget.claude_usd_limit() == 0              # valori non validi = nessun tetto
        assert budget.claude_over("/nonesiste") == "" and budget.status_lines("/x", "/y") == []


def test_router_salva_entrata_uscita_e_fonte():
    with env() as e, _clean():
        e.free.attest("groq")
        e.router.reload()
        out = run(e.router.chat([{"role": "user", "content": "ciao a tutti"}]))
        assert out["text"]
        rows = [json.loads(x) for x in e.router.log_path.read_text().splitlines()]
        ok = [x for x in rows if x["event"] == "ok"][-1]
        assert ok["src"] == "stima" and ok["tin"] > 0 and ok["tout"] >= 0 and ok["tokens"] == ok["tin"] + ok["tout"]
        assert "t" in ok
        text = "\n".join(e.router.quota_text())
        assert "in " in text and "/out " in text and "api 0/1" in text and "Costo dei modelli gratuiti: 0" in text


def test_tetto_dei_gratuiti_ferma_le_richieste():
    with env() as e:
        e.free.attest("groq")
        e.router.reload()
        _write(e.router.log_path, [{"t": time.time(), "event": "ok", "slot": "groq/x", "tokens": 50}])
        with _clean(VABS_BUDGET_FREE_TOKENS_DAY="40"):
            try:
                run(e.router.chat([{"role": "user", "content": "ciao"}]))
                raise AssertionError("richiesta partita oltre il tetto")
            except llm_router.AllProvidersFailed as ex:
                assert str(ex).startswith("STOP: tetto dei modelli gratuiti")
        with _clean(VABS_BUDGET_TOKENS_DAY_GROQ="40"):
            assert all(s.provider.name != "groq" or not e.router._terms_ok("groq") for s in e.router.slots)
        with _clean():
            assert e.router._terms_ok("groq")                                            # senza tetti: invariato


def test_claude_fermo_al_tetto_di_spesa():
    with tempfile.TemporaryDirectory() as d, _clean(VABS_BUDGET_CLAUDE_USD_DAY="1"):
        c = core.ClaudeCore(Path(d), log_path=Path(d) / "core.jsonl")
        c.binary = sys.executable
        c.enabled = True
        _write(c.log_path, [{"t": time.time(), "event": "CORE_TURN", "cost_usd": 1.2}])
        with mock.patch("vabs.claude_access.blocked", return_value=False):
            assert c.budget_stop and not c.active
            assert any("FERMO: tetto di spesa di Claude" in x for x in c.status_lines())
            lines = core.consumption(c.log_path)
            assert any("costo stimato riportato da Claude Code: 1.2000 $" in x for x in lines)
            assert any("tetto Claude: 1.20 / 1 $" in x for x in lines)
        _write(c.log_path, [{"t": time.time() - 2 * 86400, "event": "CORE_TURN", "cost_usd": 5}])
        budget._cache.clear()   # riscrittura in pochi ms con stessa dimensione = cache valida (il log vero cresce soltanto)
        assert c.budget_stop == ""                                                      # finestra di 24 ore scorsa


def test_diagnostica_avvisa_chiave_api_senza_tetto():
    from vabs import diagnostics
    src = (ROOT / "vabs" / "diagnostics.py").read_text()
    assert 'claude_access.mode() == "api_key" and not budget.claude_usd_limit()' in src
    assert "VABS_BUDGET_CLAUDE_USD_DAY" in (ROOT / "vabs" / "budget.py").read_text()
    del diagnostics


def test_windows_autocollaudo_rifiutato_e_kill_albero():
    """fix129 (audit): l'autocollaudo usa killpg/systemctl → rifiutato su Windows; escalate ferma l'albero con taskkill."""
    import argparse
    from vabs import escalate, oscompat
    assert oscompat.linux_only(argparse.Namespace(autocollaudo="rapido")) == ""   # fix135b: anche su Windows/macOS
    assert oscompat.linux_only(argparse.Namespace(autocollaudo=None, dispositivi=["elenco"])) == ""
    calls = []

    class P:
        pid, returncode = 4242, None

        def kill(self):
            calls.append("kill")
    saved = getattr(escalate.os, "killpg", None)
    try:
        if saved is not None:
            delattr(escalate.os, "killpg")                    # come su Windows: os.killpg non esiste
        with mock.patch("vabs.oscompat.kill_tree", lambda pid, hard=False, **k: calls.append((pid, hard))):
            escalate._kill(P())
    finally:
        if saved is not None:
            escalate.os.killpg = saved
    assert calls == [(4242, True)]


def test_script_windows_e_guida():
    """fix129c: install.ps1 regge lo stderr di `py` in PowerShell 5.1, vuole Python a 64 bit, non scambia WSL per
    Git Bash, usa DOMINIO\\utente per icacls; uninstall.ps1 spiega se V.A.B.S è aperto; guida Windows EN/IT onesta."""
    ps = (ROOT / "install.ps1").read_text()
    fp = ps[ps.index("function Find-Python"):ps.index("if ($Update)")]
    assert '$ErrorActionPreference = "Continue"' in fp and "struct.calcsize('P') == 8" in ps and '"-$v-64"' in fp
    assert "PROCESSOR_ARCHITEW6432" in ps and "WindowsIdentity]::GetCurrent().Name" in ps
    assert "System32|WindowsApps" in ps
    un = (ROOT / "uninstall.ps1").read_text()
    assert "try { Remove-Item -Recurse -Force $p" in un and "catch" in un
    for lang, word in (("en", "not yet tested on a real Windows computer"), ("it", "non ancora provato su un computer Windows vero")):
        base = ROOT / "pubblico" if (ROOT / "pubblico" / "docs").is_dir() else ROOT   # privato | copia pubblica
        g = (base / "docs" / lang / "WINDOWS.md").read_text()
        assert word in g and "--dpapi" in g and "Git Bash" in g and "install.ps1 -Update" in g and "uninstall.ps1" in g


def test_ollama_models_percorso_windows_e_hook_git():
    from vabs import local_models
    with _clean(OLLAMA_MODELS="D:\\modelli"):
        assert str(local_models.user_models_dir()) == "D:\\modelli"
    with _clean(OLLAMA_MODELS="qwen2.5:1.5b"):           # elenco di modelli (override del router): non è un percorso
        assert local_models.user_models_dir().name == "models"
    src = (ROOT / "vabs" / "undo.py").read_text()
    assert '"core.hooksPath=" + os.devnull' in src and "hooksPath=/dev/null" not in src


def test_nvidia_solo_con_conferma_mai_ospiti_e_ping_senza_richieste():
    """fix129d: NVIDIA API Trial Terms (§1.2 solo prova, §4.2 niente ad altri): conferma dell'utente, mai ospiti;
    ping/list_models non mandano nulla ai provider non confermati (prima Gemini riceveva il ping)."""
    from tests.test_step11 import ST
    from vabs import provider_terms
    with env() as e, _clean():
        os.environ["NVIDIA_API_KEY"] = "nvapi-" + "q7" * 20
        os.environ["GEMINI_API_KEY"] = "AIza" + "k3" * 18
        for n in ("groq", "nvidia", "gemini"):
            e.free.attest(n)
        e.router.reload()
        try:
            assert any(sl.provider.name == "nvidia" for sl in e.router.slots)
            assert not e.router._terms_ok("nvidia") and not e.router._terms_ok("gemini")
            ST.calls.clear()
            res = run(e.router.ping(every_model=True))
            skipped = [r for r in res if r[0].split("/")[0] in ("nvidia", "gemini")]
            assert skipped and all(not ok and msg.startswith("saltato") for _, ok, msg in skipped)
            gated = {sl.model for sl in e.router.slots if sl.provider.name in ("nvidia", "gemini")}
            groq = {sl.model for sl in e.router.slots if sl.provider.name == "groq"}
            assert gated and not (set(ST.calls) & (gated - groq)) and set(ST.calls) & groq   # solo groq ha ricevuto
            lm = run(e.router.list_models())
            assert any(v == ["saltato: condizioni del provider non confermate"] for v in lm.values())
            provider_terms.confirm_nvidia()
            assert provider_terms.nvidia_ok() and e.router._terms_ok("nvidia")
            tok = llm_router.EXCLUDE.set(llm_router.EXCLUDE.get() | provider_terms.GUEST_EXCLUDED)   # come agent.py
            try:
                assert not e.router._terms_ok("nvidia") and not e.router._terms_ok("gemini")
            finally:
                llm_router.EXCLUDE.reset(tok)
            assert provider_terms.revoke_nvidia() and not e.router._terms_ok("nvidia")
        finally:
            os.environ.pop("NVIDIA_API_KEY", None)
            os.environ.pop("GEMINI_API_KEY", None)
    src = (ROOT / "vabs" / "agent.py").read_text()
    assert "guest_exclusions(" in src


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix129: {len(tests)}/{len(tests)} OK")
