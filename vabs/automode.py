"""
vabs/automode.py — Modalità «auto»: come la modalità auto di Claude Code, niente Sì/No.

  strict  conferma tutto ciò che non è sola lettura
  normal  scritture automatiche (+ istantanea per /annulla), comandi rischiosi → Sì/No
  auto    anche i comandi rischiosi CHE RESTANO NELLA CARTELLA partono da soli (l'istantanea di undo.py li rende
          annullabili); se il comando ha effetti FUORI dalla cartella (sistema, rete, processi, altri file) c'è un dubbio
          vero: invece del Sì/No compaiono delle OPZIONI (esegui · salta e trova un'alternativa · fermati e chiedimi).
Restano BLOCCATI sempre, in ogni modalità (safety.py/agentignore.py): rm sulla home o sul sistema, dischi, segreti
(.env, chiavi ssh), file protetti da .agentignore.
"""
from __future__ import annotations

import os
import re
import shlex
from pathlib import Path
from typing import Any, Awaitable, Callable

__all__ = ["MODES", "outside_effect", "resolve", "RUN", "SKIP", "STOP"]

MODES = ("strict", "normal", "auto")
RUN, SKIP, STOP = "esegui", "salta", "fermati"

# programmi con effetti fuori dalla cartella anche senza percorsi espliciti
_OUTSIDE = {
    "sudo", "doas", "su", "systemctl", "service", "kill", "pkill", "killall", "shutdown", "reboot", "poweroff", "mount",
    "umount", "dd", "mkfs", "fdisk", "parted", "useradd", "userdel", "usermod", "passwd", "crontab", "ssh", "scp", "rsync",
    "apt", "apt-get", "dpkg", "snap", "flatpak", "brew", "chown", "chgrp", "iptables", "ufw", "nmcli", "docker", "podman",
}
_NET_SHELL = re.compile(r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(ba|z|da|k)?sh\b")
_PIP = re.compile(r"\b(pip3?|python3?\s+-m\s+pip)\s+(install|uninstall)\b")
_NPM_GLOBAL = re.compile(r"\b(npm|pnpm|yarn)\b.*\s(-g|--global)\b|\b(gem|cargo)\s+install\b")
_GIT_REMOTE = re.compile(r"\bgit\s+(push|remote\s+(add|set-url|remove))\b")


def outside_effect(command: str, root: Path | str, guard: Any = None) -> str | None:
    """Motivo per cui il comando tocca qualcosa FUORI dalla cartella di lavoro (None = resta nella cartella)."""
    cmd = command or ""
    if _NET_SHELL.search(cmd):
        return "esegue codice scaricato da internet"
    if _GIT_REMOTE.search(cmd):
        return "invia o cambia un repository remoto"
    if (_PIP.search(cmd) and not re.search(r"(^|[\s/])\.?venv/bin/", cmd)) or _NPM_GLOBAL.search(cmd):
        return "installa o toglie pacchetti fuori dal progetto"
    try:
        words = shlex.split(cmd.replace("\n", " ; "), comments=False)
    except ValueError:
        return "comando non analizzabile"
    for w in words:
        if Path(w).name in _OUTSIDE:
            return f"«{Path(w).name}» agisce sul sistema"
    if guard is not None:
        try:
            out = guard.outside_paths(cmd, root)
        except Exception:  # noqa: BLE001 - nel dubbio si chiede
            return "percorsi non analizzabili"
        if out:
            return "tocca file fuori dalla cartella: " + ", ".join(out[:3])
    return None


_DESTROY = {"rm", "rmdir", "unlink", "shred", "truncate", "mv", "srm", "wipe",
            # Windows (nomi confrontati in minuscolo e senza .exe, vedi _verb)
            "del", "erase", "rd", "remove-item", "ri", "move-item", "diskpart", "format"}
# comandi IRREVERSIBILI per natura (dischi, cancellazioni ricorsive di Windows/macOS): in auto servono sempre Sì/No
_IRREV = re.compile(
    r"(?i)(?:^|[\s;&|(\\/])(?:diskpart(?:\.exe)?\b|format(?:\.com)?\s+[a-z]:|"
    r"diskutil(?:\.exe)?\s+(?:erase|secureerase|zero|partition|reformat|apfs\s+delete)\w*|"
    r"hdiutil\s+(?:erase|secure|destroy|eject\s+-force)\w*|"
    r"remove-item\b[^;&|]*-r(?:ecurse)?\b|(?:del|erase)(?:\.exe)?\s+[^;&|]*/[sq]\b|(?:rmdir|rd)(?:\.exe)?\s+[^;&|]*/s\b|"
    r"cipher(?:\.exe)?\s+/w|vssadmin\s+delete|wbadmin\s+delete|bcdedit\s+/delete|clear-disk\b|"
    r"remove-partition\b|tmutil\s+delete)")


def _verb(word: str) -> str:
    """Nome del comando: ultimo componente (/ e \\), minuscolo e senza estensione Windows se è un nome noto."""
    last = re.split(r"[\\/]", word)[-1]
    low = last.lower()
    for ext in (".exe", ".com", ".bat", ".cmd", ".ps1"):
        if low.endswith(ext):
            low = low[: -len(ext)]
            break
    return low if low in _DESTROY else Path(word).name
_GIT_LOSS = re.compile(r"\bgit\s+(?:-\S+\s+)*(?:clean\b[^;&|]*\s-\w*[xX]|reflog\s+(?:expire|delete)|gc\b[^;&|]*--prune|"
                       r"stash\s+(?:drop|clear)|update-ref\s+-d|filter-branch|filter-repo|branch\s+(?:-\S+\s+)*-D)")


_MAGIC = re.compile(r"[*?[]")


def glob_hidden(pat: str) -> list[str]:
    """glob.glob(pat, include_hidden=True): «*» trova anche i file che iniziano con il punto (.git, .env…).
    include_hidden esiste solo da Python 3.11: su 3.10 lo stesso confronto, componente per componente."""
    import glob as _glob
    try:
        return _glob.glob(pat, include_hidden=True)
    except TypeError:
        pass
    import fnmatch
    parts = Path(pat).parts
    if not parts:
        return []
    cur = [parts[0]] if os.path.isabs(pat) else ["."]
    for part in (parts[1:] if os.path.isabs(pat) else parts):
        nxt = []
        for base in cur:
            if not _MAGIC.search(part):
                p = os.path.join(base, part)
                if os.path.lexists(p):
                    nxt.append(p)
                continue
            try:
                names = sorted(os.listdir(base))
            except OSError:
                continue
            nxt += [os.path.join(base, n) for n in fnmatch.filter(names, part)]
        cur = nxt
    if not os.path.isabs(pat):
        cur = [c[2:] if c.startswith("." + os.sep) else c for c in cur]
    return cur


def unrecoverable(command: str, root: Path | str) -> str | None:
    """il comando cancella/sovrascrive qualcosa che «annulla» NON recupera? (.git, file ignorati o esclusi
    dalle istantanee, istantanee spente, operazioni git che buttano la cronologia). None = recuperabile."""
    from . import undo
    cmd = command or ""
    if _IRREV.search(cmd):
        return "comando irreversibile (dischi/cancellazione ricorsiva): «annulla» non lo recupera"
    if _GIT_LOSS.search(cmd):
        return "operazione git che butta via cronologia o file ignorati: «annulla» non la recupera"
    try:
        lx = shlex.shlex(cmd.replace("\n", " ; "), posix=True, punctuation_chars=";&|()")
        lx.whitespace_split = True
        segs = list(lx)
    except ValueError:
        return None
    root = Path(root).resolve()
    verb, hits = "", []
    for w in segs:
        if w and set(w) <= set(";&|()"):
            verb = ""
            continue
        if not verb:
            if "=" in w and not w.startswith("-"):
                continue
            verb = _verb(w)
            continue
        destroy = verb in _DESTROY or (verb == "find" and w in ("-delete",)) or (verb == "dd" and w.startswith("of="))
        if verb == "find" and w == "-delete":
            hits += undo.uncovered_in(root, root)
            continue
        if not destroy or w.startswith("-"):
            continue
        target = w[3:] if verb == "dd" else w
        pat = target if os.path.isabs(target) else str(root / target)
        for m in (glob_hidden(pat) or [pat]):
            hits += undo.uncovered_in(root, m)
        if hits:
            break
    if not hits:
        return None
    if not undo.enabled():
        return "istantanee («annulla») spente: questa cancellazione non si recupera"
    names = ", ".join(os.path.relpath(h, root) if os.path.isabs(h) else h for h in hits[:3])
    return f"cancella cose che «annulla» NON recupera ({names})"


def auto_reason(command: str, root: Path | str, guard: Any, risk: Any) -> str | None:
    """Modalità auto: motivo per cui serve una DECISIONE esplicita (None = parte da solo, isolato nella cartella).
    oltre agli effetti fuori cartella, chiedono sempre i comandi che girano fuori dall'isolamento (risk.host:
    sudo, pacchetti, push, ssh…), quelli che usano la rete e, senza isolamento, qualunque esecuzione di codice."""
    why = outside_effect(command, root, guard)
    from .safety import SCREEN_ON_REASON, turns_on_screen
    if turns_on_screen(command):   # esce dalla cartella per definizione (dati di V.A.B.S)
        why = SCREEN_ON_REASON
    if why is None and getattr(risk, "host", False):
        why = "gira FUORI dall'isolamento (" + "; ".join(getattr(risk, "reasons", []))[:160] + ")"
    if why is None and getattr(risk, "net", False):
        why = "usa la rete"
    if why is None:
        why = unrecoverable(command, root)   # .git, file ignorati, istantanee spente
    if why is None:
        from . import sandbox
        if not sandbox.available():
            why = "nessun isolamento disponibile su questo computer"
    return why


async def resolve(command: str, why: str, choose: Callable[..., Awaitable[Any]] | None,
                  confirm: Callable[[str, str], Awaitable[bool]], who: str = "V.A.B.S") -> str:
    """Il dubbio della modalità auto: opzioni invece del Sì/No. Restituisce RUN, SKIP o STOP."""
    title = f"{who} vuole eseguire un comando con effetti fuori dalla cartella ({why}). Cosa faccio?"
    opts = [(RUN, f"Esegui: {command[:120]}"), (SKIP, "Salta questo comando e trova un'alternativa"),
            (STOP, "Fermati e chiedimi come procedere")]
    if choose is not None:
        picked = await choose(title, opts, [])
        if not picked:
            return SKIP
        for v in (STOP, SKIP, RUN):   # più scelte insieme: vince la più prudente
            if v in picked:
                return v
        return SKIP
    return RUN if await confirm(title, f"$ {command}\n\nMotivo: {why}") else SKIP
