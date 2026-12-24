"""
vabs/osservice.py — PARITÀ Windows/macOS per tutto ciò che su Linux passa da systemd, D-Bus o freedesktop.

  Linux    systemd utente (resta nei moduli di sempre: scheduler, webui, wakeword, funnel, power)
  macOS    launchd: agenti utente in ~/Library/LaunchAgents (launchctl bootstrap/bootout gui/<uid>), nessun sudo
  Windows  Utilità di pianificazione (schtasks /Create /XML, per l'utente, senza amministratore) + cartella
           «Esecuzione automatica» per ciò che parte all'accesso (un trigger «all'accesso» di schtasks chiede l'admin)

Qui c'è SOLO la traduzione verso launchd/schtasks e le piccole cose di sistema (notifiche, terminale, registrazione,
spegnimento, comandi ritardati). Ogni funzione che esegue comandi accetta `run=` (prove simulate senza Mac/Windows).
NON PROVATO su un Mac o un Windows veri: tutto è coperto da prove simulate (tests/test_fix137.py).
"""
from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable
from xml.sax.saxutils import escape

LABEL_PREFIX = "com.vabs."
TASK_FOLDER = "VABS"
WIN_DAYS = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday",
            "Sat": "Saturday", "Sun": "Sunday"}
MAC_DAYS = {"Sun": 0, "Mon": 1, "Tue": 2, "Wed": 3, "Thu": 4, "Fri": 5, "Sat": 6}
TS_PATHS = {"mac": ["/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/usr/local/bin/tailscale",
                    "/opt/homebrew/bin/tailscale"],
            "win": [r"C:\Program Files\Tailscale\tailscale.exe"]}


def _run(*a: Any, **k: Any) -> Any:
    """subprocess.run letto al momento della chiamata (le prove lo sostituiscono)."""
    if k.get("text") and "encoding" not in k:
        from .oscompat import native_text
        k = {**k, **native_text()}
    return subprocess.run(*a, **k)


def current() -> str:
    """'linux' | 'mac' | 'win' (le prove la sostituiscono per simulare gli altri sistemi)."""
    if os.name == "nt" or sys.platform.startswith("win"):
        return "win"
    return "mac" if sys.platform == "darwin" else "linux"


# ───────────────────────────── orari: dal testo dei lavori a una forma neutra ─────────────────────────────
def schedule_spec(text: str) -> dict[str, Any]:
    """Stesso testo di scheduler.parse_schedule (che lo convalida per primo) → forma neutra per launchd/schtasks."""
    from .scheduler import parse_schedule
    lines = parse_schedule(text)            # stessi errori e stessi limiti (es. minimo 15 minuti) su ogni sistema
    t = " ".join(text.lower().split())
    if t.startswith("cal:"):
        raise ValueError("cal:<OnCalendar> esiste solo su Linux (systemd): usa hourly · daily HH:MM · weekly lun HH:MM · every 6h")
    if lines == ["OnStartupSec=90s"]:
        return {"kind": "boot"}
    if t in ("hourly", "ogni ora"):
        return {"kind": "hourly"}
    m = re.fullmatch(r"(?:every|ogni) (\d+)\s*([mhd])", t)
    if m:
        return {"kind": "every", "seconds": int(m.group(1)) * {"m": 60, "h": 3600, "d": 86400}[m.group(2)]}
    hm = re.search(r"(\d{2}):(\d{2}):00", lines[0])
    h, mi = (int(hm.group(1)), int(hm.group(2))) if hm else (9, 0)
    day = re.match(r"OnCalendar=(\w{3}) ", lines[0])
    if day and day.group(1) in WIN_DAYS:
        return {"kind": "weekly", "dow": day.group(1), "h": h, "m": mi}
    return {"kind": "daily", "h": h, "m": mi}


# ───────────────────────────── macOS: launchd ─────────────────────────────
def launch_agents_dir() -> Path:
    return Path(os.getenv("VABS_LAUNCHAGENTS_DIR") or Path.home() / "Library" / "LaunchAgents")


