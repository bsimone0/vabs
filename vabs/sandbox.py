"""
vabs/sandbox.py — isolamento VERO dei comandi bash (Linux, bubblewrap).

Il classificatore (safety.py) decide se chiedere Sì/No guardando il TESTO del comando: non può vedere cosa fa uno
script Python, un glob o una sostituzione. Qui invece il comando gira in namespace separati (mount, PID, IPC, utente,
rete) dove:
  - tutto il sistema è in SOLA LETTURA, si scrive solo nella cartella di lavoro (+ /tmp e ~/.cache PRIVATI, vuoti);
  - i file protetti (.agentignore + DEFAULT_DENY) della cartella di lavoro e i segreti noti della home sono coperti;
  - NESSUN canale verso processi fuori dalla gabbia: /run (bus D-Bus di sessione e di sistema, systemd utente,
    socket di docker/tailscale/cups…), /tmp dell'host (X11, ssh-agent, socket di V.A.B.S) e le variabili del desktop
    (DISPLAY, WAYLAND_DISPLAY, SSH_AUTH_SOCK, DBUS_*…) non esistono dentro; la rete è un namespace VUOTO
    (niente localhost dell'host, niente socket astratti come quello di X11);
  - i file che verranno usati FUORI dalla gabbia (hook e config di git, .agentignore, .claude/, .vscode/, .envrc…)
    sono in sola lettura; se un comando li CREA, il lanciatore (run) li toglie dopo e lo dice;
  - processi figli e demoni muoiono con il comando (namespace PID: bwrap è il loro init).
Rete: solo per i comandi che la chiedono e che hai confermato (net=True), tramite `pasta` (passt) in un namespace
proprio: reti private, LAN, tailnet e indirizzi del PC → blackhole (_net_jail), resta internet pubblica. Senza pasta
safety.py manda i comandi di rete FUORI dalla gabbia solo dopo il Sì; wrap(net=True) senza pasta (o
VABS_SANDBOX_NET=on senza pasta) RIFIUTA il comando invece di usare la rete dell'host. Manca `ip` → rifiuto.
Home: tmpfs privato con solo progetto e strumenti di sviluppo in sola lettura; se il progetto È la home restano
le coperture di HOME_SECRETS. seccomp (solo x86_64: altrove la gabbia gira SENZA filtro, status lo dice; non provato
su ARM). Limiti RAM/processi via cgroup solo se `systemd-run --user --scope` funziona; CPU = peso relativo
(CPUWeight), NON un tetto. Con la rete, un passaggio intermedio (_die_with_parent) fa morire pasta e la gabbia se il
lanciatore muore (timeout di Claude Code). Non è una VM: condivide il kernel.
Su Windows/macOS o senza bwrap: available = False e safety.py chiede Sì/No per ogni esecuzione di codice.
VABS_SANDBOX=off lo spegne (sconsigliato).
"""
from __future__ import annotations

import base64
import json
import os
import re
import shlex
import shutil
import signal
import stat as statmod
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import oscompat

if TYPE_CHECKING:
    from .agentignore import AgentIgnore

__all__ = ["available", "wrap", "wrap_shell", "wrap_host_shell", "jail_env", "host_env", "ENV_ALLOW", "run", "masks", "status", "HOME_SECRETS", "GIT_CREDENTIAL_GLOBS", "git_credential_paths", "PROTECTED", "is_protected",
           "protected_state", "enforce_protected", "pasta_available", "seccomp_supported", "degraded"]

# percorsi relativi alla home da coprire sempre (cartelle o file)
HOME_SECRETS = (
    ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".password-store", ".mozilla", ".thunderbird",
    ".config/gh", ".config/gcloud", ".config/hub", ".config/chromium", ".config/google-chrome", ".config/BraveSoftware",
    ".local/share/keyrings", ".pki", ".claude/.credentials.json", ".claude.json", ".netrc", ".git-credentials",
    ".pgpass", ".pypirc", ".npmrc", ".bash_history", ".zsh_history", ".python_history", ".psql_history",
    ".node_repl_history", ".mysql_history", ".lesshst", ".viminfo", ".Xauthority", ".ICEauthority",
    ".emulator_console_auth_token", ".android/adbkey",
    # archivi delle credenziali di git (store XDG, socket di «cache», Git Credential Manager in chiaro)
    ".config/git/credentials", ".git-credential-cache", ".gcm",
    # segreti di macOS e Windows (percorsi relativi alla home, Path li normalizza per OS). Solo aggiunte.
    "Library/Keychains", "Library/Cookies", "Library/Messages", "Library/Mail", "Library/Safari",
    "Library/Application Support/Google/Chrome", "Library/Application Support/Chromium",
    "Library/Application Support/BraveSoftware", "Library/Application Support/Microsoft Edge",
    "Library/Application Support/Firefox", "Library/Application Support/com.apple.sharedfilelist",
    "Library/Group Containers", "Library/Application Support/AddressBook", "Library/Application Support/Claude",
    ".config/rclone", ".config/Claude", ".docker/config.json",
    "AppData/Roaming/Microsoft/Credentials", "AppData/Local/Microsoft/Credentials", "AppData/Local/Microsoft/Vault",
    "AppData/Roaming/Microsoft/Vault", "AppData/Roaming/Microsoft/Protect", "AppData/Roaming/Microsoft/SystemCertificates",
    "AppData/Local/Google/Chrome/User Data", "AppData/Local/Microsoft/Edge/User Data",
    "AppData/Local/BraveSoftware", "AppData/Roaming/Mozilla/Firefox", "AppData/Roaming/Thunderbird",
    "AppData/Roaming/gnupg", "AppData/Roaming/GitHub CLI", "AppData/Roaming/npm/.npmrc", "AppData/Roaming/Claude",
    "AppData/Local/Packages/Microsoft.MicrosoftEdge.Stable_8wekyb3d8bbwe",
    "NTUSER.DAT", "ntuser.dat.LOG1", "ntuser.dat.LOG2",
)
# varianti con suffisso (copie, backup, lock) delle credenziali di git, relative alla home; quelle sotto
# $XDG_CONFIG_HOME/git/ e i file di `credential.helper store --file` / `cache --socket` li trova git_credential_paths()
GIT_CREDENTIAL_GLOBS = (".git-credentials*", ".config/git/credentials*")
# (audit finale V1): la home NON è più montata (prima: sola lettura con un elenco di segreti coperti, troppo
# corto: rclone, trascrizioni di Claude, vault, Documenti… restavano leggibili). Nella gabbia la home è un tmpfs
# vuoto e privato; tornano, in SOLA LETTURA, solo il progetto (scrivibile) e questi strumenti di sviluppo.
# VABS_SANDBOX_HOME_ALLOW="a:b" aggiunge altri percorsi relativi alla home (scelta tua, sempre in sola lettura).
HOME_TOOLS = (".local/bin", ".local/lib", ".cargo", ".rustup", ".nvm", ".npm-global", ".pyenv", ".deno", ".bun",
              "go", ".sdkman", ".volta", ".local/share/pnpm", ".gitconfig",
              # di ~/.config/git solo i file di configurazione (mai la cartella: dentro c'è `credentials`)
              ".config/git/config", ".config/git/ignore", ".config/git/attributes")
# file del progetto che vengono USATI o ESEGUITI fuori dalla gabbia (git, editor, direnv, Claude Code, regole di V.A.B.S)
PROTECTED = (".agentignore", ".git/config", ".git/commondir", ".git/config.worktree", ".git/hooks", ".git/info", ".git/modules", ".claude", ".agents", ".codex", ".vscode", ".idea",
             ".envrc", ".direnv", ".pre-commit-config.yaml", ".husky", ".gitmodules", ".devcontainer", ".mcp.json")
# variabili che portano a socket del desktop o a credenziali di sessione
DESKTOP_ENV = ("DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS", "SSH_AUTH_SOCK", "SSH_AGENT_PID", "GPG_AGENT_INFO",
               "DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "XAUTHORITY", "XDG_RUNTIME_DIR", "SESSION_MANAGER",
               "GNOME_KEYRING_CONTROL", "PULSE_SERVER", "PIPEWIRE_REMOTE", "KRB5CCNAME", "XDG_SESSION_ID",
               "DESKTOP_STARTUP_ID", "XDG_ACTIVATION_TOKEN", "TMUX", "STY", "VABS_CORE_SOCK")
# uniche chiavi che restano in un repository creato nella gabbia (una lista nera si aggira: merge.x.driver…)
_GIT_SAFE_KEYS = re.compile(
    r"core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|symlinks|autocrlf)"
    r"|user\.(name|email)|init\.defaultbranch|extensions\.objectformat|pull\.rebase"
    r"|remote\..*\.(url|pushurl|fetch|mirror|tagopt)|branch\..*\.(remote|merge|rebase)|submodule\..*\.(url|active|branch)", re.S)
# ambiente della gabbia = SOLO questa allowlist (filtrata da _jail all'exec di bwrap). Prima passava tutto l'ambiente del
# chiamante: col Bash di Claude Code entravano CLAUDE_CODE_MESSAGING_TOKEN, CLAUDE_CODE_OAUTH_TOKEN, ANTHROPIC_API_KEY…
# Servono solo percorsi, lingua, terminale e cartelle delle toolchain: nessun valore segreto. Il protocollo di Claude Code
# (cwd, output) resta FUORI dalla gabbia, nella shell che chiama il lanciatore, quindi non ha bisogno di CLAUDE_*.
ENV_ALLOW = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LANGUAGE", "TZ", "TERM", "COLORTERM", "NO_COLOR",
             "COLUMNS", "LINES", "PAGER", "GIT_PAGER", "EDITOR", "VISUAL", "DEBIAN_FRONTEND", "GIT_TERMINAL_PROMPT",
             "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE", "PYTHONIOENCODING", "PIP_DISABLE_PIP_VERSION_CHECK",
             "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS",
             "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME", "XDG_CONFIG_DIRS", "XDG_DATA_DIRS",
             "CARGO_HOME", "RUSTUP_HOME", "GOPATH", "GOROOT", "GOBIN", "GOMODCACHE", "GOCACHE", "GOFLAGS", "NVM_DIR",
             "NVM_BIN", "NODE_PATH", "NPM_CONFIG_PREFIX", "npm_config_prefix", "PNPM_HOME", "VOLTA_HOME", "BUN_INSTALL",
             "DENO_INSTALL", "DENO_DIR", "PYENV_ROOT", "PYENV_VERSION", "SDKMAN_DIR", "JAVA_HOME", "ANDROID_HOME",
             "ANDROID_SDK_ROOT", "FLUTTER_ROOT", "PUB_CACHE", "GRADLE_USER_HOME", "PKG_CONFIG_PATH", "LD_LIBRARY_PATH")
ENV_ALLOW_PREFIX = ("LC_",)
# nomi che non entrano MAI, nemmeno con VABS_SANDBOX_ENV_ALLOW (né nella gabbia né, col lanciatore --host, fuori)
_ENV_SECRET = re.compile(r"(KEY|TOKEN|SECRET|PASSW|CREDENTIAL|PRIVATE)", re.I)          # = ToolBox._clean_env
_ENV_SECRET_JAIL = re.compile(r"(AUTH|COOKIE|SESSION|PASS)", re.I)   # in più, solo per le aggiunte alla gabbia
_ENV_NEVER_PREFIX = ("ANTHROPIC_", "CLAUDE", "VABS_CORE")


