"""fix284 — App sul PC: a PC carico il servizio può metterci 25 secondi a svegliarsi. L'app aspetta, e non dice più «porta occupata da un
altro programma» quando è V.A.B.S stesso. Server finti su 127.0.0.1, niente rete."""
from __future__ import annotations

import contextlib
import socket
import tempfile
import threading
import traceback
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from vabs import desktop
from vabs import desktop_start as ds


@contextlib.contextmanager
def _risponde(corpo: bytes, stato: int = 200) -> Iterator[int]:
    class H(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(stato); self.send_header("Content-Length", str(len(corpo))); self.end_headers(); self.wfile.write(corpo)

        def log_message(self, *a: object) -> None: ...
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown(); srv.server_close()


@contextlib.contextmanager
def _tace() -> Iterator[int]:
    """Come systemd mentre V.A.B.S parte: accetta la connessione e non risponde."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); s.listen(16)
        yield s.getsockname()[1]


def _sessione(d: str, port: int) -> desktop.Session:
    return desktop.Session(Path(d), Path(d), Path(d), port)


def test_aspetta_il_servizio_che_si_sveglia():
    attese = []
    with tempfile.TemporaryDirectory() as d, _tace() as port, \
            mock.patch.object(desktop, "backend_ready", lambda port, timeout=3.0: False), \
            mock.patch.object(desktop, "wait_ready", lambda port, proc, timeout=desktop.READY_WAIT: attese.append(timeout) or timeout >= 40), \
            mock.patch.object(desktop, "start_backend", lambda *a, **k: 1 / 0):
        s = _sessione(d, port)
        assert s.ensure_local() == (True, "") and s.proc is None   # mai un secondo server sulla stessa porta
        assert attese == [desktop.READY_WAIT]


def test_chi_tace_non_e_un_altro_programma():
    with tempfile.TemporaryDirectory() as d, _tace() as port, mock.patch.object(desktop, "wait_ready", lambda *a, **k: False):
        ok, why = _sessione(d, port).ensure_local()
        assert not ok and why.startswith("V.A.B.S non risponde ancora") and "Riprova" in why and str(port) in why, why


def test_altro_programma_detto_subito():
    for corpo, stato in ((b"<h1>un altro sito</h1>", 200), (b"no", 404)):
        with tempfile.TemporaryDirectory() as d, _risponde(corpo, stato) as port, mock.patch.object(desktop, "wait_ready", lambda *a, **k: 1 / 0):
            ok, why = _sessione(d, port).ensure_local()
            assert not ok and "occupata da un altro programma" in why, why
    with _risponde(b'{"name": "V.A.B.S"}') as port:
        assert not desktop.other_server(port) and desktop.backend_ready(port)


def test_registro_solo_se_il_servizio_e_dell_app():
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "logs").mkdir(); (Path(d) / "logs/desktop-backend.log").write_text("riga di dicembre\n")
        assert [x[1] for x in ds.backend_error_state("V.A.B.S non risponde ancora", Path(d), "it")["lines"]] == ["V.A.B.S non risponde ancora"]
        assert any("riga di dicembre" in x[1] for x in ds.backend_error_state("non è partito: vedi logs/desktop-backend.log", Path(d), "it")["lines"])


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]


def main() -> int:
    ok = 0
    for t in TESTS:
        try:
            t(); ok += 1; print("PASS", t.__name__)
        except Exception:  # noqa: BLE001
            print("FAIL", t.__name__); traceback.print_exc()
    print(f"test_fix284: {ok}/{len(TESTS)} OK")
    return 0 if ok == len(TESTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
