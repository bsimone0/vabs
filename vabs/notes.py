"""
Memoria lunga in un vault compatibile Obsidian. VABS.md resta l'indice CORTO letto a ogni chat (max 15 riassunti,
3000 caratteri); qui invece si tiene TUTTO, una nota per fatto, e si cerca solo ciò che serve (niente prompt che cresce).

- Cartella: ~/vabs-vault (o VABS_NOTES=percorso; VABS_NOTES=off spegne). Una sottocartella per progetto (nome della cartella
  di lavoro) + una nota indice <progetto>.md con i [[collegamenti]] a tutte le note: in Obsidian si vede come grafo.
- Ogni nota: frontmatter (tipo nota|chat, data, progetto, tags) + testo + link all'indice. L'utente può correggerle o
  aggiungerne in Obsidian: la ricerca legge anche quelle.
- Chi scrive: `remember` (gratuiti) e `ricorda` (Claude, MCP) → anche qui; i riassunti automatici delle chat (memory.py).
  Se VABS.md è pieno la nota va solo qui. Chi legge: `search_notes` (gratuiti) e `cerca_note` (Claude, MCP), `/note`.
- Ricerca: punteggio tipo BM25 su radici di 5 lettere (come skills.py), senza modelli né rete.
- Al primo uso per un progetto le righe già in VABS.md diventano note (nessun ricordo perso).
- Solo file .md locali: nessun servizio a pagamento (mai Obsidian Sync; per il telefono, se servirà: git o Syncthing).
"""
from __future__ import annotations

import math
import shutil
import os
import re
import time
import unicodedata
from pathlib import Path

__all__ = ["vault_dir", "project_dir", "write_note", "search", "import_vabs_md", "fix_double_dates", "format_hits", "recent", "note_id",
           "resolve", "update_note", "sync_dirs"]

DEFAULT = Path.home() / "vabs-vault"
MAX_NOTE = 4000
_WORD = re.compile(r"[a-zàèéìòù0-9]{3,}")
_STOP = {"che", "della", "delle", "dello", "degli", "per", "con", "non", "una", "uno", "nel", "nella", "sono", "come",
         "anche", "the", "and", "questo", "questa", "quando", "dove", "cosa", "più", "già", "solo", "dei", "del", "alla"}


def vault_dir() -> Path | None:
    v = os.getenv("VABS_NOTES", "").strip()
    if v.lower() in ("off", "0", "no"):
        return None
    return Path(v).expanduser() if v else DEFAULT


def _clean(name: str) -> str:
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"[\\/:*?\"<>|#^\[\]\n\r\t]", " ", name)
    return " ".join(name.split()).strip(". ")[:60] or "nota"


def project_dir(cwd: Path | str) -> Path | None:
    v = vault_dir()
    return None if v is None else v / _clean(Path(cwd).resolve().name or "radice")


def _index(cwd: Path | str) -> Path | None:
    p = project_dir(cwd)
    return None if p is None else p.parent / f"{p.name}.md"


def write_note(cwd: Path | str, text: str, kind: str = "nota", title: str | None = None,
               when: float | None = None) -> Path | None:
    """Nuova nota (mai sovrascritta) + riga nell'indice del progetto. None se il vault è spento. Mai eccezioni."""
    try:
        d = project_dir(cwd)
        if d is None:
            return None
        fresh = not d.exists()
        d.mkdir(parents=True, exist_ok=True)
        if fresh:
            import_vabs_md(cwd)
        text = text.strip()[:MAX_NOTE]
        when = when or time.time()
        day = time.strftime("%Y-%m-%d", time.localtime(when))
        head = re.sub(r"^\d{4}-\d{2}-\d{2}\s+", "", title or text)   # niente data doppia nel nome
        base = f"{day} {_clean(head[:50])}"
        path, n = d / f"{base}.md", 2
        while path.exists():
            path, n = d / f"{base} ({n}).md", n + 1
        proj = d.name
        path.write_text(f"---\ntipo: {kind}\ndata: {time.strftime('%Y-%m-%d %H:%M', time.localtime(when))}\n"
                        f"progetto: {proj}\ntags: [vabs, {kind}]\n---\n\n{text}\n\nProgetto: [[{proj}]]\n", encoding="utf-8")
        idx = d.parent / f"{proj}.md"
        if not idx.exists():
            idx.write_text(f"# {proj}\n\nMemoria di V.A.B.S per il progetto {proj} (una riga per nota).\n\n", encoding="utf-8")
        with open(idx, "a", encoding="utf-8") as f:
            f.write(f"- [[{path.stem}]] ({kind})\n")
        return path
    except OSError:
        return None