def _env_never(name: str, jail: bool = True) -> bool:
    return name.upper().startswith(_ENV_NEVER_PREFIX) or bool(_ENV_SECRET.search(name)) or \
        (jail and bool(_ENV_SECRET_JAIL.search(name)))


def jail_env(src: "dict[str, str] | os._Environ[str] | None" = None) -> dict[str, str]:
    """Variabili che entrano nella gabbia: ENV_ALLOW, LC_*, più i nomi di VABS_SANDBOX_ENV_ALLOW="A:B" (es. http_proxy)
    purché non siano segreti (_env_never). Le variabili del desktop (DESKTOP_ENV) restano fuori comunque."""
    src = os.environ if src is None else src
    extra = {x.strip() for x in src.get("VABS_SANDBOX_ENV_ALLOW", "").split(":") if x.strip()}
    out: dict[str, str] = {}
    for k, v in src.items():
        if k in DESKTOP_ENV or "\0" in v or "=" in k:
            continue
        if k in ENV_ALLOW or k.startswith(ENV_ALLOW_PREFIX) or (k in extra and not _env_never(k)):
            out[k] = v
    return out


def host_env(src: "dict[str, str] | os._Environ[str] | None" = None) -> dict[str, str]:
    """per i comandi di Claude approvati FUORI dalla gabbia (sudo, push…): tutto l'ambiente tranne le
    credenziali (ANTHROPIC_*, CLAUDE*, nomi con KEY/TOKEN/SECRET/…). Lo stesso criterio di ToolBox._clean_env."""
    src = os.environ if src is None else src
    return {k: v for k, v in src.items() if not _env_never(k, jail=False)}   # SSH_AUTH_SOCK, D-Bus: servono


SKIP_WALK = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox"}
MAX_WALK = 50_000          # oltre: il comando NON parte (fail-closed): coperture incomplete = file esclusi leggibili


class SandboxIncomplete(RuntimeError):
    """La scansione dei file protetti non è finita: niente protezione a metà, il comando non viene eseguito."""
_INSTALL_DIR = Path(__file__).resolve().parent.parent

# ── ──
# M4: con la rete concessa la gabbia raggiungeva LAN, tailnet e i servizi del PC (anche via il suo IP Tailscale).
# Ora, dentro il namespace di pasta, le reti private sono «blackhole»: resta solo internet pubblica; il DNS passa da
# pasta (--dns-forward) verso un indirizzo di documentazione che nessuna rete usa.
PRIVATE4 = ("0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24",
            "192.168.0.0/16", "198.18.0.0/15", "224.0.0.0/4", "240.0.0.0/4")
PRIVATE6 = ("fc00::/7", "fe80::/10", "fec0::/10")
DNS_FWD = "203.0.113.53"
# B2: limiti (cgroup via systemd-run --user --scope; senza, solo i limiti per processo) e seccomp.
MEM_MAX = os.getenv("VABS_SANDBOX_MEM", "3G")
TASKS_MAX = os.getenv("VABS_SANDBOX_TASKS", "512")
CPU_WEIGHT = os.getenv("VABS_SANDBOX_CPU", "20")    # priorità bassa: il PC resta reattivo (nessun tetto rigido)
# syscall x86_64 negate nella gabbia: superficie d'attacco del kernel che i programmi normali non usano
SECCOMP_EPERM = {"syslog": 103, "pivot_root": 155, "acct": 163, "mount": 165, "umount2": 166, "swapon": 167,
                 "swapoff": 168, "reboot": 169, "init_module": 175, "delete_module": 176, "kexec_load": 246,
                 "add_key": 248, "request_key": 249, "keyctl": 250, "unshare": 272, "perf_event_open": 298,
                 "name_to_handle_at": 303, "open_by_handle_at": 304, "setns": 308, "finit_module": 313,
                 "kexec_file_load": 320, "bpf": 321, "userfaultfd": 323, "open_tree": 428, "move_mount": 429,
                 "fsopen": 430, "fsconfig": 431, "fsmount": 432, "fspick": 433, "mount_setattr": 442}
SECCOMP_ENOSYS = {"io_uring_setup": 425, "io_uring_enter": 426, "io_uring_register": 427, "clone3": 435}
CLONE_NS = 0x7E020080   # CLONE_NEWNS|NEWCGROUP|NEWUTS|NEWIPC|NEWUSER|NEWPID|NEWNET|NEWTIME
_state: dict[str, bool] = {}


def available() -> bool:
    """bwrap presente e funzionante (namespace utente permessi). Risultato memorizzato."""
    if os.getenv("VABS_SANDBOX", "").lower() in ("off", "0", "no"):
        return False
    if "ok" in _state:
        return _state["ok"]
    ok = False
    exe = shutil.which("bwrap")
    if sys.platform == "darwin":   # sandbox-exec, acceso solo se la prova vera all'avvio riesce
        from . import sandbox_os
        ok = sandbox_os.mac_available()
    elif sys.platform.startswith("linux") and exe:
        try:
            ok = subprocess.run([exe, "--ro-bind", "/", "/", "--dev", "/dev", "--unshare-pid", "--unshare-net",
                                 "--die-with-parent", "true"], capture_output=True, timeout=10).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
    _state["ok"] = ok
    return ok


UNSEEN = ("/run", "/tmp", "/var/tmp", "/dev/shm")   # nosec B108 - nella gabbia sono altre cartelle, vuote (vedi wrap)


def _doors(root: Path) -> bool:
    """dalla gabbia si raggiunge un programma del PC attraverso un socket sul disco (un database, un servizio)? La rete è chiusa, ma
    quei file si aprono anche dove è tutto in sola lettura. Quelli dentro la cartella di lavoro li vede undo.look. Nel dubbio sì."""
    hidden = [os.path.realpath(x) for x in (*UNSEEN, *([Path.home()] if home_private(root) else []))]
    try:
        rows = Path("/proc/net/unix").read_text(encoding="utf-8", errors="surrogateescape").splitlines()[1:]
    except OSError:
        return True
    for real in {os.path.realpath(c[7]) for c in (r.split(None, 7) for r in rows) if len(c) == 8 and c[7].startswith("/")}:
        if not any(_under(real, h) for h in hidden) and os.path.exists(real) and os.access(real, os.W_OK):
            return True
    return False


def sealed(command: str, risk: Any, root: str | Path) -> bool:
    """finito il comando, ciò che ha fatto sta tutto nella cartella di lavoro e nessuno dei suoi programmi è ancora vivo? Solo la gabbia
    di Linux (sul Mac chi si stacca con setsid sopravvive), senza rete, senza git (.git resta in sola lettura), senza servizi raggiungibili."""
    from .safety import uses_git
    return (sys.platform.startswith("linux") and available() and not (risk.host or risk.net or _net_all() or uses_git(command))
            and not _doors(Path(os.path.realpath(root))))


def pasta_available() -> bool:
    return shutil.which("pasta") is not None


def seccomp_supported() -> bool:
    """il filtro (seccomp_program) conosce solo i numeri delle syscall x86_64. Altrove applicarlo negherebbe
    OGNI syscall (nessun comando partirebbe): la gabbia gira senza filtro e status/diagnostica lo dicono."""
    return os.uname().machine.lower() in ("x86_64", "amd64")


def degraded() -> list[str]:
    """protezioni della gabbia NON attive su questo PC (vuoto = tutto attivo). Per status e diagnostica."""
    if not available():
        return ["isolamento"]
    if sys.platform == "darwin":   # cosa la gabbia macOS NON fa rispetto a quella Linux
        return ["limiti RAM/processi (non esistono su macOS)",
                "rete dei comandi confermati: anche rete locale (sandbox-exec non separa internet dalla LAN)"]
    out = []
    if not seccomp_supported():
        out.append(f"seccomp (filtro solo x86_64, qui {os.uname().machine})")
    if not limits_available():
        out.append("limiti RAM/processi (manca systemd-run --user --scope)")
    if not net_jail_available():
        out.append("rete isolata (manca pasta o ip)" + (": con VABS_SANDBOX_NET=on ogni comando è RIFIUTATO"
                                                         if _net_all() else ""))
    return out


def status() -> str:
    if available() and sys.platform == "darwin":
        return ("isolamento macOS sandbox-exec ATTIVO (provato all'avvio: home privata tranne progetto e strumenti, "
                "scritture solo nella cartella di lavoro e nei temporanei, .git solo per git, rete spenta salvo i comandi "
                "confermati; SENZA limiti RAM/processi)")
    if available():
        net = ("rete solo per i comandi confermati: internet pubblica, niente LAN/tailnet/servizi del PC" if net_jail_available()
               else "comandi di rete fuori dalla gabbia dopo il Sì (installa passt e iproute2 per isolarli)")
        if _net_all():
            net = ("rete pubblica per tutti i comandi (VABS_SANDBOX_NET=on)" if net_jail_available()
                   else "VABS_SANDBOX_NET=on ma manca pasta/ip: ogni comando isolato viene RIFIUTATO")
        lim = (f"limiti cgroup RAM {MEM_MAX}, {TASKS_MAX} processi, CPU a peso relativo {CPU_WEIGHT} (non un tetto)"
               if limits_available() else "SENZA limiti RAM/processi (manca systemd-run --user --scope; resta il timeout)")
        sec = "seccomp" if seccomp_supported() else f"SENZA seccomp (filtro solo x86_64, qui {os.uname().machine})"
        return (f"isolamento bubblewrap ATTIVO ({net}; home privata (solo progetto e strumenti di sviluppo), scritture solo nella cartella di lavoro, .git solo per git; "
                f"niente D-Bus/X11/ssh-agent; {sec}; {lim})")
    if os.name == "nt":
        from . import sandbox_os
        low = sandbox_os._state.get("win:" + str(Path.cwd().resolve()))
        if low:
            state = "; i comandi girano a integrità BASSA (non scrivono fuori dalla cartella)"
        elif low is None and os.getenv("VABS_WIN_LOWIL", "").lower() not in ("off", "0", "no"):
            state = "; integrità bassa: si prova al primo comando"   # prima della prova non è «non attiva»
        else:
            state = "; integrità bassa non attiva" + (f" ({sandbox_os.why_not()})" if sandbox_os.why_not() else "")
        return "Windows: nessuna gabbia completa, ogni esecuzione di codice chiede Sì/No" + state
    from . import sandbox_os
    why = f" (prova macOS fallita: {sandbox_os.why_not()})" if sys.platform == "darwin" and sandbox_os.why_not() else ""
    return "isolamento NON disponibile (manca bubblewrap o non è Linux)" + why + ": ogni esecuzione di codice chiede Sì/No"


def _net_all() -> bool:
    return os.getenv("VABS_SANDBOX_NET", "").lower() in ("on", "1", "si", "sì", "yes")


