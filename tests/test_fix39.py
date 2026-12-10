"""
test_fix39 — G3 lavori in background (vabs/background.py + webui): «… e avvisami» / /bg avviano un agente separato,
la chat principale resta libera, Sì/No con [lavoro N], avviso a fine lavoro (chat + push), massimo 2 insieme,
stop, il server web non si spegne con un lavoro a metà, solo admin. Agenti finti / router finto: niente rete.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix20 import ahandle, make  # noqa: E402
from tests.test_fix24 import _agent  # noqa: E402
from tests.test_step11 import env  # noqa: E402

from vabs import background, roles, webui  # noqa: E402
from vabs.background import BgManager, strip_request  # noqa: E402


class SlowAgent:
    def __init__(self, ui, confirm, gate, ask=False, boom=False):
        self.ui, self.confirm, self.gate, self.ask, self.boom = ui, confirm, gate, ask, boom
        self.last_reply = ""

    async def run_turn(self, text):
        self.ui.tool_start("read_file", {})
        if self.ask:
            await self.confirm("Eseguire rm?", "rm x")
        await self.gate.wait()
        if self.boom:
            raise RuntimeError("guasto")
        self.last_reply = "fatto: " + text


def test_phrases():
    assert strip_request("controlla i log e avvisami") == "controlla i log"
    assert strip_request("Riassumi il README, avvisami quando hai finito.") == "Riassumi il README"
    assert strip_request("in background: cerca le notizie di oggi") == "cerca le notizie di oggi"
    assert strip_request("pulisci la cartella download in sottofondo") == "pulisci la cartella download"
    assert strip_request("fammi sapere quando è pronto") is None or len(strip_request("fammi sapere quando è pronto")) >= 3
    for t in ("ciao", "come funziona avvisami?x", "spiegami le notifiche", "e avvisami"):
        assert strip_request(t) is None, t


def test_manager_limit_confirm_notify_stop_error():
    async def go():
        gate, notes, asked, cleaned = asyncio.Event(), [], [], []

        async def confirm(t, d):
            asked.append(t)
            return True

        def mk(ui, conf):
            agent = SlowAgent(ui, conf, gate, ask=("chiedi" in ui.job.task), boom=("rompi" in ui.job.task))

            async def cleanup():
                cleaned.append(1)
            return agent, cleanup
        m = BgManager(mk, confirm, lambda t, b: notes.append((t, b)))
        j1, _ = m.start("compito chiedi")
        j2, _ = m.start("compito rompi")
        j3, why = m.start("terzo")
        assert j3 is None and "2 lavori" in why and len(m.running()) == 2
        await asyncio.sleep(0.05)
        assert asked == ["[lavoro 1] Eseguire rm?"] and "read_file" in j1.line()
        gate.set()
        await asyncio.sleep(0.05)
        assert j1.state == "finito" and j1.result == "fatto: compito chiedi" and j2.state == "errore" and "guasto" in j2.result
        assert any("lavoro 1 finito" in t for t, _ in notes) and any("lavoro 2 errore" in t for t, _ in notes) and len(cleaned) == 2
        gate.clear()
        j4, _ = m.start("lungo")
        await asyncio.sleep(0.02)
        assert m.stop(j4.id) and not m.stop(99)
        await asyncio.sleep(0.05)
        assert j4.state == "fermato" and len(cleaned) == 3 and "#3" in m.lines()[0]
    asyncio.run(go())


def test_real_agent_in_background():
    async def go():
        with env() as e:
            notes = []
            ag, fr, tb = _agent(e, None, [{"text": "risposta del lavoro"}])
            m = BgManager(lambda ui, conf: (setattr(ag, "ui", ui) or ag, None), tb.confirm, lambda t, b: notes.append((t, b)))
            j, _ = m.start("riassumi il progetto")
            await j.runner
            assert j.state == "finito" and j.result == "risposta del lavoro" and j.session_id == ag.session.id, (j.state, j.result)
            assert notes and "finito" in notes[0][0]
    asyncio.run(go())


def test_web_background_while_busy_admin_only():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, agent = make()
            srv.data = d
            gate, notes = asyncio.Event(), []
            srv.bg = BgManager(lambda ui, conf: (SlowAgent(ui, conf, gate), None), srv.ui.confirm, lambda t, b: notes.append(t))
            from tests.stubs import trusted_device
            ck = "vabs_s=" + srv.new_session() + "; " + trusted_device(d, srv.token)
            roles.set_password(d, "segreta123")
            roles.set_voice(d, True)
            ack = ck + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
            st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "controlla i log e avvisami"}, cookie="vabs_s=" + srv.new_session())
            assert not srv.bg.jobs                                           # non fidato (fix54: fidato = admin): niente lavori in background
            await asyncio.sleep(0.05)
            st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "controlla i log e avvisami"}, cookie=ack)
            assert st.startswith("202") and srv.bg.jobs[0].task == "controlla i log"
            assert srv.idle_for() == 0.0                                     # non si spegne a lavoro in corso
            st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "ciao"}, cookie=ack)
            assert st.startswith("202")                                      # chat principale libera
            st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "/bg"}, cookie=ack)
            assert st.startswith("200") and any("in corso" in ev.get("text", "") for ev in srv.hub.events if ev["type"] == "command")
            gate.set()
            await asyncio.sleep(0.05)
            await ahandle(srv, "POST", "/api/send", {"text": "/bg 1"}, cookie=ack)
            last = [ev for ev in srv.hub.events if ev["type"] == "command"][-1]["text"]
            assert "fatto: controlla i log" in last and notes
            assert any(r[0].startswith("/bg") for r in webui.web_rows())
    asyncio.run(go())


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
