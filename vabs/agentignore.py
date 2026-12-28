"""
vabs/agentignore.py — Enforcement di .agentignore + risoluzione sicura dei path.

Ogni tool (read/write/edit/list/grep/bash) DEVE passare da qui prima di toccare il filesystem.

  guard = AgentIgnore(root=Path.cwd)
  path  = guard.require("src/app.py", op="read")      # -> Path risolto, oppure AccessDenied
  guard.filter_names(dir, ["a.py", ".env"])           # -> ["a.py"]  (l'elenco non rivela i file nascosti)
  guard.command_violations("cat .env | head", cwd)    # -> [".env"]  (controllo best-effort per bash)

Regole:
  1. DEFAULT_DENY è sempre attivo, anche se .agentignore manca, viene svuotato o contiene «!…».
  2. .agentignore (sintassi gitignore) aggiunge regole; viene riletto se il file cambia.
  3. Si controlla sia il path indicato sia il path risolto (symlink e '..' non aggirano le regole).
  4. Le SCRITTURE sono ammesse solo dentro la root del progetto (o in allow_write_roots).
  5. Le LETTURE fuori dalla root sono ammesse solo se allow_outside_read=True, e restano soggette alle regole.
"""
from __future__ import annotations

import os
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from pathspec import GitIgnoreSpec

from vabs.heredoc import split_heredocs

__all__ = ["AgentIgnore", "AccessDenied", "Decision", "DEFAULT_DENY", "case_insensitive_fs"]

DEFAULT_DENY: tuple[str, ...] = (
    ".env", ".env.*", "!.env.example", "*.pem", "*.key", "*.p12", "*.pfx", "*.kdbx", "*.gpg",
    "id_rsa*", "id_ed25519*", "id_ecdsa*", "id_dsa*", ".ssh/", ".gnupg/", ".aws/", ".kube/",
    ".netrc", ".git-credentials", ".password-store/", ".mozilla/", ".thunderbird/",
    ".bash_history", ".zsh_history", ".python_history", ".psql_history",
    "/etc/shadow", "/etc/gshadow", "/etc/sudoers", "/etc/sudoers.d/",
    ".local/share/vabs/",   # sessioni (in chiaro), attestazioni "solo gratuito", snapshot, lavori programmati
)


def _data_dir_patterns() -> tuple[str, ...]:
    """la cartella dati VERA per OS (Windows %LOCALAPPDATA%\\vabs, XDG_DATA_HOME, ...) oltre al percorso Linux
    fisso: web_token, sessioni, admin.json e vault restano illeggibili all'agente su ogni sistema. Solo AGGIUNTE."""
    try:
        from vabs.oscompat import data_base
        d = data_base() / "vabs"
        try:
            rel = d.relative_to(Path.home()).as_posix()
        except ValueError:
            rel = d.as_posix().lstrip("/")
    except Exception:  # noqa: BLE001 - mai bloccare l'avvio; restano le regole fisse
        return ()
    extra = [rel.rstrip("/") + "/"]
    if sys.platform == "darwin":
        extra.append("Library/Application Support/vabs/")
    if sys.platform == "win32":
        extra += ["AppData/Local/vabs/", "AppData/Roaming/vabs/"]
    return tuple(dict.fromkeys(e for e in extra if e and e not in DEFAULT_DENY_BASE))


DEFAULT_DENY_BASE = DEFAULT_DENY
DEFAULT_DENY = DEFAULT_DENY_BASE + _data_dir_patterns()

_SHELL_OPERATORS = {"|", "||", "&&", ";", "&", ">", ">>", "<", "<<", "2>", "2>>", "&>", "(", ")"}
_REDIR_PREFIX = re.compile(r"^(?:\d*[<>]+&?|&>>?)")


