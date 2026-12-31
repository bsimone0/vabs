"""
vabs/safety.py — Classificazione del rischio dei comandi bash PRIMA dell'esecuzione.

  classify_command(cmd, mode, root, guard) -> Risk(level, reasons)
      level = "auto"     eseguibile senza chiedere
              "confirm"  serve un esplicito y/N dell'utente
              "blocked"  mai eseguito (nemmeno con conferma)

Modalità:
  normal  (default)  conferma per: comandi distruttivi (rm, mv, dd, chmod...), sudo, pacchetti (apt/pip install...),
                     rete (curl, wget, ssh...), git distruttivo, scritture in percorsi di sistema o fuori dalla
                     cartella di lavoro, codice da pipe (curl | sh), sostituzioni di comando pericolose.
  strict             conferma TUTTO ciò che non è in una lista di comandi di sola lettura.

Analisi best-effort (shlex): non è una sandbox. La difesa è a più livelli: .agentignore, questa
classificazione, conferma dell'utente, ambiente senza chiavi, stdin chiuso e timeout.
"""
from __future__ import annotations

import glob
import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from vabs.heredoc import _read_by_shell, interpreter_heredoc, split_heredocs
from vabs.shellscan import Word, scan

if TYPE_CHECKING:
    from .agentignore import AgentIgnore

__all__ = ["Risk", "classify_command", "risky_parts"]

_ORDER = {"auto": 0, "confirm": 1, "blocked": 2}


@dataclass
class Risk:
    level: str = "auto"
    reasons: list[str] = field(default_factory=list)
    host: bool = False   # serve il sistema vero (sudo, pacchetti, push, fuori cartella): niente isolamento, va detto nel Sì/No

    net: bool = False    # il comando usa la rete: nella sandbox gliela si dà solo dopo una decisione (pasta)

    def escalate(self, level: str, reason: str, host: bool = False, net: bool = False) -> None:
        self.host = self.host or host
        self.net = self.net or net
        if _ORDER[level] > _ORDER[self.level]:
            self.level = level
        if reason not in self.reasons:
            self.reasons.append(reason)

    def merge(self, other: "Risk") -> None:
        self.host = self.host or other.host
        self.net = self.net or other.net
        for r in other.reasons:
            self.escalate(other.level, r)
        if _ORDER[other.level] > _ORDER[self.level]:
            self.level = other.level


SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "powershell", "pwsh", "cmd", "wsl"}   # + Windows
PIPE_EXEC = SHELLS | {"iex", "invoke-expression", "python", "python3", "perl", "ruby", "node", "php", "source", ".", "eval", "exec"}
WRAPPERS = {"sudo", "doas", "env", "nohup", "time", "nice", "ionice", "timeout", "command", "exec", "xargs", "stdbuf"}
DESTRUCTIVE = {
    "rm", "rmdir", "mv", "dd", "shred", "truncate", "chmod", "chown", "chgrp", "kill", "pkill", "killall",
    "systemctl", "service", "mount", "umount", "fdisk", "parted", "useradd", "userdel", "usermod", "passwd",
    "crontab", "iptables", "nft", "ufw", "su", "swapoff", "modprobe", "rmmod", "update-grub", "visudo",
    # Windows (PowerShell/cmd) e macOS
    "remove-item", "del", "erase", "rd", "move-item", "clear-content", "stop-process", "stop-service", "remove-itemproperty",
    "set-itemproperty", "set-executionpolicy", "new-service", "net", "net1", "dscl", "srm",
}
WIN_MAC_BLOCKED = {"format", "diskpart"}   # come mkfs, mai (formattazione/partizioni)
POWER = {"shutdown", "reboot", "poweroff", "halt"}
INTERPRETERS = {"python", "python3", "node", "perl", "ruby", "php", "deno", "bun"}
CODE_RUNNERS = INTERPRETERS | SHELLS | {"pytest", "py.test", "make", "gmake", "cmake", "ninja", "tox", "nox", "uv", "uvx",
                                        "poetry", "pipenv", "hatch", "npx", "pnpx", "cargo", "go", "java", "javac", "gradle",
                                        "mvn", "rake", "bundle", "dotnet", "lua", "Rscript", "julia", "tsx", "ts-node", "gcc",
                                        "cc", "clang", "g++", "rustc", "swift", "kotlin", "scala", "groovy", "osascript", "awk",
                                        "gawk", "mawk", "watch", "flock", "setsid", "script", "busybox", "vim", "vi", "nvim",
                                        "emacs", "less", "more", "man", "ssh-agent", "expect", "tclsh", "wish", "gdb", "strace"}
PKG_RUNNERS = {"npm", "yarn", "pnpm", "bun", "pip", "pip3", "deno"}
PKG_RUN = {"run", "test", "start", "exec", "x", "dlx", "run-script", "t", "tst"}
SSH_LIKE = {"ssh", "scp", "sftp", "rsync"}
GIT_NET = {"push", "fetch", "pull", "clone", "ls-remote", "submodule"}
HOST_CONTROL = {"systemd-run", "systemctl", "busctl", "gdbus", "dbus-send", "dbus-launch", "qdbus", "loginctl", "machinectl",
                "run0", "pkexec", "flatpak-spawn", "xdotool", "xdg-open", "gio", "notify-send", "secret-tool", "ssh-add",
                "gpg", "gpg-agent", "gpgconf", "docker", "podman", "tailscale", "at", "batch", "crontab", "xclip", "xsel",
                "wl-copy", "wl-paste", "xinput", "ydotool", "nsenter", "unshare", "chroot", "bwrap", "pasta", "firejail",
                # Windows
                "reg", "schtasks", "taskkill", "icacls", "takeown", "certutil", "bitsadmin", "netsh", "sc", "wmic", "cmdkey",
                "vssadmin", "bcdedit", "powercfg", "runas", "mshta", "rundll32", "regsvr32", "start-process", "invoke-command",
                "invoke-wmimethod", "invoke-cimmethod", "set-mppreference", "msiexec", "wevtutil", "attrib", "cscript", "wscript",
                # macOS
                "launchctl", "security", "defaults", "diskutil", "hdiutil", "tccutil", "networksetup", "pmset", "spctl", "csrutil",
                "systemsetup", "osascript", "open", "pbcopy", "pbpaste", "mdutil", "scutil", "kextload", "kextunload", "nvram",
                "profiles", "sysadminctl", "dseditgroup"}
_INLINE_NET = re.compile(r"(urllib|urlopen|requests\.|http\.client|httpx|aiohttp|socket|ftplib|smtplib|telnetlib|"
                         r"fetch\(|require\(['\"](?:https?|net|dgram)['\"]\)|LWP|Net::|IO::Socket|open-uri|Net::HTTP|"
                         r"curl_|file_get_contents\(['\"]https?)", re.I)
NETWORK = {"curl", "wget", "nc", "ncat", "netcat", "ssh", "scp", "sftp", "rsync", "ftp", "telnet", "socat",
           "invoke-webrequest", "iwr", "invoke-restmethod", "irm", "start-bitstransfer", "tftp"}
