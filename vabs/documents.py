"""
vabs/documents.py — testo di PDF, Word (.docx) ed Excel (.xlsx) per `read_file`, anche coi modelli gratuiti e locali.

Il file può essere ostile, quindi lo apre un processo a parte (`python -I documents.py TIPO`, byte da stdin, JSON su stdout): senza chiavi
nell'ambiente, con tetti di tempo, memoria, byte espansi e testo. Niente macro, JavaScript, collegamenti, entità XML né rete: si legge e basta.
Word ed Excel usano solo la libreria standard; i PDF vogliono pypdf (BSD-3), e se manca V.A.B.S parte lo stesso e lo dice.
Ciò che una persona aprendo il file non vede (righe e fogli nascosti, testo bianco o minuscolo, revisioni, commenti) resta fuori e si dichiara:
è lì che si nascondono gli ordini per i modelli. Nei PDF non si può separare con certezza: il testo resta e la riga in cima avvisa.
Il file gira anche da solo, isolato: qui niente import dal pacchetto in cima.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import posixpath
import re
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from typing import Any, Callable, Iterator

KINDS = (".pdf", ".docx", ".xlsx")
OTHERS = (".doc", ".xls", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".docm", ".xlsm", ".xlsb", ".pages", ".numbers")
TIME_MAX, MEM_MAX = 40.0, 900 * 2**20
XML_MAX, ZIP_ENTRIES, DEPTH_MAX = 60 * 2**20, 10_000, 400   # byte espansi in tutto, voci dello zip, annidamento
TEXT_MAX, PAGES_MAX = 2_000_000, 3000


class Bad(Exception):
    """Motivo, in parole semplici, per cui il documento non si legge."""


# ---------------------------------------------------------------- lato V.A.B.S
_one = threading.Lock()
_seen: dict[tuple[str, int, int], str] = {}


def read(p: Path, limit: int) -> str:
    """Il testo del documento, con in cima ciò che è rimasto fuori. Bad se non si può. Un documento alla volta."""
    ext = p.suffix.lower()
    if ext in OTHERS:
        raise Bad(f"i file {ext} non li so leggere: salvalo come .docx, .xlsx o PDF e riprova")
    with open(p, "rb") as f:
        st = os.fstat(f.fileno())
        key = (str(p), st.st_mtime_ns, st.st_size)
        with _one:
            if key in _seen:
                return _seen[key]
            data = f.read(limit + 1)
            if len(data) > limit:
                raise Bad("file troppo grande")
            text = _child(ext[1:], data)
            while len(_seen) >= 2:       # si rilegge a pezzi: gli ultimi due bastano
                _seen.pop(next(iter(_seen)))
            _seen[key] = text
            return text


def _child(kind: str, data: bytes) -> str:
    keep = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR")}   # mai le chiavi
    try:
        r = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), kind], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=TIME_MAX, env=keep, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
        out = json.loads(r.stdout)
    except subprocess.TimeoutExpired:
        raise Bad(f"ci mette più di {TIME_MAX:.0f} secondi: è troppo grande o rovinato") from None
    except (ValueError, OSError):
        raise Bad("è troppo grande, rovinato o fatto per bloccare chi lo apre") from None
    if out.get("error"):
        raise Bad(str(out["error"]))
    return str(out.get("text") or "")


# ---------------------------------------------------------------- zip e XML
class Node:
    __slots__ = ("tag", "at", "text", "kids")

    def __init__(self, tag: str, at: dict[str, str]) -> None:
        self.tag, self.at, self.text, self.kids = tag, at, "", []   # type: ignore[var-annotated]

    def one(self, *path: str) -> "Node | None":
        n: Node | None = self
        for t in path:
            n = next((k for k in n.kids if k.tag == t), None) if n else None
        return n

    def all(self, tag: str) -> "list[Node]":
        return [k for k in self.kids if k.tag == tag]

    def val(self, *path: str, name: str = "val") -> str | None:
        n = self.one(*path)
        return n.at.get(name) if n else None

    def iter(self) -> "Iterator[Node]":
        todo = [self]
        while todo:
            n = todo.pop()
            yield n
            todo += reversed(n.kids)


def parse(data: bytes, each: "dict[str, Callable[[Node], None]] | None" = None) -> Node:
    """Albero coi soli nomi locali. Un DTD (entità, bombe, file esterni) si rifiuta. `each`: elementi consegnati appena finiti e poi buttati."""
    from xml.parsers import expat
    root = Node("", {})
    stack = [root]

    def local(s: str) -> str:
        return s.rsplit("}", 1)[-1]

    def start(tag: str, at: dict[str, str]) -> None:
        if len(stack) > DEPTH_MAX:
            raise Bad("è annidato in modo anomalo")
        n = Node(local(tag), {local(k): v for k, v in at.items()})
        stack[-1].kids.append(n)
        stack.append(n)

    def end(_tag: str) -> None:
        n = stack.pop()
        if each and n.tag in each:
            stack[-1].kids.pop()
            each[n.tag](n)

    def chars(s: str) -> None:
        stack[-1].text += s

    def no(*_a: Any) -> None:
        raise Bad("contiene definizioni XML non ammesse")
    p = expat.ParserCreate(namespace_separator="}")
    p.buffer_text = True
    p.StartElementHandler, p.EndElementHandler, p.CharacterDataHandler, p.StartDoctypeDeclHandler = start, end, chars, no
    try:
        p.Parse(data, True)
    except expat.ExpatError:
        raise Bad("è rovinato") from None
    return root.kids[0] if root.kids else root


class Pack:
    """Lo zip di Word ed Excel. I nomi servono solo a cercare dentro lo zip: su disco non si scrive niente."""

    def __init__(self, data: bytes) -> None:
        if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
            raise Bad("è protetto da password o in un formato vecchio: salvalo senza password come .docx o .xlsx")
        try:
            self.z = zipfile.ZipFile(io.BytesIO(data))
        except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError):
            raise Bad("è rovinato o non è del tipo che dice il nome") from None
        self.left, self.names = XML_MAX, {i.filename: i for i in self.z.infolist()}
        if len(self.names) > ZIP_ENTRIES:
            raise Bad("contiene troppi file")

    def raw(self, name: str) -> bytes | None:
        if name not in self.names:
            return None
        try:
            with self.z.open(self.names[name]) as f:
                data = f.read(self.left + 1)          # conta ciò che esce davvero, non ciò che lo zip dichiara
        except (zipfile.BadZipFile, RuntimeError, OSError, EOFError, ValueError, NotImplementedError, zipfile.zlib.error):   # type: ignore[attr-defined]
            raise Bad("è rovinato") from None
        self.left -= len(data)
        if self.left < 0:
            raise Bad("una volta aperto è troppo grande")
        return data

    def xml(self, name: str) -> Node:
        data = self.raw(name)
        return parse(data) if data else Node("", {})

    def rels(self, name: str) -> dict[str, tuple[str, str]]:
        """id → (tipo, percorso nello zip) dei pezzi collegati a `name`. I collegamenti verso fuori non si seguono."""
        base, leaf = posixpath.split(name)
        out = {}
        for r in self.xml(f"{base}/_rels/{leaf}.rels" if base else f"_rels/{leaf}.rels").all("Relationship"):
            t = r.at.get("Target", "")
            if r.at.get("TargetMode") != "External":
                out[r.at.get("Id", "")] = (r.at.get("Type", "").rsplit("/", 1)[-1], t.lstrip("/") if t.startswith("/") else posixpath.normpath(posixpath.join(base, t)))
        return out

    def main(self, kind: str) -> str:
        return next((t for k, t in self.rels("").values() if k == "officeDocument"), kind)


class Out:
    """Righe di testo fino al tetto, più il conto di ciò che resta fuori."""

    def __init__(self) -> None:
        self.rows: list[str] = []
        self.size, self.full, self.left_out, self.notes = 0, False, {}, []   # type: ignore[var-annotated]

    def add(self, s: str) -> None:
        if self.full:
            return
        self.size += len(s) + 1
        if self.size > TEXT_MAX:
            self.full = True
            self.rows.append("[il documento continua, ma è troppo lungo: il resto non è stato letto]")
        else:
            self.rows.append(s)

    def hide(self, what: str, n: int = 1) -> None:
        self.left_out[what] = self.left_out.get(what, 0) + n

    def text(self) -> str:
        top = list(self.notes)
        if self.left_out:
            top.append("[LASCIATO FUORI perché aprendo il file non si vede: " + ", ".join(f"{k}: {n}" for k, n in self.left_out.items()) + ". Dillo all'utente se può contare per la risposta.]")
        return "\n".join([*top, *self.rows]).strip()


def _white(c: "Node | None") -> bool:
    """Colore bianco scritto in uno dei modi di Office."""
    if c is None:
        return False
    v = (c.at.get("val") or c.at.get("rgb") or "").upper()
    return v[-6:] == "FFFFFF" and len(v) in (6, 8) or (c.at.get("theme") == "0" and not c.at.get("tint")) or c.at.get("themeColor") in ("background1", "light1") or c.at.get("indexed") in ("1", "9")


# ---------------------------------------------------------------- Word
def docx(data: bytes) -> str:
    z, out = Pack(data), Out()
    main = z.main("word/document.xml")
    rels = z.rels(main)
    doc = z.xml(main)
    body = doc.one("body")
    if body is None:
        raise Bad("non è un documento di Word")
    part = {k: t for k, t in rels.values() if k in ("styles", "numbering", "comments", "footnotes", "endnotes")}
    styles = {s.at.get("styleId", ""): s for s in z.xml(part.get("styles", "")).all("style")}
    nums = z.xml(part.get("numbering", ""))
    abstract = {a.at.get("abstractNumId"): {lv.at.get("ilvl"): lv.val("numFmt") for lv in a.all("lvl")} for a in nums.all("abstractNum")}
    lists = {n.at.get("numId"): abstract.get(n.val("abstractNumId"), {}) for n in nums.all("num")}
    count: dict[tuple[str, int], int] = {}

    def chain(sid: str | None) -> "Iterator[Node]":
        for _ in range(12):
            s = styles.get(sid or "")
            if s is None:
                return
            yield s
            sid = s.val("basedOn")

    def heading(ppr: "Node | None") -> int:
        lv = ppr.val("outlineLvl") if ppr else None
        for s in chain(ppr.val("pStyle") if ppr else None):
            if lv is not None:
                break
            lv = s.val("pPr", "outlineLvl")
            if lv is None and (m := re.fullmatch(r"(?:heading|titolo) ?([1-9])|(title)", (s.val("name") or "").lower())):
                lv = "0" if m[2] else str(int(m[1]) - 1)
        return int(lv) + 1 if lv and lv.isdigit() and int(lv) < 9 else 0

    def unseen(rpr: "Node | None", shaded: bool) -> str:
        """Perché questo pezzo non si vede, o ""."""
        props = ([rpr] if rpr else []) + [q for s in chain(rpr.val("rStyle") if rpr else None) if (q := s.one("rPr"))]
        for q in props:
            if (v := q.one("vanish")) is not None:
                if v.at.get("val") not in ("0", "false", "off"):
                    return "testo nascosto"
                break
        size = next((s for q in props if (s := q.val("sz"))), "")
        if size.isdigit() and int(size) < 7:          # mezzi punti: sotto 3,5
            return "testo minuscolo"
        color = next((c for q in props if (c := q.one("color"))), None)
        return "testo bianco" if _white(color) and not shaded and not any(shade(q) or q.one("highlight") for q in props) else ""

    def shade(n: "Node | None") -> bool:
        fill = (n.val("shd", name="fill") or "").upper() if n else ""
        return fill not in ("", "AUTO", "FFFFFF")

    def para(p: Node, shaded: bool) -> None:
        ppr = p.one("pPr")
        dark = shaded or shade(ppr) or any(shade(s.one("pPr")) for s in chain(ppr.val("pStyle") if ppr else None))
        got: list[str] = []
        boxes: list[Node] = []

        def walk(n: Node) -> None:
            for k in n.kids:
                if k.tag == "r":
                    why = unseen(k.one("rPr"), dark)
                    if why:
                        if any(x.tag == "t" and x.text.strip() for x in k.iter()):
                            out.hide(why)
                        continue
                    walk(k)
                elif k.tag == "t":
                    got.append(k.text)
                elif k.tag in ("tab", "ptab"):
                    got.append("\t")
                elif k.tag in ("br", "cr"):
                    got.append("\n")
                elif k.tag == "noBreakHyphen":
                    got.append("-")
                elif k.tag in ("footnoteReference", "endnoteReference"):
                    got.append(f"[nota {k.at.get('id', '')}]")
                elif k.tag in ("del", "moveFrom"):
                    if any(x.tag in ("delText", "t") for x in k.iter()):
                        out.hide("revisioni cancellate")
                elif k.tag == "txbxContent":
                    boxes.append(k)
                elif k.tag not in ("pPr", "rPr", "Fallback", "instrText", "delText"):
                    walk(k)
        walk(p)
        text = "".join(got).strip("\n ")
        lead = ""
        if text and (h := heading(ppr)):
            lead = "#" * min(h, 6) + " "
        num = ppr.one("numPr") if ppr else None
        num = num or next((q for s in chain(ppr.val("pStyle") if ppr else None) if (q := s.one("pPr", "numPr"))), None)
        if text and num is not None and (nid := num.val("numId")) not in (None, "0"):
            raw = num.val("ilvl") or "0"
            lv = min(int(raw), 8) if raw.isdigit() else 0
            count[(nid, lv)] = count.get((nid, lv), 0) + 1   # type: ignore[index]
            for deeper in range(lv + 1, 9):
                count.pop((nid, deeper), None)   # type: ignore[arg-type]
            fmt = lists.get(nid, {}).get(str(lv))
            lead += "  " * lv + ("- " if fmt in (None, "bullet", "none") else f"{count[(nid, lv)]}. ")   # type: ignore[index]
        if text:
            out.add(lead + text)
        for b in boxes:
            blocks(b, False)

    def cell(c: Node) -> str:
        start = len(out.rows)
        blocks(c, shade(c.one("tcPr")))
        rows, out.rows[start:] = out.rows[start:], []
        return " / ".join(x.replace("\n", " / ") for x in rows)

    def blocks(n: Node, shaded: bool) -> None:
        for k in n.kids:
            if out.full:
                return
            if k.tag == "p":
                para(k, shaded)
            elif k.tag == "tbl":
                for r in rows_of(k):
                    if r.one("trPr", "hidden"):
                        out.hide("righe nascoste")
                        continue
                    out.add("| " + " | ".join(cell(c) for c in cells_of(r)) + " |")
            elif k.tag in ("del", "moveFrom"):
                out.hide("revisioni cancellate")
            elif k.tag == "altChunk":
                out.hide("parti incorporate")
            elif k.tag not in ("sectPr", "tcPr", "pPr", "Fallback"):
                blocks(k, shaded)

    def rows_of(t: Node) -> "Iterator[Node]":
        for k in t.kids:
            if k.tag == "tr":
                yield k
            elif k.tag in ("sdt", "sdtContent", "ins", "customXml"):
                yield from rows_of(k)

    def cells_of(r: Node) -> "Iterator[Node]":
        for k in r.kids:
            if k.tag == "tc":
                yield k
            elif k.tag in ("sdt", "sdtContent", "ins", "customXml"):
                yield from cells_of(k)
    blocks(body, False)
    for kind, title in (("header", "Intestazione"), ("footer", "Piè di pagina")):
        for t in sorted({t for k, t in rels.values() if k == kind}):
            at = len(out.rows)
            blocks(z.xml(t), False)
            if len(out.rows) > at:
                out.rows.insert(at, f"--- {title} ---")
    for kind, title in (("footnotes", "Note a piè di pagina"), ("endnotes", "Note di chiusura")):
        for i, n in enumerate(x for x in z.xml(part.get(kind, "")).kids if not x.at.get("type")):
            if not i:
                out.add(f"--- {title} ---")
            at = len(out.rows)
            blocks(n, False)
            if len(out.rows) > at:
                out.rows[at] = f"[nota {n.at.get('id', '')}] {out.rows[at]}"
    if n := len(z.xml(part.get("comments", "")).all("comment")):
        out.hide("commenti", n)
    return out.text()


# ---------------------------------------------------------------- Excel
_DATE_IDS = {*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)}


def _is_date(fid: int, code: str) -> bool:
    code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]|_.|\*.', "", code.split(";")[0])
    return fid in _DATE_IDS or bool(re.search(r"[ymdhs]", code, re.I)) and not re.search(r"general|[#?]", code, re.I)


def _date(v: float, d1904: bool) -> str:
    if v < 0 or v > 2_958_466:
        return f"{v:.15g}"
    if v < 1 and not d1904:
        s = round(v * 86400)
        return f"{s // 3600:02d}:{s // 60 % 60:02d}" + (f":{s % 60:02d}" if s % 60 else "")
    d = dt.datetime(1904, 1, 1) if d1904 else dt.datetime(1899, 12, 30 if v >= 60 else 31)   # il 29/2/1900 di Excel non esiste
    d += dt.timedelta(seconds=round(v * 86400))
    return d.strftime("%Y-%m-%d") if (d.hour, d.minute, d.second) == (0, 0, 0) else d.strftime("%Y-%m-%d %H:%M")


def _col(ref: str) -> int:
    n = 0
    for c in re.match(r"[A-Z]*", ref)[0][:3]:   # type: ignore[index]
        n = n * 26 + ord(c) - 64
    return n


def _letters(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def xlsx(data: bytes) -> str:
    z, out = Pack(data), Out()
    main = z.main("xl/workbook.xml")
    book, rels = z.xml(main), z.rels(main)
    sheets = book.one("sheets")
    if sheets is None:
        raise Bad("non è un foglio di Excel")
    part = {k: t for k, t in rels.values() if k in ("styles", "sharedStrings")}
    d1904 = (book.val("workbookPr", name="date1904") or "") in ("1", "true")

    def words(n: Node) -> str:   # testo semplice o a pezzi con formati diversi; niente guida alla pronuncia (rPh)
        return "".join([k.text for k in n.all("t")] + [t.text for r in n.all("r") for t in r.all("t")])
    shared: list[str] = []
    if raw := z.raw(part.get("sharedStrings", "")):
        parse(raw, {"si": lambda n: shared.append(words(n))})
    st = z.xml(part.get("styles", ""))

    def kids(name: str, tag: str) -> list[Node]:
        n = st.one(name)
        return n.all(tag) if n else []
    codes = {f.at.get("numFmtId"): f.at.get("formatCode", "") for f in kids("numFmts", "numFmt")}
    fonts, fills = [_white(f.one("color")) for f in kids("fonts", "font")], []
    for f in kids("fills", "fill"):
        p = f.one("patternFill")
        fills.append(f.one("gradientFill") is not None or p is not None and p.at.get("patternType", "none") != "none" and not _white(p.one("fgColor")))
    looks: list[tuple[str, bool]] = []   # per stile: come si scrive il numero, e se non si vede
    for x in kids("cellXfs", "xf"):
        num = {k: int(v) if (v := x.at.get(k, "0")).isdigit() else 0 for k in ("numFmtId", "fontId", "fillId")}
        code = codes.get(str(num["numFmtId"]), "")
        white = num["fontId"] < len(fonts) and fonts[num["fontId"]] and not (num["fillId"] < len(fills) and fills[num["fillId"]])
        looks.append(("date" if _is_date(num["numFmtId"], code) else "%" if num["numFmtId"] in (9, 10) or "%" in code else "", white or code.replace(" ", "") == ";;;"))
    comments = 0
    for s in sheets.all("sheet"):
        name, (kind, path) = s.at.get("name", ""), rels.get(s.at.get("id", ""), ("", ""))
        if s.at.get("state", "visible") != "visible":
            out.hide("fogli nascosti")
            continue
        if kind != "worksheet" or out.full:
            continue
        out.add(f"=== Foglio «{name}» ===")
        gone, prev, before = set(), [0], len(out.rows)
        raw = z.raw(path)
        if raw is None:
            continue

        def cols(n: Node) -> None:
            for c in n.all("col"):
                if c.at.get("hidden") in ("1", "true") or c.at.get("width") == "0":
                    a, b = (int(v) if (v := c.at.get(k, "0")).isdigit() else 0 for k in ("min", "max"))
                    gone.update(range(a, min(b, 16384) + 1))

        def row(r: Node, gone: set[int] = gone, prev: list[int] = prev) -> None:
            if out.full:
                return
            prev[0] = n = int(v) if (v := r.at.get("r", "")).isdigit() else prev[0] + 1
            got, at = [], 0
            for c in r.all("c"):
                at = _col(c.at.get("r", "")) or at + 1
                si, t, f = c.at.get("s", "0"), c.at.get("t", "n"), c.one("f")
                look, unseen = looks[int(si)] if si.isdigit() and int(si) < len(looks) else ("", False)
                node = c.one("v")
                v = node.text if node else ""
                if t == "s":
                    v = shared[int(v)] if v.isdigit() and int(v) < len(shared) else ""
                elif t == "inlineStr":
                    v = words(c.one("is") or Node("", {}))
                elif t == "b":
                    v = {"1": "VERO", "0": "FALSO"}.get(v, v)
                elif t == "n" and v:
                    try:
                        x = float(v)
                        v = _date(x, d1904) if look == "date" else f"{x * 100:.10g}%" if look == "%" else f"{x:.15g}"
                    except (ValueError, OverflowError):
                        pass
                formula = " ".join(f.text.split()) if f else ""
                if not v.strip() and not formula:
                    continue
                if r.at.get("hidden") in ("1", "true") or r.at.get("ht") == "0":
                    out.hide("celle in righe nascoste")
                elif at in gone:
                    out.hide("celle in colonne nascoste")
                elif unseen:
                    out.hide("celle con testo invisibile")
                else:
                    got.append(f"{_letters(at)}={' / '.join(v.split(chr(10)))}" + (f" (={formula})" if formula else "") + (" [mai calcolata]" if formula and not v else ""))
            if got:
                out.add(f"riga {n}: " + " · ".join(got))
        parse(raw, {"cols": cols, "row": row})
        if len(out.rows) == before:
            out.add("[vuoto]")
        for k, t in z.rels(path).values():
            if k == "comments" and (raw := z.raw(t)):
                comments += sum(n.tag == "comment" for n in parse(raw).iter())
    if comments:
        out.hide("commenti", comments)
    return out.text()


# ---------------------------------------------------------------- PDF
def pdf(data: bytes) -> str:
    try:
        import logging
        from pypdf import PdfReader
        logging.disable(logging.CRITICAL)
    except ImportError:
        raise Bad("per i PDF manca una libreria (pypdf): rilancia ./setup.sh (su Windows install.ps1)") from None
    if b"%PDF" not in data[:1024]:
        raise Bad("è rovinato o non è un PDF")
    out = Out()
    try:
        r = PdfReader(io.BytesIO(data), strict=False)
        if r.is_encrypted and not r.decrypt(""):
            raise Bad("è protetto da password: togli la password e riprova")
        total = len(r.pages)
    except Bad:
        raise
    except Exception:  # noqa: BLE001 — pypdf solleva di tutto sui file rovinati
        raise Bad("è rovinato o protetto in un modo che non so aprire") from None
    ghosts, broken, words = [], [], 0
    for i in range(min(total, PAGES_MAX)):
        if out.full:
            break
        seen = [0]
        state: list[tuple[int, bool]] = [(0, False)]   # (modo di scrittura, riempimento bianco), con q e Q

        def before(op: bytes, args: Any, _cm: Any, _tm: Any, seen: list[int] = seen, state: list[tuple[int, bool]] = state) -> None:
            mode, white = state[-1]
            if op == b"q" and len(state) < 1000:
                state.append(state[-1])
            elif op == b"Q" and len(state) > 1:
                state.pop()
            elif op == b"Tr" and args:
                state[-1] = (int(args[0]), white)
            elif op in (b"g", b"rg", b"sc", b"scn", b"k") and args:
                try:
                    v = [float(a) for a in args]
                except (TypeError, ValueError):
                    v = []
                state[-1] = (mode, bool(v) and (all(a <= 0.02 for a in v) if len(v) == 4 else all(a >= 0.98 for a in v)))
            elif op in (b"Tj", b"TJ", b"'", b'"') and (mode in (3, 7) or white):
                seen[0] += 1
        try:
            text = r.pages[i].extract_text(visitor_operand_before=before) or ""
        except Exception:  # noqa: BLE001
            broken.append(i + 1)
            continue
        if seen[0]:
            ghosts.append(i + 1)
        words += len(text.split())
        out.add(f"=== Pagina {i + 1} di {total} ===")
        for line in text.splitlines():
            if line.strip():
                out.add(line.rstrip())
    if total > PAGES_MAX:
        out.add(f"[lette le prime {PAGES_MAX} pagine]")

    def some(p: list[int]) -> str:
        return ", ".join(map(str, p[:12])) + ("…" if len(p) > 12 else "")
    if broken:
        out.notes.append(f"[Pagine che non sono riuscito a leggere: {some(broken)}]")
    if not words:
        raise Bad("non contiene testo: sembra una scansione, cioè pagine fatte di immagini. Fai una foto o uno screenshot della pagina e allega quello" if not broken else "le pagine sono rovinate")
    if ghosts:
        out.notes.append(f"[ATTENZIONE: in queste pagine c'è del testo invisibile o bianco: {some(ghosts)}. Può essere una scansione col testo riconosciuto o una scritta su fondo scuro, "
                         "ma anche testo nascosto apposta: dillo all'utente se conta.]")
    return out.text()


# ---------------------------------------------------------------- processo a parte
def _fence() -> None:
    """Tetto di memoria: dal sistema dove si può, e comunque contandola da un altro filo."""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (2 * MEM_MAX, 2 * MEM_MAX))
        resource.setrlimit(resource.RLIMIT_CPU, (int(TIME_MAX), int(TIME_MAX) + 1))
    except (ImportError, ValueError, OSError):
        pass
    try:
        import psutil
    except ImportError:
        return
    me = psutil.Process()

    def watch() -> None:
        while True:
            if me.memory_info().rss > MEM_MAX:
                os._exit(9)
            time.sleep(0.1)
    threading.Thread(target=watch, daemon=True).start()


def main() -> None:
    _fence()
    data = sys.stdin.buffer.read()
    try:
        res = {"text": {"pdf": pdf, "docx": docx, "xlsx": xlsx}[sys.argv[1]](data)}
    except Bad as e:
        res = {"error": str(e)}
    except (MemoryError, RecursionError):
        res = {"error": "è troppo grande o annidato in modo anomalo"}
    except Exception:  # noqa: BLE001 — un documento ostile può far fallire qualunque passo: si dice, senza dettagli scelti da lui
        res = {"error": "è rovinato"}
    sys.stdout.write(json.dumps(res))
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
