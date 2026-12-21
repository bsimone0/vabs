"""test_fix131 — il telefono PRINCIPALE, aperto da un link di /collega, risultava «Ospite».

Causa (riprodotta qui sotto, dati reali del PC: due dispositivi «Android» nuovi creati il 2026-12-14 alle 21:40 e
21:44, il «Telefono» principale fermo al 10/12, segreto delle firme invariato): il link /?t=CODICE aperto da un'altra
app (QR, fotocamera, messaggi) è una navigazione cross-site, e il browser non manda i cookie SameSite=Strict, cioè
nemmeno vabs_d (l'identità del dispositivo). Il server creava allora un dispositivo NUOVO e col Set-Cookie
sovrascriveva sul telefono il cookie del principale: da quel momento ogni richiesta era di un dispositivo non fidato
(ruolo ospite). Ora la prima richiesta senza vabs_d riceve una pagina che riapre lo stesso link dall'interno del sito
(same-site, &b=1): il browser manda i suoi cookie e il dispositivo già noto viene riconosciuto. Niente rete.
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
__import__("tests")  # noqa: E402,F401
from tests.test_fix95 import _setup  # noqa: E402
from vabs import devices, roles, webui, websession  # noqa: E402

UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"


class Browser:
    """Barattolo dei cookie di UN browser: li salva dai Set-Cookie e li rimanda. `cross=True` = navigazione arrivata da
    un'altra app/sito: come Chrome/Safari, i cookie SameSite=Strict NON vengono mandati (qui sono tutti Strict)."""

    def __init__(self) -> None:
        self.jar: dict[str, str] = {}

    def header(self, cross: bool) -> str:
        return "" if cross else "; ".join(f"{k}={v}" for k, v in self.jar.items())

    def store(self, h: dict, req: webui.Request) -> None:
        for line in [h.get("Set-Cookie", "")] + (req.extra_cookie or "").split("\n"):
            if line and "=" in line:
                assert "SameSite=Strict" in line and "HttpOnly" in line and "Max-Age=" in line   # persistenti, protetti
                k, _, v = line.split(";")[0].partition("=")
                self.jar[k.strip()] = v

    async def get(self, srv, path: str, cross: bool = False) -> tuple[str, dict, bytes]:
        hdr = {"user-agent": UA}
        if c := self.header(cross):
            hdr["cookie"] = c
        req = webui.Request("GET", path, hdr, b"")
        st, h, b = await srv.handle(req)
        self.store(h, req)
        return st, h, b

    async def post(self, srv, path: str, body: dict) -> tuple[str, dict, dict]:
        hdr = {"user-agent": UA, "x-vabs": "1", "cookie": self.header(False)}
        req = webui.Request("POST", path, hdr, json.dumps(body).encode())
        st, h, b = await srv.handle(req)
        self.store(h, req)
        return st, h, json.loads(b)

    async def role(self, srv) -> dict:
        st, h, b = await self.get(srv, "/api/role")
        return json.loads(b) if st.startswith("200") else {"status": st}

    async def open_link(self, srv, code: str) -> tuple[str, dict, bytes]:
        """Come un telefono vero: link da un'altra app (cross-site) → se arriva la pagina-ponte, la segue (same-site)."""
        st, h, b = await self.get(srv, f"/?t={code}", cross=True)
        if st.startswith("200") and b"&amp;b=1" in b:
            assert "Set-Cookie" not in h
            st, h, b = await self.get(srv, f"/?t={code}&b=1", cross=False)
        return st, h, b


def _primary_phone(srv, d: Path) -> Browser:
    """Telefono già associato come principale (password admin sul primo dispositivo, come nel collaudo)."""
    async def go() -> Browser:
        ph = Browser()
        st, _, _ = await ph.open_link(srv, websession.new_pair_code(d, 600))
        assert st.startswith("302")
        st, _, b = await ph.post(srv, "/api/admin/login", {"password": "segreta123"})
        assert st.startswith("200"), b
        r = await ph.role(srv)
        assert r["trusted"] and r["device"]["primary"] and r["admin"] and not r["guest"]
        return ph
    return asyncio.run(go())


