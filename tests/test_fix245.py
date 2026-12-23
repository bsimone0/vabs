"""fix245: SSRF (Tailscale/CGNAT), scadenza totale, filtro dati privati in cerca_web, SEARXNG e redirect."""
from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from tests.stubs import install

install()

from vabs import i18n, mcp_server, webtools  # noqa: E402

PUBLIC = "93.184.216.34"


def _server(handler):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(16)

    def run():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            threading.Thread(target=_quiet, args=(handler, c), daemon=True).start()
    threading.Thread(target=run, daemon=True).start()
    return s, s.getsockname()[1]


def _quiet(handler, c):
    try:
        handler(c)
    except OSError:
        pass
    finally:
        c.close()


def _reply(data: bytes, hits=None):
    def h(c):
        first = c.recv(4096).split(b"\r\n")[0]
        if hits is not None:
            hits.append(first)
        c.sendall(data)
    return h


@contextmanager
def _net(dns, port=None):
    """DNS finto; se port è dato, ogni connessione finisce su 127.0.0.1:port."""
    realg, realc = socket.getaddrinfo, socket.create_connection
    seen = []

    def gai(host, p, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, p)) for ip in dns.get(host, host).split(",")]

    def conn(addr, timeout=None, **k):
        seen.append(addr)
        return realc(("127.0.0.1", port if port else addr[1]), timeout=timeout)
    socket.getaddrinfo, socket.create_connection = gai, conn
    try:
        yield seen
    finally:
        socket.getaddrinfo, socket.create_connection = realg, realc


def _refused(fn) -> str:
    try:
        r = fn()
    except webtools.WebError as e:
        return str(e)
    raise AssertionError(f"non rifiutato: {str(r)[-80:]!r}")


def test_non_global_addresses_refused():
    for ip in ("100.64.0.1", "100.101.102.103", "::ffff:100.64.0.1", "::ffff:127.0.0.1", "fd7a:115c:a1e0::1",
               "127.0.0.1", "10.0.0.1", "169.254.169.254", "0.0.0.0", "224.0.0.1", "fec0::1",
               "64:ff9b::7f00:1", "2002:7f00:1::", "2002:a9fe:a9fe::"):
        _refused(lambda: webtools._check_ip(ip))
    for ip in (PUBLIC, "2606:4700::1111", "::ffff:93.184.216.34"):
        webtools._check_ip(ip)


def test_tailnet_name_and_redirect_refused():
    s, p = _server(_reply(b"HTTP/1.1 302 F\r\nLocation: http://100.100.100.100/\r\n\r\n"))
    with _net({"nas.tail.ts.net": "100.101.102.103", "pub.test": PUBLIC}, p) as seen:
        _refused(lambda: webtools.fetch_text("http://nas.tail.ts.net/"))
        assert not seen, seen
        _refused(lambda: webtools.fetch_text("http://pub.test/"))
        assert [a[0] for a in seen] == [PUBLIC], seen
    s.close()


def test_error_does_not_reveal_internal_ip():
    with _net({"router.lan": "192.168.7.9"}):
        msg = _refused(lambda: webtools.fetch("http://router.lan/"))
    assert "192.168" not in msg and "non pubblico" in msg, msg


def _drip(c, head: bytes, piece: bytes):
    c.recv(4096)
    c.sendall(head)
    for _ in range(60):     # ~6 s: ogni pezzo arriva ben entro il timeout per singola lettura
        time.sleep(0.1)
        c.sendall(piece)


def _deadline_case(handler, url="http://pub.test/"):
    s, p = _server(handler)
    old = getattr(webtools, "TOTAL_TIMEOUT", None)
    webtools.TOTAL_TIMEOUT = 1.0
    try:
        with _net({"pub.test": PUBLIC}, p):
            t0 = time.monotonic()
            msg = _refused(lambda: webtools.fetch(url, timeout=3.0))
            took = time.monotonic() - t0
        assert took < 2.5 and "tempo scaduto" in msg, (took, msg)
    finally:
        webtools.TOTAL_TIMEOUT = old
        s.close()


