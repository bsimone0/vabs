"""
vabs/binanalysis.py — «analizza binario», reverse engineering LECITO e in sola lettura.

Legge un file binario dell'utente (dentro la cartella di lavoro, rispettando .agentignore: il percorso lo risolve il
chiamante con guard.require) e ne descrive formato, impronta, stringhe, simboli, sezioni e disassemblato.
Usa SOLO programmi liberi già installati (binutils GPL, rizin/radare2 LGPL, binwalk MIT, jadx Apache-2.0), con argomenti
FISSI scelti qui: il modello sceglie solo una modalità da un elenco e, per il disassemblato, un nome di simbolo validato.
Mai una stringa di comandi del modello (radare2 con «!» eseguirebbe una shell). Niente estrazioni nel progetto: binwalk
solo scansione delle firme, jadx scrive in una cartella temporanea che poi si cancella. Senza programmi esterni resta
l'analisi in Python puro (formato, SHA-256, entropia, stringhe, contenuto degli archivi ZIP/APK/JAR).

Legalità (Italia/UE, L. 633/41): art. 64-bis/ter consentono di osservare e studiare il funzionamento di un programma che
si usa legalmente, art. 64-quater la decompilazione per l'interoperabilità. Aggirare protezioni, licenze o DRM è vietato
(art. 171-ter): le richieste in quel senso si rifiutano e i protettori riconosciuti si segnalano, mai si rimuovono.
"""
from __future__ import annotations

import hashlib
import math
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Callable

__all__ = ["MODES", "LEGAL_NOTE", "INSTALL", "suggestions", "analyze", "forbidden_purpose", "detect_format", "extract_strings", "tools_available"]

MODES = ("info", "strings", "symbols", "sections", "disasm")
LEGAL_NOTE = ("Nota legale: analisi solo di file che usi legalmente, per studiarne il funzionamento o per "
              "l'interoperabilità (L. 633/41 art. 64-bis, 64-ter, 64-quater). Aggirare protezioni, licenze o DRM è "
              "vietato (art. 171-ter): V.A.B.S non aiuta a farlo.")
READ_MAX = 32 * 2**20          # byte letti al massimo per stringhe ed entropia
TIMEOUT = 60
MAX_LINES = 400
_SYMBOL = re.compile(r"^[A-Za-z_.$@?][\w.$@?:<>~]{0,200}$")
_FORBIDDEN = re.compile(
    r"\b(crack\w*|keygen\w*|serial\s*key|warez|nag\s*screen|trial\s*reset)\b"
    r"|\b(drm|denuvo)\b"
    r"|(aggira\w*|bypass\w*|elud\w*|rimuov\w*|togli\w*|sblocc\w*|disattiv\w*|remov\w*|disabl\w*|circumvent\w*|unlock\w*)"
    r"\W+(?:\w+\W+){0,4}(protezion\w*|licenz\w*|licens\w*|attivazion\w*|activation|registrazion\w*|registration|"
    r"copy\s*protection|anti-?copia|drm|dongle)", re.I)
PROTECTORS = {b"UPX!": "UPX (compressore)", b"VMProtect": "VMProtect", b".themida": "Themida", b"Themida": "Themida",
              b"WinLicense": "WinLicense", b"ASProtect": "ASProtect", b"Enigma protector": "Enigma Protector",
              b"denuvo": "Denuvo (DRM)", b"Denuvo": "Denuvo (DRM)", b"Armadillo": "Armadillo", b".vmp0": "VMProtect"}
_ELF_MACHINE = {3: "x86", 8: "MIPS", 20: "PowerPC", 21: "PowerPC64", 40: "ARM", 62: "x86-64", 183: "AArch64", 243: "RISC-V"}
_PE_MACHINE = {0x14C: "x86", 0x8664: "x86-64", 0x1C0: "ARM", 0xAA64: "ARM64", 0x1C4: "ARMv7"}