def import_vabs_md(cwd: Path | str) -> int:
    """Le righe «- …» di VABS.md diventano note (una volta, quando nasce la cartella del progetto)."""
    src = Path(cwd) / "VABS.md"
    if not src.is_file():
        return 0
    from .memory import SECTION
    n, in_chat = 0, False
    for ln in src.read_text(encoding="utf-8", errors="replace").splitlines():
        if ln.startswith("## "):
            in_chat = ln.strip() == SECTION
            continue
        if not ln.startswith("- ") or len(ln) < 8:
            continue
        line, when = ln[2:].strip(), None
        m = re.match(r"(\d{4}-\d{2}-\d{2}) ", line)
        if m:
            try:
                when = time.mktime(time.strptime(m.group(1), "%Y-%m-%d")) + 12 * 3600
            except ValueError:
                pass
        if write_note(cwd, line, "chat" if in_chat else "nota", when=when):
            n += 1
    return n


def fix_double_dates(v: Path | str | None = None) -> int:
    """rinomina «2026-12-06 2026-12-06 x.md» → «2026-12-06 x.md» e corregge i [[link]] degli indici."""
    v = Path(v) if v else vault_dir()
    if v is None or not v.is_dir():
        return 0
    moved: dict[str, str] = {}
    for f in sorted(v.glob("*/*.md")):
        m = re.match(r"(\d{4}-\d{2}-\d{2}) \1 (.+)$", f.stem)
        if not m:
            continue
        base, n = f"{m.group(1)} {m.group(2)}", 2
        new = f.with_name(base + ".md")
        while new.exists():
            new, n = f.with_name(f"{base} ({n}).md"), n + 1
        f.rename(new)
        moved[f.stem] = new.stem
    if moved:
        for idx in v.glob("*.md"):
            t = idx.read_text(encoding="utf-8", errors="replace")
            t2 = re.sub(r"\[\[([^\]]+)\]\]", lambda mm: f"[[{moved.get(mm.group(1), mm.group(1))}]]", t)
            if t2 != t:
                idx.write_text(t2, encoding="utf-8")
    return len(moved)


def _body(text: str) -> str:
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end > 0:
            text = text[end + 4:]
    return re.sub(r"\n\s*Progetto: \[\[[^\]]*\]\]\s*$", "", text).strip()


def _terms(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text.lower())
    return [w[:5] for w in _WORD.findall(text) if w not in _STOP]


def search(query: str, cwd: Path | str | None = None, k: int = 5) -> list[tuple[Path, float, str]]:
    """[(file, punteggio, testo)] dal più vicino. cwd = solo quel progetto (+ note libere dell'utente nella radice)."""
    v = vault_dir()
    if v is None or not v.is_dir():
        return []
    q = set(_terms(query))
    if not q:
        return []
    proj = project_dir(cwd) if cwd is not None else None
    docs: list[tuple[Path, str, list[str]]] = []
    for p in v.rglob("*.md"):
        rel = p.relative_to(v).parts
        if any(x.startswith(".") for x in rel):          # .obsidian, .trash
            continue
        if proj is not None and len(rel) > 1 and v / rel[0] != proj:
            continue
        if len(rel) == 1 and (v / p.stem).is_dir():   # indice di un progetto: solo un elenco di link
            continue
        try:
            body = _body(p.read_text(encoding="utf-8", errors="replace")[:20_000])
        except OSError:
            continue
        docs.append((p, body, _terms(p.stem + " " + body)))
    if not docs:
        return []
    avg = sum(len(t) for _, _, t in docs) / len(docs) or 1.0
    df = {w: sum(1 for _, _, t in docs if w in t) for w in q}
    out = []
    for p, body, t in docs:
        s = 0.0
        for w in q:
            f = t.count(w)
            if f:
                idf = math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(t) / avg))
        if s > 0:
            out.append((p, s, body))
    out.sort(key=lambda x: (-x[1], -x[0].stat().st_mtime))
    return out[:k]


def format_hits(hits: list[tuple[Path, float, str]], limit: int = 600) -> str:
    if not hits:
        return "Nessuna nota trovata."
    return "\n\n".join(f"[{p.stem}]\n{body[:limit]}" for p, _, body in hits)


# ---------------------------------------------------------------------- app web
def _visible(v: Path):
    for p in v.rglob("*.md"):
        rel = p.relative_to(v).parts
        if any(x.startswith(".") for x in rel) or (len(rel) == 1 and (v / p.stem).is_dir()):
            continue
        yield p


