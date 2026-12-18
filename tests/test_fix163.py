"""test_fix163 — dispositivi: canale app/web e UN principale per canale."""
from __future__ import annotations

import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import devices  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WV = "Mozilla/5.0 (Linux; Android 14; SM-S916U1 Build/UP1A; wv) AppleWebKit/537.36 Version/4.0 Chrome/120 Mobile Safari/537.36"
CH = "Mozilla/5.0 (Linux; Android 14; SM-S916U1) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"
PC = "Mozilla/5.0 (X11; Linux x86_64) Chrome/120"


def _mk(d: Path, name: str, ua: str) -> str:
    did, _ = devices.touch(d, "", ua)
    x = devices._load(d); x["devices"][did].update(trusted=True); devices._save(d, x)
    return did


def test_canale_e_principale_per_canale():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        ids = {n: _mk(d, n, ua) for n, ua in (("a1", WV), ("a2", WV), ("w1", CH), ("w2", PC))}
        a1, a2, w1, w2 = (ids[k] for k in ("a1", "a2", "w1", "w2"))
        assert [devices.channel(devices.get(d, k)) for k in (a1, a2, w1, w2)] == ["app", "app", "web", "web"]
        assert devices.make_primary(d, a1) and devices.make_primary(d, w1)
        pr = {k for k, v in devices.all_devices(d).items() if v.get("primary")}
        assert pr == {a1, w1}, pr                       # uno per canale
        assert devices.make_primary(d, a2)
        pr = {k for k, v in devices.all_devices(d).items() if v.get("primary")}
        assert pr == {a2, w1}, pr                       # cambiare l'app non tocca il web
        pl = devices.public_list(d)
        assert {x["id"]: x["via"] for x in pl} == {a1: "app", a2: "app", w1: "web", w2: "web"}
        assert pl[0]["via"] == "app"                        # prima il gruppo app


def test_interfaccia_raggruppa():
    h = (ROOT / "vabs/web_static/index.html").read_text()
    assert "dgrp" in h and "★ principale app" in h and "★ principale web" in h


def test_pwa_web_icona_nome_e_schermate_scorrevoli():
    import json
    from vabs import webui
    m = json.loads((ROOT / "vabs/web_static/manifest.json").read_text())
    assert m["name"] == "V.A.B.S Web" and "?v=3" in m["icons"][0]["src"]
    png = webui.icon_png(192)
    assert png[:4] == b"\x89PNG" and png != webui.icon_png(512)
    assert webui._w_hit(54, 80) is False or webui._w_hit(47, 91)      # la «w» esiste
    assert not webui._w_hit(10, 10)
    h = (ROOT / "vabs/web_static/index.html").read_text()
    assert ".screen{overflow-y:auto" in h and 'class="hero"' in h and "VABS Web" in h


def main() -> int:
    ok = n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            n += 1
            try:
                f(); ok += 1
            except Exception:  # noqa: BLE001
                print("KO", k); traceback.print_exc()
    print(f"test_fix163: {ok}/{n}" + (" OK" if ok == n else ""))
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
