"""i18n.py — lingua dell'interfaccia: italiano (testo originale nel codice) o inglese.

Scelta: VABS_LANG=it|en, poi la scelta salvata con /lingua (file «lang» nella cartella dati), altrimenti INGLESE
(predefinita decisa dall'utente il 2026-12-13; la lingua del sistema non conta più). /lingua it cambia tutto: testi,
voce che risponde, avvio vocale, dettatura, risposte di Claude (vedi commands._c_lingua).
Il codice resta scritto in italiano: tr() traduce nel punto in cui il testo viene MOSTRATO (console, TUI, app web,
aiuto della riga di comando) con il catalogo vabs/i18n_en.py. Una voce con segnaposto ({0}, {nome}) vale anche per i
testi composti a runtime: il segnaposto prende il valore vero. Un testo che non è nel catalogo resta in italiano
(mai un errore). I comandi in inglese (/undo, --diagnostics, «undo the last change»…) diventano quelli italiani con
norm_command() e argv(): il resto del programma vede sempre i nomi originali.
Nessuna rete, nessun modello: solo un dizionario locale.
"""
from __future__ import annotations

import json
import os
import re
import string
from functools import lru_cache
from pathlib import Path
from typing import Any

LANGS = ("it", "en")
# lingue AGGIUNTIVE di serie: pagina web (catalogo i18n_web.py), voce che risponde, frase di avvio e risposte dei modelli. I comandi e
# i messaggi del programma restano in inglese (la lingua «di base» è sempre it|en). Le altre le aggiunge V.A.B.S: extras().
EXTRA = {"es": "Español", "fr": "Français", "de": "Deutsch", "pt": "Português"}
EXTRA_NAME = {"es": "Spanish", "fr": "French", "de": "German", "pt": "Portuguese"}
_override: str | None = None
import contextvars
_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("vabs_lang", default="")
_xctx: contextvars.ContextVar[str] = contextvars.ContextVar("vabs_xlang", default="")


def extras() -> dict[str, str]:
    """Lingue aggiuntive col loro nome: le quattro di serie più quelle che V.A.B.S ha aggiunto su richiesta (languages.py)."""
    from . import languages
    return {**EXTRA, **languages.added_names()}


def english_name(code: str) -> str:
    """Nome inglese della lingua aggiuntiva, per le istruzioni ai modelli: sempre dalle tabelle del programma, mai da testo esterno."""
    from . import languages
    return EXTRA_NAME.get(code) or languages.english_name(code)


def use(code: str) -> None:
    """Lingua SOLO per la richiesta/task corrente (web: cookie vabs_lang del browser). Codice non valido = ignorato."""
    code = (code or "").strip().lower()[:2]
    if code in LANGS:
        _ctx.set(code)
        _xctx.set("")
    elif code in extras():   # il server resta in inglese, la pagina e i modelli usano la lingua scelta
        _ctx.set("en")
        _xctx.set(code)


def _saved_file() -> Path:
    from .config import data_dir
    return data_dir() / "lang"


DEFAULT_LANG = "en"


def _from_locale() -> str:
    """Lingua del SISTEMA (LC_ALL, LC_MESSAGES, LANGUAGE, LANG): «it…» = italiano, ogni altra = inglese; senza nulla, DEFAULT_LANG."""
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        v = os.environ.get(var, "").strip().lower()
        if v and v not in ("c", "posix") and not v.startswith(("c.", "posix.")):
            return "it" if v.startswith("it") else "en"
    return _windows_lang() or DEFAULT_LANG


def _windows_lang() -> str:
    """Windows non imposta LANG: si chiede la lingua dell'interfaccia (0x10 = italiano). '' altrove o se non si sa."""
    if os.name != "nt":
        return ""
    try:
        import ctypes
        code = int(ctypes.windll.kernel32.GetUserDefaultUILanguage()) & 0x3FF   # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return ""
    return "" if not code else "it" if code == 0x10 else "en"