# Programmi liberi CONSIGLIATI (mai installati da V.A.B.S): come installarli su ogni sistema. Licenze: binutils GPL-3.0,
# rizin LGPL-3.0, jadx Apache-2.0, binwalk MIT, Ghidra Apache-2.0 (serve Java 21: OpenJDK, gratuito).
INSTALL = {
    "binutils": {"why": "simboli, sezioni e disassemblato di ELF/PE (objdump, nm, readelf)",
                 "linux": "sudo apt install binutils", "mac": "brew install binutils",
                 "win": "MSYS2 (https://www.msys2.org) poi: pacman -S mingw-w64-ucrt-x86_64-binutils"},
    "rizin": {"why": "funzioni, import e disassemblato anche di PE (Windows) e Mach-O (macOS)",
              "linux": "sudo apt install rizin", "mac": "brew install rizin",
              "win": "installer da https://github.com/rizinorg/rizin/releases (poi la cartella bin nel PATH)"},
    "jadx": {"why": "classi Java dentro APK, JAR e DEX",
             "linux": "zip da https://github.com/skylot/jadx/releases (serve Java 11+), bin/ nel PATH",
             "mac": "brew install jadx",
             "win": "zip da https://github.com/skylot/jadx/releases (serve Java 11+), bin\\ nel PATH"},
    "binwalk": {"why": "firme di file incorporati (firmware, immagini, formati sconosciuti); qui SOLO scansione",
                "linux": "sudo apt install binwalk", "mac": "brew install binwalk",
                "win": "cargo install binwalk (Rust da https://rustup.rs)"},
    "ghidra": {"why": "decompilatore in pseudo-C per un'analisi completa, da usare tu (interfaccia grafica)",
               "linux": "zip da https://ghidra-sre.org + OpenJDK 21 (sudo apt install openjdk-21-jdk)",
               "mac": "brew install --cask ghidra",
               "win": "zip da https://ghidra-sre.org + OpenJDK 21 (winget install Microsoft.OpenJDK.21)"},
}
_ARCHIVE = ("APK (Android)", "JAR (Java)", "DEX (Android)")


def suggestions(fmt: str, mode: str, tools: dict[str, str], os_name: str | None = None) -> list[str]:
    """Programmi che mancano e renderebbero QUESTA analisi più completa, col comando per il sistema in uso."""
    if os_name is None:
        from .osservice import current
        os_name = current()
    want: list[str] = []
    native = fmt.startswith(("ELF", "PE", "Mach-O"))
    has_rz = "rizin" in tools or "radare2" in tools
    if fmt in _ARCHIVE and "jadx" not in tools and mode in ("info", "symbols"):
        want.append("jadx")
    if native and mode in ("symbols", "sections", "disasm") and "objdump" not in tools and not (fmt.startswith("ELF") and "nm" in tools and mode == "symbols"):
        want.append("binutils")
    if native and not has_rz and (mode == "disasm" or (mode == "symbols" and not fmt.startswith("ELF"))):
        want.append("rizin")
    if mode == "info" and "binwalk" not in tools and (fmt == "sconosciuto" or not native and fmt not in _ARCHIVE):
        want.append("binwalk")
    if native and mode == "disasm" and "ghidra" not in tools:
        want.append("ghidra")
    return [f"  · {n}: {INSTALL[n]['why']} → {INSTALL[n][os_name]}" for n in want]


def forbidden_purpose(purpose: str | None) -> bool:
    """True se lo scopo dichiarato è aggirare una protezione (crack, keygen, DRM, licenze…)."""
    return bool(purpose) and bool(_FORBIDDEN.search(purpose or ""))


def tools_available(which: Callable[[str], str | None] = shutil.which) -> dict[str, str]:
    names = {"file": "file", "readelf": "readelf", "objdump": "objdump", "nm": "nm", "rizin": "rizin",
             "radare2": "r2", "binwalk": "binwalk", "jadx": "jadx", "ghidra": "analyzeHeadless"}
    return {k: p for k, exe in names.items() if (p := which(exe))}


