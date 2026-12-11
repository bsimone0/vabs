#!/usr/bin/env python3
"""
start.py — Avvia V.A.B.S da chiavetta su un computer qualsiasi (Linux; Windows, macOS e Android/Termux in via sperimentale).
SOLO libreria standard: gira con il Python del computer ospite (3.10 o più recente).

  python3 start.py [--dir CARTELLA] [--keep] [--online] [--classic] [--no-vault]

Cosa fa (installazione TEMPORANEA, niente resta sul computer ospite):
  1. copia V.A.B.S (cartella app/ della chiavetta) in una cartella temporanea del sistema;
  0. controlla il manifesto SHA-256 della chiavetta (MANIFESTO.sha256): file mancanti, modificati o non previsti → si ferma;
  2. crea lì un ambiente Python (venv) e installa i pacchetti di requirements.lock (versioni fissate, hash SHA-256 verificati
     da pip con --require-hashes) dalla cartella wheels/ della chiavetta; con --online scarica da internet quelli mancanti.
     Niente ripiego senza hash: se il lock non si installa qui, si ferma e spiega cosa fare;
  3. solo per le chiavette personali vecchie: se c'è claude/ (build_usb.py non lo mette più: Claude Code non va ridistribuito)
     lo copia lì e lo usa come cervello: token dal vault (solo in RAM),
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
# pip portato sulla chiavetta per i PC senza python3-venv: versione fissata, SHA-256 pubblicato da PyPI e ricontrollato sul
# file scaricato (2026-12-11). build_usb.py scarica solo questo; qui si esegue solo se l'impronta coincide.
PIP_VERSION = "26.3"
PIP_WHEEL = f"pip-{PIP_VERSION}-py3-none-any.whl"
PIP_SHA256 = "f3b60b20ffaadd4415ed7957212a38ac63fa4c5fa375bd0f4a797777940fad13"
MANIFEST = "MANIFESTO.sha256"
# Fuori dal manifesto: file che cambiano durante l'uso (memoria lunga, chiavi cifrate) o verificati in altro modo
# (wheels/: pip controlla gli hash di requirements.lock, il pip della chiavetta ha PIP_SHA256).
RUNTIME_DIRS = ("vault/", "wheels/")
RUNTIME_FILES = ("chiavi.vault", MANIFEST)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def runtime_file(rel: str) -> bool:
    """True per i file che possono cambiare legittimamente sulla chiavetta (o che il sistema aggiunge da sé)."""
    name = rel.rsplit("/", 1)[-1]
    return (rel in RUNTIME_FILES or rel.startswith(RUNTIME_DIRS) or "__pycache__/" in rel or name.endswith(".pyc")
            or name.startswith("._") or name in (".DS_Store", "Thumbs.db", "desktop.ini") or name.endswith(".part"))


def manifest_files(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if p.is_file() and not runtime_file(p.relative_to(root).as_posix()))


def write_manifest(root: Path) -> int:
    """Scrive MANIFESTO.sha256 (formato di sha256sum) con tutti i file distribuiti della chiavetta. Ritorna quanti."""
    files = manifest_files(root)
    tmp = root / (MANIFEST + ".part")
    tmp.write_text("".join(f"{sha256_file(root / f)}  {f}\n" for f in files), encoding="utf-8", newline="\n")
    os.replace(tmp, root / MANIFEST)
    return len(files)


def read_manifest(root: Path) -> dict[str, str]:
    out = {}
    for n, line in enumerate((root / MANIFEST).read_text(encoding="utf-8").splitlines(), 1):
        h, sep, rel = line.partition("  ")
        if not sep or len(h) != 64 or not rel or rel.startswith("/") or ".." in rel.split("/"):
            raise ValueError(f"{MANIFEST}: riga {n} non valida")
        out[rel] = h
    return out


def check_manifest(root: Path) -> list[str]:
    """Problemi della chiavetta rispetto al manifesto ([] = tutto a posto). claude/ si controlla quando si usa
    (prepare_claude: solo il programma di questo computer, ~200 MB). Non protegge da chi modifica INSIEME programma e
    manifesto: serve contro copie incomplete, file rovinati e modifiche ai file dell'applicazione."""
    if not (root / MANIFEST).is_file():
        return [f"manca {MANIFEST}: chiavetta creata da una versione vecchia o incompleta (rifai build_usb.py)"]
    try:
        want = read_manifest(root)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        return [str(e)]
    problems = []
    for rel, h in want.items():
        if rel.startswith("claude/"):
            continue
        f = root / rel
        if not f.is_file():
            problems.append(f"manca {rel}")
        elif sha256_file(f) != h:
            problems.append(f"modificato {rel}")
    problems += [f"non previsto {rel}" for rel in manifest_files(root) if rel not in want and not rel.startswith("claude/")]
    return problems


