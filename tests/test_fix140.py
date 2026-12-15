"""fix140: Groq solo dopo la conferma dell'utente («not for consumer use»), informativa privacy, avviso «nei limiti di legge».

Esegui: python -m tests.test_fix140
"""
from __future__ import annotations

import builtins
import io
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vabs import provider_terms as pt  # noqa: E402

real_ok = getattr(pt, "real_groq_ok", pt.groq_ok)


def test_groq_spento_senza_conferma_e_acceso_dopo():
    d = Path(tempfile.mkdtemp())
    assert not real_ok(d)
    assert "--groq-terms" in pt.groq_status_line(d)
    pt.confirm_groq(d)
    assert real_ok(d)
    assert pt.revoke_groq(d) and not real_ok(d) and not pt.revoke_groq(d)


def test_router_chiede_la_conferma_per_groq():
    src = (ROOT / "vabs/llm_router.py").read_text(encoding="utf-8")
    assert "provider == provider_terms.GROQ" in src and "provider_terms.groq_ok()" in src
    pub = ROOT / "pubblico/sostituiti/vabs/llm_router.py"
    if pub.exists():   # la copia pubblica ha la stessa regola
        assert "provider_terms.groq_ok()" in pub.read_text(encoding="utf-8")


def test_cli_registra_solo_con_due_si():
    old_data = os.environ.get("XDG_DATA_HOME")
    os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp()
    real_input = builtins.input
    try:
        answers = iter(["s", "n"])
        builtins.input = lambda *_: next(answers)
        with redirect_stdout(io.StringIO()) as out:
            assert pt.cli_groq("") == 1
        assert "not for consumer use" in out.getvalue() and not real_ok()
        answers = iter(["s", "s"])
        builtins.input = lambda *_: next(answers)
        with redirect_stdout(io.StringIO()):
            assert pt.cli_groq("") == 0
        assert real_ok()
        with redirect_stdout(io.StringIO()):
            assert pt.cli_groq("revoke") == 0
        assert not real_ok()
    finally:
        builtins.input = real_input
        if old_data is None:
            os.environ.pop("XDG_DATA_HOME", None)
        else:
            os.environ["XDG_DATA_HOME"] = old_data


def test_diagnostica_e_inglese():
    from vabs import diagnostics, i18n_en
    os.environ["GROQ_API_KEY"] = "gsk_finta"
    try:
        checks = diagnostics.check_terms(Path(tempfile.mkdtemp()))
    finally:
        os.environ.pop("GROQ_API_KEY", None)
    assert any(c.area == "groq-termini" for c in checks)
    assert pt.GROQ_INFO in i18n_en.EN and pt.groq_status_line(Path(tempfile.mkdtemp())) in i18n_en.EN


def test_privacy_e_avviso_legale():
    base = ROOT / "pubblico" if (ROOT / "pubblico/PRIVACY.md").exists() else ROOT
    for f in ("PRIVACY.md", "PRIVACY.it.md"):
        t = (base / f).read_text(encoding="utf-8")
        assert "--groq-terms" in t and "Ollama" in t
    for f, s in (("README.md", "to the extent permitted by law"), ("README.it.md", "nei limiti consentiti dalla legge")):
        t = (base / f).read_text(encoding="utf-8")
        assert s in t.lower() and "--groq-terms" in t and "PRIVACY" in t


def main() -> int:
    tests = [test_groq_spento_senza_conferma_e_acceso_dopo, test_router_chiede_la_conferma_per_groq,
             test_cli_registra_solo_con_due_si, test_diagnostica_e_inglese, test_privacy_e_avviso_legale]
    pt.groq_ok = real_ok   # qui la funzione vera, non quella simulata di tests/__init__.py
    ok = 0
    for t in tests:
        try:
            t()
            print("OK  ", t.__name__)
            ok += 1
        except Exception as e:  # noqa: BLE001
            print("FAIL", t.__name__, repr(e))
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
