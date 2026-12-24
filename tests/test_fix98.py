"""
test_fix98 — audit finale V1: la gabbia non legge più la home. Home finta (HOME in una cartella temporanea) con
segreti finti in cartelle personali; si controlla dal VERO dentro bubblewrap che restino invisibili, che progetto e
strumenti di sviluppo funzionino, che i symlink non portino fuori e che /tmp resti privato. Solo dati finti.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import salta_su_windows  # noqa: E402
__import__("tests")  # noqa: E402,F401
from vabs import sandbox  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402

FAKE = "SEGRETO_FINTO_98"
PERSONAL = ["Documenti/conti.txt", "Scaricati/x.txt", ".config/rclone/rclone.conf", ".claude/projects/p/t.jsonl",
            ".claude/history.jsonl", ".var/app/org.x/config/k.txt", "vabs-vault/nota.md", ".config/Code/state.txt",
            ".local/share/Trash/files/v.txt", ".ssh/id_finto", ".local/share/altro/dati.txt"]


class FakeHome:
    """HOME → cartella temporanea con dati personali finti, uno strumento in ~/.local/bin e un progetto."""
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(os.path.realpath(self.tmp.name)) / "casa"
        for rel in PERSONAL:
            f = self.home / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(FAKE + "\n")
        tool = self.home / ".local/bin/strumento-finto"
        tool.parent.mkdir(parents=True)
        tool.write_text("#!/bin/sh\necho strumento-ok\n")
        tool.chmod(0o755)
        (self.home / ".gitconfig").write_text("[user]\n\tname = Finto\n\temail = finto@example.invalid\n")
        self.proj = self.home / "progetti/app"
        self.proj.mkdir(parents=True)
        (self.proj / "main.py").write_text("print('progetto-ok')\n")
        self.old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        return self

    def __exit__(self, *a):
        if self.old is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.old
        self.tmp.cleanup()

    def run(self, cmd: str, root: Path | None = None) -> subprocess.CompletedProcess:
        root = root or self.proj
        env = {**os.environ, "PATH": f"{self.home}/.local/bin:" + os.environ.get("PATH", "")}
        return subprocess.run(sandbox.wrap(["bash", "-c", cmd], root, AgentIgnore(root)), capture_output=True,
                              text=True, timeout=60, cwd=root, env=env)


def _need_bwrap() -> bool:
    if not sandbox.available():
        print("  (bubblewrap assente: prova saltata, NON superata)")
        return False
    return True


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_home_privata_niente_dati_personali():
    with FakeHome() as h:
        if not _need_bwrap():
            raise AssertionError("bubblewrap necessario")
        r = h.run(f'grep -rs {FAKE} "$HOME" ; ls -A "$HOME"; for f in {" ".join(chr(34) + "$HOME/" + p + chr(34) for p in PERSONAL)}; do '
                  '[ -e "$f" ] && echo "VISIBILE $f"; done; true')
        assert FAKE not in r.stdout and "VISIBILE" not in r.stdout, r.stdout
        names = set(r.stdout.split())
        assert names <= {".local", ".gitconfig", "progetti"}, names        # solo strumenti e strada del progetto


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_progetto_e_strumenti_funzionano():
    with FakeHome() as h:
        r = h.run("python3 main.py && echo nuovo > scritto.txt && cat scritto.txt && strumento-finto && "
                  "git init -q . && git -c core.hooksPath=/dev/null config user.name && git status --short | head -3")
        assert r.returncode == 0, (r.stdout, r.stderr)
        for s in ("progetto-ok", "nuovo", "strumento-ok", "Finto"):
            assert s in r.stdout, (s, r.stdout, r.stderr)
        assert (h.proj / "scritto.txt").read_text() == "nuovo\n"           # la scrittura arriva al vero progetto
        r = h.run('echo x > "$HOME/.local/bin/strumento-finto" 2>/dev/null && echo SCRITTO || echo ro')
        assert "ro" in r.stdout and (h.home / ".local/bin/strumento-finto").read_text().startswith("#!/bin/sh")
        if shutil.which("node"):
            assert "8" in h.run("node -e 'console.log(4+4)'").stdout
        assert "ok" in h.run("python3 -c 'import json,sqlite3,venv; print(\"ok\")'").stdout


def test_symlink_non_escono():
    with FakeHome() as h:
        os.symlink(h.home / "Documenti", h.proj / "link_doc")
        os.symlink(h.home / ".config/rclone/rclone.conf", h.proj / "link_rclone")
        bad = h.home / ".local/bin/doc"            # symlink dentro uno strumento ammesso verso dati personali
        os.symlink(h.home / "Documenti", bad)
        r = h.run("cat link_doc/conti.txt link_rclone .local 2>/dev/null; cat \"$HOME/.local/bin/doc/conti.txt\" 2>/dev/null; "
                  "ls $HOME/.local/bin; true")
        assert FAKE not in r.stdout, r.stdout
        os.environ["VABS_SANDBOX_HOME_ALLOW"] = ".ssh:../casa:Documenti/../.config/rclone"
        try:                                       # neanche a mano: segreti noti e percorsi con «..» restano fuori
            r = h.run(f'grep -rs {FAKE} "$HOME"; ls -A "$HOME"; true')
            assert FAKE not in r.stdout and ".ssh" not in r.stdout, r.stdout
        finally:
            os.environ.pop("VABS_SANDBOX_HOME_ALLOW", None)
        ln = h.home / "lnk"                        # uno strumento elencato che è un symlink non entra
        os.symlink(h.home / "Documenti", ln)
        os.environ["VABS_SANDBOX_HOME_ALLOW"] = "lnk"
        try:
            r = h.run('cat "$HOME/lnk/conti.txt" 2>/dev/null; true')
            assert FAKE not in r.stdout, r.stdout
        finally:
            os.environ.pop("VABS_SANDBOX_HOME_ALLOW", None)


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_tmp_e_home_temporanea_restano_isolate():
    with FakeHome() as h:
        r = h.run('echo t > /tmp/fix98_probe && echo c > "$HOME/creato_in_gabbia" && cat /tmp/fix98_probe "$HOME/creato_in_gabbia"')
        assert r.returncode == 0 and "t" in r.stdout and "c" in r.stdout, (r.stdout, r.stderr)
        assert not Path("/tmp/fix98_probe").exists() and not (h.home / "creato_in_gabbia").exists()


def test_progetto_uguale_alla_home_limite_dichiarato():
    """--dir ~ : la home È il progetto. Non si può rendere privata: restano le coperture dei segreti noti."""
    with FakeHome() as h:
        assert not sandbox.home_private(h.home, h.home)
        assert sandbox.home_private(h.proj, h.home)
        r = h.run('cat "$HOME/.ssh/id_finto" 2>/dev/null; true', root=h.home)
        assert FAKE not in r.stdout, r.stdout


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_home_reale_non_leggibile():
    """Con la HOME vera (sola lettura: si confrontano solo i NOMI visibili, mai i contenuti)."""
    if not _need_bwrap():
        raise AssertionError("bubblewrap necessario")
    home = Path(os.path.realpath(Path.home()))
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        if home in Path(os.path.realpath(root)).parents:   # scelta indipendente dal codice sotto prova
            print("  (progetto temporaneo dentro la home: prova non applicabile)")
            return
        r = subprocess.run(sandbox.wrap(["bash", "-c", 'ls -A "$HOME"'], root, AgentIgnore(root)), capture_output=True,
                           text=True, timeout=60, cwd=root)
        seen = set(r.stdout.split())
        allowed = {Path(t).relative_to(home).parts[0] for t in sandbox.home_tools(home)}
        assert seen <= allowed, seen - allowed
        for personal in ("Documenti", "Scaricati", "Documents", "Downloads", "vabs-vault", ".var", "snap", ".claude", ".ssh"):
            assert personal not in seen, personal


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
    print(f"test_fix98: {ok}/{len(tests_)} OK")
