"""fix171: il terminale aperto dal servizio vabs-wake non eredita Nice=15 / CPUQuota (scrittura a scatti)."""
import os
import tempfile
from pathlib import Path
from unittest import mock

from tests import stubs  # noqa: F401
from vabs import autostart

PROJECT = Path(__file__).resolve().parent.parent


def test_da_servizio_usa_systemd_run():
    with tempfile.TemporaryDirectory() as d, \
         mock.patch.dict(os.environ, {"INVOCATION_ID": "x", "DISPLAY": ":0"}), \
         mock.patch.object(autostart, "find_terminal", return_value=("xterm", "-e")), \
         mock.patch.object(autostart.shutil, "which", return_value="/usr/bin/systemd-run"), \
         mock.patch.object(autostart.subprocess, "Popen") as po:
        assert autostart.launch(PROJECT, Path(d), Path(d))
        c = po.call_args.args[0]
        assert c[0].endswith("systemd-run") and "Nice=0" in c and "--setenv=DISPLAY=:0" in c and "xterm" in c


def test_senza_servizio_nessun_systemd_run():
    with tempfile.TemporaryDirectory() as d, \
         mock.patch.dict(os.environ, {}, clear=False), \
         mock.patch.object(autostart, "find_terminal", return_value=("xterm", "-e")), \
         mock.patch.object(autostart.subprocess, "Popen") as po:
        os.environ.pop("INVOCATION_ID", None)
        autostart.launch(PROJECT, Path(d), Path(d))
        assert po.call_args.args[0][0] == "xterm"


if __name__ == "__main__":
    n = 0
    for f in (test_da_servizio_usa_systemd_run, test_senza_servizio_nessun_systemd_run):
        f(); n += 1
    print(f"test_fix171 {n}/{n}")