def _head(p: Path, n: int = READ_MAX) -> bytes:
    with p.open("rb") as f:
        return f.read(n)


def detect_format(data: bytes, p: Path | None = None) -> tuple[str, list[str]]:
    """(formato, dettagli) dai primi byte; Python puro."""
    d: list[str] = []
    if data[:4] == b"\x7fELF" and len(data) >= 20:
        bits = {1: "32 bit", 2: "64 bit"}.get(data[4], "?")
        end = "<" if data[5] == 1 else ">"
        etype, mach = struct.unpack(end + "HH", data[16:20])
        d += [bits, "little-endian" if end == "<" else "big-endian", _ELF_MACHINE.get(mach, f"macchina {mach}"),
              {1: "oggetto", 2: "eseguibile", 3: "eseguibile PIE o libreria condivisa", 4: "core dump"}.get(etype, f"tipo {etype}")]
        return "ELF", d
    if data[:2] == b"MZ" and len(data) >= 64:
        off = struct.unpack("<I", data[60:64])[0]
        if data[off:off + 4] == b"PE\x00\x00" and len(data) >= off + 26:
            mach, _, stamp = struct.unpack("<HHI", data[off + 4:off + 12])
            magic = struct.unpack("<H", data[off + 24:off + 26])[0]
            chars = struct.unpack("<H", data[off + 22:off + 24])[0]
            d += [_PE_MACHINE.get(mach, f"macchina 0x{mach:x}"), {0x10B: "PE32", 0x20B: "PE32+ (64 bit)"}.get(magic, "?"),
                  "DLL" if chars & 0x2000 else "eseguibile", f"timestamp {stamp}"]
            if b"BSJB" in data[:2**20]:
                d.append(".NET (CLI)")
            return "PE (Windows)", d
        return "MZ (DOS)", d
    if data[:4] in (b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe"):
        return "Mach-O (macOS)", ["64 bit" if data[:4] in (b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe") else "32 bit"]
    if data[:4] == b"\xca\xfe\xba\xbe" and len(data) >= 8:
        n = struct.unpack(">I", data[4:8])[0]
        if n < 30:
            return "Mach-O universale (macOS)", [f"{n} architetture"]
        return "classe Java", [f"versione bytecode {struct.unpack('>H', data[6:8])[0]}"]
    if data[:4] == b"dex\n":
        return "DEX (Android)", [data[4:7].decode("ascii", "replace")]
    if data[:4] == b"\x00asm":
        return "WebAssembly", []
    if data[:4] == b"PK\x03\x04":
        kind = "ZIP"
        try:
            with zipfile.ZipFile(p) as z:   # type: ignore[arg-type]
                names = set(z.namelist())
            kind = "APK (Android)" if "AndroidManifest.xml" in names else "JAR (Java)" if "META-INF/MANIFEST.MF" in names else "ZIP"
            d.append(f"{len(names)} voci")
        except (zipfile.BadZipFile, OSError, TypeError, ValueError):
            pass
        return kind, d
    if data[:2] == b"#!":
        return "script", [data[:80].split(b"\n")[0].decode("utf-8", "replace")]
    return "sconosciuto", []


def _entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b] += 1
    n = len(data)
    return -sum(c / n * math.log2(c / n) for c in counts if c)


def protections(data: bytes) -> list[str]:
    return sorted({name for sig, name in PROTECTORS.items() if sig in data})


def extract_strings(data: bytes, min_len: int = 6, limit: int = MAX_LINES) -> list[str]:
    """Stringhe ASCII e UTF-16LE stampabili (come `strings`), in ordine, senza doppioni."""
    out: list[str] = []
    seen: set[str] = set()
    pats = [re.compile(rb"[\x20-\x7e]{%d,}" % min_len), re.compile(rb"(?:[\x20-\x7e]\x00){%d,}" % min_len)]
    for i, pat in enumerate(pats):
        for m in pat.finditer(data):
            s = m.group().decode("utf-16le" if i else "ascii", "replace")[:200]
            if s not in seen:
                seen.add(s)
                out.append(s)
                if len(out) >= limit:
                    return out
    return out


def _run(argv: list[str], timeout: int = TIMEOUT) -> str:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL, shell=False)
    except subprocess.TimeoutExpired:
        return f"({Path(argv[0]).name}: superato il limite di {timeout} s)"
    except OSError as e:
        return f"({Path(argv[0]).name}: {e})"
    return (r.stdout or "") + (("\n" + r.stderr.strip()) if r.returncode and r.stderr.strip() else "")


def _cap(text: str, lines: int = MAX_LINES) -> str:
    rows = text.splitlines()
    if len(rows) <= lines:
        return text.rstrip()
    return "\n".join(rows[:lines]) + f"\n… (+{len(rows) - lines} righe omesse)"


def _info(p: Path, data: bytes, fmt: str, det: list[str], tools: dict[str, str]) -> str:
    size = p.stat().st_size
    sha = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(2**20), b""):
            sha.update(chunk)
    ent = _entropy(data[: 4 * 2**20])
    rows = [f"File: {p.name} · {size:,} byte".replace(",", "."), f"Formato: {fmt}" + (f" ({', '.join(det)})" if det else ""),
            f"SHA-256: {sha.hexdigest()}",
            f"Entropia: {ent:.2f}/8" + (" (alta: dati compressi o cifrati, forse impacchettato)" if ent > 7.2 else "")]
    if prot := protections(data):
        rows.append("Protezione/impacchettatore riconosciuto: " + ", ".join(prot)
                    + ". V.A.B.S la segnala soltanto: NON la rimuove e non la aggira (art. 171-ter).")
    if "file" in tools:
        rows.append("file: " + _run([tools["file"], "-b", str(p)]).strip())
    if "readelf" in tools and fmt == "ELF":
        rows.append(_cap(_run([tools["readelf"], "-h", "-d", "-W", str(p)]), 60))
    if "binwalk" in tools:   # solo scansione delle firme: MAI -e (estrarrebbe file)
        rows.append("binwalk (firme):\n" + _cap(_run([tools["binwalk"], str(p)]), 40))
    rows.append("Programmi di analisi disponibili: " + (", ".join(sorted(tools)) or "nessuno (solo analisi in Python)"))
    if "ghidra" in tools:
        rows.append("Ghidra headless è installato: per un'analisi completa lancialo tu (richiede minuti).")
    return "\n".join(rows)