def test_deadline_slow_body():
    _deadline_case(lambda c: _drip(c, b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\n", b"a"))


def test_deadline_slow_headers():
    _deadline_case(lambda c: _drip(c, b"HTTP/1.1 200 OK\r\nX-A: ", b"a"))


def test_deadline_slow_tls_handshake():
    _deadline_case(lambda c: _drip(c, b"\x16\x03\x03\x40\x00", b"\x00"), "https://pub.test/")


def test_deadline_spans_redirects():
    def h(c):
        c.recv(4096)
        time.sleep(0.4)
        c.sendall(b"HTTP/1.1 302 F\r\nLocation: /avanti\r\n\r\n")
    _deadline_case(h)


def test_searxng_private_only_for_configured_origin():
    hits: list[bytes] = []
    ok = b'HTTP/1.1 200 OK\r\n\r\n{"results":[{"title":"T","url":"u","content":"c"}]}'
    inner, ip = _server(_reply(ok, hits))
    where = {"loc": ""}

    def evil(c):
        line = c.recv(4096).split(b"\r\n")[0]
        if b"/ok" in line:
            c.sendall(ok)
        else:
            c.sendall(f"HTTP/1.1 302 F\r\nLocation: {where['loc']}\r\n\r\n".encode())
    s, p = _server(evil)
    old = os.environ.get("SEARXNG_URL")
    os.environ["SEARXNG_URL"] = f"http://127.0.0.1:{p}"
    try:
        where["loc"] = f"http://127.0.0.1:{p}/ok"       # stessa origine: consentito
        assert webtools.search("q")[0]["title"] == "T"
        for bad in (f"http://127.0.0.1:{ip}/admin", f"http://127.0.0.2:{p}/ok"):
            where["loc"] = bad
            _refused(lambda: webtools.search("q"))
        assert not hits, hits
    finally:
        os.environ.pop("SEARXNG_URL") if old is None else os.environ.__setitem__("SEARXNG_URL", old)
        s.close()
        inner.close()


def test_cerca_web_refuses_private_data():
    seen: list[str] = []
    orig = webtools.search
    webtools.search = lambda q, n=6, **k: seen.append(q) or []
    try:
        with tempfile.TemporaryDirectory() as d:
            team = mcp_server.Team(Path(d), home=Path(d), data=Path(d))
            team._log = lambda *a, **k: None
            out = asyncio.run(team.cerca_web("errore di mario.rossi@azienda.invalid su 192.168.1.50"))
            assert out.startswith("RIFIUTATO") and not seen, (out, seen)
            assert asyncio.run(team.cerca_web("documentazione asyncio")) == "nessun risultato"
            assert seen == ["documentazione asyncio"], seen
    finally:
        webtools.search = orig


def test_deadline_slow_dns_and_exit():
    """DNS che non risponde: la fetch rispetta la scadenza totale e l'interprete esce senza aspettarlo."""
    code = ("import socket, time\n"
            "from tests.stubs import install; install()\n"
            "from vabs import webtools\n"
            "socket.getaddrinfo = lambda *a, **k: time.sleep(60)\n"
            "webtools.TOTAL_TIMEOUT = 1.0\n"
            "t0 = time.monotonic()\n"
            "try:\n    webtools.fetch('http://pub.test/')\n"
            "except webtools.WebError as e:\n    print(time.monotonic() - t0 < 2.5, e)\n")
    try:
        r = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parent.parent,
                           capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        raise AssertionError("bloccata dal DNS") from None
    assert r.stdout.startswith("True") and "tempo scaduto" in r.stdout, (r.stdout, r.stderr[-300:])


def test_new_messages_translated():
    cat = i18n._catalog()
    for text in ("indirizzo non pubblico rifiutato", "tempo scaduto dopo 30 s"):
        assert cat.line(text) != text, text


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    fails = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
        except Exception as e:  # noqa: BLE001
            fails += 1
            print(f"  FAIL  {name}: {type(e).__name__}: {str(e)[:200]}")
    print(f"{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