def plist_bytes(label: str, argv: list[str], workdir: str | Path | None = None, spec: dict[str, Any] | None = None,
                at_login: bool = False, keep_alive: bool = False, nice: int = 10, log: str | Path | None = None) -> bytes:
    """Agente launchd. Orari: StartCalendarInterval/StartInterval (un orario saltato col Mac in stop parte al risveglio)."""
    d: dict[str, Any] = {"Label": label, "ProgramArguments": [str(a) for a in argv], "Nice": nice,
                         "ProcessType": "Background", "LowPriorityIO": True,
                         "EnvironmentVariables": {"PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "PATH": agent_path()}}
    if workdir:
        d["WorkingDirectory"] = str(workdir)
    if log:
        d["StandardOutPath"] = d["StandardErrorPath"] = str(log)
    kind = (spec or {}).get("kind")
    if at_login or kind == "boot":
        d["RunAtLoad"] = True
    if kind == "hourly":
        d["StartCalendarInterval"] = {"Minute": 0}
    elif kind == "daily":
        d["StartCalendarInterval"] = {"Hour": spec["h"], "Minute": spec["m"]}    # type: ignore[index]
    elif kind == "weekly":
        d["StartCalendarInterval"] = {"Weekday": MAC_DAYS[spec["dow"]], "Hour": spec["h"], "Minute": spec["m"]}  # type: ignore[index]
    elif kind == "every":
        d["StartInterval"] = int(spec["seconds"])    # type: ignore[index]
    if keep_alive:
        d["KeepAlive"] = {"SuccessfulExit": False}   # riparte se si blocca, non se esce in modo pulito
    return plistlib.dumps(d)


def agent_path(env_path: str | None = None) -> str:
    """PATH per gli agenti: launchd dà solo /usr/bin:/bin:/usr/sbin:/sbin e senza Homebrew mancano ffmpeg, git, rg,
    claude… → il PATH di quando si installa, più le cartelle di Homebrew."""
    parts = [p for p in (env_path if env_path is not None else os.getenv("PATH", "")).split(":") if p]
    for extra in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"):
        if extra not in parts:
            parts.append(extra)
    return ":".join(parts)


def ensure_streams(name: str, data: Path | None = None) -> None:
    """pythonw.exe (lavori, app web e avvio vocale su Windows) non ha stdout/stderr: si scrive in logs/<name>.log."""
    for s in (sys.stdout, sys.stderr):   # su Windows un file o una pipe usano cp1252 e il primo «✓» farebbe crollare tutto
        if s is not None and "utf" not in (getattr(s, "encoding", None) or "utf").lower() and hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    if sys.stdout is not None and sys.stderr is not None:
        return
    if data is None:
        from .config import data_dir
        data = data_dir()
    (data / "logs").mkdir(parents=True, exist_ok=True)
    f = open(data / "logs" / f"{name}.log", "a", encoding="utf-8", errors="replace", buffering=1)  # noqa: SIM115
    if sys.stdout is None:
        sys.stdout = f
    if sys.stderr is None:
        sys.stderr = f


def _gui() -> str:
    return f"gui/{os.getuid()}" if hasattr(os, "getuid") else "gui/501"


def launchd_install(label: str, data: bytes, run: Callable[..., Any] = _run) -> tuple[bool, str]:
    p = launch_agents_dir() / f"{label}.plist"
    p.parent.mkdir(parents=True, exist_ok=True)
    run(["launchctl", "bootout", f"{_gui()}/{label}"], capture_output=True, text=True)   # versione vecchia: via
    p.write_bytes(data)
    r = run(["launchctl", "bootstrap", _gui(), str(p)], capture_output=True, text=True)
    return getattr(r, "returncode", 1) == 0, (getattr(r, "stderr", "") or getattr(r, "stdout", "") or "").strip()


def launchd_remove(label: str, run: Callable[..., Any] = _run) -> bool:
    run(["launchctl", "bootout", f"{_gui()}/{label}"], capture_output=True, text=True)
    p = launch_agents_dir() / f"{label}.plist"
    existed = p.exists()
    p.unlink(missing_ok=True)
    return existed


def launchd_active(label: str, run: Callable[..., Any] = _run) -> bool:
    r = run(["launchctl", "print", f"{_gui()}/{label}"], capture_output=True, text=True)
    return getattr(r, "returncode", 1) == 0


# ───────────────────────────── Windows: Utilità di pianificazione ─────────────────────────────
def _win_time(h: int, m: int) -> str:
    return f"2026-01-01T{h:02d}:{m:02d}:00"


def task_xml(description: str, argv: list[str], workdir: str | Path | None, spec: dict[str, Any]) -> str:
    """XML del task (per l'utente, senza privilegi). StartWhenAvailable = come Persistent=true di systemd."""
    kind = spec["kind"]
    if kind == "boot":
        raise ValueError("all'accesso su Windows: cartella Esecuzione automatica (startup_install), non schtasks")
    if kind == "daily":
        trig = (f"<CalendarTrigger><StartBoundary>{_win_time(spec['h'], spec['m'])}</StartBoundary><RandomDelay>PT1M"
                "</RandomDelay><ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>")
    elif kind == "weekly":
        trig = (f"<CalendarTrigger><StartBoundary>{_win_time(spec['h'], spec['m'])}</StartBoundary><RandomDelay>PT1M"
                f"</RandomDelay><ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek><{WIN_DAYS[spec['dow']]} />"
                "</DaysOfWeek></ScheduleByWeek></CalendarTrigger>")
    else:   # hourly · every N: ripetizione senza fine da mezzanotte
        sec = 3600 if kind == "hourly" else int(spec["seconds"])
        iv = f"PT{sec // 60}M" if sec < 86400 else f"P{sec // 86400}D"
        trig = (f"<TimeTrigger><StartBoundary>{_win_time(0, 0)}</StartBoundary><Repetition><Interval>{iv}</Interval>"
                "<StopAtDurationEnd>false</StopAtDurationEnd></Repetition></TimeTrigger>")
    cmd, args = str(argv[0]), " ".join(win_quote(a) for a in argv[1:])
    wd = f"<WorkingDirectory>{escape(str(workdir))}</WorkingDirectory>" if workdir else ""
    return ('<?xml version="1.0" encoding="UTF-16"?>\n'
            '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">'
            f"<RegistrationInfo><Description>{escape(description)}</Description></RegistrationInfo>"
            f"<Triggers>{trig}</Triggers>"
            "<Principals><Principal id=\"Author\"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege"
            "</RunLevel></Principal></Principals>"
            "<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false"
            "</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true"
            "</StartWhenAvailable><ExecutionTimeLimit>PT30M</ExecutionTimeLimit><Priority>7</Priority><Enabled>true"
            "</Enabled></Settings>"
            f"<Actions Context=\"Author\"><Exec><Command>{escape(cmd)}</Command><Arguments>{escape(args)}</Arguments>{wd}"
            "</Exec></Actions></Task>")


def cmd_quote(a: str | Path) -> str:
    """Per i file .cmd: come win_quote, e % raddoppiato (altrimenti %NOME% nel percorso diventa una variabile)."""
    return win_quote(str(a).replace("%", "%%"))


def win_quote(a: str | Path) -> str:
    s = str(a)
    return '"' + s.replace('"', '\\"') + '"' if (not s or re.search(r'[\s"&|<>^]', s)) else s


def schtasks_install(name: str, xml: str, tmpdir: Path, run: Callable[..., Any] = _run) -> tuple[bool, str]:
    tmpdir.mkdir(parents=True, exist_ok=True)
    f = tmpdir / f"task-{name}.xml"
    f.write_text(xml, encoding="utf-16")
    try:
        r = run(["schtasks", "/Create", "/TN", f"{TASK_FOLDER}\\{name}", "/XML", str(f), "/F"],
                capture_output=True, text=True)
    finally:
        f.unlink(missing_ok=True)
    return getattr(r, "returncode", 1) == 0, (getattr(r, "stderr", "") or getattr(r, "stdout", "") or "").strip()


def schtasks_remove(name: str, run: Callable[..., Any] = _run) -> bool:
    r = run(["schtasks", "/Delete", "/TN", f"{TASK_FOLDER}\\{name}", "/F"], capture_output=True, text=True)
    return getattr(r, "returncode", 1) == 0


def schtasks_next(prefix: str, run: Callable[..., Any] = _run) -> dict[str, str]:
    """nome → prossima esecuzione, per i task VABS\\<prefix><nome>."""
    r = run(["schtasks", "/Query", "/FO", "CSV", "/NH"], capture_output=True, text=True)
    out: dict[str, str] = {}
    for ln in (getattr(r, "stdout", "") or "").splitlines():
        cols = [c.strip('"') for c in ln.split('","')]
        m = re.fullmatch(rf"\\{TASK_FOLDER}\\{re.escape(prefix)}([a-z0-9-]+)", cols[0].strip('"')) if cols else None
        if m and len(cols) > 1:
            out[m.group(1)] = cols[1]
    return out


def startup_dir() -> Path:
    """Cartella «Esecuzione automatica» dell'utente (shell:startup): ciò che c'è dentro parte a ogni accesso."""
    base = os.getenv("VABS_STARTUP_DIR") or os.path.join(os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming"),
                                                         "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
    return Path(base)


def startup_install(name: str, argv: list[str], workdir: str | Path | None = None, minimized: bool = True) -> Path:
    p = startup_dir() / f"vabs-{name}.cmd"
    p.parent.mkdir(parents=True, exist_ok=True)
    cd = f'cd /d {cmd_quote(workdir)}\r\n' if workdir else ""
    p.write_text(f"@echo off\r\nrem V.A.B.S ({name}) - creato da vabs, togli con vabs\r\n{cd}"
                 f'start "V.A.B.S {name}"{" /min" if minimized else ""} {" ".join(cmd_quote(a) for a in argv)}\r\n',
                 encoding="utf-8")
    return p


def startup_remove(name: str) -> bool:
    p = startup_dir() / f"vabs-{name}.cmd"
    existed = p.exists()
    p.unlink(missing_ok=True)
    return existed


# ───────────────────────────── servizio generico (avvio all'accesso o a orario) ─────────────────────────────
def python_for(home: Path, os_name: str | None = None, windowless: bool = False) -> str:
    """Il Python del venv; su Windows pythonw.exe per ciò che gira in background (nessuna finestra nera)."""
    os_name = os_name or current()
    if os_name == "win":
        d = home / ".venv" / "Scripts"
        exe = d / ("pythonw.exe" if windowless else "python.exe")
        return str(exe) if exe.exists() else ("pythonw" if windowless else "python")
    py = home / ".venv" / "bin" / "python"
    return str(py) if py.exists() else "python3"


def install(name: str, argv: list[str], workdir: Path | str | None, data: Path, spec: dict[str, Any] | None = None,
            at_login: bool = False, keep_alive: bool = False, nice: int = 10, os_name: str | None = None,
            run: Callable[..., Any] = _run) -> tuple[bool, str]:
    """Installa un servizio utente su macOS/Windows. (ok, dove/errore)."""
    os_name = os_name or current()
    if os_name == "mac":
        label = LABEL_PREFIX + name
        (data / "logs").mkdir(parents=True, exist_ok=True)   # PRIMA: launchd non crea la cartella del log
        ok, err = launchd_install(label, plist_bytes(label, argv, workdir, spec, at_login, keep_alive, nice,
                                                     log=data / "logs" / f"{name}.log"), run)
        return ok, (str(launch_agents_dir() / f"{label}.plist") if ok else err)
    if os_name == "win":
        if at_login or (spec or {}).get("kind") == "boot":
            return True, str(startup_install(name, argv, workdir))
        return schtasks_install(name, task_xml(f"V.A.B.S {name}", argv, workdir, spec or {"kind": "daily", "h": 9, "m": 0}),
                                data / "tmp", run)
    raise RuntimeError("osservice.install: su Linux si usa systemd")


def remove(name: str, os_name: str | None = None, run: Callable[..., Any] = _run) -> bool:
    os_name = os_name or current()
    if os_name == "mac":
        return launchd_remove(LABEL_PREFIX + name, run)
    if os_name == "win":
        a = startup_remove(name)
        return schtasks_remove(name, run) or a
    return False


def active(name: str, os_name: str | None = None, run: Callable[..., Any] = _run) -> bool:
    os_name = os_name or current()
    if os_name == "mac":
        return launchd_active(LABEL_PREFIX + name, run)
    if os_name == "win":
        if (startup_dir() / f"vabs-{name}.cmd").exists():
            return True
        r = run(["schtasks", "/Query", "/TN", f"{TASK_FOLDER}\\{name}"], capture_output=True, text=True)
        return getattr(r, "returncode", 1) == 0
    return False


def start_now(name: str, argv: list[str], workdir: Path | str | None, os_name: str | None = None,
              run: Callable[..., Any] = _run) -> None:
    """Fa partire subito un servizio appena installato (all'accesso partirà da solo)."""
    os_name = os_name or current()
    if os_name == "mac":
        run(["launchctl", "kickstart", "-k", f"{_gui()}/{LABEL_PREFIX}{name}"], capture_output=True, text=True)
    elif os_name == "win":
        detached(argv, workdir)


def detached(argv: list[str], workdir: Path | str | None = None, env: dict[str, str] | None = None) -> int:
    """Processo staccato da V.A.B.S (sopravvive alla sua chiusura). Restituisce il pid."""
    kw: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                          "cwd": str(workdir) if workdir else None}
    if env:
        kw["env"] = {**os.environ, **env}
    if current() == "win":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000   # DETACHED | NEW_PROCESS_GROUP | NO_WINDOW
    else:
        kw["start_new_session"] = True
    return subprocess.Popen([str(a) for a in argv], **kw).pid


# ───────────────────────────── comandi ritardati (spegnimento, fine del link pubblico) ─────────────────────────────
DELAY_SRC = ("import json,subprocess,sys,time\n"
             "time.sleep(float(sys.argv[1]))\n"
             "for c in json.loads(sys.argv[2]):\n"
             "    subprocess.run(c, check=False)\n")


def _delay_path(data: Path, name: str) -> Path:
    return data / f"delayed-{name}.json"


def delayed(name: str, seconds: float, cmds: list[list[str]], data: Path,
            spawn: Callable[[list[str]], int] | None = None, now: float | None = None) -> float:
    """Esegue cmds tra `seconds` secondi in un processo staccato (al posto di systemd-run --on-active). → scadenza."""
    cancel_delayed(name, data)
    pid = (spawn or detached)([sys.executable, "-I", "-c", DELAY_SRC, str(int(seconds)), json.dumps(cmds)])
    end = (time.time() if now is None else now) + seconds
    data.mkdir(parents=True, exist_ok=True)
    _delay_path(data, name).write_text(json.dumps({"pid": pid, "until": end}))
    return end


def pending_delayed(name: str, data: Path, now: float | None = None) -> float:
    """Scadenza del comando ritardato ancora in attesa, o 0."""
    try:
        st = json.loads(_delay_path(data, name).read_text())
    except (OSError, ValueError):
        return 0.0
    end = float(st.get("until") or 0)
    return end if end > (time.time() if now is None else now) else 0.0


def cancel_delayed(name: str, data: Path, kill: Callable[[int], None] | None = None) -> bool:
    p = _delay_path(data, name)
    try:
        pid = int(json.loads(p.read_text()).get("pid") or 0)
    except (OSError, ValueError):
        return False
    p.unlink(missing_ok=True)
    if pid:
        try:
            if kill:
                kill(pid)
            else:
                from .oscompat import kill_tree
                kill_tree(pid, hard=True)
        except OSError:
            pass
    return True


# ───────────────────────────── piccole cose di sistema ─────────────────────────────
def notify_cmd(title: str, body: str, os_name: str | None = None) -> tuple[list[str], dict[str, str]] | None:
    """Comando per un avviso sul desktop. Titolo e testo passano come argomenti/variabili, MAI dentro uno script."""
    os_name = os_name or current()
    title, body = title[:80], body[:300]
    if os_name == "mac":
        return (["osascript", "-e", "on run argv", "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                 "-e", "end run", title, body], {})
    if os_name == "win":
        ps = ("Add-Type -AssemblyName System.Windows.Forms; $n = New-Object System.Windows.Forms.NotifyIcon; "
              "$n.Icon = [System.Drawing.SystemIcons]::Information; $n.Visible = $true; "
              "$n.ShowBalloonTip(8000, $env:VABS_N_TITLE, $env:VABS_N_BODY, 'Info'); Start-Sleep -Seconds 9; $n.Dispose()")
        return (["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", ps],
                {"VABS_N_TITLE": title, "VABS_N_BODY": body or " "})
    if shutil.which("notify-send"):
        return (["notify-send", "-a", "V.A.B.S", title, body], {})
    return None


def notify(title: str, body: str, run: Callable[..., Any] | None = None) -> bool:
    run = run or subprocess.run   # letto ora: le prove sostituiscono subprocess.run
    c = notify_cmd(title, body)
    if not c:
        return False
    argv, extra = c
    try:
        if extra:
            run(argv, timeout=15, check=False, env={**os.environ, **extra})
        else:
            run(argv, timeout=15, check=False)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def terminal_argv(script: Path, os_name: str | None = None) -> list[str] | None:
    """Apre `script` (.command su Mac, .cmd su Windows) in una finestra di terminale nuova."""
    os_name = os_name or current()
    if os_name == "mac":
        return ["open", "-a", "Terminal", str(script)]
    if os_name == "win":
        return ["cmd", "/c", "start", "V.A.B.S", "cmd", "/k", str(script)]
    return None


def launcher_script(home: Path, workdir: Path, os_name: str | None = None) -> str:
    """Contenuto del lanciatore: entra nella cartella e apre V.A.B.S (TUI)."""
    if (os_name or current()) == "win":
        return (f"@echo off\r\nrem vabs-launcher v1\r\ncd /d {cmd_quote(workdir)}\r\n"
                f"call {cmd_quote(home / 'vabs.cmd')} --tui\r\n")
    return (f"#!/bin/bash\n# vabs-launcher v1\ncd {_sh(workdir)} || exit 1\nexec {_sh(home / 'vabs.sh')} --tui\n")


def _sh(p: str | Path) -> str:
    return "'" + str(p).replace("'", "'\\''") + "'"


def write_launcher(home: Path, workdir: Path, data: Path, name: str = "launcher", os_name: str | None = None) -> Path:
    os_name = os_name or current()
    p = data / (f"{name}.cmd" if os_name == "win" else f"{name}.command")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(launcher_script(home, workdir, os_name), encoding="utf-8")
    if os_name != "win":
        p.chmod(0o755)
    return p


def desktop_dir() -> Path:
    env = os.getenv("VABS_DESKTOP_DIR")
    if env:
        return Path(env)
    if current() == "win" and os.getenv("USERPROFILE"):
        return Path(os.environ["USERPROFILE"]) / "Desktop"   # OneDrive può spostarla: allora VABS_DESKTOP_DIR
    return Path.home() / "Desktop"


def recorder_cmd(rate: int, os_name: str | None = None, run: Callable[..., Any] = _run) -> list[str] | None:
    """Microfono → PCM s16le mono su stdout, con ffmpeg (gratuito: brew install ffmpeg · winget install ffmpeg)."""
    os_name = os_name or current()
    ff = shutil.which("ffmpeg")
    if not ff or os_name == "linux":
        return None
    tail = ["-ac", "1", "-ar", str(rate), "-f", "s16le", "-"]
    if os_name == "mac":
        return [ff, "-loglevel", "quiet", "-f", "avfoundation", "-i", ":default", *tail]
    dev = os.getenv("VABS_MIC_DEVICE", "").strip() or win_mic(ff, run)
    return [ff, "-loglevel", "quiet", "-f", "dshow", "-i", f"audio={dev}", *tail] if dev else None


def win_mic(ff: str, run: Callable[..., Any] = _run) -> str:
    """Il primo microfono che ffmpeg vede su Windows (DirectShow)."""
    try:
        r = run([ff, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)   # ffmpeg scrive in UTF-8,
    except (OSError, subprocess.SubprocessError):                                                 # non nella codepage
        return ""
    for ln in (getattr(r, "stderr", "") or "").splitlines():
        m = re.search(r'"([^"]+)"\s*\(audio\)', ln)
        if m:
            return m.group(1)
    return ""


def tailscale_exe(os_name: str | None = None) -> str | None:
    """La CLI di Tailscale: nel PATH o dove la mettono le app di macOS/Windows."""
    exe = shutil.which("tailscale")
    if exe:
        return exe
    for p in TS_PATHS.get(os_name or current(), []):
        if os.path.exists(p):
            return p
    return None


def poweroff_cmds(os_name: str | None = None) -> list[list[str]]:
    if (os_name or current()) == "mac":
        return [["osascript", "-e", 'tell application "System Events" to shut down']]
    return [["shutdown", "/s", "/t", "0"]]
