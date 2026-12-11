"""fix120: chiavetta per altri con il sorgente GPL sullo stesso supporto; Claude Code mai sulla chiavetta.

build_usb.py --per-terzi: blocchi prima di scrivere (claude/, vault, chiavi, casa.json, lock diverso dai sorgenti),
archivi sorgente con SHA-256 fissato (piper-tts 1.9.0 sdist + tag, espeak-ng al commit di CMakeLists.txt), controllo
del contenuto, licenze estratte, mappa binari ↔ sorgenti ↔ dipendenze, SHA256SUMS, PER-TERZI.txt solo se tutto torna.
Senza --per-terzi: chiavetta personale con SOLO-USO-PERSONALE.txt. Archivi finti, niente rete.
"""
from __future__ import annotations

import hashlib
import io
import sys
import tarfile
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "portable"))
import build_usb as bu  # noqa: E402
import start as st  # noqa: E402

LOCK = (ROOT / "requirements.lock").read_text(encoding="utf-8")


def _tar(path: Path, files: dict[str, str]) -> str:
    with tarfile.open(path, "w:gz") as tf:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fake_sources(d: Path, tag: str = bu.ESPEAK_COMMIT) -> list[dict]:
    """Tre archivi finti con la stessa struttura di quelli veri; ritorna GPL_SOURCES con i loro hash."""
    v, e = bu.PIPER_VERSION, bu.ESPEAK_COMMIT
    trees = [{f"piper_tts-{v}/CMakeLists.txt": f"GIT_TAG {tag}  # x\n", f"piper_tts-{v}/COPYING": "GPL-3\n",
              f"piper_tts-{v}/licenses/LICENSE.g2pW-Apache-2.0": "Apache\n"},
             {f"piper1-gpl-{v}/CMakeLists.txt": f"GIT_TAG {tag}\n", f"piper1-gpl-{v}/COPYING": "GPL-3\n",
              f"piper1-gpl-{v}/.github/workflows/wheels.yml": "on: push\n"},
             {f"espeak-ng-{e}/COPYING": "GPL-3\n", f"espeak-ng-{e}/COPYING.APACHE": "Apache\n", f"espeak-ng-{e}/src/x.c": "int x;\n"}]
    d.mkdir(parents=True, exist_ok=True)
    return [{**s, "sha256": _tar(d / s["file"], t)} for s, t in zip(bu.GPL_SOURCES, trees)]


def _wheel(path: Path, name: str, license_line: str) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{name}.dist-info/METADATA", f"Metadata-Version: 2.4\nName: {name}\n{license_line}\n\nDescrizione\n")


class _Patch:
    def __init__(self, **kw):
        self.kw, self.old = kw, {}

    def __enter__(self):
        for k, v in self.kw.items():
            self.old[k] = getattr(bu, k)
            setattr(bu, k, v)

    def __exit__(self, *a):
        for k, v in self.old.items():
            setattr(bu, k, v)
        return False


def test_costanti_coerenti_col_lock():
    assert bu.lock_version(LOCK, "piper-tts") == bu.PIPER_VERSION == "1.9.0"
    assert bu.lock_version(LOCK, "piper_tts") == "1.9.0" and bu.lock_version(LOCK, "inesistente") is None
    assert len(bu.ESPEAK_COMMIT) == 40 == len(bu.PIPER_COMMIT) and bu.ESPEAK_COMMIT.startswith("724808c5a83f")
    assert len(bu.GPL_SOURCES) == 3
    for s in bu.GPL_SOURCES:
        assert len(s["sha256"]) == 64 and s["url"].startswith("https://") and s["file"].endswith(".tar.gz")
    assert bu.ESPEAK_COMMIT in bu.GPL_SOURCES[2]["url"] and "pythonhosted.org" in bu.GPL_SOURCES[0]["url"]