def pip_wheel(wheels: Path, dest: Path) -> Path | None:
    """Copia in dest il pip della chiavetta e ne verifica lo SHA-256 (sulla copia: niente scambi dopo il controllo).
    None se sulla chiavetta non c'è. Un file diverso da quello fissato NON si esegue mai."""
    src = wheels / PIP_WHEEL
    if not src.is_file():
        other = sorted(wheels.glob("pip-*.whl")) if wheels.is_dir() else []
        if other:
            raise RuntimeError(f"sulla chiavetta c'è {other[-1].name} invece del pip verificato {PIP_WHEEL}: "
                               "non lo eseguo. Ricostruisci la chiavetta con build_usb.py")
        return None
    dest.mkdir(parents=True, exist_ok=True)
    copy = dest / PIP_WHEEL
    shutil.copyfile(src, copy)
    if sha256_file(copy) != PIP_SHA256:
        copy.unlink(missing_ok=True)
        raise RuntimeError(f"{PIP_WHEEL}: lo SHA-256 non è quello atteso (file alterato o rovinato): NON lo eseguo. "
                           "Ricostruisci la chiavetta con build_usb.py")
    return copy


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
    whl = pip_wheel(wheels, venv.parent / "pip-verificato")
    if whl is None:
        raise RuntimeError("questo Python non sa creare ambienti (manca python3-venv) e sulla chiavetta non c'è pip: "
                           "ricostruisci la chiavetta oppure installa python3-venv")
    print("  (python3-venv assente: uso il pip della chiavetta)")
    if run([sys.executable, "-m", "venv", "--without-pip", str(venv)]).returncode != 0:
        raise RuntimeError("creazione dell'ambiente Python non riuscita")
    if run([sys.executable, "-m", "venv", "--without-pip", str(venv)]).returncode != 0:
        raise RuntimeError("creazione dell'ambiente Python non riuscita")
    return [str(venv_python(venv)), str(whl / "pip")]


class LockError(RuntimeError):
    """requirements.lock assente: senza hash verificati non si installa niente."""


LOCK_HELP = ("V.A.B.S installa solo pacchetti con hash SHA-256 verificati (requirements.lock) e non ripiega mai su versioni "
             "senza hash. Cosa fare: usa Python 3.10–3.13 su Linux x86_64/aarch64, Windows x64 o macOS; se mancano i pacchetti "
             "per questo computer riprova con --online; altrimenti ricostruisci la chiavetta da una copia con il lock "
             "aggiornato (./aggiorna_lock.sh, poi python3 portable/build_usb.py --verifica-lock e build_usb.py).")


def pip_install_cmds(py: Path, lock: Path, wheels: Path, online: bool, pip: list[str] | None = None) -> list[list[str]]:
    """Solo requirements.lock con --require-hashes: prima offline dalla chiavetta, poi (con --online o se la chiavetta non
    ha pacchetti) da internet. Nessun ripiego senza hash."""
    if not lock.is_file():
        raise LockError(f"manca {lock.name}: la chiavetta è incompleta. {LOCK_HELP}")
    base = (pip or [str(py), "-m", "pip"]) + ["install", "-q", "--disable-pip-version-check",
                                              "--require-hashes", "--no-deps", "-r", str(lock)]
    have = wheels.is_dir() and any(wheels.iterdir())
    cmds = [base + ["--no-index", "--find-links", str(wheels)]] if have else []
    if online or not cmds:
        cmds.append(base + (["--find-links", str(wheels)] if wheels.is_dir() else []))
    return cmds


def claude_plat() -> tuple[str, str] | None:
    """Cartella e nome del programma claude per questo computer (chiavette personali vecchie: build_usb.py non lo copia più)."""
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


def prepare_claude(usb: Path, base: Path, expected: dict[str, str] | None = None) -> dict[str, str]:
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
    rel = f"claude/{plat[0]}/{plat[1]}"
    if expected is not None and expected.get(rel) != sha256_file(dst):   # sulla copia: è quella che si esegue
        dst.unlink(missing_ok=True)
        raise RuntimeError(f"{rel}: SHA-256 diverso dal manifesto della chiavetta (o assente): Claude Code NON avviato. "
                           "Ricostruisci la chiavetta con build_usb.py")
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
    problems = check_manifest(ROOT)
    if problems:
        print(f"✗ la chiavetta non corrisponde al suo manifesto ({MANIFEST}): non avvio niente.")
        for p in problems[:12]:
            print(f"  - {p}")
        if len(problems) > 12:
            print(f"  … e altri {len(problems) - 12}")
        print("  Ricostruisci la chiavetta con build_usb.py dal PC principale. (Il manifesto rileva copie incomplete e file\n"
              "  modificati; non può fermare chi cambia insieme programma e manifesto.)")
        return 4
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
            whl = pip_wheel(wheels, base / "pip-verificato")   # venv tenuto (--keep) creato senza pip
            pip = [str(py), str(whl / "pip")] if whl else None
        print("  installo i pacchetti (requirements.lock, hash verificati)…")
        try:
            cmds = pip_install_cmds(py, app / "requirements.lock", wheels, a.online, pip)
        except LockError as e:
            print(f"✗ {e}")
            return 3
        if not any(subprocess.run(cmd).returncode == 0 for cmd in cmds):
            print(f"✗ i pacchetti di requirements.lock non si installano su questo computer (Python {sys.version.split()[0]}, "
                  f"{platform.system()} {platform.machine()}).\n  {LOCK_HELP}")
            return 3
        cmd = [str(py), str(app / "main.py"), "--dir", str(workdir)] + ([] if a.classic else ["--tui"])
        if vault.is_file() and not a.no_vault:
            cmd += ["--vault", str(vault)]
        elif not a.no_vault:
            print("  ! chiavi.vault non c'è: V.A.B.S userà le chiavi presenti nelle variabili d'ambiente (se ci sono).")
        data.mkdir(parents=True, exist_ok=True)
        claude = prepare_claude(ROOT, base, read_manifest(ROOT))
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