def case_insensitive_fs(path: Path) -> bool:
    """il filesystem di `path` confonde maiuscole e minuscole? macOS e Windows di solito sì; su Linux (es. disco
    FAT/exFAT) si prova senza scrivere: lo stesso nome con le maiuscole invertite porta allo stesso file."""
    import sys
    if sys.platform in ("darwin", "win32", "cygwin"):
        return True
    for p in (path, *path.parents):
        if p.name and p.name.swapcase() != p.name:
            alt = p.with_name(p.name.swapcase())
            try:
                return os.path.exists(alt) and os.path.samefile(alt, p)
            except OSError:
                return False
    return False


def same_entry(here: str | Path, a: str, b: str) -> bool:
    """I due nomi nella cartella `here` sono la stessa voce? (disco che non distingue le maiuscole, anche se montato
    DENTRO il progetto: la prova sulla sola cartella di lavoro non lo vede)."""
    try:
        return os.path.samefile(os.path.join(here, a), os.path.join(here, b))
    except OSError:
        return False


def folds_case(path: str | Path) -> bool:
    """Il disco della cartella esistente più vicina a `path` confonde maiuscole e minuscole? Si prova con una sua voce;
    se è vuota si sale restando sullo stesso disco. Se non si può provare: sì."""
    p = Path(path)
    while not os.path.isdir(p) and p != p.parent:
        p = p.parent
    while True:
        try:
            with os.scandir(p) as entries:
                for e in entries:
                    if e.name.swapcase() != e.name and not e.is_symlink():
                        return same_entry(p, e.name, e.name.swapcase())
            if p == p.parent or os.stat(p).st_dev != os.stat(p.parent).st_dev:
                return True
        except OSError:
            return True
        p = p.parent


class AccessDenied(PermissionError):
    """Accesso negato da .agentignore o dalla policy di sandbox."""


@dataclass(frozen=True)
class Decision:
    ok: bool
    path: Path
    reason: str = ""