def test_fetch_solo_con_hash_giusto():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        srcs = _fake_sources(d / "locale")
        with _Patch(GPL_SOURCES=srcs):
            assert bu.fetch_gpl_sources(d / "usb", d / "locale", fetch=None) == []
            assert bu.check_gpl_sources(d / "usb") == []
            assert bu.fetch_gpl_sources(d / "usb", None, fetch=None) == []              # già presenti e giusti
            (d / "usb" / srcs[2]["file"]).write_bytes(b"alterato")
            (d / "altro").mkdir()
            (d / "altro" / srcs[2]["file"]).write_bytes(b"falso")
            errs = bu.fetch_gpl_sources(d / "usb", d / "altro", fetch=None)
            assert len(errs) == 1 and "SHA-256" in errs[0] and not list((d / "usb").glob("*.part"))
            assert bu.check_gpl_sources(d / "usb")                                       # alterato: non verificato

            def fetch(url, timeout=0):
                raise OSError("rete assente")
            errs = bu.fetch_gpl_sources(d / "vuota", None, fetch=fetch)
            assert len(errs) == 3 and all("non ottenuto" in e for e in errs)


def test_contenuto_controllato_commit_espeak():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        srcs = _fake_sources(d, tag="0" * 40)
        with _Patch(GPL_SOURCES=srcs):
            probs = bu.check_gpl_sources(d)
        assert len(probs) == 2 and all("non fissa espeak-ng" in p for p in probs)


def test_mappa_licenze_e_checksum():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        srcs = _fake_sources(d / "sorgenti-gpl")
        wheels = d / "wheels"
        wheels.mkdir()
        _wheel(wheels / "piper_tts-1.9.0-cp39-abi3-win_amd64.whl", "piper_tts-1.9.0", "License: GPL-3.0-or-later")
        _wheel(wheels / "onnxruntime-1.20.0-cp312-cp312-win_amd64.whl", "onnxruntime-1.20.0", "License: MIT License")
        _wheel(wheels / "pathvalidate-3.2.1-py3-none-any.whl", "pathvalidate-3.2.1", "License-Expression: MIT")
        with _Patch(GPL_SOURCES=srcs):
            assert bu.write_gpl_notes(d / "sorgenti-gpl", wheels) == 1
        mappa = (d / "sorgenti-gpl" / "MAPPA-SORGENTI.txt").read_text(encoding="utf-8")
        assert "piper_tts-1.9.0-cp39-abi3-win_amd64.whl  sha256 " in mappa and bu.PIPER_COMMIT in mappa
        assert "onnxruntime-1.20.0-cp312-cp312-win_amd64.whl [MIT License]" in mappa and "[MIT]" in mappa
        assert all(s["file"] in mappa and s["sha256"] in mappa for s in srcs) and "Claude Code NON" in mappa
        lic = d / "sorgenti-gpl" / "licenze"
        assert (lic / f"espeak-ng-{bu.ESPEAK_COMMIT[:12]}" / "COPYING.APACHE").is_file()
        assert (lic / "piper_tts-1.9.0" / "licenses__LICENSE.g2pW-Apache-2.0").is_file()
        sums = (d / "sorgenti-gpl" / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        assert len(sums) >= 9
        for line in sums:
            h, rel = line.split("  ", 1)
            assert hashlib.sha256((d / "sorgenti-gpl" / rel).read_bytes()).hexdigest() == h


def test_blocchi_prima_di_scrivere():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "vabs-usb"
        assert bu.third_party_blockers(root, LOCK) == []
        root.mkdir()
        for name in ("claude", "vault"):
            (root / name).mkdir()
        (root / "chiavi.vault").write_text("x")
        (root / "casa.json").write_text("{}")
        b = bu.third_party_blockers(root, LOCK.replace("piper-tts==1.9.0", "piper-tts==1.9.1"))
        assert len(b) == 5 and "claude/" in b[0] and "1.9.1" in b[-1]
        out = io.StringIO()
        with redirect_stdout(out):
            assert bu.main([d, "--per-terzi"]) == 4
        assert "nessun file scritto" in out.getvalue() and sorted(p.name for p in root.iterdir()) == \
            ["casa.json", "chiavi.vault", "claude", "vault"]


def _stubs(seen: dict):
    def export(dest):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "main.py").write_text("x")
        seen.setdefault("export", []).append(dest)
        return "abc"

    def wheels(w, r, plats=None, lock=None):
        w.mkdir(parents=True, exist_ok=True)
        _wheel(w / "piper_tts-1.9.0-cp39-abi3-manylinux_2_17_x86_64.whl", "piper_tts-1.9.0", "License: GPL-3.0-or-later")
        return []
    return dict(export_app=export, export_public_app=export, download_wheels=wheels,
                write_home=lambda root: seen.setdefault("home", True), sync_vault=lambda root: (seen.setdefault("vault", True), (0, 0))[1])


