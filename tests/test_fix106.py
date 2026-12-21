"""
test_fix106 — tentativi di password admin: 5 in 5 minuti PER DISPOSITIVO, più un tetto di 20 per tutti i dispositivi
non fidati. Un ospite che sbaglia non blocca più il telefono principale; tanti dispositivi nuovi non moltiplicano i
tentativi. Solo dati finti.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from tests.test_fix32 import ahandle  # noqa: E402
from tests.test_fix95 import _login  # noqa: E402
from tests.test_fix102 import _three  # noqa: E402
from vabs import webui  # noqa: E402


def _go(coro):
    old = webui.FAIL_DELAY
    webui.FAIL_DELAY = 0
    try:
        asyncio.run(coro)
    finally:
        webui.FAIL_DELAY = old


def test_guest_cannot_lock_out_primary():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            srv, (p, cpa), (t, cta), (g, cg) = await _three(Path(dd))
            for _ in range(5):
                await ahandle(srv, "POST", "/api/admin/login", {"password": "no"}, cookie=cg)
            st, _, _ = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=cg)
            assert st.startswith("429"), st                                   # l'ospite è fermo…
            ck = cpa.split("; vabs_a")[0] if "; vabs_a" in cpa else cpa
            st, _, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=ck)
            assert st.startswith("200") and b["admin"], (st, b)               # …il principale no
    _go(go())


def test_many_new_devices_share_a_cap():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            srv, (p, cpa), (t, cta), (g, cg) = await _three(Path(dd))
            codes = []
            for _ in range(6):                                                 # 6 dispositivi nuovi × 4 = 24 > 20
                _, ck, _ = await _login(srv)
                for _ in range(4):
                    codes.append((await ahandle(srv, "POST", "/api/admin/login", {"password": "no"}, cookie=ck))[0])
            assert sum(c.startswith("429") for c in codes) >= 4, codes
            assert sum(c.startswith("401") for c in codes) <= 20
            st, _, b = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=cta)
            assert st.startswith("200"), st                                   # un fidato non è nel tetto comune
    _go(go())


def test_per_device_limit_for_trusted_too():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            srv, (p, cpa), (t, cta), (g, cg) = await _three(Path(dd))
            for _ in range(5):
                await ahandle(srv, "POST", "/api/admin/login", {"password": "no"}, cookie=cta)
            st, _, _ = await ahandle(srv, "POST", "/api/admin/login", {"password": "segreta123"}, cookie=cta)
            assert st.startswith("429"), st
    _go(go())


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
    print(f"test_fix106: {ok}/{len(tests_)} OK")
