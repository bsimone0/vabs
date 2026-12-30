"""
vabs/tools.py — Strumenti dell'agente: read_file, list_dir, find_files, grep, write_file, edit_file, run_bash.

Ogni accesso al filesystem passa da AgentIgnore; ogni comando da safety.classify_command.
execute() NON solleva mai: restituisce sempre un ToolResult (errori compresi), così il modello può reagire.

  box = ToolBox(root, guard, confirm=async (titolo, dettaglio) -> bool, mode="normal")
  res = await box.execute("edit_file", {"path": "a.py", "old_str": "x", "new_str": "y"})
"""
from __future__ import annotations

import asyncio
import difflib
import fnmatch
import itertools
import os
import json
import re
import shlex
import signal
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from . import attachments, documents, esterni, oscompat, rules, sandbox_os
from .agentignore import AccessDenied, AgentIgnore
from .context import truncate_text, truncate_tool_output, view_file
from .results import ToolResult
from .sanitizer import _PH_RE, is_distinctive
from . import sandbox
from .safety import classify_command, risky_parts, uses_git
from . import kinds, memory, permits, undo
from .tools_ext import EXT_SCHEMAS, AskSecretFn, ExtTools

__all__ = ["ToolBox", "ToolResult", "TOOL_SCHEMAS", "GUEST_TOOLS"]  # ToolResult è definito in results.py

ConfirmFn = Callable[[str, str], Awaitable[bool]]

JUNK_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".vabs", ".idea", ".vscode", "dist", "build", ".tox"}
MAX_READ_BYTES = 5_000_000
MAX_CMD_FILES = 20   # file nominati in un comando da filtrare per intero
MAX_CMD_BYTES = 2_000_000   # … e quanto testo in tutto (oltre, resta il filtro normale sull'uscita)
MAX_CMD_VALUES = 300   # valori di quei file da cercare anche trasformati
MAX_FOUND_BYTES, MAX_FOUND_WALK = 200_000, 5_000   # file cercati da `find`/`xargs` o scritti con una variabile
CONFIG_EXT = {".yml", ".yaml", ".json", ".toml", ".ini", ".cfg", ".conf", ".env", ".properties", ".xml", ".txt"}   # … prima questi
MAX_GREP_FILE_BYTES = 1_500_000
_SENSITIVE_ENV = re.compile(r"(KEY|TOKEN|SECRET|PASSW|CREDENTIAL|PRIVATE)", re.I)


def _hidden_values(line: str, done: str) -> dict[str, str]:
    """I valori che il filtro ha oscurato in una riga: {valore: segnaposto}."""
    marks = _PH_RE.findall(done)
    m = re.fullmatch("(.+?)".join(map(re.escape, _PH_RE.split(done))), line) if marks else None
    return dict(zip(m.groups(), marks)) if m else {}


