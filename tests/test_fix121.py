"""fix121: chiavetta per altri (--per-terzi) SOSPESA in attesa di verifica legale.

build_usb.py rifiuta --per-terzi e --sorgenti (anche nella forma --opzione=valore, in qualsiasi posizione, insieme a
altre opzioni) con il codice dedicato 5, PRIMA di scrivere o scaricare qualsiasi cosa: niente vabs-usb/, niente export,
niente sorgenti, una chiavetta esistente resta identica. Nessuna variabile d'ambiente lo riattiva e PER-TERZI.txt non
viene mai scritto. La modalità personale funziona come prima; le funzioni dei sorgenti GPL restano (test_fix120).
"""
from __future__ import annotations

import ast
import hashlib
import io
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "portable"))
import build_usb as bu  # noqa: E402

SRC = (ROOT / "portable" / "build_usb.py").read_text(encoding="utf-8")


def _snapshot(d: Path) -> dict[str, str]:
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"
            for p in sorted(d.rglob("*"))}


def _boom(*a, **k):
    raise AssertionError("con --per-terzi non si deve preparare nulla")


class _NoWork:
    """Ogni funzione che scrive o scarica fa fallire il test se viene chiamata."""
    NAMES = ("export_app", "export_public_app", "download_wheels", "fetch_gpl_sources", "write_gpl_notes",
             "write_home", "sync_vault", "write_autorun", "verify_lock", "fetch_pip")

    def __enter__(self):
        self.old = {n: getattr(bu, n) for n in self.NAMES}
        for n in self.NAMES:
            setattr(bu, n, _boom)

    def __exit__(self, *a):
        for n, f in self.old.items():
            setattr(bu, n, f)
        return False


def test_per_terzi_sempre_rifiutata_senza_scrivere():
    variants = (["--per-terzi"], ["--per-terzi", "--no-mac"], ["--no-mac", "--per-terzi"], ["--sorgenti", "/tmp/x"],
                ["--per-terzi", "--sorgenti", "/tmp/x"], ["--per-terzi=1"], ["--sorgenti=/tmp/x"], ["--verifica-lock", "--per-terzi"],
                ["--per-terzi", "--no-claude"])
    for extra in variants:
        with tempfile.TemporaryDirectory() as d:
            before = _snapshot(Path(d))
            out = io.StringIO()
            with _NoWork(), redirect_stdout(out):
                rc = bu.main([*extra[:1], d, *extra[1:]]) if extra[0].startswith("--no") else bu.main([d, *extra])
            assert rc == bu.EXIT_THIRD_PARTY_SUSPENDED == 5, (extra, rc)
            assert _snapshot(Path(d)) == before and not (Path(d) / "vabs-usb").exists(), extra
            text = out.getvalue()
            assert "SOSPESA" in text and "verifica legale" in text and "nessun file scritto" in text, extra


def test_chiavetta_esistente_resta_identica():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "vabs-usb"
        (root / "app").mkdir(parents=True)
        (root / "app" / "main.py").write_text("x")
        (root / bu.PERSONAL_ONLY).write_text("personale")
        (root / "chiavi.vault").write_text("cifrato")
        before = _snapshot(Path(d))
        with _NoWork(), redirect_stdout(io.StringIO()):
            assert bu.main([d, "--per-terzi"]) == 5
        assert _snapshot(Path(d)) == before


def test_nessuna_variabile_d_ambiente_la_riattiva():
    keys = ("VABS_PER_TERZI", "VABS_THIRD_PARTY", "PER_TERZI", "VABS_USB_PER_TERZI", "VABS_FORCE")
    old = {k: os.environ.get(k) for k in keys}
    try:
        for k in keys:
            os.environ[k] = "1"
        with tempfile.TemporaryDirectory() as d, _NoWork(), redirect_stdout(io.StringIO()):
            assert bu.main([d, "--per-terzi"]) == 5
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    main = next(n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name == "main")
    first = main.body[0]
    assert isinstance(first, ast.If) and "THIRD_PARTY_FLAGS" in ast.unparse(first.test)       # il blocco è il primo passo
    assert "return EXIT_THIRD_PARTY_SUSPENDED" in ast.unparse(first)
    body = ast.unparse(main)
    assert "environ" not in body and "getenv" not in body and "export_public_app" not in body
    assert "FOR_OTHERS).write" not in SRC.replace(" ", "")                                        # mai PER-TERZI.txt