def masks(root: Path, guard: "AgentIgnore | None") -> tuple[list[str], list[str]]:
    """(file da coprire, cartelle da coprire), percorsi REALI esistenti."""
    files: set[str] = set()
    dirs: set[str] = set()

    def add(p: str | Path) -> None:
        try:
            real = os.path.realpath(p)
        except OSError:
            return
        if os.path.isdir(real):
            dirs.add(real)
        elif os.path.exists(real):
            files.add(real)

    home = Path.home()
    for rel in HOME_SECRETS:
        if (home / rel).exists():
            add(home / rel)
    for p in git_credential_paths(home):
        add(p)
    try:
        from .config import data_dir
        add(data_dir())            # chiavi cifrate, dispositivi, sessioni web, chat di V.A.B.S
    except Exception:  # noqa: BLE001
        pass
    for p in _INSTALL_DIR.glob(".env*"):
        if p.name != ".env.example":
            add(p)
    if guard is not None:
        seen = 0
        root_s = str(root)
        for cur, dnames, fnames in os.walk(root_s, followlinks=False):
            rel_dir = os.path.relpath(cur, root_s)
            rel_dir = "" if rel_dir == "." else rel_dir + "/"
            keep = []
            for d in dnames:
                full = os.path.join(cur, d)
                if guard.matches(rel_dir + d, is_dir=True) or guard.is_ignored(full):
                    add(full)
                elif os.path.islink(full):
                    if guard.is_ignored(os.path.realpath(full)):
                        add(full)
                elif d not in SKIP_WALK:
                    keep.append(d)
            dnames[:] = keep
            for f in fnames:
                full = os.path.join(cur, f)
                if guard.matches(rel_dir + f) or (os.path.islink(full) and guard.is_ignored(full)):
                    add(full)
            seen += len(fnames) + len(dnames)
            if seen > MAX_WALK:
                raise SandboxIncomplete(f"cartella troppo grande da proteggere (oltre {MAX_WALK} elementi): "
                                        "il comando non è stato eseguito. Usa una sottocartella più piccola come cartella di lavoro.")
    return sorted(files), sorted(dirs)


def is_protected(root: str | Path, path: str | Path) -> bool:
    """Il percorso è (o sta dentro) un file PROTECTED della cartella di lavoro."""
    root_p = Path(root).resolve()
    p = Path(path)
    p = (p if p.is_absolute() else root_p / p)
    for cand in {Path(os.path.normpath(p)), p.resolve()}:
        try:
            rel = cand.relative_to(root_p).as_posix()
        except ValueError:
            continue
        from . import agentignore   #/233: macOS, Windows e dischi FAT: .GIT/hooks è .git/hooks
        if _named_protected(rel.lower()) and (_named_protected(rel) or agentignore.case_insensitive_fs(root_p)
                                              or agentignore.folds_case(cand.parent)):
            return True
    return _other_name(root_p, p)


def _named_protected(rel: str) -> bool:
    parts = rel.split("/")   # anche nelle sottocartelle (sub/.git/config, a/b/.claude/…)
    return any(tail == r or tail.startswith(r + "/") for tail in ("/".join(parts[i:]) for i in range(len(parts)))
               for r in PROTECTED) or bool(_WORKTREE_FILE.search(rel))


def _other_name(root_p: Path, p: Path) -> bool:
    """`p` è la destinazione (o un anello) di un link protetto, o un hard link a un file protetto."""
    try:
        links, targets, files = _guarded(root_p)
    except SandboxIncomplete:   # cartella enorme (lì i comandi non partono): si guardano le protezioni della radice
        links, targets, files = _guarded(root_p, deep=False)
    top = str(root_p)
    norm = os.path.normpath(p)
    real = os.path.realpath(p)
    if norm in links or any(_under(real, t) for t in targets if t != top and not _under(top, t)):
        return True
    try:
        if os.path.isfile(real) and os.stat(real).st_nlink > 1:
            return any(os.path.samefile(real, f) for f in files if os.path.exists(f))
    except OSError:
        return True
    return False


MAX_GUARDED = 5_000                # voci dentro le cartelle protette (oltre: non seguite)
MAX_SNAP_FILE, MAX_SNAP = 256_000, 8_000_000


def _under(path: str, top: str) -> bool:
    return path == top or path.startswith(top.rstrip(os.sep) + os.sep)


def _follow(path: str, top: str) -> tuple[dict[str, str], str]:
    """(link attraversati dentro `top` {percorso: destinazione scritta}, percorso finale)."""
    links: dict[str, str] = {}
    cur = Path(path).anchor
    todo = list(Path(path).parts[1:])
    hops = 0
    while todo:
        part = todo.pop(0)
        if part == "..":
            cur = os.path.dirname(cur)
            continue
        nxt = os.path.join(cur, part)
        if os.path.islink(nxt) and hops < 40:
            hops += 1
            dest = os.readlink(nxt)
            if _under(nxt, top):
                links[nxt] = dest
            if os.path.isabs(dest):
                cur = Path(dest).anchor
                todo = list(Path(dest).parts[1:]) + todo
            else:
                todo = list(Path(dest).parts) + todo
            continue
        cur = nxt
    return links, cur


def _guarded(root_p: Path, deep: bool = True) -> tuple[dict[str, str], set[str], set[str]]:
    """Di ciò che è protetto ed esiste: link attraversati, destinazioni dei link dentro il progetto, file veri."""
    top = os.path.realpath(root_p)
    links: dict[str, str] = {}
    targets: set[str] = set()
    files: set[str] = set()
    rels = list(PROTECTED)
    for rel, kind in scan_protected(root_p, MAX_WALK) if deep else ():
        if kind != "bare":
            rels.append(rel)
            if kind == ".git" and os.path.islink(os.path.join(top, rel)):
                rels += [f"{rel}/{r[5:]}" for r in PROTECTED if r.startswith(".git/")]
    todo = [os.path.join(top, r) for r in dict.fromkeys(rels)]
    seen = 0
    while todo and seen < MAX_GUARDED:
        path = todo.pop()
        if not os.path.lexists(path):
            continue
        seen += 1
        chain, final = _follow(path, top)
        if chain:
            links.update(chain)
            # la cartella di un repository mai per intero (git non potrebbe scrivere): contano le sue voci protette
            if _under(final, top) and final != top and (os.path.basename(path) != ".git" or os.path.isfile(final)):
                targets.add(final)
        if os.path.basename(path) == ".git" and not os.path.isfile(final):
            continue   # il repository: contano solo le sue voci, già in elenco
        if os.path.isfile(final):
            files.add(final)
        elif os.path.isdir(final) and _under(final, top) and final != top:
            try:
                todo += [e.path for e in os.scandir(final) if e.name not in SKIP_WALK | {"objects", "worktrees"}]
            except OSError:
                pass
    return links, targets, files


def _guard_state(root_p: Path) -> dict[str, Any]:
    top = os.path.realpath(root_p)
    links, targets, files = _guarded(root_p)
    st: dict[str, Any] = {"links": {}, "targets": {}, "snap": {}}
    for path, dest in links.items():
        parent = os.lstat(os.path.dirname(path))
        st["links"][path] = [dest, parent.st_dev, parent.st_ino]
    for final in targets:
        if _under(top, final):
            continue
        dirs, d = [], os.path.dirname(final)
        while _under(d, top) and d != top:
            got = _entry(d)
            dirs.append([d, *(got[1][:2] if got else (0, 0))])
            d = os.path.dirname(d)
        got = _entry(final)
        st["targets"][final] = [list(got[1][:2]) if got else None, dirs]
    total = 0
    for f in sorted(files):   # contenuto dei file che hanno (o su Mac possono avere) un secondo nome scrivibile
        try:
            s = os.stat(f)
            if (s.st_nlink > 1 or sys.platform == "darwin") and s.st_size <= MAX_SNAP_FILE and total + s.st_size <= MAX_SNAP:
                st["snap"][f] = [Path(f).read_bytes(), statmod.S_IMODE(s.st_mode)]
                total += s.st_size
        except OSError:
            pass
    return st


def _same_place(path: str) -> bool:
    """La cartella che contiene `path` non è stata sostituita da un link (mai scrivere o rinominare attraverso)."""
    parent = os.path.dirname(path)
    return os.path.realpath(parent) == parent


def _enforce_links(root_p: Path, before: dict) -> list[str]:
    """Link protetti, loro destinazioni e file con un secondo nome: tornano com'erano; il nuovo si mette da parte."""
    top = os.path.realpath(root_p)
    undone: list[str] = []

    def rel(path: str) -> str:
        return os.path.relpath(path, top)
    for path, (dest, dev, ino) in sorted(before.get("links", {}).items()):
        try:
            if os.path.islink(path) and os.readlink(path) == dest:
                continue
            parent = os.lstat(os.path.dirname(path))
            if not os.path.lexists(path) and (parent.st_dev, parent.st_ino) != (dev, ino):
                continue   # cartella spostata con il suo link: non è stato tolto
            if not _same_place(path):
                undone.append(f"NON RIPRISTINATO {rel(path)}")
                continue
            if os.path.lexists(path):
                _set_aside(Path(path))
            os.symlink(dest, path)
            undone.append(rel(path))
        except FileNotFoundError:
            continue
        except OSError:
            undone.append(f"NON RIPRISTINATO {rel(path)}")
    for final, (ident, dirs) in before.get("targets", {}).items():
        got = _entry(final)
        if got is None or (ident is not None and list(got[1][:2]) == ident):
            continue
        moved = any((_entry(d) or ((), ()))[1][:2] != (dev, ino) for d, dev, ino in dirs)
        if (ident is None or moved) and _same_place(final):
            try:
                _set_aside(Path(final))
                undone.append(rel(final))
            except OSError:
                undone.append(f"NON RIMOSSO {rel(final)}")
    for f, (data, mode) in before.get("snap", {}).items():
        try:
            st = os.lstat(f)
            if not statmod.S_ISREG(st.st_mode) or not _same_place(f):
                continue
            now = Path(f).read_bytes()
            if now == data and statmod.S_IMODE(st.st_mode) == mode:
                continue
            os.chmod(f, mode | 0o200)
            if now != data:
                copy, n = Path(f + ".vabs-tolto"), 1
                while os.path.lexists(copy):
                    copy, n = Path(f"{f}.vabs-tolto-{n}"), n + 1
                copy.write_bytes(now)
                Path(f).write_bytes(data)   # sul posto: resta lo stesso file
            os.chmod(f, mode)
            undone.append(rel(f))
        except FileNotFoundError:
            continue
        except OSError:
            undone.append(f"NON RIPRISTINATO {rel(f)}")
    return undone


# ---------------------------------------------------------------- registro delle pulizie in sospeso
def _journal_dir() -> Path:
    from .config import data_dir
    return data_dir() / "pulizie"   # la cartella dati è coperta nella gabbia


def _encode(before: dict) -> dict:
    d = dict(before)
    d["places"] = [[list(k), v] for k, v in before.get("places", {}).items()]
    for key in ("objects", "locked"):
        d[key] = [list(x) for x in before.get(key, ())]
    d["snap"] = {f: [base64.b64encode(data).decode("ascii"), mode] for f, (data, mode) in before.get("snap", {}).items()}
    return d


def _decode(d: dict) -> dict:
    before = dict(d)
    before["places"] = {tuple(k): v for k, v in d["places"]}
    for key in ("objects", "locked"):
        before[key] = {tuple(x) for x in d[key]}
    before["snap"] = {f: [base64.b64decode(data), mode] for f, (data, mode) in d["snap"].items()}
    return before


def arm(root: str | Path, before: dict) -> "tuple[Any, Path] | None":
    """Scrive lo stato di prima e tiene il lucchetto finché il comando è in corso: se il processo muore (SIGKILL) il
    registro resta, e recover() fa la pulizia al comando dopo."""
    try:
        folder = _journal_dir()
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        f = os.fdopen(fd, "r+", encoding="ascii")
        oscompat.lock_file(f, blocking=False)
        json.dump({"root": os.path.realpath(root), "before": _encode(before)}, f)
        f.flush()
        path = Path(tmp).with_suffix(".json")
        os.replace(tmp, path)
        return f, path
    except (OSError, TypeError, ValueError) as e:
        print(f"V.A.B.S: registro della pulizia non scritto ({e})", file=sys.stderr)
        return None


