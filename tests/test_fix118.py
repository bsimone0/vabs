"""fix118: nuova icona assets/vabs.svg disegnata nel repository.

La vecchia icona aveva provenienza e titolarità non dimostrate: è sostituita da un SVG fatto solo di forme geometriche,
senza immagini, testo, font, collegamenti o risorse esterne, con la provenienza scritta nel file. Lo script del desktop
la installa con lo stesso nome; nessun riferimento alla vecchia jarvis.svg.
"""
from __future__ import annotations

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SVG = ROOT / "assets" / "vabs.svg"
NS = "{http://www.w3.org/2000/svg}"
OLD_PATH = "M70 40 v33 a13 13 0 0 1 -26 0"   # tratto a «J» della vecchia icona


def test_svg_valido_quadrato_e_con_titolo():
    root = ET.parse(SVG).getroot()
    assert root.tag == NS + "svg" and root.get("viewBox") == "0 0 128 128"
    assert root.get("width") == root.get("height") == "128"
    assert root.find(NS + "title").text == "V.A.B.S"


def test_solo_forme_geometriche_senza_risorse_esterne():
    root = ET.parse(SVG).getroot()
    tags = {e.tag.removeprefix(NS) for e in root.iter()}
    assert tags <= {"svg", "title", "rect", "circle", "path"}, tags          # niente image, text, use, style, script
    text = SVG.read_text(encoding="utf-8")
    for bad in ("href", "url(", "http://", "https://", "@import", "font", "<image", "<text", "base64"):
        assert bad not in text.replace("http://www.w3.org/2000/svg", ""), bad
    assert all(not k.startswith("{") or k.startswith(NS) for e in root.iter() for k in e.attrib)  # nessun namespace estraneo


def test_provenienza_scritta_e_vecchia_icona_sparita():
    text = SVG.read_text(encoding="utf-8")
    assert "disegnata nel repository il 2026-12-11" in text and "GPL-3.0-or-later" in text
    assert OLD_PATH not in text


def test_desktop_usa_la_nuova_icona_e_nessun_riferimento_a_jarvis_svg():
    sh = (ROOT / "setup_desktop.sh").read_text(encoding="utf-8")
    assert 'cp "$HERE/assets/vabs.svg" "$ICON_DIR/vabs.svg"' in sh
    try:      # repository git: solo i file tracciati; copia esportata senza .git: tutti i file tranne venv e cache
        files = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        files = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()
                 and not {".venv", "__pycache__", "logs", ".git"} & set(p.relative_to(ROOT).parts)]
    history = {"pubblico/docs/en/THIRD-PARTY-LICENSES.md", "pubblico/docs/it/LICENZE-TERZE-PARTI.md",  # raccontano la storia
               "docs/en/THIRD-PARTY-LICENSES.md", "docs/it/LICENZE-TERZE-PARTI.md"}  # stessi file nella copia pubblica
    hits = [f for f in files if f.endswith((".py", ".sh", ".md", ".html", ".json", ".txt", ".desktop")) and f not in history
            and (ROOT / f).is_file() and re.search(r"assets/jarvis\.svg", (ROOT / f).read_text(encoding="utf-8", errors="ignore"))]
    assert hits == [], hits


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print("OK  ", t.__name__)
        except Exception as e:  # noqa: BLE001
            print("FAIL", t.__name__, repr(e)[:400])
    print(f"{ok}/{len(tests)} OK")
