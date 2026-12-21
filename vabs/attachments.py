"""
vabs/attachments.py — allegati dalla chat web (solo admin, dispositivo fidato).

Il file va in <cartella di lavoro>/allegati/, mai altrove: nome ripulito (niente percorsi), niente file di segreti
(.env, chiavi), dimensione massima, mai eseguibile (0600), mai sovrascrive. L'agente poi lo legge con gli strumenti
normali (read_file / view_image / analyze_video), che passano dalla guardia e dal sanitizer come ogni altro file.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path
from typing import Any

MAX_BYTES = 10 * 1024 * 1024
DIR_NAME = "allegati"
_DENY_NAMES = re.compile(r"^(\.env.*|id_(rsa|ed25519|ecdsa)|.*\.(pem|key|p12|pfx|kdbx)|authorized_keys|\.netrc|\.npmrc)$", re.I)
_DENY_EXT = {".exe", ".bat", ".cmd", ".com", ".scr", ".msi", ".ps1", ".sh", ".dll", ".so", ".apk", ".jar", ".desktop",
             ".lnk", ".reg", ".vbs", ".vbe", ".jse", ".wsf", ".hta", ".msc", ".command", ".pkg", ".dmg", ".app", ".scpt"}


_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe_name(raw: str) -> str:
    """Solo il nome finale, caratteri sicuri, max 80; stringa vuota se non utilizzabile."""
    name = os.path.basename(str(raw or "").replace("\\", "/")).strip().strip(".")
    name = re.sub(r"[^\w.\- ()]", "_", name, flags=re.U).strip()
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    stem = stem[:70] or "file"
    if stem.upper() in _WIN_RESERVED:   # su Windows «CON», «NUL»… sono dispositivi, non file
        stem = "_" + stem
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
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return True, f"{rel}/{target.name}"


# ── prendere il file dal PC (cartelle dell'utente) ──────────────────────────────────────────────────
ROOT_NAMES = ("Scrivania", "Documenti", "Scaricati", "Immagini", "Video", "Musica")   # nomi CANONICI nei percorsi (stabili per app, API, test)
_EN_NAMES = ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music")        # gli stessi, in inglese (Mac/Windows/Linux inglese)
_XDG_KEYS = ("DESKTOP", "DOCUMENTS", "DOWNLOAD", "PICTURES", "VIDEOS", "MUSIC")
_KNOWN_FOLDER_IDS = ("B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "FDD39AD0-238F-46AF-ADB4-6C85480369C7", "374DE290-123F-4565-9164-39C4925E467B",
                     "33E28130-4E1E-4676-835A-98395C3BC3BB", "18989B1D-99B5-455B-841C-AB7C74E4DDFC", "4BD8D571-6D19-48D3-BE97-422220080E43")
_ALIAS = {**{n.lower(): ROOT_NAMES[i] for i, n in enumerate(_EN_NAMES)}, **{n.lower(): n for n in ROOT_NAMES}, "movies": "Video"}
_JUNK = {"desktop.ini", "thumbs.db"}   # file di sistema di Windows: mai nei risultati (.DS_Store e simili iniziano già con «.»)


def _os() -> str:
    """«win» | «mac» | «linux» (le prove lo sostituiscono per simulare gli altri sistemi)."""
    return "win" if os.name == "nt" else ("mac" if sys.platform == "darwin" else "linux")


def canon_of(name: str) -> str | None:
    """«Downloads» / «scaricati» / «Scaricati» → «Scaricati»; altro → None."""
    return _ALIAS.get(str(name or "").strip().lower())


def _xdg_dirs(home: Path) -> dict[int, Path]:
    """Linux: le cartelle VERE scelte dal sistema (~/.config/user-dirs.dirs): funzionano in italiano, inglese e ogni altra lingua."""
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "user-dirs.dirs"
    out: dict[int, Path] = {}
    try:
        text = cfg.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for m in re.finditer(r'^XDG_([A-Z]+)_DIR="?([^"\n]*)"?\s*$', text, re.M):
        if m.group(1) in _XDG_KEYS:
            raw = m.group(2).replace("$HOME", str(home)).replace("${HOME}", str(home))
            out[_XDG_KEYS.index(m.group(1))] = Path(raw)
    return out


def _known_folder(i: int) -> Path | None:
    """Windows: la cartella VERA (anche se spostata su OneDrive o su un altro disco) da SHGetKnownFolderPath."""
    try:
        import ctypes
        import uuid
        g = uuid.UUID(_KNOWN_FOLDER_IDS[i])
        guid = (ctypes.c_byte * 16).from_buffer_copy(g.bytes_le)
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0:   # type: ignore[attr-defined]
            return None
        path = Path(out.value or "")
        ctypes.windll.ole32.CoTaskMemFree(out)   # type: ignore[attr-defined]
        return path
    except Exception:  # noqa: BLE001 - nel dubbio si ripiega sui nomi standard
        return None


def real_dirs() -> dict[str, Path]:
    """nome canonico → cartella VERA dell'utente su questo sistema (solo quelle che esistono, mai la home stessa né la radice)."""
    home = Path.home()
    osn = _os()
    xdg = _xdg_dirs(home) if osn == "linux" else {}
    out: dict[str, Path] = {}
    for i, canon in enumerate(ROOT_NAMES):
        cands: list[Path] = []
        if osn == "linux" and i in xdg:
            cands.append(xdg[i])
        if osn == "win":
            kf = _known_folder(i)
            if kf is not None:
                cands.append(kf)
            for base in [home, *sorted(home.glob("OneDrive*"))]:
                cands += [base / _EN_NAMES[i], base / canon]
        else:
            cands += [home / _EN_NAMES[i], home / canon] + ([home / "Movies"] if i == 4 else [])
            if osn == "linux":
                cands = [c for c in cands if c.name == canon] + [c for c in cands if c.name != canon]   # sul PC italiano vincono i nomi italiani
        for c in cands:
            try:
                if c.is_dir() and c.resolve() != home.resolve() and c.resolve().parent != c.resolve():
                    out[canon] = c
                    break
            except OSError:
                continue
    return out