PKG_MANAGERS = {"apt", "apt-get", "aptitude", "dpkg", "snap", "flatpak", "pip", "pip3", "pipx", "npm", "yarn", "pnpm", "cargo", "gem"}
PKG_READONLY = {"list", "show", "search", "freeze", "policy", "--version", "-v", "-V", "help", "config", "info", "outdated", "check"}
READONLY = {
    "ls", "cat", "head", "tail", "grep", "egrep", "fgrep", "rg", "pwd", "echo", "printf", "wc", "stat", "file", "du", "df",
    "sort", "uniq", "diff", "cmp", "tree", "which", "type", "whoami", "id", "date", "uname", "hostname", "basename",
    "dirname", "realpath", "readlink", "cut", "tr", "nl", "column", "true", "false", "test", "[", "seq", "sleep",
    "lsb_release", "nproc", "free", "uptime", "ps", "lscpu", "tac", "rev", "md5sum", "sha256sum",
}
GIT_READONLY = {"status", "diff", "log", "show", "ls-files", "rev-parse", "blame", "describe", "shortlog", "remote", "branch", "tag"}
GIT_RISKY = {"push", "reset", "clean", "rebase", "filter-branch", "restore", "gc", "prune", "reflog"}
GIT_MUTATING_FLAGS = {"-d", "-D", "-m", "-M", "--delete", "-f", "--force", "set-url", "add", "remove", "rm", "rename"}
ROOT_TARGETS = {"/", "/*", "~", "~/", "$HOME", "${HOME}", "/home", "/home/*", "/etc", "/usr", "/var", "/boot", "/bin",
                "/sbin", "/lib", "/lib64", "/opt", "/root", "/sys", "/proc", "/dev"}
SYSTEM_PREFIXES = ("/etc", "/usr", "/boot", "/bin", "/sbin", "/lib", "/var", "/opt", "/root", "/sys", "/proc", "/srv", "/dev", "/run")
SAFE_DEV = {"/dev/null", "/dev/zero", "/dev/stdout", "/dev/stderr", "/dev/stdin", "/dev/tty"}
SEPARATORS = {"|", "||", "&&", ";", "&", ";;", "|&"}
_REDIR_RE = re.compile(r"^(?:\d*>>?|&>>?|>\||\d*>&)$")
_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _is_system_path(p: str) -> bool:
    if p in SAFE_DEV:
        return False
    return any(p == s or p.startswith(s + "/") for s in SYSTEM_PREFIXES)


_THIRD_SKILLS = re.compile(r"skills/+terzi(/|\b)")
# accendere il controllo dello schermo spetta all'utente. Opzione (anche abbreviata: argparse la accetta), comando /schermo,
# variabile, file che lo accende, funzioni che lo fanno. Prudente: vale anche se il testo è solo citato.
# anche l'opzione presa da una variabile e il modulo importato (con un altro nome non si vedrebbero più le sue funzioni).
_SCREEN_ON = re.compile(r"(?:--(?:scher(?:mo?)?|scr(?:e(?:en?)?)?)|/schermo|/screen)[\s=]+(?:(?:on|acceso|attiva)\b|[$`])|\bVABS_SCREEN\s*=|"
                        r"(?<!\w)screen_on\b|\bscreen\.(?:set_enabled|switch|cli)\b|\bvabs\.screen\b(?!\.py)|"
                        r"\bfrom\s+vabs\s+import\s*(?:\([^)]*|[^\n;]*)\bscreen\b|\bscreen\s+import\b[^\n;]*(?:\b(?:set_enabled|switch|cli)\b|\*)", re.I)
SCREEN_ON_REASON = "accende il controllo dello schermo (mouse e tastiera): di solito lo fai tu, dal terminale"


def turns_on_screen(command: str) -> bool:
    """Il comando prova ad accendere il controllo dello schermo? Virgolette e \\ si tolgono: «--sch"er"mo on» è lo stesso."""
    return bool(_SCREEN_ON.search(command) or _SCREEN_ON.search(re.sub(r"[\"'\\]", "", command)))


# cosa è gratis, cosa si può spendere e quali condizioni si accettano lo decide l'utente, non un modello (stesso criterio)
_OWNER_CHOICE = re.compile(r"--(?:free-c\w*|(?:gemi?n?i?|groq?|nvi?d?i?a?)(?:-t\w*)?(?![\w-])|(?:colle\w*|links)[\s=]+(?!sta)\w"
                           r"|chatg\w*[\s=]+(?:login|collega|entra))|\bcollegamenti(?:_uso)?\.(?:json|log)\b", re.I)
OWNER_CHOICE_REASON = "riguarda i tuoi soldi, le tue chiavi o le condizioni di un fornitore: di solito lo fai tu, dal terminale"


def owner_choice(command: str) -> bool:
    return bool(_OWNER_CHOICE.search(command) or _OWNER_CHOICE.search(re.sub(r"[\"'\\]", "", command)))


def shown(detail: str, limit: int) -> str:
    """il testo di un Sì/No, tagliato solo dicendolo IN CIMA: ciò che non si vede non si può approvare per sbaglio."""
    if len(detail) <= limit:
        return detail
    from . import i18n
    return i18n.tr("⚠ TESTO TAGLIATO: qui ci sono i primi {0} caratteri su {1}. Se non ti fidi del resto, rispondi No.").format(limit, len(detail)) + "\n\n" + detail[:limit]


_WIN_EXT = (".exe", ".com", ".bat", ".cmd", ".ps1", ".msc", ".vbs", ".js")
_CI_NAMES: frozenset[str] | None = None


def _ci_names() -> frozenset[str]:
    """Nomi (minuscoli) dei comandi Windows/macOS da confrontare senza distinguere maiuscole, percorso ed estensione."""
    global _CI_NAMES
    if _CI_NAMES is None:
        base = {"powershell", "pwsh", "cmd", "wsl", "reg", "schtasks", "taskkill", "icacls", "takeown", "certutil", "bitsadmin",
                "diskpart", "format", "netsh", "sc", "wmic", "launchctl", "security", "defaults", "diskutil", "hdiutil", "tccutil",
                "networksetup", "pmset", "spctl", "csrutil", "dscl"}
        _CI_NAMES = frozenset(base | {c for c in (*DESTRUCTIVE, *HOST_CONTROL, *NETWORK, *SHELLS, *WIN_MAC_BLOCKED, "iex",
                                                   "invoke-expression") if c.lower() == c})
    return _CI_NAMES


def _norm_cmd(word: str) -> str:
    """nome del comando normalizzato: ultimo componente del percorso (/ e \\), senza estensione Windows e in
    minuscolo se è un nome Windows/macOS noto («C:/Win/System32/REG.EXE» → «reg»). Gli altri restano come prima."""
    plain = os.path.basename(word)
    last = re.split(r"[\\/]", word)[-1]
    low = last.lower()
    for ext in _WIN_EXT:
        if low.endswith(ext):
            low = low[: -len(ext)]
            break
    names = _ci_names()
    if low in names:
        return low
    # shlex (posix) mangia le barre rovesciate: «C:\Windows\System32\reg.exe» arriva come «C:WindowsSystem32reg.exe»
    if re.match(r"^[a-zA-Z]:", word) and "\\" not in word and "/" not in word:
        tail = low.split(":", 1)[1]
        for n in sorted(names, key=len, reverse=True):
            if tail.endswith(n) and (tail.endswith("system32" + n) or tail.endswith("windows" + n) or tail == n):
                return n
    return plain


