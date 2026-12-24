"""fix108: Python 3.10 — automode usava glob(include_hidden=True), che esiste solo da 3.11: su 3.10 ogni «rm» in modalità
auto finiva in TypeError e chiedeva conferma (test_fix73 e test_fix93 fallivano con Python 3.10)."""
from __future__ import annotations

import glob
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import solo_linux  # noqa: E402
from vabs import automode  # noqa: E402


def _tree(d: Path):
    for f in (".git/config", ".env", "a.txt", "sub/.nascosto", "sub/b.txt", ".cache/x/y.o", "build/z.o"):
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text("x")


PATTERNS = ["*", ".*", "*/*", "sub/*", "sub/.*", "*/x/*.o", "build", "manca/*", "?.txt", "[ab].txt", ".git", "*.txt"]


def _as_310(fn):
    """Esegue fn come su Python 3.10: glob.glob non conosce include_hidden."""
    real = glob.glob

    def old_glob(pat, *a, **k):
        if "include_hidden" in k:
            raise TypeError("glob() got an unexpected keyword argument 'include_hidden'")
        return real(pat, *a, **k)

    glob.glob = old_glob
    try:
        return fn()
    finally:
        glob.glob = real


def test_ripiego_310_uguale_a_include_hidden():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        _tree(d)
        for p in PATTERNS:
            pat = str(d / p)
            got = _as_310(lambda: automode.glob_hidden(pat))
            if sys.version_info >= (3, 11):
                assert sorted(got) == sorted(glob.glob(pat, include_hidden=True)), p
            assert all(os.path.lexists(g) for g in got), p
        star = _as_310(lambda: automode.glob_hidden(str(d / "*")))
        assert str(d / ".git") in star and str(d / ".env") in star, "«*» deve trovare anche i file nascosti"


def test_relativo_310():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        _tree(d)
        old = os.getcwd()
        os.chdir(d)
        try:
            got = _as_310(lambda: automode.glob_hidden("sub/*"))
        finally:
            os.chdir(old)
        assert sorted(g.replace("\\", "/") for g in got) == ["sub/.nascosto", "sub/b.txt"], got


def test_unrecoverable_non_esplode_su_310():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        _tree(d)
        r = _as_310(lambda: automode.unrecoverable("rm -rf *", d))
        assert r and ".git" in r, r


@solo_linux("pasta")
def test_pasta_lancia_la_gabbia_tramite_env():
    """AppArmor di pasta esegue solo /usr/bin/** e /bin/**: l'interprete (pyenv, uv, venv in /tmp) passa da env."""
    from vabs import sandbox
    old = sandbox.pasta_available
    sandbox.pasta_available = lambda: True
    try:
        with tempfile.TemporaryDirectory() as t:
            a = sandbox.wrap(["true"], Path(t), None, True)
            b = sandbox.wrap(["true"], Path(t), None, False)
    finally:
        sandbox.pasta_available = old
    i = a.index(sys.executable, a.index("--dns-forward"))   # fix125: il primo python è il guardiano, prima di pasta
    lancia = sandbox._via_env(["X"])[:-1]   # env, oppure sh dove env è fuori da /usr/bin (fix259)
    assert lancia and os.path.realpath(lancia[0]).startswith("/usr/bin/") and a[i - len(lancia):i] == lancia and "--net" in a[i:], a[:i + 2]
    assert "/usr/bin/env" not in b[:b.index(sys.executable)], "senza rete niente pasta: nessun env in più"


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix108: {len(tests)}/{len(tests)} OK")