def _fn(name: str, description: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": props, "required": required}}}


_S, _I, _B = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
TOOL_SCHEMAS: list[dict[str, Any]] = [
    _fn("read_file", "Legge un file di testo, PDF, Word (.docx) o Excel (.xlsx) con righe numerate. Per file grandi restituisce testa, coda e struttura: usa start/end per le righe mancanti.",
        {"path": _S, "start": {**_I, "description": "prima riga (1-based)"}, "end": {**_I, "description": "ultima riga inclusa"}}, ["path"]),
    _fn("list_dir", "Elenca file e cartelle (i file protetti non compaiono). depth 1-3.",
        {"path": {**_S, "description": "default '.'"}, "depth": _I}, []),
    _fn("find_files", "Cerca file per nome con un glob (es. '*.py', 'test_*.py'), ricorsivamente.",
        {"pattern": _S, "path": {**_S, "description": "cartella di partenza, default '.'"}}, ["pattern"]),
    _fn("grep", "Cerca una regex nel contenuto dei file (ricorsivo). Restituisce file:riga: testo.",
        {"pattern": _S, "path": {**_S, "description": "file o cartella, default '.'"}, "glob": {**_S, "description": "filtro nome file, es. '*.py'"},
         "ignore_case": _B, "max_results": _I}, ["pattern"]),
    _fn("edit_file", "Sostituisce old_str con new_str in un file esistente. old_str va copiato ESATTAMENTE dal file, SENZA i numeri di riga (NNN<TAB>) mostrati da read_file, e deve comparire UNA sola volta (altrimenti aggiungi contesto o usa replace_all). Per aggiungere in fondo a un file usa come old_str la sua ultima riga e come new_str quella riga + le nuove righe. Preferiscilo a write_file.",
        {"path": _S, "old_str": _S, "new_str": _S, "replace_all": _B}, ["path", "old_str", "new_str"]),
    _fn("write_file", "Crea un file nuovo o lo sovrascrive interamente (per file esistenti preferisci edit_file). Crea le cartelle mancanti.",
        {"path": _S, "content": _S}, ["path", "content"]),
    _fn("run_bash", "Esegue un comando bash nella cartella di lavoro (stdin chiuso, niente comandi interattivi, timeout). I comandi distruttivi chiedono conferma all'utente.",
        {"command": _S, "timeout": {**_I, "description": "secondi, default 60, max 600"}}, ["command"]),
] + EXT_SCHEMAS


_LINENO_RE = re.compile(r"^[ ]*\d+\t", re.M)


def _strip_line_numbers(s: str) -> str:
    """Toglie i prefissi 'NNN<TAB>' (numeri di riga di read_file) e i \\r finali."""
    return _LINENO_RE.sub("", s).replace("\r\n", "\n")


# G9: dispositivo NON fidato (ospite) = solo ricerca web, niente file/comandi/modelli del PC
GUEST_TOOLS = frozenset({"web_search", "web_fetch"})


def _one_line(name: str) -> str:
    """un nome di file con a capo non deve sembrare una riga dell'utente."""
    return re.sub(r"[\x00-\x1f\x7f\u2028\u2029]", "␤", name)


class ToolBox(ExtTools):
    def __init__(self, root: str | Path, guard: AgentIgnore, confirm: ConfirmFn, mode: str = "normal",
                 read_tokens: int = 4000, output_tokens: int = 1500, router: Any = None, free: Any = None,
                 ask_secret: AskSecretFn | None = None, data: str | Path | None = None, unattended: bool = False,
                 snapshots: bool = True) -> None:
        self.root = Path(root).resolve()
        self.guard = guard
        self.confirm = confirm
        self.setup = mode               # «piano» = solo leggere e scrivere scalette; sotto c'è «strict», così un punto dimenticato chiede
        self.router = router            # per list_providers / add_provider
        self.free = free                # FreeGuard
        self.ask_secret = ask_secret    # prompt locale per le chiavi API (mai visibili al modello)
        self.unattended = unattended    # nessun utente può rispondere: add_provider / schedule_job vietati
        self.snapshots = snapshots      # False solo per la prova usa-e-getta di diagnostics.check_tools
        from .config import data_dir
        self.data = Path(data) if data else data_dir()
        self.read_tokens = read_tokens
        self.output_tokens = output_tokens
        self.guest = False              # G9: True = chat ospite, solo GUEST_TOOLS
        self.watch = esterni.Watch()    # contenuti esterni entrati nella chat
        self.web = ""                   # scelta dell'utente sul web (webtools.CHOICES); «off» vale per ogni strada
        self.kind = kinds.CODE          # «chat» = solo CHAT_TOOLS e solo la sua cartella
        self.private = False            # chat in incognito
        self.track = False              # a qualcuno serve sapere come si disfa un comando («Rigenera» nell'app: lo accende Agent)
        self.asks: Any = None           # voce di permits.KINDS -> l'utente vuole che gli si chieda? (solo l'app, con «Personalizzato»)
        self.scoped: Any = None         # async (titolo, dettaglio, permits.Offer) -> bool: Sì/No con «in questa chat» e «sempre» (solo l'app)
        self.choose: Any = None         # G9b: async (titolo, [(id, etichetta)], preselezionati) -> list[id] | None (scelta multipla)

    @property
    def setup(self) -> str:
        """la modalità come la vede l'utente: plan, strict, normal, auto."""
        return "plan" if self.plan else self.mode

    @setup.setter
    def setup(self, name: str) -> None:
        self.plan = name == "plan"
        self.mode = "strict" if self.plan else name

    def _planned(self, name: str, args: dict[str, Any]) -> bool:
        """In «piano» questo strumento si può usare?"""
        cmd = str(args.get("command") or "")
        return name in kinds.PLAN_TOOLS and (name != "run_bash" or (bool(cmd) and classify_command(cmd, "strict", self.root, self.guard).level == "auto"))

    @property
    def web_now(self) -> str:
        """in incognito solo sul PC le parole non vanno nemmeno a un motore di ricerca, salvo «Web: sempre» scelto dall'utente."""
        return "off" if kinds.LOCAL_ONLY.get() and self.web != "on" else self.web

    @property
    def kind(self) -> str:
        return self._kind

    @kind.setter
    def kind(self, kind: str) -> None:
        if kind not in kinds.KINDS:
            raise ValueError(f"tipo di chat sconosciuto: {kind!r}")
        self._kind = kind
        self.guard.sealed = kind == kinds.CHAT

    # ------------------------------------------------------------------ dispatcher
    async def execute(self, name: str, args: dict[str, Any] | None, args_error: str | None = None) -> ToolResult:
        if self.kind == kinds.CHAT and name not in kinds.CHAT_TOOLS:
            return ToolResult(kinds.DENIED, False, refused=True, summary="solo in Code")
        if self.private and name in kinds.NOT_PRIVATE:
            return ToolResult(kinds.PRIVATE_NO, False, refused=True, summary="non in incognito")
        if self.plan and self.kind != kinds.CHAT and not self._planned(name, args or {}):
            return ToolResult(kinds.PLAN_NO, False, refused=True, summary="solo il piano")
        if args_error:
            return ToolResult(f"ERRORE: {args_error}. Richiama lo strumento con JSON valido.", False, summary="argomenti non validi")
        if self.guest and name not in GUEST_TOOLS:
            return ToolResult("ACCESSO NEGATO: da un dispositivo non fidato puoi solo cercare sul web.", False, summary="non consentito")
        if name == "read_file" and Path(str((args or {}).get("path") or "")).name == memory.FILE and memory.no_password(self.confirm):
            return ToolResult(memory.NOT_BY_VOICE, False, refused=True, summary="non a voce")
        fn = getattr(self, f"_t_{name}", None)
        if fn is None:
            names = ", ".join(t["function"]["name"] for t in TOOL_SCHEMAS)
            return ToolResult(f"ERRORE: strumento sconosciuto '{name}'. Disponibili: {names}", False)
        try:
            res = await fn(**(args or {}))
            if name in ("run_bash", "grep") and not res.refused and esterni.MARK not in res.text and esterni.names_attachment(json.dumps(args or {}, ensure_ascii=False), res.text, self.root):
                self.watch.saw("allegato letto con " + name)   # `cat allegati/…` vale come read_file
                res.text = esterni.wrap(res.text, "allegato letto con " + name)
            return res
        except AccessDenied as e:
            return ToolResult(f"ACCESSO NEGATO: {e}. Non tentare di aggirare il blocco: chiedi all'utente se serve.", False, summary="accesso negato")
        except TypeError as e:
            return ToolResult(f"ERRORE: argomenti non validi per {name}: {e}", False, summary="argomenti non validi")
        except Exception as e:  # mai propagare: il modello deve vedere l'errore
            return ToolResult(f"ERRORE {type(e).__name__}: {e}", False, summary=f"errore {type(e).__name__}")

    def rel(self, p: Path) -> str:
        try:
            return p.relative_to(self.root).as_posix() or "."
        except ValueError:
            return p.as_posix()

    # ------------------------------------------------------------------ lettura
    async def _t_read_file(self, path: str, start: Any = None, end: Any = None) -> ToolResult:
        p = self.guard.require(path, "read")
        if not p.exists():
            return ToolResult(f"ERRORE: '{path}' non esiste (usa list_dir o find_files).", False)
        if not p.is_file():
            return ToolResult(f"ERRORE: '{path}' è una cartella (usa list_dir).", False)
        size = p.stat().st_size
        if (ext := p.suffix.lower()) in documents.KINDS or (ext in documents.OTHERS and self.guard.is_probably_binary(p)):
            return await self._read_document(p, start, end)
        if size > MAX_READ_BYTES:
            return ToolResult(f"ERRORE: file troppo grande ({size / 1e6:.1f} MB). Usa grep o run_bash con `sed -n 'A,Bp'`.", False)
        if self.guard.is_probably_binary(p):
            return ToolResult(f"ERRORE: '{path}' sembra un file binario ({size} byte).", False)
        text = p.read_text(encoding="utf-8", errors="replace")
        a = int(start) if start not in (None, "") else None
        b = int(end) if end not in (None, "") else None
        body = view_file(self._filtered(text), a, b, self.read_tokens)
        if esterni.is_attachment(self.rel(p)):
            self.watch.saw(p.name)
            body = esterni.wrap(body, "allegato " + p.name)
        return ToolResult(f"# {self.rel(p)}\n{body}", summary=f"{self.rel(p)} ({len(text.splitlines())} righe)")

    async def _read_document(self, p: Path, start: Any, end: Any) -> ToolResult:
        """PDF, Word ed Excel. Sempre contenuto esterno, ovunque stiano: di solito li ha scritti qualcun altro."""
        try:
            text = await asyncio.to_thread(documents.read, p, attachments.MAX_BYTES)
        except documents.Bad as e:
            return ToolResult(f"ERRORE: non riesco a leggere '{self.rel(p)}': {e}.", False, summary=f"{p.name}: non leggibile")
        a, b = (int(x) if x not in (None, "") else None for x in (start, end))
        self.watch.saw(p.name)
        body = esterni.wrap(view_file(self._filtered(text), a, b, self.read_tokens), "documento " + p.name)
        return ToolResult(f"# {self.rel(p)}\n{body}", summary=f"{self.rel(p)} ({len(text.splitlines())} righe)")

    def _filtered(self, text: str) -> str:
        """il filtro segreti vede il file intero, anche se al modello ne va un pezzo."""
        f = getattr(getattr(self.router, "san", None), "redact_file", None)
        return f(text) if callable(f) else text

    def _files_meant(self, command: str, words: list[str]) -> list[Path]:
        """file che il comando non nomina per intero: `find -name '*.yml' -exec`, `xargs`, `$f`, `${d}/c.yml`."""
        names = [re.sub(r"\$\{[^}]*\}|\$\w+", "*", w) for w in words]
        every = "*" in names or bool(re.search(r"\b(?:find|fd|xargs)\b|\bgrep\s+-\w*[rR]", command))
        if not every and names == words:
            return []
        seen: list[Path] = []
        for cur, dirs, names_here in os.walk(self.root):   # non _walk: controllare .agentignore a ogni voce costa secondi, e qui si legge solo per nascondere
            dirs[:] = sorted(d for d in dirs if d not in JUNK_DIRS)
            seen += [Path(cur, n) for n in sorted(names_here)]
            if len(seen) >= MAX_FOUND_WALK:
                break
        seen.sort(key=lambda p: p.suffix.lower() not in CONFIG_EXT)
        tails = [n.rsplit("/", 1)[-1] for n in names if n.strip("*./{}")]
        return [p for p in seen if any(fnmatch.fnmatch(p.name, t) for t in tails)] + (seen if every else [])

    def _safe_output(self, command: str, out: str) -> str:
        """L'uscita di un comando prima del taglio (che può dividere un valore a metà)."""
        known = getattr(getattr(self.router, "san", None), "redact_known", None)
        out = self._hide_file_lines(command, out)
        return known(out) if callable(known) else out

    def _hide_file_lines(self, command: str, out: str) -> str:
        """`sed -n`, `tail`, `head`… mostrano un pezzo di file senza la riga col nome della chiave. Si filtrano per intero
        i file nominati nel comando e le righe che ne risultano oscurate si oscurano anche nell'uscita."""
        if not out:
            return out
        try:
            words = shlex.split(command.replace("\n", " ; "), comments=False)
        except ValueError:
            words = command.split()
        words = [w for t in words for w in re.split(r"[;|&<>()=]+", t) if w and not w.startswith("-")][:200]
        bases, files, left = [self.root], {}, MAX_CMD_BYTES
        for w in words:
            try:
                for b in list(bases):
                    found = list(itertools.islice(b.glob(w), MAX_CMD_FILES)) if "**" not in w and re.search(r"[*?\[]", w) and not os.path.isabs(w) else [b / os.path.expanduser(w)]
                    for p in found:
                        if p.is_dir() and len(bases) < 5:
                            bases.append(p)          # `cd sotto && tail f`
                        elif p.is_file() and len(files) < MAX_CMD_FILES and p.resolve() not in files and p.stat().st_size <= left:
                            left -= p.stat().st_size
                            files[p.resolve()] = None
            except (OSError, ValueError, NotImplementedError, RuntimeError):
                continue
        left, sure = min(left, MAX_FOUND_BYTES), set(files)
        try:
            for p in self._files_meant(command, words):
                if len(files) >= MAX_CMD_FILES or left <= 0:
                    break
                if p.is_file() and p.resolve() not in files and p.stat().st_size <= left:
                    left -= p.stat().st_size
                    files[p.resolve()] = None
        except (OSError, ValueError, NotImplementedError, RuntimeError):
            pass
        hidden: dict[str, str] = {}
        values: dict[str, str] = {}
        for p in files:
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            done = self._filtered(text)
            if done != text:
                for x, y in zip(text.split("\n"), done.split("\n")):
                    if x != y and x.strip():
                        if p in sure or is_distinctive(x.strip()):
                            hidden[x.strip()] = y.strip()
                        found = _hidden_values(x.strip(), y.strip())   # `cut`, `awk`: solo il valore, senza la riga
                        if p not in sure:   # file solo supposto: una parola comune non va nascosta in tutta l'uscita
                            found = {v: ph for v, ph in found.items() if is_distinctive(v)}
                        hidden.update(found)
                        values.update((v, ph.split("_")[1]) for v, ph in found.items())
        if not hidden:
            return out
        coded = getattr(getattr(self.router, "san", None), "redact_coded", None)
        if callable(coded):   # `base64 creds.yml`, `rev`, `od`
            out = coded(out, dict(itertools.islice(values.items(), MAX_CMD_VALUES)))
        # corte (5-7): solo come parola intera; meno di 5: solo se sono l'intera riga
        some = [re.escape(k) if len(k) >= 8 else rf"(?<!\w){re.escape(k)}(?!\w)" for k in sorted(hidden, key=len, reverse=True) if len(k) >= 5]
        rx = re.compile("|".join(some)) if some else None
        lines = []
        for line in out.split("\n"):
            bare = re.sub(r"^\s*\d+[\t:\- ]\s*", "", line).strip()
            hit = next((k for k in (line.strip(), bare) if k in hidden), None)
            if hit is not None:
                line = line.replace(hit, hidden[hit])
            elif rx is not None:
                line = rx.sub(lambda m: hidden[m.group(0)], line)
            lines.append(line)
        return "\n".join(lines)

    def _walk(self, base: Path):
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            d = Path(dirpath)
            dirnames[:] = sorted(n for n in dirnames if n not in JUNK_DIRS and not self.guard.is_ignored(d / n))
            for fn in sorted(filenames):
                fp = d / fn
                if not self.guard.is_ignored(fp):
                    yield fp

    async def _t_list_dir(self, path: str = ".", depth: Any = 1) -> ToolResult:
        base = self.guard.require(path, "list")
        if not base.is_dir():
            return ToolResult(f"ERRORE: '{path}' non è una cartella.", False)
        depth = max(1, min(int(depth or 1), 3))
        lines: list[str] = []

        def rec(d: Path, level: int) -> None:
            try:
                names = sorted(os.listdir(d), key=lambda n: (not (d / n).is_dir(), n.lower()))
            except OSError as e:
                lines.append("  " * level + f"[illeggibile: {e.strerror}]")
                return
            for n in self.guard.filter_names(d, names):
                if len(lines) >= 300:
                    return
                fp = d / n
                n = _one_line(n)
                if fp.is_dir() and not fp.is_symlink():
                    lines.append("  " * level + n + "/" + ("  [saltata]" if n in JUNK_DIRS else ""))
                    if level + 1 < depth and n not in JUNK_DIRS:
                        rec(fp, level + 1)
                else:
                    try:
                        lines.append("  " * level + f"{n}  ({fp.stat().st_size} B)")
                    except OSError:
                        lines.append("  " * level + n)

        rec(base, 0)
        extra = "\n[... elenco troncato a 300 voci ...]" if len(lines) >= 300 else ""
        return ToolResult(f"{self.rel(base)}/\n" + ("\n".join(lines) or "[vuota]") + extra, summary=f"{len(lines)} voci")

    async def _t_find_files(self, pattern: str, path: str = ".") -> ToolResult:
        base = self.guard.require(path, "list")
        hits = []
        for fp in self._walk(base):
            if fnmatch.fnmatch(fp.name, pattern) or fnmatch.fnmatch(self.rel(fp), pattern):
                hits.append(_one_line(self.rel(fp)))
                if len(hits) >= 200:
                    break
        return ToolResult("\n".join(hits) + ("\n[... troncato a 200 ...]" if len(hits) >= 200 else "") if hits else "Nessun file trovato.",
                          summary=f"{len(hits)} file")

    async def _t_grep(self, pattern: str, path: str = ".", glob: str | None = None,
                      ignore_case: bool = False, max_results: Any = 100) -> ToolResult:
        base = self.guard.require(path, "read")
        try:
            rx = re.compile(pattern, re.I if ignore_case else 0)
        except re.error as e:
            return ToolResult(f"ERRORE: regex non valida: {e}", False)
        limit = max(1, min(int(max_results or 100), 300))
        files = [base] if base.is_file() else self._walk(base)
        out: list[str] = []
        for fp in files:
            if glob and not fnmatch.fnmatch(fp.name, glob):
                continue
            try:
                if fp.stat().st_size > MAX_GREP_FILE_BYTES or self.guard.is_probably_binary(fp):
                    continue
                hits = []
                with fp.open("r", encoding="utf-8", errors="replace") as f:
                    for i, line in enumerate(f, 1):
                        if rx.search(line):
                            hits.append(i)
                            if len(out) + len(hits) >= limit:
                                break
                if hits:   # si mostra la riga del file filtrato per intero
                    rows = self._filtered(fp.read_text(encoding="utf-8", errors="replace")).split("\n")
                    out += [f"{_one_line(self.rel(fp))}:{i}: {rows[i - 1].rstrip()[:200]}" for i in hits if i <= len(rows)]
            except OSError:
                continue
            if len(out) >= limit:
                break
        if not out:
            return ToolResult("Nessuna corrispondenza.", summary="0 risultati")
        return ToolResult("\n".join(out) + (f"\n[... fermato a {limit} risultati ...]" if len(out) >= limit else ""), summary=f"{len(out)} risultati")

    # ------------------------------------------------------------------ scrittura
    def _backup(self, p: Path) -> None:
        try:
            dest = self.root / ".vabs" / "backups" / time.strftime("%Y%m%d-%H%M%S") / self.rel(p)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(p.read_bytes())
        except OSError:
            pass

    def _needs_confirm(self, p: Path) -> bool:   # l'agente non può indebolire da solo le proprie protezioni
        return (self.mode == "strict" or permits.must(self, "scrivi") or p.name == ".agentignore" or sandbox.is_protected(self.root, p)   # hook git, .claude…
                or (self.mode == "normal" and (self.watch.unasked() or rules.is_rule_file(self.root, p))))

    def _title(self, title: str) -> str:
        return self.watch.title(title) if self.mode == "normal" and self.watch.unasked() else title

    async def _t_write_file(self, path: str, content: str) -> ToolResult:
        p = self.guard.require(path, "write")
        if p.is_dir():
            return ToolResult(f"ERRORE: '{path}' è una cartella.", False)
        exists = p.exists()
        if exists and self.guard.is_probably_binary(p):
            return ToolResult("ERRORE: rifiuto di sovrascrivere un file binario.", False)
        old = p.read_text(encoding="utf-8", errors="replace") if exists else ""
        diff = self._diff(old, content, self.rel(p)) if exists else "\n".join("+" + ln for ln in content.splitlines()[:60])
        if self.mode == "normal" and self.watch.unasked() and not self.watch.notes and p == self.root / "STATO.md":   # l'aggiornamento automatico non merita una domanda
            return ToolResult(esterni.NOT_NOW, False, summary="STATO.md: non serve ora")
        if self._needs_confirm(p):
            if not await permits.ask(self, self.confirm, self._title(f"{'Sovrascrivere' if exists else 'Creare'} {self.rel(p)}"), diff, permits.for_write(p, self, self.root)):
                return ToolResult("L'utente ha RIFIUTATO la scrittura. Non ripetere: chiedi cosa preferisce.", False, refused=True, summary="rifiutato")
        if self.snapshots:
            await undo.asnapshot(self.root, f"write_file {self.rel(p)}")
        if exists:
            self._backup(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        n = len(content.splitlines())
        return ToolResult(f"OK: {'sovrascritto' if exists else 'creato'} {self.rel(p)} ({n} righe).", diff=diff, summary=f"{self.rel(p)} ({n} righe)")

    async def _t_edit_file(self, path: str, old_str: str, new_str: str, replace_all: bool = False) -> ToolResult:
        p = self.guard.require(path, "write")
        if not p.is_file():
            return ToolResult(f"ERRORE: '{path}' non esiste (per crearlo usa write_file).", False)
        if self.guard.is_probably_binary(p):
            return ToolResult("ERRORE: file binario.", False)
        if old_str == new_str:
            return ToolResult("ERRORE: old_str e new_str sono identici.", False)
        text = p.read_text(encoding="utf-8", errors="replace")
        n = text.count(old_str) if old_str else 0
        if n == 0 and old_str:
            # I modelli spesso ricopiano le righe CON il prefisso "517<TAB>" di read_file (o con \r finali): lo togliamo da old_str e new_str.
            alt_old, alt_new = _strip_line_numbers(old_str), _strip_line_numbers(new_str)
            if alt_old != old_str and text.count(alt_old):
                old_str, new_str = alt_old, alt_new
                n = text.count(old_str)
        if n == 0:
            hint = ""
            first = next((ln.strip() for ln in old_str.splitlines() if ln.strip()), "")
            if first:
                lines = text.splitlines()
                for i, ln in enumerate(lines, 1):
                    if first in ln:
                        hint = f" La prima riga di old_str compare a riga {i}, ma il blocco completo non coincide (spazi/indentazione?): rileggi con read_file."
                        break
                else:
                    close = difflib.get_close_matches(first, [ln.strip() for ln in lines], n=1, cutoff=0.6)
                    if close:
                        i = next(k for k, ln in enumerate(lines, 1) if ln.strip() == close[0])
                        hint = f" La riga più simile è la {i}: {close[0][:160]!r}. Ricopia old_str esattamente da read_file (senza numeri di riga)."
            return ToolResult("ERRORE: old_str non trovato." + hint, False, summary="old_str non trovato")
        if n > 1 and not replace_all:
            return ToolResult(f"ERRORE: old_str compare {n} volte. Aggiungi righe di contesto per renderlo univoco o usa replace_all=true.", False, summary="old_str ambiguo")
        new_text = text.replace(old_str, new_str) if replace_all else text.replace(old_str, new_str, 1)
        diff = self._diff(text, new_text, self.rel(p))
        if self.mode == "normal" and self.watch.unasked() and not self.watch.notes and p == self.root / "STATO.md":   # l'aggiornamento automatico non merita una domanda
            return ToolResult(esterni.NOT_NOW, False, summary="STATO.md: non serve ora")
        if self._needs_confirm(p):
            if not await permits.ask(self, self.confirm, self._title(f"Modificare {self.rel(p)}"), diff, permits.for_write(p, self, self.root)):
                return ToolResult("L'utente ha RIFIUTATO la modifica. Non ripetere: chiedi cosa preferisce.", False, refused=True, summary="rifiutato")
        if self.snapshots:
            await undo.asnapshot(self.root, f"edit_file {self.rel(p)}")
        self._backup(p)
        p.write_text(new_text, encoding="utf-8")
        return ToolResult(f"OK: modificato {self.rel(p)} ({n if replace_all else 1} sostituzione/i).\n{truncate_text(diff, 600)}",
                          diff=diff, summary=f"{self.rel(p)} (+{n if replace_all else 1})")

    @staticmethod
    def _diff(old: str, new: str, name: str) -> str:
        return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{name}", f"b/{name}", n=2)) or "[nessuna differenza]"

    # ------------------------------------------------------------------ bash
    def _clean_env(self) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if not _SENSITIVE_ENV.search(k)}
        venv = env.pop("VIRTUAL_ENV", None)
        if venv:
            env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep) if p != oscompat.venv_bin(venv))
        env.update(PAGER="cat", GIT_PAGER="cat", TERM="dumb", DEBIAN_FRONTEND="noninteractive",
                   GIT_TERMINAL_PROMPT="0", PYTHONUNBUFFERED="1", NO_COLOR="1")
        return env

    async def _t_run_bash(self, command: str, timeout: Any = 60) -> ToolResult:
        how = "strict" if permits.must(self, "comandi") else self.mode
        risk = classify_command(command, how, self.root, self.guard)
        if risk.level == "blocked":
            return ToolResult("BLOCCATO: " + "; ".join(risk.reasons) + ". Non eseguirò questo comando: scegli un'alternativa sicura.", False, summary="bloccato")
        if sandbox.available() and not risk.host and (why := await asyncio.to_thread(   # prima del Sì/No
                sandbox.half_delete, command, self.root, self.guard, sandbox.keeps_rules(self.mode, risk.level, command))):
            return ToolResult("ERRORE: " + why, False, summary="non eseguito: si sarebbe fermato a metà")
        if self.mode == "normal" and risk.level == "auto" and self.watch.unasked() and classify_command(command, "strict", self.root, self.guard).level != "auto":
            risk.escalate("confirm", self.watch.title("comando che non è di sola lettura"))
        leaves_box = risk.host   # prima della riga sotto: su Windows ogni comando diventa «host» solo per chiedere
        if oscompat.IS_WIN:   # senza gabbia ogni comando chiede Sì/No, anche in auto (fail-closed)
            risk.escalate("confirm", oscompat.NO_SANDBOX, host=True)
        if risk.level == "confirm" and self.mode == "auto" and not oscompat.IS_WIN:   # niente Sì/No; opzioni solo se esce dalla cartella
            from . import automode
            why = automode.auto_reason(command, self.root, self.guard, risk)   # host/rete = decisione esplicita
            if why is not None:
                pick = await automode.resolve(command, why, self.choose, self.confirm)
                if pick == automode.STOP:
                    return ToolResult("L'utente vuole che ti FERMI: non eseguire altri comandi, spiegagli cosa volevi fare e chiedi "
                                      "come procedere.", False, refused=True, summary="fermato dall'utente")
                if pick != automode.RUN:
                    return ToolResult("L'utente ha scelto di SALTARE questo comando: trova un'alternativa che resti nella cartella "
                                      "di lavoro.", False, refused=True, summary="saltato")
        elif risk.level == "confirm":
            detail = f"$ {command}\n\nMotivo: " + "; ".join(risk.reasons)
            from . import automode
            lost = await asyncio.to_thread(automode.unrecoverable, command, self.root)
            if lost:
                detail += f"\n⚠ NON recuperabile: {lost}"
            if risk.host or not sandbox.available():   # chi conferma deve sapere che non c'è la gabbia
                low = oscompat.IS_WIN and not leaves_box and await asyncio.to_thread(sandbox_os.win_available, self.root)
                if low:
                    detail = detail.replace(oscompat.NO_SANDBOX, oscompat.LOW_INTEGRITY)
                detail += ("\n\n⚠ Gira SENZA gabbia: può LEGGERE tutto e usare la rete; a integrità bassa NON "
                           "può scrivere fuori dalla cartella." if low else
                           "\n\n⚠ Gira SENZA isolamento: può leggere/scrivere tutto ciò che puoi tu.")
            part = risky_parts(command, how, self.root, self.guard)
            if not await permits.ask(self, self.confirm, "Eseguire questo comando?" + (f" Da confermare: {part}" if part else ""), detail,
                                     permits.for_command(command, risk, self.mode, self, lost)):
                return ToolResult("L'utente ha RIFIUTATO l'esecuzione del comando. Non ripeterlo e NON ottenere lo stesso effetto in altro modo (altro comando, python/node, altro strumento): continua senza, proponi un'alternativa che non fa la stessa cosa, o chiedi.", False, refused=True, summary="rifiutato")
        secs = max(1, min(int(timeout or 60), 600))
        look = snap = None
        if self.track and self.snapshots and await asyncio.to_thread(sandbox.sealed, command, risk, self.root):
            look = await asyncio.to_thread(undo.look, self.root)
        if self.snapshots:
            snap = await undo.asnapshot(self.root, "run_bash " + command[:150])
        bash = oscompat.find_bash()
        if bash is None:   # Windows senza Git Bash: meglio dirlo che crollare
            return ToolResult("ERRORE: bash non è disponibile su questo computer (su Windows installa Git for Windows, che "
                              "porta Git Bash). "
                              "Usa gli strumenti read_file/list_dir/grep/edit_file.", False, summary="bash assente")
        argv = [bash, "-c", command]
        boxed = sandbox.available() and not risk.host
        before: dict = {}
        old_rules = await asyncio.to_thread(rules.seen, self.root) if sandbox.watches_rules(self.mode, risk) else None
        journal = None
        recovered = await asyncio.to_thread(sandbox.recover, self.root)   # comando ucciso prima della pulizia
        if boxed:   #/93: isolamento vero; rete solo se il comando la chiede ed è stato deciso
            try:
                before = await asyncio.to_thread(sandbox.protected_state, self.root)
                keep = sandbox.keeps_rules(self.mode, risk.level, command)
                if keep:
                    await asyncio.to_thread(sandbox.note_rules, before, self.root)
                if old_rules is not None:   # così vale anche se il comando viene ucciso (registro delle pulizie)
                    before["seen"] = old_rules
                journal = sandbox.arm(self.root, before)
                argv = await asyncio.to_thread(sandbox.wrap, argv, self.root, self.guard, risk.net, uses_git(command), keep)
            except sandbox.SandboxIncomplete as e:   # fail-closed: protezione incompleta = comando rifiutato
                sandbox.disarm(journal)
                return ToolResult("ERRORE: " + str(e), False, summary="sandbox incompleta")
        env = self._clean_env()
        if not boxed and oscompat.IS_WIN and not leaves_box and await asyncio.to_thread(sandbox_os.win_available, self.root):
            try:
                argv = sandbox_os.win_wrap(argv, self.root)   # integrità bassa, niente scritture fuori dalla cartella
                env.update(sandbox_os.win_env())
            except OSError as e:
                return ToolResult(f"ERRORE: comando non eseguito: {e}", False, summary="integrità bassa")
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=self.root, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env, **oscompat.session_kwargs())
        except OSError:
            sandbox.disarm(journal)   # non è partito: niente da recuperare
            raise
        buf = bytearray()
        overflow = False
        job = oscompat.job_for(proc.pid) if oscompat.IS_WIN and not leaves_box else None

        async def pump() -> None:
            nonlocal overflow
            assert proc.stdout is not None
            while chunk := await proc.stdout.read(8192):
                buf.extend(chunk)
                if len(buf) > 1_000_000:
                    overflow = True
                    return

        def kill() -> None:
            nonlocal job
            oscompat.close_job(job)
            job = None
            try:
                if hasattr(os, "killpg"):
                    os.killpg(proc.pid, signal.SIGKILL)
                else:              # Windows: taskkill /T ferma anche i figli
                    oscompat.kill_tree(proc.pid, hard=True)
            except (ProcessLookupError, PermissionError, OSError):
                pass
            if boxed and sandbox.KILL_GROUP:   # Mac, anche chi si è staccato dal gruppo (setsid)
                sandbox_os.mac_sweep(argv, self.root)

        async def drain() -> None:  # svuota la pipe dopo il kill, così il trasporto si chiude pulito
            try:
                assert proc.stdout is not None
                await asyncio.wait_for(proc.stdout.read(), 2)
            except Exception:
                pass

        timed_out = False
        try:
            await asyncio.wait_for(pump(), secs)
            if overflow:
                kill()
                await drain()
            await asyncio.wait_for(proc.wait(), 10)
        except asyncio.TimeoutError:
            timed_out = True
            kill()
            await drain()
            await proc.wait()
        except asyncio.CancelledError:
            kill()
            if boxed:   # anche se l'utente ferma il comando, ciò che ha creato va tolto (dopo, sarebbe «di prima»)
                await proc.wait()
                sandbox.enforce_protected(self.root, before)
                sandbox.disarm(journal)
            elif old_rules is not None:
                rules.hold_changes(self.root, old_rules)
            raise
        rc = proc.returncode
        if boxed and sandbox.KILL_GROUP:   # Mac: niente resta in sottofondo, e prima della pulizia
            kill()
        oscompat.close_job(job)   # Windows: idem per il comando a integrità bassa
        text = await asyncio.to_thread(self._safe_output, command, buf.decode("utf-8", errors="replace").rstrip())
        text = truncate_tool_output(text, self.output_tokens)
        notes = []
        if timed_out:
            notes.append(f"[TIMEOUT dopo {secs}s: comando interrotto]")
        if overflow:
            notes.append("[output oltre 1 MB: comando interrotto]")
        notes.append(f"[exit code {rc}]")
        undone = await asyncio.to_thread(sandbox.enforce_protected, self.root, before) if boxed else []
        sandbox.disarm(journal)
        if old_rules is not None and (held := before.get("held", []) if boxed else await asyncio.to_thread(rules.hold_changes, self.root, old_rules)):
            yes, no = await rules.ask(self.root, self.confirm)
            left = rules.held_now(held)
            if yes:
                notes.append("[regole cambiate dal comando, approvate dall'utente: " + ", ".join(yes) + "]")
            if left:
                notes.append("[" + sandbox._rules_notice(self.root, left) + "]")
        if recovered:
            notes.append("[" + sandbox._recovered(recovered) + "]")
        aside = before.get("aside", [])   # in node_modules, .venv: lo si dice, ma il comando è riuscito
        if undone or aside:   # file usati fuori dalla gabbia creati dal comando → tolti
            notes.append("[" + sandbox._notice([*undone, *aside]) + "]")
        ok = rc == 0 and not timed_out and not overflow and not undone
        back = await asyncio.to_thread(undo.touched, self.root, snap, look) if look and boxed and not (timed_out or overflow or undone or recovered) else None
        return ToolResult((text + "\n" if text else "") + "\n".join(notes), ok, summary=f"exit {rc}" if not timed_out else "timeout", back=back)