def from_accept(header: str) -> str:
    """Lingua del browser/telefono (Accept-Language): la prima lingua nota; vuota se assente."""
    for part in (header or "").split(","):
        from .languages import from_tag
        code = from_tag(part.split(";")[0])
        if code in LANGS or code in extras():
            return code
        if code:
            return "en"
    return ""


def _chosen() -> str:
    """Lingua scelta sul PC con /lingua (questa sessione, poi quella salvata): it, en o una aggiuntiva; '' se non è mai stata scelta."""
    if _override:
        return _override
    try:
        return _saved_file().read_text(encoding="utf-8").strip().lower()[:2]
    except OSError:
        return ""


def lang() -> str:
    """Lingua di BASE dei testi del programma: it | en (una lingua aggiuntiva ha come base l'inglese)."""
    env = os.environ.get("VABS_LANG", "").strip().lower()[:2]
    if env in LANGS:
        return env
    if _ctx.get() in LANGS:
        return _ctx.get()
    code = _chosen()
    if code in LANGS:
        return code
    return "en" if code and code in extras() else _from_locale()


def web_lang() -> str:
    """Lingua VERA scelta: per la pagina, la voce, la frase di avvio e le risposte. Prima quella della richiesta (browser), poi quella del PC."""
    if os.environ.get("VABS_LANG", "").strip().lower()[:2] in LANGS:
        return lang()
    if _xctx.get() or _ctx.get() in LANGS:
        return _xctx.get() or _ctx.get()
    code = _chosen()
    return code if code and code in extras() else lang()


def web_t(text: str) -> str:
    """Una frase del catalogo della PAGINA nella lingua scelta lì (tutte): per ciò che il server fa dire alla voce."""
    wl = web_lang()
    if wl in extras():
        from .i18n_web import catalog
        return catalog(wl).get(text, text)
    if wl == "en":
        from .i18n_en import WEB
        return WEB.get(text, text)
    return text


def lang_key() -> str:
    """Come lang() ma distingue anche le lingue aggiuntive (per capire se i prompt vanno rifatti)."""
    return web_lang()


def set_lang(code: str, save: bool = True) -> str:
    """Cambia lingua adesso (e la ricorda per i prossimi avvii). Restituisce il codice valido, o '' se sconosciuto."""
    global _override
    code = code.strip().lower()[:2]
    if code not in LANGS and code not in extras():
        return ""
    _override = code
    if save:
        p = _saved_file()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(code + "\n", encoding="utf-8")
        os.chmod(p, 0o600)
    return code


def is_en() -> bool:
    return lang() == "en"


# ------------------------------------------------------------------ catalogo
def _fields(key: str) -> list[str] | None:
    """Nomi dei segnaposto di una voce, in ordine; None se la voce non è un formato valido."""
    try:
        parts = list(string.Formatter().parse(key))
    except ValueError:
        return None
    names, auto = [], 0
    for _lit, field, _spec, _conv in parts:
        if field is None:
            continue
        if field == "":
            field, auto = str(auto), auto + 1
        names.append(field)
    return names