def _release(handle: "tuple[Any, Path] | None") -> None:
    if handle:
        handle[0].close()


def disarm(handle: "tuple[Any, Path] | None") -> None:
    if handle:
        handle[1].unlink(missing_ok=True)
        _release(handle)


def recover(root: str | Path) -> list[str]:
    """Pulizie rimaste in sospeso per questa cartella (comando ucciso). Nel frattempo l'utente può aver creato file
    suoi: qui NIENTE si cancella, si rinomina (.vabs-tolto)."""
    done: list[str] = []
    try:
        pending = sorted(_journal_dir().glob("*.json"))
    except OSError:
        return done
    top = os.path.realpath(root)
    for path in pending:
        try:
            with open(path, "r+", encoding="ascii") as f:
                oscompat.lock_file(f, blocking=False)   # OSError = comando ancora in corso
                data = json.load(f)
                if data["root"] != top:
                    continue
                before = _decode(data["before"])
                done += [*enforce_protected(root, before, keep=True), *before.get("aside", ())]
                path.unlink(missing_ok=True)
        except (OSError, ValueError, KeyError, TypeError, SandboxIncomplete):
            continue
    return done


def _recovered(done: list[str]) -> str:
    if not done:
        return ""
    return ("V.A.B.S: un comando di prima è stato interrotto senza la pulizia: fatta ora. Messi da parte (.vabs-tolto, "
            "niente cancellato): " + ", ".join(done))


# dentro i worktree questi due file spostano config e hook di git dove nessuno controlla
_WORKTREE_FILE = re.compile(r"(^|/)\.git/worktrees/[^/]+/(commondir|config\.worktree)$")


def _open_dir(path: str, opened: "dict[str, int] | None") -> None:
    """Dopo il comando: una cartella resa illeggibile o non scrivibile (chmod) non deve fermare la pulizia. Il modo
    originale è segnato in `opened` e rimesso alla fine."""
    if opened is None:
        return
    try:
        st = os.lstat(path)
        if statmod.S_ISDIR(st.st_mode) and st.st_mode & 0o700 != 0o700:
            os.chmod(path, statmod.S_IMODE(st.st_mode) | 0o700)
            opened.setdefault(path, statmod.S_IMODE(st.st_mode))
    except OSError:
        pass


def _read(path: Path) -> bytes | None:
    """Contenuto di un piccolo file VERO (mai link, fifo o dispositivi: una fifo bloccherebbe la pulizia per sempre),
    senza gli a capo finali. Niente strip(): git non lo fa, e gli spazi cambiano il percorso."""
    try:
        st = os.lstat(path)
        if not statmod.S_ISREG(st.st_mode) or st.st_size > 4096:
            return None
        return path.read_bytes().rstrip(b"\r\n")
    except OSError:
        return None


_BARE_ITEMS = ("config", "hooks", "commondir", "config.worktree")   # ciò che git esegue in un repository nudo


def _looks_bare(here: str, names: set[str]) -> bool:
    """Cartella che git userebbe come repository: HEAD valido e objects/ o commondir."""
    if "HEAD" not in names or not names & {"objects", "commondir"}:
        return False
    head = os.path.join(here, "HEAD")
    if os.path.islink(head):
        return os.readlink(head).startswith("refs/")
    try:   # come git: conta solo l'inizio del file, qualunque sia la sua lunghezza; esadecimale anche maiuscolo
        if not statmod.S_ISREG(os.lstat(head).st_mode):
            return False
        with open(head, "rb") as f:
            start = f.read(256)
    except OSError:
        return False
    return bool(re.match(rb"ref:\s*refs/|[0-9a-fA-F]{40}", start))


def scan_protected(root: str | Path, limit: int | None = None, opened: "dict[str, int] | None" = None,
                   heavy: "list[str] | None" = None) -> list[tuple[str, str]]:
    """(percorso relativo, voce PROTECTED o «.git») di ciò che esiste, a ogni profondità; i link non si seguono.
    Dentro le cartelle pesanti (SKIP_WALK, elencate in `heavy`) solo il primo livello: più giù pensa _enforce_heavy. Oltre `limit` elementi: SandboxIncomplete."""
    from . import agentignore
    from .agentignore import case_insensitive_fs
    root_s = str(Path(root))
    low = case_insensitive_fs(Path(root))
    names = {r for r in PROTECTED if "/" not in r} | {".git"}
    inner = [r[len(".git/"):] for r in PROTECTED if r.startswith(".git/")]
    found: list[tuple[str, str]] = []
    seen = 0
    todo = [("", True)]
    linked: set[str] = set()
    while todo:
        rel_dir, deep = todo.pop()
        here = os.path.join(root_s, rel_dir) if rel_dir else root_s
        _open_dir(here, opened)
        try:
            entries = list(os.scandir(here))
        except OSError:
            continue
        seen += len(entries)
        if limit is not None and seen > limit:
            raise SandboxIncomplete(f"cartella troppo grande da proteggere (oltre {limit} elementi): "
                                    "il comando non è stato eseguito. Usa una sottocartella più piccola come cartella di lavoro.")
        if _looks_bare(here, {e.name for e in entries}):
            found.append((rel_dir.rstrip("/") or ".", "bare"))   # «nudo»: config e hook stanno nella cartella stessa
            found += [(rel_dir + x, "bare-item") for x in _BARE_ITEMS if os.path.lexists(os.path.join(here, x))]
            for x in ("", "hooks", "info"):
                _open_dir(os.path.join(here, x), opened)
        for e in entries:
            rel = rel_dir + e.name
            name = e.name.lower() if low else e.name
            if name not in names and name.lower() in names and agentignore.same_entry(here, name.lower(), name):
                name = name.lower()
            real_dir = e.is_dir(follow_symlinks=False)
            if name in names:
                found.append((rel, name))
                if real_dir:
                    _open_dir(os.path.join(root_s, rel), opened)
                if name == ".git" and real_dir:
                    for x in ("hooks", "info", "worktrees"):
                        _open_dir(os.path.join(root_s, rel, x), opened)
                    found += [(f"{rel}/{x}", f".git/{x}") for x in inner if os.path.lexists(os.path.join(root_s, rel, x))]
                    trees = os.path.join(root_s, rel, "worktrees")
                    if os.path.isdir(trees) and not os.path.islink(trees):
                        try:
                            metas = os.listdir(trees)
                        except OSError:
                            metas = []
                        for w in metas:
                            _open_dir(os.path.join(trees, w), opened)
                            found += [(f"{rel}/worktrees/{w}/{x}", "worktree") for x in ("commondir", "config.worktree")
                                      if os.path.lexists(os.path.join(trees, w, x))]
            elif real_dir and deep:
                todo.append((rel + "/", name not in SKIP_WALK))
                if heavy is not None and name in SKIP_WALK:
                    heavy.append(rel)
            elif deep and e.is_symlink() and e.is_dir():
                real = os.path.realpath(e.path)   # link verso una cartella pesante: lì dentro si controlla
                top = os.path.realpath(root_s) + os.sep
                if real.startswith(top) and set(real[len(top):].split(os.sep)[:-1 if real.endswith(os.sep + ".git") else None]) & SKIP_WALK \
                        and real not in linked:   # il «.git» di una cartella controllata è già visto; gli altri no
                    linked.add(real)
                    todo.append((rel + "/", True))
    return sorted(found, key=lambda f: (f[0].count("/"), f[0]))


def _in_heavy(root_p: Path, tops: list[str], opened: "dict[str, int] | None" = None) -> "Iterator[tuple[str, str, str]]":
    """(cartella pesante, percorso, voce) sotto il primo livello di node_modules, .venv… Solo elenchi, nessuno stat: 0,08 s ogni 90.000 file."""
    from .agentignore import case_insensitive_fs
    names = {r for r in PROTECTED if "/" not in r} | {".git"}
    low = case_insensitive_fs(root_p)
    for top in tops:
        first = os.path.join(str(root_p), top)
        todo = [first]
        while todo:
            here = todo.pop()
            try:
                entries = list(os.scandir(here))
            except OSError:
                _open_dir(here, opened)
                try:
                    entries = list(os.scandir(here))
                except OSError:
                    continue
            if here != first and any(e.name == "HEAD" for e in entries) and _looks_bare(here, {e.name for e in entries}):
                yield top, here, "bare"
            for e in entries:
                name = e.name.lower() if low else e.name
                if name in names:
                    if here != first:
                        yield top, e.path, name
                elif e.is_dir(follow_symlinks=False):
                    todo.append(e.path)


def _touched(path: str | Path, since: int) -> bool:
    """La voce, o qualcosa lì dentro, è cambiata da `since`: vale il ctime, che un comando non può falsificare."""
    todo, seen = [str(path)], 0
    while todo:
        here = todo.pop()
        try:
            st = os.lstat(here)
            if st.st_ctime_ns >= since:
                return True
            if statmod.S_ISDIR(st.st_mode):
                todo += [e.path for e in os.scandir(here)]
        except FileNotFoundError:
            continue
        except OSError:
            return True
        seen += 1
        if seen > MAX_GUARDED:
            return True
    return False


def _entry(path: str) -> tuple[tuple, tuple] | None:
    """(posizione, identità) di una voce, senza seguire link: (cartella che la contiene, nome) e (oggetto, tipo, meta)."""
    try:
        st = os.lstat(path)
        parent = os.lstat(os.path.dirname(path))
        link = os.readlink(path) if statmod.S_ISLNK(st.st_mode) else None
    except OSError:
        return None
    return (parent.st_dev, parent.st_ino, os.path.basename(path)), (st.st_dev, st.st_ino, statmod.S_IFMT(st.st_mode), link)


def protected_state(root: str | Path) -> dict[str, Any]:
    """Quali PROTECTED esistono prima del comando (per accorgersi di quelli creati)."""
    root_p = Path(root)
    st: dict[str, Any] = {r: os.path.lexists(root_p / r) for r in PROTECTED}
    st[".git"] = os.path.lexists(root_p / ".git")
    st[".git-link"] = os.readlink(root_p / ".git") if (root_p / ".git").is_symlink() else None
    heavy: list[str] = []
    places: dict[tuple, str | None] = {}   # annidati. Stesso nome nella stessa cartella → era già lì
    objects: set[tuple] = set()            #         stesso oggetto altrove → cartella spostata, non creata
    for rel, _kind in scan_protected(root_p, MAX_WALK, heavy=heavy):
        got = _entry(os.path.join(str(root_p), rel))
        if got:
            places[got[0]] = got[1][3]
            objects.add(got[1])
    st["places"], st["objects"] = places, objects
    locked: set[tuple] = set()   # cartelle che erano GIÀ senza permessi: la pulizia le rimette com'erano
    for cur, dnames, _f in os.walk(root_p):
        for d in dnames:
            try:
                s = os.lstat(os.path.join(cur, d))
            except OSError:
                continue
            if statmod.S_ISDIR(s.st_mode) and s.st_mode & 0o700 != 0o700:
                locked.add((s.st_dev, s.st_ino))
        dnames[:] = [d for d in dnames if d not in SKIP_WALK - {".git"} and d != "objects"]
    st["locked"] = locked
    st.update(_guard_state(root_p))
    st["heavy"] = [list(got[1][:2]) for _t, p, _k in _in_heavy(root_p, heavy) if (got := _entry(p))]
    st["since"] = time.time_ns() - 50_000_000   # l'orologio dei file resta indietro di qualche millisecondo
    return st


