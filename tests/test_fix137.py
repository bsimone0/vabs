"""
fix135b (file fix137): PARITÀ macOS/Windows per ciò che su Linux usa systemd/D-Bus — lavori programmati, avvio
all'accesso, collegamento sul desktop, avvio vocale, microfono, app web, link pubblico, spegnimento, notifiche.
SIMULATI su Linux (nessun Mac/Windows vero): si sostituisce osservice.current() e si registrano i comandi.
Esecuzione:   python -m tests.test_fix137
"""
from __future__ import annotations

import os
import plistlib
import sys
import tempfile
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import osservice  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NS = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"


class Rec:
    """run= finto: registra i comandi, risponde ok."""
    def __init__(self, rc: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.calls: list[list[str]] = []
        self.kw: list[dict] = []
        self.rc, self.stdout, self.stderr = rc, stdout, stderr

    def __call__(self, argv, **kw):
        self.calls.append([str(a) for a in argv])
        self.kw.append(kw)
        return SimpleNamespace(returncode=self.rc, stdout=self.stdout, stderr=self.stderr)


def _env(tmp: Path) -> dict[str, str]:
    return {"VABS_LAUNCHAGENTS_DIR": str(tmp / "LaunchAgents"), "VABS_STARTUP_DIR": str(tmp / "Startup"),
            "VABS_DESKTOP_DIR": str(tmp / "Desktop"), "XDG_DATA_HOME": str(tmp / "share")}


def test_orari_forma_neutra_e_cal_solo_linux():
    assert osservice.schedule_spec("boot") == {"kind": "boot"}
    assert osservice.schedule_spec("ogni ora") == {"kind": "hourly"}
    assert osservice.schedule_spec("every 6h") == {"kind": "every", "seconds": 21600}
    assert osservice.schedule_spec("daily 7:05") == {"kind": "daily", "h": 7, "m": 5}
    assert osservice.schedule_spec("weekly ven 18:30") == {"kind": "weekly", "dow": "Fri", "h": 18, "m": 30}
    assert osservice.schedule_spec("settimanale") == {"kind": "weekly", "dow": "Mon", "h": 9, "m": 0}
    for bad in ("cal:Mon *-*-* 10:00", "every 5m", "boh"):
        try:
            osservice.schedule_spec(bad)
            raise AssertionError(bad)
        except ValueError:
            pass


def test_plist_launchd():
    d = plistlib.loads(osservice.plist_bytes("com.vabs.job-x", ["/py", "main.py", "--run-job", "x"], "/w",
                                             {"kind": "weekly", "dow": "Sun", "h": 8, "m": 0}))
    assert d["StartCalendarInterval"] == {"Weekday": 0, "Hour": 8, "Minute": 0}
    assert d["ProgramArguments"][-1] == "x" and d["WorkingDirectory"] == "/w" and d["Nice"] == 10
    assert "RunAtLoad" not in d and "KeepAlive" not in d
    path = d["EnvironmentVariables"]["PATH"].split(":")          # launchd: senza questo mancano ffmpeg/git/claude di brew
    assert "/opt/homebrew/bin" in path and "/usr/local/bin" in path and d["EnvironmentVariables"]["PYTHONUTF8"] == "1"
    assert osservice.agent_path("/a:/opt/homebrew/bin").startswith("/a:/opt/homebrew/bin:/usr/local/bin")
    d = plistlib.loads(osservice.plist_bytes("l", ["a"], spec={"kind": "every", "seconds": 1800}))
    assert d["StartInterval"] == 1800
    d = plistlib.loads(osservice.plist_bytes("l", ["a"], at_login=True, keep_alive=True, nice=15))
    assert d["RunAtLoad"] is True and d["KeepAlive"] == {"SuccessfulExit": False} and d["Nice"] == 15


def test_xml_utilita_di_pianificazione():
    x = osservice.task_xml("V.A.B.S job", [r"C:\v\.venv\Scripts\pythonw.exe", r"C:\v\main.py", "--run-job", "a&b"],
                           r"C:\Users\u\progetti", {"kind": "weekly", "dow": "Tue", "h": 9, "m": 0})
    root = ET.fromstring(x.split("\n", 1)[1])
    assert root.find(f".//{NS}DaysOfWeek/{NS}Tuesday") is not None
    assert root.find(f".//{NS}StartWhenAvailable").text == "true"            # = Persistent=true
    assert root.find(f".//{NS}RunLevel").text == "LeastPrivilege"            # niente amministratore
    assert root.find(f".//{NS}Arguments").text.endswith('"a&b"')             # & tra virgolette
    x = osservice.task_xml("j", ["p"], None, {"kind": "every", "seconds": 7200})
    assert "<Interval>PT120M</Interval>" in x
    assert "<Interval>PT60M</Interval>" in osservice.task_xml("j", ["p"], None, {"kind": "hourly"})
    try:
        osservice.task_xml("j", ["p"], None, {"kind": "boot"})
        raise AssertionError("boot va nella cartella Esecuzione automatica")
    except ValueError:
        pass


def test_lavori_programmati_mac_e_windows():
    from vabs import scheduler
    with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, _env(Path(t))):
        job = scheduler.Job(name="report", schedule="daily 09:00", prompt="riassumi", directory=t)
        rec = Rec()
        with mock.patch.object(osservice, "current", lambda: "mac"), mock.patch("subprocess.run", rec):
            msgs = scheduler.install(job)
            p = Path(t) / "LaunchAgents" / "com.vabs.job-report.plist"
            assert p.is_file() and "attivato" in msgs[0], msgs
            log = Path(plistlib.loads(p.read_bytes())["StandardOutPath"])
            assert log.parent.is_dir()                               # creata PRIMA del bootstrap
            assert plistlib.loads(p.read_bytes())["ProgramArguments"][-2:] == ["--run-job", "report"]
            assert any(c[:2] == ["launchctl", "bootstrap"] for c in rec.calls)
            scheduler.uninstall("report")
            assert not p.exists() and any(c[:2] == ["launchctl", "bootout"] for c in rec.calls)
            try:   # cal: rifiutato già quando si aggiunge il lavoro
                scheduler.JobStore(Path(t)).add(scheduler.Job(name="c", schedule="cal:Mon 10:00", prompt="x", directory=t))
                raise AssertionError("cal: su mac")
            except ValueError:
                pass
        rec = Rec(stdout='"\\VABS\\job-report","16/12/2026 09:00:00","Pronto"\n"\\Altro\\x","N/A","Pronto"\n')
        with mock.patch.object(osservice, "current", lambda: "win"), mock.patch("subprocess.run", rec):
            scheduler.install(job)
            create = next(c for c in rec.calls if c[:2] == ["schtasks", "/Create"])
            assert create[3] == "VABS\\job-report" and "/XML" in create
            assert scheduler.next_runs() == {"report": "16/12/2026 09:00:00"}
            scheduler.install(scheduler.Job(name="avvio", schedule="boot", prompt="x", directory=t))
            cmd = Path(t) / "Startup" / "vabs-job-avvio.cmd"
            assert cmd.is_file() and "--run-job avvio" in cmd.read_text()
            scheduler.uninstall("avvio")
            assert not cmd.exists()


