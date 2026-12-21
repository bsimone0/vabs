"""
test_fix104 — audit V5: il passaggio dai vecchi cookie (firmati col token, prima di fix95) resta compatibile ma è
limitato: vale una volta, solo entro VABS_LEGACY_DAYS (di serie 14) dal segno, avvisa il principale quando viene usato,
si chiude dal PC (--dispositivi chiudi-vecchi) e la diagnostica lo segnala. I dispositivi già migrati non cambiano.
Solo dati finti.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from tests.test_fix97 import GST, OTH, PRI, _dev_cookie, _legacy, _old_world, _post_login, _role_after  # noqa: E402
from vabs import devices, diagnostics, push, websession  # noqa: E402

DAY = 86400


def _calls():
    seen: list[tuple] = []
    push.notify_bg = lambda *a, **k: seen.append(a)
    return seen


def test_window_once_and_notice():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv = _old_world(d)
            seen = _calls()
            st, h, req = await _post_login(srv, f"{devices.COOKIE}={_legacy(srv.token, PRI)}")
            assert st.startswith("200") and req.device == PRI
            assert seen and "Vecchio cookie" in seen[-1][1]                          # avviso push al principale
            assert any("vecchio cookie" in e.get("text", "") for e in srv.hub.events)
            role = await _role_after(srv, h, req, password=True)
            assert role["admin"] and role["device"]["primary"]                       # nessuna disconnessione
            st, h2, req2 = await _post_login(srv, f"{devices.COOKIE}={_legacy(srv.token, PRI)}")
            assert req2.device != PRI                                                # seconda volta: niente
            assert devices.get(d, PRI)["trusted"] and devices.get(d, PRI)["primary"]
    asyncio.run(go())


def test_expired_window_refused_and_cleaned():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv = _old_world(d)
            websession.secret(d)                                                     # segna i legacy ADESSO…
            devices.mark_legacy(d, now=time.time() - 15 * DAY)                       # …anzi 15 giorni fa
            st, h, req = await _post_login(srv, f"{devices.COOKIE}={_legacy(srv.token, OTH)}")
            assert req.device != OTH, "vecchio cookie accettato dopo la scadenza"
            assert all("legacy" not in v for v in devices.all_devices(d).values())   # segni scaduti tolti
            assert devices.is_trusted(d, OTH)                                        # la fiducia non si tocca
    asyncio.run(go())


def test_days_setting_and_fix95_format():
    with tempfile.TemporaryDirectory() as dd:
        d = Path(dd)
        _old_world(d)
        websession.secret(d)
        data = devices._load(d)
        for v in data["devices"].values():
            v["legacy"] = True                                                       # formato di fix95, senza data
        devices._save(d, data)
        assert devices.expire_legacy(d) == 0                                         # riceve la data di oggi
        assert all(isinstance(v["legacy"], float) for v in devices.all_devices(d).values())
        with mock.patch.dict(os.environ, {"VABS_LEGACY_DAYS": "0"}):
            assert devices.expire_legacy(d, now=time.time() + 1) == 3                # 0 giorni: chiuso subito
        token = (d / "web_token").read_text().strip()
        assert devices.parse_legacy(d, token, _legacy(token, GST)) == ""


def test_cli_close_and_diagnostics():
    with tempfile.TemporaryDirectory() as dd:
        d = Path(dd)
        _old_world(d)
        websession.secret(d)
        c = diagnostics.check_legacy(d)
        assert c and c[0].level == diagnostics.WARN and "3 dispositivi" in c[0].msg and "chiudi-vecchi" in c[0].fix
        out: list[str] = []
        assert devices.cli(d, ["chiudi-vecchi"], out=out.append) == 0 and "3" in out[0]
        assert diagnostics.check_legacy(d) == []
        token = (d / "web_token").read_text().strip()
        assert devices.parse_legacy(d, token, _legacy(token, PRI)) == ""
        assert devices.is_trusted(d, PRI) and devices.get(d, PRI)["primary"]


def test_migrated_devices_unaffected():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv = _old_world(d)
            _calls()
            st, h, req = await _post_login(srv, f"{devices.COOKIE}={_legacy(srv.token, PRI)}")
            new = _dev_cookie(req)
            devices.expire_legacy(d, now=time.time() + 30 * DAY)                    # tutte le finestre scadute
            st, h2, req2 = await _post_login(srv, f"{devices.COOKIE}={new}")        # cookie nuovo: funziona sempre
            assert st.startswith("200") and req2.device == PRI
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
    print(f"test_fix104: {ok}/{len(tests_)} OK")