def _git_keys(cfg: Path) -> list[str] | None:
    r = subprocess.run(["git", "config", "--file", str(cfg), "-z", "--name-only", "--list"], capture_output=True)
    return None if r.returncode else [k for k in r.stdout.decode("utf-8", "surrogateescape").split("\0") if k]


def _drop(p: Path, keep: bool) -> None:
    if not keep:
        _remove(p)
    elif os.path.lexists(p):
        _set_aside(p)


def _sanitize_new_git(gitdir: Path, keep: bool = False, only: "Callable[[Path], bool]" = lambda _p: True) -> list[str]:
    """Repository creato dentro la gabbia (es. git init): via hook eseguibili e chiavi di config che lanciano comandi.
    `only`: in un repository di prima, solo ciò che il comando ha cambiato."""
    fixed: list[str] = []
    for name in ("hooks", "config", "info", "modules"):   # un link porterebbe la pulizia FUORI: si toglie il link
        if (gitdir / name).is_symlink() and only(gitdir / name):
            _drop(gitdir / name, keep)
            fixed.append(f".git/{name}")
    for name in ("commondir", "config.worktree"):   # spostano config e hook dove la pulizia non guarda
        if os.path.lexists(gitdir / name) and only(gitdir / name):
            _drop(gitdir / name, keep)
            fixed.append(f".git/{name}")
    hooks = gitdir / "hooks"
    if hooks.is_dir() and not hooks.is_symlink():
        fresh = only(hooks)   # una cartella preparata prima e poi rinominata «hooks» contiene file con la data vecchia
        for h in hooks.iterdir():
            if not h.name.endswith(".sample") and ".vabs-tolto" not in h.name and (fresh or only(h)):
                _drop(h, keep)
                fixed.append(f".git/hooks/{h.name}")
    cfg = gitdir / "config"
    if not only(cfg):
        return fixed
    if cfg.is_file():
        bad = [k for k in sorted(set(_git_keys(cfg) or ())) if not _GIT_SAFE_KEYS.fullmatch(k)]
        if bad and keep:
            shutil.copyfile(cfg, cfg.with_name("config.vabs-tolto"))
        for key in bad:
            subprocess.run(["git", "config", "--file", str(cfg), "--unset-all", key], capture_output=True)
            fixed.append(f".git/config:{key}")
        left = _git_keys(cfg)
        if left is None or any(not _GIT_SAFE_KEYS.fullmatch(k) for k in left):   # non ripulibile: si toglie tutta
            _drop(cfg, keep)
            fixed.append(".git/config")
    elif os.path.lexists(cfg):
        _drop(cfg, keep)
        fixed.append(".git/config")
    return fixed


def _remove(p: Path) -> None:
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p, ignore_errors=True)
    else:
        try:
            p.unlink()
        except OSError:
            pass


def _set_aside(p: Path) -> str:
    """Nelle sottocartelle niente si cancella: può essere un file del progetto (git clone, cp -a). Si rinomina, così
    nessun programma lo usa. I link si tolgono e basta."""
    if p.is_symlink():
        p.unlink()
        return ""
    new, n = p.with_name(p.name + ".vabs-tolto"), 1
    while os.path.lexists(new):
        new, n = p.with_name(f"{p.name}.vabs-tolto-{n}"), n + 1
    os.rename(p, new)
    return new.name


def _sanitize_bare(repo: Path) -> list[str]:
    """Repository «nudo» nuovo. Non si cancella né si riscrive niente (potrebbe non essere un repository): si mettono da
    parte la config con chiavi che eseguono, gli hook e il commondir."""
    done: list[str] = []
    cfg, hooks = repo / "config", repo / "hooks"
    keys = _git_keys(cfg) if cfg.is_file() and not cfg.is_symlink() else ()
    bad = [p for p in (cfg,) if p.is_symlink() or keys is None or any(not _GIT_SAFE_KEYS.fullmatch(k) for k in keys)]
    if hooks.is_symlink() or (hooks.is_dir() and any(not h.name.endswith(".sample") for h in hooks.iterdir())):
        bad.append(hooks)
    bad += [repo / n for n in ("commondir", "config.worktree") if os.path.lexists(repo / n)]
    for p in bad:
        if os.path.lexists(p):
            aside = _set_aside(p)
            done.append(f"{p.name} (rinominato {aside})" if aside else p.name)
    return done


def _worktree_pointer(dotgit: Path, root_p: Path, repos: set[str]) -> bool:
    """«.git» file di un `git worktree add` regolare: punta a <repo>/.git/worktrees/<nome> dentro la cartella di lavoro,
    che usa config e hook (protetti) del repository principale."""
    try:
        data = _read(dotgit) or b""
        if not data.startswith(b"gitdir: "):
            return False
        meta = (dotgit.parent / os.fsdecode(data[8:])).resolve()
        top = root_p.resolve()
        return (meta.parent.name == "worktrees" and meta.parent.parent.name == ".git" and top in meta.parents
                and meta.parent.parent.relative_to(top).as_posix() in repos   # solo un repository controllato
                and _read(meta / "commondir") == b"../.." and not os.path.lexists(meta / "config.worktree"))
    except (OSError, ValueError):
        return False


def enforce_protected(root: str | Path, before: dict[str, bool], keep: bool = False) -> list[str]:
    """Dopo il comando: toglie i PROTECTED creati dentro la gabbia (gli esistenti erano in sola lettura)."""
    root_p = Path(root)
    opened: dict[str, int] = {}
    try:
        _open_dir(str(root_p), opened)
        heavy: list[str] = []
        found = scan_protected(root_p, None, opened, heavy)   # senza limite: dopo il comando va controllato tutto
        undone = _enforce_root(root_p, before, keep)
        undone += _enforce_nested(root_p, before, found, keep)
        before["aside"] = _enforce_heavy(root_p, before, heavy, opened)
        undone += _enforce_rules(root_p, before)
        if "seen" in before:
            from .rules import hold_changes
            before["held"] = hold_changes(root_p, before["seen"])
        return undone + [x for x in _enforce_links(root_p, before) if x not in undone]
    finally:
        for path, mode in reversed(list(opened.items())):
            try:   # quelle bloccate dal comando restano apribili, sennò il comando dopo non le controlla
                s = os.lstat(path)
                if (s.st_dev, s.st_ino) in before.get("locked", ()):
                    os.chmod(path, mode)
            except OSError:
                pass


def _enforce_heavy(root_p: Path, before: dict, tops: list[str], opened: dict[str, int]) -> list[str]:
    """node_modules, .venv… a ogni profondità. In sola lettura no (`npm ci` e `rm -rf node_modules` si fermerebbero): ciò che
    il comando ha creato o cambiato si mette da parte. Un repository resta, senza hook né chiavi che eseguono."""
    since = before.get("since")
    if since is None:
        return []
    known = {tuple(x[:2]) for x in [*before.get("heavy", ()), *before.get("objects", ())]}
    done: dict[str, list[str]] = {}
    for top, path, kind in list(_in_heavy(root_p, tops, opened)):
        got, p, moved = _entry(path), Path(path), []
        if got is None:
            continue
        old = got[1][:2] in known
        try:
            if kind == ".git" and p.is_dir() and not p.is_symlink():
                moved = _sanitize_new_git(p, True, (lambda x: _touched(x, since)) if old else lambda _x: True)
            elif kind == "bare":
                if not old or any(_touched(p / x, since) for x in _BARE_ITEMS):
                    moved = _sanitize_bare(p)
            elif not old or _touched(p, since):
                _set_aside(p)
                moved = [p.name]
        except OSError:
            moved = [f"NON RIMOSSO {p.name}"]
        if moved:
            done.setdefault(top, []).append(f"{p.relative_to(root_p).as_posix()}{'' if moved[0].endswith(p.name) else ' → ' + ', '.join(moved)}")
    return [", ".join(x[:3]) + (f" e altri {len(x) - 3} in {top}" if len(x) > 3 else "") for top, x in done.items()]


def _enforce_root(root_p: Path, before: dict, keep: bool = False) -> list[str]:
    undone: list[str] = []
    git = root_p / ".git"
    link = before.get(".git-link")
    if link is not None:   # .git era un link: se il comando l'ha sostituito, torna com'era
        if not git.is_symlink() or os.readlink(git) != link:
            _drop(git, keep)
            os.symlink(link, git)
            undone.append(".git")
    elif not before.get(".git") and os.path.lexists(git) and (git.is_symlink() or not git.is_dir()):
        _drop(git, keep)   # «.git» file o link creato dal comando: porta git dove nessuno controlla
        undone.append(".git")
    new_repo = not before.get(".git") and git.is_dir()
    if new_repo:
        undone += _sanitize_new_git(git, keep)
    for r in PROTECTED:
        if before.get(r) or not os.path.lexists(root_p / r):
            continue
        if new_repo and r.startswith(".git/"):
            continue   # git init legittimo: già ripulito sopra
        if r.startswith(".git/") and git.is_symlink():
            continue   # mai cancellare attraverso un link
        _drop(root_p / r, keep)
        undone.append(r)
    return [r if not os.path.lexists(root_p / r) or r == ".git" else f"NON RIMOSSO {r}" for r in undone]


def _bin(name: str) -> str | None:
    return shutil.which(name) or next((p for p in (f"/usr/sbin/{name}", f"/sbin/{name}") if os.access(p, os.X_OK)), None)


_SCOPE: list[bool] = []


def limits_available() -> bool:
    """cgroup per la gabbia: systemd-run --user --scope funziona? (provato una volta per processo)"""
    if os.getenv("VABS_SANDBOX_LIMITS", "").lower() in ("off", "0", "no"):
        return False
    if not _SCOPE:
        exe = shutil.which("systemd-run")
        ok = False
        if exe:
            try:
                ok = subprocess.run([exe, "--user", "--scope", "--quiet", "true"], capture_output=True,
                                    timeout=10).returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                ok = False
        _SCOPE.append(ok)
    return _SCOPE[0]


def _scope_prefix() -> list[str]:
    if not limits_available():
        return []
    return [shutil.which("systemd-run") or "systemd-run", "--user", "--scope", "--quiet", "--collect",
            "-p", f"MemoryMax={MEM_MAX}", "-p", "MemorySwapMax=0", "-p", f"TasksMax={TASKS_MAX}",
            "-p", f"CPUWeight={CPU_WEIGHT}", "--"]


def _resolv_conf() -> Path:
    """resolv.conf della gabbia con rete: un solo server DNS (l'indirizzo che pasta inoltra al DNS del PC)."""
    from .config import data_dir
    keep = []
    try:
        keep = [ln for ln in Path("/etc/resolv.conf").read_text().splitlines() if ln.split()[:1] in (["options"],)]
    except OSError:
        pass
    text = "\n".join([f"nameserver {DNS_FWD}", *keep]) + "\n"
    p = data_dir() / "sandbox" / "resolv.conf"
    try:
        if p.read_text() == text:
            return p
    except OSError:
        pass
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"resolv.{os.getpid()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, p)
    return p


def net_jail_available() -> bool:
    """Rete concessa ma ristretta a internet pubblica (pasta + ip)."""
    return pasta_available() and _bin("ip") is not None


