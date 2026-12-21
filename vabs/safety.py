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

import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from vabs.heredoc import interpreter_heredoc, split_heredocs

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
    if not words:
        return
    cmd, args = _norm_cmd(words[0]), words[1:]
    flags = {a for a in args if a.startswith("-")}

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
        sub = next((a for a in args if not a.startswith("-")), "")
        if sub == "push" and ({"-f", "--force", "--force-with-lease", "--mirror", "--delete", "-d", "--prune"} & set(args)
                              or any(a.startswith(("+", "--force", ":")) for a in args[1:])):
            risk.escalate("blocked", "git push forzato o che cancella sul remoto: bloccato (fallo tu se serve)")
        elif sub in GIT_NET:   # servono rete e credenziali (ssh-agent, helper): fuori dalla gabbia, dopo il Sì
            risk.escalate("confirm", f"git {sub} usa la rete e le tue credenziali", host=True, net=True)
        elif sub in GIT_RISKY:
            risk.escalate("confirm", f"git {sub} può perdere/pubblicare lavoro", host=sub in ("push", "fetch", "pull"))
        elif sub == "checkout" and ({"--", "-f", "--force", "-B"} & set(args)):
            risk.escalate("confirm", "git checkout che sovrascrive file locali")
        elif sub == "stash" and any(a in ("drop", "clear") for a in args):
            risk.escalate("confirm", "git stash drop/clear")
        elif sub in GIT_READONLY and (set(args) & GIT_MUTATING_FLAGS):
            risk.escalate("confirm", f"git {sub} con opzioni che modificano il repository")
    elif cmd == "find" and ({"-delete", "-exec", "-execdir", "-ok", "-okdir"} & set(args)):
        risk.escalate("confirm", "find con azioni (-exec/-delete)")
    elif cmd in ("tee", "install", "ln", "cp", "sed", "patch"):
        pass  # controllati dal controllo sui percorsi di sistema qui sotto

    if _runs_code(words[0], cmd, args) and not _sandbox_on():   # senza isolamento vero il codice non verificato chiede
        risk.escalate("confirm", f"esegue codice non verificato ({cmd}) e l'isolamento non è disponibile")

    readonly = _is_readonly(cmd, args)
    if mode == "strict" and not readonly:
        risk.escalate("confirm", "modalità strict: comando non di sola lettura")
    if not readonly:
        for a in args:
            if a.startswith("-"):
                continue
            expanded = os.path.expanduser(a)
            if expanded.startswith("/") and _is_system_path(expanded):
                risk.escalate("confirm", f"tocca un percorso di sistema: {a}", host=True)


_GIT_WORD = re.compile(r"(?:^|[;&|(`\n]|\$\()\s*(?:\w+=\S*\s+)*(?:\S*/)?git(?:\s|$)")


def uses_git(command: str) -> bool:
    """il comando lancia git? Solo allora .git è scrivibile nella gabbia."""
    return bool(_GIT_WORD.search(command or ""))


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
    if cmd in PKG_RUNNERS:
        return next((a for a in args if not a.startswith("-")), "") in PKG_RUN
    return "/" in word and not word.startswith(("/usr/", "/bin/", "/sbin/"))   # ./script, percorso/eseguibile


def _is_readonly(cmd: str, args: list[str]) -> bool:
    if cmd in READONLY:
        return True
    if cmd == "git":
        sub = next((a for a in args if not a.startswith("-")), "")
        return sub in GIT_READONLY and not (set(args) & GIT_MUTATING_FLAGS)
    if cmd == "find":
        return not ({"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fls"} & set(args))
    if cmd in ("python3", "python", "node", "pip", "pip3"):
        return bool({"--version", "-V"} & set(args)) or (cmd.startswith("pip") and next((a for a in args if not a.startswith("-")), "") in {"list", "show", "freeze"})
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
