"""
test_fix84 — P23: nomi delle note senza data doppia («2026-12-06 2026-12-06 …» da VABS.md importato) + rinomina dei
file già creati (indici corretti, anche nella sincronizzazione con la chiavetta). P24: test_fix59 non scrive nel VERO
logs/usbwatch.log. Pulizia: socket vabs-core-* morti tolti, test_fix76 senza cartelle in /tmp. Niente rete.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix81 import _Vault  # noqa: E402
from vabs import notes  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_import_senza_data_doppia():
    with _Vault() as t:
        proj = t / "proj"
        proj.mkdir()
        (proj / "VABS.md").write_text("# m\n\n## Chat recenti (riassunti automatici)\n- 2026-12-06 «conta righe»: 10 righe\n")
        p = notes.write_note(proj, "nuova nota")
        names = [f.name for f in p.parent.glob("*.md")]
        assert any(n.startswith("2026-12-06 «conta righe»") for n in names), names
        assert not any("2026-12-06 2026-12-06" in n for n in names), names


def test_rinomina_vecchi_e_indice():
    with tempfile.TemporaryDirectory() as t:
        v = Path(t)
        (v / "p").mkdir()
        (v / "p" / "2026-12-06 2026-12-06 «x».md").write_text("a")
        (v / "p" / "2026-12-06 «x».md").write_text("b")   # nome già preso → (2)
        (v / "p.md").write_text("# p\n- [[2026-12-06 2026-12-06 «x»]] (chat)\n- [[2026-12-06 «x»]] (chat)\n")
        assert notes.fix_double_dates(v) == 1
        assert (v / "p" / "2026-12-06 «x» (2).md").read_text() == "a"
        idx = (v / "p.md").read_text()
        assert "[[2026-12-06 «x» (2)]]" in idx and "2026-12-06 2026-12-06" not in idx
        assert notes.fix_double_dates(v) == 0


def test_sync_rinomina_anche_chiavetta():
    with tempfile.TemporaryDirectory() as t:
        pc, usb = Path(t) / "pc", Path(t) / "usb"
        (usb / "p").mkdir(parents=True)
        (usb / "p" / "2026-12-07 2026-12-07 y.md").write_text("c")
        notes.sync_dirs(pc, usb)
        allf = [f.name for f in list(pc.rglob("*.md")) + list(usb.rglob("*.md"))]
        assert allf and not any("2026-12-07 2026-12-07" in n for n in allf), allf


def test_fix59_non_scrive_nel_log_vero():
    src = (ROOT / "tests" / "test_fix59.py").read_text()
    assert "usbwatch.Watcher(ROOT," not in src and "usbwatch.Watcher(d, d, d," in src


def test_socket_morti_tolti_vivi_no():
    import socket
    from vabs import core
    with tempfile.TemporaryDirectory() as t:
        dead, live = Path(t) / "vabs-core-dead", Path(t) / "vabs-core-live"
        dead.mkdir(), live.mkdir()
        (dead / "permessi.sock").write_text("")
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(str(live / "permessi.sock"))
        srv.listen(1)
        try:
            assert core.sweep_sockets(t) == 1
            assert not dead.exists() and live.exists()
        finally:
            srv.close()
    src = (ROOT / "vabs" / "core.py").read_text()
    assert "sweep_sockets()\n        d = tempfile.mkdtemp" in src
    assert "mkdtemp" not in (ROOT / "tests" / "test_fix76.py").read_text()


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix84: {len(tests)}/{len(tests)} OK")
