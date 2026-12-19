"""
test_fix28 — F3c: modelli LOCALI gratuiti (Ollama) senza saturare il PC: hardware e budget di RAM, catalogo, prova reale
(token/s, RAM), aggiunta al provider locale solo con Sì/No, router senza chiave per localhost. Niente rete (HTTP finto).
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import perms  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import core, local_models as lm  # noqa: E402
from vabs.mcp_server import Team  # noqa: E402
from vabs.providers import load_providers  # noqa: E402

HW = {"ram_total": 7.6, "ram_free": 5.0, "cores": 12.0, "load": 0.2}


def fake_http(tags=None, gen=None, ps=None, fail=False):
    calls = []

    def http(method, path, body=None, timeout=10):
        calls.append((method, path, body))
        if fail:
            raise OSError("connessione rifiutata")
        if path == "/api/tags":
            return {"models": [{"name": n, "size": int(gb * 2**30)} for n, gb in (tags or {}).items()]}
        if path == "/api/generate":
            return gen or {}
        if path == "/api/ps":
            return ps or {"models": []}
        return {}
    http.calls = calls
    return http


def test_hardware_and_budget():
    with tempfile.NamedTemporaryFile("w", suffix="meminfo", delete=False) as f:
        f.write("MemTotal:        7972000 kB\nMemFree: 1 kB\nMemAvailable:    5242880 kB\n")
    hw = lm.hardware(f.name, vram_fn=lambda: 0.0)
    assert hw["ram_total"] == 7.6 and hw["ram_free"] == 5.0 and hw["cores"] >= 1
    assert lm.budget(hw) == 3.0                                         # 60% della RAM libera
    assert lm.budget({"ram_total": 8, "ram_free": 16}) == lm.max_gb({"ram_total": 8}) == 3.6   # mai oltre ~45% della RAM totale
    c = {x["model"]: x for x in lm.candidates({"ram_total": 8.0, "ram_free": 4.0})}   # budget 2.4 GB
    assert c["qwen2.5:3b"]["fits"] and not c["qwen3:4b"]["fits"] and not c["gemma2:2b"]["tools"]


def test_runtime_and_report():
    rt = lm.runtime(fake_http(tags={"qwen2.5:1.5b": 1.9}))
    assert rt["server"] and rt["installed"] == {"qwen2.5:1.5b": 1.9}
    assert not lm.runtime(fake_http(fail=True))["server"]
    rep = "\n".join(lm.report(fake_http(tags={"qwen2.5:1.5b": 1.9}), lambda: HW))
    assert "budget per un modello locale: 3.0 GB" in rep and "scaricato" in rep and "CPUQuota=600%" in rep


def test_benchmark_verdicts():
    async def go():
        ok = await lm.benchmark("qwen2.5:1.5b", fake_http(gen={"eval_count": 100, "eval_duration": 10e9, "load_duration": 2e9,
                                                             "response": "Il limite..."},
                                                        ps={"models": [{"name": "qwen2.5:1.5b", "size": int(2.2 * 2**30)}]}), lambda: HW)
        assert ok["ok"] and ok["tok_s"] == 10.0 and ok["ram_gb"] == 2.2 and ok["verdict"] == "ok" and ok["threads"] == 6
        slow = await lm.benchmark("x", fake_http(gen={"eval_count": 10, "eval_duration": 10e9},
                                                 ps={"models": [{"name": "x", "size": 5 * 2**30}]}), lambda: HW)
        assert "lento" in slow["verdict"] and "budget" in slow["verdict"]
        bad = await lm.benchmark("x", fake_http(fail=True), lambda: HW)
        assert not bad["ok"]
    run(go())


def test_apply_adds_local_provider_and_router_needs_no_key():
    with env() as e:
        assert "aggiunto" in lm.apply(e.home, "qwen2.5:1.5b")
        assert "aggiunto" in lm.apply(e.home, "gemma2:2b")
        assert "già" in lm.apply(e.home, "gemma2:2b")
        provs, _, errors = load_providers(e.home)
        p = provs["ollama"]
        assert not errors and p.base_url.startswith("http://127.0.0.1:11434") and list(p.default_models) == ["gemma2:2b", "qwen2.5:1.5b"]   # fix179: il più capace davanti
        e.router.reload()
        assert any(s.model == "qwen2.5:1.5b" for s in e.router.slots)     # attivo senza chiave (localhost)
        assert "locale-senza-chiave" in e.router._keys(p)


def test_adding_a_local_model_always_asks():
    async def go():
        with env() as e:
            p, a = perms(e.work, answer=False)
            ok, _ = await core.decide(p, "mcp__vabs__aggiungi_modello_locale", {"modello": "qwen2.5:1.5b"})
            assert not ok and a.asked
            assert not (await core.decide(None, "mcp__vabs__aggiungi_modello_locale", {}))[0]
            assert (await core.decide(p, "mcp__vabs__prova_modello_locale", {}))[0]
            orig = lm.runtime
            try:
                lm.runtime = lambda: {"ollama": None, "server": False, "installed": {}}
                out = await Team(e.work, home=e.home, data=e.data).prova_modello_locale("qwen2.5:1.5b")
                assert out.startswith("ERRORE") and "installato" in out
                lm.runtime = lambda: {"ollama": "/x", "server": True, "installed": {"gemma2:2b": 1.6}}
                out = await Team(e.work, home=e.home, data=e.data).prova_modello_locale("qwen2.5:1.5b")
                assert "scarica_modello_locale" in out and "1.4 GB" in out
            finally:
                lm.runtime = orig
    run(go())


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f) and f.__module__ == __name__]
    fails = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
        except Exception:  # noqa: BLE001
            fails += 1
            print(f"  FAIL  {name}\n" + "".join("      " + l for l in traceback.format_exc().splitlines(True)))
    print(f"\n{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