class _Catalog:
    def __init__(self, table: dict[str, str]) -> None:
        self.exact: dict[str, str] = {}
        self.patterns: list[tuple[str, re.Pattern[str], list[str], str, bool]] = []
        for it, en in table.items():
            names = _fields(it)
            if not names:
                plain = it.replace("{{", "{").replace("}}", "}") if names is not None else it
                self.exact[plain] = en.replace("{{", "{").replace("}}", "}") if names is not None else en
                continue
            rx, chunks = [], []
            for lit, field, _spec, _conv in string.Formatter().parse(it):
                if lit:
                    rx.append(re.escape(lit))
                    chunks.append(lit)
                if field is not None:
                    rx.append("(.+?)")
            longest = max(chunks, key=len) if chunks else ""
            if len(longest) < 3:      # solo segnaposto e simboli: troppo generica
                continue
            self.patterns.append((longest, re.compile("^" + "".join(rx) + "$", re.S), names, en, "\n" in it))
        self.patterns.sort(key=lambda p: -len(p[0]))     # le voci più specifiche prima

    def line(self, s: str) -> str | None:
        hit = self.exact.get(s)
        if hit is not None:
            return hit
        multi = "\n" in s
        for longest, rx, names, en, key_multi in self.patterns:
            if longest not in s or (multi and not key_multi):   # un segnaposto non deve inghiottire altre righe
                continue
            m = rx.match(s)
            if m:
                vals: dict[str, str] = {}
                for n, v in zip(names, m.groups()):
                    vals[n] = _inner(v)   # un pezzo composto dentro un altro («ATTIVO (rete…; home…)»): anche lui
                try:
                    return _FMT.vformat(en, (), vals)
                except (ValueError, IndexError, KeyError, AttributeError):
                    return None
        return None


class _Fill(string.Formatter):
    """Segnaposto per nome o numero ({0}, {nome}); uno sconosciuto resta com'è invece di sollevare un errore."""

    def get_value(self, key: Any, args: Any, kwargs: Any) -> Any:
        return kwargs.get(key, kwargs.get(str(key), "{" + str(key) + "}"))

    def format_field(self, value: Any, format_spec: str) -> str:
        return str(value)   # il valore catturato è già testo formattato: niente specifiche (:.1f) su una stringa


_FMT = _Fill()


MESSAGES = Path(__file__).resolve().parent / "messages"   # messaggi del programma nelle altre lingue, un file JSON ciascuna


class _Two:
    """Il catalogo di una lingua aggiuntiva; ciò che manca (o non si adatta) resta in inglese."""

    def __init__(self, first: _Catalog, then: _Catalog) -> None:
        self.first, self.then = first, then

    def line(self, s: str) -> str | None:
        hit = self.first.line(s)
        return hit if hit is not None else self.then.line(s)


@lru_cache(maxsize=1)
def _english() -> _Catalog:
    from .i18n_en import EN
    return _Catalog(EN)


