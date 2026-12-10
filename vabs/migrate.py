"""
migrate.py — il progetto si chiamava JARVIS, ora V.A.B.S: sposta l'installazione esistente sul nome nuovo.

  ./vabs.sh --migra

Cosa fa (solo file dell'utente, niente sudo, rilanciabile senza danni):
- ferma e rimuove i servizi systemd utente jarvis-* (web, avvio vocale, lavori programmati) e i file di autostart jarvis*;
- i dati ~/.local/share/jarvis passano in ~/.local/share/vabs (lo fa config.data_dir(); resta un collegamento col nome vecchio);
- la frase di avvio vecchia di default («jarvis avvia») diventa «agente svegliati»;
- ricrea col nome nuovo SOLO ciò che era acceso: porta web (stessa porta e cartella), avvio vocale, lavori con un timer attivo,
  collegamento sul desktop.
Tailscale serve non cambia (punta alla porta, non al nome).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any, Callable

OLD_PHRASE = "jarvis avvia"


def _cfg() -> Path:
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")


def old_state(run: Callable[..., Any] = subprocess.run) -> dict[str, Any]:
    ud, ad = _cfg() / "systemd" / "user", _cfg() / "autostart"
    web = ud / "jarvis-web.service"
    txt = web.read_text(encoding="utf-8") if web.is_file() else ""
    port = re.search(r"--web-port (\d+)", txt)
    wdir = re.search(r"--dir (\S+)", txt)
    sock = ud / "jarvis-web.socket"
    enabled = sock.is_file() and run(["systemctl", "--user", "is-enabled", "jarvis-web.socket"],
                                     capture_output=True, text=True).stdout.strip() == "enabled"
    from vabs import autostart
    return {
        "units": sorted(p for p in ud.glob("jarvis-*") if p.suffix in (".service", ".socket", ".timer")) if ud.is_dir() else [],
        "web": enabled, "port": int(port.group(1)) if port else None, "web_dir": Path(wdir.group(1)) if wdir else None,
        "wake": (ud / "jarvis-wake.service").is_file() and (ad / "jarvis-wake.desktop").is_file(),
        "autostart": (ad / "jarvis.desktop").is_file(),
        "autostart_files": [p for p in (ad / "jarvis.desktop", ad / "jarvis-wake.desktop") if p.is_file()],
        "desktop": autostart.desktop_dir() / "jarvis.desktop",
    }


def migrate(home: Path, data: Path, workdir: Path, run: Callable[..., Any] = subprocess.run,
            out: Callable[[str], None] = print) -> int:
    from vabs import autostart, scheduler, wakeword, webui
    st = old_state(run)
    problems = 0
    # 1. via il vecchio
    for u in st["units"]:
        run(["systemctl", "--user", "disable", "--now", u.name], capture_output=True, text=True)
        u.unlink(missing_ok=True)
        out(f"✓ rimosso servizio vecchio {u.name}")
    if st["units"]:
        run(["systemctl", "--user", "daemon-reload"], capture_output=True, text=True)
    for f in st["autostart_files"]:
        f.unlink(missing_ok=True)
        out(f"✓ rimosso autostart vecchio {f.name}")
    had_desktop = st["desktop"].is_file()
    if had_desktop:
        st["desktop"].unlink()
    # 2. dati e frase
    out(f"✓ dati in {data}" + ("  (collegamento dal nome vecchio)" if (data.parent / "jarvis").is_symlink() else ""))
    conf = wakeword.load_conf(data)
    if conf.get("phrase", "").strip().lower() == OLD_PHRASE:
        conf["phrase"] = wakeword.DEFAULT_PHRASE
        wakeword.save_conf(data, conf)
        out(f"✓ frase di avvio: «{wakeword.DEFAULT_PHRASE}»")
    # 3. di nuovo col nome nuovo, solo ciò che era acceso
    if st["web"]:
        r = webui.install_units(home, st["web_dir"] or workdir, st["port"] or webui.DEFAULT_PORT, run)
        ok = r.returncode == 0
        problems += not ok
        out("✓ porta web vabs-web.socket attiva (tailscale serve invariato)" if ok else f"✗ vabs-web.socket: {(r.stderr or r.stdout).strip()[:200]}")
    if st["wake"]:
        problems += wakeword.cli(["on"], home, data, st["web_dir"] or workdir, run=run, out=out) != 0
    store = scheduler.JobStore(data)
    old_jobs = {u.name[len("jarvis-job-"):-len(".timer")] for u in st["units"] if u.name.startswith("jarvis-job-") and u.suffix == ".timer"}
    for job in store.all():
        if job.enabled and job.name in old_jobs:   # solo i lavori che avevano davvero un timer: niente si accende da solo
            for m in scheduler.install(job):
                out(f"  lavoro {job.name}: {m}")
    if st["autostart"]:
        out("\n".join(autostart.enable(home, workdir, data)))
    if had_desktop:
        out("\n".join(autostart.shortcut(home, st["web_dir"] or workdir, data)))
    if not (st["units"] or st["autostart_files"] or had_desktop):
        out("niente da migrare: l'installazione usa già il nome V.A.B.S")
    out("Chiavetta: rifai la cartella con  ./vabs.sh --web-setup /media/…/CHIAVETTA  e  python portable/build_usb.py …"
        " (quella vecchia «jarvis-usb» continua a funzionare)")
    return 1 if problems else 0
