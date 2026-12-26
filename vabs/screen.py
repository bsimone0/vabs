"""vabs/screen.py — V.A.B.S guarda lo schermo e usa mouse e tastiera (Linux X11/Wayland, macOS, Windows).

SPENTO di serie (VABS_SCREEN=on oppure `/schermo on`), solo admin; l'ingresso voce e gli ospiti non possono (nessun Sì/No).
Azioni in lista FISSA (ACTIONS), ogni argomento è validato; nessuna shell: solo argv (Windows: PowerShell con i dati in variabili
d'ambiente, mai nel testo dello script). Ogni azione chiede Sì/No (anche in modalità auto): il controllo è fatto da tools_ext.
Le coordinate sono FRAZIONI 0-1 di larghezza e altezza (valgono anche con schermi HiDPI/Retina/DPI di Windows).
Finestre di password, portachiavi, pagamenti: rifiutate (dove il titolo della finestra attiva si legge: X11).
Windows e macOS: scritti dalla documentazione, NON ancora provati su macchine vere.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path
from typing import Any

PLATFORM = sys.platform          # i test lo sostituiscono: "linux", "darwin", "win32"
ACTIONS = ("screenshot", "click", "double_click", "right_click", "move", "type", "key", "scroll", "open_url")
POINT_ACTIONS = ("click", "double_click", "right_click", "move")
TEXT_MAX = 500
URL_MAX = 500
SCROLL_MAX = 10
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SENSITIVE = re.compile(
    r"password|passwd|parola d.?ordine|passphrase|keepass|bitwarden|1password|lastpass|keyring|portachiavi|polkit|"
    r"autenticazion|authenticat|\bsudo\b|banca|\bbank|paypal|pagament|payment|checkout|carta di credito|credit card|"
    r"\biban\b|\bcvv\b|\bwallet\b|conto corrente", re.I)

MODS = {"ctrl": "ctrl", "control": "ctrl", "alt": "alt", "option": "alt", "shift": "shift",
        "super": "super", "cmd": "super", "command": "super", "meta": "super", "win": "super", "windows": "super"}
NAMED = {"enter": "enter", "return": "enter", "tab": "tab", "escape": "escape", "esc": "escape", "backspace": "backspace",
         "delete": "delete", "del": "delete", "space": "space", "up": "up", "down": "down", "left": "left", "right": "right",
         "home": "home", "end": "end", "pageup": "pageup", "pgup": "pageup", "pagedown": "pagedown", "pgdn": "pagedown"}
FKEYS = {f"f{i}": f"f{i}" for i in range(1, 13)}
DENY_COMBOS = {("alt", "ctrl", "delete"), ("alt", "ctrl", "backspace")}

# ---------------------------------------------------------------------- opt-in
def enabled(data: Path | None = None) -> bool:
    v = os.getenv("VABS_SCREEN", "").strip().lower()
    if v in ("on", "1", "yes", "si", "sì", "true"):
        return True
    if v in ("off", "0", "no", "false"):
        return False
    return bool(data) and (Path(data) / "screen_on").exists()


def set_enabled(data: Path, on: bool) -> None:
    flag = Path(data) / "screen_on"
    if on:
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("1\n", encoding="utf-8")
    else:
        flag.unlink(missing_ok=True)


ON_WORDS, OFF_WORDS = ("on", "acceso", "attiva"), ("off", "spento", "disattiva")
HOW_ON = "./vabs.sh --schermo on"   # vale anche per chi usa solo l'app (/schermo on lì non si può, di proposito)


def switch(data: Path, word: str) -> list[str]:
    """Accende, spegne o mostra lo stato: righe per /schermo e per --schermo."""
    from . import i18n
    word = word.strip().lower()
    if word in ON_WORDS + OFF_WORDS:
        if os.getenv("VABS_SCREEN", "").strip():
            return ["La variabile VABS_SCREEN ha la precedenza: toglila dall'ambiente per usare /schermo."]
        set_enabled(data, word in ON_WORDS)
    on = enabled(data)
    be, why = backend()
    lines = [i18n.tr("Controllo dello schermo: {0}").format(i18n.tr("ACCESO (ogni azione chiede Sì/No)") if on else i18n.tr("spento (di serie)"))]
    lines.append(i18n.tr("Sistema: {0}").format(be) if be else "! " + why)
    if be and be != "x11":   # il blocco per finestre di password/pagamenti si basa sul titolo, che si legge solo su X11
        lines.append(i18n.tr("! Su questo sistema il titolo della finestra non si legge: il blocco automatico per password e pagamenti NON funziona, guarda tu cosa c'è sullo schermo prima di dire Sì."))
    if on:
        lines.append(i18n.tr("Non usarlo con password, pagamenti o dati bancari; spegnilo con /schermo off."))
    return lines


def cli(data: Path, word: str, out: Any = print, tty: bool | None = None) -> int:
    """./vabs.sh --schermo [on|off|stato]. Accendere vale solo da un terminale vero: i comandi lanciati dai modelli non ne hanno uno."""
    if word.strip().lower() not in (*ON_WORDS, *OFF_WORDS, "", "stato", "status"):
        out("uso: --schermo [on|off|stato]")
        return 2
    if tty is None:
        tty = bool(sys.stdin and sys.stdin.isatty())
    if word.strip().lower() in ON_WORDS and not tty:
        out("Il controllo dello schermo si accende solo scrivendo il comando in un terminale: qui lo sta lanciando un programma.")
        return 2
    for line in switch(data, word):
        out(line)
    return 0


# ---------------------------------------------------------------------- validazione
def _frac(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if 0.0 <= f <= 1.0 else None


def parse_key(key: str) -> tuple[bool, str, tuple[tuple[str, ...], str]]:
    """«Ctrl+Shift+T» → (ok, motivo, (modificatori ordinati, tasto)). Tasti in lista fissa."""
    parts = [p.strip().lower() for p in str(key or "").split("+") if p.strip()]
    if not parts or len(parts) > 4:
        return False, "tasto non valido (es. enter, ctrl+c, alt+tab, f5)", ((), "")
    mods: list[str] = []
    for p in parts[:-1]:
        if p not in MODS:
            return False, f"modificatore non ammesso: {p} (ctrl, alt, shift, super)", ((), "")
        mods.append(MODS[p])
    last = parts[-1]
    main = NAMED.get(last) or FKEYS.get(last) or (last if re.fullmatch(r"[a-z0-9]", last) else "")
    if not main:
        return False, f"tasto non ammesso: {last}", ((), "")
    mods_t = tuple(sorted(set(mods)))
    if (*mods_t, main) in DENY_COMBOS:
        return False, "combinazione non ammessa (riavvio/uscita di sessione)", ((), "")
    return True, "", (mods_t, main)


def validate(action: str, x: Any = None, y: Any = None, text: Any = "", key: Any = "", direction: Any = "down",
             amount: Any = 3, url: Any = "") -> tuple[bool, str, dict[str, Any]]:
    """(ok, motivo, azione normalizzata). Nessun effetto: solo controlli."""
    a = str(action or "").strip().lower()
    if a not in ACTIONS:
        return False, f"azione non ammessa: usa {', '.join(ACTIONS)}", {}
    n: dict[str, Any] = {"action": a}
    if a in POINT_ACTIONS:
        fx, fy = _frac(x), _frac(y)
        if fx is None or fy is None:
            return False, "x e y devono essere FRAZIONI tra 0 e 1 (0,0 = alto a sinistra; 0.5,0.5 = centro)", {}
        n.update(fx=fx, fy=fy)
    elif a == "type":
        t = _CTRL.sub("", str(text or "").replace("\r\n", "\n").replace("\r", "\n"))
        if not t.strip():
            return False, "testo vuoto", {}
        if len(t) > TEXT_MAX:
            return False, f"testo più lungo di {TEXT_MAX} caratteri", {}
        n["text"] = t
    elif a == "key":
        ok, why, (mods, main) = parse_key(str(key))
        if not ok:
            return False, why, {}
        n.update(mods=mods, main=main)
    elif a == "scroll":
        d = str(direction or "down").strip().lower()
        if d not in ("up", "down"):
            return False, "direction: up oppure down", {}
        try:
            k = int(float(amount))
        except (TypeError, ValueError):
            return False, "amount deve essere un numero (1-10)", {}
        n.update(direction=d, amount=max(1, min(k, SCROLL_MAX)))
    elif a == "open_url":
        u = str(url or "").strip()
        if not u or len(u) > URL_MAX or re.search(r"[\x00-\x20\x7f]", u):
            return False, "URL vuoto, troppo lungo o con spazi/caratteri di controllo", {}
        n["url"] = u
    return True, "", n


def key_label(n: dict[str, Any]) -> str:
    return "+".join([*n.get("mods", ()), n.get("main", "")])


def sensitive_title(title: str) -> bool:
    return bool(title) and bool(SENSITIVE.search(title))


# ---------------------------------------------------------------------- sistema
def _which(name: str) -> str | None:
    return shutil.which(name)


def _run(argv: list[str], env: dict[str, str] | None = None, timeout: float = 20) -> tuple[bool, str]:
    from . import oscompat
    enc = {"encoding": "utf-8", "errors": "replace"} if any("OutputEncoding" in a for a in argv) else oscompat.native_text()
    try:
        full = None if env is None else {**os.environ, **env}
        r = subprocess.run(argv, capture_output=True, timeout=timeout, check=False, stdin=subprocess.DEVNULL, env=full,
                           **enc)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{type(e).__name__}: {e}"[:200]
    out = (r.stdout or "").strip()
    return r.returncode == 0, out if r.returncode == 0 else ((r.stderr or out or f"codice {r.returncode}").strip()[:200])


def _powershell() -> str | None:
    return _which("powershell") or _which("pwsh")


def backend() -> tuple[str, str]:
    """(nome, errore): x11 | wayland | mac | win. Nome vuoto = non utilizzabile, con il motivo."""
    if PLATFORM.startswith("linux"):
        wayland = os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))
        if wayland:
            miss = [c for c in ("grim", "ydotool") if not _which(c)]
            if miss:
                return "", ("sessione Wayland: servono " + " e ".join(miss) + " (Debian/Ubuntu: sudo apt install grim ydotool; "
                            "ydotoold deve essere in esecuzione). Oppure accedi con una sessione X11.")
            return "wayland", ""
        if not os.environ.get("DISPLAY"):
            return "", "nessuno schermo grafico (DISPLAY mancante: sessione senza interfaccia?)"
        miss = [c for c in ("xdotool", "scrot") if not _which(c)]
        if miss:
            return "", "mancano " + " e ".join(miss) + " (Debian/Ubuntu: sudo apt install xdotool scrot)"
        return "x11", ""
    if PLATFORM == "darwin":
        if not _which("screencapture"):
            return "", "screencapture non trovato"
        return "mac", ""
    if PLATFORM.startswith("win"):
        if not _powershell():
            return "", "PowerShell non trovato"
        return "win", ""
    return "", f"sistema non supportato: {PLATFORM}"


def _mac_need_cliclick() -> str | None:
    return None if _which("cliclick") else "serve cliclick (Homebrew: brew install cliclick) e il permesso «Accessibilità» al terminale"


_PS_SIZE = ("Add-Type -AssemblyName System.Windows.Forms; $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
            "Write-Output ('{0} {1}' -f $b.Width,$b.Height)")
_PS_SHOT = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
            "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; $g=[System.Drawing.Graphics]::FromImage($bmp); "
            "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
            "$bmp.Save($env:VABS_OUT,[System.Drawing.Imaging.ImageFormat]::Jpeg)")
_PS_MOUSE = ("Add-Type -AssemblyName System.Windows.Forms; Add-Type 'using System.Runtime.InteropServices; public class VM { "
             "[DllImport(\"user32.dll\")] public static extern bool SetCursorPos(int x,int y); "
             "[DllImport(\"user32.dll\")] public static extern void mouse_event(uint f,uint dx,uint dy,uint d,int e); }'; "
             "[void][VM]::SetCursorPos([int]$env:VABS_X,[int]$env:VABS_Y); "
             "$f=[int]$env:VABS_FLAGS; if($f -ne 0){ $n=[int]$env:VABS_REPEAT; for($i=0;$i -lt $n;$i++){ "
             "[VM]::mouse_event($f,0,0,0,0); [VM]::mouse_event($f*2,0,0,0,0); Start-Sleep -Milliseconds 60 } }")
_PS_WHEEL = ("Add-Type 'using System.Runtime.InteropServices; public class VW { "
             "[DllImport(\"user32.dll\")] public static extern void mouse_event(uint f,uint dx,uint dy,uint d,int e); }'; "
             "[VW]::mouse_event(0x800,0,0,[uint32]$env:VABS_DELTA,0)")
_PS_KEYS = "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait($env:VABS_KEYS)"


def sendkeys_escape(text: str) -> str:
    """Testo da scrivere → stringa per SendKeys: i caratteri speciali vanno tra graffe, l'a capo è {ENTER}."""
    out = []
    for ch in text:
        if ch in "+^%~(){}[]":
            out.append("{" + ch + "}")
        elif ch == "\n":
            out.append("{ENTER}")
        elif ch == "\t":
            out.append("{TAB}")
        else:
            out.append(ch)
    return "".join(out)


