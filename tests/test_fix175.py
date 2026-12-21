"""test_fix175 — notify_me: notifica all'utente subito o con ritardo (web: chat + Web Push; voce negata; senza UI = notifica di sistema)."""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests.stubs")  # noqa: F401,E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox, TOOL_SCHEMAS  # noqa: E402


def _box(d: str) -> ToolBox:
    async def conf(t, det):
        return True
    return ToolBox(Path(d), AgentIgnore(Path(d)), conf, snapshots=False)


def test_schema_e_prompt():
    names = {t["function"]["name"] for t in TOOL_SCHEMAS}
    assert "notify_me" in names
    src = Path("vabs/mcp_server.py").read_text()
    assert '"notifica"' in src and "async def notifica" in src
    assert '"notifica": "notify_me"' in Path("vabs/core.py").read_text()


def test_webui_notifica_subito_e_con_ritardo():
    from vabs import webui, push
    sent = []
    old = push.notify_bg
    push.notify_bg = lambda data, title, body="", **kw: sent.append((title, body))
    try:
        # banco di prova leggero: la UI vera dell'app web
        ui = webui.WebUI.__new__(webui.WebUI)
        ui.deny_confirms = False; ui._notify_tasks = set(); ui.push_data = Path("/nonexistent")
        pushed = []
        class Hub:
            def push(self, kind, **kw): pushed.append((kind, kw))
        ui.hub = Hub(); ui.redact = lambda t: t

        async def run():
            ok, _ = ui.notify_me("ciao", 0)
            assert ok
            ok2, _ = ui.notify_me("dopo", 1)
            assert ok2
            await asyncio.sleep(0.1)
            assert any("ciao" in str(k) for k in pushed) and not any("dopo" in str(k) for k in pushed)
            await asyncio.sleep(1.2)
            assert any("dopo" in str(k) for k in pushed)
            assert ("V.A.B.S", "ciao") in sent
            ui.deny_confirms = True
            assert ui.notify_me("x", 0)[0] is False   # voce: negato
            ui.deny_confirms = False
            for i in range(10):
                ui.notify_me("a", 30)
            assert ui.notify_me("b", 30)[0] is False   # max 10 in attesa
            for t in list(ui._notify_tasks):
                t.cancel()
        asyncio.run(run())
    finally:
        push.notify_bg = old


def test_strumento_valida_e_usa_la_ui():
    with tempfile.TemporaryDirectory() as d:
        box = _box(d)
        calls = []
        box.notify = lambda t, s: (calls.append((t, s)) or (True, ""))
        r = asyncio.run(box.execute("notify_me", {"text": "ciao", "seconds": 15}))
        assert r.ok and calls == [("ciao", 15)], (r.text, calls)
        asyncio.run(box.execute("notify_me", {"text": "x" * 500, "seconds": 99999}))
        assert len(calls[-1][0]) == 200 and calls[-1][1] == 3600
        assert not asyncio.run(box.execute("notify_me", {"text": "  "})).ok
        assert not asyncio.run(box.execute("notify_me", {"text": "a", "seconds": "abc"})).ok
        box.notify = lambda t, s: (False, "voce")
        assert not asyncio.run(box.execute("notify_me", {"text": "a"})).ok


def test_senza_ui_notifica_di_sistema():
    from vabs import osservice
    seen = []
    old = osservice.notify
    osservice.notify = lambda title, body, run=None: seen.append((title, body)) or True
    try:
        with tempfile.TemporaryDirectory() as d:
            box = _box(d)
            async def go():
                r = await box.execute("notify_me", {"text": "ciao", "seconds": 0})
                assert r.ok
                await asyncio.sleep(0.2)
            asyncio.run(go())
        assert seen == [("V.A.B.S", "ciao")], seen
    finally:
        osservice.notify = old


def test_ospiti_non_hanno_lo_strumento():
    from vabs.tools import GUEST_TOOLS
    assert "notify_me" not in GUEST_TOOLS


