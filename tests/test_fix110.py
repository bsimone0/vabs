"""fix110: /autocollaudo nella copia pubblica (senza docs/collaudo.html e CLAUDE.md) dice onestamente che il collaudo
completo esiste solo nell'ambiente di sviluppo privato: niente eccezioni, nessun processo avviato, nessun esito finto."""
from __future__ import annotations

import asyncio
import contextlib
import io
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import autotest  # noqa: E402

COLLAUDO = ('const S = [\n {k:"A",t:"Avvio",pre:"",items:[\n  ["A1",0,"Parte","<code>./vabs.sh</code>","si apre"]\n]}];\n'
            'const Z = [["Z1","prova decisiva"]];\n')


def _root(collaudo: bool, claude: str | None) -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "docs").mkdir()
    if collaudo:
        (root / "docs" / "collaudo.html").write_text(COLLAUDO)
    if claude is not None:
        (root / "CLAUDE.md").write_text(claude)
    return root


def test_documenti_presenti():
    root = _root(True, "Test: for t in test_a test_b; do x; done\n")
    assert autotest.missing_private(root) == []
    assert [i.id for i in autotest.catalog(root)] == ["A1", "Z1"] and autotest.suite_names(root) == ["test_a", "test_b"]


def test_documenti_assenti_o_incompleti():
    assert autotest.missing_private(_root(False, None)) == ["docs/collaudo.html", "CLAUDE.md"]
    assert autotest.missing_private(_root(True, "# niente suite\n")) == ["CLAUDE.md (riga della suite dei test)"]
    for fn in (autotest.catalog, autotest.suite_names):
        try:
            fn(_root(False, None))
        except autotest.CollaudoMissing as e:
            assert "ambiente di sviluppo privato" in str(e)
        else:
            raise AssertionError(f"{fn.__name__}: doveva dire che il collaudo manca")


def test_cli_senza_documenti_non_parte():
    root, data = _root(False, None), Path(tempfile.mkdtemp())
    called = []
    old = autotest.run
    autotest.run = lambda *a, **k: called.append(a)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            rc = asyncio.run(autotest.cli("rapido", root, data, None))
    finally:
        autotest.run = old
    msg = out.getvalue()
    assert rc == 3 and not called and not (data / "autocollaudo.lock").exists()
    assert "solo nell'ambiente di sviluppo privato" in msg and "Nessuna prova è stata eseguita" in msg
    assert "docs/collaudo.html" in msg and "CLAUDE.md" in msg


def test_comando_in_chat_senza_documenti():
    from vabs.commands import Commands
    root = _root(False, None)
    launched = []
    old = autotest.launch_background
    autotest.launch_background = lambda *a, **k: launched.append(a) or "log"
    try:
        fake = SimpleNamespace(router=SimpleNamespace(home=root), data=Path(tempfile.mkdtemp()))
        res = asyncio.run(Commands._c_autocollaudo(fake, ""))
    finally:
        autotest.launch_background = old
    text = "\n".join(res.lines) if hasattr(res, "lines") else str(res)
    assert not launched and "ambiente di sviluppo privato" in text and "Nessuna prova" in text


def test_comando_in_chat_con_documenti_parte():
    from vabs.commands import Commands
    root = _root(True, "for t in test_a; do x; done\n")
    launched = []
    old = autotest.launch_background
    autotest.launch_background = lambda *a, **k: launched.append(a) or "log"
    try:
        fake = SimpleNamespace(router=SimpleNamespace(home=root), data=Path(tempfile.mkdtemp()))
        asyncio.run(Commands._c_autocollaudo(fake, "rapido"))
    finally:
        autotest.launch_background = old
    assert launched == [(root, "rapido")]


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix110: {len(tests)}/{len(tests)} OK")
