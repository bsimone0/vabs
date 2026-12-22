"""
fix132 (benchmark 2026-12-14): la verifica automatica diceva «test 1/1 ok» senza eseguire nessun test.
Un modulo pytest dentro un pacchetto tests/ veniva lanciato con `python -m tests.x`: il file veniva solo importato,
0 test eseguiti, uscita 0. Ora: `-m` solo per i file con main; altrimenti pytest DEL PROGETTO (.venv) se c'è;
altrimenti il test risulta «NON eseguito» e non viene mai contato come superato.
Esecuzione:   python -m tests.test_fix132
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import verify  # noqa: E402

PYTEST_STYLE = "def test_x():\n    assert 1 == 2\n"
MAIN_STYLE = "def main():\n    assert 1 == 2, 'rotto'\n\n\nif __name__ == \"__main__\":\n    main()\n"


def _proj(body: str) -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "tests").mkdir()
    (root / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (root / "tests" / "test_a.py").write_text(body, encoding="utf-8")
    return root


def test_pytest_module_without_runner_is_not_ok() -> None:
    root = _proj(PYTEST_STYLE)
    verify._PYTEST_IN[sys.executable] = False   # come il venv di V.A.B.S: niente pytest
    t = root / "tests" / "test_a.py"
    assert verify._command(root, t) is None, "senza pytest né main non c'è un modo onesto di eseguirlo"
    res = asyncio.run(verify.run_tests(root, [t]))
    rep = verify.Report(files=["shop/x.py"], tests=res)
    s = rep.summary()
    assert "1/1 ok" not in s and "NON eseguiti" in s, s


def test_main_module_runs_and_fails() -> None:
    root = _proj(MAIN_STYLE)
    t = root / "tests" / "test_a.py"
    cmd = verify._command(root, t)
    assert cmd is not None and cmd[-2:] == ["-m", "tests.test_a"], cmd
    res = asyncio.run(verify.run_tests(root, [t]))
    rep = verify.Report(tests=res)
    assert rep.failed and "falliti: tests/test_a.py" in rep.summary(), rep.summary()


def test_project_venv_pytest_is_used() -> None:
    root = _proj(PYTEST_STYLE)
    py = Path(verify.oscompat.venv_bin(root / ".venv")) / ("python.exe" if verify.oscompat.IS_WIN else "python")
    py.parent.mkdir(parents=True)
    py.symlink_to(sys.executable)
    verify._PYTEST_IN[str(py)] = True     # pytest presente nel .venv del progetto
    verify._PYTEST_IN[sys.executable] = False
    cmd = verify._command(root, root / "tests" / "test_a.py")
    assert cmd is not None and cmd[0] == str(py) and cmd[1:3] == ["-m", "pytest"], cmd


def test_has_pytest_checks_the_given_interpreter() -> None:
    verify._PYTEST_IN.pop(sys.executable, None)
    import importlib.util
    assert verify._has_pytest(sys.executable) == (importlib.util.find_spec("pytest") is not None)
    assert verify._has_pytest("/nonexistent/python") is False


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print(f"OK   {t.__name__}")
        except Exception:  # noqa: BLE001
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
