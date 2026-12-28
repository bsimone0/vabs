"""
test_fix90 — richiesta utente 2026-12-09: «/spegni» dal telefono spegne il PC in modo pulito (timer systemd utente,
annullabile). Niente spegnimenti veri: i comandi di sistema sono finti.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix20 import ahandle, make  # noqa: E402
from vabs import devices, power, push, roles, webui  # noqa: E402

power._other = lambda: ""   # fix222: qui si prova il percorso Linux (systemd); Mac/Windows stanno in test_fix137


def fake(can: str = "yes", active: bool = False, rc: int = 0, arm: bool = True):
    log: list = []

    def run(cmd, **k):
        log.append(cmd)
        if "CanPowerOff" in cmd:
            return SimpleNamespace(returncode=0, stdout=f's "{can}"\n', stderr="")
        if cmd[:3] == ["systemctl", "--user", "is-active"]:
            on = active or (arm and any(c[0] == "systemd-run" for c in log))
            return SimpleNamespace(returncode=0, stdout="active\n" if on else "inactive\n", stderr="")
        if cmd[0] == "systemd-run":
            return SimpleNamespace(returncode=rc, stdout="", stderr="errore finto" if rc else "")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    return run, log


def test_programma_annulla_stato():
    run, log = fake()
    res = power.command("", run)
    assert res["ok"] and res["scheduled"] and "annulla" in res["msg"], res
    sr = [c for c in log if c[0] == "systemd-run"][0]
    assert "--on-active=60" in sr and sr[-2:] == ["systemctl", "poweroff"] and f"--unit={power.UNIT}" in sr
    run, log = fake()
    power.command("5", run)
    assert "--on-active=300" in [c for c in log if c[0] == "systemd-run"][0]
    run, log = fake()
    power.command("0", run)                                       # minimo 15 s: la risposta deve arrivare al telefono
    assert "--on-active=15" in [c for c in log if c[0] == "systemd-run"][0]
    run, log = fake(active=True)
    res = power.command("annulla", run)
    assert "ANNULLATO" in res["msg"] and ["systemctl", "--user", "stop", f"{power.UNIT}.timer"] in log
    assert "nessuno" in power.command("annulla", fake()[0])["msg"]
    assert "programmato" in power.command("stato", fake(active=True)[0])["msg"]
    assert not power.command("boh", fake()[0])["ok"]


def test_senza_permesso_non_programma():
    run, log = fake(can="challenge")
    res = power.command("", run)
    assert not res["ok"] and "sudo" in res["msg"] and not any(c[0] == "systemd-run" for c in log)
    assert not power.command("", fake(rc=1)[0])["ok"]


def test_api_solo_admin_e_lista():
    assert any(c.startswith("/spegni") for c, _ in webui.web_rows())
    html = (Path(webui.__file__).parent / "web_static" / "index.html").read_text()
    assert 'id="cOff"' in html and "/api/poweroff" in html and "await ask(" in html[html.index("async function powerOff("):][:2500]   # lo spegnimento chiede sempre conferma

    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _ = make()
            srv.data = d
            sent: list = []
            old = push.notify_bg, power.command
            push.notify_bg = lambda *a, **k: sent.append((a, k))
            calls: list = []
            power.command = lambda what: (calls.append(what), {"ok": True, "scheduled": True, "msg": "si spegne"})[1]
            try:
                roles.set_password(d, "segreta123")
                A = "c1c2c3d4e5f60708"
                cp = "vabs_s=" + srv.new_session() + f"; {devices.COOKIE}={devices.cookie_value(srv.data, A)}"
                B = "d1d2c3d4e5f60708"
                cb = "vabs_s=" + srv.new_session() + f"; {devices.COOKIE}={devices.cookie_value(srv.data, B)}"
                await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=cp)
                st, _, _ = await ahandle(srv, "POST", "/api/poweroff", {"what": ""}, cookie=cb)
                assert st.startswith("403") and calls == []               # ospite/non admin: no
                ca = cp + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
                st, _, b = await ahandle(srv, "POST", "/api/poweroff", {"what": "3"}, cookie=ca)
                assert b["scheduled"] and calls == ["3"]
                assert any(k.get("tag") == "poweroff" for _, k in sent)
                assert any("si spegne" in e.get("text", "") for e in srv.hub.since(0))
            finally:
                push.notify_bg, power.command = old
    asyncio.run(go())


def main() -> int:
    tests = [test_programma_annulla_stato, test_senza_permesso_non_programma, test_api_solo_admin_e_lista]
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
