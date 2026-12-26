"""
fix239 (decisione dell'utente): il cervello delega ai gratuiti SOLO le letture grandi e i compiti lunghi o ripetitivi,
non «sempre». Prompt, descrizione di `delega`, istruzioni MCP e traduzioni dicono la stessa regola; tolto l'avviso
«poche deleghe», che avrebbe rimproverato il comportamento voluto. Niente rete.
Esecuzione:   python -m tests.test_fix239
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tests.stubs  # noqa: E402,F401
from tests.test_step11 import run  # noqa: E402
from vabs import core, i18n_en, mcp_server  # noqa: E402

RULE = "delega SOLO letture grandi e compiti lunghi o ripetitivi; il resto fallo tu direttamente"
OLD = ("DELEGA sempre", "di tua conoscenza", "bozze di testo, modifiche semplici", "Ordine per ogni lavoro", "USALO PER PRIMO")


def test_prompt_nuova_regola_e_non_piu_lungo():
    p = core.CORE_PROMPT
    assert RULE in p and "tutto il resto" in p
    assert not [s for s in OLD if s in p]
    assert len(p) <= 5041, len(p)                                # lunghezza prima di fix239


def test_prompt_conserva_strumenti():
    p = core.CORE_PROMPT
    for name in ("delega", "cerca_web", "offri_file", "copia_file", "notifica", "ripara", "ricorda", "cerca_note",
                 "quota", "trova_modelli_gratis"):
        assert f"mcp__vabs__{name}" in p, name
    assert "SQUADRA INSUFFICIENTE" in p and "VERIFICA" in p and "Deleghe a pezzi" in p


def test_squadra_mcp_e_traduzioni():
    desc = mcp_server.TOOLS[0]["description"]
    assert "SOLO per letture grandi" in desc and "lunghi o ripetitivi" in desc and "USALO PER PRIMO" not in desc
    assert len(desc) <= 449, len(desc)
    assert desc in i18n_en.EN

    async def go():
        team = type("Team", (), {"__getattr__": lambda self, name: None})()
        r = await mcp_server.Server(team).handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        text = r["result"]["instructions"]
        assert "letture grandi e compiti lunghi o ripetitivi" in text and text in i18n_en.EN
    run(go())


def test_niente_avviso_poche_deleghe():
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / "core.jsonl"
        log.write_text(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": "CORE_TURN", "claude_tools": 40,
                                   "team": {}, "subagents": {}, "by_model": {}}) + "\n")
        rep = "\n".join(core.consumption(log))
    assert "1 richieste" in rep and "in prima persona: 40" in rep   # il record è stato letto davvero
    assert "poche deleghe" not in rep
    assert not [k for k in i18n_en.EN if "poche deleghe" in k]


def main() -> int:
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print(f"OK   {t.__name__}")
        except Exception:  # noqa: BLE001
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
