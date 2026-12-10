"""
test_fix45 — G9b: lavoro programmato → scelta multipla dei dispositivi a cui mandare l'avviso (devices.targets,
ToolBox.choose, WebUI.choose + /api/choose, parse_choice del terminale), avvisi solo lì (cli_admin.notify con targets),
richieste di programmazione instradate all'agente (scheduler.is_schedule_request). Niente rete, niente systemd.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix20 import ahandle, make  # noqa: E402

from vabs import cli_admin, devices, push, scheduler, webui  # noqa: E402

A, B = "a1a1a1a1a1a1a1a1", "b2b2b2b2b2b2b2b2"


def _devs(d: Path) -> None:
    devices.touch(d, A, "iPhone")
    devices.bootstrap(d, A)
    devices.rename(d, A, "Telefono principale")
    devices.touch(d, B, "X11; Linux")
    devices.set_trust(d, B, True, "PC ufficio")
    devices.touch(d, "c3c3c3c3c3c3c3c3")          # non fidato: mai tra le scelte


def test_targets_e_parse():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        _devs(d)
        opts, pre = devices.targets(d)
        assert [i for i, _ in opts] == ["pc", A, B] and pre == ["pc", A]
        assert devices.target_names(d, ["pc", B]) == "questo computer, PC ufficio"
        assert devices.parse_choice("", opts, pre) == pre
        assert devices.parse_choice("0", opts, pre) == []
        assert devices.parse_choice("3, 2 9 x 3", opts, pre) == [B, A]


def test_schedule_job_chiede_i_dispositivi():
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox

    async def yes(*a):
        return True
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        _devs(d)
        asked = []

        async def choose(title, options, pre):
            asked.append((title, options, pre))
            return [B, "inventato"]
        tb = ToolBox(d, AgentIgnore(d), yes, data=d)
        tb.choose = choose
        with mock.patch.object(scheduler, "install", lambda job: ["timer attivato"]):
            r = asyncio.run(tb.execute("schedule_job", {"name": "notizie", "schedule": "daily 08:00", "prompt": "riassumi le notizie"}))
            assert r.ok and "PC ufficio" in r.text, r.text
            assert asked and "notizie" in asked[0][0] and len(asked[0][1]) == 3
            assert scheduler.JobStore(d).get("notizie").notify == [B]        # id inventati scartati
            tb.choose = None                                                  # nessuna UI: computer + principale
            r = asyncio.run(tb.execute("schedule_job", {"name": "pulizia", "schedule": "weekly lun 09:00", "prompt": "pulisci"}))
            assert scheduler.JobStore(d).get("pulizia").notify == ["pc", A]


def test_notify_solo_destinazioni():
    calls = []
    with tempfile.TemporaryDirectory() as d, \
            mock.patch("vabs.config.data_dir", lambda: Path(d)), \
            mock.patch.object(push, "send_all", lambda *a, **k: calls.append(("push", k.get("only")))), \
            mock.patch.object(cli_admin.shutil, "which", lambda n: "/usr/bin/notify-send"), \
            mock.patch.object(cli_admin.subprocess, "run", lambda *a, **k: calls.append(("pc", None))):
        cli_admin.notify("t", "b", [A])
        assert calls == [("push", {A})]
        calls.clear()
        cli_admin.notify("t", "b", ["pc"])
        assert calls == [("pc", None)]
        calls.clear()
        cli_admin.notify("t", "b", [])
        assert calls == []
        cli_admin.notify("t", "b")                                            # lavori di prima: ovunque
        assert calls == [("pc", None), ("push", None)]
    j = scheduler.Job(name="x", schedule="daily 08:00")
    assert j.notify is None                                                   # jobs.json vecchi si caricano ancora


def test_web_choose():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _ = make()
            srv.data = d
            from tests.stubs import trusted_device
            ck = "vabs_s=" + srv.new_session() + "; " + trusted_device(d, srv.token)
            from vabs import roles
            roles.set_password(d, "segreta123")
            ack = ck + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
            t = asyncio.ensure_future(srv.ui.choose("Dove?", [("pc", "computer"), (A, "tel")], ["pc"]))
            await asyncio.sleep(0.01)
            ev = [e for e in srv.hub.since(0) if e["type"] == "choose"][0]
            assert ev["options"] == [{"id": "pc", "label": "computer", "on": True}, {"id": A, "label": "tel", "on": False}]
            st, _, _ = await ahandle(srv, "POST", "/api/choose", {"id": ev["id"], "ids": [A]}, cookie="vabs_s=" + srv.new_session())   # non fidato: no (fix54: fidato = admin)
            assert st.startswith("403")
            st, _, b = await ahandle(srv, "POST", "/api/choose", {"id": ev["id"], "ids": [A]}, cookie=ack)
            assert b["ok"] and await t == [A]
            assert any(e["type"] == "confirm_done" and e["id"] == ev["id"] for e in srv.hub.since(0))
            srv.ui.deny_confirms = True
            assert await srv.ui.choose("x", [("pc", "c")], []) is None
    asyncio.run(go())


def test_instradamento():
    for t in ("ogni mattina alle 8 mandami le notizie", "programma un lavoro che pulisce Scaricati", "tutti i lunedì fai il backup"):
        assert scheduler.is_schedule_request(t), t
    for t in ("ciao", "correggi il bug in tools.py", "quanti programmi ho installati?"):
        assert not scheduler.is_schedule_request(t), t


def main() -> int:
    tests = [test_targets_e_parse, test_schedule_job_chiede_i_dispositivi, test_notify_solo_destinazioni, test_web_choose,
             test_instradamento]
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