_WIN_KEYS = {"enter": "{ENTER}", "tab": "{TAB}", "escape": "{ESC}", "backspace": "{BACKSPACE}", "delete": "{DELETE}",
             "space": " ", "up": "{UP}", "down": "{DOWN}", "left": "{LEFT}", "right": "{RIGHT}", "home": "{HOME}",
             "end": "{END}", "pageup": "{PGUP}", "pagedown": "{PGDN}", **{k: "{" + k.upper() + "}" for k in FKEYS}}
_WIN_MODS = {"ctrl": "^", "alt": "%", "shift": "+"}


def win_keys(mods: tuple[str, ...], main: str) -> tuple[bool, str]:
    if "super" in mods:
        return False, "il tasto Windows non si può premere (SendKeys): usa un'altra combinazione"
    key = _WIN_KEYS.get(main, main)
    return True, "".join(_WIN_MODS[m] for m in mods) + (("(" + key + ")") if mods and len(key) > 1 and not key.startswith("{") else key)


_X_KEYS = {"enter": "Return", "tab": "Tab", "escape": "Escape", "backspace": "BackSpace", "delete": "Delete", "space": "space",
           "up": "Up", "down": "Down", "left": "Left", "right": "Right", "home": "Home", "end": "End",
           "pageup": "Page_Up", "pagedown": "Page_Down", **{k: k.upper() for k in FKEYS}}
