"""
vabs/attachments.py — allegati dalla chat web (solo admin, dispositivo fidato).

Il file va in <cartella di lavoro>/allegati/, mai altrove: nome ripulito (niente percorsi), niente file di segreti
(.env, chiavi), dimensione massima, mai eseguibile (0600), mai sovrascrive. L'agente poi lo legge con gli strumenti
normali (read_file / view_image / analyze_video), che passano dalla guardia e dal sanitizer come ogni altro file.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

MAX_BYTES = 10 * 1024 * 1024
DIR_NAME = "allegati"
_DENY_NAMES = re.compile(r"^(\.env.*|id_(rsa|ed25519|ecdsa)|.*\.(pem|key|p12|pfx|kdbx)|authorized_keys|\.netrc|\.npmrc)$", re.I)
_DENY_EXT = {".exe", ".bat", ".cmd", ".com", ".scr", ".msi", ".ps1", ".sh", ".dll", ".so", ".apk", ".jar", ".desktop"}


def safe_name(raw: str) -> str:
    """Solo il nome finale, caratteri sicuri, max 80; stringa vuota se non utilizzabile."""
    name = os.path.basename(str(raw or "").replace("\\", "/")).strip().strip(".")
    name = re.sub(r"[^\w.\- ()]", "_", name, flags=re.U).strip()
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    stem = stem[:70] or "file"
    return f"{stem}.{ext[:10]}" if ext else stem


def chat_dir(chat_id: str) -> str:
    """Sottocartella della chat: allegati/<id>/ (id ripulito; senza id: allegati/ e basta)."""
    cid = re.sub(r"[^A-Za-z0-9_-]", "", str(chat_id or ""))[:64]
    return f"{DIR_NAME}/{cid}" if cid else DIR_NAME


def save(workdir: Path, raw_name: str, data: bytes, chat_id: str = "") -> tuple[bool, str]:
    """(ok, percorso relativo alla cartella di lavoro | motivo del rifiuto). Ogni chat ha la sua sottocartella."""
    name = safe_name(raw_name)
    if not name or not data:
        return False, "file vuoto o nome non valido"
    if len(data) > MAX_BYTES:
        return False, f"file troppo grande (massimo {MAX_BYTES // (1024 * 1024)} MB)"
    orig = os.path.basename(str(raw_name or "").replace("\\", "/")).strip()   # il nome PRIMA di togliere i punti (.env)
    if _DENY_NAMES.match(name) or _DENY_NAMES.match(orig) or Path(name).suffix.lower() in _DENY_EXT:
        return False, "tipo di file non ammesso (segreti ed eseguibili si rifiutano)"
    rel = chat_dir(chat_id)
    d = Path(workdir) / rel
    d.mkdir(parents=True, exist_ok=True)
    target = d / name
    if target.exists():
        target = d / f"{target.stem}-{time.strftime('%H%M%S')}{target.suffix}"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return True, f"{rel}/{target.name}"


# ── prendere il file dal PC (cartelle dell'utente) ──────────────────────────────────────────────────
ROOT_NAMES = ("Scrivania", "Documenti", "Scaricati", "Immagini", "Video", "Musica")   # cartelle in italiano (mai Desktop/Documents)


def roots() -> list[Path]:
    return [p for p in (Path.home() / n for n in ROOT_NAMES) if p.is_dir()]


def resolve_in_roots(rel: str) -> Path | None:
    """«Scrivania/sotto/file.txt» → percorso VERO, solo dentro le cartelle dell'utente: niente «..», file/cartelle nascosti
    (.ssh, .env…) né collegamenti che escono dalla cartella."""
    parts = [x for x in str(rel or "").replace("\\", "/").split("/") if x]
    if not parts or parts[0] not in ROOT_NAMES or any(x.startswith(".") or x == ".." for x in parts):
        return None
    root = (Path.home() / parts[0]).resolve()
    p = root.joinpath(*parts[1:]).resolve()
    return p if (p == root or root in p.parents) and p.exists() else None


def listing(rel: str = "") -> dict:
    """Elenco di una cartella (cartelle prima, max 300 voci, niente nascosti). rel vuoto = le cartelle dell'utente."""
    if not rel:
        return {"path": "", "items": [{"name": r.name, "dir": True, "size": 0} for r in roots()]}
    d = resolve_in_roots(rel)
    if d is None or not d.is_dir():
        return {"error": "cartella non disponibile"}
    items = []
    for e in sorted(d.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
        if e.name.startswith("."):
            continue
        try:
            items.append({"name": e.name, "dir": e.is_dir(), "size": 0 if e.is_dir() else e.stat().st_size})
        except OSError:
            continue
        if len(items) >= 300:
            break
    return {"path": rel.strip("/"), "items": items}


def copy_file(workdir: Path, src: Path, chat_id: str = "") -> tuple[bool, str]:
    """Copia un file del PC in allegati/ (stesse regole di save). Controlla la dimensione PRIMA di leggerlo."""
    try:
        if not src.is_file():
            return False, "non è un file"
        if src.stat().st_size > MAX_BYTES:
            return False, f"file troppo grande (massimo {MAX_BYTES // (1024 * 1024)} MB)"
        return save(workdir, src.name, src.read_bytes(), chat_id)
    except OSError as e:
        return False, f"lettura non riuscita: {e.strerror or e}"


def recent(n: int = 12) -> list[Path]:
    """I file più recenti (un livello) delle cartelle dell'utente: l'elenco numerato di /allega."""
    found: list[tuple[float, Path]] = []
    for r in roots():
        try:
            for e in r.iterdir():
                if e.is_file() and not e.name.startswith("."):
                    found.append((e.stat().st_mtime, e))
        except OSError:
            continue
    return [p for _, p in sorted(found, reverse=True)[:n]]


# ── scaricare un file del PC sul dispositivo che lo chiede ──────────────────────────────────────────────
MAX_DOWNLOAD = 50 * 1024 * 1024


def find_files(query: str, limit: int = 10) -> list[str]:
    """Cerca per NOME (tutte le parole, senza maiuscole) nelle cartelle dell'utente, fino a 4 livelli; percorsi «Cartella/sotto/file»."""
    toks = [t for t in re.split(r"\s+", str(query or "").lower().strip()) if t]
    if not toks:
        return []
    out: list[tuple[float, str]] = []
    seen = 0
    for r in roots():
        stack = [(r, 0)]
        while stack and seen < 30000:
            d, depth = stack.pop()
            try:
                entries = list(d.iterdir())
            except OSError:
                continue
            for e in entries:
                seen += 1
                if e.name.startswith("."):
                    continue
                try:
                    if e.is_dir() and not e.is_symlink():
                        if depth < 3:
                            stack.append((e, depth + 1))
                    elif e.is_file() and all(t in e.name.lower() for t in toks):
                        out.append((e.stat().st_mtime, f"{r.name}/{e.relative_to(r).as_posix()}"))
                except OSError:
                    continue
    return [p for _, p in sorted(out, reverse=True)[:limit]]


def downloadable(rel: str, limit: int = MAX_DOWNLOAD) -> Path | None:
    """File scaricabile: solo dentro le cartelle dell'utente, file vero, dimensione entro il limite."""
    p = resolve_in_roots(rel)
    try:
        return p if p is not None and p.is_file() and p.stat().st_size <= limit else None
    except OSError:
        return None


SRC_LIMIT = 500 * 1024 * 1024   # un singolo file sorgente (si comprime in zip)
ZIP_LIMIT = 200 * 1024 * 1024   # il pacchetto finale
MAX_FILES = 20


def plan_download(rels: list[str]) -> tuple[bool, str, list[Path]]:
    """(ok, nome da mostrare | motivo, file). Un solo file entro 50 MB = il file; più file o uno grande = uno ZIP."""
    rels = [r for r in rels if r][:MAX_FILES]
    if not rels:
        return False, "nessun file indicato", []
    files: list[Path] = []
    for r in rels:
        f = downloadable(r, SRC_LIMIT)
        if f is None:
            return False, f"file non disponibile: {r} (fuori dalle cartelle dell'utente, nascosto o più grande di 500 MB)", []
        files.append(f)
    if len(files) == 1 and files[0].stat().st_size <= MAX_DOWNLOAD:
        return True, files[0].name, files
    return True, (f"{files[0].stem}.zip" if len(files) == 1 else f"vabs-{len(files)}-file.zip"), files


def build_download(rels: list[str]) -> tuple[bool, str, bytes]:
    """(ok, nome | motivo, contenuto). ZIP compresso in un file temporaneo, tetto 200 MB."""
    ok, name, files = plan_download(rels)
    if not ok:
        return False, name, b""
    if not name.endswith(".zip"):
        return True, name, files[0].read_bytes()
    import tempfile
    import zipfile
    with tempfile.TemporaryFile() as tmp:
        used: set[str] = set()
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                n, i = f.name, 1
                while n in used:
                    n, i = f"{f.stem}-{i}{f.suffix}", i + 1
                used.add(n)
                z.write(f, n)
        size = tmp.tell()
        if size > ZIP_LIMIT:
            return False, "il pacchetto compresso supera 200 MB: scegli meno file", b""
        tmp.seek(0)
        return True, name, tmp.read()


def dest_dir(rel: str) -> Path | None:
    """Cartella di destinazione per «copia fuori»: SOLO dentro le cartelle dell'utente (Documenti, Scrivania…), anche nuove
    sottocartelle; mai «..», nascoste, collegamenti che escono."""
    parts = [x for x in str(rel or "").replace("\\", "/").split("/") if x]
    if not parts or parts[0] not in ROOT_NAMES or any(x.startswith(".") or x == ".." for x in parts):
        return None
    root = (Path.home() / parts[0]).resolve()
    d = root.joinpath(*parts[1:])
    cur = root
    for x in parts[1:]:   # il pezzo che esiste già non deve uscire dalla cartella (collegamenti)
        cur = cur / x
        if cur.exists() and root not in cur.resolve().parents and cur.resolve() != root:
            return None
    return d if root.is_dir() else None


def export_copy(src: Path, dest_rel: str) -> tuple[bool, str]:
    """Copia src (già controllato dalla guardia) in una cartella dell'utente; mai sovrascrive. (ok, percorso|motivo)."""
    d = dest_dir(dest_rel)
    if d is None:
        return False, "destinazione non ammessa: solo Scrivania, Documenti, Scaricati, Immagini, Video, Musica (e loro sottocartelle)"
    if not src.is_file() or src.stat().st_size > MAX_DOWNLOAD:
        return False, "file non valido o più grande di 50 MB"
    d.mkdir(parents=True, exist_ok=True)
    target = d / src.name
    if target.exists():
        target = d / f"{src.stem}-{time.strftime('%H%M%S')}{src.suffix}"
    import shutil
    shutil.copyfile(src, target)
    return True, f"{target.parent.relative_to(Path.home().resolve()).as_posix()}/{target.name}"
