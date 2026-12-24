"""
test_fix103 — audit V4: «.ENV», «.Env», «.ENV.LOCAL»… sono bloccati come «.env» (su chiavetta FAT, macOS e Windows
sono LO STESSO file). Vale per read_file, elenchi, comandi bash (controllo statico) e per la gabbia vera (file coperti).
Niente falsi positivi su file normali; le regole di .agentignore restano case-sensitive dove il filesystem lo è.
Solo dati finti in cartelle temporanee.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import salta_su_windows  # noqa: E402
__import__("tests")  # noqa: E402,F401
from vabs import agentignore, sandbox  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402

FAKE = "SEGRETO_FINTO_103"
SECRET = [".env", ".ENV", ".Env", ".eNv", ".env.local", ".ENV.LOCAL", ".Env.Production", "a/b/.ENV", "x/.env.LOCAL",
          "KEY.PEM", "certs/Server.Key", "ID_RSA", "Id_Ed25519.pub", ".SSH/config", ".Netrc", ".Git-Credentials"]
NORMAL = ["environment.py", "Envelope.txt", "src/env/config.py", ".envrc", "env.py", ".env.example", ".ENV.EXAMPLE",
          "monkey.py", "keys.md", "README.md", "docs/KEYBOARD.txt", "pem_notes.txt"]


def _tree(root: Path) -> None:
    for rel in SECRET + NORMAL:
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text((FAKE if rel in SECRET else "normale") + "\n")


def test_check_all_variants():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _tree(root)
        g = AgentIgnore(root)
        for rel in SECRET:
            assert not g.check(rel).ok, rel
            assert not g.check(root / rel).ok, ("assoluto", rel)
            assert not g.check(f"src/../{rel}").ok, ("..", rel)
        for rel in NORMAL:
            assert g.check(rel).ok, ("falso positivo", rel)
        assert set(g.filter_names(root, [".ENV", ".env", "README.md", ".Env.Production"])) == {"README.md"}


def test_symlinks_to_and_from_variants():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _tree(root)
        (root / "normale.txt").symlink_to(root / ".ENV")          # nome innocuo → .ENV
        (root / ".ENV2").symlink_to(root / "README.md")           # nome di segreto → file normale: resta bloccato? no
        (root / "cartella").symlink_to(root / "a" / "b")          # cartella che contiene .ENV
        g = AgentIgnore(root)
        assert not g.check("normale.txt").ok and not g.check("cartella/.ENV").ok
        assert g.check(".ENV2").ok   # «.ENV2» non è un nome di segreto (.env.* vuole il punto): nessun falso positivo


def test_bash_static_check():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _tree(root)
        g = AgentIgnore(root)
        for cmd in ("cat .ENV", "head -5 a/b/.ENV", f"cat {root}/.Env.Production", "less ./x/.env.LOCAL", "cp KEY.PEM /tmp/x"):
            assert g.command_violations(cmd, root), cmd
        assert not g.command_violations("cat README.md environment.py .envrc", root)


def test_tools_read_and_list():
    async def yes(_t: str, _d: str) -> bool:
        return True
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _tree(root)
        box = ToolBox(root, AgentIgnore(root), yes)
        for rel in (".ENV", ".ENV.LOCAL", "a/b/.ENV"):
            r = asyncio.run(box.execute("read_file", {"path": rel}))
            assert not r.ok and FAKE not in r.text, rel
        r = asyncio.run(box.execute("list_dir", {"path": "."}))
        assert ".ENV" not in r.text.split() and "README.md" in r.text
        r = asyncio.run(box.execute("grep", {"pattern": FAKE, "path": "."}))
        assert FAKE not in r.text, r.text


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_real_sandbox_hides_variants():
    if not sandbox.available():
        raise AssertionError("bubblewrap assente: prova obbligatoria non eseguibile")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _tree(root)
        cmd = "cat .ENV .Env .ENV.LOCAL a/b/.ENV KEY.PEM 2>&1; grep -rh " + FAKE + " . 2>/dev/null; cat README.md"
        r = subprocess.run(sandbox.wrap(["bash", "-c", cmd], root, AgentIgnore(root)), capture_output=True, text=True,
                           timeout=60, cwd=root)
        assert FAKE not in r.stdout + r.stderr, r.stdout
        assert "normale" in r.stdout   # i file normali si leggono


def test_user_rules_case_follow_filesystem():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / ".agentignore").write_text("Segreti.txt\n")
        (root / "Segreti.txt").write_text(FAKE)
        (root / "segreti.txt").write_text("normale")
        g = AgentIgnore(root)
        if agentignore.case_insensitive_fs(root):
            print("  (cartella temporanea su filesystem case-insensitive: controllo solo la regola)")
            assert not g.check("segreti.txt").ok
            return
        assert not g.check("Segreti.txt").ok and g.check("segreti.txt").ok   # case-sensitive: sono due file diversi
        g._ci = True   # come su FAT/macOS/Windows: stesso file → bloccato con ogni maiuscola
        assert not g.check("segreti.txt").ok and not g.check("SEGRETI.TXT").ok


def test_case_insensitive_detection():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "Progetto"
        root.mkdir()
        expect = sys.platform in ("darwin", "win32", "cygwin") or os.path.exists(Path(d) / "pROGETTO")
        assert agentignore.case_insensitive_fs(root) == expect
        assert agentignore.case_insensitive_fs(Path("/")) in (False, True)   # nessun nome: nessun errore


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    ok = 0
    for t in tests_:
        try:
            t()
            ok += 1
            print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback
            print("  FAIL ", t.__name__)
            traceback.print_exc()
    print(f"test_fix103: {ok}/{len(tests_)} OK")