def _helper_files(home: Path, key: tuple) -> tuple[str, ...]:
    """File indicati da `credential.helper store --file X` e `cache --socket X` nella configurazione globale di git
    (letta, mai modificata). key = impronte dei file di configurazione: si rilegge solo se cambiano."""
    hit = _HELPER_CACHE.get(key)
    if hit is not None:
        return hit
    out: list[str] = []
    git = _bin("git")
    if git:
        try:
            r = subprocess.run([git, "config", "--global", "--get-regexp", r"^credential\..*helper$"],
                               capture_output=True, text=True, timeout=3, env={**os.environ, "HOME": str(home)})
            lines = r.stdout.splitlines()
        except (OSError, subprocess.SubprocessError):
            lines = []
        for line in lines:
            try:
                toks = shlex.split(line.partition(" ")[2])
            except ValueError:
                continue
            for i, t in enumerate(toks):
                val = None
                if t.startswith(("--file=", "--socket=")):
                    val = t.split("=", 1)[1]
                elif t in ("--file", "--socket") and i + 1 < len(toks):
                    val = toks[i + 1]
                if val:
                    out.append(str(home / val[2:]) if val.startswith("~/") else val)
    _HELPER_CACHE.clear()
    _HELPER_CACHE[key] = tuple(out)
    return _HELPER_CACHE[key]


_HELPER_CACHE: dict[tuple, tuple[str, ...]] = {}


def git_credential_paths(home: Path) -> list[Path]:
    """file di credenziali di git ESISTENTI (anche symlink rotti): ~/.git-credentials*, ~/.config/git/credentials*,
    $XDG_CONFIG_HOME/git/credentials*, store --file e cache --socket della configurazione globale."""
    found: list[Path] = []
    for pat in GIT_CREDENTIAL_GLOBS:
        found += sorted(home.glob(pat))
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg and os.path.isabs(xdg):
        found += sorted(Path(xdg).glob("git/credentials*"))
    cfgs = [home / ".gitconfig", Path(xdg) / "git/config" if xdg and os.path.isabs(xdg) else home / ".config/git/config"]
    key = (str(home),) + tuple((str(c), c.stat().st_mtime_ns if c.exists() else 0) for c in cfgs)
    found += [Path(x) for x in _helper_files(home, key)]
    seen: set[str] = set()
    out: list[Path] = []
    for p in found:
        if os.path.lexists(p) and str(p) not in seen:
            seen.add(str(p))
            out.append(p)
    return out


def home_tools(home: Path) -> list[str]:
    """strumenti della home da rimontare in sola lettura. Solo percorsi VERI dentro la home: un elemento che è
    (o passa per) un symlink non entra, così un link non porta nella gabbia cartelle non elencate."""
    extra = [x.strip().strip("/") for x in os.getenv("VABS_SANDBOX_HOME_ALLOW", "").split(":") if x.strip()]
    out: list[str] = []
    creds = git_credential_paths(home)
    for rel in (*HOME_TOOLS, *extra):
        if not rel or ".." in Path(rel).parts or Path(rel).is_absolute():
            continue
        p = home / rel
        if not os.path.lexists(p) or os.path.realpath(p) != str(p):
            continue
        if any(p == home / s or (home / s) in p.parents or p in (home / s).parents for s in HOME_SECRETS):
            continue   # mai un segreto noto (né ciò che lo contiene), nemmeno se elencato a mano
        if any(p == c or p in c.parents or c in p.parents for c in creds):
            continue   # né le credenziali di git (con i suffissi) né la cartella che le contiene
        out.append(str(p))
    return out


def home_private(root: Path, home: Path | None = None) -> bool:
    """la home si può rendere privata solo se il progetto non è la home né la contiene (con --dir ~ la home È
    il progetto: restano le coperture di HOME_SECRETS, limite dichiarato)."""
    home = Path(os.path.realpath(home or Path.home()))
    return home.is_dir() and root != home and root not in home.parents


def _via_env(cmd: list[str]) -> list[str]:
    """il profilo AppArmor di pasta (Debian/Ubuntu) lascia eseguire solo /usr/bin/** e /bin/**. Un Python fuori
    da lì (pyenv, uv, conda, venv in /tmp) dava «Failed to start command or shell: Permission denied» a ogni comando con
    rete: /usr/bin/env è permesso e lancia l'interprete vero. AppArmor guarda il percorso VERO, e da Ubuntu 25.10
    env è un link a /usr/lib/cargo/bin/coreutils/env (negato): in quel caso si passa da sh, che resta in /usr/bin."""
    for exe, args in (("/usr/bin/env", []), ("/bin/sh", ["-c", 'exec "$@"', "sh"])):
        real = os.path.realpath(exe)
        if real.startswith(("/usr/bin/", "/bin/")) and os.path.isfile(real) and os.access(real, os.X_OK):
            return [exe, *args, *cmd]
    return cmd


def _in_old_modules(path: Path, objects: set) -> bool:
    for a in Path(os.path.realpath(path)).parents:
        if a.name == "modules" and a.parent.name == ".git":
            got = _entry(str(a))
            return bool(got) and got[1] in objects
    return False


def _enforce_nested(root_p: Path, before: dict, found: list[tuple[str, str]], keep: bool = False) -> list[str]:
    """come sopra, per le sottocartelle e i worktree. Le voci della radice sono già state trattate."""
    places, objects = before.get("places", {}), before.get("objects", set())
    undone: list[str] = []
    skip_git: list[str] = []   # .git nuovi (già ripuliti), link o tolti: dentro non si cancella niente
    repos = {rel for rel, kind in found if kind == ".git"}

    def known(rel: str) -> bool:
        got = _entry(str(root_p / rel))
        return bool(got) and (got[1] in objects or (got[0] in places and places[got[0]] == got[1][3]))
    new_bare = {rel for rel, kind in found if kind == "bare" and not known(rel)}   # li tratta _sanitize_bare
    for rel, kind in found:
        if kind == "bare-item" and (os.path.dirname(rel) or ".") in new_bare:
            continue
        if kind in ("bare", "bare-item", "worktree"):
            parent = rel
        else:
            parent = rel[:-len(kind)].rstrip("/")
        if not parent or any(rel.startswith(g + "/") for g in skip_git):
            continue
        path = root_p / rel
        got = _entry(str(path))
        if got is None:
            continue
        where, what = got
        kept = (where in places and places[where] == what[3]) or what in objects
        if kind in ("bare", "bare-item") and _in_old_modules(path, objects):
            continue   # submodule di prima, raggiunto da un link nuovo: era in sola lettura, non si tocca
        if kind == ".git" and path.is_symlink():
            skip_git.append(rel)
        if kept:
            continue
        old_link = places.get(where)
        try:
            if kind == "bare":
                undone += [x if rel == "." else f"{rel}/{x}" for x in _sanitize_bare(path)]
                continue
            if kind == ".git" and path.is_dir() and not path.is_symlink():
                skip_git.append(rel)   # git init/clone in una sottocartella: resta, senza hook né chiavi che eseguono
                undone += [f"{parent}/{x}" for x in _sanitize_new_git(path, keep)]
                continue
            if kind == ".git" and _worktree_pointer(path, root_p, repos):
                continue
            if kind == "worktree" and path.name == "commondir" and _read(path) == b"../..":
                continue
            if kind.startswith(".git") or kind == "worktree":
                _drop(path, keep)
                note = rel
            else:
                aside = _set_aside(path)
                note = f"{rel} (rinominato {aside})" if aside else rel
            if old_link is not None:   # era un link e il comando l'ha cambiato: torna com'era
                os.symlink(old_link, path)
            undone.append(note if not os.path.lexists(path) or old_link is not None else f"NON RIMOSSO {rel}")
        except OSError:
            undone.append(f"NON RIMOSSO {rel}")
    return undone


def keeps_rules(mode: str, level: str, command: str) -> bool:
    """In normal un comando passato senza Sì/No non può riscrivere le regole (nemmeno da uno script). git sì: checkout e
    merge le aggiornano (non status/diff/log); auto resta libera."""
    from .safety import git_changes_tree
    return mode == "normal" and level == "auto" and not git_changes_tree(command)


def watches_rules(mode: str, risk: "Any") -> bool:
    """dopo il comando le regole si confrontano con quelle di prima, salvo che il Sì/No fosse già per loro. Anche dove
    sono in sola lettura: un secondo nome (hard link) lasciato da un `git` di prima le riscriverebbe. Auto resta libera."""
    return mode != "auto" and not any(r.startswith("modifica le regole del progetto") for r in risk.reasons)


def _rule_names(root_p: Path) -> list[Path]:
    """CLAUDE.md / CLAUDE.local.md a ogni profondità (link compresi; non nelle cartelle pesanti)."""
    from .rules import _RULE_NAMES
    found: list[Path] = []
    for cur, dnames, fnames in os.walk(root_p):
        dnames[:] = [d for d in dnames if d not in SKIP_WALK]
        found += [Path(cur, n) for n in [*fnames, *dnames] if n.lower() in _RULE_NAMES]
    return found


def note_rules(before: dict, root: str | Path) -> None:
    """per i comandi che non possono toccare le regole si segna quali esistono e quali @import mancano: ciò che
    il comando crea lì viene messo da parte (in sola lettura si può montare solo ciò che esiste già)."""
    from .rules import rule_files
    root_p = Path(root).resolve()
    watched = [p for p in rule_files(root_p) if root_p in p.parents]   # ora: dopo, un file nuovo potrebbe importare altro
    got = [_entry(str(p)) for p in [*_rule_names(root_p), *watched]]
    before["rules"] = {"watched": [str(p) for p in watched], "there": [list(g[1]) for g in got if g]}


def _enforce_rules(root: Path, before: dict) -> list[str]:
    if "rules" not in before:
        return []
    root_p = root.resolve()
    there = {tuple(x) for x in before["rules"]["there"]}   # l'oggetto, non il percorso: «mv sub old» non inganna
    done: list[str] = []
    for p in dict.fromkeys([*_rule_names(root_p), *map(Path, before["rules"]["watched"])]):
        got = _entry(str(p))
        if got is None or got[1] in there or p.resolve().is_dir():
            continue
        rel = p.relative_to(root_p).as_posix()
        try:
            aside = _set_aside(p)
            done.append(f"{rel} (rinominato {aside})" if aside else rel)
        except OSError:
            done.append(f"NON RIMOSSO {rel}")
    return done


def _rules_inside(root_p: Path) -> list[Path]:
    from .rules import rule_files
    found = [p for p in rule_files(root_p) if root_p in p.parents and p.is_file()]
    names = [p.resolve() if p.is_symlink() else p for p in _rule_names(root_p) if p.is_file()]   # di un link, la destinazione
    return list(dict.fromkeys([*found, *(p for p in names if root_p in p.parents)]))


def half_delete(command: str, root: str | Path, guard: "AgentIgnore | None" = None, keep_rules: bool = False) -> str:
    """il comando cancella una cartella in cui c'è qualcosa che nella gabbia non si può togliere: si fermerebbe a metà, con il
    resto già perso. Il motivo per NON lanciarlo, o ""."""
    from .safety import deletions
    root_p = Path(root).resolve()
    try:
        gone = deletions(command, root_p)
    except (OSError, ValueError):   # nome impossibile (troppo lungo, byte nullo): decide il comando, la gabbia protegge come sempre
        gone = []
    if not gone:
        return ""
    try:
        locked = {str(root_p / rel): rel for rel, kind in scan_protected(root_p, MAX_WALK) if kind != "bare"}
        covered = [x for part in masks(root_p, guard) for x in part]
    except SandboxIncomplete:
        return ""   # il comando non parte comunque
    for p in [*(map(str, _rules_inside(root_p)) if keep_rules else ()), *_link_targets(root_p)]:
        locked.setdefault(p, os.path.relpath(p, root_p))
    for p in covered:
        locked[p] = "un file escluso da .agentignore"   # il nome non si dice
    for target, repos_only in gone:
        t = os.path.normpath(target)
        t = os.path.join(os.path.realpath(os.path.dirname(t)), os.path.basename(t))
        if os.path.islink(t) or not os.path.isdir(t) or not _under(t, str(root_p)):
            continue   # di un link si toglie il link
        inside = [name for p, name in locked.items() if _under(p, t) and (not repos_only or (name.endswith("/.git") and name != ".git"))]
        if inside:
            short = sorted(set(inside), key=lambda n: (n.count("/"), n))
            return (f"NON eseguito: in {os.path.relpath(t, root_p)} c'è {', '.join(short[:3])}, che nella gabbia non si può cancellare; il comando avrebbe "
                    "tolto il resto e si sarebbe fermato a metà. Non è stato toccato niente. Se va tolta davvero lo fa l'utente, dal suo "
                    f"terminale: rm -rf {shlex.quote(t)}")
    return ""