@lru_cache(maxsize=8)
def _other(code: str) -> _Two | None:
    try:
        table = json.loads((MESSAGES / f"{code}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    from .i18n_web import catalog
    return _Two(_Catalog({**catalog(code), **table}), _english())


def _catalog() -> _Catalog | _Two:
    code = web_lang()
    return (_other(code) if code not in LANGS else None) or _english()


_EDGE = re.compile(r"^(\s*(?:\[[^\]\s]*\]\s*)*[^\w\[«\"'(]*?\s*)(.*?)(\s*(?:\[/[^\]]*\]\s*)*)$", re.S)


def _tr_line(s: str) -> str:
    cat = _catalog()
    out = cat.line(s)
    if out is not None:
        return out
    m = _EDGE.match(s)       # simboli, spazi o markup rich all'inizio/fine: si traduce il centro
    if m and m.group(2) and m.group(2) != s:
        mid = cat.line(m.group(2))
        if mid is not None:
            return m.group(1) + mid + m.group(3)
    parts = _COLS.split(s)   # righe a colonne (diagnostica, tabelle di testo): ogni colonna è un testo a sé
    if len(parts) > 1:
        out = [p if i % 2 or not p.strip() else _tr_cell(p) for i, p in enumerate(parts)]
        if out != parts:
            return "".join(out)
    return s   # mai sostituzioni di pezzi dentro una frase: si traduce un testo intero (riga o colonna) o niente


_COLS = re.compile(r"(\s{2,}|\t| · | — |; )")
_DEPTH = [0]


def _inner(v: str) -> str:
    """Traduce il valore di un segnaposto solo se è a sua volta un testo del catalogo (un livello, mai di più)."""
    if _DEPTH[0] or not v.strip():
        return v
    _DEPTH[0] += 1
    try:
        return _tr_line(v)
    finally:
        _DEPTH[0] -= 1


def _tr_cell(s: str) -> str:
    cat = _catalog()
    out = cat.line(s)
    if out is not None:
        return out
    m = _EDGE.match(s)
    if m and m.group(2) and m.group(2) != s:
        mid = cat.line(m.group(2))
        if mid is not None:
            return m.group(1) + mid + m.group(3)
    return s


class RawStr(str):
    """Testo da mostrare COM'È: risposte dei modelli, output di comandi e file, dettagli delle conferme Sì/No."""


class Raw:
    """Oggetto rich da mostrare com'è (stesso motivo di RawStr)."""

    def __init__(self, obj: Any) -> None:
        self.obj = obj

    def __rich__(self) -> Any:
        return self.obj

    def __str__(self) -> str:
        return str(self.obj)

    def __getattr__(self, name: str) -> Any:   # per il resto si comporta come l'oggetto avvolto (es. .plain)
        if name == "obj":   # copia/pickle prima di __init__: niente ricorsione infinita
            raise AttributeError(name)
        return getattr(self.obj, name)


def raw(obj: Any) -> Any:
    return RawStr(obj) if isinstance(obj, str) else Raw(obj)


def tr(text: Any) -> Any:
    """Traduce un testo da mostrare (in italiano restituisce lo stesso oggetto). Accetta anche oggetti rich.
    Mai i testi marcati con raw(): ciò che si deve vedere esatto (comandi da approvare, output, risposte) resta esatto."""
    if not is_en() or text is None or isinstance(text, (RawStr, Raw)):
        return text
    if isinstance(text, str):
        if not text.strip():
            return text
        whole = _catalog().line(text)
        if whole is not None:
            return whole
        if "\n" in text:
            return "\n".join(_tr_line(ln) if ln.strip() else ln for ln in text.split("\n"))
        return _tr_line(text)
    return _tr_rich(text)


def _tr_rich(obj: Any) -> Any:
    try:
        from rich.markdown import Markdown
        from rich.panel import Panel
        from rich.table import Table
        from rich.text import Text
    except ImportError:
        return obj
    if isinstance(obj, Text):
        new = tr(obj.plain)
        if new == obj.plain:
            return obj
        t = Text(new, style=obj.style, justify=obj.justify, no_wrap=obj.no_wrap, end=obj.end)
        return t
    if isinstance(obj, Table):
        if isinstance(obj.title, str):
            obj.title = tr(obj.title)
        for col in obj.columns:
            if isinstance(col.header, str):
                col.header = tr(col.header)
            col._cells = [tr(c) if isinstance(c, (str, Text)) else c for c in col._cells]
        return obj
    if isinstance(obj, Panel):
        obj.renderable = tr(obj.renderable)
        if isinstance(obj.title, str):
            obj.title = tr(obj.title)
        return obj
    if isinstance(obj, Markdown):
        return Markdown(tr(obj.markup))
    return obj


def t(text: str, **kw: Any) -> str:
    """Testo scritto nel codice e formattato qui: t("Salvata in {p}", p=x)."""
    out = tr(text)
    return out.format(**kw) if kw else out


# ------------------------------------------------------------------ comandi in inglese → nomi originali
COMMANDS = {
    "/key": "/chiave", "/notes": "/note", "/diagnostics": "/diagnostica", "/repair": "/ripara", "/brain": "/cervello",
    "/selftest": "/autocollaudo", "/undo": "/annulla", "/language": "/lingua", "/lang": "/lingua", "/shutdown": "/spegni", "/pair": "/collega", "/links": "/collegamenti", "/folder": "/cartella", "/attach": "/allega", "/screen": "/schermo",
}
ARGS = {   # sottocomandi in inglese (solo come parola intera)
    "active": "attive", "closed": "chiuse", "scheduled": "programmate", "last": "ultima", "remove": "togli",
    "how": "come", "install": "installa", "outcomes": "esiti", "retry": "riprova", "only": "solo",
    "all": "tutto", "screen": "schermo", "list": "lista", "full": "completo", "quick": "rapido",
    "parallel": "parallelo", "restore": "ripristina",
}
_ARG_KEEP = {   # comandi in cui una di queste parole inglesi ha già un significato proprio (non va cambiata)
    "/free": {"all"}, "/watch": {"remove", "list"}, "/jobs": {"remove", "list"},
}


def norm_command(line: str) -> str:
    """«/undo list» → «/annulla lista». Un comando italiano o sconosciuto resta com'è."""
    if not line.startswith("/"):
        return line
    head, _, rest = line.partition(" ")
    cmd = COMMANDS.get(head.lower(), head)
    if rest:
        keep = _ARG_KEEP.get(cmd, set())
        words = rest.split(" ")
        if words and words[0].lower() in ARGS and words[0].lower() not in keep:
            words[0] = ARGS[words[0].lower()]
        rest = " ".join(words)
    return cmd + (" " + rest if rest else "")


_LABEL_WORDS = {"percorso": "path", "lingua": "language", "nome": "name", "aggiungi": "add", "MINUTI": "MINUTES", "ORE": "HOURS", "annulla": "cancel", "stato": "status"}   # parole segnaposto dell'aiuto (non argomenti veri: non vanno in ARGS)


def cmd_label(label: str) -> str:
    """Nome di un comando come lo vede chi usa l'inglese («/annulla [lista]» → «/undo [list]»)."""
    if not is_en():
        return label
    inv = {v: k for k, v in COMMANDS.items() if k != "/lang"}
    inv_args = {v: k for k, v in ARGS.items()}
    head, _, rest = label.partition(" ")
    head = inv.get(head, head)
    inv_args.update(_LABEL_WORDS)
    rest = re.sub(r"[A-Za-zàèéìòù]+", lambda m: inv_args.get(m.group(0), m.group(0)), rest)
    return head + (" " + rest if rest else "")


IT_OPTIONS = {"--diagnostica", "--controlli", "--autocollaudo", "--web-token-nuovo", "--web-pubblico",
              "--dispositivi", "--ollama-permesso", "--web-cartelle", "--schermo"}   # hanno un alias inglese in main.py
METAVARS = {"TESTO": "TEXT", "STATO": "STATE", "PORTA": "PORT", "AZIONE": "ACTION", "NOME": "NAME",
            "ORE|off|stato": "HOURS|off|status", "completo|rapido|parallelo|ripristina": "full|quick|parallel|restore",
            "CARTELLA": "FOLDER", "MINUTI": "MINUTES"}
VALUE_OPTIONS = ("--autocollaudo", "--selftest", "--history")   # le opzioni inglesi sono alias in main.py


def argv(args: list[str]) -> list[str]:
    """Valori inglesi noti delle opzioni → italiani («--selftest quick» → «--selftest rapido»)."""
    out = list(args)
    for i, a in enumerate(out):
        name, eq, val = a.partition("=")
        if eq and name in VALUE_OPTIONS and val in ARGS:
            out[i] = name + "=" + ARGS[val]
        elif i and out[i - 1] in VALUE_OPTIONS and a in ARGS:
            out[i] = ARGS[a]
    return out


# ------------------------------------------------------------------ uscite: console rich e stdout/stderr semplici
class _TrStream:
    """stdout/stderr che traduce riga per riga (print() dei comandi da riga di comando). Il resto passa invariato."""

    def __init__(self, raw: Any) -> None:
        self._vabs_raw = raw
        self._buf = ""

    def write(self, s: str) -> int:
        self._buf += s
        if "\n" in self._buf:
            done, _, self._buf = self._buf.rpartition("\n")
            self._vabs_raw.write(tr(done) + "\n")
        return len(s)

    def flush(self) -> None:
        if self._buf:
            self._vabs_raw.write(tr(self._buf))
            self._buf = ""
        self._vabs_raw.flush()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._vabs_raw, name)


def install_streams() -> None:
    """In inglese: print() su stdout/stderr passa da tr(). In italiano non cambia niente."""
    import atexit
    import sys
    if not is_en():
        return
    for name in ("stdout", "stderr"):
        cur = getattr(sys, name)
        if cur is not None and not isinstance(cur, _TrStream):
            wrapped = _TrStream(cur)
            setattr(sys, name, wrapped)
            atexit.register(wrapped.flush)


def raw_stream(f: Any) -> Any:
    return getattr(f, "_vabs_raw", f)


def console(**kw: Any) -> Any:
    """Console rich che traduce ciò che stampa e i prompt di input()."""
    import sys

    from rich.console import Console

    class TrConsole(Console):
        @property   # type: ignore[override]
        def file(self) -> Any:
            return raw_stream(self._file or (sys.stderr if self.stderr else sys.stdout))

        @file.setter
        def file(self, value: Any) -> None:
            self._file = value

        def print(self, *objects: Any, **k: Any) -> None:  # type: ignore[override]
            super().print(*(tr(o) for o in objects), **k)

        def input(self, prompt: Any = "", **k: Any) -> str:  # type: ignore[override]
            return super().input(tr(prompt), **k)

    return TrConsole(**kw)


# mai «detail» (il comando o la modifica da approvare deve restare esatto) né i testi dei modelli
PAYLOAD_KEYS = {"text", "title", "label", "message", "error", "lines", "options", "hint", "summary", "commands"}


def tr_payload(obj: Any, keys: set[str] = PAYLOAD_KEYS) -> Any:
    """Traduce i campi di testo (keys) di un evento o di una risposta JSON dell'app web. Mai i testi del modello."""
    if not is_en():
        return obj
    if isinstance(obj, dict):
        return {k: (_deep(v) if k in keys else (tr_payload(v, keys) if isinstance(v, (dict, list)) else v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [tr_payload(v, keys) for v in obj]
    return obj


def _deep(v: Any) -> Any:
    if isinstance(v, str):
        return tr(v)
    if isinstance(v, list):
        return [_deep(x) for x in v]
    if isinstance(v, dict):
        return {k: (_deep(x) if k in PAYLOAD_KEYS or k in ("label", "desc", "name") and isinstance(x, str) else x)
                for k, x in v.items()}
    return v


def web_catalog_json() -> str:
    """Catalogo per la pagina web (tradotta nel browser), sicuro dentro <script type="application/json">."""
    import json
    wl = web_lang()
    if wl in extras():
        from .i18n_en import WEB as EN_WEB
        from .i18n_web import catalog
        return json.dumps({**EN_WEB, **catalog(wl)}, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    if not is_en():
        return "{}"
    from .i18n_en import WEB
    return json.dumps(WEB, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def reply_rule() -> str:
    """istruzione di lingua per i modelli gratuiti che rispondono all'utente (Agent._system_text). In inglese è
    prompt_suffix (la stessa di Claude); in italiano l'istruzione esplicita. È un'istruzione al modello, non una garanzia."""
    if is_en():
        return prompt_suffix()
    return "\nIMPORTANTE: l'interfaccia è in italiano. Rispondi sempre all'utente in italiano."


def prompt_suffix() -> str:
    """Da aggiungere alle istruzioni dei modelli che rispondono all'utente: con l'inglese, rispondere in inglese."""
    x = web_lang()
    if x in extras():
        return (f"\nIMPORTANT: the user chose {english_name(x)} as the interface language. Always reply to the user in "
                f"{english_name(x)}, even where these instructions say to reply in Italian or English.")
    return ("\nIMPORTANT: the user interface is in English. Always reply to the user in English, "
            "even where these instructions say to reply in Italian.") if is_en() else ""
