"""
test_fix102 — audit V3: un dispositivo fidato NON principale (con password admin) non può più promuoversi a principale,
dare/togliere la fiducia agli altri, rimuoverli, sbloccarli o ruotare il token. Restano le operazioni di routine
(lascia entrare / blocca un ospite, rifiuta un ospite, rinomina/toglie/declassa sé stesso). Si prova anche con sessioni
già aperte, dopo un «riavvio» (server nuovo sugli stessi dati) e con percorsi alternativi. Solo dati finti.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from tests.test_fix20 import make  # noqa: E402
from tests.test_fix32 import ahandle  # noqa: E402
from tests.test_fix95 import _admin, _login, _setup  # noqa: E402
from vabs import devices, webui  # noqa: E402


async def _three(d: Path):
    """principale P (admin), fidato T (admin, non principale), ospite G (solo token)."""
    srv = _setup(d)
    _, cp, ip = await _login(srv)
    cpa = await _admin(srv, cp)
    _, ct, it = await _login(srv)
    st, _, b = await ahandle(srv, "POST", "/api/devices/trust", {"id": it["device"], "ok": True, "name": "tablet"}, cookie=cpa)
    assert b["ok"], b
    cta = await _admin(srv, ct)
    _, cg, ig = await _login(srv)
    return srv, (ip["device"], cpa), (it["device"], cta), (ig["device"], cg)


def _primary(d: Path) -> str:
    return next(k for k, v in devices.all_devices(d).items() if v.get("primary"))


def test_trusted_cannot_take_over():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv, (p, cpa), (t, cta), (g, cg) = await _three(d)
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=cta)
            assert b["admin"] and not b["device"]["primary"]
            for path, body in (("/api/devices/primary", {"id": t}), ("/api/devices/primary", {"id": g}),
                               ("/api/devices/trust", {"id": p, "ok": False}), ("/api/devices/trust", {"id": g, "ok": True}),
                               ("/api/devices/remove", {"id": p}), ("/api/devices/remove", {"id": g}),
                               ("/api/devices/block", {"id": p, "ok": True}), ("/api/devices/block", {"id": g, "ok": False}),
                               ("/api/devices/rename", {"id": p, "name": "mio"}), ("/api/admin/token/rotate", {})):
                st, _, b = await ahandle(srv, "POST", path, body, cookie=cta)
                assert st.startswith("403"), (path, body, st, b)
            assert _primary(d) == p and devices.is_trusted(d, p) and devices.get(d, g) and not devices.is_trusted(d, g)
            assert devices.get(d, p)["name"] != "mio"
    asyncio.run(go())


def test_trusted_routine_still_works():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv, (p, cpa), (t, cta), (g, cg) = await _three(d)
            for path, body in (("/api/devices/admit", {"id": g, "ok": True}), ("/api/devices/trust", {"id": g, "ok": False}),
                               ("/api/devices/rename", {"id": t, "name": "il mio tablet"}),
                               ("/api/devices/block", {"id": g, "ok": True})):
                st, _, b = await ahandle(srv, "POST", path, body, cookie=cta)
                assert st.startswith("200") and b["ok"], (path, st, b)
            assert devices.is_blocked(d, g) and devices.get(d, t)["name"] == "il mio tablet"
            st, _, b = await ahandle(srv, "GET", "/api/devices", cookie=cta)
            assert st.startswith("200") and len(b["devices"]) == 3
            st, _, b = await ahandle(srv, "POST", "/api/devices/trust", {"id": t, "ok": False}, cookie=cta)   # si declassa
            assert b["ok"] and not devices.is_trusted(d, t)
    asyncio.run(go())


def test_primary_keeps_full_control_and_handover():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv, (p, cpa), (t, cta), (g, cg) = await _three(d)
            st, _, b = await ahandle(srv, "POST", "/api/devices/block", {"id": g, "ok": True}, cookie=cpa)
            assert b["ok"]
            st, _, b = await ahandle(srv, "POST", "/api/devices/block", {"id": g, "ok": False}, cookie=cpa)
            assert b["ok"] and not devices.is_blocked(d, g)
            st, _, b = await ahandle(srv, "POST", "/api/devices/remove", {"id": g}, cookie=cpa)
            assert b["ok"] and devices.get(d, g) is None
            st, _, b = await ahandle(srv, "POST", "/api/devices/primary", {"id": t}, cookie=cpa)   # passaggio voluto
            assert b["ok"] and _primary(d) == t
            # sessioni GIÀ aperte: il vecchio principale perde subito i poteri, il nuovo li ha subito
            st, _, b = await ahandle(srv, "POST", "/api/devices/primary", {"id": p}, cookie=cpa)
            assert st.startswith("403")
            st, _, b = await ahandle(srv, "POST", "/api/devices/trust", {"id": p, "ok": False}, cookie=cta)
            assert b["ok"] and not devices.is_trusted(d, p)
    asyncio.run(go())


def test_guest_and_untrusted_get_nothing():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv, (p, cpa), (t, cta), (g, cg) = await _three(d)
            for path, body in (("/api/devices/primary", {"id": g}), ("/api/devices/trust", {"id": g, "ok": True}),
                               ("/api/devices/admit", {"id": g}), ("/api/admin/token/rotate", {})):
                st, _, b = await ahandle(srv, "POST", path, body, cookie=cg)
                assert st.startswith(("401", "403")), (path, st)
            st, _, b = await ahandle(srv, "GET", "/api/devices", cookie=cg)
            assert st.startswith(("401", "403"))
            st, _, b = await ahandle(srv, "POST", "/api/devices/primary", {"id": t}, cookie=cta.split("; ")[0])  # senza admin
            assert st.startswith(("401", "403"))
            assert _primary(d) == p
    asyncio.run(go())


def test_revoked_trust_and_restart():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv, (p, cpa), (t, cta), (g, cg) = await _three(d)
            st, _, b = await ahandle(srv, "POST", "/api/devices/trust", {"id": t, "ok": False}, cookie=cpa)   # revoca
            assert b["ok"]
            st, _, b = await ahandle(srv, "POST", "/api/devices/admit", {"id": g}, cookie=cta)
            assert st.startswith(("401", "403")), st
            srv2, _ = make()   # «riavvio»: server nuovo sugli stessi dati (sessioni, dispositivi, token, password)
            srv2.data, srv2._token = d, webui.ensure_token(d)
            st, _, b = await ahandle(srv2, "POST", "/api/devices/primary", {"id": t}, cookie=cta)
            assert st.startswith(("401", "403"))
            st, _, b = await ahandle(srv2, "POST", "/api/devices/remove", {"id": g}, cookie=cpa)
            assert st.startswith("200") and b["ok"], (st, b)   # il principale continua a funzionare dopo il riavvio
    asyncio.run(go())


def test_no_bypass_paths():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv, (p, cpa), (t, cta), (g, cg) = await _three(d)
            for path in ("/api/devices/primary/", "/api/devices//primary", "/api/devices/primary?x=1",
                         "/api/devices/Primary", "/api/devices/primary%2F", "/api/devices/../devices/primary",
                         "/api/devices/promote", "/api/devices/make_primary"):
                st, _, b = await ahandle(srv, "POST", path, {"id": t}, cookie=cta)
                assert not (st.startswith("200") and b.get("ok")), (path, st, b)
            for m in ("PUT", "PATCH", "GET"):
                req = webui.Request(m, "/api/devices/primary", {"cookie": cta, "x-vabs": "1"}, b'{"id": "%s"}' % t.encode())
                st, _, _ = await srv.handle(req)
                assert not st.startswith("200") or _primary(d) == p, m
            assert _primary(d) == p
    asyncio.run(go())


def test_no_primary_means_pc_only():
    """Installazione senza principale (dati vecchi): nessun dispositivo può nominarsene uno; dal PC sì (CLI)."""
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv, (p, cpa), (t, cta), (g, cg) = await _three(d)
            data = devices._load(d)
            for v in data["devices"].values():
                v["primary"] = False
            devices._save(d, data)
            for ck in (cpa, cta):
                st, _, b = await ahandle(srv, "POST", "/api/devices/primary", {"id": t}, cookie=ck)
                assert st.startswith("403"), st
            assert devices.cli(d, ["principale", p], out=lambda *_a: None) == 0 and _primary(d) == p
    asyncio.run(go())


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests_:
        try:
            t()
            ok += 1
            print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback
            print("  FAIL ", t.__name__)
            traceback.print_exc()
    print(f"test_fix102: {ok}/{len(tests_)} OK")