def test_per_terzi_completa_e_verificata():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        srcs = _fake_sources(d / "arch")
        stick = d / "stick"
        stick.mkdir()
        seen: dict = {}
        with _Patch(GPL_SOURCES=srcs, **_stubs(seen)), redirect_stdout(io.StringIO()):
            assert bu.main([str(stick), "--per-terzi", "--sorgenti", str(d / "arch"), "--no-mac"]) == 0
        root = stick / "vabs-usb"
        assert (root / bu.FOR_OTHERS).is_file() and not (root / bu.PERSONAL_ONLY).exists()
        assert "home" not in seen and "vault" not in seen and not (root / "claude").exists()
        rels = set(st.read_manifest(root))
        assert {f"sorgenti-gpl/{s['file']}" for s in srcs} | {"sorgenti-gpl/MAPPA-SORGENTI.txt", bu.FOR_OTHERS} <= rels
        assert st.check_manifest(root) == []
        # rifatta come personale: lo stato «per altri» sparisce
        with _Patch(**_stubs(seen)), redirect_stdout(io.StringIO()):
            assert bu.main([str(stick), "--no-mac"]) == 0
        assert (root / bu.PERSONAL_ONLY).is_file() and not (root / bu.FOR_OTHERS).exists() and seen.get("home")


def test_per_terzi_senza_sorgenti_si_ferma():
    with tempfile.TemporaryDirectory() as d:
        seen: dict = {}

        def fetch(url, timeout=0):
            raise OSError("niente rete")
        out = io.StringIO()
        orig = bu.fetch_gpl_sources
        with _Patch(**_stubs(seen), fetch_gpl_sources=lambda dest, local=None: orig(dest, local, fetch=fetch)), redirect_stdout(out):
            assert bu.main([d, "--per-terzi", "--no-mac"]) == 4
        root = Path(d) / "vabs-usb"
        assert "NON si può dare ad altri" in out.getvalue() and "export" not in seen
        assert not (root / bu.FOR_OTHERS).exists() and not (root / st.MANIFEST).exists()


def test_uso_personale_e_opzioni():
    with tempfile.TemporaryDirectory() as d:
        seen: dict = {}
        out = io.StringIO()
        with _Patch(**_stubs(seen)), redirect_stdout(out):
            assert bu.main([d, "--no-claude", "--no-mac"]) == 0
            assert bu.main([d, "--sorgenti"]) == 2
        root = Path(d) / "vabs-usb"
        assert (root / bu.PERSONAL_ONLY).is_file() and not (root / bu.GPL_DIR).exists()
        assert "non serve più" in out.getvalue() and "solo uso personale" in out.getvalue()


def test_documentazione_chiavetta():
    for name, words in (("LEGGIMI.txt", ("--per-terzi", "sorgenti-gpl", "SOLO-USO-PERSONALE.txt")),
                        ("README-EN.txt", ("--per-terzi", "sorgenti-gpl", "SOLO-USO-PERSONALE.txt"))):
        text = (ROOT / "portable" / name).read_text(encoding="utf-8")
        assert all(w in text for w in words), name
        assert "claude/        Claude Code" not in text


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
            print("FAIL", t.__name__, "".join(traceback.format_exception(e))[-600:])
    print(f"{ok}/{len(tests)} OK")