def test_avvio_accesso_collegamento_e_lancio():
    from vabs import autostart
    with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, _env(Path(t))):
        home, wd, data = Path(t) / "vabs", Path(t) / "progetti", Path(t) / "data"
        for d in (home, wd, data):
            d.mkdir()
        rec, spawned = Rec(), []
        with mock.patch.object(osservice, "current", lambda: "mac"), mock.patch("subprocess.run", rec), \
                mock.patch.object(osservice, "detached", lambda argv, wd=None, env=None: spawned.append(argv) or 1), \
                mock.patch("vabs.desktop.wanted", return_value=False):
            out = autostart.enable(home, wd, data)
            assert out[0].startswith("✓"), out
            pl = plistlib.loads((Path(t) / "LaunchAgents" / "com.vabs.autostart.plist").read_bytes())
            assert pl["RunAtLoad"] and pl["ProgramArguments"][:3] == ["open", "-a", "Terminal"]
            script = Path(pl["ProgramArguments"][3])
            assert os.access(script, os.X_OK) and "--tui" in script.read_text() and str(wd) in script.read_text()
            assert autostart.status(data) == ["autostart: ACCESO"]
            assert autostart.disable(data)[0] == "✓ autostart disattivato"
            sc = autostart.shortcut(home, wd, data)
            assert (Path(t) / "Desktop" / "V.A.B.S.command").is_file(), sc
            assert autostart.launch(home, wd, data) and spawned[-1][:3] == ["open", "-a", "Terminal"]
        with mock.patch.object(osservice, "current", lambda: "win"), mock.patch("subprocess.run", Rec()), \
                mock.patch.object(osservice, "detached", lambda argv, wd=None, env=None: spawned.append(argv) or 1), \
                mock.patch("vabs.desktop.wanted", return_value=False):
            assert autostart.enable(home, wd, data)[0].startswith("✓")
            cmd = (Path(t) / "Startup" / "vabs-autostart.cmd").read_text()
            assert "cmd /k" in cmd and "autostart.cmd" in cmd
            assert "vabs.cmd" in (data / "autostart.cmd").read_text()
            assert autostart.status(data) == ["autostart: ACCESO"]
            autostart.disable(data)
            assert not (Path(t) / "Startup" / "vabs-autostart.cmd").exists()
            autostart.shortcut(home, wd, data)
            assert (Path(t) / "Desktop" / "V.A.B.S.cmd").is_file()
            assert autostart.launch(home, wd, data) and spawned[-1][:2] == ["cmd", "/c"]


