"""
vabs/sanitizer.py — Middleware di privacy (ingresso/uscita) per le API cloud.

IN USCITA verso l'LLM  : redact/redact_messages sostituiscono segreti e dati personali
                         con segnaposto stabili e reversibili: [REDACTED_KEY_1], [REDACTED_IP_2]...
IN ENTRATA dall'LLM    : restore/restore_obj/StreamRestorer rimettono i valori originali
                         (testo in streaming, argomenti dei tool, percorsi, comandi...).

La mappa segnaposto -> originale vive SOLO in RAM: non viene mai scritta su disco né loggata.
Lo stesso valore riceve sempre lo stesso segnaposto (coerenza tra i turni della conversazione).

Cosa oscura:
  - blocchi di chiavi private (PEM/OpenSSH)
  - token noti (OpenAI/OpenRouter sk-, Groq gsk_, Google AIza, GitHub ghp_/github_pat_, Slack, AWS, HF, GitLab, npm)
  - JWT, header "Bearer ...", password dentro URL (scheme://user:PASS@host)
  - assegnazioni tipo password=..., "api_key": "...", TOKEN: ... (.env, YAML, JSON, shell)
  - gli stessi nomi con valore su più righe (triple virgolette, blocchi YAML «|» e «>»)
  - valori letterali delle variabili d'ambiente sensibili e dei file .env, anche trasformati: base64, base32,
    esadecimale e decimale, rovesciati, codifica URL, spezzati su più righe, viste di od/hexdump/xxd
  - email, indirizzi IPv4 (privati e pubblici; loopback/0.0.0.0 esclusi) e IPv6 in forma estesa
  - /home/<utente> e il nome utente locale

Limiti noti (vedi README): è un filtro a regex, non un DLP. IPv6 compresso (::) e segreti
"senza forma" (es. una password in prosa) non sono riconoscibili: .agentignore resta la prima difesa.

Self-test:  python -m vabs.sanitizer
"""
from __future__ import annotations

import copy
import getpass
import json
import os
import re
from collections import Counter
from itertools import compress
from pathlib import Path
from typing import Any, Callable, Iterable

__all__ = ["Sanitizer", "StreamRestorer"]

_MARK = "[REDACTED_"
_PH_RE = re.compile(r"\[REDACTED_[A-Z]+_\d+\]")

_SENSITIVE_ENV_NAME = re.compile(
    r"(KEY|TOKEN|SECRET|PASS|PWD|CREDENTIAL|AUTH|PRIVATE|COOKIE|DSN|SIGNATURE)", re.I
)
_GENERIC_USERS = {"root", "user", "admin", "debian", "ubuntu", "test", "guest", "pi"}

_B = r"(?<![A-Za-z0-9_])"  # confine sinistro per i token noti
_TOKEN_RE = re.compile(
    _B
    + "(?:"
    + "|".join(
        [
            r"sk-[A-Za-z0-9_\-]{20,}",
            r"gsk_[A-Za-z0-9]{20,}",
            r"AIza[0-9A-Za-z_\-]{30,}",
            r"AQ\.[0-9A-Za-z_\-]{30,}",   # chiavi Google nuove, poi Cerebras, xAI e NVIDIA
            r"csk-[A-Za-z0-9]{20,}",
            r"xai-[A-Za-z0-9]{20,}",
            r"nvapi-[A-Za-z0-9_\-]{20,}",
            r"gh[pousr]_[A-Za-z0-9]{30,}",
            r"github_pat_[A-Za-z0-9_]{30,}",
            r"xox[abprs]-[A-Za-z0-9\-]{10,}",
            r"AKIA[0-9A-Z]{16}",
            r"hf_[A-Za-z0-9]{30,}",
            r"glpat-[A-Za-z0-9_\-]{20,}",
            r"npm_[A-Za-z0-9]{30,}",
        ]
    )
    + ")"
)

