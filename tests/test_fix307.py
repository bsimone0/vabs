"""fix307: un file solo per installare (vabs-install.cmd col doppio clic su Windows, vabs-install.sh su Linux e Mac).

Il deposito di prova è finto e locale (niente rete): si guarda che cosa fanno davvero i due file.
Esegui: python -m tests.test_fix307
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
WIN = os.name == "nt"
URL = "https://github.com/bsimone0/vabs.git"


def _git(*a, cwd):
    subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false", *a], cwd=cwd, check=True, capture_output=True)


def _deposito(d: Path) -> Path:
    """V.A.B.S finto: gli installatori veri sono sostituiti da uno che lascia solo un segno."""
    r = d / "deposito"
    r.mkdir()
    (r / "main.py").write_text("")
    (r / "setup.sh").write_text("#!/usr/bin/env bash\necho installato > segno.txt\n")
    (r / "update.sh").write_text("#!/usr/bin/env bash\necho aggiornato > segno.txt\n")
    (r / "update.sh").chmod(0o755)
    (r / "install.ps1").write_text("param([switch]$Update)\nSet-Location (Split-Path -Parent $MyInvocation.MyCommand.Path)\n"
                                   "if ($Update) { 'aggiornato' | Set-Content segno.txt } else { 'installato' | Set-Content segno.txt }\n")
    _git("init", "-q", "-b", "main", cwd=r); _git("add", "-A", cwd=r); _git("commit", "-qm", "x", cwd=r)
    return r


def _lancia(d: Path, casa: Path, *args: str, risposta: str = "") -> subprocess.CompletedProcess:
    """Una copia del file in una cartella «Scaricati», come farebbe chi lo ha appena scaricato."""
    giu = d / "Scaricati qui"
    giu.mkdir(exist_ok=True)
    nome = "vabs-install.cmd" if WIN else "vabs-install.sh"
    shutil.copy(ROOT / nome, giu)
    e = {**os.environ, "HOME": str(casa), "USERPROFILE": str(casa), "VABS_NO_BROWSER": "1", "GIT_CONFIG_COUNT": "1",
         "GIT_CONFIG_KEY_0": f"url.{(d / 'deposito').as_uri()}.insteadOf", "GIT_CONFIG_VALUE_0": URL}
    cmd = ["cmd", "/d", "/c", str(giu / nome), *args] if WIN else ["bash", str(giu / nome), *args]
    return subprocess.run(cmd, env=e, input=risposta, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)


def _casa(d: Path) -> Path:
    c = d / "casa mia"   # con uno spazio
    c.mkdir()
    return c


def _root() -> bool:
    if not WIN and os.geteuid() == 0:
        print("  (root: prova saltata, il file si rifiuta apposta)")
        return True
    return False


def test_installa_e_poi_aggiorna():
    if _root(): return
    si = "/y" if WIN else "-y"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = Path(t); _deposito(d); casa = _casa(d)
        r = _lancia(d, casa, si)
        segno = casa / "vabs" / "segno.txt"
        assert r.returncode == 0 and segno.read_text().strip() == "installato", (r.returncode, r.stdout[-600:], r.stderr[-600:])
        # .venv presente = installazione completa: la seconda volta aggiorna, non reinstalla
        py = casa / "vabs" / ".venv" / ("Scripts/python.exe" if WIN else "bin/python")
        py.parent.mkdir(parents=True); py.write_text("")
        r = _lancia(d, casa, si)
        assert r.returncode == 0 and segno.read_text().strip() == "aggiornato", (r.returncode, r.stdout[-600:], r.stderr[-600:])


def test_cartella_con_altro_non_si_tocca():
    if _root(): return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = Path(t); _deposito(d); casa = _casa(d)
        (casa / "vabs").mkdir(); (casa / "vabs" / "foto.txt").write_text("mie")
        r = _lancia(d, casa, "/y" if WIN else "-y")
        assert r.returncode == 1 and "non tocco niente" in r.stdout + r.stderr, (r.returncode, r.stdout, r.stderr)
        assert [p.name for p in (casa / "vabs").iterdir()] == ["foto.txt"]


def test_senza_un_si_non_fa_niente():
    if _root() or WIN: return   # «choice» di Windows vuole una console vera
    with tempfile.TemporaryDirectory() as t:
        d = Path(t); _deposito(d); casa = _casa(d)
        for risposta in ("", "n\n", "\n", "forse\n"):
            r = _lancia(d, casa, risposta=risposta)
            assert r.returncode == 2 and not (casa / "vabs").exists(), (risposta, r.returncode, r.stdout, r.stderr)


def test_i_file_dicono_la_verita():
    """Un solo indirizzo, niente amministratore, niente «scarica ed esegui» al volo, fine riga giusti."""
    cmd, sh = (ROOT / "vabs-install.cmd").read_bytes(), (ROOT / "vabs-install.sh").read_text(encoding="utf-8")
    assert cmd.count(b"\n") == cmd.count(b"\r\n") and cmd.isascii()
    testo = cmd.decode()
    for s in (testo, sh):
        assert URL in s and set(re.findall(r"https://github\.com/[\w./-]+", s)) == {URL}
        assert not re.search(r"runas|Invoke-Expression|\biex\b|Invoke-WebRequest|DownloadString|curl|wget|\| *(?:ba)?sh\b", s, re.I)
    assert "choice" in testo and "--scope user" in testo and "install.ps1" in testo
    etichette = set(re.findall(r"(?m)^:(\w+)", testo))
    assert set(re.findall(r"(?:goto|call) :?(\w+)", testo)) - {"set"} <= etichette, etichette


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t(); ok += 1; print(f"OK   {t.__name__}")
        except Exception:  # noqa: BLE001
            print(f"FAIL {t.__name__}"); traceback.print_exc()
    print(f"test_fix307: {ok}/{len(tests)}")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