def test_modalita_personale_invariata():
    seen: dict = {}

    def export(dest):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "main.py").write_text("x")
        return "abc"
    olds = {n: getattr(bu, n) for n in ("export_app", "download_wheels", "write_home", "sync_vault")}
    bu.export_app = export
    bu.download_wheels = lambda w, r, plats=None, lock=None: (seen.setdefault("plats", plats), [])[1]
    bu.write_home = lambda root: seen.setdefault("home", True)
    bu.sync_vault = lambda root: (seen.setdefault("vault", True), (1, 0))[1]
    try:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "vabs-usb"
            root.mkdir()
            (root / bu.FOR_OTHERS).write_text("vecchio stato")        # da una build precedente: va tolto
            with redirect_stdout(io.StringIO()):
                assert bu.main([d, "--no-mac"]) == 0
            assert (root / bu.PERSONAL_ONLY).is_file() and not (root / bu.FOR_OTHERS).exists()
            assert "sospesa" in (root / bu.PERSONAL_ONLY).read_text(encoding="utf-8")
            assert seen["home"] and seen["vault"] and "macos-arm64" not in seen["plats"]
            assert (root / "MANIFESTO.sha256").is_file() and not (root / bu.GPL_DIR).exists()
    finally:
        for n, f in olds.items():
            setattr(bu, n, f)


def test_funzioni_dei_sorgenti_conservate():
    for name in ("fetch_gpl_sources", "check_gpl_sources", "write_gpl_notes", "third_party_blockers", "export_public_app",
                 "lock_version"):
        assert callable(getattr(bu, name)), name
    assert len(bu.GPL_SOURCES) == 3 and bu.ESPEAK_COMMIT.startswith("724808c5a83f")


def test_documentazione_dice_sospesa():
    files = {"portable/LEGGIMI.txt": "SOSPESA", "portable/README-EN.txt": "SUSPENDED"}
    for rel, word in files.items():
        assert word in (ROOT / rel).read_text(encoding="utf-8"), rel
    pub = ROOT / "pubblico"
    if pub.is_dir():          # nel repository privato: documenti pubblici IT/EN e guide
        for rel, word in (("docs/it/INSTALLAZIONE.md", "sospesa"), ("docs/en/INSTALL.md", "suspended"),
                          ("CHANGELOG.it.md", "sospesa"), ("CHANGELOG.md", "suspended"),
                          ("docs/it/LICENZE-TERZE-PARTI.md", "sospesa"), ("docs/en/THIRD-PARTY-LICENSES.md", "suspended"),
                          ("docs/guide.html", "suspended"), ("sostituiti/docs/guida.html", "sospesa")):
            assert word in (pub / rel).read_text(encoding="utf-8").lower(), rel
    else:                     # nella copia pubblica gli stessi file sono alla radice
        for rel, word in (("docs/it/INSTALLAZIONE.md", "sospesa"), ("docs/en/INSTALL.md", "suspended"),
                          ("CHANGELOG.it.md", "sospesa"), ("CHANGELOG.md", "suspended"),
                          ("docs/guide.html", "suspended"), ("docs/guida.html", "sospesa")):
            assert word in (ROOT / rel).read_text(encoding="utf-8").lower(), rel


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print("OK  ", t.__name__)
        except Exception as e:  # noqa: BLE001
            import traceback
            print("FAIL", t.__name__, "".join(traceback.format_exception(e))[-500:])
    print(f"{ok}/{len(tests)} OK")