_PEM_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----"
)
_JWT_RE = re.compile(_B + r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")
_BEARER_RE = re.compile(r"(?i)\bbearer\s+([A-Za-z0-9\-._~+/]{16,}=*)")
# la password può contenere @ (vale l'ultima); virgolette e separatori fermano, per non invadere il testo vicino
_URLCRED_RE = re.compile(r"""(?<=://)[^/\s:@]*:([^/\s@]+(?:@[^/\s@"'`<>?,;)\]}\\]*)*)(?=@)""")
_SECRET_NAME = (
    # il nome si legge una volta sola, dal suo inizio: cercare la parola da ogni posizione dava tempo quadratico
    r"(?=[A-Za-z0-9_.\-]*?(?:password|passwd|passphrase|pwd|secret|token|api[_\-]?key|apikey"
    r"|access[_\-]?key|private[_\-]?key|credential))(?P<name>[A-Za-z0-9_.\-]+)"
)
_ASSIGN_RE = re.compile(
    # «class TokenStore:» con la docstring sotto non è una chiave. Si scarta qui, prima di leggere: così un
    # «password=…» scritto DENTRO la docstring si vede ancora
    r"(?i)(?<![A-Za-z0-9_.\-])(?!(?<=\bclass )\w+:[ \t]*\r?\n(?:[ \t]*\r?\n)*[ \t]*(?:\"{3}|'{3}|\"[^\"\r\n]* [^\"\r\n]*\"|'[^'\r\n]* [^'\r\n]*'))" + _SECRET_NAME +
    # chiave tra virgolette anche con \" (JSON nel JSON) e d["password"]; annotazione «: str =». A capo solo se
    # segue una virgoletta o un valore solo sulla riga (prima «if not password:\n    return» diventava segreto)
    r"(?P<sep>(?:\\*[\"'])?\]?(?:[ \t]*:[ \t]*(?:str|bytes|Optional\[str\]|str \| None)[ \t]*=[ \t]*"
    r"|[ \t]*[=:][ \t]*(?:\r?\n[ \t]*(?=\\*[\"'])|\r?\n[ \t]+(?=[^\s\"'():]{6,}[ \t]*(?:\r?\n|$)))?))"
    r"(?:(?<![A-Za-z])[fFbBrRuU]{1,2}(?=[\"']))?"
    r"(?P<bs>\\+(?=[\"']))?(?P<q>[\"'])?(?:(?P=q){2})?"
    # tra virgolette vale TUTTO fino alla virgoletta che chiude (spazi compresi)
    r"(?P<val>"
    r"(?(bs)(?<=[\"'])(?:(?!\\*(?P=q))[^\r\n]){6,256}?(?=\\*(?P=q))"
    # «"password:", value» è codice: la virgoletta CHIUDEVA la stringa
    r"|(?<=[\"'])(?!\s*[,+)\]}](?:\s|$))(?:\\.|(?!(?P=q))[^\\\r\n]){6,256}(?=(?P=q)))"
    # «tokens = command.split» è una chiamata, non un segreto
    # # dentro il valore ne fa parte (un commento ha uno spazio prima); in testa solo «=#…» e non un colore.
    # «this.#campo» è un campo privato JavaScript
    r"|(?![A-Za-z_]\w*(?:\.\w+)+\()(?![A-Za-z_$][\w$]*(?:\.[\w$]+)*\.#)"
    r"(?:[^\s\"'#,;(){}\[\]<>\\]|(?<==)#(?!(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})(?![A-Za-z0-9_])))"
    r"[^\s\"',;(){}\[\]<>\\]{5,})"
)
# valori su più righe. Si cerca solo l'intestazione, poi si scorre in avanti (niente tempo quadratico).
# Triple virgolette: solo sulla stessa riga di «=» o di «"chiave":» (una docstring sotto «class Token:» non è un valore)
_TRIPLE_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_.\-])" + _SECRET_NAME +
    r"(?:(?:\\*[\"'])?\]?[ \t]*(?::[ \t]*(?:str|bytes|Optional\[str\]|str \| None)[ \t]*)?=|\\*[\"']\]?[ \t]*:)"
    r"[ \t]*[fFbBrRuU]{0,2}(?P<q>\"{3}|'{3})(?![\"'),])"
)
# Blocco YAML «chiave: |» o «>», anche dentro la vista numerata di read_file (NNN<TAB>)
_YAML_RE = re.compile(
    r"(?im)^(?P<num>[ \t]*\d+\t)?(?P<ind>[ \t]*)(?:-[ \t]+)?(?P<kq>[\"']?)" + _SECRET_NAME +
    r"(?P=kq)[ \t]*:[ \t]*[|>][+\-0-9]{0,3}(?:[ \t]+#[^\r\n]*)?[ \t]*\r?\n"
)
_NUM_RE = re.compile(r"[ \t]*\d+\t")
# lo stesso blocco dentro un diff (+, -, spazio in prima colonna) o nell'uscita di grep, con o senza -n
# (file:12: / file-13- / 12: / file: / file-). Il corpo deve avere lo STESSO nome di file dell'intestazione (_grep_col).
_HUNK_RE = re.compile(r"(?m)^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@")
_DIFF_COL_RE = re.compile(r"[+\- ]")
_YAML_TAIL = _YAML_RE.pattern.split(r"(?P<num>[ \t]*\d+\t)?", 1)[1]
_YAML_DIFF_RE = re.compile(r"(?im)^(?P<num>[+\- ])" + _YAML_TAIL)
_YAML_GREP_RE = re.compile(r"(?im)^(?P<num>(?:[^\s:][^:\r\n]{0,300}:)?\d{1,7}:|[^\s:][^:\r\n]{0,300}:|"
                           r"(?:[^\s:][^:\r\n]{0,300}?-)?\d{1,7}-)" + _YAML_TAIL)


def _grep_col(head: str) -> re.Pattern[str]:
    """Prefisso delle righe che seguono «head» (file:12:, 12:, file:): stesso file, altro numero, «:» o «-»."""
    m = re.fullmatch(r"(?:(.*)[:\-])?\d{1,7}[:\-]", head)
    if m is None:
        return re.compile(re.escape(head[:-1]) + r"[:\-]")
    return re.compile((re.escape(m.group(1)) + r"[:\-]" if m.group(1) else "") + r"\d{1,7}[:\-]")