def test_sveglia_apre_l_app_su_mac_e_windows():
    """fix195: con uno schermo la parola di sveglia apre l'APP (non il terminale) anche su Mac/Windows, con VABS_WAKE=1."""
    from vabs import autostart
    with tempfile.TemporaryDirectory() as t:
        home, wd, data = Path(t) / "vabs", Path(t) / "progetti", Path(t) / "data"
        for d in (home, wd, data):
            d.mkdir()
        got = []
        for name in ("mac", "win"):
            with mock.patch.object(osservice, "current", lambda n=name: n), \
                    mock.patch.object(osservice, "detached", lambda argv, wd=None, env=None: got.append((argv, env)) or 1), \
                    mock.patch("vabs.desktop.wanted", return_value=True):
                assert autostart.launch(home, wd, data)
        (mac_argv, mac_env), (win_argv, win_env) = got
        assert mac_argv[0] == str(home / "vabs.sh") and "--app" in mac_argv and mac_env == {"VABS_WAKE": "1"}
        assert win_argv[1] == str(home / "main.py") and "--app" in win_argv and win_env == {"VABS_WAKE": "1"}


def test_avvio_vocale_e_microfono():
    from vabs import voice, wakeword
    with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, _env(Path(t))):
        home, data = Path(t) / "vabs", Path(t) / "data"
        home.mkdir()
        rec, lines = Rec(), []
        with mock.patch.object(osservice, "current", lambda: "mac"), \
                mock.patch.dict(sys.modules, {"vosk": SimpleNamespace()}), \
                mock.patch.object(wakeword, "ensure_model", lambda d, o=None: d), \
                mock.patch.object(voice, "unavailable_reason", lambda: None):
            assert wakeword.cli(["on"], home, data, Path(t), run=rec, out=[].append) == 2   # fix213: su Mac vosk non esiste
            with mock.patch.object(wakeword, "unsupported_reason", lambda os_name=None: ""):   # prova solo l'impianto launchd
                assert wakeword.cli(["on"], home, data, Path(t), run=rec, out=lines.append) == 0, lines
            pl = plistlib.loads((Path(t) / "LaunchAgents" / "com.vabs.wake.plist").read_bytes())
            assert pl["ProgramArguments"][1:4] == ["-m", "vabs.wakeword", "run"] and pl["Nice"] == 15
            assert pl["KeepAlive"] and any(c[:2] == ["launchctl", "kickstart"] for c in rec.calls)
            assert wakeword.cli(["off"], home, data, Path(t), run=rec, out=lines.append) == 0
            assert not (Path(t) / "LaunchAgents" / "com.vabs.wake.plist").exists()
            assert not any("systemctl" in c for c in rec.calls)
        with mock.patch.object(osservice.shutil, "which", lambda n: "/opt/ffmpeg" if n == "ffmpeg" else None):
            mac = osservice.recorder_cmd(16000, "mac")
            assert mac[:5] == ["/opt/ffmpeg", "-loglevel", "quiet", "-f", "avfoundation"] and mac[-1] == "-"
            win = osservice.recorder_cmd(16000, "win", run=Rec(stderr='[dshow] "Microfono (Realtek)" (audio)\n'))
            assert "audio=Microfono (Realtek)" in win and "dshow" in win
            with mock.patch.object(osservice, "current", lambda: "win"), mock.patch("subprocess.run", Rec(stderr="")):
                try:   # nessun microfono trovato → messaggio chiaro, non un comando rotto
                    voice.recorder_cmd()
                    raise AssertionError("serviva VoiceError")
                except voice.VoiceError as e:
                    assert "winget install ffmpeg" in str(e)


def test_file_cmd_senza_espansione_di_variabili():
    txt = osservice.launcher_script(Path(r"C:\v"), Path(r"C:\Users\u\100%USERNAME%x & y"), "win")
    assert "100%%USERNAME%%x & y" in txt and '"C:\\Users' in txt     # % raddoppiato, & tra virgolette


def test_notifiche_senza_iniezione():
    evil = 'x" & do shell script "rm -rf ~" & "'
    argv, env = osservice.notify_cmd(evil, "corpo", "mac")
    assert argv[0] == "osascript" and argv[-2] == evil and evil not in " ".join(argv[:-2]) and env == {}
    argv, env = osservice.notify_cmd(evil, "b", "win")
    assert evil not in " ".join(argv) and env["VABS_N_TITLE"] == evil
    rec = Rec()
    with mock.patch.object(osservice, "current", lambda: "win"):
        assert osservice.notify("t", "b", run=rec) and rec.kw[0]["env"]["VABS_N_BODY"] == "b"