def _env():
    td = tempfile.TemporaryDirectory()
    d = Path(td.name)
    srv = _setup(d)
    return td, d, srv


def test_principale_riconosciuto_aprendo_il_link_da_un_altra_app():
    td, d, srv = _env()
    with td, mock.patch.object(webui, "FAIL_DELAY", 0):
        ph = _primary_phone(srv, d)
        did = ph.jar[devices.COOKIE].split(".")[0]
        websession.revoke_all(d)                                   # come dopo --web-token-nuovo: sessioni chiuse

        async def go():
            n_dev = len(devices.all_devices(d))
            st, h, b = await ph.get(srv, f"/?t={websession.new_pair_code(d, 600)}", cross=True)
            assert st.startswith("200") and "Set-Cookie" not in h            # ponte: niente cookie sovrascritti
            assert len(devices.all_devices(d)) == n_dev                      # e nessun dispositivo nuovo
            assert ph.jar[devices.COOKIE].startswith(did + ".")
            code = b.decode().split("/?t=", 1)[1].split("&amp;", 1)[0]
            st, h, _ = await ph.get(srv, f"/?t={code}&b=1")                  # same-site: il cookie vabs_d arriva
            assert st.startswith("302") and h["Location"] == "/"
            r = await ph.role(srv)
            assert r["device"]["id"] == did and r["device"]["primary"] and r["trusted"] and not r["guest"]
            assert not r["admin"]                                            # admin = password di nuovo (sessioni chiuse)
            st, _, _ = await ph.post(srv, "/api/admin/login", {"password": "segreta123"})
            assert st.startswith("200") and (await ph.role(srv))["admin"]
            assert len(devices.all_devices(d)) == n_dev
        asyncio.run(go())


def test_regressione_prima_della_correzione_il_cookie_veniva_sovrascritto():
    """Senza il ponte (richiesta diretta &b=1 senza cookie, come faceva prima il primo passaggio) nasce un dispositivo
    nuovo: è esattamente ciò che è successo sul telefono. Il ponte esiste per non arrivarci mai con un browser vero."""
    td, d, srv = _env()
    with td, mock.patch.object(webui, "FAIL_DELAY", 0):
        ph = _primary_phone(srv, d)
        old = ph.jar[devices.COOKIE]

        async def go():
            st, _, _ = await ph.get(srv, f"/?t={websession.new_pair_code(d, 600)}&b=1", cross=True)
            assert st.startswith("302") and ph.jar[devices.COOKIE] != old     # identità persa: ospite
            r = await ph.role(srv)
            assert not r["trusted"] and not r["device"]["primary"]
        asyncio.run(go())


def test_telefono_nuovo_associato_ma_non_fidato_senza_conferma():
    td, d, srv = _env()
    with td, mock.patch.object(webui, "FAIL_DELAY", 0):
        _primary_phone(srv, d)

        async def go():
            new = Browser()
            st, _, _ = await new.open_link(srv, websession.new_pair_code(d, 600))
            assert st.startswith("302") and devices.COOKIE in new.jar and webui.COOKIE in new.jar
            r = await new.role(srv)
            assert not r["trusted"] and not r["admin"] and not r["device"]["primary"]
            st, _, _ = await new.post(srv, "/api/admin/login", {"password": "segreta123"})   # password giusta, ma…
            r = await new.role(srv)
            assert r["logged"] and not r["trusted"] and not r["admin"] and not r["device"]["primary"]  # serve il «Sì»
            did = new.jar[devices.COOKIE].split(".")[0]
            assert devices.set_trust(d, did, True) and (await new.role(srv))["admin"]   # conferma esplicita (PC/principale)
            assert not (await new.role(srv))["device"]["primary"]                       # fidato ≠ principale
        asyncio.run(go())


def test_ospite_su_dispositivo_non_associato():
    td, d, srv = _env()
    with td, mock.patch.object(webui, "FAIL_DELAY", 0):
        _primary_phone(srv, d)
        roles.set_voice(d, True)

        async def go():
            g = Browser()
            st, _, _ = await g.open_link(srv, websession.new_pair_code(d, 600))
            r = await g.role(srv)
            assert st.startswith("302") and r["guest"] and not r["trusted"] and not r["admin"]
        asyncio.run(go())


