"""
vabs/usbwatch.py — Autoavvio della chiavetta sul PC principale:   ./vabs.sh --usb-watch on [CARTELLA] | off | status

Un ascoltatore leggero (avviato con la sessione grafica, ~/.config/autostart/vabs-usb.desktop) segue udisks2 su D-Bus
(`gdbus monitor`, niente librerie nuove, niente sudo). Chiavetta inserita → la monta (come il clic in Thunar) e guarda
vabs-usb/casa.json con portable/start.home_install: se è la chiavetta V.A.B.S di QUESTO PC → notifica «Apri / Ignora»;
Apri = terminale con la TUI (autostart.launch). Chiavette qualsiasi: nessun avviso, smontate se le aveva montate lui.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

from . import autostart

ADDED_RE = re.compile(r"InterfacesAdded \(objectpath '/org/freedesktop/UDisks2/block_devices/([^']+)'")
REMOVED_RE = re.compile(r"InterfacesRemoved \(objectpath '/org/freedesktop/UDisks2/block_devices/([^']+)'")
MOUNTED_RE = re.compile(r"Mounted \S+ at (.+?)\.?\s*$", re.M)
VIRTUAL = ("loop", "zram", "dm-", "md", "sr", "ram", "nbd")   # dischi virtuali (es. l'immagine della VM di vm.sh): mai toccati
MONITOR = ["gdbus", "monitor", "--system", "--dest", "org.freedesktop.UDisks2"]


def parse_added(line: str) -> str | None:
    """Nuovo dispositivo CON filesystem (le partizioni; il disco intero senza filesystem no) → /dev/<nome>."""
    m = ADDED_RE.search(line)
    if not m or "org.freedesktop.UDisks2.Filesystem" not in line or m.group(1).startswith(VIRTUAL):
        return None
    return f"/dev/{m.group(1)}"


def parse_removed(line: str) -> str | None:
    m = REMOVED_RE.search(line)
    return f"/dev/{m.group(1)}" if m else None


def notify_ask(title: str, body: str, timeout: int = 60) -> bool:
    """Notifica con i tasti Apri / Ignora (libnotify ≥ 0.8): True solo se l'utente preme Apri. Scaduta = Ignora."""
    try:
        r = subprocess.run(["notify-send", "-a", "V.A.B.S", "-i", "drive-removable-media", "-t", str(timeout * 1000),
                            "-A", "apri=Apri", "-A", "ignora=Ignora", title, body],
                           capture_output=True, text=True, timeout=timeout + 15)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.stdout.strip() == "apri"


def _home_install(usb: Path) -> Path | None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "portable"))
    from start import home_install
    return home_install(usb)


