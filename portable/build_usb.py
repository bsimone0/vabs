#!/usr/bin/env python3
"""
build_usb.py — Prepara la chiavetta V.A.B.S:   .venv/bin/python portable/build_usb.py /media/UTENTE/CHIAVETTA

Scrive DESTINAZIONE/vabs-usb/ con:
  app/          V.A.B.S dall'ultimo commit git (solo file tracciati: niente .env, log, venv, cronologia)
  wheels/       pacchetti Python per installare offline: Linux x86_64 e aarch64, Windows x64, macOS Apple Silicon e Intel;
                Python 3.10–3.13
  sorgenti-gpl/ solo con --per-terzi: sorgente corrispondente di piper-tts 1.9.0 (sdist + tag) e di espeak-ng al commit
                fissato, licenze estratte, MAPPA-SORGENTI.txt (binari ↔ sorgenti ↔ dipendenze) e SHA256SUMS.
Claude Code NON va sulla chiavetta (non è ridistribuibile): sul PC ospite si usa solo se è già installato lì.
  start.py · avvia.sh · avvia.bat · avvia.command · remoto.py · remoto.sh · remoto.bat · remoto.command · LEGGIMI.txt · README-EN.txt
--no-mac: niente pacchetti per macOS.
Due usi, separati:
  (predefinito)  chiavetta PERSONALE: app dal repository, PC principale, vault; scrive SOLO-USO-PERSONALE.txt (non darla ad altri).
  --per-terzi    chiavetta da DARE AD ALTRI: app dalla copia pubblica, niente vault/chiavi/casa.json/claude, sorgenti GPL
                 verificati sulla chiavetta (--sorgenti CARTELLA = archivi già scaricati, altrimenti li scarica con hash
                 fissato). Se manca qualcosa si ferma (codice 4) e NON scrive PER-TERZI.txt.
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
LAUNCHERS = ["start.py", "avvia.sh", "avvia.bat", "avvia.command", "remoto.py", "remoto.sh", "remoto.bat", "remoto.command", "LEGGIMI.txt", "README-EN.txt"]
MAC_WHEELS = ("macos-arm64", "macos-x86_64")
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


# ───────────── sorgenti GPL per le chiavette date ad altri (piper-tts è GPL-3.0-or-later) ─────────────
# I wheel di piper-tts sulla chiavetta (5 piattaforme, tutti nel lock con hash) contengono espeakbridge compilato con
# espeak-ng e i dati di espeak-ng. Chi dà la chiavetta ad altri deve dare anche il Corresponding Source (GPL-3.0 §6):
# qui va SULLO STESSO SUPPORTO (§6(a)); un link non basta e un'offerta scritta (§6(b)) non è un sostituto automatico.
# Fonti verificate il 2026-12-11: i 5 wheel PyPI hanno attestazione Trusted Publishing di OHF-Voice/piper1-gpl
# (publish.yml) dal commit 6383ff2c30fcae15d2a6a32aab6e9ebb5cd82d84 = tag v1.9.0; il suo CMakeLists.txt scarica
# espeak-ng con GIT_TAG 724808c5a83f9ef95fdd0db886ba7ba537ff224a (non è nell'sdist). Archivi scaricati due volte: stessi hash.
PIPER_VERSION = "1.9.0"
PIPER_COMMIT = "6383ff2c30fcae15d2a6a32aab6e9ebb5cd82d84"
ESPEAK_COMMIT = "724808c5a83f9ef95fdd0db886ba7ba537ff224a"
GPL_DIR = "sorgenti-gpl"
GPL_SOURCES = [
    {"file": f"piper_tts-{PIPER_VERSION}.tar.gz", "sha256": "1934ffb206587cf19503dfb3f80d9ff6d85504bce28c452cbd7c04dceab15f6c",
     "url": f"https://files.pythonhosted.org/packages/source/p/piper-tts/piper_tts-{PIPER_VERSION}.tar.gz",
     "what": "sdist PyPI di piper-tts 1.9.0 (stesso hash pubblicato da PyPI) / piper-tts 1.9.0 PyPI sdist"},
    {"file": f"piper1-gpl-v{PIPER_VERSION}.tar.gz", "sha256": "191c2d9c3d58887f20c68cb42669098852c295d57a1b6c9858dbf028dc6296c8",
     "url": f"https://github.com/OHF-Voice/piper1-gpl/archive/refs/tags/v{PIPER_VERSION}.tar.gz",
     "what": f"tag v{PIPER_VERSION} = commit {PIPER_COMMIT}, con gli script di build dei wheel (.github/workflows) / "
             f"tag v{PIPER_VERSION} with the wheel build scripts"},
    {"file": f"espeak-ng-{ESPEAK_COMMIT[:12]}.tar.gz", "sha256": "7d8ebd78201923a443245362a928999977d1721c3eeba596eafc6ea8db7e243c",
     "url": f"https://github.com/espeak-ng/espeak-ng/archive/{ESPEAK_COMMIT}.tar.gz",
     "what": f"espeak-ng al commit {ESPEAK_COMMIT} (GIT_TAG di CMakeLists.txt) / espeak-ng at the pinned commit"},
]
PIPER_DEPS = ("onnxruntime", "pathvalidate")      # Requires-Dist di piper-tts senza extra
LICENSE_NAMES = ("COPYING", "LICENSE", "NOTICE", "AUTHORS")
PERSONAL_ONLY, FOR_OTHERS = "SOLO-USO-PERSONALE.txt", "PER-TERZI.txt"


def lock_version(lock_text: str, name: str) -> str | None:
    """Versione fissata nel lock per un pacchetto (None se manca)."""
    norm = name.lower().replace("_", "-")
    for req, _marker, _hashes in lock_entries(lock_text):
        n, sep, v = req.partition("==")
        if sep and n.strip().lower().replace("_", "-") == norm:
            return v.strip()
    return None


def fetch_gpl_sources(dest: Path, local: Path | None = None, fetch=urllib.request.urlopen) -> list[str]:
    """Mette in dest i tre archivi sorgente con SHA-256 fissato: già presenti e giusti → restano; poi dalla cartella
    local (--sorgenti), altrimenti li scarica. Un file con hash diverso non entra mai. Ritorna gli errori ([] = tutto ok)."""
    dest.mkdir(parents=True, exist_ok=True)
    errors = []
    for src in GPL_SOURCES:
        out = dest / src["file"]
        if out.is_file() and sha256(out) == src["sha256"]:
            continue
        tmp = out.with_name(out.name + ".part")
        try:
            if local is not None and (local / src["file"]).is_file():
                shutil.copyfile(local / src["file"], tmp)
            elif fetch is not None:
                print(f"  scarico {src['file']}…")
                with fetch(src["url"], timeout=600) as r, tmp.open("wb") as f:
                    shutil.copyfileobj(r, f, 1 << 20)
            else:
                errors.append(f"{src['file']}: manca (né nella chiavetta né in --sorgenti)")
                continue
        except (OSError, ValueError) as e:
            tmp.unlink(missing_ok=True)
            errors.append(f"{src['file']}: non ottenuto ({type(e).__name__}: {e})")
            continue
        if sha256(tmp) != src["sha256"]:
            tmp.unlink(missing_ok=True)
            errors.append(f"{src['file']}: SHA-256 diverso da quello fissato, scartato")
            continue
        os.replace(tmp, out)
    return errors


def _tar_text(path: Path, member: str) -> str:
    with tarfile.open(path) as tf:
        f = tf.extractfile(member)
        if f is None:
            raise KeyError(member)
        return f.read().decode("utf-8", "replace")


def check_gpl_sources(dest: Path) -> list[str]:
    """Controlli sul contenuto: hash, sdist che punta a quel commit di espeak-ng, archivio espeak-ng di quel commit."""
    problems = [f"{s['file']}: manca o SHA-256 diverso" for s in GPL_SOURCES
                if not (dest / s["file"]).is_file() or sha256(dest / s["file"]) != s["sha256"]]
    if problems:
        return problems
    sdist, tag, espeak = (dest / s["file"] for s in GPL_SOURCES)
    try:
        for arch, top in ((sdist, f"piper_tts-{PIPER_VERSION}"), (tag, f"piper1-gpl-{PIPER_VERSION}")):
            if f"GIT_TAG {ESPEAK_COMMIT}" not in _tar_text(arch, f"{top}/CMakeLists.txt"):
                problems.append(f"{arch.name}: CMakeLists.txt non fissa espeak-ng a {ESPEAK_COMMIT[:12]}")
        if not _tar_text(espeak, f"espeak-ng-{ESPEAK_COMMIT}/COPYING").strip():
            problems.append(f"{espeak.name}: COPYING vuoto")
    except (OSError, KeyError, tarfile.TarError) as e:
        problems.append(f"archivio illeggibile o incompleto: {type(e).__name__}: {e}")
    return problems


def _wheel_license(whl: Path) -> str:
    import zipfile
    try:
        with zipfile.ZipFile(whl) as z:
            meta = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
            lines = z.read(meta).decode("utf-8", "replace").split("\n\n", 1)[0].splitlines()
    except (OSError, StopIteration, zipfile.BadZipFile):
        return "non letta / not read"
    for key in ("License-Expression: ", "License: "):
        vals = [ln[len(key):].strip() for ln in lines if ln.startswith(key)]
        if vals and vals[0] and len(vals[0]) < 120:
            return vals[0]
    cls = [ln.rsplit("::", 1)[-1].strip() for ln in lines if ln.startswith("Classifier: License ::")]
    return ", ".join(cls) or "non dichiarata nei metadati / not declared in metadata"


def write_gpl_notes(dest: Path, wheels: Path) -> int:
    """Licenze estratte dagli archivi, mappa binari ↔ sorgenti ↔ dipendenze (IT + EN) e SHA256SUMS. Ritorna i wheel mappati."""
    lic = dest / "licenze"
    if lic.exists():
        shutil.rmtree(lic)
    for s in GPL_SOURCES:
        with tarfile.open(dest / s["file"]) as tf:
            for m in tf.getmembers():
                base = m.name.rsplit("/", 1)[-1]
                if m.isfile() and m.size < 2 * 2**20 and base.upper().startswith(LICENSE_NAMES) and ".." not in m.name.split("/"):
                    out = lic / s["file"].removesuffix(".tar.gz") / m.name.split("/", 1)[-1].replace("/", "__")
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(tf.extractfile(m).read())
    piper = sorted(wheels.glob(f"piper_tts-{PIPER_VERSION}-*.whl"))
    deps = {d: sorted(w for w in wheels.glob("*.whl") if w.name.split("-")[0].lower() == d) for d in PIPER_DEPS}
    rows = ["MAPPA BINARI ↔ SORGENTI ↔ DIPENDENZE / BINARY ↔ SOURCE ↔ DEPENDENCY MAP", "",
            f"piper-tts {PIPER_VERSION} — GPL-3.0-or-later — https://github.com/OHF-Voice/piper1-gpl",
            "Binari sulla chiavetta / Binaries on this stick (wheels/):"]
    rows += [f"  {w.name}  sha256 {sha256(w)}" for w in piper] or ["  (nessuno / none)"]
    rows += ["", "Contengono / They contain: piper_tts/espeakbridge (C, linkato con / linked with espeak-ng) e/and "
             "piper_tts/espeak-ng-data.", f"Costruiti da / Built from: OHF-Voice/piper1-gpl commit {PIPER_COMMIT} "
             f"(tag v{PIPER_VERSION}; attestazione PyPI / PyPI attestation: publish.yml).", "",
             "Sorgente corrispondente in questa cartella / Corresponding Source in this folder:"]
    rows += [f"  {s['file']}  sha256 {s['sha256']}\n    {s['what']}\n    origine / origin: {s['url']}" for s in GPL_SOURCES]
    rows += ["", "Come si ricostruisce / How it is built: CMakeLists.txt (ExternalProject espeak-ng, GIT_TAG "
             f"{ESPEAK_COMMIT}, patch inline) e/and .github/workflows/ del tag.",
             "", "Dipendenze a runtime (pacchetti separati, non GPL) / Runtime dependencies (separate packages, not GPL):"]
    for d, ws in deps.items():
        rows += [f"  {d}: " + (", ".join(f"{w.name} [{_wheel_license(w)}]" for w in ws) if ws else "(nessun wheel / no wheel)")]
    rows += ["", "Licenze / Licenses: licenze/ (estratte dagli archivi / extracted from the archives).",
             "Testo GPL-3.0 / GPL-3.0 text: licenze/*/COPYING.", "Claude Code NON è su questa chiavetta / is NOT on this stick."]
    (dest / "MAPPA-SORGENTI.txt").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    files = sorted(p for p in dest.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (dest / "SHA256SUMS").write_text("".join(f"{sha256(p)}  {p.relative_to(dest).as_posix()}\n" for p in files),
                                     encoding="utf-8", newline="\n")
    return len(piper)


def third_party_blockers(root: Path, lock_text: str) -> list[str]:
    """Cosa impedisce di dare questa chiavetta ad altri, PRIMA di scrivere qualcosa."""
    out = []
    if (root / "claude").exists():
        out.append("c'è la cartella claude/ (Claude Code, da una build vecchia): non va ridistribuito, toglila tu")
    for name in ("vault", "chiavi.vault", "casa.json"):
        if (root / name).exists():
            out.append(f"c'è {name}: dati personali, toglilo tu (la chiavetta per altri parte vuota)")
    v = lock_version(lock_text, "piper-tts")
    if v != PIPER_VERSION:
        out.append(f"il lock fissa piper-tts {v or '(assente)'}, i sorgenti verificati sono della {PIPER_VERSION}")
    return out


def export_public_app(dest: Path, project: Path = PROJECT) -> str:
    """App per una chiavetta data ad altri: la copia PUBBLICA (pubblico/esporta.py) se questo è il repository privato,
    altrimenti HEAD del repository (già pubblico)."""
    tool = project / "pubblico" / "esporta.py"
    if not tool.is_file():
        return export_app(dest)
    import importlib.util
    import tempfile
    spec = importlib.util.spec_from_file_location("vabs_esporta", tool)
    ex = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ex)
    with tempfile.TemporaryDirectory(prefix="vabs-usb-app-") as tmp:
        code = ex.build(Path(tmp) / "app", out=lambda m: print("    " + m))
        if code != 0:
            raise RuntimeError(f"esportazione pubblica non riuscita (codice {code}): nessuna app per terzi")
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(Path(tmp) / "app", dest)
    rev = subprocess.run(["git", "-C", str(project), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    return f"{rev} (copia pubblica)"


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


def _option(argv: list[str], name: str) -> tuple[list[str], str | None]:
    if name not in argv:
        return argv, None
    k = argv.index(name)
    if k + 1 >= len(argv):
        raise ValueError(f"{name} vuole una cartella")
    return argv[:k] + argv[k + 2:], argv[k + 1]


def main(argv: list[str]) -> int:
    with_mac, for_others = "--no-mac" not in argv, "--per-terzi" in argv
    plats = {k: v for k, v in PLATFORMS.items() if with_mac or k not in MAC_WHEELS}
    if "--verifica-lock" in argv:
        failed = verify_lock(PROJECT / "requirements.lock", plats)
        print("✓ lock installabile ovunque" if not failed else f"✗ lock non installabile per: {', '.join(failed)}")
        return 1 if failed else 0
    if "--no-claude" in argv:
        print("  (--no-claude non serve più: Claude Code non va mai sulla chiavetta)")
    try:
        argv, local_src = _option([a for a in argv if a not in ("--no-claude", "--no-mac", "--per-terzi")], "--sorgenti")
    except ValueError as e:
        print(f"✗ {e}")
        return 2
    if len(argv) != 1:
        print(__doc__)
        return 2
    target = Path(argv[0]).expanduser().resolve()
    if not target.is_dir():
        print(f"✗ {target} non esiste (la chiavetta è montata?)")
        return 2
    root = target / "vabs-usb"
    lock_path = PROJECT / "requirements.lock"
    if for_others:
        blockers = third_party_blockers(root, lock_path.read_text(encoding="utf-8") if lock_path.is_file() else "")
        if blockers:
            print("✗ chiavetta per altri NON preparata (nessun file scritto):\n" + "\n".join(f"  - {b}" for b in blockers))
            return 4
    root.mkdir(exist_ok=True)
    print(f"→ {root}" + ("  [per altri]" if for_others else "  [uso personale]"))
    for stale in (PERSONAL_ONLY, FOR_OTHERS):      # lo stato si riscrive solo alla fine, se tutto è andato bene
        (root / stale).unlink(missing_ok=True)
    if for_others:
        print("  sorgenti GPL (piper-tts + espeak-ng)…")
        errs = fetch_gpl_sources(root / GPL_DIR, Path(local_src).expanduser() if local_src else None)
        problems = errs or check_gpl_sources(root / GPL_DIR)
        if problems:
            print("✗ sorgenti GPL incompleti o non verificati: la chiavetta NON si può dare ad altri.\n"
                  + "\n".join(f"  - {e}" for e in problems)
                  + "\n  Per uso personale rilancia senza --per-terzi.")
            return 4
    rev = export_public_app(root / "app") if for_others else export_app(root / "app")
    print(f"  app: commit {rev}")
    if not for_others:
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
    try:
        failed = download_wheels(root / "wheels", root / "app" / "requirements.txt", plats, lock=root / "app" / "requirements.lock")
    except start.LockError as e:
        print(f"✗ {e}")
        return 3
    if for_others:
        n_piper = write_gpl_notes(root / GPL_DIR, root / "wheels")
        if n_piper == 0:
            print("✗ nessun wheel di piper-tts trovato in wheels/: mappa sorgenti incompleta, chiavetta NON per altri")
            return 4
        (root / FOR_OTHERS).write_text(
            "Chiavetta preparata per altri / Stick prepared for other people\n"
            f"Sorgente corrispondente GPL in {GPL_DIR}/ (piper-tts {PIPER_VERSION}, espeak-ng {ESPEAK_COMMIT}),\n"
            f"verificato con SHA-256 fissati; {n_piper} wheel di piper-tts mappati in {GPL_DIR}/MAPPA-SORGENTI.txt.\n"
            "Controlli automatici, non una certificazione legale / Automatic checks, not a legal certification.\n"
            "Niente Claude Code, chiavi, vault o dati del PC di chi l'ha preparata.\n", encoding="utf-8", newline="\n")
    else:
        (root / PERSONAL_ONLY).write_text(
            "Chiavetta PERSONALE: non darla ad altri / PERSONAL stick: do not give it to other people.\n"
            "Contiene pacchetti GPL (piper-tts) senza il loro sorgente e può contenere vault, chiavi cifrate e l'impronta del\n"
            "tuo PC. Per una chiavetta da dare ad altri: build_usb.py --per-terzi.\n", encoding="utf-8", newline="\n")
    n = start.write_manifest(root)
    print(f"  manifesto: {start.MANIFEST} con {n} file (SHA-256; start.py lo controlla prima di installare)")
    size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) / 2**20
    print(f"✓ chiavetta pronta ({size:.0f} MB, {'per altri' if for_others else 'solo uso personale'})."
          + (f" Pacchetti mancanti per: {', '.join(failed)} (lì servirà --online)." if failed else ""))
    if not for_others and not (root / "chiavi.vault").exists():
        print(f"  Ora cifra le chiavi:  ./vabs.sh --vault-create {root / 'chiavi.vault'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