def test_spegnimento_e_link_pubblico_senza_systemd():
    from vabs import funnel, power
    with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, _env(Path(t))):
        spawned, killed = [], []
        fake = mock.patch.object(osservice, "detached", lambda argv, wd=None: spawned.append(argv) or 4242)
        with mock.patch.object(osservice, "current", lambda: "win"), fake, \
                mock.patch("vabs.oscompat.kill_tree", lambda pid, hard=False: killed.append(pid)):
            ok, msg = power.schedule(2, run=Rec())
            assert ok and "/spegni annulla" in msg and power.pending()
            assert '[["shutdown", "/s", "/t", "0"]]' in spawned[-1] and spawned[-1][3] == "120"
            assert power.cancel()[1].startswith("spegnimento ANNULLATO") and killed == [4242] and not power.pending()
        with mock.patch.object(osservice, "current", lambda: "mac"), fake, \
                mock.patch.object(funnel, "funnel_allowed", lambda ts: (True, "")):
            ok, msg = funnel.on(Path(t) / "d", 8765, hours=1, ts=lambda *a, **k: (0, ""), run=Rec())
            assert ok and "si spegne da solo" in msg
            assert "funnel" in spawned[-1][4] and "serve" in spawned[-1][4] and 3590 <= int(spawned[-1][3]) <= 3600
        assert osservice.poweroff_cmds("mac")[0][0] == "osascript"


def test_app_web_servizio_e_tailscale():
    from vabs import webui
    with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, _env(Path(t))):
        rec = Rec()
        with mock.patch.object(osservice, "current", lambda: "mac"):
            r = webui.install_units(Path(t), Path(t) / "progetti", 8765, run=rec)
            pl = plistlib.loads((Path(t) / "LaunchAgents" / "com.vabs.web.plist").read_bytes())
            assert r.returncode == 0 and pl["RunAtLoad"] and "--web" in pl["ProgramArguments"]
            assert "--web-idle" not in pl["ProgramArguments"]       # senza porta dormiente non deve spegnersi da solo
            assert not any("systemctl" in c for c in rec.calls)
        with mock.patch.object(osservice.shutil, "which", lambda n: None), \
                mock.patch.object(osservice.os.path, "exists", lambda p: p == osservice.TS_PATHS["mac"][0]):
            assert osservice.tailscale_exe("mac") == osservice.TS_PATHS["mac"][0]


def test_solo_due_opzioni_restano_linux_e_si_spiega():
    import argparse
    from vabs import oscompat
    for flag in ("web_setup", "web_pubblico", "wake", "jobs", "job_add", "run_job", "autostart", "desktop", "autocollaudo"):
        assert oscompat.linux_only(argparse.Namespace(**{flag: "x"})) == "", flag
    assert oscompat.NOT_NEEDED["--ollama-permission"].startswith("su Linux")
    mn = (ROOT / "main.py").read_text()
    assert "oscompat.NOT_NEEDED[bad]" in mn and "usa systemd/D-Bus" not in mn


def test_pythonw_senza_stdout_scrive_nel_log():
    with tempfile.TemporaryDirectory() as t, mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
        osservice.ensure_streams("background", Path(t))
        print("ciao dal lavoro")
        sys.stdout.flush()
        assert sys.stdout is sys.stderr and sys.stdout.name.endswith("background.log")
        sys.stdout.close()
        assert (Path(t) / "logs" / "background.log").read_text(encoding="utf-8") == "ciao dal lavoro\n"
    assert "osservice.ensure_streams(\"background\")" in (ROOT / "main.py").read_text()
    assert "osservice.ensure_streams(\"wake\")" in (ROOT / "vabs" / "wakeword.py").read_text()


def main() -> int:
    tests = [test_orari_forma_neutra_e_cal_solo_linux, test_plist_launchd, test_xml_utilita_di_pianificazione,
             test_lavori_programmati_mac_e_windows, test_avvio_accesso_collegamento_e_lancio, test_avvio_vocale_e_microfono,
             test_notifiche_senza_iniezione, test_spegnimento_e_link_pubblico_senza_systemd, test_app_web_servizio_e_tailscale,
             test_solo_due_opzioni_restano_linux_e_si_spiega, test_pythonw_senza_stdout_scrive_nel_log,
             test_file_cmd_senza_espansione_di_variabili, test_sveglia_apre_l_app_su_mac_e_windows]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print(f"OK   {t.__name__}")
        except Exception:  # noqa: BLE001
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