def _link_targets(root_p: Path) -> list[str]:
    top = os.path.realpath(root_p)   # mai la cartella di lavoro intera o una che la contiene
    return sorted(t for t in _guarded(root_p)[1] if os.path.exists(t) and not _under(top, t))


def wrap(argv: list[str], root: str | Path, guard: "AgentIgnore | None" = None, net: bool = False,
         git_rw: bool = False, keep_rules: bool = False) -> list[str]:
    """argv da eseguire dentro la sandbox. Chiamare solo se available. net=True: solo internet pubblica (pasta).
    git_rw=False: .git in sola lettura — lo cambiano solo i comandi `git` (rm -rf .git, script che toccano
    gli oggetti… falliscono: la cronologia non è coperta da «annulla»)."""
    root_p = Path(root).resolve()
    net = net or _net_all()
    if sys.platform == "darwin":
        from . import sandbox_os
        ro = [*(_rules_inside(root_p) if keep_rules else ()), *_link_targets(root_p)]
        return sandbox_os.mac_wrap(argv, root_p, guard, net, git_rw, ro)
    exe = shutil.which("bwrap") or "bwrap"
    a = [exe, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--die-with-parent", "--new-session",
         "--unshare-ipc", "--unshare-pid", "--unshare-uts", "--hostname", "vabs-sandbox", "--cap-drop", "ALL"]
    jail = [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(_INSTALL_DIR)!r}); "
            "from vabs.sandbox import _jail; _jail(sys.argv[1:])"]
    prefix: list[str] = []
    dying: list[str] = []
    if not net:
        a.append("--unshare-net")          # namespace di rete vuoto: niente localhost dell'host né socket astratti (X11)
        prefix = jail + ["--"]
    elif pasta_available():
        # pasta non muore col lanciatore (provato: ucciso `python -m vabs.sandbox`, il comando con rete restava
        # vivo, senza timeout). Il passaggio _die_with_parent mette PDEATHSIG prima di systemd-run/pasta (exec sul posto).
        dying = [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(_INSTALL_DIR)!r}); "
                 "from vabs.sandbox import _die_with_parent; _die_with_parent(sys.argv[1:])"]
        prefix = [shutil.which("pasta") or "pasta", "--config-net", "--quiet", "-t", "none", "-u", "none", "-T", "none",
                  "-U", "none", "--no-map-gw", "--dns-forward", DNS_FWD, "--"] + _via_env(jail) + ["--net", "--"]
    else:
        # rete chiesta ma niente pasta. Prima: rete DELL'HOST (localhost, LAN, tailnet, socket astratti) senza
        # dirlo. Ora il comando NON parte (126) con un messaggio chiaro; safety.py manda già fuori, dopo il Sì, i comandi
        # di rete quando pasta manca: qui arriva solo VABS_SANDBOX_NET=on o un chiamante diretto.
        prefix = jail + ["--refuse-net", "--"]
    # canali verso processi FUORI dalla gabbia: /run (D-Bus, systemd utente, docker, tailscale…), /tmp dell'host
    a += ["--tmpfs", "/run", "--tmpfs", "/tmp", "--tmpfs", "/var/tmp", "--tmpfs", "/dev/shm"]   # nosec B108 - /tmp DENTRO la gabbia (tmpfs)
    if net and pasta_available():
        a += ["--ro-bind", str(_resolv_conf()), os.path.realpath("/etc/resolv.conf")]
    home = Path(os.path.realpath(Path.home()))
    private = home_private(root_p, home)
    tools_ro: list[str] = []
    if private:   # home vuota e privata; poi solo strumenti (ro) e progetto
        a += ["--tmpfs", str(home)]
        tools_ro = home_tools(home)
        for t in tools_ro:
            a += ["--ro-bind", t, t]
    else:
        cache = home / ".cache"
        if cache.is_dir():
            a += ["--tmpfs", str(cache)]
    a += ["--bind", str(root_p), str(root_p)]
    files, dirs = masks(root_p, guard)
    if private:   # le coperture servono solo dove qualcosa è ancora visibile (progetto, strumenti, fuori dalla home)
        def seen(x: str) -> bool:
            px = Path(x)
            return (home not in px.parents and px != home) or px == root_p or root_p in px.parents or \
                any(Path(t) == px or Path(t) in px.parents for t in tools_ro)
        files, dirs = [f for f in files if seen(f)], [d for d in dirs if seen(d)]
    git = root_p / ".git"
    if git.is_dir() and not git.is_symlink() and os.path.realpath(git) not in dirs:
        # .git diventa un punto di mount: non si può rinominare e sostituire; scrivibile solo per i comandi git
        a += ["--bind" if git_rw else "--ro-bind", str(git), str(git)]
    elif git.is_file() and not git.is_symlink():   # «gitdir: …» (worktree, submodule) non si riscrive
        a += ["--ro-bind", str(git), str(git)]
    hidden = [Path(x) for x in dirs]
    nested: list[str] = []   # in ordine di profondità (padre prima)
    for rel, kind in scan_protected(root_p, MAX_WALK):
        if kind != "bare":   # la cartella (o tutto il progetto) resta scrivibile: solo le sue voci «bare-item»
            nested.append(rel)
    for r in dict.fromkeys([*PROTECTED, *nested]):   # usati fuori dalla gabbia: sola lettura (essendo mount, non si spostano)
        p = root_p / r
        if r == ".git":
            continue   # la radice è già montata sopra
        if not os.path.lexists(p) or p.is_symlink():
            continue
        real = Path(os.path.realpath(p))
        if str(real) in files or any(real == h or h in real.parents for h in hidden):
            continue   # già nascosto da .agentignore: un mount sopra lo renderebbe di nuovo leggibile
        rw = git_rw and p.name == ".git" and p.is_dir()   # anche annidato: scrivibile solo per i comandi git
        a += ["--bind" if rw else "--ro-bind", str(p), str(p)]
    for t in _link_targets(root_p):   # link protetti preesistenti: ciò a cui portano è in sola lettura come loro
        if t in files or any(Path(t) == h or h in Path(t).parents for h in hidden):
            continue
        a += ["--ro-bind", t, t]
    for p in _rules_inside(root_p) if keep_rules else ():
        if str(p) not in files and not any(h == p or h in p.parents for h in hidden):
            a += ["--ro-bind", str(p), str(p)]
    # le coperture per ULTIME: un --ro-bind su una cartella che le contiene (.claude, destinazione di un link) prende la
    # sorgente dal sistema vero e scoprirebbe i file esclusi
    for d in dirs:
        a += ["--tmpfs", d]
    for f in files:
        a += ["--ro-bind", "/dev/null", f]
    for v in DESKTOP_ENV:   # _jail passa a bwrap solo jail_env; queste restano come seconda barriera
        a += ["--unsetenv", v]
    a += ["--setenv", "TMPDIR", "/tmp", "--setenv", "VABS_SANDBOX_ACTIVE", "1", "--"]   # cartella corrente: del chiamante   # nosec B108 - /tmp DENTRO la gabbia
    return dying + _scope_prefix() + prefix + a + list(argv)


def seccomp_program() -> bytes:
    """Filtro BPF (seccomp) per x86_64: nega le syscall di SECCOMP_* e clone con flag di namespace; altro permesso.
    Architetture diverse (int 0x80 a 32 bit, x32) → EPERM: niente scorciatoie intorno al filtro."""
    import struct
    ld, jeq, jge, jset, ret = 0x20, 0x15, 0x35, 0x45, 0x06
    allow, err = 0x7FFF0000, 0x00050000
    ins: list[tuple[int, int, int, int]] = [(ld, 0, 0, 4), (jeq, 1, 0, 0xC000003E), (ret, 0, 0, err | 1),
                                             (ld, 0, 0, 0), (jge, 0, 1, 0x40000000), (ret, 0, 0, err | 1)]
    for nr in SECCOMP_EPERM.values():
        ins += [(jeq, 0, 1, nr), (ret, 0, 0, err | 1)]
    for nr in SECCOMP_ENOSYS.values():
        ins += [(jeq, 0, 1, nr), (ret, 0, 0, err | 38)]
    ins += [(jeq, 0, 3, 56), (ld, 0, 0, 16), (jset, 0, 1, CLONE_NS), (ret, 0, 0, err | 1), (ret, 0, 0, allow)]
    return b"".join(struct.pack("<HBBI", *i) for i in ins)


def _net_jail() -> None:
    """Dentro il namespace di pasta (con i permessi di quel namespace): reti private e sottoreti del PC → blackhole.
    Il gateway resta usabile (onlink) ma non come destinazione. Errore = eccezione (il chiamante non esegue nulla)."""
    import json
    ip = _bin("ip")
    if ip is None:
        raise RuntimeError("manca il comando ip (iproute2)")

    def run_ip(*a: str) -> str:
        return subprocess.run([ip, *a], check=True, capture_output=True, text=True, timeout=10).stdout
    for fam, ranges in (("-4", PRIVATE4), ("-6", PRIVATE6)):
        routes = json.loads(run_ip("-j", fam, "route", "show") or "[]")
        for r in routes:
            if r.get("dst") == "default" and r.get("gateway"):
                run_ip(fam, "route", "replace", "default", "via", r["gateway"], "dev", r["dev"], "onlink")
        # TUTTE le rotte specifiche, non solo «proto kernel»: quelle DHCP/RA (router /32, 169.254.169.254 dei
        # cloud, prefissi IPv6) sono più precise dei blocchi e restavano aperte. Prima si tolgono tutte, poi un blocco per
        # destinazione: la stessa rete due volte (metriche diverse) dava «File exists» e il comando era rifiutato.
        # anche fe80:: (link-local): pasta porta la connessione sulla rete vera del PC. Il router resta usabile, è «onlink».
        local = [r for r in routes if r.get("dst") != "default" and r.get("type", "unicast") == "unicast"]
        for r in local:
            run_ip(fam, "route", "del", str(r["dst"]), *(("dev", r["dev"]) if r.get("dev") else ()))   # senza dev: più uscite
        for dst in dict.fromkeys(str(r["dst"]) for r in local):
            run_ip(fam, "route", "add", "blackhole", dst)
        have = {str(r.get("dst")) for r in json.loads(run_ip("-j", fam, "route", "show") or "[]")}
        for c in ranges:
            if c not in have:
                run_ip(fam, "route", "add", "blackhole", c)
        # in IPv6 un socket legato all'interfaccia (SO_BINDTODEVICE, fe80::x%eth0) salta le rotte blackhole, che stanno su
        # «lo», e finisce sulla rotta del router. Le regole si leggono prima delle rotte e valgono sempre.
        if fam == "-6" and any(r.get("dst") == "default" for r in routes):
            for dst in dict.fromkeys([*ranges, *(str(r["dst"]) for r in local)]):
                run_ip(fam, "rule", "add", "pref", "10", "to", dst, "blackhole")


