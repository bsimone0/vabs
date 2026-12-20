"""
vabs/autostart.py — Apre V.A.B.S in un terminale ad ogni accesso al desktop:  ./vabs.sh --autostart on|off|status [CARTELLA]

Scrive ~/.config/autostart/vabs.desktop (standard freedesktop: Xfce, GNOME, KDE, MATE, Cinnamon lo leggono) e un piccolo
lanciatore in ~/.local/share/vabs/autostart.sh che entra nella cartella di lavoro e avvia ./vabs.sh --tui.
su macOS agente launchd che apre Terminale; su Windows un .cmd nella cartella Esecuzione automatica.
NON è un "lavoro programmato" (quelli girano in background, senza terminale, e servono ad altro).

Robustezza: il lanciatore porta un marcatore di versione (LAUNCHER_MARK). Uno generato da una versione vecchia
(es. senza --tui, che apriva l'interfaccia classica) viene rigenerato da repair, chiamata da `--autostart status`
e a ogni avvio di V.A.B.S. Se Textual manca, il lanciatore lo dice in modo visibile e aspetta Invio prima del fallback.
"""
from __future__ import annotations

import os
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path

# (comando, argomento che precede il programma da eseguire)
TERMINALS = [("x-terminal-emulator", "-e"), ("xfce4-terminal", "-e"), ("gnome-terminal", "--"), ("mate-terminal", "-e"),
             ("konsole", "-e"), ("lxterminal", "-e"), ("xterm", "-e")]

LAUNCHER_MARK = "# vabs-autostart v2"   # cambiare la versione se cambia il contenuto: i lanciatori vecchi vengono rigenerati


def desktop_file() -> Path:
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "vabs.desktop"


def find_terminal() -> tuple[str, str] | None:
    for name, opt in TERMINALS:
        if shutil.which(name):
            return name, opt
    return None


def _exec_quote(p: str) -> str:
    """Quoting della chiave Exec= dei file .desktop (le virgolette doppie proteggono gli spazi)."""
    return '"' + p.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$") + '"' if any(c in p for c in ' \t"\'\\') else p


def launcher_text(home: Path, workdir: Path) -> str:
    """Script bash: forza la TUI (flag + VABS_UI) e, se Textual manca, lo dice in modo visibile prima del fallback."""
    py = shlex.quote(str(home / ".venv" / "bin" / "python"))
    pip = shlex.quote(str(home / ".venv" / "bin" / "pip"))
    req = shlex.quote(str(home / "requirements.txt"))
    wd = shlex.quote(str(workdir))
    return "\n".join([
        "#!/usr/bin/env bash",
        LAUNCHER_MARK,
        "# Generato da ./vabs.sh --autostart on — apre V.A.B.S (TUI a pannelli) nella cartella di lavoro scelta.",
        f"cd {wd} || {{ echo \"cartella di lavoro inesistente: \"{wd}; read -r -p 'Invio per chiudere… '; exit 1; }}",
        "export VABS_UI=tui VABS_AUTOSTART=1",
        f"if ! {py} -c 'import textual' >/dev/null 2>&1; then",
        "  echo",
        "  echo '!! Textual non è installato nel venv di V.A.B.S: parte l'\"'\"'interfaccia CLASSICA (senza pannelli).'",
        f"  echo \"   Rimedio: \"{pip}\" install -r \"{req}",
        "  read -r -p 'Invio per continuare… '",
        "fi",
        f"{shlex.quote(str(home / 'vabs.sh'))} --tui",
        "echo; read -r -p 'V.A.B.S terminato. Premi Invio per chiudere questa finestra… '",
        ""])


def is_stale(launcher: Path) -> bool:
    try:
        return LAUNCHER_MARK not in launcher.read_text(encoding="utf-8")
    except OSError:
        return True


def _workdir_of(launcher: Path) -> Path | None:
    try:
        for ln in launcher.read_text(encoding="utf-8").splitlines():
            if ln.startswith("cd "):
                parts = shlex.split(ln[3:].split("||")[0])
                return Path(parts[0]) if parts else None
    except (OSError, ValueError):
        pass
    return None


def _write_launcher(launcher: Path, home: Path, workdir: Path) -> None:
    launcher.parent.mkdir(parents=True, exist_ok=True)
    launcher.write_text(launcher_text(home, workdir), encoding="utf-8")
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR)


def repair(home: Path, data: Path) -> str | None:
    """Autostart attivo ma lanciatore mancante/obsoleto (es. senza --tui) → lo rigenera. None = niente da fare."""
    launcher = data / "autostart.sh"
    if not desktop_file().is_file() or not is_stale(launcher):
        return None
    wd = _workdir_of(launcher) or home
    _write_launcher(launcher, home, wd)
    return f"lanciatore autostart obsoleto rigenerato (ora apre la TUI): {launcher}"


