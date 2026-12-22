"""
test_fix44 — G9 dispositivi (vabs/devices.py + webui + push + Agent(guest=True)): cookie firmato, primo dispositivo con la
password = principale fidato, gli altri = ospiti con richiesta di approvazione (evento + push solo ai fidati), chat
ospite separata (eventi filtrati, niente file/modelli/comandi), approvazione dall'app, CLI --dispositivi.
Niente rete: richieste costruite a mano come in test_fix20.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix20 import ahandle, make  # noqa: E402

from vabs import devices, push, roles  # noqa: E402
from tests import posix_mode   # noqa: E402

A, B = "a1a1a1a1a1a1a1a1", "b2b2b2b2b2b2b2b2"


def test_devices_registro():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        v = devices.cookie_value(d, A)                      # fix95: firmato col segreto locale, non col token
        assert devices.parse_cookie(d, v) == A
        with tempfile.TemporaryDirectory() as d2:
            assert devices.parse_cookie(Path(d2), v) == ""   # altro segreto
        assert devices.parse_cookie(d, A + ".falso") == ""
        did, new = devices.touch(d, "", "Mozilla (iPhone; CPU iPhone OS)")
        assert new and len(did) == 16 and devices.get(d, did)["kind"] == "telefono" and not devices.is_trusted(d, did)
        assert devices.touch(d, did)[1] is False
        assert posix_mode((d / devices.FILE), 0o600) == 0o600
        assert devices.bootstrap(d, did) and devices.get(d, did)["primary"]
        devices.touch(d, B, "X11; Linux x86_64")
        assert not devices.bootstrap(d, B)                         # c'è già un fidato: niente scorciatoie
        assert devices.should_ask(d, B) and not devices.should_ask(d, B)   # una richiesta ogni 6 ore
        assert not devices.set_trust(d, did, False)                # il principale non si revoca
        assert devices.set_trust(d, B, False) and not devices.should_ask(d, B, now=2e10)   # rifiutato: niente più richieste
        assert devices.set_trust(d, B, True, "PC ufficio") and devices.get(d, B)["name"] == "PC ufficio"
        assert devices.make_primary(d, B) and not devices.get(d, did)["primary"]
        assert not devices.remove(d, B) and devices.remove(d, did)
        out: list[str] = []
        assert devices.cli(d, [], out.append) == 0 and "PC ufficio" in out[0] and "principale" in out[0]
        assert devices.cli(d, ["nome", "pc ufficio", "Fisso"], out.append) == 0 and devices.get(d, B)["name"] == "Fisso"
        assert devices.cli(d, ["fidati", "zzz"], out.append) == 1


def test_push_solo_ai_fidati():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        subs = [{"endpoint": "e-old"}, {"endpoint": "e-a", "device": A}, {"endpoint": "e-b", "device": B}]
        assert push._targets(d, subs, None) == subs                # senza devices.json: come prima
        devices.touch(d, A)
        devices.touch(d, B)
        devices.set_trust(d, A, True)
        assert [s["endpoint"] for s in push._targets(d, subs, None)] == ["e-old", "e-a"]
        assert [s["endpoint"] for s in push._targets(d, subs, {A, B})] == ["e-a"]   # scelta = solo fidati, niente vecchie


class GuestAgent:
    def __init__(self, ui):
        self.ui, self.cleared = ui, False

    async def run_turn(self, text):
        self.ui.text("risposta ospite")
        self.ui.turn_end()

    def clear(self):
        self.cleared = True


def test_web_ospite_e_approvazione():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, agent = make()
            srv.data = d
            roles.set_voice(d, False)   # fix89b: la voce ora è accesa di serie; qui si prova la voce spenta
            made: list[str] = []
            srv.guests.make_agent = lambda did, ui: (made.append(did), GuestAgent(ui))[1]
            sent: list[tuple] = []
            old = push.notify_bg
            push.notify_bg = lambda *a, **k: sent.append((a, k))
            roles.set_password(d, "segreta123")
            srv.new_session()
            ca = "vabs_s=" + srv.new_session() + f"; {devices.COOKIE}={devices.cookie_value(srv.data, A)}"
            cb = "vabs_s=" + srv.new_session() + f"; {devices.COOKIE}={devices.cookie_value(srv.data, B)}"
            try:
                st, _, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=ca)
                assert b["ok"] and b["admin"] and b["trusted"] and b["device"]["primary"], b     # primo = principale
                aa = ca + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
                st, _, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=cb)
                assert b["ok"] and not b["admin"] and b["guest"] and not b["trusted"], b
                ab = cb + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
                asks = [e for e in srv.hub.since(0) if e["type"] == "device_ask"]
                assert len(asks) == 1 and asks[0]["id"] == B and "guest" not in asks[0]
                assert any(k.get("tag") == "device" for _, k in sent)
                for path in ("/api/usage", "/api/devices", "/api/push/key"):
                    st, _, _ = await ahandle(srv, "GET", path, cookie=ab)
                    assert st.startswith("403"), path
                st, _, b = await ahandle(srv, "GET", "/api/commands", cookie=ab)
                assert b["commands"] == []
                st, _, b = await ahandle(srv, "POST", "/api/confirm", {"id": "x", "ok": True}, cookie=ab)
                assert st.startswith("403")
                st, _, b = await ahandle(srv, "GET", "/api/state", cookie=ab)
                assert b["guest"] and b["cwd"] == "" and b["host"] == ""
                # fix146: senza dichiarazione 18+ l'ospite non scrive
                st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "che tempo fa?"}, cookie=ab)
                assert st.startswith("403") and b.get("ack") is False and made == []
                st, _, b = await ahandle(srv, "POST", "/api/guest/ack", {"ok": True}, cookie=ab)
                assert st.startswith("200") and b["ok"]
                # chat ospite: agente separato, eventi solo suoi
                st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "che tempo fa?"}, cookie=ab)
                assert st.startswith("202") and made == [B] and not srv.busy()
                await srv.guests.tasks[B]
                srv.hub.push("text", delta="segreto della chat principale")
                st, _, b = await ahandle(srv, "GET", "/api/events?since=0&wait=0", cookie=ab)
                texts = [e.get("delta") for e in b["events"] if e["type"] == "text"]
                assert texts == ["risposta ospite"] and all(e.get("guest") == B for e in b["events"]), b["events"]
                st, _, b = await ahandle(srv, "GET", "/api/events?since=0&wait=0", cookie=aa)
                assert not any(e.get("guest") for e in b["events"])
                assert any(e.get("delta") == "segreto della chat principale" for e in b["events"])
                st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "/status"}, cookie=ab)
                await srv.guests.tasks[B]
                assert any(e["type"] == "command" and "ospite" in e["text"] for e in srv.hub.since(0) if e.get("guest") == B)
                # long-poll filtrato: gli eventi degli altri non svegliano l'ospite
                w = asyncio.ensure_future(srv.hub.wait(srv.hub.seq, 0.3, lambda e: e.get("guest") == B))
                await asyncio.sleep(0.05)
                srv.hub.push("text", delta="altro")
                assert await w == []
                # approvazione dal principale
                st, _, b = await ahandle(srv, "POST", "/api/devices/trust", {"id": B, "ok": True, "name": "PC ufficio"}, cookie=aa)
                assert b["ok"] and any(v["name"] == "PC ufficio" and v["trusted"] for v in b["devices"])
                assert any(e["type"] == "role" and e.get("guest") == B for e in srv.hub.since(0))
                st, _, b = await ahandle(srv, "GET", "/api/role", cookie=ab)
                assert b["admin"] and not b["guest"]
                st, _, b = await ahandle(srv, "GET", "/api/devices", cookie=ab)
                assert len(b["devices"]) == 2 and any(v["me"] and v["id"] == B for v in b["devices"])
                # dispositivo nuovo senza password: niente chat, niente stato della chat principale
                cc = "vabs_s=" + srv.new_session() + f"; {devices.COOKIE}={devices.cookie_value(srv.data, 'c3c3c3c3c3c3c3c3')}"
                st, _, b = await ahandle(srv, "POST", "/api/send", {"text": "ciao"}, cookie=cc)
                assert st.startswith("403")
                st, _, b = await ahandle(srv, "GET", "/api/state", cookie=cc)
                assert b["cwd"] == ""
            finally:
                push.notify_bg = old
    asyncio.run(go())


def test_cookie_nuovo_dispositivo():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv, _ = make()
            srv.data = Path(d)
            from tests.test_fix20 import req
            r = req("GET", "/api/role", cookie="vabs_s=" + srv.new_session())
            st, _, _ = await srv.handle(r)
            assert st.startswith("200") and r.device and r.extra_cookie.startswith(devices.COOKIE + "=")
            assert "HttpOnly" in r.extra_cookie and devices.parse_cookie(srv.data, r.extra_cookie.split(";")[0].split("=", 1)[1]) == r.device
            r2 = req("GET", "/api/role", cookie="vabs_s=" + srv.new_session() + "; " + r.extra_cookie.split(";")[0])
            await srv.handle(r2)
            assert r2.device == r.device and r2.extra_cookie == ""
    asyncio.run(go())


def test_agente_ospite_senza_pc():
    from vabs.agent import GUEST_PROMPT, Agent
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox

    async def no(*a):
        return False
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "segreto.txt").write_text("x")
        tb = ToolBox(d, AgentIgnore(d), no, data=d)
        a = Agent(object(), tb, None, d, guest=True, core=object(), claude=object())
        assert a.core is None and a.claude is None and a.store is None and not a.rules_on
        assert a._system_text() == GUEST_PROMPT and d not in a._system_text()
        r = asyncio.run(tb.execute("read_file", {"path": "segreto.txt"}))
        assert not r.ok and "non fidato" in r.text
        for name in ("run_bash", "list_providers", "write_file", "schedule_job"):
            assert not asyncio.run(tb.execute(name, {})).ok


def main() -> int:
    tests = [test_devices_registro, test_push_solo_ai_fidati, test_web_ospite_e_approvazione, test_cookie_nuovo_dispositivo,
             test_agente_ospite_senza_pc]
    ok = 0
    for fn in tests:
        try:
            fn()
            ok += 1
            print(f"  PASS  {fn.__name__}")
        except Exception:
            print(f"  FAIL  {fn.__name__}")
            print("      " + traceback.format_exc().replace("\n", "\n      "))
    print(f"\n{ok}/{len(tests)} test superati")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