class AgentIgnore:
    def __init__(
        self,
        root: str | Path | None = None,
        ignore_file: str = ".agentignore",
        allow_outside_read: bool = False,
        allow_write_roots: Iterable[str | Path] = (),
    ) -> None:
        self.root = Path(root or Path.cwd()).expanduser().resolve()
        self.home = Path.home().resolve()
        self.ignore_path = self.root / ignore_file
        self.allow_outside_read = allow_outside_read
        self.read_roots: tuple[Path, ...] = ()   # cartelle delle skill in uso in questo turno, solo lettura
        self.sealed = False   # True in una Chat (lo decide ToolBox.kind): mai fuori dalla cartella, nemmeno con --allow-outside
        self.write_roots = [self.root] + [Path(p).expanduser().resolve() for p in allow_write_roots]
        self._mtime: float | None = -1.0
        self._spec: GitIgnoreSpec = GitIgnoreSpec.from_lines(DEFAULT_DENY)
        self._ci = case_insensitive_fs(self.root)   # .ENV = .env su dischi FAT/NTFS, macOS, Windows
        self._spec_ci: GitIgnoreSpec = GitIgnoreSpec.from_lines([x.lower() for x in DEFAULT_DENY])
        self._outer, self._outer_ci = self._spec, self._spec_ci
        self._base: GitIgnoreSpec = GitIgnoreSpec.from_lines(DEFAULT_DENY)   # mai annullabile da «!…» in .agentignore
        self._reload()

    # ------------------------------------------------------------------ regole
    def _reload(self) -> None:
        try:
            mtime = self.ignore_path.stat().st_mtime
        except OSError:
            mtime = None
        if mtime == self._mtime:
            return
        self._mtime = mtime
        lines = list(DEFAULT_DENY)
        if mtime is not None:
            try:
                lines += self.ignore_path.read_text(encoding="utf-8").splitlines()
            except OSError:
                pass
        self._spec = GitIgnoreSpec.from_lines(lines)
        self._spec_ci = GitIgnoreSpec.from_lines([x.lower() for x in lines])
        # per i percorsi dalla home e assoluti di ciò che sta NEL progetto valgono le stesse regole, tranne quelle
        # che colpiscono già una cartella SOPRA il progetto (es. «private/» con /private/var/… di macOS): bloccherebbero tutto.
        above = [c for c in self._candidates(self.root) if c and c != "."]

        def hits_above(line: str) -> bool:
            one = GitIgnoreSpec.from_lines([line.lower() if self._ci else line])
            return any(one.match_file((c.lower() if self._ci else c) + "/") for c in above)

        outer = lines[:len(DEFAULT_DENY)] + [x for x in lines[len(DEFAULT_DENY):] if not hits_above(x)]
        self._outer = GitIgnoreSpec.from_lines(outer)
        self._outer_ci = GitIgnoreSpec.from_lines([x.lower() for x in outer])

    def _candidates(self, p: Path) -> list[str]:
        """Stringhe contro cui confrontare le regole: relativa alla root, alla home, assoluta."""
        out: list[str] = []
        for base in (self.root, self.home):
            try:
                out.append(p.relative_to(base).as_posix())
            except ValueError:
                pass
        out.append(p.as_posix().lstrip("/"))
        return out

    def matches(self, rel: str, is_dir: bool = False) -> bool:
        """Confronto veloce di un percorso RELATIVO (niente resolve): per scansioni di molti file (watcher)."""
        self._reload()
        rel = rel.strip("/")
        return bool(rel) and (self._hit(rel + "/") if is_dir else self._hit(rel))

    def _hit(self, cand: str, own: bool = True) -> bool:
        # DEFAULT_DENY (nomi di segreti, tutti minuscoli) vale con qualsiasi maiuscola: «.ENV», «Id_RSA»,
        # «KEY.PEM». Le regole di .agentignore restano case-sensitive, tranne su un filesystem che non distingue le
        # maiuscole (lì «.Secret» E «.secret» sono lo stesso file).
        low = cand.lower()
        if self._base.match_file(cand) or self._base.match_file(low):
            return True
        spec, ci = (self._spec, self._spec_ci) if own else (self._outer, self._outer_ci)
        if spec.match_file(cand):
            return True
        return bool(ci.match_file(low) and (self._ci or (own and low != cand and folds_case((self.root / cand).parent))))

    def is_ignored(self, path: str | Path) -> bool:
        self._reload()
        p = Path(path)
        if not p.is_absolute():
            p = self.root / p
        variants = {Path(os.path.normpath(p))}
        try:
            variants.add(p.resolve())
        except (OSError, RuntimeError):
            pass
        for v in variants:
            inside = v == self.root or self.root in v.parents
            for i, cand in enumerate(self._candidates(v)):
                own = not inside or i == 0
                if cand and (self._hit(cand, own) or self._hit(cand + "/", own)):
                    return True
        return False

    # ------------------------------------------------------------------ API per i tool
    def check(self, path: str | Path, op: str = "read") -> Decision:
        """op: 'read' | 'write' | 'list'."""
        raw = Path(os.path.expanduser(str(path)))  # «~utente» inesistente non solleva
        p = raw if raw.is_absolute() else self.root / raw
        try:
            real = p.resolve()
        except (OSError, RuntimeError) as exc:
            return Decision(False, p, f"percorso non risolvibile: {exc}")
        if self.is_ignored(p) or self.is_ignored(real):
            return Decision(False, real, "bloccato da .agentignore (file sensibile)")
        inside = real == self.root or self.root in real.parents
        if self.sealed and not inside:
            return Decision(False, real, f"fuori dalla cartella delle Chat ({self.root})")
        if op == "write":
            if not any(real == r or r in real.parents for r in self.write_roots):
                return Decision(False, real, f"scrittura fuori dalla cartella di lavoro ({self.root})")
        elif not inside and not self.allow_outside_read and not any(r in real.parents for r in self.read_roots):
            return Decision(False, real, f"lettura fuori dalla cartella di lavoro ({self.root}); usa /allow-outside per abilitarla")
        return Decision(True, real)

    def require(self, path: str | Path, op: str = "read") -> Path:
        d = self.check(path, op)
        if not d.ok:
            raise AccessDenied(f"{d.reason}: {path}")
        return d.path

    def filter_names(self, directory: str | Path, names: Iterable[str]) -> list[str]:
        """Rimuove da un elenco di directory le voci ignorate (così non ne rivela l'esistenza)."""
        base = Path(directory)
        return [n for n in names if not self.is_ignored(base / n)]

    @staticmethod
    def is_probably_binary(path: str | Path, sniff: int = 4096) -> bool:
        try:
            with open(path, "rb") as f:
                return b"\0" in f.read(sniff)
        except OSError:
            return False

    # ------------------------------------------------------------------ bash (best-effort)
    def outside_paths(self, command: str, cwd: str | Path | None = None) -> list[str]:
        """Percorsi espliciti (/…, ~…, ../…) del comando fuori dalla cartella di lavoro, se le letture
        fuori non sono consentite. Esclusi /dev, la cartella temporanea e gli eseguibili (1ª parola). Best-effort."""
        if self.allow_outside_read:
            return []
        import tempfile
        base = Path(cwd) if cwd else self.root
        free = [Path("/dev").resolve(), Path(tempfile.gettempdir()).resolve()]   # su Windows «/dev» è X:\dev
        command, subs = split_heredocs(command)   # il corpo di un heredoc è dato, non percorsi
        hits: list[str] = []
        for s in subs:
            hits.extend(self.outside_paths(s, cwd))
        try:
            lex = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
            lex.whitespace_split = True
            lex.commenters = ""   # con \n → " ; " un # nascondeva le righe dopo
            tokens = list(lex)
        except ValueError:
            tokens = command.split()
        first = True
        for tok in tokens:
            if tok and set(tok) <= set("|&;()<>"):
                if not set(tok) <= set("<>&") or tok in ("&", "&&"):   # < > >> <& = redirezione: il percorso dopo è un dato
                    first = True
                continue
            if first:   # il comando stesso (es. /usr/bin/python3) non è una lettura di dati
                first = False
                continue
            tok = _REDIR_PREFIX.sub("", tok)
            part = tok.split("=", 1)[1] if tok.startswith("-") and "=" in tok else tok
            part = part.strip("\"'")
            drive = os.name == "nt" and re.match(r"[A-Za-z]:", part)   # «C:/…» passava senza avviso
            if not (part.startswith(("/", "~", "..")) or drive):
                continue
            if os.name == "nt" and part in ("/dev/null", "/dev/stdout", "/dev/stderr"):
                continue   # in Git Bash non sono file su un disco (resolve li metteva sull'unità del progetto)
            cand = Path(os.path.expanduser(part))
            cand = cand if cand.is_absolute() else base / cand
            try:
                real = cand.resolve()
            except (OSError, RuntimeError):
                continue
            if real == self.root or self.root in real.parents:
                continue
            if any(real == f or f in real.parents for f in free):
                continue
            hits.append(part)
        return sorted(set(hits))

    def command_violations(self, command: str, cwd: str | Path | None = None) -> list[str]:
        """Token del comando che puntano a file ignorati. Best-effort: non vede glob (`cat .e*`) né `$(...)`."""
        base = Path(cwd) if cwd else self.root
        command, subs = split_heredocs(command)   # il corpo di un heredoc è dato, non file da leggere
        hits: list[str] = []
        for s in subs:
            hits.extend(self.command_violations(s, cwd))
        try:
            tokens = shlex.split(command, posix=True)
        except ValueError:
            tokens = command.split()
        for tok in tokens:
            if tok in _SHELL_OPERATORS:
                continue
            tok = _REDIR_PREFIX.sub("", tok)
            for part in re.split(r"[=:]", tok) if ("=" in tok or ":" in tok) and "/" not in tok.split("=")[0] else [tok]:
                part = part.strip("\"'")
                if not part or part.startswith("-") and "/" not in part and "." not in part:
                    continue
                cand = Path(os.path.expanduser(part))
                cand = cand if cand.is_absolute() else base / cand
                if self.is_ignored(cand):
                    hits.append(part)
        return sorted(set(hits))