def _other() -> str:
    from . import osservice
    return "" if osservice.current() == "linux" else osservice.current()


def _other_enable(home: Path, workdir: Path, data: Path, os_name: str) -> list[str]:
    """Mac = agente launchd all'accesso che apre Terminale; Windows = cartella Esecuzione automatica."""
    from . import osservice
    script = osservice.write_launcher(home, workdir, data, "autostart", os_name)
    argv = osservice.terminal_argv(script, os_name) or []
    ok, where = osservice.install("autostart", argv, workdir, data, at_login=True, os_name=os_name)
    if not ok:
        return [f"✗ autostart non attivato: {where[:300]}"]
    return [f"✓ autostart attivo: ad ogni accesso si apre V.A.B.S (TUI) in {workdir}", f"  file: {where}",
            "  per toglierlo: --autostart off"]


def enable(home: Path, workdir: Path, data: Path, delay: int = 5) -> list[str]:
    if os_name := _other():
        return _other_enable(home, workdir, data, os_name)
    term = find_terminal()
    if term is None:
        return ["✗ nessun terminale trovato (provati: " + ", ".join(t for t, _ in TERMINALS) + "). Installane uno o dimmi quale usi."]
    launcher = data / "autostart.sh"
    _write_launcher(launcher, home, workdir)
    df = desktop_file()
    df.parent.mkdir(parents=True, exist_ok=True)
    df.write_text(
        "[Desktop Entry]\nType=Application\nName=V.A.B.S\nComment=Assistente di coding da terminale\n"
        f"Exec={term[0]} {term[1]} {_exec_quote(str(launcher))}\n"
        "Terminal=false\nHidden=false\nX-GNOME-Autostart-enabled=true\n"
        f"X-GNOME-Autostart-Delay={delay}\n", encoding="utf-8")
    return [f"✓ autostart attivo: ad ogni accesso al desktop si apre {term[0]} con V.A.B.S (TUI) in {workdir}",
            f"  file: {df}", f"  prova subito (senza riavviare): {term[0]} {term[1]} {launcher}",
            "  per toglierlo: ./vabs.sh --autostart off"]


def disable(data: Path) -> list[str]:
    if _other():
        from . import osservice
        gone = osservice.remove("autostart")
        for ext in ("command", "cmd"):
            (data / f"autostart.{ext}").unlink(missing_ok=True)
        return ["✓ autostart disattivato"] if gone else ["autostart non era attivo"]
    df, out = desktop_file(), []
    for p in (df, data / "autostart.sh"):
        if p.exists():
            p.unlink()
            out.append(f"rimosso {p}")
    return ["✓ autostart disattivato"] + out if out else ["autostart non era attivo"]


def status(data: Path, home: Path | None = None) -> list[str]:
    if _other():
        from . import osservice
        return ["autostart: ACCESO" if osservice.active("autostart") else "autostart: spento  (--autostart on)"]
    df = desktop_file()
    if not df.is_file():
        return ["autostart: spento  (./vabs.sh --autostart on)"]
    fixed = repair(home, data) if home else None
    exec_line = next((ln for ln in df.read_text(encoding="utf-8").splitlines() if ln.startswith("Exec=")), "Exec=?")
    out = ["autostart: ACCESO", f"  {exec_line}", f"  file: {df}"]
    launcher = data / "autostart.sh"
    if fixed:
        out.append("  " + fixed)
    elif is_stale(launcher):
        out.append("  ATTENZIONE: lanciatore mancante o obsoleto (apre l'interfaccia classica) → ./vabs.sh --autostart on")
    return out


def cli(action: list[str], home: Path, default_dir: Path, data: Path) -> int:
    act = (action[0] if action else "status").lower()
    if act in ("on", "attiva", "enable"):
        wd = Path(action[1]).expanduser().resolve() if len(action) > 1 else default_dir.resolve()
        if not wd.is_dir():
            print(f"✗ cartella inesistente: {wd}")
            return 2
        lines = enable(home, wd, data)
    elif act in ("off", "disattiva", "disable"):
        lines = disable(data)
    elif act == "status":
        lines = status(data, home)
    else:
        print("uso: ./vabs.sh --autostart on [CARTELLA] | off | status")
        return 2
    print("\n".join(lines))
    return 1 if lines and lines[0].startswith("✗") else 0


