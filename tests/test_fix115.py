"""fix115: sicurezza dell'installazione da chiavetta.

pip portato sulla chiavetta = versione fissata con SHA-256 (verificato sulla copia prima di eseguirlo); nessun ripiego
senza --require-hashes (né all'avvio né nella build); MANIFESTO.sha256 dei file distribuiti, controllato da start.py prima
di installare (mancanti, modificati, non previsti), con i file che cambiano durante l'uso esclusi.
"""
from __future__ import annotations

import hashlib
import io
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "portable"))
import build_usb as bu  # noqa: E402
import start as st  # noqa: E402

FAKE = b"wheel finto"
FAKE_SHA = hashlib.sha256(FAKE).hexdigest()


def _wheels(d: Path, data: bytes = FAKE, name: str | None = None) -> Path:
    w = d / "wheels"
    w.mkdir(parents=True, exist_ok=True)
    (w / (name or st.PIP_WHEEL)).write_bytes(data)
    return w


# ---------------------------------------------------------------- pip della chiavetta
def test_pip_fissato_con_hash_vero():
    assert st.PIP_WHEEL == f"pip-{st.PIP_VERSION}-py3-none-any.whl" and len(st.PIP_SHA256) == 64
    int(st.PIP_SHA256, 16)


def test_pip_hash_corretto_si_usa_la_copia():
    with tempfile.TemporaryDirectory() as d, mock.patch.object(st, "PIP_SHA256", FAKE_SHA):
        d = Path(d)
        whl = st.pip_wheel(_wheels(d), d / "base")
        assert whl == d / "base" / st.PIP_WHEEL and whl.read_bytes() == FAKE, "si esegue la copia verificata"


def test_pip_alterato_non_si_esegue():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        calls = []
        run = lambda c, **k: calls.append(c) or SimpleNamespace(returncode=1 if len(calls) == 1 else 0)
        try:
            st.make_venv(d / "venv", _wheels(d, b"alterato"), run=run)
        except RuntimeError as e:
            assert "SHA-256" in str(e) and "NON lo eseguo" in str(e)
        else:
            raise AssertionError("un pip alterato doveva fermare l'installazione")
        assert len(calls) == 1, "nessun venv --without-pip, nessuna esecuzione del wheel"
        assert not (d / "pip-verificato" / st.PIP_WHEEL).exists(), "la copia alterata viene tolta"


def test_pip_hash_sbagliato_atteso():
    with tempfile.TemporaryDirectory() as d, mock.patch.object(st, "PIP_SHA256", "0" * 64):
        d = Path(d)
        try:
            st.pip_wheel(_wheels(d), d / "base")
        except RuntimeError as e:
            assert "SHA-256" in str(e)
        else:
            raise AssertionError("hash diverso: doveva fermarsi")


def test_pip_di_altra_versione_rifiutato():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        try:
            st.pip_wheel(_wheels(d, name="pip-99.0-py3-none-any.whl"), d / "base")
        except RuntimeError as e:
            assert "pip-99.0" in str(e) and st.PIP_WHEEL in str(e)
        else:
            raise AssertionError("pip non verificato: doveva fermarsi")
        assert st.pip_wheel(d / "vuota", d / "base") is None


def test_make_venv_usa_il_pip_verificato():
    with tempfile.TemporaryDirectory() as d, mock.patch.object(st, "PIP_SHA256", FAKE_SHA):
        d = Path(d)
        calls = []
        run = lambda c, **k: calls.append(c) or SimpleNamespace(returncode=1 if len(calls) == 1 else 0)
        pip = st.make_venv(d / "venv", _wheels(d), run=run)
        assert "--without-pip" in calls[1] and pip[1] == str(d / "pip-verificato" / st.PIP_WHEEL / "pip")


def test_build_scarica_solo_il_pip_fissato_con_hash():
    with tempfile.TemporaryDirectory() as d, mock.patch.object(st, "PIP_SHA256", FAKE_SHA):
        w = Path(d) / "w"
        w.mkdir()
        (w / "pip-1.0-py3-none-any.whl").write_bytes(b"vecchio")
        seen = []

        def run(c, **k):
            seen.append(c)
            (w / st.PIP_WHEEL).write_bytes(FAKE)
            return SimpleNamespace(returncode=0)
        assert bu.fetch_pip(w, run=run)
        assert not (w / "pip-1.0-py3-none-any.whl").exists(), "via i pip non verificati"
        req = seen[0][seen[0].index("-r") + 1]
        assert "--require-hashes" in seen[0] and "--no-deps" in seen[0]
        assert bu.fetch_pip(w, run=lambda c, **k: 1 / 0), "già presente e verificato: niente download"

        def bad(c, **k):
            (w / st.PIP_WHEEL).write_bytes(b"alterato")
            return SimpleNamespace(returncode=0)
        (w / st.PIP_WHEEL).unlink()
        assert not bu.fetch_pip(w, run=bad) and not (w / st.PIP_WHEEL).exists()
    assert req