_X_MODS = {"ctrl": "ctrl", "alt": "alt", "shift": "shift", "super": "super"}
# codici evento Linux (ydotool key CODICE:1 CODICE:0)
_EV = {"ctrl": 29, "shift": 42, "alt": 56, "super": 125, "enter": 28, "tab": 15, "escape": 1, "backspace": 14, "delete": 111,
       "space": 57, "up": 103, "down": 108, "left": 105, "right": 106, "home": 102, "end": 107, "pageup": 104, "pagedown": 109,
       "f11": 87, "f12": 88, **{f"f{i}": 58 + i for i in range(1, 11)}}
for _c, _n in zip("qwertyuiop", range(16, 26)):
    _EV[_c] = _n
for _c, _n in zip("asdfghjkl", range(30, 39)):
    _EV[_c] = _n
for _c, _n in zip("zxcvbnm", range(44, 51)):
    _EV[_c] = _n
for _c, _n in zip("1234567890", range(2, 12)):
    _EV[_c] = _n
_MAC_KEYS = {"enter": "return", "tab": "tab", "escape": "esc", "backspace": "delete", "delete": "fwd-delete", "space": "space",
             "up": "arrow-up", "down": "arrow-down", "left": "arrow-left", "right": "arrow-right", "home": "home", "end": "end",
             "pageup": "page-up", "pagedown": "page-down", **{k: k for k in FKEYS}}
