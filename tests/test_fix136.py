"""
fix136: «analizza binario» (vabs/binanalysis.py + strumento analyze_binary): reverse engineering lecito, sola lettura.
Niente rete, niente programmi obbligatori: la parte in Python puro si prova sempre, binutils solo se c'è.
Esecuzione:   python -m tests.test_fix136
"""
from __future__ import annotations

import asyncio
import shutil
import struct
import sys
import tempfile
import traceback
import zipfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import binanalysis  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.sanitizer import Sanitizer  # noqa: E402
from vabs.tools import TOOL_SCHEMAS, ToolBox  # noqa: E402

KEY = "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"


class _Confirm:
    async def __call__(self, *a, **k):
        return True


def _elf() -> bytes:
    """ELF 64 bit little-endian x86-64 minimo (solo intestazione) + una chiave finta incorporata."""
    h = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\x00" * 8 + struct.pack("<HH", 3, 62) + b"\x00" * 44
    return h + b"\x00" * 16 + b"hello_from_binary\x00" + KEY.encode() + b"\x00" + "unicode_text".encode("utf-16le") + b"\x00\x00"


def _box(root: Path) -> ToolBox:
    box = ToolBox(root, AgentIgnore(root), _Confirm())
    box.router = SimpleNamespace(san=Sanitizer(env_files=()))
    return box


def test_formati_python_puro():
    f, d = binanalysis.detect_format(_elf())
    assert f == "ELF" and "64 bit" in d and "x86-64" in d and any("PIE" in x for x in d), (f, d)
    pe = bytearray(b"MZ" + b"\x00" * 58 + struct.pack("<I", 64)) + b"PE\x00\x00" + struct.pack("<HHI", 0x8664, 3, 0) \
        + b"\x00" * 8 + struct.pack("<HH", 0xF0, 0x2022) + struct.pack("<H", 0x20B)
    f, d = binanalysis.detect_format(bytes(pe))
    assert f == "PE (Windows)" and "x86-64" in d and "DLL" in d and "PE32+ (64 bit)" in d, (f, d)
    assert binanalysis.detect_format(b"\xcf\xfa\xed\xfe" + b"\x00" * 8)[0] == "Mach-O (macOS)"
    assert binanalysis.detect_format(b"\xca\xfe\xba\xbe\x00\x00\x00\x02")[0] == "Mach-O universale (macOS)"
    assert binanalysis.detect_format(b"\xca\xfe\xba\xbe\x00\x00\x00\x41")[0] == "classe Java"
    assert binanalysis.detect_format(b"dex\n035\x00")[0] == "DEX (Android)"
    with tempfile.TemporaryDirectory() as t:
        apk = Path(t) / "a.apk"
        with zipfile.ZipFile(apk, "w") as z:
            z.writestr("AndroidManifest.xml", "x")
            z.writestr("classes.dex", "dex\n035")
        assert binanalysis.detect_format(apk.read_bytes(), apk)[0] == "APK (Android)"
        ok, out = binanalysis.analyze(apk, "symbols", which=lambda n: None)   # senza jadx: elenco dell'archivio
        assert ok and "classes.dex" in out and "AndroidManifest.xml" in out


def test_stringhe_e_protezioni():
    s = binanalysis.extract_strings(_elf())
    assert "hello_from_binary" in s and any("unicode_text" in x for x in s) and KEY in s
    assert binanalysis.protections(b"xxUPX!yy.vmp0") == ["UPX (compressore)", "VMProtect"]


def test_scopi_vietati():
    for bad in ["crack del programma", "fammi un keygen", "aggira la protezione anticopia", "rimuovi la licenza",
                "bypass the license check", "remove DRM", "disattiva l'attivazione", "sblocca la versione con la licenza"]:
        assert binanalysis.forbidden_purpose(bad), bad
    for good in ["capire il formato del file", "interoperabilità con il mio programma", "studiare come legge la licenza MIT",
                 "trovare un bug", None, ""]:
        assert not binanalysis.forbidden_purpose(good), good
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "x.bin"
        p.write_bytes(_elf())
        ok, out = binanalysis.analyze(p, "info", purpose="voglio fare un crack")
        assert not ok and "171-ter" in out
        ok, out = binanalysis.analyze(p, "shell")
        assert not ok and "non valida" in out
        ok, out = binanalysis.analyze(p, "disasm", symbol="main;!rm -rf /")
        assert "RIFIUTATO" in out


def test_strumento_percorsi_segreti_nota():
    assert any(t["function"]["name"] == "analyze_binary" for t in TOOL_SCHEMAS)
    with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as fuori:
        root = Path(t)
        (root / "prog.bin").write_bytes(_elf())
        (root / ".env").write_text("X=1\n")
        (Path(fuori) / "altro.bin").write_bytes(_elf())
        box = _box(root)
        run = lambda **a: asyncio.run(box.execute("analyze_binary", a))   # noqa: E731
        r = run(path="prog.bin", mode="strings")
        assert r.ok and "hello_from_binary" in r.text, r.text[:300]
        assert KEY not in r.text, "la chiave incorporata non deve arrivare al modello"
        assert "64-bis" in r.text and "171-ter" in r.text, "nota legale in ogni risultato"
        r = run(path=str(Path(fuori) / "altro.bin"))
        assert not r.ok and "ACCESSO NEGATO" in r.text, "fuori dalla cartella di lavoro"
        r = run(path=".env")
        assert not r.ok and "ACCESSO NEGATO" in r.text, ".agentignore"
        r = run(path="prog.bin", mode="info")
        assert r.ok and "SHA-256" in r.text and "ELF" in r.text


def test_senza_programmi_esterni():
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "prog.bin"
        p.write_bytes(_elf())
        none = lambda n: None   # noqa: E731
        ok, out = binanalysis.analyze(p, "info", which=none)
        assert ok and "nessuno (solo analisi in Python)" in out
        for mode in ("symbols", "sections", "disasm"):
            ok, out = binanalysis.analyze(p, mode, which=none)
            assert ok and "serve binutils" in out, (mode, out)


def test_binutils_vero_se_presente():
    if not shutil.which("readelf"):
        return
    exe = Path(sys.executable).resolve()
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "py.bin"
        shutil.copy(exe, p)
        ok, out = binanalysis.analyze(p, "sections")
        assert ok and (".text" in out or "text" in out), out[:300]
        ok, out = binanalysis.analyze(p, "disasm", symbol="main")
        assert ok and "objdump" not in out[:20]


def test_nessun_comando_dal_modello():
    src = (Path(binanalysis.__file__)).read_text(encoding="utf-8")
    assert "shell=False" in src and "shell=True" not in src
    assert '"-e"' not in src, "binwalk mai in estrazione"


def main() -> int:
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
        except Exception:  # noqa: BLE001
            print(f"KO {t.__name__}")
            traceback.print_exc()
    print(f"test_fix136: {ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    raise SystemExit(main())
