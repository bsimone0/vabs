"""
test_fix105 — audit web: intestazioni di sicurezza su ogni risposta (CSP con hash dello script inline, niente iframe,
Permissions-Policy), link/QR di collegamento con un codice usa-e-getta invece del token principale (che resta valido per
l'app e il telecomando), cookie Secure anche dal link pubblico. Server vero su una porta libera per le intestazioni.
Solo dati finti.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import re
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401
from tests.test_fix20 import make, req  # noqa: E402
from tests.test_fix32 import ahandle  # noqa: E402
from vabs import funnel, webui, websession  # noqa: E402
from tests import posix_mode   # noqa: E402


async def _raw(srv, path: str) -> tuple[str, dict[str, str], bytes]:
    server = await asyncio.start_server(srv._client, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    r, w = await asyncio.open_connection("127.0.0.1", port)
    w.write(f"GET {path} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
    await w.drain()
    data = await r.read()
    w.close()
    server.close()
    head, _, body = data.partition(b"\r\n\r\n")
    lines = head.decode().split("\r\n")
    hdr = {k.lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:])}
    return lines[0], hdr, body


def test_security_headers_and_csp_hash():
    async def go():
        srv, _ = make()
        st, h, body = await _raw(srv, "/")
        assert "200" in st
        csp = h["content-security-policy"]
        scripts = re.findall(rb"<script>(.*?)</script>", body, re.S)
        assert scripts
        for sc in scripts:   # l'hash è quello dello script SERVITO (versione già sostituita)
            assert "'sha256-" + base64.b64encode(hashlib.sha256(sc).digest()).decode() + "'" in csp
        for part in ("default-src 'self'", "object-src 'none'", "frame-src 'none'", "child-src 'none'", "frame-ancestors 'none'", "base-uri 'none'"):
            assert part in csp, part
        assert "unsafe-eval" not in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
        assert h["x-frame-options"] == "DENY" and "camera=()" in h["permissions-policy"]
        assert h["referrer-policy"] == "no-referrer" and h["x-content-type-options"] == "nosniff"
        st, h, _ = await _raw(srv, "/api/ping")
        assert h["x-frame-options"] == "DENY" and "content-security-policy" not in h
    asyncio.run(go())


def test_pair_code_flow():
    async def go():
        with tempfile.TemporaryDirectory() as dd:
            d = Path(dd)
            srv, _ = make()
            srv.data = d
            code = websession.new_pair_code(d, 600)
            assert "tok123" not in code and len(code) >= 24
            assert posix_mode(d.joinpath(websession.PAIR), 0o600) == 0o600
            assert code not in d.joinpath(websession.PAIR).read_text()            # si salva solo l'hash
            st, h, b = await srv.handle(req("GET", f"/?t={code}"))   # fix131: senza cookie del dispositivo → secondo
            assert st.startswith("200") and "Set-Cookie" not in h and f"/?t={code}&amp;b=1".encode() in b   # passaggio
            for _ in range(websession.PAIR_USES):                               # (il primo non consuma il codice)
                st, h, _ = await srv.handle(req("GET", f"/?t={code}&b=1"))
                assert st.startswith("302") and h["Set-Cookie"].startswith(webui.COOKIE + "=")
            st, h, _ = await srv.handle(req("GET", f"/?t={code}&b=1"))
            assert not st.startswith("302") and "Set-Cookie" not in h            # esaurito
            code2 = websession.new_pair_code(d, 600)
            st, h, b = await ahandle(srv, "POST", "/api/login", {"token": code2})  # anche dal campo «token»
            assert b.get("ok"), b
            st, h, _ = await srv.handle(req("GET", "/?t=tok123"))                # token principale: invariato
            assert st.startswith("302")
            old = websession.new_pair_code(d, 600, now=time.time() - 601)        # scaduto
            st, h, _ = await srv.handle(req("GET", f"/?t={old}&b=1"))
            assert not st.startswith("302")
            code3 = websession.new_pair_code(d, 600)
            webui.rotate_token(d)                                                # rotazione: muoiono anche i codici
            st, h, _ = await srv.handle(req("GET", f"/?t={code3}&b=1"))
            assert not st.startswith("302")
    with mock.patch.object(webui, "FAIL_DELAY", 0):
        asyncio.run(go())


def test_links_never_carry_master_token():
    with tempfile.TemporaryDirectory() as dd:
        d = Path(dd)
        tok = webui.ensure_token(d)
        link = f"https://pc.ts.net/?t={funnel.pair_code(d)}"
        assert tok not in link and websession.use_pair_code(d, link.split("?t=")[1])
        src = Path(webui.__file__).read_text(encoding="utf-8") + Path(funnel.__file__).read_text(encoding="utf-8")
        assert "?t={token}" not in src and "?t={webui.ensure_token(data)}" not in src


def test_secure_cookie_over_funnel():
    r = webui.Request("GET", "/", {funnel.HEADER: "?1"}, b"")
    assert webui.WebServer._secure(r) == "; Secure"
    assert webui.WebServer._secure(webui.Request("GET", "/", {}, b"")) == ""   # 127.0.0.1 in chiaro: niente Secure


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
    print(f"test_fix105: {ok}/{len(tests_)} OK")