def roots() -> list[Path]:
    return list(real_dirs().values())


def _label(canon: str) -> str:
    """Nome mostrato nell'elenco: italiano o inglese, come l'interfaccia."""
    try:
        from . import i18n
        if i18n.lang() == "en":
            return _EN_NAMES[ROOT_NAMES.index(canon)]
    except Exception:  # noqa: BLE001
        pass
    return canon


def _clean(parts: list[str]) -> bool:
    """Nessun pezzo nascosto, «..», con «:» (unità, flussi alternativi di Windows) o con caratteri di controllo."""
    return all(not (x.startswith(".") or x == ".." or ":" in x or any(ord(c) < 32 for c in x)) for x in parts)


def resolve_in_roots(rel: str) -> Path | None:
    """«Scrivania/sotto/file.txt» (o «Desktop/…») → percorso VERO, solo dentro le cartelle dell'utente: niente «..», file/cartelle
    nascosti (.ssh, .env…), unità o flussi di Windows, né collegamenti che escono dalla cartella."""
    parts = [x for x in str(rel or "").replace("\\", "/").split("/") if x]
    canon = canon_of(parts[0]) if parts else None
    root0 = real_dirs().get(canon or "")
    if not parts or root0 is None or not _clean(parts):
        return None
    root = root0.resolve()
    p = root.joinpath(*parts[1:]).resolve()
    return p if (p == root or root in p.parents) and p.exists() else None


