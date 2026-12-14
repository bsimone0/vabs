"""test_fix130 — «/collega» non riconosciuto nella chat del PC.

Causa: il comando esisteva solo nell'app web (gestito dalla pagina, /api/pair); nella chat del PC il dispatcher
(Commands.run → _c_<nome>) non aveva `_c_collega`, ma `--web-token-nuovo` diceva «/collega dal PC».
Ora /collega (e /pair) nella chat del PC usa la stessa procedura del telefono di --web-setup (webui.phone_link:
codice usa-e-getta, mai il token), senza creare né cambiare il codice d'accesso. Niente rete: tailscale è simulato.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests.test_step11 import env, run  # noqa: E402  (installa gli stub di openai/httpx)
from vabs import i18n, webui, websession  # noqa: E402
from vabs.commands import HELP_ROWS, Commands  # noqa: E402
from vabs.sessions import SessionStore  # noqa: E402

URL = "https://pc-di-prova.tailnet-finta.ts.net"


def _cmds(e):
    return Commands(type("A", (), {})(), e.router, None, e.free, SessionStore(e.data), e.data, e.work)


def _no_qr(*a, **k):
    raise AssertionError("qrencode non va chiamato quando non è installato")


def test_riconosciuto_e_instradato():
    with env() as e:
        c = _cmds(e)
        res = run(c.run("/collega", "stato"))
        assert res is not None and res.text.startswith("Collegamento del telefono:")
        assert i18n.norm_command("/pair status") == "/collega status"          # nome inglese → stesso gestore
        assert run(c.run("/collega", "status")).text == res.text
        assert any(r[0].startswith("/collega") for r in HELP_ROWS)              # compare in /help e nell'anteprima «/»


def test_senza_configurazione_non_crea_token():
    with env() as e:
        res = run(_cmds(e).run("/collega", ""))
        assert "--web-setup" in res.text and not webui.token_path(e.data).exists()   # nessun token creato
        assert websession.pending_pair_codes(e.data) == 0


def test_tailscale_spento_spiega_cosa_fare():
    with env() as e:
        webui.ensure_token(e.data)
        with mock.patch.object(webui, "public_url", return_value=""):
            res = run(_cmds(e).run("/collega", ""))
        assert "tailscale serve" in res.text and "--web-setup" in res.text
        assert websession.pending_pair_codes(e.data) == 0                       # nessun link inutile


def test_link_usa_e_getta_senza_token_e_valido_una_volta():
    with env() as e:
        token = webui.ensure_token(e.data)
        before = webui.token_path(e.data).read_text()
        with mock.patch.object(webui, "public_url", return_value=URL), mock.patch.object(webui.shutil, "which",
                                                                                         return_value=None):
            res = run(_cmds(e).run("/collega", "2"))
        assert token not in res.text and webui.token_path(e.data).read_text() == before   # token né mostrato né cambiato
        link = next(x.strip() for x in res.text.splitlines() if x.strip().startswith(URL + "/?t="))
        code = link.split("?t=", 1)[1]
        assert "Vale 2 h" in res.text and "qrencode" in res.text
        assert websession.pending_pair_codes(e.data) == 1
        assert all(websession.use_pair_code(e.data, code) for _ in range(websession.PAIR_USES))
        assert not websession.use_pair_code(e.data, code)                      # esaurito
        rec = websession._pair_load(e.data, time.time())
        assert all(code not in k for k in rec)                                 # sul disco solo l'hash


def test_qr_e_stessa_procedura_di_web_setup():
    with env() as e:
        webui.ensure_token(e.data)
        calls = []

        def fake_run(argv, **kw):
            calls.append(argv)
            return type("R", (), {"returncode": 0, "stdout": "█▀▀█\n█▄▄█\n", "stderr": ""})()
        with mock.patch.object(webui.shutil, "which", return_value="/usr/bin/qrencode"):
            link, qr = webui.phone_link(e.data, URL, 600, fake_run)
        assert calls and calls[0][:3] == ["qrencode", "-t", "UTF8"] and calls[0][-1] == link and qr == ["█▀▀█", "█▄▄█"]
    src = (ROOT / "vabs" / "webui.py").read_text()
    setup = src[src.index("def setup("):]
    assert "phone_link(data, url, PAIR_TTL, run)" in setup and "new_pair_code" not in setup   # una sola procedura
    cmd = (ROOT / "vabs" / "commands.py").read_text()
    assert "webui.phone_link" in cmd and "rotate_token" not in cmd and "ensure_token" not in cmd


def test_sessione_gia_attiva_stato_e_annulla():
    with env() as e:
        token = webui.ensure_token(e.data)
        websession.create(e.data, token, "app", "a1a1a1a1a1a1a1a1")
        with mock.patch.object(webui, "public_url", return_value=URL), mock.patch.object(webui.shutil, "which",
                                                                                         return_value=None):
            res = run(_cmds(e).run("/collega", ""))
        assert "già almeno una sessione attiva" in res.text
        st = run(_cmds(e).run("/collega", "stato")).text
        assert "sessioni dell'app attive: 1" in st and "link di collegamento ancora validi: 1" in st and token not in st
        assert "invalidati: 1" in run(_cmds(e).run("/collega", "annulla")).text
        assert websession.pending_pair_codes(e.data) == 0 and websession.count(e.data) == 1   # sessioni intatte


def test_ore_non_valide():
    with env() as e:
        webui.ensure_token(e.data)
        for bad in ("0", "100", "abc", "-1"):
            assert run(_cmds(e).run("/collega", bad)).text.startswith("uso: /collega")
        assert websession.pending_pair_codes(e.data) == 0


def test_web_non_arriva_al_gestore_del_pc_e_messaggio_rotazione():
    src = (ROOT / "vabs" / "webui.py").read_text()
    body = src[src.index("    async def _command(self, line: str)"):]
    body = body[:body.index("elif self.commands is not None:")]
    assert 'elif cmd == "/collega":' in body                                   # intercettato prima di Commands.run
    main = (ROOT / "main.py").read_text()
    assert "/collega dal PC" not in main and "/collega nella chat di V.A.B.S sul PC" in main


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix130: {len(tests)}/{len(tests)} OK")
