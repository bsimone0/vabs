"""fix119: modello locale predefinito qwen2.5:1.5b (Apache-2.0) al posto di qwen2.5:3b (Qwen Research License).

Il 3B resta nel catalogo e si può scegliere, ma non è più il predefinito da nessuna parte: providers.json, esempi dello
strumento MCP, limiti systemd. Report e download avvisano della licenza solo ricerca/valutazione dei due modelli 3B Qwen.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
__import__("tests.stubs")  # noqa: E402,F401  (openai/httpx finti: niente rete)
from vabs import local_models as lm  # noqa: E402

HW = {"ram_total": 8.0, "ram_free": 5.0, "cores": 8, "load": 0.5, "vram": 0.0}


def fake_http(tags=None, pull=None):
    def http(method, path, body=None, timeout=0):
        if path == "/api/tags":
            return {"models": [{"name": k, "size": v * 2**30} for k, v in (tags or {}).items()]}
        if path == "/api/pull":
            (tags if tags is not None else {}).update({body["model"]: 1.9})
            return pull or {"status": "success"}
        raise OSError(path)
    return http


def test_predefinito_e_licenze():
    assert lm.DEFAULT_MODEL == "qwen2.5:1.5b"
    names = [c[0] for c in lm.CATALOG]
    assert lm.DEFAULT_MODEL in names and lm.DEFAULT_MODEL not in lm.NO_TOOLS
    assert {"qwen2.5:3b", "qwen2.5-coder:3b"} == lm.RESEARCH_ONLY and lm.RESEARCH_ONLY <= set(names)   # ancora selezionabili
    assert lm.DEFAULT_MODEL not in lm.RESEARCH_ONLY


def test_providers_json_usa_il_predefinito():
    cfg = json.loads((ROOT / "providers.json").read_text(encoding="utf-8"))
    oll = [p for p in cfg.get("providers", []) if p.get("name") == lm.PROVIDER]
    if oll:   # nella copia pubblica non c'è un provider locale preconfigurato
        assert lm.DEFAULT_MODEL in oll[0]["models"] and "qwen2.5:3b" not in oll[0]["models"]   # fix179: il più capace può stare davanti


def test_nessun_riferimento_al_vecchio_predefinito():
    for rel in ("providers.json", "systemd/ollama-vabs.conf", "vabs/mcp_server.py"):
        assert "qwen2.5:3b" not in (ROOT / rel).read_text(encoding="utf-8"), rel
    assert "es. qwen2.5:1.5b, il predefinito" in (ROOT / "vabs/mcp_server.py").read_text(encoding="utf-8")


def test_report_segna_predefinito_e_licenza():
    rep = "\n".join(lm.report(fake_http(tags={}), lambda: HW))
    line3 = next(r for r in rep.splitlines() if "qwen2.5:3b " in r)
    line15 = next(r for r in rep.splitlines() if "qwen2.5:1.5b " in r)
    assert "predefinito" in line15 and "Qwen Research" not in line15
    assert "Qwen Research" in line3 and "predefinito ·" not in line3 and "non più predefinito" in line3
    assert "Qwen Research" in next(r for r in rep.splitlines() if "qwen2.5-coder:3b " in r)


def test_pull_avvisa_solo_per_i_modelli_solo_ricerca():
    assert "ATTENZIONE" in lm.pull("qwen2.5:3b", fake_http(tags={}), lambda: HW)
    out = lm.pull("qwen2.5:1.5b", fake_http(tags={}), lambda: HW)
    assert out.startswith("✓") and "ATTENZIONE" not in out


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print("OK  ", t.__name__)
        except Exception as e:  # noqa: BLE001
            print("FAIL", t.__name__, repr(e)[:400])
    print(f"{ok}/{len(tests)} OK")