_MAC_MODS = {"ctrl": "ctrl", "alt": "alt", "shift": "shift", "super": "cmd"}


def size(be: str) -> tuple[int, int] | None:
    """Larghezza e altezza dello schermo nelle unità del puntatore (punti su Mac, pixel logici su Windows)."""
    if be == "x11":
        ok, out = _run(["xdotool", "getdisplaygeometry"])
    elif be == "mac":
        ok, out = _run(["osascript", "-e", 'tell application "Finder" to get bounds of window of desktop'])
        if ok:
            nums = [int(v) for v in re.findall(r"-?\d+", out)]
            return (nums[2] - nums[0], nums[3] - nums[1]) if len(nums) == 4 else None
    elif be == "win":
        ok, out = _run([_powershell() or "powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_SIZE])
    else:   # wayland: dalle dimensioni della foto dello schermo
        return None
    m = re.match(r"^\s*(\d+)\s+(\d+)\s*$", out) if ok else None
    return (int(m.group(1)), int(m.group(2))) if m else None


def jpeg_size(path: Path) -> tuple[int, int] | None:
    """Dimensioni di un JPEG dall'intestazione (senza librerie)."""
    try:
        b = path.read_bytes()
    except OSError:
        return None
    i = 2
    while i + 9 < len(b) and b[0:2] == b"\xff\xd8":
        if b[i] != 0xFF:
            i += 1
            continue
        mk = b[i + 1]
        if mk in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(b[i + 7:i + 9], "big"), int.from_bytes(b[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(b[i + 2:i + 4], "big")
    return None


_PS_TITLE = ("Add-Type @'\nusing System; using System.Text; using System.Runtime.InteropServices;\n"
             "public class VW { [DllImport(\"user32.dll\")] public static extern IntPtr GetForegroundWindow();\n"
             "[DllImport(\"user32.dll\", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n); }\n'@; "
             "$s = New-Object System.Text.StringBuilder 256; [void][VW]::GetWindowText([VW]::GetForegroundWindow(), $s, 256); "
             "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $s.ToString()")


def _win_title() -> str | None:
    """titolo chiesto direttamente a Windows. Via PowerShell servivano 15-17 s su un PC lento (Add-Type compila) e
    scadeva il tempo: titolo vuoto, cioè tastiera rifiutata e controllo delle finestre di password saltato per mouse e foto. None = non disponibile."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        u = ctypes.windll.user32   # type: ignore[attr-defined]
        u.GetForegroundWindow.restype = ctypes.c_void_p
        u.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        buf = ctypes.create_unicode_buffer(256)
        u.GetWindowTextW(u.GetForegroundWindow(), buf, 256)
        return buf.value
    except (AttributeError, OSError):
        return None


def active_title(be: str) -> str:
    """Titolo della finestra attiva (X11; altrove vuoto = non si sa)."""
    if be == "x11":
        ok, out = _run(["xdotool", "getactivewindow", "getwindowname"], timeout=5)
        return out[:200] if ok else ""
    if be == "mac":
        ok, out = _run(["osascript", "-e", 'tell application "System Events" to get name of first application process whose frontmost is true'], timeout=5)
        return out[:200] if ok else ""
    if be == "win":   # titolo della finestra in primo piano (GetForegroundWindow)
        t = _win_title()
        if t is not None:
            return t.strip()[:200]
        ok, out = _run([_powershell() or "powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_TITLE], timeout=15)
        return out.strip()[:200] if ok else ""
    return ""


# per dire Sì dallo stesso PC l'utente passa alla finestra di V.A.B.S: quella su cui si lavorava va riportata davanti
# (solo X11, dove le finestre hanno un numero) e V.A.B.S non scrive né clicca MAI nella propria (si risponderebbe da solo ai Sì/No).
_OWN = re.compile(r"\bV\.A\.B\.S\b")
SWITCH_KEYS = {(("alt",), "tab"), (("alt", "shift"), "tab")}   # le sole combinazioni ammesse da lì: passare a un'altra finestra


def active_window(be: str) -> str:
    """Numero della finestra attiva (X11), vuoto altrove."""
    if be != "x11":
        return ""
    ok, out = _run(["xdotool", "getactivewindow"], timeout=5)
    return out if ok and out.isdigit() else ""


def _ancestors() -> set[int]:
    """Processi da cui discende V.A.B.S: in un terminale c'è anche il terminale, cioè la finestra dove si risponde ai Sì/No."""
    seen: set[int] = set()
    pid = os.getpid()
    while pid > 1 and pid not in seen:
        seen.add(pid)
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return seen


def own_window(be: str, title: str, wid: str = "") -> bool:
    """È la finestra di V.A.B.S? Dal titolo (app e browser) o, in un terminale su X11, dal processo che la possiede."""
    if _OWN.search(title or ""):
        return True
    if be != "x11" or not wid or not (sys.stdin and sys.stdin.isatty()):
        return False
    ok, out = _run(["xdotool", "getwindowpid", wid], timeout=5)
    return ok and out.isdigit() and int(out) in _ancestors()


def refocus(be: str, wid: str) -> None:
    """Riporta davanti la finestra `wid`. Chi scrive o preme tasti DEVE poi ricontrollare il titolo."""
    if be != "x11" or not wid or active_window(be) == wid:
        return
    _run(["xdotool", "windowactivate", "--sync", wid], timeout=5)
    time.sleep(0.4)   # il tempo di ridisegnarla: subito dopo può partire una foto


def under_pointer(be: str, n: dict[str, Any], dims: tuple[int, int] | None) -> tuple[str, str]:
    """Porta il puntatore sul punto (azione già confermata) e dice (numero, titolo) della finestra che riceverebbe il clic."""
    if be != "x11" or not dims:
        return "", ""
    x, y = _px(n, dims)
    ok, out = _run(["xdotool", "mousemove", str(x), str(y), "getmouselocation", "--shell"], timeout=5)
    m = re.search(r"^WINDOW=(\d+)$", out, re.M) if ok else None
    if not m:
        return "", ""
    ok, name = _run(["xdotool", "getwindowname", m.group(1)], timeout=5)
    return m.group(1), name[:200] if ok else ""


def private_dir(data: Path) -> Path:
    d = Path(data) / "schermo"
    d.mkdir(parents=True, exist_ok=True)
    try:
        d.chmod(0o700)
    except OSError:
        pass
    return d


def screenshot(be: str, data: Path) -> tuple[bool, str, Path | None]:
    """Foto dello schermo in JPEG (0600, cartella privata): chi la usa DEVE cancellarla."""
    fd, name = tempfile.mkstemp(prefix="shot-", suffix=".jpg", dir=private_dir(data))
    os.close(fd)
    p = Path(name)
    if be == "x11":
        ok, msg = _run(["scrot", "-o", "-q", "70", str(p)])
    elif be == "wayland":
        ok, msg = _run(["grim", "-t", "jpeg", "-q", "70", str(p)])
    elif be == "mac":
        ok, msg = _run(["screencapture", "-x", "-t", "jpg", str(p)])
    else:
        ok, msg = _run([_powershell() or "powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_SHOT], env={"VABS_OUT": str(p)}, timeout=40)
    if not ok or not p.exists() or p.stat().st_size < 200:
        p.unlink(missing_ok=True)
        return False, f"screenshot non riuscito: {msg or 'file vuoto'}" + (" (macOS: dai al terminale il permesso «Registrazione schermo»)" if be == "mac" else ""), None
    try:
        p.chmod(0o600)
    except OSError:
        pass
    return True, "", p


def _px(n: dict[str, Any], dims: tuple[int, int]) -> tuple[int, int]:
    return (min(dims[0] - 1, max(0, round(n["fx"] * dims[0]))), min(dims[1] - 1, max(0, round(n["fy"] * dims[1]))))


def execute(be: str, n: dict[str, Any], dims: tuple[int, int] | None = None) -> tuple[bool, str]:
    """Esegue UN'azione già validata e confermata. Restituisce (ok, messaggio)."""
    a = n["action"]
    if a == "open_url":
        try:
            return (True, f"comando mandato al browser per {n['url']} (non so ancora se la pagina si è aperta)") if webbrowser.open(n["url"], new=2) else (False, "nessun browser disponibile")
        except webbrowser.Error as e:
            return False, str(e)[:200]
    if a in POINT_ACTIONS and not dims:
        return False, "dimensioni dello schermo non note"
    px = _px(n, dims) if a in POINT_ACTIONS and dims else (0, 0)
    where = f"({px[0]},{px[1]})" if a in POINT_ACTIONS else ""
    if be == "x11":
        argv = {"move": ["xdotool", "mousemove", str(px[0]), str(px[1])],
                "click": ["xdotool", "mousemove", str(px[0]), str(px[1]), "click", "1"],
                "double_click": ["xdotool", "mousemove", str(px[0]), str(px[1]), "click", "--repeat", "2", "--delay", "80", "1"],
                "right_click": ["xdotool", "mousemove", str(px[0]), str(px[1]), "click", "3"]}.get(a)
        if a == "type":
            argv = ["xdotool", "type", "--delay", "25", "--", n["text"]]
        elif a == "key":
            argv = ["xdotool", "key", "--", "+".join([_X_MODS[m] for m in n["mods"]] + [_X_KEYS.get(n["main"], n["main"])])]
        elif a == "scroll":
            argv = ["xdotool", "click", "--repeat", str(n["amount"]), "4" if n["direction"] == "up" else "5"]
        ok, msg = _run(argv or [])
    elif be == "wayland":
        if a in POINT_ACTIONS:
            ok, msg = _run(["ydotool", "mousemove", "--absolute", "-x", str(px[0]), "-y", str(px[1])])
            if ok and a != "move":
                code = "0xC1" if a == "right_click" else "0xC0"
                for _ in range(2 if a == "double_click" else 1):
                    ok, msg = _run(["ydotool", "click", code])
        elif a == "type":
            ok, msg = _run(["ydotool", "type", "--", n["text"]])
        elif a == "key":
            seq = [f"{_EV[m]}:1" for m in n["mods"]] + [f"{_EV[n['main']]}:1", f"{_EV[n['main']]}:0"] + [f"{_EV[m]}:0" for m in reversed(n["mods"])]
            ok, msg = _run(["ydotool", "key", *seq])
        else:   # scroll
            ok, msg = _run(["ydotool", "mousemove", "--wheel", "-x", "0", "-y", str(n["amount"] * (1 if n["direction"] == "up" else -1))])
    elif be == "mac":
        need = _mac_need_cliclick()
        if need:
            return False, need
        if a in POINT_ACTIONS:
            code = {"move": "m", "click": "c", "double_click": "dc", "right_click": "rc"}[a]
            ok, msg = _run(["cliclick", f"{code}:{px[0]},{px[1]}"])
        elif a == "type":
            args: list[str] = []
            for i, line in enumerate(n["text"].split("\n")):
                if i:
                    args.append("kp:return")
                if line:
                    args.append("t:" + line)
            ok, msg = _run(["cliclick", *args])
        elif a == "key":
            mods = [_MAC_MODS[m] for m in n["mods"]]
            body = f"kp:{_MAC_KEYS[n['main']]}" if n["main"] in _MAC_KEYS else f"t:{n['main']}"
            ok, msg = _run(["cliclick", *( [f"kd:{','.join(mods)}"] if mods else []), body, *([f"ku:{','.join(mods)}"] if mods else [])])
        else:   # scroll: cliclick non ha la rotella → tasti pagina
            ok, msg = _run(["cliclick", *(["kp:page-up" if n["direction"] == "up" else "kp:page-down"] * n["amount"])])
    elif be == "win":
        ps = [_powershell() or "powershell", "-NoProfile", "-NonInteractive", "-Command"]
        if a in POINT_ACTIONS:
            flags = {"move": 0, "click": 2, "double_click": 2, "right_click": 8}[a]
            ok, msg = _run([*ps, _PS_MOUSE], env={"VABS_X": str(px[0]), "VABS_Y": str(px[1]), "VABS_FLAGS": str(flags),
                                                  "VABS_REPEAT": "2" if a == "double_click" else "1"})
        elif a == "type":
            ok, msg = _run([*ps, _PS_KEYS], env={"VABS_KEYS": sendkeys_escape(n["text"])})
        elif a == "key":
            good, seq = win_keys(n["mods"], n["main"])
            ok, msg = _run([*ps, _PS_KEYS], env={"VABS_KEYS": seq}) if good else (False, seq)
        else:
            ok, msg = _run([*ps, _PS_WHEEL], env={"VABS_DELTA": str((120 if n["direction"] == "up" else -120) * n["amount"] & 0xFFFFFFFF)})
    else:
        return False, "sistema non supportato"
    if ok:
        time.sleep(0.25)
    return ok, (f"OK: {a} {where}".strip() if ok else f"ERRORE: {msg}")