def test_riapertura_del_browser_con_sessione_persistente():
    td, d, srv = _env()
    with td, mock.patch.object(webui, "FAIL_DELAY", 0):
        ph = _primary_phone(srv, d)
        reopened = Browser()
        reopened.jar = dict(ph.jar)                                  # cookie persistenti (Max-Age): sopravvivono

        async def go():
            st, _, _ = await reopened.get(srv, "/")                  # icona sulla schermata Home: niente link
            r = await reopened.role(srv)
            assert st.startswith("200") and r["device"]["primary"] and r["trusted"] and r["admin"] and not r["guest"]
        asyncio.run(go())


def test_link_scaduto_riusato_e_ponte_che_non_consuma():
    td, d, srv = _env()
    with td, mock.patch.object(webui, "FAIL_DELAY", 0):
        async def go():
            code = websession.new_pair_code(d, 600)
            b = Browser()
            for _ in range(5):                                       # anteprime/scansioni: solo ponte, codice intatto
                st, h, _ = await b.get(srv, f"/?t={code}", cross=True)
                assert st.startswith("200") and "Set-Cookie" not in h
            assert websession.pending_pair_codes(d) == 1
            for _ in range(websession.PAIR_USES):
                st, _, _ = await Browser().get(srv, f"/?t={code}&b=1")
                assert st.startswith("302")
            st, h, _ = await Browser().get(srv, f"/?t={code}&b=1")
            assert not st.startswith("302") and "Set-Cookie" not in h       # esaurito
            old = websession.new_pair_code(d, 600, now=time.time() - 601)
            st, _, _ = await Browser().open_link(srv, old)
            assert not st.startswith("302")                                # scaduto
        asyncio.run(go())


def test_principale_non_si_ottiene_senza_autorizzazione():
    td, d, srv = _env()
    with td, mock.patch.object(webui, "FAIL_DELAY", 0):
        ph = _primary_phone(srv, d)
        did = ph.jar[devices.COOKIE].split(".")[0]

        async def go():
            forger = Browser()
            forger.jar[devices.COOKIE] = did + "." + "0" * 32        # id del principale, firma falsa
            st, _, _ = await forger.get(srv, f"/?t={websession.new_pair_code(d, 600)}")
            assert st.startswith("302")
            r = await forger.role(srv)
            assert r["device"]["id"] != did and not r["trusted"] and not r["device"]["primary"]
            await forger.post(srv, "/api/admin/login", {"password": "segreta123"})
            r = await forger.role(srv)
            assert not r["admin"] and not r["device"]["primary"]     # c'è già un principale: niente bootstrap
            st, h, b = await Browser().get(srv, "/?t=%3Cimg%20src%3Dx%3E")   # codice non valido: niente ponte né riflesso
            assert b"&amp;b=1" not in b and b"<img src=x>" not in b and "Set-Cookie" not in h
        asyncio.run(go())


def test_senza_cookie_o_sessione():
    td, d, srv = _env()
    with td, mock.patch.object(webui, "FAIL_DELAY", 0):
        async def go():
            st, _, _ = await Browser().get(srv, "/api/role")          # nessuna sessione
            assert st.startswith("401")
            code = websession.new_pair_code(d, 600)
            nocookies = Browser()
            st, _, _ = await nocookies.get(srv, f"/?t={code}", cross=True)
            st, _, _ = await nocookies.get(srv, f"/?t={code}&b=1", cross=True)   # browser che non salva cookie
            assert st.startswith("302")                               # entra, ma senza identità stabile:
            nocookies.jar.clear()
            assert (await nocookies.role(srv)).get("status", "").startswith("401")   # alla richiesta dopo, fuori
            assert not any(v.get("trusted") for v in devices.all_devices(d).values())
        asyncio.run(go())


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests_:
        t()
    print(f"test_fix131: {len(tests_)}/{len(tests_)} OK")