# ───────────── collegamento sul desktop e avvio a comando (usato anche dall'avvio vocale) ─────────────
def desktop_dir() -> Path:
    if _other():
        from . import osservice
        return osservice.desktop_dir()
    env = os.getenv("VABS_DESKTOP_DIR")
    if env:
        return Path(env)
    try:
        r = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip() and Path(r.stdout.strip()) != Path.home():
            return Path(r.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        pass
    return Path.home() / "Desktop"


def _launcher(home: Path, workdir: Path, data: Path) -> Path:
    launcher = data / "launcher.sh"
    if is_stale(launcher) or _workdir_of(launcher) != workdir:
        _write_launcher(launcher, home, workdir)
    return launcher


def shortcut(home: Path, workdir: Path, data: Path) -> list[str]:
    if os_name := _other():   # doppio clic su V.A.B.S.command (Mac) / V.A.B.S.cmd (Windows)
        from . import osservice
        d = desktop_dir()
        d.mkdir(parents=True, exist_ok=True)
        p = d / ("V.A.B.S.cmd" if os_name == "win" else "V.A.B.S.command")
        p.write_text(osservice.launcher_script(home, workdir, os_name), encoding="utf-8")
        if os_name != "win":
            p.chmod(0o755)
        return [f"✓ collegamento sul desktop: {p}", f"  apre V.A.B.S (TUI) in {workdir}"]
    term = find_terminal()
    if term is None:
        return ["✗ nessun terminale trovato (provati: " + ", ".join(t for t, _ in TERMINALS) + ")."]
    launcher = _launcher(home, workdir, data)
    d = desktop_dir()
    d.mkdir(parents=True, exist_ok=True)
    df = d / "vabs.desktop"
    df.write_text(
        "[Desktop Entry]\nType=Application\nName=V.A.B.S\nComment=Apri V.A.B.S (agente di coding)\n"
        f"Exec={term[0]} {term[1]} {_exec_quote(str(launcher))}\nIcon=utilities-terminal\nTerminal=false\n"
        "Categories=Development;\n", encoding="utf-8")
    df.chmod(0o755)
    try:   # XFCE/GNOME: segna il collegamento come fidato (niente avviso «lanciatore non attendibile»)
        import hashlib
        digest = hashlib.sha256(df.read_bytes()).hexdigest()
        subprocess.run(["gio", "set", "-t", "string", str(df), "metadata::xfce-exe-checksum", digest], capture_output=True, timeout=5)
        subprocess.run(["gio", "set", str(df), "metadata::trusted", "true"], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return [f"✓ collegamento sul desktop: {df}", f"  apre V.A.B.S (TUI) in {workdir}"]


def _app_cmd(home: Path, workdir: Path, os_name: str) -> list[str]:
    """Comando che apre l'APP: Linux/Mac con vabs.sh (venv), Windows con pythonw.exe del venv in uso (nessuna finestra nera)."""
    if os_name == "win":
        py = Path(sys.executable)
        py = py.with_name("pythonw.exe") if py.with_name("pythonw.exe").exists() else py
        return [str(py), str(home / "main.py"), "--app", "--dir", str(workdir)]
    return [str(home / "vabs.sh"), "--app", "--dir", str(workdir)]


def launch(home: Path, workdir: Path, data: Path) -> bool:
    """Apre V.A.B.S staccato dal processo chiamante: con uno schermo l'APP (finestra; se è già aperta la porta in primo piano e, in PARLA,
    la mette in ascolto: VABS_WAKE=1); altrimenti (VABS_UI=tui, niente schermo) un terminale. False se manca anche quello."""
    from . import desktop, osservice
    os_name = _other()
    if desktop.wanted([]):   # l'app al posto del terminale, su ogni sistema
        env_extra = {"VABS_WAKE": "1"}
        if os_name:
            osservice.detached(_app_cmd(home, workdir, os_name), workdir, env=env_extra)
            return True
        cmd = _app_cmd(home, workdir, "linux")
    elif os_name:   # Terminale su Mac, finestra cmd su Windows
        argv = osservice.terminal_argv(osservice.write_launcher(home, workdir, data, "launcher", os_name), os_name)
        if not argv:
            return False
        osservice.detached(argv)
        return True
    else:
        term = find_terminal()
        if term is None:
            return False
        cmd = [term[0], term[1], str(_launcher(home, workdir, data))]
        env_extra = {}
    if os.environ.get("INVOCATION_ID") and (sd := shutil.which("systemd-run")):
        # lanciato dal servizio vabs-wake (Nice=15, CPUQuota=15%) il terminale ereditava i limiti e la
        # scrittura andava a scatti: unità transitoria separata, priorità normale, senza tetto di CPU.
        env = [f"--setenv={k}={v}" for k, v in {**{k: os.environ[k] for k in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY") if os.environ.get(k)}, **env_extra}.items()]
        cmd = [sd, "--user", "--collect", "--quiet", "-p", "Nice=0", *env, *cmd]
    subprocess.Popen(cmd, start_new_session=True, env={**os.environ, **env_extra},
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True