class Watcher:
    def __init__(self, home: Path, data: Path, workdir: Path, run: Callable = subprocess.run,
                 launch: Callable = autostart.launch, ask: Callable = notify_ask, find_home: Callable = _home_install):
        self.home, self.data, self.workdir = home, data, workdir
        self.run, self.launch, self.ask, self.find_home = run, launch, ask, find_home
        self.seen: set[str] = set()
        self.spawn: Callable[[Callable[[], object]], None] = lambda f: f()   # in watch(): un thread per inserimento

    def log(self, msg: str) -> None:
        try:
            p = self.home / "logs" / "usbwatch.log"
            p.parent.mkdir(exist_ok=True)
            with p.open("a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
        except OSError:
            pass

    def _cmd(self, cmd: list[str]):
        return self.run(cmd, capture_output=True, text=True, timeout=30)

    def mountpoint(self, dev: str) -> str:
        r = self._cmd(["findmnt", "-n", "-o", "TARGET", "--source", dev])
        return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ""

    def sync_vault(self, usb: Path) -> None:
        """memoria lunga PC ⇄ chiavetta a ogni inserimento (anche se poi l'utente sceglie «Ignora»)."""
        from . import notes
        v = notes.vault_dir()
        if v is None:
            return
        try:
            to_usb, to_pc = notes.sync_dirs(v, usb / "vault")
            self.log(f"vault: {to_usb} note → chiavetta, {to_pc} → PC")
        except OSError as e:
            self.log(f"vault: non sincronizzato ({type(e).__name__})")

    def handle(self, dev: str) -> str:
        """'nostra' | 'estranea' | 'errore'."""
        try:
            mnt, ours_mount = self.mountpoint(dev), False
            if not mnt:
                r = self._cmd(["udisksctl", "mount", "-b", dev, "--no-user-interaction"])
                m = MOUNTED_RE.search(r.stdout or "")
                if r.returncode != 0 or not m:
                    self.log(f"{dev}: non montabile ({(r.stderr or '').strip()[:120]})")
                    return "errore"
                mnt, ours_mount = m.group(1), True
            home = self.find_home(Path(mnt) / "vabs-usb")
            if home is None:
                if ours_mount:
                    self._cmd(["udisksctl", "unmount", "-b", dev, "--no-user-interaction"])
                self.log(f"{dev}: estranea" + (" (smontata)" if ours_mount else ""))
                return "estranea"
            self.log(f"{dev}: chiavetta V.A.B.S in {mnt}")
            self.sync_vault(Path(mnt) / "vabs-usb")
            if self.ask("Chiavetta V.A.B.S inserita", f"Apro V.A.B.S in {self.workdir}?"):
                ok = self.launch(home, self.workdir, self.data)
                self.log("aperto" if ok else "nessun terminale trovato")
            else:
                self.log("ignorata")
            return "nostra"
        except (OSError, subprocess.SubprocessError) as e:
            self.log(f"{dev}: errore {type(e).__name__}: {e}")
            return "errore"

    def on_line(self, line: str) -> None:
        if dev := parse_removed(line):
            self.seen.discard(dev)
        elif (dev := parse_added(line)) and dev not in self.seen:
            self.seen.add(dev)
            self.spawn(lambda: self.handle(dev))

    def watch(self) -> None:
        self.spawn = lambda f: threading.Thread(target=f, daemon=True).start()
        self.log("ascolto avviato")
        while True:
            try:
                with subprocess.Popen(MONITOR, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as p:
                    for line in p.stdout:   # type: ignore[union-attr]
                        self.on_line(line)
            except OSError as e:
                self.log(f"gdbus non avviabile: {e}")
            time.sleep(5)   # gdbus morto (D-Bus riavviato…): riparte senza girare a vuoto


# ───────────── comando ─────────────
def desktop_file() -> Path:
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "vabs-usb.desktop"


def desktop_text(home: Path) -> str:
    q = autostart._exec_quote
    return ("[Desktop Entry]\nType=Application\nName=V.A.B.S chiavetta\nComment=Propone V.A.B.S quando inserisci la sua chiavetta\n"
            f"Exec={q(str(home / '.venv' / 'bin' / 'python'))} {q(str(home / 'main.py'))} --usb-watch run\n"
            "Icon=drive-removable-media\nTerminal=false\nNoDisplay=true\nX-GNOME-Autostart-enabled=true\n")


def _pid(data: Path) -> int | None:
    try:
        pid = int((data / "usbwatch.pid").read_text().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def another_running(data: Path) -> bool:
    return _pid(data) is not None


def _state(data: Path) -> dict:
    try:
        return json.loads((data / "usbwatch.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def cli(action: list[str], home: Path, data: Path, workdir: Path) -> int:
    cmd = action[0] if action else "status"
    if cmd == "on":
        wd = Path(action[1]).expanduser().resolve() if len(action) > 1 else workdir
        data.mkdir(parents=True, exist_ok=True)
        (data / "usbwatch.json").write_text(json.dumps({"workdir": str(wd)}), encoding="utf-8")
        df = desktop_file()
        df.parent.mkdir(parents=True, exist_ok=True)
        df.write_text(desktop_text(home), encoding="utf-8")
        if not another_running(data):
            subprocess.Popen([str(home / ".venv" / "bin" / "python"), str(home / "main.py"), "--usb-watch", "run"],
                             start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        print(f"✓ autoavvio chiavetta acceso: inserendo la chiavetta V.A.B.S compare «Apri / Ignora» (TUI in {wd})")
        return 0
    if cmd == "off":
        desktop_file().unlink(missing_ok=True)
        if pid := _pid(data):
            os.kill(pid, signal.SIGTERM)
        (data / "usbwatch.pid").unlink(missing_ok=True)
        print("✓ autoavvio chiavetta spento")
        return 0
    if cmd == "status":
        on, run = desktop_file().is_file(), another_running(data)
        print(f"autoavvio chiavetta: {'acceso' if on else 'spento'} all'accesso · ascoltatore {'in funzione' if run else 'fermo'}")
        return 0
    if cmd == "run":
        if another_running(data):
            return 0
        data.mkdir(parents=True, exist_ok=True)
        (data / "usbwatch.pid").write_text(str(os.getpid()))
        wd = Path(_state(data).get("workdir") or workdir)
        Watcher(home, data, wd).watch()
        return 0
    print("uso: --usb-watch on [CARTELLA] | off | status")
    return 2