def note_id(p: Path) -> str:
    v = vault_dir()
    return p.relative_to(v).as_posix() if v is not None else p.name


def resolve(nid: str) -> Path | None:
    """Percorso della nota dal suo id, SOLO dentro il vault, solo .md visibili (niente ../, niente .obsidian)."""
    v = vault_dir()
    if v is None or not nid or not nid.endswith(".md"):
        return None
    parts = Path(nid).parts
    if Path(nid).is_absolute() or any(x in ("..", "") or x.startswith(".") for x in parts):
        return None
    p = (v / nid).resolve()
    try:
        p.relative_to(v.resolve())
    except ValueError:
        return None
    return p if p.is_file() else None


def recent(cwd: Path | str | None = None, n: int = 30) -> list[tuple[Path, str]]:
    """Ultime note (dalla più recente): del progetto di cwd + note libere nella radice; cwd None = tutte."""
    v = vault_dir()
    if v is None or not v.is_dir():
        return []
    proj = project_dir(cwd) if cwd is not None else None
    files = [p for p in _visible(v) if proj is None or p.parent in (proj, v)]
    files.sort(key=lambda p: -p.stat().st_mtime)
    out = []
    for p in files[:n]:
        try:
            out.append((p, _body(p.read_text(encoding="utf-8", errors="replace")[:20_000])))
        except OSError:
            pass
    return out


def update_note(nid: str, text: str) -> bool:
    """Corregge il testo di una nota tenendo frontmatter e link all'indice."""
    p = resolve(nid)
    if p is None:
        return False
    old = p.read_text(encoding="utf-8", errors="replace")
    head = ""
    if old.startswith("---\n"):
        end = old.find("\n---", 4)
        if end > 0:
            head = old[:end + 4] + "\n\n"
    link = re.search(r"\n\s*(Progetto: \[\[[^\]]*\]\])\s*$", old)
    p.write_text(head + text.strip()[:MAX_NOTE] + "\n" + (f"\n{link.group(1)}\n" if link else ""), encoding="utf-8")
    return True


# ---------------------------------------------------------------------- chiavetta
def sync_dirs(a: Path | str, b: Path | str, slack: float = 2.5) -> tuple[int, int]:
    """Sincronizza a due vie due vault (PC ⇄ chiavetta): file mancanti copiati, se diversi vince il più recente.
    slack: la FAT della chiavetta ha l'ora a 2 s. Cartelle nascoste (.obsidian, .trash) escluse. Mai cancellazioni."""
    a, b = Path(a), Path(b)
    a.mkdir(parents=True, exist_ok=True)
    b.mkdir(parents=True, exist_ok=True)
    for root in (a, b):   # nomi vecchi con data doppia rinominati su ENTRAMBI (se no tornerebbero indietro)
        try:
            fix_double_dates(root)
        except OSError:
            pass
    moved = [0, 0]

    def files(root: Path) -> dict[str, Path]:
        out = {}
        for p in root.rglob("*.md"):
            rel = p.relative_to(root)
            if not any(x.startswith(".") for x in rel.parts):
                out[rel.as_posix()] = p
        return out
    fa, fb = files(a), files(b)
    for rel in sorted(set(fa) | set(fb)):
        pa, pb = fa.get(rel), fb.get(rel)
        try:
            if pa is not None and pb is not None:
                if pa.read_bytes() == pb.read_bytes():
                    continue
                stem = rel[:-3]
                if "/" not in rel and ((a / stem).is_dir() or (b / stem).is_dir()):   # indice: unione delle righe
                    la = pa.read_text(encoding="utf-8", errors="replace").splitlines()
                    extra = [x for x in pb.read_text(encoding="utf-8", errors="replace").splitlines() if x not in la]
                    merged = "\n".join(la + extra) + "\n"
                    for q in (pa, pb):
                        q.write_text(merged, encoding="utf-8")
                    moved[0 if extra else 1] += 1
                    continue
                ta, tb = pa.stat().st_mtime, pb.stat().st_mtime
                if abs(ta - tb) <= slack:   # stesso istante per la FAT: vince il PC (a), nessuna perdita silenziosa di righe
                    src, dst, k = pa, pb, 0
                else:
                    src, dst, k = (pa, pb, 0) if ta > tb else (pb, pa, 1)
            elif pa is not None:
                src, dst, k = pa, b / rel, 0
            else:
                src, dst, k = pb, a / rel, 1   # type: ignore[assignment]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            moved[k] += 1
        except OSError:
            continue
    return moved[0], moved[1]