def test_chiamata_scritta_come_testo_dai_modelli_piccoli():
    """fix176: {"name": "notify_me", "arguments": {...}} scritto come TESTO (Ollama 1.5b) diventa una chiamata vera, non graffe in chat."""
    from vabs.agent import text_tool_call
    ok = {"notify_me", "read_file"}
    c = text_tool_call('{"name": "notify_me", "arguments": {"seconds": 5, "text": "ciao"}}', ok)
    assert c and c["name"] == "notify_me" and c["arguments"] == {"seconds": 5, "text": "ciao"}
    assert text_tool_call('```json\n{"name": "notify_me", "arguments": {"text": "x"}}\n```', ok)
    assert text_tool_call('{"name": "notify_me", "parameters": {"text": "x"}}', ok)
    assert text_tool_call('{"name": "run_bash", "arguments": {"command": "ls"}}', ok) is None      # strumento non disponibile
    assert text_tool_call('Ecco: {"name": "notify_me", "arguments": {}}', ok) is None               # testo normale + JSON: no
    assert text_tool_call('{"name": "notify_me", "arguments": {}, "extra": 1}', ok) is None
    assert text_tool_call('{"name": "notify_me", "arguments": "non json"}', ok) is None
    assert text_tool_call("", ok) is None and text_tool_call("ciao", ok) is None


def test_una_sola_chiamata_testuale_per_turno():
    """fix176b: dopo l'esecuzione il modello piccolo riscriveva la stessa chiamata → 10 notifiche in coda (loop)."""
    src = Path("vabs/agent.py").read_text()
    assert "text_call_done = False" in src and "if text_call_done:" in src and "text_call_done = True" in src


def _home(home):
    old = Path.home
    Path.home = classmethod(lambda cls: home)
    return old


def test_offer_file_percorsi_e_ultimi_file():
    """fix177: percorso assoluto/alias accettati; folder+newest = i N file più recenti; cartelle non ammesse rifiutate."""
    import os
    from vabs import attachments as A
    with tempfile.TemporaryDirectory() as d:
        home = Path(d).resolve(); (home / "Scaricati").mkdir(); (home / "Documenti").mkdir(); (home / ".ssh").mkdir()
        for i, n in enumerate(("a.pdf", "b.jpg", "c.png", "d.txt")):
            f = home / "Scaricati" / n; f.write_bytes(b"x" * (i + 1)); os.utime(f, (1000 + i, 1000 + i))
        (home / "Scaricati" / ".nascosto").write_bytes(b"x")
        old = _home(home)
        try:
            assert A.normalize_rel(str(home / "Scaricati" / "a.pdf")) == "Scaricati/a.pdf"
            assert A.normalize_rel("~/Scaricati/a.pdf") == "Scaricati/a.pdf"
            assert A.normalize_rel("downloads/a.pdf") == "Scaricati/a.pdf" and A.normalize_rel("scaricati/a.pdf") == "Scaricati/a.pdf"
            assert A.normalize_rel("/etc/passwd") == "/etc/passwd"
            assert A.newest("Scaricati", 1) == ["Scaricati/d.txt"]
            assert A.newest("Scaricati", 3) == ["Scaricati/d.txt", "Scaricati/c.png", "Scaricati/b.jpg"]
            assert A.newest(str(home / "Scaricati"), 1) == ["Scaricati/d.txt"]
            assert A.newest(".ssh", 1) is None and A.newest("/etc", 1) is None and A.newest("..", 1) is None
            offered = []
            with tempfile.TemporaryDirectory() as w:
                box = _box(w)
                box.offer = lambda rels, name, size: (offered.append((list(rels), name)) or True)
                r = asyncio.run(box.execute("offer_file", {"folder": "Scaricati", "newest": 3}))
                assert r.ok and offered[-1][0] == ["Scaricati/d.txt", "Scaricati/c.png", "Scaricati/b.jpg"], (r.text, offered)
                r = asyncio.run(box.execute("offer_file", {"path": str(home / "Scaricati" / "a.pdf")}))
                assert r.ok and offered[-1][0] == ["Scaricati/a.pdf"], (r.text, offered)
                r = asyncio.run(box.execute("offer_file", {"folder": "Scaricati"}))   # senza numero = l'ultimo
                assert r.ok and offered[-1][0] == ["Scaricati/d.txt"]
                assert not asyncio.run(box.execute("offer_file", {"folder": "/etc", "newest": 1})).ok
                assert not asyncio.run(box.execute("offer_file", {"path": "/etc/passwd"})).ok
        finally:
            Path.home = old


def test_spinta_se_dice_notifica_senza_chiamare_lo_strumento():
    """fix177: il modello gratuito scriveva «notifica programmata» senza notify_me → una sola spinta (niente Claude da $0,08)."""
    src = Path("vabs/agent.py").read_text()
    assert "notify_nudge" in src and "ran_tools.add" in src and "NESSUNA notifica è stata" in src


if __name__ == "__main__":
    fails = tot = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            tot += 1
            try:
                fn()
                print("OK", name)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("KO", name, repr(e))
    print(f"test_fix175: {tot - fails}/{tot}")
    sys.exit(1 if fails else 0)