_REF_RE = re.compile(r"\$\{\{[^}]*\}\}|\$\{?\w+\}?|\{[\w.\[\]]*\}|\\")   # riferimenti, non segreti
_PH_SPLIT_RE = re.compile(f"({_PH_RE.pattern})")
_OPEN_LINES = 100   # stringa non chiusa (lettura parziale): quante righe oscurare al massimo
# nomi che indicano una credenziale (finiscono così) e nomi che indicano invece un conteggio o un limite
_CRED_NAME_RE = re.compile(r"(?:password|passwd|passphrase|pwd|secret|token|api[_\-]?key|access[_\-]?key|private[_\-]?key)$")
_COUNTER_RE = re.compile(r"max|min|limit|count|num|total")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]{1,128}@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
_IPV4_RE = re.compile(
    r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?!\d)(?!\.\d)"
)
_IPV6_RE = re.compile(r"(?<![\w:.])(?:[0-9a-fA-F]{1,4}:){3,7}[0-9a-fA-F]{1,4}(?![\w:.])")
# anche macOS (/Users) e Windows (\Users, anche raddoppiate nel JSON). Un nome con spazi solo se segue il separatore.
# «/users/» minuscolo con la barra normale resta: sono gli indirizzi delle API.
_HOME_RE = re.compile(r"(?:(?<=/home/)|(?<=/Users/)|(?<=(?i:\\users\\))|(?<=(?i:\\\\users\\\\))|(?<=(?i:\\\\\\\\users\\\\\\\\)))"
                      r"(?:[\w.\-]+(?:'\w+)*(?: [\w.\-]+(?:'\w+)*){0,3}(?=[\\/])"
                      # «Mario Rossi», «O'Brien», «Jean (PC)» anche a fine riga
                      r"|[\w.\-]+(?:'\w+)*(?: (?:[A-Z][\w.\-]*(?:'\w+)*|\([\w.\-]+\))){0,3}(?=[\"\r\n]|'(?!\w)|$)"
                      r"|[\w.\-]+(?:'\w+)*)")

# valori noti TRASFORMATI. Sotto gli 8 caratteri i valori di un .env sono quasi sempre impostazioni (true, 5432, test12) e
# in base64 ne resterebbero 7 caratteri certi: troppo pochi. Una parola o un numero soli («production», «20261230») contano da 16.
_CODED_MIN, _CODED_WORD = 8, 16
_WORD_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+|\d+")
_B64 = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
_WS = b" \t\r\n\x0b\x0c"
_HEXSEP = _WS + b":,-'\""
_URLSAFE = bytes.maketrans(b"-_", b"+/")
_KEEP = {d: bytes(c not in d for c in range(256)) for d in (_WS, _HEXSEP, b"\0")}
# a inizio riga: posizione (`od`, `hexdump`, `xxd`), numero (`cat -n`, read_file), file e numero (`grep -n`)
_HEAD_RE = re.compile(rb"(?m)^[ \t]*(?:[0-9a-f]{6,16}:?(?=[ \t])|\d{1,7}\t|[|>#]{1,2}(?=[ \t])|[^\s:]{1,200}:(?:\d{1,7}:)?)[ \t]*")
_DIFF_HEAD_RE = re.compile(rb"(?m)^[+\- ]")
_DUMP_RE = re.compile(rb"(?m)^([ \t]*[0-9a-f]{6,16}(?::[ ](?:[0-9a-f]+ )*[0-9a-f]+(?=  |\r?$)|(?:[ \t]+[0-9a-f]{2,22})+(?=[ \t]*(?:[|>]|\r?$))))([^\r\n]*)")
_DUMP_BARE_RE = re.compile(rb"(?m)^(?:[ \t]+[0-9a-f]{2,22}){2}")   # `od -An`
_ESC_RE = re.compile(rb"%([0-9a-fA-F]{2})|\\x([0-9a-fA-F]{2})|\\u00([0-9a-fA-F]{2})|\\([^\w\s])")   # URL, Python, JSON, shell


def is_distinctive(v: str) -> bool:
    """Un valore che non si trova per caso in un testo qualunque."""
    return len(v) >= _CODED_MIN and len(set(v)) >= 5 and not (len(v) < _CODED_WORD and _WORD_RE.fullmatch(v))


def _blank(m: re.Match[bytes]) -> bytes:
    return b" " * len(m.group(0))


def _unescape(m: re.Match[bytes]) -> bytes:   # stessa lunghezza: il carattere dietro a byte nulli, che poi si saltano
    code, uni, char = m.group(1) or m.group(2), m.group(3), m.group(4)
    return (bytes([int(code, 16)]) if code else chr(int(uni, 16)).encode() if uni else char).rjust(len(m.group(0)), b"\0")