def _zip_list(p: Path) -> str:
    try:
        with zipfile.ZipFile(p) as z:
            return _cap("\n".join(f"{i.file_size:>10}  {i.filename}" for i in z.infolist()))
    except (zipfile.BadZipFile, OSError) as e:
        return f"archivio non leggibile: {e}"


def _symbols(p: Path, fmt: str, tools: dict[str, str]) -> str:
    if fmt in ("APK (Android)", "JAR (Java)", "DEX (Android)") and "jadx" in tools:
        with tempfile.TemporaryDirectory(prefix="vabs-jadx-") as tmp:   # mai nel progetto
            _run([tools["jadx"], "--no-res", "-d", tmp, str(p)], timeout=300)
            src = Path(tmp) / "sources"
            classes = sorted(str(f.relative_to(src).with_suffix("")).replace("/", ".").replace("\\", ".")
                             for f in src.rglob("*.java")) if src.is_dir() else []
        return "Classi (jadx):\n" + _cap("\n".join(classes)) if classes else "jadx non ha prodotto classi."
    if fmt.startswith(("ZIP", "APK", "JAR")):
        return "Contenuto dell'archivio:\n" + _zip_list(p)
    if "rizin" in tools or "radare2" in tools:   # comandi FISSI: nessun testo del modello finisce in -c
        exe = tools.get("rizin") or tools["radare2"]
        return "Funzioni e import (" + Path(exe).name + "):\n" + _cap(_run([exe, "-q", "-c", "aa;afl;ii", str(p)], 120))
    if fmt == "ELF" and "nm" in tools:
        out = _run([tools["nm"], "-C", "-D", "--defined-only", str(p)]) + "\n" + _run([tools["nm"], "-C", "-u", "-D", str(p)])
        return "Simboli dinamici (definiti, poi importati):\n" + _cap(out)
    if fmt.startswith(("PE", "Mach-O")) and "objdump" in tools:
        return "Import/export:\n" + _cap(_run([tools["objdump"], "-p", str(p)]))
    return "Simboli non disponibili: serve binutils (nm/objdump) o rizin. In Python resta la modalità «strings»."


