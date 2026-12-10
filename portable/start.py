#!/usr/bin/env python3
"""
start.py — Avvia V.A.B.S da chiavetta su un computer qualsiasi (Linux; Windows, macOS e Android/Termux in via sperimentale).
SOLO libreria standard: gira con il Python del computer ospite (3.10 o più recente).

  python3 start.py [--dir CARTELLA] [--keep] [--online] [--classic] [--no-vault]

Cosa fa (installazione TEMPORANEA, niente resta sul computer ospite):
  1. copia V.A.B.S (cartella app/ della chiavetta) in una cartella temporanea del sistema;
  2. crea lì un ambiente Python (venv) e installa i pacchetti dalla cartella wheels/ della chiavetta (offline);
     se mancano quelli per questo computer li scarica da internet;
  3. se la chiavetta ha claude/ (Linux x64, Windows x64, macOS Apple Silicon/Intel) lo copia lì e lo usa come cervello: token dal vault (solo in RAM),
     configurazione di Claude Code in una cartella temporanea (niente tocca il ~/.claude del computer ospite);
  4. avvia V.A.B.S (TUI a pannelli) nella cartella di lavoro scelta, chiedendo la password di chiavi.vault;
  5. all'uscita cancella tutto (app, venv, cronologia), salvo --keep (riavvii successivi più veloci).
Sul PC PRINCIPALE (impronta salvata da build_usb in casa.json) niente di tutto questo: avvia il V.A.B.S già installato,
con le sue chiavi, la sua memoria e i suoi dati (--temp per forzare comunque l'installazione temporanea).
La FAT della chiavetta non supporta venv né permessi di esecuzione: per questo si lavora nella cartella temporanea.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MIN_PY = (3, 10)


def tmp_base() -> Path:
    user = "".join(c for c in getpass.getuser() if c.isalnum()) or "utente"
    return Path(tempfile.gettempdir()) / f"vabs-usb-{user}"


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def copy_app(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env", "logs"))


def make_venv(venv: Path, wheels: Path, run=None) -> list[str] | None:
    """Crea il venv. Debian/Ubuntu di serie non hanno python3-venv (ensurepip manca): allora venv --without-pip
    e si usa il pip portato sulla chiavetta (wheels/pip-*.whl, eseguibile così com'è). Ritorna il comando pip
    da usare (None = «python -m pip» del venv)."""
    run = run or subprocess.run
    if run([sys.executable, "-m", "venv", str(venv)]).returncode == 0:
        return None
    shutil.rmtree(venv, ignore_errors=True)
    whl = sorted(wheels.glob("pip-*.whl")) if wheels.is_dir() else []
    if not whl:
        raise RuntimeError("questo Python non sa creare ambienti (manca python3-venv) e sulla chiavetta non c'è pip: "
                           "ricostruisci la chiavetta oppure installa python3-venv")
    print("  (python3-venv assente: uso il pip della chiavetta)")
    if run([sys.executable, "-m", "venv", "--without-pip", str(venv)]).returncode != 0:
        raise RuntimeError("creazione dell'ambiente Python non riuscita")
    return [str(venv_python(venv)), str(whl[-1] / "pip")]


def pip_install_cmds(py: Path, req: Path, wheels: Path, online: bool, pip: list[str] | None = None,
                     lock: Path | None = None) -> list[list[str]]:
    """Prima offline dalla chiavetta; poi (se serve e se permesso) da internet. Con requirements.lock: prima le versioni
    fissate con hash verificati (--require-hashes), poi gli intervalli di requirements.txt (senza hash) come ripiego."""
    pip_base = (pip or [str(py), "-m", "pip"]) + ["install", "-q", "--disable-pip-version-check"]
    sources = ([["--require-hashes", "--no-deps", "-r", str(lock)]] if lock and lock.is_file() else []) + [["-r", str(req)]]
    cmds = []
    if wheels.is_dir() and any(wheels.iterdir()):
        cmds += [pip_base + s + ["--no-index", "--find-links", str(wheels)] for s in sources]
    if online or not cmds:
        cmds += [pip_base + s + (["--find-links", str(wheels)] if wheels.is_dir() else []) for s in sources]
    return cmds


def claude_plat() -> tuple[str, str] | None:
    """Cartella e nome del programma claude per questo computer (solo quelli messi da build_usb.py)."""
    mach = platform.machine().lower()
    if sys.platform == "darwin":   # Python Intel sotto Rosetta dice x86_64: va bene anche il claude Intel
        return ("darwin-arm64", "claude") if mach == "arm64" else ("darwin-x64", "claude") if mach == "x86_64" else None
    if mach not in ("x86_64", "amd64"):
        return None
    if os.name == "nt":
        return "win32-x64", "claude.exe"
    if sys.platform.startswith("linux") and not os.environ.get("PREFIX", "").startswith("/data/data/com.termux"):
        return "linux-x64", "claude"
    return None


def prepare_claude(usb: Path, base: Path) -> dict[str, str]:
    """Copia claude dalla chiavetta (la FAT non ha permessi di esecuzione) e prepara l'ambiente isolato.
    Ricopia solo se cambia la dimensione (con --keep il secondo avvio è immediato)."""
    plat = claude_plat()
    src = usb / "claude" / plat[0] / plat[1] if plat else None
    if not src or not src.is_file():
        return {}
    dst = base / "claude-bin" / src.name
    if not dst.is_file() or dst.stat().st_size != src.stat().st_size:
        print("  copio Claude Code (~400 MB, una volta per avvio)…")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    if os.name != "nt":
        dst.chmod(0o755)
    if sys.platform == "darwin":   # Gatekeeper: un file copiato da un supporto esterno può avere la «quarantena»
        try:
            subprocess.run(["xattr", "-d", "com.apple.quarantine", str(dst)], capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
    cfg = base / "claude-config"
    cfg.mkdir(parents=True, exist_ok=True)
    return {"VABS_CLAUDE_BIN": str(dst), "CLAUDE_CONFIG_DIR": str(cfg), "DISABLE_AUTOUPDATER": "1"}


def child_env(data: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["XDG_DATA_HOME"] = str(data)       # cronologia e dati di V.A.B.S nella cartella temporanea
    env["VABS_PORTABLE"] = "1"
    env.setdefault("PYTHONUTF8", "1")      # Windows: niente problemi di codifica con gli accenti
    env.update(extra or {})
    return env


HOME_FILE = "casa.json"


def sync_notes(home: Path) -> None:
    """sul PC principale, memoria lunga PC ⇄ chiavetta prima di avviare (codice del V.A.B.S installato)."""
    try:
        sys.path.insert(0, str(home))
        from vabs import notes
        v = notes.vault_dir()
        if v is not None:
            a, b = notes.sync_dirs(v, ROOT / "vault")
            print(f"  memoria lunga: {a} note → chiavetta, {b} → PC")
    except Exception as e:  # noqa: BLE001 — mai bloccare l'avvio per le note
        print(f"  memoria lunga non sincronizzata ({type(e).__name__})")


def machine_fingerprint() -> str:
    """Impronta del computer (hash di /etc/machine-id: il valore vero non finisce sulla chiavetta). '' se non disponibile."""
    for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            mid = Path(p).read_text(encoding="ascii").strip()
        except (OSError, UnicodeDecodeError):
            continue
        if mid:
            return hashlib.sha256(b"vabs-usb:" + mid.encode()).hexdigest()[:32]
    return ""


def home_install(usb: Path, fp: str | None = None) -> Path | None:
    """Cartella del V.A.B.S installato se questo è il PC principale (impronta + cartella con venv e main.py), altrimenti None."""
    try:
        d = json.loads((usb / HOME_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    fp = machine_fingerprint() if fp is None else fp
    if not fp or not isinstance(d, dict) or d.get("id") != fp:
        return None
    path = Path(str(d.get("path", "")))
    py = venv_python(path / ".venv")
    return path if (path / "main.py").is_file() and py.exists() and os.access(py, os.X_OK) else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="V.A.B.S portatile (installazione temporanea)")
    ap.add_argument("--dir", default=None, help="cartella di lavoro (default: quella da cui lanci, o la home)")
    ap.add_argument("--keep", action="store_true", help="non cancellare l'installazione temporanea all'uscita")
    ap.add_argument("--online", action="store_true", help="permetti di scaricare da internet i pacchetti mancanti")
    ap.add_argument("--classic", action="store_true", help="interfaccia classica invece della TUI")
    ap.add_argument("--no-vault", action="store_true", help="non usare chiavi.vault (le chiavi vanno messe nell'ambiente)")
    ap.add_argument("--temp", action="store_true", help="anche sul PC principale: installazione temporanea dalla chiavetta")
    a = ap.parse_args(argv)

    if sys.version_info < MIN_PY:
        print(f"✗ serve Python {MIN_PY[0]}.{MIN_PY[1]} o più recente (qui: {sys.version.split()[0]})")
        return 2
    app_src, wheels, vault = ROOT / "app", ROOT / "wheels", ROOT / "chiavi.vault"
    if not (app_src / "main.py").is_file():
        print(f"✗ non trovo {app_src / 'main.py'}: la chiavetta è incompleta (rifai build_usb.py)")
        return 2
    cwd = Path.cwd()
    workdir = Path(a.dir).expanduser().resolve() if a.dir else (cwd if not str(cwd).startswith(str(ROOT)) else Path.home())
    home = None if a.temp else home_install(ROOT)
    if home is not None:   # PC principale: il V.A.B.S installato, niente copia, niente vault, niente da cancellare
        print(f"V.A.B.S: PC principale riconosciuto → avvio quello installato in {home} (lavoro in {workdir})")
        sync_notes(home)
        cmd = [str(venv_python(home / ".venv")), str(home / "main.py"), "--dir", str(workdir)] + ([] if a.classic else ["--tui"])
        try:
            return subprocess.run(cmd, cwd=str(workdir)).returncode
        except KeyboardInterrupt:
            return 130
    base = tmp_base()
    app, venv, data = base / "app", base / "venv", base / "data"
    print(f"V.A.B.S portatile → lavoro in {workdir}\n  installazione temporanea in {base}")
    try:
        base.mkdir(parents=True, exist_ok=True)
        copy_app(app_src, app)
        py = venv_python(venv)
        pip = None
        if not py.exists():
            print("  creo l'ambiente Python…")
            pip = make_venv(venv, wheels)
        elif subprocess.run([str(py), "-m", "pip", "--version"], capture_output=True).returncode != 0:
            whl = sorted(wheels.glob("pip-*.whl")) if wheels.is_dir() else []   # venv tenuto (--keep) creato senza pip
            pip = [str(py), str(whl[-1] / "pip")] if whl else None
        print("  installo i pacchetti…")
        ok = False
        for cmd in pip_install_cmds(py, app / "requirements.txt", wheels, a.online, pip, lock=app / "requirements.lock"):
            if "--require-hashes" not in cmd and (app / "requirements.lock").is_file():
                print("  ! versioni del lock non installabili qui: provo gli intervalli di requirements.txt (senza hash)")
            if subprocess.run(cmd).returncode == 0:
                ok = True
                break
        if not ok:
            print("✗ installazione dei pacchetti non riuscita. Riprova con --online (serve internet).")
            return 3
        cmd = [str(py), str(app / "main.py"), "--dir", str(workdir)] + ([] if a.classic else ["--tui"])
        if vault.is_file() and not a.no_vault:
            cmd += ["--vault", str(vault)]
        elif not a.no_vault:
            print("  ! chiavi.vault non c'è: V.A.B.S userà le chiavi presenti nelle variabili d'ambiente (se ci sono).")
        data.mkdir(parents=True, exist_ok=True)
        claude = prepare_claude(ROOT, base)
        print("  cervello: Claude Code della chiavetta" if claude else "  cervello: nessun claude sulla chiavetta per questo computer")
        notes_env = {"VABS_NOTES": str(ROOT / "vault")}   # sui PC estranei la memoria lunga vive sulla chiavetta
        (ROOT / "vault").mkdir(exist_ok=True)
        return subprocess.run(cmd, env=child_env(data, {**(claude or {}), **notes_env})).returncode
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
        print(f"✗ {type(e).__name__}: {e}")
        return 1
    finally:
        if not a.keep:
            shutil.rmtree(base, ignore_errors=True)
            print("  installazione temporanea cancellata.")


if __name__ == "__main__":
    sys.exit(main())