# ---------------------------------------------------------------- lock, niente ripiego senza hash
def test_solo_lock_con_hash():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        lock = d / "requirements.lock"
        lock.write_text("x==1 --hash=sha256:" + "0" * 64 + "\n")
        w = _wheels(d, name="x.whl")
        cmds = st.pip_install_cmds(d / "py", lock, w, True)
        assert len(cmds) == 2 and "--no-index" in cmds[0] and "--no-index" not in cmds[1]
        for c in cmds:
            assert "--require-hashes" in c and str(lock) in c and "requirements.txt" not in " ".join(c)
        assert len(st.pip_install_cmds(d / "py", lock, w, False)) == 1, "senza --online: solo la chiavetta"
        assert "--no-index" not in st.pip_install_cmds(d / "py", lock, d / "nessuna", False)[0]


def test_lock_assente_si_ferma():
    with tempfile.TemporaryDirectory() as d:
        try:
            st.pip_install_cmds(Path(d) / "py", Path(d) / "requirements.lock", Path(d), True)
        except st.LockError as e:
            assert "senza hash" in str(e) and "aggiorna_lock.sh" in str(e)
        else:
            raise AssertionError("senza lock doveva fermarsi")


def test_build_senza_lock_si_ferma():
    with tempfile.TemporaryDirectory() as d, mock.patch.object(bu.subprocess, "run", lambda *a, **k: 1 / 0):
        try:
            bu.download_wheels(Path(d) / "w", Path("req.txt"), {"linux-x86_64": ["x"]}, lock=Path(d) / "manca.lock")
        except st.LockError:
            pass
        else:
            raise AssertionError("niente pacchetti senza hash sulla chiavetta")


def _usb(d: Path) -> Path:
    root = d / "vabs-usb"
    (root / "app" / "vabs").mkdir(parents=True)
    (root / "app" / "main.py").write_text("print('ok')\n")
    (root / "app" / "vabs" / "x.py").write_text("x = 1\n")
    (root / "app" / "requirements.lock").write_text("x==1\n")
    (root / "start.py").write_text("# avvio\n")
    (root / "claude" / "linux-x64").mkdir(parents=True)
    (root / "claude" / "linux-x64" / "claude").write_bytes(b"claude vero")
    (root / "wheels").mkdir()
    (root / "wheels" / "a.whl").write_bytes(b"a")
    return root


def test_lock_non_installabile_messaggio_e_uscita_3():
    with tempfile.TemporaryDirectory() as d:
        root = _usb(Path(d))
        st.write_manifest(root)
        out = io.StringIO()
        runs = []
        with mock.patch.object(st, "ROOT", root), mock.patch.object(st, "home_install", lambda r: None), \
                mock.patch.object(st, "tmp_base", lambda: Path(d) / "base"), \
                mock.patch.object(st, "make_venv", lambda v, w: None), \
                mock.patch.object(st.subprocess, "run", lambda c, **k: runs.append(c) or SimpleNamespace(returncode=1)), \
                redirect_stdout(out):
            rc = st.main(["--online", "--no-vault"])
    assert rc == 3 and "non si installano" in out.getvalue() and "senza hash" in out.getvalue()
    assert runs and all("--require-hashes" in c for c in runs), "mai un pip senza hash"


# ---------------------------------------------------------------- manifesto
def test_manifesto_esclude_i_file_che_cambiano():
    with tempfile.TemporaryDirectory() as d:
        root = _usb(Path(d))
        (root / "vault").mkdir()
        (root / "vault" / "nota.md").write_text("nota")
        (root / "chiavi.vault").write_bytes(b"cifrato")
        (root / "app" / "vabs" / "__pycache__").mkdir()
        (root / "app" / "vabs" / "__pycache__" / "x.cpython-313.pyc").write_bytes(b"pyc")
        (root / "._start.py").write_bytes(b"mac")
        n = st.write_manifest(root)
        rels = set(st.read_manifest(root))
        assert n == len(rels) and "app/main.py" in rels and "claude/linux-x64/claude" in rels
        assert not any(r.startswith(("vault/", "wheels/")) or r in ("chiavi.vault", st.MANIFEST) or "__pycache__" in r
                       or r.startswith("._") for r in rels)
        assert st.check_manifest(root) == []
        (root / "vault" / "nuova.md").write_text("altra nota")       # uso legittimo: niente errori
        (root / "chiavi.vault").write_bytes(b"chiavi nuove")
        (root / "wheels" / "b.whl").write_bytes(b"b")
        assert st.check_manifest(root) == []