def _sections(p: Path, fmt: str, tools: dict[str, str]) -> str:
    if fmt.startswith(("ZIP", "APK", "JAR")):
        return "Contenuto dell'archivio:\n" + _zip_list(p)
    if fmt == "ELF" and "readelf" in tools:
        return _cap(_run([tools["readelf"], "-S", "-l", "-W", str(p)]))
    if "objdump" in tools:
        return _cap(_run([tools["objdump"], "-h", str(p)]))
    return "Sezioni non disponibili: serve binutils (readelf/objdump)."


def _disasm(p: Path, symbol: str | None, tools: dict[str, str]) -> str:
    if symbol and not _SYMBOL.match(symbol):
        return "RIFIUTATO: nome di simbolo non valido (solo lettere, cifre e . _ $ @ ? : < > ~)."
    if "objdump" in tools:
        argv = [tools["objdump"], "-d", "-C", "--no-show-raw-insn"]
        if symbol:
            argv.append("--disassemble=" + symbol)   # un solo argomento: il simbolo non può diventare un'opzione
        return _cap(_run(argv + [str(p)]))
    exe = tools.get("rizin") or tools.get("radare2")
    if exe:
        cmd = "aa;pdf @ " + (symbol or "entry0")   # simbolo già validato: niente ; ! | ` $( nel comando
        return _cap(_run([exe, "-q", "-c", cmd, str(p)], 120))
    return "Disassemblato non disponibile: serve binutils (objdump) o rizin."


def analyze(p: Path, mode: str = "info", symbol: str | None = None, purpose: str | None = None,
            which: Callable[[str], str | None] = shutil.which) -> tuple[bool, str]:
    """(ok, testo). `p` è già risolto e autorizzato dal chiamante. Il testo va poi passato al sanitizer."""
    mode = (mode or "info").strip().lower()
    if mode not in MODES:
        return False, f"ERRORE: modalità «{mode}» non valida. Scegli tra: {', '.join(MODES)}.\n\n{LEGAL_NOTE}"
    if forbidden_purpose(purpose):
        return False, ("RIFIUTATO: aggirare protezioni, licenze, attivazioni o DRM è vietato (L. 633/41 art. 171-ter). "
                       "Posso aiutarti a studiare il funzionamento del programma o a renderlo interoperabile.\n\n" + LEGAL_NOTE)
    if not p.is_file():
        return False, f"ERRORE: {p.name} non è un file.\n\n{LEGAL_NOTE}"
    data = _head(p)
    fmt, det = detect_format(data, p)
    tools = tools_available(which)
    if mode == "info":
        body = _info(p, data, fmt, det, tools)
    elif mode == "strings":
        found = extract_strings(data)
        body = f"Stringhe stampabili ({len(found)}, min 6 caratteri):\n" + "\n".join(found)
    elif mode == "symbols":
        body = _symbols(p, fmt, tools)
    elif mode == "sections":
        body = _sections(p, fmt, tools)
    else:
        body = _disasm(p, symbol, tools)
    tips = suggestions(fmt, mode, tools)
    if tips:   # consigli, mai installazioni: decide l'utente
        body += "\n\nPer un'analisi più completa puoi installare (gratuiti, open source; V.A.B.S non li installa):\n" + "\n".join(tips)
    return True, f"[{fmt}] {mode}\n{body}\n\n{LEGAL_NOTE}"