def listing(rel: str = "") -> dict:
    """Elenco di una cartella (cartelle prima, max 300 voci, niente nascosti). rel vuoto = le cartelle dell'utente."""
    if not rel:
        return {"path": "", "items": [{"name": _label(c), "dir": True, "size": 0} for c in real_dirs()]}
    d = resolve_in_roots(rel)
    if d is None or not d.is_dir():
        return {"error": "cartella non disponibile"}
    items = []
    for e in sorted(d.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
        if e.name.startswith(".") or e.name.lower() in _JUNK:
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
                if e.is_file() and not e.name.startswith(".") and e.name.lower() not in _JUNK:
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
    for canon, r in real_dirs().items():
        stack = [(r, 0)]
        while stack and seen < 30000:
            d, depth = stack.pop()
            try:
                entries = list(d.iterdir())
            except OSError:
                continue
            for e in entries:
                seen += 1
                if e.name.startswith(".") or e.name.lower() in _JUNK:
                    continue
                try:
                    if e.is_dir() and not e.is_symlink():
                        if depth < 3:
                            stack.append((e, depth + 1))
                    elif e.is_file() and all(t in e.name.lower() for t in toks):
                        out.append((e.stat().st_mtime, f"{canon}/{e.relative_to(r).as_posix()}"))
                except OSError:
                    continue
    return [p for _, p in sorted(out, reverse=True)[:limit]]


def find_candidates(query: str, limit: int = 5) -> list[tuple[str, float]]:
    """candidati TOLLERANTI per un nome parziale, un percorso quasi giusto o senza estensione: si usa solo l'ultimo
    componente, si spezza su spazi/_/-/. e si cerca (senza maiuscole) nelle cartelle dell'utente. [(percorso relativo, mtime)],
    dal più recente, max `limit`. Mai file nascosti/di sistema (find_files). La cartella di lavoro NON è inclusa: da lì non si scarica."""
    base = re.split(r"[\\/]", str(query or "").strip().strip("\"'"))[-1]
    toks = [t for t in re.split(r"[\s_.\-]+", base.lower()) if t]
    out: list[tuple[str, float]] = []
    while toks and not out:
        for rel in find_files(" ".join(toks), 50):
            p = resolve_in_roots(rel)
            try:
                if p is not None and p.is_file():
                    out.append((rel, p.stat().st_mtime))
            except OSError:
                continue
        toks = toks[:-1] if len(toks) > 1 and not out and len(toks[-1]) <= 4 else []   # «relazione pdf» → «relazione»
    return sorted(out, key=lambda x: -x[1])[:max(1, limit)]


_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


def normalize_rel(s: str) -> str:
    """/178: i modelli passano anche «/home/utente/Scaricati/x.pdf», «/Users/utente/Downloads/x», «C:\\Users\\utente\\Downloads\\x»,
    «~/Scaricati/x» o «downloads/x»: tutto → «Scaricati/x». Un percorso fuori dalle cartelle dell'utente resta com'è (poi lo
    rifiuta resolve_in_roots)."""
    s = str(s or "").strip().strip("\"'")
    if s.startswith("~"):
        s = str(Path.home()) + s[1:]
    if s.startswith(("/", "\\")) or _DRIVE.match(s):
        try:
            full = Path(s).resolve() if (os.name == "nt" or s.startswith("/")) else None
        except OSError:
            full = None
        if full is not None:
            for canon, root in real_dirs().items():
                try:
                    parts = full.relative_to(root.resolve()).parts
                except (ValueError, OSError):
                    continue
                return "/".join((canon, *parts))
        return s
    parts = [x for x in s.replace("\\", "/").split("/") if x]
    if not parts:
        return s
    return "/".join([canon_of(parts[0]) or parts[0], *parts[1:]])


def newest(folder: str = "", n: int = 1) -> list[str] | None:
    """i N file PIÙ RECENTI (un livello) di una cartella dell'utente («Scaricati»/«Downloads»), o di tutte se folder è vuoto.
    Percorsi «Cartella/file», dal più nuovo. None = cartella non ammessa. Mai file nascosti o di sistema."""
    n = max(1, min(int(n or 1), MAX_FILES))
    if not folder:
        out = []
        for p in recent(n):
            for canon, r in real_dirs().items():
                if p.parent == r:
                    out.append(f"{canon}/{p.name}")
        return out
    rel = normalize_rel(folder).rstrip("/")
    d = resolve_in_roots(rel)
    if d is None or not d.is_dir():
        return None
    found: list[tuple[float, str]] = []
    try:
        for e in d.iterdir():
            if e.is_file() and not e.name.startswith(".") and e.name.lower() not in _JUNK and not e.is_symlink():
                found.append((e.stat().st_mtime, f"{rel}/{e.name}"))
    except OSError:
        return None
    return [r for _, r in sorted(found, reverse=True)[:n]]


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
ZIP_SRC_TOTAL = 1024 * 1024 * 1024   # somma dei file da comprimere: oltre, nemmeno si comincia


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


def open_download(rels: list[str]) -> tuple[bool, str, Any, int]:
    """(ok, nome | motivo, file aperto in lettura, dimensione). Streaming: il chiamante legge a blocchi e chiude. ZIP compresso in un file
    temporaneo (mai in RAM), tetto 200 MB."""
    ok, name, files = plan_download(rels)
    if not ok:
        return False, name, None, 0
    if not name.endswith(".zip"):
        fh = open(files[0], "rb")
        return True, name, fh, os.fstat(fh.fileno()).st_size
    import tempfile
    import zipfile
    if sum(f.stat().st_size for f in files) > ZIP_SRC_TOTAL:
        return False, "i file scelti sono troppo grandi insieme: scegline meno", None, 0
    tmp = tempfile.TemporaryFile()
    try:
        used: set[str] = set()
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                n, i = f.name, 1
                while n in used:
                    n, i = f"{f.stem}-{i}{f.suffix}", i + 1
                used.add(n)
                z.write(f, n)
                if tmp.tell() > ZIP_LIMIT:   # ci si ferma appena il pacchetto supera il tetto (non a compressione finita)
                    break
        size = tmp.tell()
        if size > ZIP_LIMIT:
            tmp.close()
            return False, "il pacchetto compresso supera 200 MB: scegli meno file", None, 0
        tmp.seek(0)
        return True, name, tmp, size
    except BaseException:
        tmp.close()
        raise


def build_download(rels: list[str]) -> tuple[bool, str, bytes]:
    """(ok, nome | motivo, contenuto) tutto in memoria: solo per chi ha bisogno dei byte (test); il web usa open_download."""
    ok, name, fh, _ = open_download(rels)
    if not ok:
        return False, name, b""
    try:
        return True, name, fh.read()
    finally:
        fh.close()


def dest_dir(rel: str) -> Path | None:
    """Cartella di destinazione per «copia fuori»: SOLO dentro le cartelle dell'utente (Documenti/Documents, Scrivania/Desktop…),
    anche nuove sottocartelle; mai «..», nascoste, unità, collegamenti che escono."""
    parts = [x for x in str(rel or "").replace("\\", "/").split("/") if x]
    canon = canon_of(parts[0]) if parts else None
    root0 = real_dirs().get(canon or "")
    if not parts or root0 is None or not _clean(parts) or any(x.upper().split(".")[0] in _WIN_RESERVED for x in parts[1:]):
        return None
    root = root0.resolve()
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
        return False, "destinazione non ammessa: solo Scrivania/Desktop, Documenti/Documents, Scaricati/Downloads, Immagini/Pictures, Video/Videos, Musica/Music (e loro sottocartelle)"
    if not src.is_file() or src.stat().st_size > MAX_DOWNLOAD:
        return False, "file non valido o più grande di 50 MB"
    d.mkdir(parents=True, exist_ok=True)
    target = d / src.name
    if target.exists():
        target = d / f"{src.stem}-{time.strftime('%H%M%S')}{src.suffix}"
    import shutil
    shutil.copyfile(src, target)
    for canon, root in real_dirs().items():   # la cartella può stare fuori dalla home (Windows: spostata su un altro disco)
        try:
            return True, f"{canon}/{target.resolve().relative_to(root.resolve()).as_posix()}"
        except (ValueError, OSError):
            continue
    return True, target.name
