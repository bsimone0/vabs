"""
lockcheck.py — controllo dei lock con hash (requirements.lock, requirements-voice.lock) per le piattaforme supportate:
Linux x86_64/aarch64 e Windows x64, Python 3.10-3.13.

  .venv/bin/python lockcheck.py            pip --dry-run per ogni piattaforma/versione (scarica solo i metadati)

Serve a chi aggiorna i lock (aggiorna_lock.sh): l'installazione (setup.sh, install.ps1) usa sempre pip --require-hashes.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
PYVERS = ["3.10", "3.11", "3.12", "3.13"]
PLATFORMS = {
    "linux-x86_64": ["manylinux2014_x86_64", "manylinux_2_17_x86_64", "manylinux_2_28_x86_64"],
    "linux-aarch64": ["manylinux2014_aarch64", "manylinux_2_17_aarch64", "manylinux_2_28_aarch64"],
    "windows-x64": ["win_amd64"],
}
# Marcatori PEP 508 dei computer di destinazione: pip --platform li valuterebbe con quelli di QUESTO PC.
TARGET_ENV = {
    "linux-x86_64": {"sys_platform": "linux", "platform_system": "Linux", "platform_machine": "x86_64", "os_name": "posix"},
    "linux-aarch64": {"sys_platform": "linux", "platform_system": "Linux", "platform_machine": "aarch64", "os_name": "posix"},
    "windows-x64": {"sys_platform": "win32", "platform_system": "Windows", "platform_machine": "AMD64", "os_name": "nt"},
}


class LockError(RuntimeError):
    """Lock assente o senza hash: senza hash verificati non si installa niente."""


def _marker_cls():
    try:
        from packaging.markers import Marker
    except ImportError:   # lanciato senza il venv: pip porta con sé packaging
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
            if not re.fullmatch(r"--hash=sha256:[0-9a-f]{64}", line):
                raise ValueError(f"hash non valido: {raw.strip()[:80]!r}")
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


def verify_lock(lock: Path, platforms: dict[str, list[str]] | None = None, pyvers: list[str] | None = None) -> list[str]:
    """Prova il lock su ogni piattaforma/Python supportati con pip --dry-run (solo metadati)."""
    import tempfile
    if not lock.is_file():
        raise LockError(f"manca {lock}")
    text, failed = lock.read_text(), []
    with tempfile.TemporaryDirectory() as d:
        for name, plats in (platforms or PLATFORMS).items():
            for v in (pyvers or PYVERS):
                base = [sys.executable, "-m", "pip", "install", "--dry-run", "-q", "--disable-pip-version-check",
                        "--ignore-installed", "--target", str(Path(d) / "t")]
                r = subprocess.run(_lock_cmd(base, text, name, v, plats, Path(d)), capture_output=True, text=True)
                err = (r.stderr or "").strip().splitlines()
                print(f"  lock {name} py{v}: {'ok' if r.returncode == 0 else 'NON installabile: ' + (err[-1] if err else '?')}")
                if r.returncode != 0:
                    failed.append(f"{name} py{v}")
    return failed


def check_structure(lock: Path) -> list[str]:
    """Controllo offline (senza rete): ogni voce ha l'hash e, per ogni piattaforma/Python, non ci sono due versioni dello stesso pacchetto.
    Per i lock con pacchetti senza wheel (PyGObject, compilato sul posto) pip --dry-run con --only-binary non è applicabile."""
    if not lock.is_file():
        raise LockError(f"manca {lock}")
    text, failed = lock.read_text(), []
    for name in PLATFORMS:
        for v in PYVERS:
            try:
                lock_for(text, name, v)
            except ValueError as e:
                failed.append(f"{lock.name} {name} py{v}: {e}")
    return failed


def main() -> int:
    failed = verify_lock(PROJECT / "requirements.lock")
    print("✓ requirements.lock installabile ovunque" if not failed else f"✗ non installabile su: {', '.join(failed)}")
    # voce e app hanno pacchetti senza wheel (srt, PyGObject: si compilano sul posto): pip --only-binary non è applicabile → controllo di struttura
    vfailed = [x for x in check_structure(PROJECT / "requirements-voice.lock") if "py3.10" not in x]
    print("✓ requirements-voice.lock: hash e versioni coerenti" if not vfailed else "✗ " + "; ".join(vfailed))
    sfailed = check_structure(PROJECT / "requirements-app.lock") + check_structure(PROJECT / "requirements-uv.lock")
    if not re.search(r"^pip==[\d.]+ (--hash=sha256:[0-9a-f]{64} ?)+$", (PROJECT / "requirements-pip.lock").read_text(), re.M):
        sfailed.append("requirements-pip.lock: riga pip==VERSIONE con hash sha256 validi mancante")
    print("✓ requirements-app.lock e requirements-pip.lock: hash e versioni coerenti" if not sfailed else "✗ " + "; ".join(sfailed))
    return 1 if (failed or vfailed or sfailed) else 0


if __name__ == "__main__":
    sys.exit(main())
