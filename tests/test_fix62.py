"""
test_fix62 (P1) — app web: dopo /clear e /new la chat vecchia sparisce davvero. Il server scarta gli eventi
vecchi (chi riapre l'app non rivede la chat precedente) ed emette «cleared»; l'app lo usa per svuotare il log.
Gli eventi degli ospiti restano ai loro dispositivi. Niente rete.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix32 import _srv  # noqa: E402
from tests.test_fix20 import ahandle  # noqa: E402

from vabs import roles  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


async def _chat_then(cmd: str):
    with tempfile.TemporaryDirectory() as d:
        srv, agent, ck = _srv(Path(d))
        roles.set_password(Path(d), "segreta123")
        ck += f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
        await ahandle(srv, "POST", "/api/send", {"text": "messaggio vecchio"}, cookie=ck)
        await srv.task
        srv.hub.push("user", guest="g1", text="ospite")
        st, _, b = await ahandle(srv, "GET", "/api/events?since=0&wait=0", cookie=ck)
        assert any(e.get("text") == "messaggio vecchio" for e in b["events"])
        await ahandle(srv, "POST", "/api/send", {"text": cmd}, cookie=ck)
        await srv.task
        st, _, b = await ahandle(srv, "GET", "/api/events?since=0&wait=0", cookie=ck)   # app riaperta
        return agent, srv, b


def test_clear_dimentica_la_chat_vecchia():
    agent, srv, b = asyncio.run(_chat_then("/clear"))
    assert agent.cleared
    assert not any(e.get("text") == "messaggio vecchio" for e in b["events"]), b["events"]
    assert any(e["type"] == "cleared" for e in b["events"])
    assert any(e.get("guest") == "g1" for e in srv.hub.events)      # l'ospite non perde la sua chat


def test_new_come_clear():
    agent, srv, b = asyncio.run(_chat_then("/new"))
    assert agent.cleared
    assert not any(e.get("text") == "messaggio vecchio" for e in b["events"])


def test_app_svuota_il_log():
    html = (ROOT / "vabs" / "web_static" / "index.html").read_text()
    assert 'case "cleared"' in html


def test_p20_si_no_visibili_con_titolo_lungo():
    """P20: titolo del Sì/No lunghissimo (comando con heredoc) → i pulsanti devono restare dentro lo schermo."""
    from textual.app import App
    from vabs.tui import ConfirmScreen
    lungo = "Claude vuole eseguire un comando. Da confermare: " + " ".join(f"«parte{i} (motivo lungo)»" for i in range(120))

    class A(App):
        def on_mount(self):
            self.push_screen(ConfirmScreen(lungo, "riga\n" * 80))

    async def go():
        async with A().run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            scr = pilot.app.screen
            for bid in ("#yes", "#no"):
                r = scr.query_one(bid).region
                assert r.height > 0 and r.y + r.height <= 30, (bid, r)
    asyncio.run(go())
    html = (ROOT / "vabs" / "web_static" / "index.html").read_text()
    assert 'scrollIntoView({block: "end"})' in html and "max-height:22vh" in html


if __name__ == "__main__":
    import traceback
    n = bad = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            n += 1
            try:
                f(); print("ok  ", k)
            except Exception:  # noqa: BLE001
                bad += 1; print("FAIL", k); traceback.print_exc()
    print(f"{n - bad}/{n} test_fix62")
    sys.exit(1 if bad else 0)