def test_manifesto_file_mancante_modificato_non_previsto():
    with tempfile.TemporaryDirectory() as d:
        root = _usb(Path(d))
        st.write_manifest(root)
        (root / "app" / "main.py").unlink()
        (root / "app" / "vabs" / "x.py").write_text("x = 2  # cambiato\n")
        (root / "app" / "vabs" / "intruso.py").write_text("import os\n")
        p = st.check_manifest(root)
        assert "manca app/main.py" in p and "modificato app/vabs/x.py" in p and "non previsto app/vabs/intruso.py" in p
        (root / st.MANIFEST).unlink()
        assert "manca MANIFESTO.sha256" in st.check_manifest(root)[0]
        (root / st.MANIFEST).write_text("rotto\n")
        assert "non valida" in st.check_manifest(root)[0]
        (root / st.MANIFEST).write_text("0" * 64 + "  ../fuori\n")
        assert "non valida" in st.check_manifest(root)[0]


def test_avvio_si_ferma_se_il_manifesto_non_torna():
    with tempfile.TemporaryDirectory() as d:
        root = _usb(Path(d))
        st.write_manifest(root)
        (root / "app" / "vabs" / "x.py").write_text("x = 3\n")
        out = io.StringIO()
        with mock.patch.object(st, "ROOT", root), mock.patch.object(st, "home_install", lambda r: None), \
                mock.patch.object(st, "copy_app", lambda *a: 1 / 0), redirect_stdout(out):
            rc = st.main(["--no-vault"])
    assert rc == 4 and "modificato app/vabs/x.py" in out.getvalue() and "non avvio niente" in out.getvalue()
    assert "non può fermare chi cambia insieme programma e manifesto" in out.getvalue()


def test_claude_controllato_col_manifesto():
    with tempfile.TemporaryDirectory() as d:
        root = _usb(Path(d))
        st.write_manifest(root)
        want = st.read_manifest(root)
        with mock.patch.object(st, "claude_plat", lambda: ("linux-x64", "claude")):
            env = st.prepare_claude(root, Path(d) / "base", want)
            assert Path(env["VABS_CLAUDE_BIN"]).read_bytes() == b"claude vero"
            (root / "claude" / "linux-x64" / "claude").write_bytes(b"claude falso")   # stessa dimensione: ricopiato? no
            (Path(d) / "base" / "claude-bin" / "claude").write_bytes(b"claude ALTRO")  # copia temporanea alterata
            try:
                st.prepare_claude(root, Path(d) / "base", want)
            except RuntimeError as e:
                assert "Claude Code NON avviato" in str(e)
            else:
                raise AssertionError("claude alterato: non va avviato")
            assert not (Path(d) / "base" / "claude-bin" / "claude").exists()


def test_build_scrive_il_manifesto():
    with tempfile.TemporaryDirectory() as d:
        olds = (bu.export_app, bu.fetch_claude, bu.download_wheels)
        bu.export_app = lambda dest: (dest.mkdir(parents=True, exist_ok=True), (dest / "main.py").write_text("x"), "abc")[2]
        bu.fetch_claude = lambda dest, targets=None: []
        bu.download_wheels = lambda w, r, plats=None, lock=None: []
        try:
            with redirect_stdout(io.StringIO()):
                assert bu.main([d, "--no-mac"]) == 0
        finally:
            bu.export_app, bu.fetch_claude, bu.download_wheels = olds
        root = Path(d) / "vabs-usb"
        rels = set(st.read_manifest(root))
        assert {"app/main.py", "start.py", "avvia.sh"} <= rels and st.check_manifest(root) == []


def test_build_lock_assente_si_ferma_senza_manifesto():
    with tempfile.TemporaryDirectory() as d:
        olds = (bu.export_app, bu.fetch_claude)
        bu.export_app = lambda dest: (dest.mkdir(parents=True, exist_ok=True), "abc")[1]
        bu.fetch_claude = lambda dest, targets=None: []
        try:
            out = io.StringIO()
            with redirect_stdout(out):
                assert bu.main([d, "--no-mac"]) == 3
        finally:
            bu.export_app, bu.fetch_claude = olds
        assert "requirements.lock" in out.getvalue() and not (Path(d) / "vabs-usb" / st.MANIFEST).exists()


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix115: {len(tests)}/{len(tests)} OK")