def _children(pid: int) -> list[int]:
    """Figli diretti di pid (da /proc/*/stat; Linux)."""
    out: list[int] = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            stat = Path(f"/proc/{d}/stat").read_text()
        except OSError:
            continue
        fields = stat[stat.rfind(")") + 2:].split()
        if len(fields) > 1 and fields[1] == str(pid):
            out.append(int(d))
    return out


def _die_with_parent(argv: list[str]) -> None:
    """guardiano dei comandi con rete. pasta entra in un namespace utente e il kernel gli azzera PDEATHSIG
    (provato): se il lanciatore moriva (timeout di Claude Code), pasta e la gabbia restavano vivi senza timeout.
    Qui un processo piccolo con PDEATHSIG=SIGTERM lancia la catena (stesso gruppo: un killpg di tools.py prende
    tutto) e, se il lanciatore muore o arriva un segnale, uccide pasta e i suoi figli (bwrap esterno).
    Se non si riesce a impostarlo, il comando NON parte (126)."""
    import ctypes
    import signal
    ppid = os.getppid()
    try:
        if not argv:
            raise RuntimeError("niente da eseguire")
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(1, int(signal.SIGTERM), 0, 0, 0) != 0:   # 1 = PR_SET_PDEATHSIG
            raise OSError(ctypes.get_errno(), "prctl(PR_SET_PDEATHSIG)")
        if os.getppid() != ppid:
            raise RuntimeError("il lanciatore è già terminato")
    except Exception as e:  # noqa: BLE001
        print(f"V.A.B.S: isolamento non completo ({e}): comando NON eseguito", file=sys.stderr)
        os._exit(126)
    child: list[subprocess.Popen] = []

    def stop(signum: int, _frame: object) -> None:
        for c in child:   # prima i figli di pasta (bwrap esterno: anche lui non muore con pasta, provato), poi pasta
            for k in [*_children(c.pid), c.pid]:
                try:
                    os.kill(k, signal.SIGKILL)
                except OSError:
                    pass
        os._exit(128 + signum)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, stop)
    try:
        child.append(subprocess.Popen(argv))
    except OSError as e:
        print(f"V.A.B.S: comando NON eseguito ({e})", file=sys.stderr)
        os._exit(126)
    rc = child[0].wait()
    os._exit(rc if rc >= 0 else 128 - rc)


def _jail(args: list[str]) -> None:
    """Fase tra pasta e bwrap: rete ristretta (--net), niente core dump, seccomp; poi exec di bwrap. Se qualcosa
    non va il comando NON parte (126)."""
    import resource
    refuse = args[:1] == ["--refuse-net"]
    net = args[:1] == ["--net"]
    rest = args[1:] if (net or refuse) else args
    bw = rest[1:] if rest[:1] == ["--"] else rest
    seccomp: list[str] = []
    try:
        if refuse:
            raise RuntimeError("rete chiesta ma la rete isolata non è disponibile (manca pasta: installa passt); "
                               "la rete dell'host non si usa")
        if not bw:
            raise RuntimeError("niente da eseguire")
        if net:
            _net_jail()
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if seccomp_supported():   # altrove il filtro x86_64 negherebbe tutto (status lo dichiara)
            fd = os.memfd_create("vabs-seccomp", 0)
            os.write(fd, seccomp_program())
            os.lseek(fd, 0, os.SEEK_SET)
            os.set_inheritable(fd, True)
            seccomp = ["--seccomp", str(fd)]
    except Exception as e:  # noqa: BLE001
        print(f"V.A.B.S: isolamento non completo ({e}): comando NON eseguito", file=sys.stderr)
        os._exit(126)
    # bwrap (e quindi il comando) riceve SOLO l'allowlist, filtrata qui con l'ambiente VERO del momento
    os.execve(bw[0], [bw[0], *seccomp, *bw[1:]], jail_env(os.environ))


def run(command: str, root: str | Path, guard: "AgentIgnore | None" = None, net: bool = False, timeout: float | None = None,
        shell: str = "bash", git_rw: bool = False, keep_rules: bool = False, seen: str = "", watch_rules: bool = False) -> tuple[int, str]:
    """Esegue (sincrono) il comando isolato e applica enforce_protected. (codice d'uscita, avviso o ''). `seen`: foglio di undo.ticket."""
    from . import undo
    look = undo.look(root) if seen else None
    old = _recovered(recover(root))
    handle = None
    try:
        before = protected_state(root)
        if keep_rules:
            note_rules(before, root)
        if watch_rules:
            from . import rules
            before["seen"] = rules.seen(root)
        handle = arm(root, before)   # prima di wrap: la cartella dati deve esistere per essere coperta
        argv = wrap([shell, "-c", command], root, guard, net, git_rw, keep_rules)
    except SandboxIncomplete as e:
        disarm(handle)
        print(f"ERRORE: {e}", file=sys.stderr)
        return 126, old
    undone: list[str] = []
    rc = 130
    try:   # anche se il comando viene fermato, la pulizia gira (dopo, il creato risulterebbe «di prima»)
        rc = _run_box(argv, timeout, root)
    except subprocess.TimeoutExpired:
        rc = 124
    except _Stopped:
        pass
    finally:
        undone = enforce_protected(root, before)
        disarm(handle)
    if seen and rc not in (124, 126, 130) and not undone and not old and not before.get("held") and not before.get("aside"):   # fermato, ripulito o con regole in attesa: il foglio resta bianco
        undo.stamp(seen, root, look)
    return rc, "\n".join(x for x in (old, _notice([*undone, *before.get("aside", ())]), _rules_notice(root, before.get("held", []))) if x)


# senza namespace dei PID (Mac) ciò che il comando lascia in sottofondo sopravvive: si chiude il suo gruppo,
# PRIMA della pulizia; chi si è staccato con setsid lo trova sandbox_os.mac_sweep.
KILL_GROUP = sys.platform == "darwin"


def _run_box(argv: list[str], timeout: float | None, root: str | Path = ".") -> int:
    if not KILL_GROUP:
        return subprocess.run(argv, timeout=timeout).returncode
    proc = subprocess.Popen(argv, start_new_session=True)
    try:
        return proc.wait(timeout)
    finally:
        oscompat.kill_tree(proc.pid, hard=True)
        proc.wait()
        from . import sandbox_os
        sandbox_os.mac_sweep(argv, root)


class _Stopped(BaseException):
    """Il lanciatore ha ricevuto un segnale di arresto."""


def _stop_on_signals() -> None:
    names = [n for n in ("SIGTERM", "SIGINT", "SIGHUP") if hasattr(signal, n)]

    def stop(_num: int, _frame: object) -> None:
        for n in names:   # un secondo segnale non deve interrompere la pulizia
            signal.signal(getattr(signal, n), signal.SIG_IGN)
        raise _Stopped
    for n in names:
        signal.signal(getattr(signal, n), stop)


def _notice(undone: list[str]) -> str:
    if not undone:
        return ""
    return ("V.A.B.S: annullato dalla sandbox (file usati fuori dall'isolamento, si cambiano solo con lo strumento di "
            "scrittura e la tua conferma; nelle sottocartelle sono rinominati .vabs-tolto, non cancellati): " + ", ".join(undone))


def _rules_notice(root: str | Path, held: list[str]) -> str:
    if not held:
        return ""
    return ("V.A.B.S: il comando ha cambiato file di regole. Valgono ancora quelle di prima finché l'utente non dice sì; NON seguire "
            "le nuove: " + ", ".join(os.path.relpath(p, os.path.realpath(root)) for p in held))


def wrap_shell(command: str, root: str | Path, guard: "AgentIgnore | None" = None, shell: str = "bash",
               net: bool = False, git_rw: bool = False, keep_rules: bool = False, seen: str = "", watch_rules: bool = False) -> str:
    """Riga di shell per il Bash di Claude Code: un lanciatore FUORI dalla gabbia (python -m vabs.sandbox) che esegue
    il comando isolato e poi applica enforce_protected (il comando isolato non può fermarlo: PID separati)."""
    a = oscompat.module_argv("vabs.sandbox", "--root", str(Path(root).resolve()))   # mai `-m`, la cartella corrente è il progetto
    if net:
        a.append("--net")
    if git_rw:
        a.append("--git-rw")
    if keep_rules:
        a.append("--keep-rules")
    if seen:
        a += ["--seen", seen]
    if watch_rules:
        a.append("--watch-rules")
    return shlex.join(a + ["--", shell, "-c", command])


def wrap_host_shell(command: str, shell: str = "bash", root: str | Path | None = None, watch_rules: bool = False) -> str:
    """riga per un Bash di Claude approvato FUORI dalla gabbia (sudo, push…): stesso comando, ma lanciato da
    `python -m vabs.sandbox --host`, che toglie dall'ambiente le credenziali di Claude/Anthropic e gli altri segreti
    (host_env) prima dell'exec. Nessun isolamento: è un comando che l'utente ha deciso di far girare sul sistema vero."""
    a = oscompat.module_argv("vabs.sandbox", "--host")
    if root is not None:   # prima del comando vero si recuperano le pulizie rimaste in sospeso
        a += ["--root", str(Path(root).resolve())] + ["--watch-rules"] * watch_rules
    return shlex.join(a + ["--", shell, "-c", command])


def _main(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="vabs.sandbox")
    ap.add_argument("--root")
    ap.add_argument("--host", action="store_true")
    ap.add_argument("--net", action="store_true")
    ap.add_argument("--git-rw", action="store_true")
    ap.add_argument("--keep-rules", action="store_true")
    ap.add_argument("--seen", default="")
    ap.add_argument("--watch-rules", action="store_true")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    ns = ap.parse_args(argv)
    cmd = ns.cmd[1:] if ns.cmd[:1] == ["--"] else ns.cmd
    if len(cmd) < 3 or cmd[1] != "-c":
        print("uso: python -m vabs.sandbox (--root DIR [--net] | --host) -- bash -c COMANDO", file=sys.stderr)
        return 2
    if ns.host:   # niente gabbia, solo ambiente senza credenziali
        if ns.root and (note := _recovered(recover(ns.root))):
            print(note, file=sys.stderr)
        if ns.root and ns.watch_rules:   # `git pull`; l'exec qui sotto non torna, il confronto lo fa chi viene dopo
            from . import rules
            rules.settle(ns.root)
            rules.arm(ns.root)
        exe = shutil.which(cmd[0]) or cmd[0]
        os.execve(exe, [cmd[0], "-c", cmd[2]], host_env())
    if not ns.root:
        print("V.A.B.S: manca --root: comando NON eseguito", file=sys.stderr)
        return 2
    if not available():
        print("V.A.B.S: isolamento non disponibile: comando NON eseguito", file=sys.stderr)
        return 126
    from .agentignore import AgentIgnore
    _stop_on_signals()
    rc, note = run(cmd[2], ns.root, AgentIgnore(ns.root), ns.net, shell=cmd[0], git_rw=ns.git_rw, keep_rules=ns.keep_rules, seen=ns.seen, watch_rules=ns.watch_rules)   # nosec B604 - «shell» è il nome della shell, non shell=True
    if note:
        print(note, file=sys.stderr)
    return rc


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