def classify_command(
    command: str,
    mode: str = "normal",
    root: str | Path | None = None,
    guard: "AgentIgnore | None" = None,
    _depth: int = 0,
) -> Risk:
    risk = Risk()
    cmd = command.strip()
    if not cmd:
        return risk
    root_p = Path(root or Path.cwd()).resolve()
    if turns_on_screen(cmd):   # prima degli heredoc: anche uno script che lo contiene. Niente host: il Sì non toglie la gabbia
        risk.escalate("confirm", SCREEN_ON_REASON)
    if owner_choice(command) and re.search(r"vabs|main\.py|collegamenti\.json", command):
        risk.escalate("confirm", OWNER_CHOICE_REASON)
    # il corpo di un heredoc è testo da scrivere, non comandi (vedi vabs/heredoc.py)
    if interpreter_heredoc(cmd):
        risk.escalate("confirm", "codice letto da heredoc (bash/python/ssh … <<EOF)")
    cmd, heredoc_subs = split_heredocs(cmd)
    cmd = cmd.strip()

    if guard is not None:
        viol = guard.command_violations(cmd, root_p)
        if viol:
            risk.escalate("blocked", f"accede a file protetti da .agentignore: {', '.join(viol)}")
            return risk
        outside = guard.outside_paths(cmd, root_p)
        if outside:
            risk.escalate("confirm", f"fuori dalla cartella di lavoro (serve /allow-outside): {', '.join(outside[:3])}", host=True)
    if _THIRD_SKILLS.search(cmd):   # script o file di una skill di terzi → sempre Sì/No (anche con cartella = home)
        risk.escalate("confirm", "usa file di una skill di TERZI (skills/terzi): controlla cosa esegue", host=True)
    if re.search(r":\(\)\s*\{", cmd):
        risk.escalate("blocked", "fork bomb")
        return risk
    if "<<" in command:   # il corpo dato a python3, tee… non sono comandi (i controlli sopra lo hanno già visto)
        cmd, heredoc_subs = split_heredocs(command.strip(), _read_by_shell)
        cmd = cmd.strip()

    # sostituzioni di comando: si analizza il contenuto ricorsivamente
    if _depth < 3:
        inners = re.findall(r"\$\(([^()]*)\)", cmd) + re.findall(r"`([^`]*)`", cmd) + heredoc_subs
        for inner in inners:
            risk.merge(classify_command(inner, mode, root_p, guard, _depth + 1))
        if re.search(r"\$\([^)]*\$\(", cmd) or cmd.count("$(") > len(re.findall(r"\$\(([^()]*)\)", cmd)):
            risk.escalate("confirm", "sostituzioni di comando annidate")
    elif "$(" in cmd or "`" in cmd or heredoc_subs:
        risk.escalate("confirm", "sostituzioni di comando troppo annidate")

    try:
        lex = shlex.shlex(cmd.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""   # con \n → " ; " un # nascondeva le righe dopo
        tokens = list(lex)
    except ValueError:
        risk.escalate("confirm", "comando non analizzabile (virgolette non chiuse)")
        _second_pass(command.strip(), risk, mode, root_p, guard, _depth)   # può ancora essere «blocked»
        return risk

    segments: list[tuple[str | None, list[str]]] = []
    cur: list[str] = []
    prev: str | None = None
    for t in tokens:
        if t in SEPARATORS:
            segments.append((prev, cur))
            prev, cur = t, []
        else:
            cur.append(t)
    segments.append((prev, cur))

    for prev_op, toks in segments:
        _analyze(toks, prev_op, risk, mode, root_p, guard, _depth)
    # seconda lettura, attenta a virgolette e punteggiatura attaccata. Si somma alla prima: può solo alzare il livello.
    _second_pass(command.strip(), risk, mode, root_p, guard, _depth)
    return risk


def _analyze(toks: list[str], prev_op: str | None, risk: Risk, mode: str, root: Path,
             guard: "AgentIgnore | None", depth: int) -> None:
    words: list[str] = []
    redirs: list[str] = []
    it = iter(toks)
    for t in it:
        if t in ("(", ")", "{", "}"):
            continue
        if _REDIR_RE.match(t):
            if len(words) > 1 and words[-1].isdigit():   # «2>file»: il 2 è il descrittore, non un argomento né il comando
                words.pop()
            redirs.append(next(it, ""))
        elif t == "<" or t == "<<" or t == "<<<":
            next(it, None)
        else:
            words.append(t)

    while words and _ASSIGN_RE.match(words[0]):
        words = words[1:]
    while words and os.path.basename(words[0]) in WRAPPERS:
        w = os.path.basename(words[0])
        if w in ("sudo", "doas"):
            risk.escalate("confirm", "richiede privilegi di root (sudo)", host=True)
        if w == "xargs":
            risk.escalate("confirm", "xargs esegue comandi su input dinamico")
        words = words[1:]
        while words and (words[0].startswith("-") or "=" in words[0] or re.fullmatch(r"\d+[smhd]?", words[0])):
            words = words[1:]

    _check_redirects(redirs, risk, mode, root)
    if words:
        _judge(words, prev_op, risk, mode, root, guard, depth)


def _judge(words: list[str], prev_op: str | None, risk: Risk, mode: str, root: Path,
           guard: "AgentIgnore | None", depth: int) -> None:
    """Giudica un comando semplice già ripulito da redirezioni, assegnazioni e wrapper."""
    cmd, args = _norm_cmd(words[0]), words[1:]
    flags = {a for a in args if a.startswith("-")}
    if mode == "normal":
        _check_rules(cmd, args, risk, root)

    if prev_op in ("|", "|&") and cmd in PIPE_EXEC:
        risk.escalate("confirm", f"esegue codice ricevuto da una pipe (| {cmd})")
    if cmd in SHELLS:
        if "-c" in args and args.index("-c") + 1 < len(args) and depth < 3:
            risk.merge(classify_command(args[args.index("-c") + 1], mode, root, guard, depth + 1))
        elif prev_op not in ("|", "|&"):
            risk.escalate("confirm", f"avvia una shell ({cmd})")
    elif cmd in WIN_MAC_BLOCKED:
        risk.escalate("blocked", f"{cmd}: formattazione/partizioni di dischi bloccate")
    elif cmd == "diskutil" and any(a.lower().startswith(("erase", "partition", "zero", "secureerase", "reformat")) for a in args):
        risk.escalate("blocked", "diskutil: cancellazione/partizionamento di dischi bloccato")
    elif cmd in ("eval", "source", ".", "iex", "invoke-expression"):
        risk.escalate("confirm", f"esegue codice dinamico ({cmd})")
    elif cmd == "rm":
        targets = [a for a in args if not a.startswith("-")]
        if any(t.rstrip("/") in ROOT_TARGETS or t in ROOT_TARGETS for t in targets):
            risk.escalate("blocked", "rm su directory di sistema/home: bloccato")
        else:
            risk.escalate("confirm", "elimina file/cartelle")
    elif cmd.startswith("mkfs"):
        risk.escalate("blocked", "formattazione di dischi: bloccata")
    elif cmd == "dd":
        if any(a.startswith("of=/dev/") and a not in {f"of={d}" for d in SAFE_DEV} for a in args):
            risk.escalate("blocked", "dd verso un dispositivo: bloccato")
        else:
            risk.escalate("confirm", "dd scrive dati grezzi")
    elif cmd in ("chmod", "chown", "chgrp"):
        targets = [a for a in args if not a.startswith("-")]
        if ({"-R", "-r", "--recursive"} & flags) and any(t.rstrip("/") in ROOT_TARGETS or t in ROOT_TARGETS for t in targets):
            risk.escalate("blocked", f"{cmd} ricorsivo su directory di sistema: bloccato")
        else:
            risk.escalate("confirm", f"modifica permessi/proprietà ({cmd})")
    elif cmd in HOST_CONTROL:   # canali verso processi FUORI dalla gabbia (D-Bus, systemd, desktop, container)
        risk.escalate("confirm", f"{cmd} agisce su servizi del sistema o del desktop fuori dalla cartella", host=True)
    elif cmd in POWER:
        risk.escalate("confirm", "spegne/riavvia il sistema", host=True)
    elif cmd in DESTRUCTIVE:
        risk.escalate("confirm", f"comando potenzialmente distruttivo ({cmd})")
    elif cmd in NETWORK:
        risk.escalate("confirm", f"accesso alla rete ({cmd}): rischio di invio dati all'esterno",
                      host=cmd in SSH_LIKE or not _net_jail(), net=True)   # senza rete ristretta → fuori, dopo il Sì
    elif cmd in INTERPRETERS and _INLINE_NET.search(" ".join(args)):   # curl rifiutato → python -c urllib
        risk.escalate("confirm", f"accesso alla rete da codice {cmd} in linea: rischio di invio dati all'esterno", net=True,
                      host=not _net_jail())
    elif cmd in PKG_MANAGERS:
        sub = next((a for a in args if not a.startswith("-")), "")
        if sub not in PKG_READONLY and not (flags & {"--version", "-V"} and not sub):
            risk.escalate("confirm", f"modifica i pacchetti installati ({cmd} {sub})".strip(), host=sub not in PKG_RUN)
    elif cmd == "git":
        _judge_git(args, risk)
    elif cmd == "find" and ({"-delete", "-exec", "-execdir", "-ok", "-okdir"} & set(args)):
        risk.escalate("confirm", "find con azioni (-exec/-delete)")
    elif cmd in ("tee", "install", "ln", "cp", "sed", "patch"):
        pass  # controllati dal controllo sui percorsi di sistema qui sotto

    if _runs_code(words[0], cmd, args) and not _sandbox_on():   # senza isolamento vero il codice non verificato chiede
        risk.escalate("confirm", f"esegue codice non verificato ({cmd}) e l'isolamento non è disponibile")

    readonly = _is_readonly(cmd, args)
    if "/" in words[0] and not os.path.normpath(words[0]).startswith(("/bin/", "/usr/bin/")):   # «./ls» è un programma qualsiasi
        readonly = False
    if mode == "strict" and not readonly:
        risk.escalate("confirm", "modalità strict: comando non di sola lettura")
    if not readonly:
        for a in args:
            if a.startswith("-"):
                continue
            expanded = os.path.expanduser(a)
            if expanded.startswith("/") and _is_system_path(expanded):
                risk.escalate("confirm", f"tocca un percorso di sistema: {a}", host=True)


_GIT_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--super-prefix", "--attr-source"}
# chiavi di «git -c chiave=valore» che non fanno eseguire niente; tutte le altre chiedono
_GIT_SAFE_KEYS = ("color.", "advice.", "user.", "i18n.", "core.quotepath", "log.date", "init.defaultbranch")


def _git_split(args: list[str]) -> tuple[str, list[str], list[tuple[str, str]]]:
    """(sottocomando, argomenti dopo, opzioni globali con il loro valore): «git -C x -c a=b reset» → reset."""
    opts: list[tuple[str, str]] = []
    i = 0
    while i < len(args):
        a = args[i]
        if not a.startswith("-"):
            return a, args[i + 1:], opts
        name, eq, val = a.partition("=")
        if a in _GIT_VALUE:
            opts.append((a, args[i + 1] if i + 1 < len(args) else ""))
            i += 2
            continue
        if a.startswith("-c") and not a.startswith("--"):
            opts.append(("-c", a[2:]))
        elif eq:
            opts.append((name, val))
        i += 1
    return "", [], opts


def _harmless_pager(val: str) -> bool:
    """«-c core.pager=cat» o vuoto, come GIT_PAGER."""
    key, eq, value = val.partition("=")
    return key.lower() == "core.pager" and eq == "=" and value in ("", "cat")


def _judge_git(args: list[str], risk: Risk) -> None:
    sub, rest, opts = _git_split(args)
    for name, val in opts:
        key = val.split("=", 1)[0].lower()
        if name == "--config-env" or name == "--exec-path" or (name == "-c" and not key.startswith(_GIT_SAFE_KEYS)
                                                                  and not _harmless_pager(val)):
            risk.escalate("confirm", f"git {name}: la configurazione passata può far eseguire programmi")
    short = any(re.fullmatch(r"-[A-Za-z0-9]*[fd][A-Za-z0-9]*", a) for a in rest)
    long = any(len(a) >= 4 and x.startswith(a.split("=")[0]) for a in rest if a.startswith("--")
               for x in ("--force", "--mirror", "--delete", "--prune"))
    if sub == "push" and (short or long or {"--force-with-lease", "-d"} & set(rest)
                          or any(a.startswith(("+", "--force", ":")) for a in rest)):
        risk.escalate("blocked", "git push forzato o che cancella sul remoto: bloccato (fallo tu se serve)")
    elif sub in GIT_NET:   # servono rete e credenziali (ssh-agent, helper): fuori dalla gabbia, dopo il Sì
        # submodule anche con un percorso locale: scrive .gitmodules, .git/config e .git/modules, che la gabbia protegge
        risk.escalate("confirm", f"git {sub} usa la rete e le tue credenziali", host=True, net=True)
    elif sub in GIT_RISKY:
        risk.escalate("confirm", f"git {sub} può perdere/pubblicare lavoro", host=sub in ("push", "fetch", "pull"))
    elif sub == "rm":
        risk.escalate("confirm", "git rm elimina file")
    elif sub == "checkout" and ({"--", "-f", "--force", "-B", "."} & set(rest)):
        risk.escalate("confirm", "git checkout che sovrascrive file locali")
    elif sub == "switch" and ({"-f", "--force", "--discard-changes", "-C"} & set(rest)):
        risk.escalate("confirm", "git switch che sovrascrive file locali")
    elif sub == "stash" and any(a in ("drop", "clear") for a in rest):
        risk.escalate("confirm", "git stash drop/clear")
    elif sub in GIT_READONLY and (set(rest) & GIT_MUTATING_FLAGS):
        risk.escalate("confirm", f"git {sub} con opzioni che modificano il repository")


_RESERVED = {"!", "then", "do", "else", "elif", "if", "while", "until", "{", "coproc"}
# per ogni wrapper (lettere con valore, lettere senza, opzioni lunghe con valore, argomenti fissi prima del comando)
_WRAP_OPTS: dict[str, tuple[str, str, tuple[str, ...], int]] = {
    "sudo": ("ugCDhprtUTR", "AbEHiKklnPSsVv", ("--user", "--group", "--chdir", "--prompt", "--host"), 0),
    "doas": ("uCa", "Lns", (), 0),
    "env": ("uCS", "i0v", ("--unset", "--chdir", "--split-string"), 0),
    "nice": ("n", "0123456789", ("--adjustment",), 0),
    "ionice": ("cnpPu", "t", ("--class", "--classdata", "--pid"), 0),
    "timeout": ("sk", "v", ("--signal", "--kill-after"), 1),
    "stdbuf": ("ioe", "", ("--input", "--output", "--error"), 0),
    "xargs": ("InPLsEda", "0prtxo", ("--arg-file", "--delimiter", "--max-args", "--max-procs", "--max-chars"), 0),
    "exec": ("a", "cl", (), 0),
    "time": ("of", "pvaq", ("--output", "--format"), 0),
    "command": ("", "pvV", (), 0),
    "nohup": ("", "", (), 0),
    "builtin": ("", "", (), 0),
    "busybox": ("", "", (), 0),
    "setsid": ("", "cfw", (), 0),
    "chrt": ("TPD", "abdfiormRvp", (), 1),
    "taskset": ("", "acp", (), 1),
    "flock": ("wEc", "sxeunoF", ("--timeout", "--conflict-exit-code", "--command"), 1),
    "watch": ("nq", "bcdegptwx", ("--interval", "--equexit"), 0),
}
_EXEC_VARS = {"GIT_EXTERNAL_DIFF", "GIT_SSH", "GIT_SSH_COMMAND", "GIT_PAGER", "GIT_EDITOR", "GIT_SEQUENCE_EDITOR",
              "GIT_EXEC_PATH", "GIT_ASKPASS", "GIT_PROXY_COMMAND", "LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT",
              "BASH_ENV", "ENV", "PAGER", "DYLD_INSERT_LIBRARIES"}


# variabili che cambiano QUALE programma viene eseguito, o che cosa carica: chiedono anche in modalità normal
_RUN_VARS = {"PATH", "IFS", "HOME", "XDG_CONFIG_HOME", "SHELLOPTS", "BASHOPTS", "PS4", "PROMPT_COMMAND", "GCONV_PATH",
             "GIT_DIR", "GIT_COMMON_DIR", "GIT_TEMPLATE_DIR", "PYTHONPATH", "PYTHONSTARTUP", "PYTHONHOME", "NODE_OPTIONS",
             "NODE_PATH", "PERL5LIB", "PERL5OPT", "RUBYOPT", "RUBYLIB", "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "EDITOR",
             "VISUAL", "MANPAGER", "LESSOPEN", "LESSCLOSE"}
_RUN_PREFIXES = ("LD_", "DYLD_", "BASH_FUNC_")
_PATH_APPEND_RX = re.compile(r"\$(PATH|\{PATH\}):")   # in coda: i programmi già presenti restano gli stessi
_ASSIGN_DEFAULT_RX = re.compile(r"\$\{(PATH|IFS|LD_\w+|DYLD_\w+|BASH_ENV):?=")


def _harmless_value(var: str, value: str) -> bool:
    if var == "PATH":
        return bool(_PATH_APPEND_RX.match(value))
    if var == "PYTHONPATH":
        return value in ("", ".", "$PWD", "${PWD}")
    if var in ("EDITOR", "VISUAL", "MANPAGER"):
        return value in ("", "cat", "true", ":")
    if var == "NODE_OPTIONS":
        return bool(re.fullmatch(r"(--max[-_]old[-_]space[-_]size=\d+)?", value))
    return False


# opzioni lunghe senza valore conosciute; una sconosciuta chiede conferma
_WRAP_PLAIN_LONG = ("--ignore-environment", "--null", "--debug", "--preserve-status", "--foreground", "--verbose",
                    "--no-run-if-empty", "--interactive", "--exit", "--wait", "--fork", "--ctty", "--nonblock", "--shared",
                    "--exclusive", "--unlock", "--close", "--differences", "--no-title", "--exec", "--beep", "--color",
                    "--portability", "--append", "--login", "--shell", "--preserve-env", "--non-interactive", "--version",
                    "--help")
_ANY_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=")


_ENV_SHELLS = {"sh", "ksh", "dash", "ash", "mksh"}   # solo queste leggono $ENV (se interattive)
_ENV_SHELL_RX = re.compile(r"(?<![\w.-])(?:sh|ksh|dash|ash|mksh)(?![\w.-])")
_DECLARE = {"export", "declare", "typeset", "readonly", "local"}
_BRACKETS_RX = re.compile(r"\[\[\s")   # «[[:space:]]» non è un test


def _check_var(var: str, value: str | None, risk: Risk, mode: str, seen: set[str]) -> None:
    """Variabile assegnata o esportata (value None = solo il nome): chiede se può far eseguire programmi."""
    if var == "ENV":
        seen.add("env")
        if mode == "strict":
            risk.escalate("confirm", "modalità strict: variabile ENV cambiata")
    elif var in _EXEC_VARS or var.startswith("GIT_CONFIG"):
        if not (var.endswith("PAGER") and value in ("", "cat")):
            risk.escalate("confirm", f"la variabile {var} può far eseguire programmi")
    elif (var in _RUN_VARS or var.startswith(_RUN_PREFIXES)) and not (value is not None and _harmless_value(var, value)):
        risk.escalate("confirm", f"la variabile {var} cambia quali programmi vengono eseguiti")
    elif mode == "strict" and not (var in ("LANG", "TZ", "NO_COLOR") or var.startswith("LC_")
                                   or (var == "GIT_PAGER" and value == "cat")):
        risk.escalate("confirm", f"modalità strict: variabile {var} cambiata")


def _no_brackets(cmd: str, risk: Risk) -> None:
    risk.escalate("confirm", f"«[[» in {cmd}: non è un test, i comandi dentro vengono eseguiti")


def _check_named(var: str, risk: Risk, mode: str, seen: set[str]) -> None:
    """Variabile cambiata da for, read, printf -v…: conta solo se è di quelle che cambiano cosa si esegue."""
    if var in _RUN_VARS | _EXEC_VARS or var.startswith((*_RUN_PREFIXES, "GIT_CONFIG")):
        _check_var(var, None, risk, mode, seen)


def _assigned(word: str, risk: Risk, mode: str, seen: set[str]) -> None:
    """«X=v», «X+=v», «X[0]=v»."""
    var, value = word.split("=", 1)
    var = var.split("[")[0]
    if var.endswith("+"):   # in coda al valore di prima
        var = var[:-1]
        value = f"${var}{value}"
    _check_var(var, value, risk, mode, seen)


def _named_target(cmd: str, args: list[Word]) -> list[str]:
    """Variabili che read, printf -v, mapfile, getopts e unset cambiano senza «=»."""
    plain = [str(a) for a in args if not a.startswith(("-", "<", ">"))]
    if cmd == "printf":
        return [str(args[1])] if len(args) > 1 and args[0] == "-v" else []
    if cmd in ("read", "mapfile", "readarray", "unset"):
        return plain
    return plain[1:2] if cmd == "getopts" else []


def _declared(cmd: str, args: list[Word], risk: Risk, mode: str, seen: set[str]) -> None:
    """«export X=…», «declare -x X=…»: gli argomenti sono assegnazioni."""
    # con export/readonly «-p "$X"» assegna lo stesso
    printing = cmd in ("declare", "typeset", "local") and any(a.startswith("-") and "p" in a for a in args)
    nameref = cmd in ("declare", "typeset", "local") and any(a.startswith("-") and "n" in a for a in args)
    for a in args:
        if a.startswith(("-", "+")):
            continue
        m = _ANY_ASSIGN_RE.match(a)
        if m:
            _assigned(a, risk, mode, seen)
            if nameref:   # «declare -n r=PATH»: poi «r=…» cambia PATH
                _check_var(a.split("=", 1)[1], None, risk, mode, seen)
        elif not printing:
            if a.dyn:
                risk.escalate("confirm", "nome di variabile non scritto per esteso")
            else:
                _check_var(str(a), None, risk, mode, seen)


def _second_pass(command: str, risk: Risk, mode: str, root: Path, guard: "AgentIgnore | None", depth: int) -> None:
    seen: set[str] = set()
    m = _ASSIGN_DEFAULT_RX.search(command)
    if m:
        _check_var(m.group(1), None, risk, mode, seen)
    segments, broken = scan(command)
    if broken:
        risk.escalate("confirm", "comando non analizzabile (virgolette, parentesi o annidamento non riconosciuti)")
    for seg in segments:
        writes = []
        for op, target in seg.redirs:
            if ">" not in op or (op in (">&", "<&") and (target.isdigit() or target == "-")):
                continue
            writes.append(f"./{target}" if target.isdigit() else str(target))
        _check_redirects(writes, risk, mode, root)
        _second_words(seg.words, seg.prev, risk, mode, root, guard, depth, seen, seg.pattern)
    if "env" in seen and ("sh" in seen or _ENV_SHELL_RX.search(command)):
        risk.escalate("confirm", "la variabile ENV può far eseguire programmi")


def _nested(command: str, risk: Risk, mode: str, root: Path, guard: "AgentIgnore | None", depth: int) -> None:
    if depth < 3:
        risk.merge(classify_command(command, mode, root, guard, depth + 1))
    else:
        risk.escalate("confirm", "comandi troppo annidati")


def _second_words(words: list[Word], prev_op: str | None, risk: Risk, mode: str, root: Path,
                  guard: "AgentIgnore | None", depth: int, seen: set[str], pattern: bool = False) -> None:
    words = list(words)
    after_env = False
    while words:
        w = words[0]
        name = os.path.basename(w)
        if w in _RESERVED:
            words = words[2:] if w == "coproc" and words[2:3] == ["{"] else words[1:]
        elif w == "function":
            words = words[2:]
        elif _ANY_ASSIGN_RE.match(w) or (after_env and "=" in w and not w.startswith("-")):
            _assigned(w, risk, mode, seen)
            words = words[1:]
        elif name in _WRAP_OPTS:
            after_env = after_env or name == "env"
            words = _unwrap(name, words[1:], risk, mode, root, guard, depth)
        else:
            break
    if len(words) > 1 and words[0] in ("for", "select"):
        _check_named(str(words[1]), risk, mode, seen)
    if not words or words[0] in ("for", "select", "case", "fi", "done", "esac", "}") or words[0].startswith("(("):
        return
    first = words[0]
    if first.dyn and not pattern and first not in ("[", "[["):
        risk.escalate("confirm", "nome del comando non scritto per esteso (variabile, sostituzione o carattere jolly)")
    cmd, args = _norm_cmd(first), words[1:]
    if cmd in _ENV_SHELLS or (cmd == "bash" and {"--posix", "posix"} & set(args)):   # bash in modo POSIX legge $ENV
        seen.add("sh")
    if cmd in _DECLARE:
        _declared(cmd, args, risk, mode, seen)
    for var in _named_target(cmd, args):
        _check_named(var, risk, mode, seen)
    if (cmd == "hash" and "-p" in args) or (cmd == "enable" and "-f" in args):
        risk.escalate("confirm", f"{cmd}: cambia quale programma viene eseguito")
    # sh/dash/fish non hanno «[[»: lì «&&» e «||» dentro separano comandi veri
    if (cmd in (_ENV_SHELLS - {"ksh", "mksh"}) | {"fish"}) and any(_BRACKETS_RX.search(a) for a in args):
        _no_brackets(cmd, risk)
    if cmd == "trap":
        action = next((a for a in args if not a.startswith("-")), "")
        if action:
            _nested(action, risk, mode, root, guard, depth)
    if cmd in SHELLS:
        for i, a in enumerate(args):
            if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", a):
                code = next((x for x in args[i + 1:] if not x.startswith(("-", "+"))), "")
                if code:
                    _nested(code, risk, mode, root, guard, depth)
                break
    _judge([str(x) for x in words], prev_op, risk, mode, root, guard, depth)


def _unwrap(name: str, words: list[Word], risk: Risk, mode: str, root: Path,
            guard: "AgentIgnore | None", depth: int) -> list[Word]:
    """Toglie le opzioni (e i loro valori) di un wrapper e ritorna il comando che eseguirà."""
    valued, plain, long_valued, fixed = _WRAP_OPTS[name]
    if name in ("sudo", "doas"):
        risk.escalate("confirm", "richiede privilegi di root (sudo)", host=True)
    if name == "xargs":
        risk.escalate("confirm", "xargs esegue comandi su input dinamico")

    def code(opt: str, value: str) -> None:
        if mode == "strict" and name == "env" and opt in ("C", "--chdir"):
            risk.escalate("confirm", "modalità strict: env cambia cartella")
        if mode == "strict" and name == "time" and opt in ("o", "--output"):
            risk.escalate("confirm", "modalità strict: time scrive un file")
        if value and ((name == "env" and opt in ("S", "--split-string")) or (name == "flock" and opt in ("c", "--command"))):
            if name == "flock" and _BRACKETS_RX.search(value):
                _no_brackets(name, risk)
            _nested(value, risk, mode, root, guard, depth)

    i = 0
    while i < len(words):
        a = words[i]
        if a == "--":
            i += 1
            break
        if a == "-" and name == "env":
            i += 1
        elif a.startswith("--"):
            opt, eq, val = a.partition("=")
            known = (*long_valued, *_WRAP_PLAIN_LONG)
            if opt not in known:
                matches = [x for x in known if x.startswith(opt)]   # abbreviazione («--uns» = «--unset»)
                if len(matches) == 1:
                    opt = matches[0]
                else:
                    risk.escalate("confirm", f"opzione di {name} non riconosciuta: {a}")
            if not eq and opt in long_valued:
                val = words[i + 1] if i + 1 < len(words) else ""
                i += 1
            code(opt, val)
            i += 1
        elif a.startswith("-") and len(a) > 1:
            for j, letter in enumerate(a[1:], 1):
                if letter in valued:
                    val = a[j + 1:]
                    if not val:
                        val = words[i + 1] if i + 1 < len(words) else ""
                        i += 1
                    code(letter, val)
                    break
                if letter not in plain:
                    risk.escalate("confirm", f"opzione di {name} non riconosciuta: {a}")
                    break
            i += 1
        elif fixed:
            fixed -= 1
            i += 1
            if name == "flock":   # dopo il file di blocco: «-c stringa» oppure il comando
                if words[i:i + 1] and words[i] in ("-c", "--command"):
                    code("c", words[i + 1] if i + 1 < len(words) else "")
                    return []
                break
        else:
            break
    rest = words[i:]
    if name == "watch" and any(_BRACKETS_RX.search(w) for w in rest):
        _no_brackets(name, risk)
    if name == "watch" and len(rest) == 1 and " " in rest[0]:
        _nested(rest[0], risk, mode, root, guard, depth)
        return []
    return rest


def _spelled(word: Word, here: Path, known: dict[str, str]) -> list[Path]:
    """I percorsi di un argomento: variabili già viste, «{a,b}» e caratteri jolly. [] = si saprà solo a comando lanciato."""
    texts, out = [str(word)], []
    if word.dyn:
        texts = [re.sub(r"\$\{(\w+)\}|\$(\w+)", lambda m: known.get(m[1] or m[2], m[0]), texts[0])]
        while m := next(filter(None, (re.search(r"\{([^{}$]*,[^{}$]*)\}", t) for t in texts)), None):
            texts = [t[:m.start()] + x + t[m.end():] for t in texts for x in m[1].split(",")] if len(texts) == 1 else \
                [y for t in texts for y in ([t.replace(m[0], x, 1) for x in m[1].split(",")] if m[0] in t else [t])]
            if len(texts) > 200:
                return []
    for t in texts:
        if word.dyn and ("$" in t or "`" in t):
            continue
        p = here / os.path.expanduser(t)
        out += [Path(x) for x in glob.glob(str(p))] if word.dyn and re.search(r"[*?\[]", t) else [p]
    return out


def deletions(command: str, here: Path, _depth: int = 0) -> list[tuple[Path, bool]]:
    """(cartella, solo i repository lì dentro) che il comando cancella con tutto il contenuto: rm -r, find -delete, git rm -r,
    git clean -ff, mv fuori dalla cartella (altro disco: copia e poi cancella). Uno script che cancella non si può prevedere."""
    root, known = here, {"HOME": str(Path.home()), "PWD": str(here)}
    out: list[tuple[Path, bool]] = []
    for seg in scan(split_heredocs(command, _read_by_shell)[0])[0]:
        words = list(seg.words)
        while words:
            name = os.path.basename(words[0])
            if words[0] in _RESERVED:
                words = words[1:]
            elif _ANY_ASSIGN_RE.match(words[0]):
                var, value = words[0].split("=", 1)
                known.update({} if words[0].dyn else {var: value})
                words = words[1:]
            elif name in _WRAP_OPTS:
                words = _unwrap(name, words[1:], Risk(), "normal", root, None, 3)
            else:
                break
        if not words:
            continue
        cmd, args = _norm_cmd(words[0]), words[1:]
        end = args.index("--") if "--" in args else len(args)
        flags, plain = [a for a in args[:end] if a.startswith("-")], [a for a in args[:end] if not a.startswith("-")] + args[end + 1:]
        short = "".join(f[1:] for f in flags if not f.startswith("--"))
        if cmd in ("cd", "pushd") and plain:
            got = _spelled(plain[0], here, known)
            here = got[0] if got and got[0].is_dir() else here
            known["PWD"] = str(here)
        elif cmd in SHELLS and "c" in short and plain and _depth < 3:
            out += deletions(str(plain[0]), here, _depth + 1)
        elif cmd == "rm" and ("r" in short or "R" in short or any("--recursive".startswith(f) and len(f) > 2 for f in flags)):
            out += [(p, False) for a in plain for p in _spelled(a, here, known)]
        elif cmd == "find":
            while args and re.match(r"-(?:[HLP]$|O\d)", args[0]):   # opzioni che stanno prima delle cartelle
                args = args[1:]
            n = next((i for i, a in enumerate(args) if a.startswith(("-", "(", "!"))), len(args))
            rest = [str(a) for a in args[n:] if a not in ("-depth", "-xdev", "-mount", "-print", "-print0")]   # con un filtro (-name…) non cancella tutto
            while rest[:2] in (["-mindepth", "0"], ["-mindepth", "1"], ["-type", "f"]):   # tutti i file: come cancellare tutto
                rest = rest[2:]
            if rest == ["-delete"] or (len(rest) > 1 and rest[0] in ("-exec", "-execdir") and os.path.basename(rest[1]) == "rm"):
                out += [(p, False) for a in (args[:n] or [Word(".")]) for p in _spelled(a, here, known)]
        elif cmd == "git":
            sub, tail, opts = _git_split(args)
            base = here
            for opt, val in opts:
                base = base / os.path.expanduser(val) if opt == "-C" else base
            letters = "".join(a[1:] for a in tail if a.startswith("-") and not a.startswith("--"))
            files = [a if isinstance(a, Word) else Word(a) for a in tail if not a.startswith("-")]
            if (sub == "rm" and "r" in letters and "--cached" not in tail) or (sub == "clean" and letters.count("f") + tail.count("--force") > 1 and "n" not in letters):
                out += [(p, sub == "clean") for a in (files or [Word(".")]) for p in _spelled(a, base, known)]
        elif cmd == "mv" and len(plain) > 1:
            dest = _spelled(plain[-1], here, known)
            if dest and not Path(os.path.realpath(dest[0])).is_relative_to(root):
                out += [(p, False) for a in plain[:-1] for p in _spelled(a, here, known)]
    return out


_GIT_WORD = re.compile(r"(?:^|[;&|(`\n]|\$\()\s*(?:\w+=\S*\s+)*(?:\S*/)?git(?:\s|$)")


def uses_git(command: str) -> bool:
    """il comando lancia git? Solo allora .git è scrivibile nella gabbia."""
    return bool(_GIT_WORD.search(command or ""))


_GIT_READ = frozenset({"status", "diff", "log", "show", "blame", "rev-parse", "ls-files"})
_GIT_SUB = re.compile(r"[ \t]*([a-z-]+)(?=[\s;&|)`]|$)")


def git_changes_tree(command: str) -> bool:
    """c'è un git che può riscrivere i file (checkout, merge, «git -C …»)? status/diff/log e simili no."""
    for m in _GIT_WORD.finditer(command or ""):
        sub = _GIT_SUB.match(command, m.end())
        if not sub or sub.group(1) not in _GIT_READ:
            return True
    return False


def _net_jail() -> bool:
    from . import sandbox
    return not sandbox.available() or sandbox.net_jail_available()


def _sandbox_on() -> bool:
    from . import sandbox
    return sandbox.available()


def _runs_code(word: str, cmd: str, args: list[str]) -> bool:
    """Il comando esegue codice scelto dal progetto/modello (script, test, build), non solo un programma di sistema noto."""
    if {"--version", "-V", "--help", "-h"} & set(args) and len(args) <= 1:
        return False
    if cmd in CODE_RUNNERS or cmd.startswith(("python", "pypy")):
        return True
    if _runs_program(cmd, args):
        return True
    if cmd in PKG_RUNNERS:
        return next((a for a in args if not a.startswith("-")), "") in PKG_RUN
    return "/" in word and not word.startswith(("/usr/", "/bin/", "/sbin/"))   # ./script, percorso/eseguibile


def _long_opt(arg: str, full: str, least: int) -> bool:
    """«--out» e «--output=x» sono abbreviazioni valide di «--output»."""
    name = arg.split("=")[0]
    return len(name) >= least and full.startswith(name)


def _short_opt(arg: str, letter: str, valued: str) -> bool:
    """La lettera compare tra le opzioni corte raggruppate («-uo», «-ofile») prima del valore di un'altra opzione?"""
    if not arg.startswith("-") or arg.startswith("--"):
        return False
    for c in arg[1:]:
        if c == letter:
            return True
        if c in valued:
            return False
    return False


def _runs_program(cmd: str, args: list[str]) -> bool:
    if cmd == "sort":
        return any(_long_opt(a, "--compress-program", 4) for a in args)
    return cmd == "rg" and any(a.split("=")[0] in ("--pre", "--hostname-bin") for a in args)


def _writes_file(cmd: str, args: list[str]) -> bool:
    """un comando «di lettura» che con queste opzioni scrive file, cambia il sistema o esegue programmi."""
    if _runs_program(cmd, args):
        return True
    if cmd == "sort":
        return any(_long_opt(a, "--output", 3) or _short_opt(a, "o", "ktST") for a in args)
    if cmd == "tree":
        return any(_short_opt(a, "o", "LPIHT") or a == "-R" for a in args)
    if cmd == "uniq":
        files, skip = 0, False
        for a in args:
            if skip:
                skip = False
            elif a in ("-f", "-s", "-w", "--skip-fields", "--skip-chars", "--check-chars"):
                skip = True
            elif a == "-" or not a.startswith("-"):
                files += 1
        return files > 1
    if cmd == "date":
        return any(_long_opt(a, "--set", 4) or _short_opt(a, "s", "dfrI") for a in args)
    if cmd == "hostname":
        return any(not a.startswith("-") for a in args) or bool({"-F", "--file"} & set(args))
    if cmd == "file":
        return bool({"-C", "--compile"} & set(args))
    return False


# opzioni che per branch/tag/remote si limitano a elencare (le altre, anche abbreviate, chiedono in strict)
_GIT_LIST_MODE = re.compile(r"-l|--list|--contains(=.*)?|--no-contains(=.*)?|--merged(=.*)?|--no-merged(=.*)?|"
                            r"--points-at(=.*)?|-n\d*")
_GIT_LIST_OPT = re.compile(_GIT_LIST_MODE.pattern + r"|-[arv]+|--all|--remotes|--verbose|--show-current|--sort=.*|"
                           r"--format=.*|--column(=.*)?|--no-column|--color(=.*)?|--no-color|--ignore-case|--abbrev(=.*)?|"
                           r"--no-abbrev|-i|--push")


def _is_readonly(cmd: str, args: list[str]) -> bool:
    if cmd in READONLY:
        return not _writes_file(cmd, args)
    if cmd == "git":
        sub, rest, opts = _git_split(args)
        if any(name in _GIT_VALUE or name == "--exec-path" or name.startswith("-c") for name, _ in opts):
            return False
        if any(_long_opt(a, "--output", 5) or a in ("--ext-diff", "--textconv") for a in rest):
            return False
        names = [a for a in rest if not a.startswith("-")]
        if sub in ("branch", "tag", "remote"):
            if not all(_GIT_LIST_OPT.fullmatch(a) for a in rest if a.startswith("-")):
                return False
            if sub == "remote":
                if names and names[0] not in ("show", "get-url"):
                    return False
            elif names and not any(_GIT_LIST_MODE.fullmatch(a) for a in rest):
                return False
        return sub in GIT_READONLY and not (set(args) & GIT_MUTATING_FLAGS)
    if cmd == "find":
        return not ({"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"} & set(args))
    if cmd in ("python3", "python", "node", "pip", "pip3"):
        return args in (["--version"], ["-V"]) or (cmd.startswith("pip") and next((a for a in args if not a.startswith("-")), "") in {"list", "show", "freeze"})
    return False


def _check_redirects(targets: list[str], risk: Risk, mode: str, root: Path) -> None:
    for t in targets:
        if not t or t.isdigit() or t.startswith("&") or t in SAFE_DEV:
            continue
        p = Path(os.path.expanduser(t))
        p = p if p.is_absolute() else root / p
        try:
            real = p.resolve()
        except OSError:
            real = p
        if _is_system_path(real.as_posix()):
            risk.escalate("confirm", f"redirezione verso un percorso di sistema: {t}")
        elif real != root and root not in real.parents:
            risk.escalate("confirm", f"redirezione fuori dalla cartella di lavoro: {t}")
        elif mode == "strict":
            risk.escalate("confirm", f"modalità strict: scrittura su file ({t})")
        elif mode == "normal" and _rule_target(root, real):
            risk.escalate("confirm", f"modifica le regole del progetto ({t})")


# programmi che scrivono sui file nominati (sed e perl solo con -i)
_FILE_WRITERS = {"tee", "cp", "mv", "ln", "install", "dd", "touch", "truncate", "rsync", "patch", "shred", "rm", "ed", "ex",
                 "vi", "vim", "nvim", "nano", "emacs", "split", "csplit", "unlink"}


def _rule_target(root: Path, path: str | Path) -> bool:
    from .rules import is_rule_file
    try:
        return is_rule_file(root, path)
    except (OSError, ValueError, RuntimeError):
        return True   # non verificabile: si chiede


def _check_rules(cmd: str, args: list[str], risk: Risk, root: Path) -> None:
    """Un comando che scrive su CLAUDE.md o su un file @importato. Gli script li ferma la gabbia (sola lettura)."""
    writes = cmd in _FILE_WRITERS or (cmd in READONLY and _writes_file(cmd, args)) or cmd in INTERPRETERS
    if cmd in ("sed", "perl"):
        writes = any(a.startswith(("-i", "--in-place")) or _short_opt(a, "i", "ef") for a in args)
    if not writes:
        return
    for a in args:
        name = a.split("=", 1)[-1]
        if name and not name.startswith("-") and len(name) < 512 and "\n" not in name \
                and _rule_target(root, os.path.expanduser(name)):
            risk.escalate("confirm", f"modifica le regole del progetto ({name})")


_SPLIT_RX = re.compile(r"\s*(?:&&|\|\||;|\n)\s*")


def risky_parts(command: str, mode: str = "normal", root: str | Path | None = None,
                guard: "AgentIgnore | None" = None) -> str:
    """in una catena «a && b && rm c» indica QUALE pezzo chiede conferma, per il titolo del Sì/No."""
    bits = [b for b in _SPLIT_RX.split(command or "") if b.strip()]
    if len(bits) < 2:
        return ""
    out = []
    for b in bits:
        r = classify_command(b, mode, root, guard)
        if r.level != "auto":
            out.append(f"«{b[:80]}» ({'; '.join(r.reasons) or r.level})")
    return ", ".join(out[:3])
