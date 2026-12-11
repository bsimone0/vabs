#!/usr/bin/env python3
"""
build_usb.py — Prepara la chiavetta V.A.B.S:   .venv/bin/python portable/build_usb.py /media/UTENTE/CHIAVETTA

Scrive DESTINAZIONE/vabs-usb/ con:
  app/          V.A.B.S dall'ultimo commit git (solo file tracciati: niente .env, log, venv, cronologia)
  wheels/       pacchetti Python per installare offline: Linux x86_64 e aarch64, Windows x64, macOS Apple Silicon e Intel;
                Python 3.10–3.13
  claude/       programma Claude Code (linux-x64, win32-x64, darwin-arm64, darwin-x64: ~400 MB l'uno), verificato con SHA-256
                (stessa versione di questo PC; --no-claude per saltarlo). Il token va nel vault, mai in chiaro.
  start.py · avvia.sh · avvia.bat · avvia.command · remoto.py · remoto.sh · remoto.bat · remoto.command · LEGGIMI.txt · README-EN.txt
--no-mac: niente macOS (risparmia ~800 MB di claude + i suoi pacchetti).
I pacchetti vengono da requirements.lock (versioni fissate + hash SHA-256, verificati da pip con --require-hashes).
--verifica-lock: controlla solo che il lock si installi su ogni piattaforma/Python (scarica i metadati, non i pacchetti).
Le chiavi NON vengono copiate: cifrale tu con   ./vabs.sh --vault-create DESTINAZIONE/vabs-usb/chiavi.vault
Rieseguilo per aggiornare la chiavetta (app/ e i lanciatori vengono sostituiti, wheels/ e chiavi.vault restano).
Senza requirements.lock la build si ferma: la chiavetta non porta pacchetti senza hash. pip (per i PC senza python3-venv)
è la versione fissata in start.py con il suo SHA-256. Alla fine scrive MANIFESTO.sha256 (start.py lo controlla).
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
sys.path.insert(0, str(HERE))
import start  # noqa: E402  (solo libreria standard: versione di pip, hash e manifesto condivisi con la chiavetta)
PYVERS = ["3.10", "3.11", "3.12", "3.13"]
PLATFORMS = {
    "linux-x86_64": ["manylinux2014_x86_64", "manylinux_2_17_x86_64", "manylinux_2_28_x86_64"],
    "linux-aarch64": ["manylinux2014_aarch64", "manylinux_2_17_aarch64", "manylinux_2_28_aarch64"],
    "windows-x64": ["win_amd64"],
    # con 11_0/10_13 piper-tts (e dipendenze) non aveva pacchetti: tutte le py x86_64 e arm64 py3.13 fallivano.
    # Il tag 14_0 accetta anche i pacchetti per macOS precedenti (pip li sceglie compatibili ≤ 14). Verificato py3.10-3.13.
    "macos-arm64": ["macosx_11_0_arm64", "macosx_14_0_arm64"],
    "macos-x86_64": ["macosx_10_13_x86_64", "macosx_14_0_x86_64"],
}
CLAUDE_URL = "https://downloads.claude.ai/claude-code-releases"
CLAUDE_PLATS = {"linux-x64": "claude", "win32-x64": "claude.exe", "darwin-arm64": "claude", "darwin-x64": "claude"}
LAUNCHERS = ["start.py", "avvia.sh", "avvia.bat", "avvia.command", "remoto.py", "remoto.sh", "remoto.bat", "remoto.command", "LEGGIMI.txt", "README-EN.txt"]
MAC_WHEELS, MAC_CLAUDE = ("macos-arm64", "macos-x86_64"), ("darwin-arm64", "darwin-x64")
# Marcatori PEP 508 dei computer di destinazione: pip download --platform li valuterebbe con quelli di QUESTO PC
# (verificato: su Linux py3.13 sceglieva numpy 2.5.5 anche per py3.10 e niente colorama per Windows).
TARGET_ENV = {
    "linux-x86_64": {"sys_platform": "linux", "platform_system": "Linux", "platform_machine": "x86_64", "os_name": "posix"},
    "linux-aarch64": {"sys_platform": "linux", "platform_system": "Linux", "platform_machine": "aarch64", "os_name": "posix"},
    "windows-x64": {"sys_platform": "win32", "platform_system": "Windows", "platform_machine": "AMD64", "os_name": "nt"},
    "macos-arm64": {"sys_platform": "darwin", "platform_system": "Darwin", "platform_machine": "arm64", "os_name": "posix"},
    "macos-x86_64": {"sys_platform": "darwin", "platform_system": "Darwin", "platform_machine": "x86_64", "os_name": "posix"},
}


def export_app(dest: Path) -> str:
    """Estrae HEAD con git archive: solo file tracciati, quindi mai .env o dati personali."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    tar = subprocess.run(["git", "-C", str(PROJECT), "archive", "--format=tar", "HEAD"], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as tf:
        tf.extractall(dest, filter="data")
    dirty = subprocess.run(["git", "-C", str(PROJECT), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    rev = subprocess.run(["git", "-C", str(PROJECT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    return rev + (" (ATTENZIONE: ci sono modifiche non committate, NON copiate)" if dirty else "")


def _marker_cls():
    try:
        from packaging.markers import Marker
    except ImportError:   # build lanciata senza il venv: pip porta con sé packaging
        from pip._vendor.packaging.markers import Marker
    return Marker


def lock_entries(text: str) -> list[tuple[str, str, list[str]]]:
    """(requisito «nome==versione», marcatore o "", hash) per ogni voce di un lock in formato pip (--generate-hashes)."""
    out, cur = [], None
    for raw in text.splitlines():
        line = raw.split(" #")[0].strip().rstrip("\\").strip() if not raw.lstrip().startswith("#") else ""
        if not line:
            continue
        if line.startswith("--hash="):
            if cur is None:
                raise ValueError(f"hash senza pacchetto: {raw!r}")
            cur[2].append(line)
            continue
        req, _, marker = line.partition(";")
        cur = (req.strip(), marker.strip(), [])
        out.append(cur)
    return out


def lock_for(text: str, name: str, pyver: str) -> str:
    """Il lock ridotto ai pacchetti del computer di destinazione (piattaforma name, Python pyver), senza marcatori."""
    Marker = _marker_cls()
    env = dict(TARGET_ENV[name], python_version=pyver, python_full_version=pyver + ".0",
               implementation_name="cpython", platform_python_implementation="CPython")
    keep, seen = [], {}
    for req, marker, hashes in lock_entries(text):
        if marker and not Marker(marker).evaluate(env):
            continue
        if not hashes:
            raise ValueError(f"{req}: nel lock manca l'hash")
        pkg = req.split("==")[0].lower().replace("_", "-")
        if pkg in seen:
            raise ValueError(f"{pkg}: due versioni per {name} py{pyver} ({seen[pkg]}, {req})")
        seen[pkg] = req
        keep.append(" \\\n    ".join([req] + hashes))
    return "\n".join(keep) + "\n"


def _lock_cmd(base: list[str], text: str, name: str, v: str, plats: list[str], tmp: Path) -> list[str]:
    f = tmp / f"lock-{name}-py{v}.txt"
    f.write_text(lock_for(text, name, v))
    cmd = base + ["--require-hashes", "--no-deps", "-r", str(f), "--only-binary=:all:", "--implementation", "cp",
                  "--python-version", v]
    for p in plats:
        cmd += ["--platform", p]
    return cmd


def verify_lock(lock: Path, platforms: dict[str, list[str]] | None = None) -> list[str]:
    """Prova il lock su ogni piattaforma/Python della chiavetta con pip --dry-run (solo metadati: niente download pesanti)."""
    import tempfile
    text, failed = lock.read_text(), []
    with tempfile.TemporaryDirectory() as d:
        for name, plats in (platforms or PLATFORMS).items():
            for v in PYVERS:
                base = [sys.executable, "-m", "pip", "install", "--dry-run", "-q", "--disable-pip-version-check",
                        "--ignore-installed", "--target", str(Path(d) / "t")]
                r = subprocess.run(_lock_cmd(base, text, name, v, plats, Path(d)), capture_output=True, text=True)
                err = (r.stderr or "").strip().splitlines()
                print(f"  lock {name} py{v}: {'ok' if r.returncode == 0 else 'NON installabile: ' + (err[-1] if err else '?')}")
                if r.returncode != 0:
                    failed.append(f"{name} py{v}")
    return failed


def fetch_pip(wheels: Path, run=None) -> bool:
    """pip per i PC senza python3-venv (start.make_venv): solo la versione fissata, scaricata con --require-hashes e
    ricontrollata; via i pip-*.whl diversi (non verificati). False = niente pip sulla chiavetta."""
    import tempfile
    run = run or subprocess.run
    for old in wheels.glob("pip-*.whl"):
        if old.name != start.PIP_WHEEL:
            old.unlink()
    whl = wheels / start.PIP_WHEEL
    if whl.is_file() and start.sha256_file(whl) == start.PIP_SHA256:
        return True
    whl.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as d:
        req = Path(d) / "pip.txt"
        req.write_text(f"pip=={start.PIP_VERSION} --hash=sha256:{start.PIP_SHA256}\n")
        run([sys.executable, "-m", "pip", "download", "-q", "--disable-pip-version-check", "--no-deps", "--require-hashes",
             "--only-binary=:all:", "-r", str(req), "-d", str(wheels)], capture_output=True)
    if whl.is_file() and start.sha256_file(whl) == start.PIP_SHA256:
        return True
    whl.unlink(missing_ok=True)
    return False


def download_wheels(wheels: Path, req: Path, platforms: dict[str, list[str]] | None = None,
                    lock: Path | None = None) -> list[str]:
    """Scarica i pacchetti per ogni piattaforma/Python SOLO da lock (requirements.lock): versioni fissate e hash
    verificati. Senza lock si ferma (start.LockError): niente pacchetti senza hash sulla chiavetta."""
    import tempfile
    if not lock or not lock.is_file():
        raise start.LockError(f"manca requirements.lock ({lock}): la chiavetta non porta pacchetti senza hash. "
                              "Rigeneralo con ./aggiorna_lock.sh")
    wheels.mkdir(parents=True, exist_ok=True)
    failed = [] if fetch_pip(wheels) else ["pip"]
    print(f"  pip {start.PIP_VERSION} per i PC senza python3-venv: {'NON riuscito' if failed else 'ok, SHA-256 verificato'}")
    text = lock.read_text()
    print("  pacchetti da requirements.lock (hash verificati)")
    with tempfile.TemporaryDirectory() as tmp:
        for name, plats in (platforms or PLATFORMS).items():
            for v in PYVERS:
                base = [sys.executable, "-m", "pip", "download", "-q", "--disable-pip-version-check", "-d", str(wheels)]
                cmd = _lock_cmd(base, text, name, v, plats, Path(tmp))
                ok = subprocess.run(cmd, capture_output=True).returncode == 0
                print(f"  wheels {name} py{v}: {'ok' if ok else 'NON riuscito'}")
                if not ok:
                    failed.append(f"{name} py{v}")
    return failed


def sha256(path: Path) -> str:
    return start.sha256_file(path)


def local_claude() -> tuple[str, Path] | None:
    """(versione, file) del claude di questo PC: l'installatore ufficiale lo mette in .../versions/<versione>."""
    sys.path.insert(0, str(PROJECT))
    from vabs.escalate import find_claude
    found = find_claude()
    if not found:
        return None
    real = Path(found).resolve()
    if real.parent.name == "versions":
        return real.name, real
    out = subprocess.run([str(real), "--version"], capture_output=True, text=True, timeout=30).stdout.split()
    return (out[0], real) if out else None


def fetch_claude(dest: Path, fetch=urllib.request.urlopen, targets: dict[str, str] | None = None) -> list[str]:
    """Copia/scarica claude per Linux x64, Windows x64 e macOS (arm64/x64) nella chiavetta, controllando lo SHA-256
    del manifest ufficiale."""
    loc = local_claude()
    if not loc:
        return ["claude non trovato su questo PC: installalo prima (curl -fsSL https://claude.ai/install.sh | bash)"]
    version, local = loc
    with fetch(f"{CLAUDE_URL}/{version}/manifest.json", timeout=60) as r:
        plats = json.loads(r.read())["platforms"]
    errors = []
    for plat, name in (targets or CLAUDE_PLATS).items():
        want = plats.get(plat, {}).get("checksum")
        out = dest / plat / name
        if not want:
            errors.append(f"{plat}: assente nel manifest {version}")
            continue
        if out.is_file() and (dest / "VERSION").is_file() and (dest / "VERSION").read_text().strip() == version and sha256(out) == want:
            print(f"  claude {plat} {version}: già presente")
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(name + ".part")
        if plat == "linux-x64" and sha256(local) == want:
            shutil.copyfile(local, tmp)
        else:
            print(f"  scarico claude {plat} {version} (~{plats[plat].get('size', 0) / 2**20:.0f} MB)…")
            with fetch(f"{CLAUDE_URL}/{version}/{plat}/{name}", timeout=600) as r, tmp.open("wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
        if sha256(tmp) != want:
            tmp.unlink(missing_ok=True)
            errors.append(f"{plat}: SHA-256 sbagliato, scartato")
            continue
        os.replace(tmp, out)
        print(f"  claude {plat} {version}: ok")
    (dest / "VERSION").write_text(version + "\n")
    return errors


def write_home(root: Path, project: Path = PROJECT, fp: str | None = None) -> bool:
    """casa.json = impronta di QUESTO computer + cartella di V.A.B.S: la chiavetta lo riconosce come PC principale (G9c)."""
    fp = start.machine_fingerprint() if fp is None else fp
    if not fp:
        return False
    (root / "casa.json").write_text(json.dumps({"id": fp, "path": str(project)}, indent=1), encoding="utf-8")
    return True


def make_ico(size: int = 48) -> bytes:
    """Icona .ico (PNG dentro, Windows Vista+) solo con la stdlib: cerchio azzurro con bordo scuro."""
    import struct
    import zlib
    rows = []
    c = (size - 1) / 2
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            d = ((x - c) ** 2 + (y - c) ** 2) ** 0.5
            row += bytes((0, 0, 0, 0) if d > c else (20, 40, 70, 255) if d > c - 3 else (40, 170, 230, 255))
        rows.append(bytes(row))

    def chunk(t: bytes, b: bytes) -> bytes:
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))
    return struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(png), 22) + png


AUTORUN_SH = """#!/bin/sh
# GNOME/Nautilus propone «Esegui» per questo file quando inserisci la chiavetta: apre V.A.B.S in un terminale.
D=$(cd "$(dirname "$0")" && pwd)
cd "$HOME" || exit 1
for t in gnome-terminal:-- xfce4-terminal:-x konsole:-e mate-terminal:-x x-terminal-emulator:-e xterm:-e; do
  n=${t%%:*}; o=${t#*:}
  command -v "$n" >/dev/null 2>&1 && exec "$n" "$o" sh "$D/vabs-usb/avvia.sh"
done
exec sh "$D/vabs-usb/avvia.sh"
"""


def sync_vault(root: Path, project: Path = PROJECT) -> tuple[int, int] | None:
    """memoria lunga (~/vabs-vault) anche sulla chiavetta, in vabs-usb/vault (a due vie, mai cancellazioni)."""
    sys.path.insert(0, str(project))
    try:
        from vabs import notes
    except ImportError:
        return None
    v = notes.vault_dir()
    return None if v is None else notes.sync_dirs(v, root / "vault")


def write_autorun(target: Path) -> None:
    """Radice della chiavetta: autorun.inf (Windows: nome e icona nell'AutoPlay; i programmi non partono più da soli dal 2011),
    autorun.sh + .autorun (GNOME propone «Esegui»), vabs-usb/vabs.ico."""
    (target / "vabs-usb" / "vabs.ico").write_bytes(make_ico())
    (target / "autorun.inf").write_bytes(b"[autorun]\r\nlabel=V.A.B.S\r\nicon=vabs-usb\\vabs.ico\r\n")
    for name in ("autorun.sh", ".autorun"):
        (target / name).write_text(AUTORUN_SH, encoding="utf-8", newline="\n")
        try:
            (target / name).chmod(0o755)
        except OSError:
            pass


def main(argv: list[str]) -> int:
    with_claude, with_mac = "--no-claude" not in argv, "--no-mac" not in argv
    plats = {k: v for k, v in PLATFORMS.items() if with_mac or k not in MAC_WHEELS}
    if "--verifica-lock" in argv:
        failed = verify_lock(PROJECT / "requirements.lock", plats)
        print("✓ lock installabile ovunque" if not failed else f"✗ lock non installabile per: {', '.join(failed)}")
        return 1 if failed else 0
    argv = [a for a in argv if a not in ("--no-claude", "--no-mac")]
    claude_targets = {k: v for k, v in CLAUDE_PLATS.items() if with_mac or k not in MAC_CLAUDE}
    if len(argv) != 1:
        print(__doc__)
        return 2
    target = Path(argv[0]).expanduser().resolve()
    if not target.is_dir():
        print(f"✗ {target} non esiste (la chiavetta è montata?)")
        return 2
    root = target / "vabs-usb"
    root.mkdir(exist_ok=True)
    print(f"→ {root}")
    rev = export_app(root / "app")
    print(f"  app: commit {rev}")
    if write_home(root):
        print("  PC principale registrato (casa.json): qui la chiavetta avvierà il V.A.B.S installato")
        print("  Per farla proporre da sola quando la inserisci:  ./vabs.sh --usb-watch on")
    synced = sync_vault(root)
    if synced is not None:
        print(f"  memoria lunga: vault sincronizzato sulla chiavetta ({synced[0]} note copiate dal PC, {synced[1]} dalla chiavetta)")
    write_autorun(target)
    print("  autoavvio: autorun.inf (Windows: nome+icona) · autorun.sh/.autorun (GNOME: «Esegui»)")
    for f in LAUNCHERS:
        shutil.copyfile(HERE / f, root / f)
        if f.endswith((".command", ".sh")):
            try:                      # doppio clic sul Mac (su FAT i permessi li decide il sistema che monta)
                (root / f).chmod(0o755)
            except OSError:
                pass
    if with_claude:
        try:
            for e in fetch_claude(root / "claude", targets=claude_targets):
                print(f"  ! {e}")
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
            print(f"  ! claude non copiato ({type(e).__name__}: {e}): sulla chiavetta solo modelli gratuiti")
    try:
        failed = download_wheels(root / "wheels", root / "app" / "requirements.txt", plats, lock=root / "app" / "requirements.lock")
    except start.LockError as e:
        print(f"✗ {e}")
        return 3
    n = start.write_manifest(root)
    print(f"  manifesto: {start.MANIFEST} con {n} file (SHA-256; start.py lo controlla prima di installare)")
    size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) / 2**20
    print(f"✓ chiavetta pronta ({size:.0f} MB)." + (f" Pacchetti mancanti per: {', '.join(failed)} (lì servirà --online)." if failed else ""))
    if not (root / "chiavi.vault").exists():
        print(f"  Ora cifra le chiavi:  ./vabs.sh --vault-create {root / 'chiavi.vault'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