def _cores(value: bytes, bits: int, alphabet: bytes) -> list[tuple[bytes, int, int]]:
    """base64/base32 di «value» in mezzo ad altro testo: per ogni allineamento i caratteri che dipendono solo da lui, e se
    quello prima e quello dopo ne contengono un pezzo."""
    out, n = [], int.from_bytes(value, "big")
    for k in range(bits // 2 if bits == 6 else bits):
        a, end = -(-8 * k // bits), 8 * (k + len(value))
        b = end // bits
        out.append((bytes(alphabet[n >> (end - bits * (i + 1)) & (1 << bits) - 1] for i in range(a, b)), int(8 * k % bits > 0), int(end % bits > 0)))
    return out


def _words(value: bytes, size: int, fmt: str) -> list[tuple[bytes, int, int]]:
    """Come lo scrivono `od` e `hexdump`: parole di «size» byte, il meno significativo per primo."""
    out = []
    for k in range(size):
        body = value[k: k + (len(value) - k) // size * size]
        if len(body) >= 6:
            w = len(fmt % 0)
            out.append(("".join(fmt % int.from_bytes(body[i:i + size], "little") for i in range(0, len(body), size)).encode(),
                        w * (k > 0), w * (len(body) + k < len(value))))
    return out


_ASSIGN_SKIP_PREFIX = ("os.", "process.", "env.", "self.", "config.", "settings.", "args.", "$", "<", "%", "{{")
_ASSIGN_SKIP_VALUES = {"true", "false", "none", "null", "undefined", "required", "optional", "string", "continue", "return", "raise"}


def _is_ui_text(m: re.Match[str]) -> bool:
    """«"chiede password": "asks for the password"» è un testo d'interfaccia: chiave E valore sono frasi."""
    quote = m.group("sep")[:1]
    if quote not in "\"'" or " " not in m.group("val"):
        return False
    before = m.string[m.string.rfind("\n", 0, m.start()) + 1:m.start()]
    i = before.rfind(quote)
    return i >= 0 and " " in before[i + 1:] + m.group("name")


class Sanitizer:
    def __init__(
        self,
        env_files: Iterable[str | Path] = (".env",),
        extra_secrets: Iterable[str] = (),
        enabled: bool = True,
    ) -> None:
        self.enabled = enabled
        self._fwd: dict[str, str] = {}   # originale -> segnaposto
        self._rev: dict[str, str] = {}   # segnaposto -> originale
        self._counters: Counter[str] = Counter()
        self._literals: dict[str, str] = {}  # valore -> kind
        self._lit_re: re.Pattern[str] | None = None
        self._coded: dict[str, list[tuple[bytes, int, int, str]]] | None = None
        self.stats: Counter[str] = Counter()
        self._env_files = [Path(p) for p in env_files]

        user = ""
        try:
            user = getpass.getuser()
        except Exception:
            pass
        if len(user) >= 5 and user.lower() not in _GENERIC_USERS:
            self.add_secret(user, "USER")
        for s in extra_secrets:
            self.add_secret(s, "KEY")
        self.refresh_env()

    # ------------------------------------------------------------------ gestione segreti
    def add_secret(self, value: str, kind: str = "ENV") -> None:
        """Registra un valore letterale da oscurare ovunque compaia."""
        value = (value or "").strip()
        if len(value) < 5 or value in self._literals:
            return
        self._literals[value] = kind
        self._lit_re = self._coded = None

    def refresh_env(self) -> None:
        """Rilegge os.environ e i file .env: da richiamare dopo load_dotenv()."""
        for name, val in os.environ.items():
            if (
                _SENSITIVE_ENV_NAME.search(name)
                and len(val) >= 8
                and not val.startswith("/")
                and not val.isdigit()
            ):
                self.add_secret(val, "ENV")
        try:
            from dotenv import dotenv_values  # import pigro: il self-test funziona anche senza
        except Exception:
            dotenv_values = None  # type: ignore[assignment]
        for path in self._env_files:
            if dotenv_values and path.is_file():
                for val in dotenv_values(path).values():
                    if val and len(val) >= 6 and val.lower() not in _ASSIGN_SKIP_VALUES:
                        self.add_secret(val, "ENV")

    def _placeholder(self, kind: str, original: str, key: str = "") -> str:
        ph = self._fwd.get(key or original)
        if ph is None:
            self._counters[kind] += 1
            ph = f"[REDACTED_{kind}_{self._counters[kind]}]"
            self._fwd[key or original] = ph
            self._rev[ph] = original
        self.stats[kind] += 1
        return ph

    # ------------------------------------------------------------------ redazione (verso l'LLM)
    def _sub(
        self,
        text: str,
        pattern: re.Pattern[str],
        kind: str | Callable[[re.Match[str]], str],
        group: int | str = 0,
        skip: Callable[[str], bool] | None = None,
        skip_match: Callable[[re.Match[str]], bool] | None = None,
    ) -> str:
        def repl(m: re.Match[str]) -> str:
            target = m.group(group)
            if not target or _MARK in target or (skip and skip(target)) or (skip_match and skip_match(m)):
                return m.group(0)
            k = kind(m) if callable(kind) else kind
            ph = self._placeholder(k, target)
            if group == 0:
                return ph
            a, b = m.span(group)
            s = m.start()
            return m.group(0)[: a - s] + ph + m.group(0)[b - s :]

        return pattern.sub(repl, text)

    @staticmethod
    def _forms(values: dict[str, str]) -> dict[str, list[tuple[bytes, int, int, str]]]:
        """come può comparire un valore noto, per vista: (forma, caratteri in più prima e dopo, tipo)."""
        out: dict[str, list[tuple[bytes, int, int, str]]] = {"t": [], "h": [], "dump": [], "u": []}
        for v, kind in values.items():
            if kind in ("USER", "EMAIL", "IP") or len(v) < 5:
                continue
            raw = v.encode("utf-8", "surrogatepass")
            out["u"] += [(x, 0, 0, kind) for x in {raw, raw.replace(b" ", b"+")}]
            if not is_distinctive(v):
                continue
            text, solid = [*_cores(raw, 6, _B64), *_cores(raw, 5, _B64[:26] + b"234567")], "".join(v.split())
            if is_distinctive(solid):
                text.append((solid[::-1].encode("utf-8", "surrogatepass"), 0, 0))
            if len(solid) >= _CODED_WORD and re.search(r"\d", v) and re.search(r"[^\W\d]", v):   # spezzato (`fold`): solo se è da chiave
                text.append((raw, 0, 0))
            if b" " in raw:   # URL: «una+frase+segreta»
                text.append((raw.replace(b" ", b"+"), 0, 0))
            out["t"] += [(x.translate(_URLSAFE, _WS), a, b, kind) for x, a, b in text]
            out["h"] += [(raw.hex().encode(), 0, 0, kind), ("".join(map(str, raw)).encode(), 0, 0, kind)]   # anche in decimale (`od -tu1`)
            out["dump"] += [(x, a, b, kind) for x, a, b in ((b"".join(b"%03o" % c for c in raw), 0, 0), *_words(raw, 2, "%06o"),
                                                           *(w for n in (2, 4, 8) for w in _words(raw, n, f"%0{2 * n}x")))]
        return out

    def redact_coded(self, text: str, values: dict[str, str] | None = None) -> str:
        """i valori noti (o quelli dati: {valore: tipo}) scritti in un'altra forma. Le viste hanno la stessa lunghezza del
        testo, meno i separatori: da una posizione trovata si torna al testo vero senza cercare due volte."""
        if not self.enabled or not text:
            return text
        if values is None:
            forms = self._coded = self._coded or self._forms(self._literals)
        else:
            forms = self._forms(values)
        if not forms["u"]:
            return text
        raw = text.encode("utf-8", "surrogatepass")
        base = raw.replace(b"\\n", b"  ")   # a capo dentro una stringa JSON o Python
        spans: list[tuple[int, int, str, re.Pattern[bytes] | None]] = []

        def look(flat: bytes, needles: list[tuple[bytes, int, int, str]], drop: bytes, head: re.Pattern[bytes] | None = None, eol: bool = False) -> None:
            packed, pos = flat.translate(None, drop), None
            for x, a, b, kind in needles:
                i = packed.find(x)
                while i >= 0:
                    pos = pos or list(compress(range(len(flat)), flat.translate(_KEEP[drop])))
                    start, end = pos[max(0, i - a)], pos[min(len(pos), i + len(x) + b) - 1] + 1
                    if drop == b"\0":   # il «%7» di «%73» sta prima della posizione trovata
                        start = pos[i - 1] + 1 if i else 0
                    if eol:   # a destra c'è lo stesso testo in chiaro, a pezzi
                        end = (raw.find(b"\n", end) + 1 or len(raw) + 1) - 1
                    while start and raw[start] & 0xC0 == 0x80:   # mai a metà di un carattere
                        start -= 1
                    while end < len(raw) and raw[end] & 0xC0 == 0x80:
                        end += 1
                    if drop != b"\0" or raw[start:end] != x:   # in chiaro: non è affare di questa funzione
                        spans.append((start, end, kind, head))
                    i = packed.find(x, i + len(x))

        low = base.lower()
        for head in [None] + [_HEAD_RE] * bool(_HEAD_RE.search(base)) + [_DIFF_HEAD_RE] * bool(_HUNK_RE.search(text)):
            flat = head.sub(_blank, base) if head else base
            look(flat.translate(_URLSAFE), forms["t"], _WS, head)
            look(flat.lower().replace(b"0x", b"  "), forms["h"], _HEXSEP, head)
        dump, rows = _DUMP_RE.subn(lambda m: _HEAD_RE.sub(_blank, m.group(1)) + b" " * len(m.group(2)), low)
        if rows or _DUMP_BARE_RE.search(low):
            look(dump, forms["h"] + forms["dump"], _HEXSEP, _HEAD_RE, eol=rows > 0)
        plain = _ESC_RE.sub(_unescape, raw)
        if plain != raw:
            look(_ESC_RE.sub(_unescape, plain), forms["u"], b"\0")   # due volte: %2540
        if not spans:
            return text
        out, done = [], 0
        for start, end, kind, head in sorted(spans, key=lambda s: (s[0], -s[1])):
            if end > done:
                start = max(start, done)
                out += [raw[done:start], self._hide_span(raw[start:end], kind, head)]
                done = end
        return (b"".join(out) + raw[done:]).decode("utf-8", "surrogatepass")

    def _hide_span(self, span: bytes, kind: str, head_re: re.Pattern[bytes] | None) -> bytes:
        """Un segnaposto per riga: a capo, numeri di riga e posizioni restano, così un file si può riscrivere com'era."""
        whole, out = span.decode("utf-8", "surrogatepass"), []
        for i, line in enumerate(whole.split("\n")):
            m = head_re.match(line.encode("utf-8", "surrogatepass")) if i and head_re else None
            head = m.group(0).decode("utf-8", "surrogatepass") if m else line[: len(line) - len(line.lstrip())]
            body = line[len(head):].rstrip("\r")
            tail = line[len(head) + len(body):]
            body = self.restore(body)   # può contenere un segnaposto già messo (la colonna del testo di un dump)
            # chiave per posizione: due pezzi corti uguali non devono dire di esserlo
            out.append(head + (self._placeholder(kind, body, f"{whole}\0{i}" if "\n" in whole else "") if body else "") + tail)
        return "\n".join(out).encode("utf-8", "surrogatepass")

    def redact_known(self, text: str) -> str:
        """Solo i valori noti, in chiaro o trasformati."""
        if not self.enabled or not text:
            return text
        if self._literals:
            if self._lit_re is None:
                alts = sorted(self._literals, key=len, reverse=True)
                self._lit_re = re.compile("|".join(re.escape(a) for a in alts))
            text = self._lit_re.sub(
                lambda m: self._placeholder(self._literals[m.group(0)], m.group(0)), text
            )
            text = self.redact_coded(text)
        return text

    def redact(self, text: str) -> str:
        if not self.enabled or not text:
            return text
        text = self.redact_known(text)
        text = self._sub(text, _PEM_RE, "PRIVKEY")
        text = self._redact_blocks(text)
        text = self._sub(text, _URLCRED_RE, "PASSWORD", group=1)
        text = self._sub(text, _BEARER_RE, "TOKEN", group=1)
        text = self._sub(text, _TOKEN_RE, "KEY")
        text = self._sub(text, _JWT_RE, "TOKEN")
        text = self._sub(text, _ASSIGN_RE, self._assign_kind, group="val", skip=self._assign_skip, skip_match=self._assign_skip_match)
        text = self._sub(text, _EMAIL_RE, "EMAIL", skip=lambda s: s.lower().startswith("git@"))
        text = self._sub(text, _IPV4_RE, "IP", skip=lambda s: s.startswith("127.") or s in ("0.0.0.0", "255.255.255.255"))  # nosec B104 - schema di testo da oscurare, non un bind
        text = self._sub(text, _IPV6_RE, "IP")
        text = self._sub(text, _HOME_RE, "USER")
        return text

    def redact_file(self, text: str) -> str:
        """un file INTERO filtrato riga per riga (stesso numero di righe), da cui poi mostrare solo un pezzo: la riga
        con il nome della chiave, o «BEGIN PRIVATE KEY», può restare fuori dal pezzo."""
        if not self.enabled or not text:
            return text
        for value in sorted((v for v in self._literals if "\n" in v), key=len, reverse=True):   # segreto noto su più righe
            text = text.replace(value, self._hide_lines(value, "key", False))
        out = self.redact(_PEM_RE.sub(lambda m: self._hide_lines(m.group(0), "key", False), text))
        if out.count("\n") == text.count("\n"):
            return out
        return "\n".join(self.redact(x) for x in text.split("\n"))   # mai il testo com'era

    @staticmethod
    def _assign_kind(m: re.Match[str]) -> str:
        n = m.group("name").lower()
        return "PASSWORD" if any(w in n for w in ("pass", "pwd")) else "KEY"

    @classmethod
    def _assign_skip_match(cls, m: re.Match[str]) -> bool:
        # «max_tokens=4096#limite» è un numero con un commento attaccato; una password «1234#…» resta segreta
        head, mark, _ = m.group("val").partition("#")
        if head.isdigit():   # di sole cifre resta in chiaro un numero (contatore, limite), non una credenziale
            n = m.group("name").lower()
            if len(head) >= 6 and _CRED_NAME_RE.search(n) and not _COUNTER_RE.search(n):
                return False
            return not mark or cls._assign_kind(m) != "PASSWORD"
        return _is_ui_text(m)

    @staticmethod
    def _assign_skip(val: str) -> bool:
        v = val.lower()
        if "#" in v and v.split("#", 1)[0] in _ASSIGN_SKIP_VALUES:
            return True
        return v in _ASSIGN_SKIP_VALUES or v.startswith(_ASSIGN_SKIP_PREFIX)

    def _redact_blocks(self, text: str) -> str:
        """stringhe tra triple virgolette e blocchi YAML sotto una chiave segreta. Un segnaposto per riga:
        numeri di riga e rientri restano fuori, così il ripristino non li riscrive nei file."""
        text = self._redact_yaml(self._redact_triple(text))
        if not _HUNK_RE.search(text):
            text = self._redact_yaml(text, _YAML_GREP_RE, None)
        return self._redact_yaml(text, _YAML_DIFF_RE, _DIFF_COL_RE)   # anche senza «@@» (git diff | tail)

    def _redact_triple(self, text: str) -> str:
        out, done = [], 0
        for m in _TRIPLE_RE.finditer(text):
            if m.start() < done:
                continue
            start = m.end()
            end = text.find(m.group("q"), start)
            if end < 0:   # non chiusa: fino al segno di taglio di read_file, con un tetto di righe
                end = start
                for _ in range(_OPEN_LINES):
                    nl = text.find("\n", end)
                    end = len(text) if nl < 0 else nl + 1
                    if nl < 0 or text.startswith("[", end) or text.startswith("--- ", end):
                        break
            body = text[start:end]
            if "\n" not in body:   # su una riga ci pensa _ASSIGN_RE
                continue
            numbered = bool(_NUM_RE.match(text, text.rfind("\n", 0, m.start()) + 1))
            out += [text[done:start], self._hide_lines(body, m.group("name"), numbered, first_numbered=False)]
            done = end
        return "".join(out) + text[done:] if out else text

    def _redact_yaml(self, text: str, head_re: re.Pattern[str] = _YAML_RE,
                     col_re: re.Pattern[str] | None = _NUM_RE) -> str:
        out, done = [], 0
        for m in head_re.finditer(text):
            if m.start() < done:
                continue
            num_re = col_re or _grep_col(m.group("num"))
            numbered, base = m.group("num") is not None, len(m.group("ind"))
            pos = end = m.end()
            first = 0
            while pos < len(text):
                nl = text.find("\n", pos)
                nxt = len(text) if nl < 0 else nl + 1
                line = text[pos:nxt]
                num = num_re.match(line) if numbered else None
                if numbered and not num:
                    if num_re is _DIFF_COL_RE and (line.startswith("\\ ") or not line.strip()):   # «\ No newline at end of file»
                        pos = nxt
                        continue
                    break
                line = line[num.end():] if num else line
                if line.strip():
                    ind = len(line) - len(line.lstrip(" \t"))
                    first = first or ind
                    if ind <= base or ind < first:
                        break
                    end = nxt
                pos = nxt
            if end > m.end():
                out += [text[done:m.end()], self._hide_lines(text[m.end():end], m.group("name"), numbered, num_re=num_re)]
                done = end
        return "".join(out) + text[done:] if out else text

    def _hide_lines(self, body: str, name: str, numbered: bool, first_numbered: bool = True,
                    num_re: re.Pattern[str] = _NUM_RE) -> str:
        lines = []   # (prefisso, contenuto, coda)
        for i, line in enumerate(body.split("\n")):
            num = num_re.match(line) if numbered and (i or first_numbered) else None
            head = num.group(0) if num else ""
            rest = line[len(head):]
            core = rest.strip() if num or num_re is not _DIFF_COL_RE else ""   # «\ No newline…» non è un segreto
            head += rest[: len(rest) - len(rest.lstrip())]
            lines.append((head, core, line[len(head) + len(core):]))
        if sum(len(c) for _, c, _ in lines) < 6:
            return body
        kind = "PASSWORD" if any(w in name.lower() for w in ("pass", "pwd")) else "KEY"

        def hide(core: str) -> str:
            parts = _PH_SPLIT_RE.split(core)   # posizioni dispari: segnaposto già messi
            for i in range(0, len(parts), 2):
                value = parts[i].strip()
                if value and not _REF_RE.fullmatch(value):
                    parts[i] = parts[i].replace(value, self._placeholder(kind, value))
            return "".join(parts)

        return "\n".join(head + hide(core) + tail for head, core, tail in lines)

    def _redact_arguments(self, arguments: str) -> str:
        """negli argomenti dei tool (JSON) gli a capo sono «\\n»: i blocchi si cercano nei testi decodificati."""
        if not self.enabled or "\\n" not in arguments:
            return arguments
        changed = False

        def walk(obj: Any) -> Any:
            nonlocal changed
            if isinstance(obj, str):
                new = self._redact_blocks(obj)
                changed = changed or new != obj
                return new
            if isinstance(obj, list):
                return [walk(x) for x in obj]
            if isinstance(obj, dict):
                return {k: walk(v) for k, v in obj.items()}
            return obj

        try:
            obj = walk(json.loads(arguments))
        except (ValueError, RecursionError):
            return arguments
        return json.dumps(obj, ensure_ascii=False) if changed else arguments

    def redact_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Copia profonda di una lista di messaggi formato OpenAI, con ogni testo oscurato."""
        out = copy.deepcopy(messages)
        for msg in out:
            c = msg.get("content")
            if isinstance(c, str):
                msg["content"] = self.redact(c)
            elif isinstance(c, list):
                for part in c:
                    if isinstance(part, dict) and isinstance(part.get("text"), str):
                        part["text"] = self.redact(part["text"])
            for tc in msg.get("tool_calls") or []:
                fn = tc.get("function") or {}
                if isinstance(fn.get("arguments"), str):
                    fn["arguments"] = self.redact(self._redact_arguments(fn["arguments"]))
        return out

    # ------------------------------------------------------------------ ripristino (dall'LLM)
    def restore(self, text: str) -> str:
        if not text or _MARK not in text:
            return text
        return _PH_RE.sub(lambda m: self._rev.get(m.group(0), m.group(0)), text)

    def restore_obj(self, obj: Any) -> Any:
        """Ripristina ricorsivamente str/list/dict (es. argomenti di un tool già parsati da JSON)."""
        if isinstance(obj, str):
            return self.restore(obj)
        if isinstance(obj, list):
            return [self.restore_obj(x) for x in obj]
        if isinstance(obj, dict):
            return {self.restore(k) if isinstance(k, str) else k: self.restore_obj(v) for k, v in obj.items()}
        return obj

    def stream_restorer(self) -> "StreamRestorer":
        return StreamRestorer(self)

    # ------------------------------------------------------------------ diagnostica (mai i valori!)
    def report(self) -> dict[str, int]:
        return dict(self.stats)


class StreamRestorer:
    """Ripristina i segnaposto in uno stream, anche se spezzati tra più chunk."""

    _MAX_HOLD = 40

    def __init__(self, san: Sanitizer) -> None:
        self._san = san
        self._buf = ""

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        i = self._buf.rfind("[")
        if i != -1:
            tail = self._buf[i:]
            if (
                "]" not in tail
                and len(tail) <= self._MAX_HOLD
                and (_MARK.startswith(tail) or tail.startswith(_MARK))
            ):
                out, self._buf = self._buf[:i], tail
                return self._san.restore(out)
        out, self._buf = self._buf, ""
        return self._san.restore(out)

    def flush(self) -> str:
        out, self._buf = self._buf, ""
        return self._san.restore(out)


# ---------------------------------------------------------------------- self-test
def _selftest() -> None:
    san = Sanitizer(env_files=())
    secrets = [
        "AIzaSyA1234567890abcdefghijklmnopqrstuvw",
        "abcdefghijklmnopqrstuvwxyz012345",
        "hunter2hunter2",
        "mario.rossi@example.com",
        "192.168.1.42",
        "8.8.4.4",
        "S3cretPass!",
        "/home/marco",
        "b3BlbnNzaC1rZXktdjEAAAAABG5vbmU=",
        "gsk_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4",
        "2001:0db8:85a3:0000:8a2e:0370:7334",
    ]
    sample = f"""GEMINI_API_KEY={secrets[0]}
curl -H "Authorization: Bearer {secrets[1]}" https://api.example.org
password: "{secrets[2]}"
contatto {secrets[3]} su {secrets[4]} e {secrets[5]}, loopback 127.0.0.1, git@github.com:foo/bar.git
postgres://admin:{secrets[6]}@db.internal:5432/app
file: {secrets[7]}/progetti/app/main.py
GROQ={secrets[9]}
v6 {secrets[10]}
-----BEGIN OPENSSH PRIVATE KEY-----
{secrets[8]}
-----END OPENSSH PRIVATE KEY-----
max_tokens = 4096; token_count = 123456; api_key = os.environ
"""
    red = san.redact(sample)
    for s in secrets:
        if s.startswith("/home/"):
            assert "/home/marco" not in red, "percorso utente non oscurato"
        else:
            assert s not in red, f"NON oscurato: {s}"
    assert "127.0.0.1" in red and "git@github.com" in red and "max_tokens = 4096" in red
    assert "os.environ" in red, "falso positivo su riferimento a variabile"
    assert san.restore(red) == sample, "il ripristino non coincide con l'originale"
    assert san.redact(sample) == red, "i segnaposto devono essere stabili"

    sr, parts = san.stream_restorer(), []
    for i in range(0, len(red), 3):
        parts.append(sr.feed(red[i : i + 3]))
    parts.append(sr.flush())
    assert "".join(parts) == sample, "ripristino in streaming fallito"

    args = san.restore_obj({"path": "/home/[REDACTED_USER_1]/x", "cmd": ["echo", "[REDACTED_EMAIL_1]"]})
    assert "marco" in args["path"] and "mario.rossi@example.com" in args["cmd"][1]
    print("sanitizer OK — categorie:", san.report())


if __name__ == "__main__":
    _selftest()
