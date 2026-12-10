"""fix59 (autoavvio chiavetta): vabs/usbwatch.py ascolta udisks2 → chiavetta V.A.B.S (casa.json del PC principale) = notifica
Apri/Ignora → TUI; chiavette estranee ignorate (smontate se le ha montate lui). build_usb scrive autorun.inf/autorun.sh/.autorun + icona."""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "portable"))

from vabs import usbwatch  # noqa: E402
import build_usb  # noqa: E402

ADDED = ("/org/freedesktop/UDisks2: org.freedesktop.DBus.ObjectManager.InterfacesAdded "
         "(objectpath '/org/freedesktop/UDisks2/block_devices/sdb1', {'org.freedesktop.UDisks2.Block': "
         "{'Device': <b'/dev/sdb1'>, 'HintSystem': <false>}, 'org.freedesktop.UDisks2.Filesystem': {'MountPoints': <@aay []>}})")
ADDED_DISK = ("/org/freedesktop/UDisks2: org.freedesktop.DBus.ObjectManager.InterfacesAdded "
              "(objectpath '/org/freedesktop/UDisks2/block_devices/sdb', {'org.freedesktop.UDisks2.Block': {'HintSystem': <false>}})")
REMOVED = ("/org/freedesktop/UDisks2: org.freedesktop.DBus.ObjectManager.InterfacesRemoved "
           "(objectpath '/org/freedesktop/UDisks2/block_devices/sdb1', ['org.freedesktop.UDisks2.Block'])")


class Proc:
    def __init__(self, rc=0, out=""):
        self.returncode, self.stdout, self.stderr = rc, out, ""


def _watcher(d: Path, ours: bool, mounted: str = "", asks=None):
    calls: list[list[str]] = []
    launched: list[Path] = []
    mnt = d / "mnt"
    (mnt / "vabs-usb").mkdir(parents=True, exist_ok=True)

    def run(cmd, **_k):
        calls.append(cmd)
        if cmd[0] == "findmnt":
            return Proc(0 if mounted else 1, mounted)
        if cmd[:2] == ["udisksctl", "mount"]:
            return Proc(0, f"Mounted {cmd[3]} at {mnt}\n")
        return Proc(0, "")

    w = usbwatch.Watcher(d, d, d,   # fix84 (P24): log in d, non nel vero logs/
                         run=run, launch=lambda h, wd, data: launched.append(h) or True,
                         ask=(lambda t, b: asks.append(t) or True) if asks is not None else (lambda t, b: True),
                         find_home=lambda usb: ROOT if ours else None)
    return w, calls, launched


def test_parse():
    assert usbwatch.parse_added(ADDED) == "/dev/sdb1"
    assert usbwatch.parse_added(ADDED_DISK) is None          # disco intero senza filesystem
    assert usbwatch.parse_added("qualcos'altro") is None
    assert usbwatch.parse_added(ADDED.replace("sdb1", "loop9")) is None   # immagine della VM (vm.sh) montata da lui: rompeva M7
    assert usbwatch.parse_removed(REMOVED) == "/dev/sdb1"
    assert usbwatch.parse_removed(ADDED) is None


def test_nostra_notifica_e_apre():
    with tempfile.TemporaryDirectory() as t:
        asks: list[str] = []
        w, calls, launched = _watcher(Path(t), ours=True, asks=asks)
        assert w.handle("/dev/sdb1") == "nostra"
        assert asks and "V.A.B.S" in asks[0]
        assert launched == [ROOT]
        assert ["udisksctl", "mount", "-b", "/dev/sdb1", "--no-user-interaction"] in calls


def test_estranea_montata_da_noi_smontata():
    with tempfile.TemporaryDirectory() as t:
        asks: list[str] = []
        w, calls, launched = _watcher(Path(t), ours=False, asks=asks)
        assert w.handle("/dev/sdb1") == "estranea"
        assert not asks and not launched
        assert ["udisksctl", "unmount", "-b", "/dev/sdb1", "--no-user-interaction"] in calls


def test_estranea_gia_montata_non_toccata():
    with tempfile.TemporaryDirectory() as t:
        w, calls, _ = _watcher(Path(t), ours=False, mounted=str(Path(t) / "mnt"))
        assert w.handle("/dev/sdb1") == "estranea"
        assert not any(c[:2] in (["udisksctl", "unmount"], ["udisksctl", "mount"]) for c in calls)


def test_una_notifica_per_inserimento():
    with tempfile.TemporaryDirectory() as t:
        asks: list[str] = []
        w, _, _ = _watcher(Path(t), ours=True, asks=asks)
        w.on_line(ADDED)
        w.on_line(ADDED)
        assert len(asks) == 1
        w.on_line(REMOVED)
        w.on_line(ADDED)
        assert len(asks) == 2


def test_ignora_non_apre():
    with tempfile.TemporaryDirectory() as t:
        w, _, launched = _watcher(Path(t), ours=True)
        w.ask = lambda t_, b: False
        assert w.handle("/dev/sdb1") == "nostra" and not launched


def test_desktop_e_stato():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        os.environ["XDG_CONFIG_HOME"] = str(d / "cfg")
        try:
            txt = usbwatch.desktop_text(Path("/home/a b/vabs"))
            assert "--usb-watch run" in txt and '"/home/a b/vabs/.venv/bin/python"' in txt
            assert usbwatch.cli(["status"], ROOT, d, d) == 0
            assert usbwatch.cli(["boh"], ROOT, d, d) == 2
            assert usbwatch.another_running(d) is False
            (d / "usbwatch.pid").write_text(str(os.getpid()))
            assert usbwatch.another_running(d) is True
        finally:
            del os.environ["XDG_CONFIG_HOME"]


def test_build_usb_autorun():
    with tempfile.TemporaryDirectory() as t:
        target = Path(t)
        (target / "vabs-usb").mkdir()
        build_usb.write_autorun(target)
        inf = (target / "autorun.inf").read_bytes()
        assert b"\r\n" in inf and b"label=V.A.B.S" in inf and b"icon=vabs-usb\\vabs.ico" in inf
        sh = (target / "autorun.sh").read_text()
        assert "vabs-usb/avvia.sh" in sh and sh.startswith("#!/bin/sh")
        assert (target / ".autorun").read_text() == sh
        ico = (target / "vabs-usb" / "vabs.ico").read_bytes()
        assert ico[:4] == b"\0\0\1\0" and b"PNG" in ico[:40]


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    fails = 0
    for n, f in tests:
        try:
            f()
            print(f"  ✓ {n}")
        except Exception:
            fails += 1
            print(f"  ✗ {n}")
            traceback.print_exc()
    print(f"\n{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
