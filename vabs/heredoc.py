"""
heredoc (`cat > f <<'EOF' … EOF`): il CORPO è testo da scrivere nel file, non comandi.
split_heredocs toglie i corpi dal comando prima dell'analisi di sicurezza (safety.py, agentignore.py).
Restano nel comando la riga con l'operatore (redirect, altri comandi sulla stessa riga) e le righe che non
appartengono a un corpo. Nei heredoc NON quotati la shell esegue $(…) e `…` del corpo: quelle sostituzioni
vengono restituite perché siano analizzate come comandi.
"""
from __future__ import annotations

import re

# <<EOF, <<-EOF, <<'EOF', <<"EOF" — ma non <<< (here-string)
_OP_RX = re.compile(r"<<(?!<)(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
_SUBST_RX = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
# chi LEGGE l'heredoc come programma: il corpo sono comandi, quindi resta da analizzare
_INTERP_RX = re.compile(
    r"^(?:sh|bash|zsh|dash|ksh|fish|python[\d.]*|perl|ruby|node|nodejs|php|lua|tclsh|osascript|"
    r"ssh|su|sudo|doas|env|xargs|eval|exec|source|\.|psql|mysql|sqlite3|awk|gawk|sed|at|batch|crontab|tee)$")


def _operators(line: str) -> list[re.Match]:
    """Operatori << FUORI da virgolette e commenti (`echo "a<<EOF"` non apre un heredoc)."""
    found: list[re.Match] = []
    quote = ""
    i, n = 0, len(line)
    while i < n:
        c = line[i]
        if quote:
            if c == "\\" and quote == '"':
                i += 2
                continue
            if c == quote:
                quote = ""
            i += 1
            continue
        if c == "\\":
            i += 2
            continue
        if c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t;|&()"):
            break   # commento: il resto della riga non conta
        elif line.startswith("<<", i) and (i == 0 or line[i - 1] != "<"):
            m = _OP_RX.match(line, i)
            if m:
                found.append(m)
                i = m.end()
                continue
        i += 1
    return found


def _read_by_interpreter(line: str) -> bool:
    words = re.split(r"[\s;|&()]+", line)
    return any(_INTERP_RX.match(w.rsplit("/", 1)[-1]) for w in words if w)


# chi legge il corpo come comandi di shell (gli altri interpreti, es. python3 o tee, lo leggono come testo/codice loro)
_SHELL_RX = re.compile(r"^(?:sh|bash|zsh|dash|ksh|fish|ssh|su|sudo|doas|exec|xargs|eval|at|batch|crontab)$")


def _read_by_shell(line: str) -> bool:
    if not _read_by_interpreter(line):
        return False
    if line.rstrip().endswith(("\\", "|", "|&")):   # continua sotto: non si sa chi riceve il corpo
        return True
    words = [w for w in re.split(r"[\s;|&()<>]+", line) if w]
    if ("/dev/" in line or "/proc/" in line) and {"source", "."} & set(words):   # «source /dev/stdin <<EOF»
        return True
    return any(_SHELL_RX.match(w.rsplit("/", 1)[-1]) for w in words)


def split_heredocs(cmd: str, reads=_read_by_interpreter) -> tuple[str, list[str]]:
    """Ritorna (comando senza i corpi dei heredoc, sostituzioni eseguibili dei corpi non quotati).
    I corpi letti da una shell/interprete (bash <<EOF, python3 <<EOF, ssh h <<EOF…) restano nel comando."""
    if "<<" not in cmd:
        return cmd, []
    out: list[str] = []
    # heredoc in attesa del corpo: [delimitatore, <<-, quotato, righe del corpo, da tenere]
    pending: list[list] = []
    subs: list[str] = []
    for line in cmd.split("\n"):
        if pending:
            rec = pending[0]
            probe = line.lstrip("\t") if rec[1] else line
            if probe == rec[0]:
                pending.pop(0)
                if rec[4]:
                    out.extend(rec[3])
                    out.append(line)
                elif not rec[2]:   # non quotato: la shell espande $(…) e `…` nel corpo
                    for m in _SUBST_RX.finditer("\n".join(rec[3])):
                        subs.append(m.group(1) if m.group(1) is not None else m.group(2))
            else:
                rec[3].append(line)
            continue
        out.append(line)
        keep = reads(line)
        for m in _operators(line):
            pending.append([m.group(3), m.group(1) == "-", bool(m.group(2)), [], keep])
    for rec in pending:   # heredoc senza terminatore: il corpo arriva fino alla fine
        if rec[4]:
            out.extend(rec[3])
        elif not rec[2]:
            for m in _SUBST_RX.finditer("\n".join(rec[3])):
                subs.append(m.group(1) if m.group(1) is not None else m.group(2))
    return "\n".join(out), subs


def interpreter_heredoc(cmd: str) -> bool:
    """True se un heredoc è letto da una shell/interprete (bash/python3/ssh … <<EOF): il corpo è codice da eseguire."""
    if "<<" not in cmd:
        return False
    return any(_operators(line) and _read_by_interpreter(line) for line in cmd.split("\n"))
