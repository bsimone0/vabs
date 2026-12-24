"""
test_fix113 — credenziali di git invisibili nella gabbia. Home finta (HOME in una cartella temporanea) con credenziali
FINTE nei percorsi che git usa davvero (~/.git-credentials, ~/.config/git/credentials, $XDG_CONFIG_HOME/git/credentials,
`credential.helper store --file`, socket di `cache`, archivio GCM), anche con suffissi e symlink; si controlla dal VERO
dentro bubblewrap che restino illeggibili mentre la configurazione normale di git (nome, email, ignore) resta usabile.
Nessuna credenziale vera: HOME punta alla cartella temporanea per tutta la durata del test.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import salta_su_windows  # noqa: E402
__import__("tests")  # noqa: E402,F401
from vabs import sandbox  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402

FAKE = "CREDENZIALE_FINTA_113"
CRED = [".git-credentials", ".git-credentials.bak", ".git-credentials~", ".config/git/credentials",
        ".config/git/credentials.old", ".config/git/credentials.lock", ".gcm/store/git/https/esempio/utente.credential",
        ".git-credential-cache/socket-finto", "altrove/creds-store"]
OTHER_SECRETS = [".ssh/id_finto", ".netrc", ".config/gh/hosts.yml", ".aws/credentials", ".password-store/x.gpg"]


class FakeHome:
    def __init__(self, xdg: bool = False):
        self.xdg = xdg

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(os.path.realpath(self.tmp.name))
        self.home = self.base / "casa"
        for rel in CRED + OTHER_SECRETS:
            f = self.home / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f"https://utente:{FAKE}@example.invalid\n")
        (self.home / ".gitconfig").write_text(
            "[user]\n\tname = Finto\n\temail = finto@example.invalid\n"
            f"[credential]\n\thelper = store --file {self.home}/altrove/creds-store\n")
        g = self.home / ".config/git"
        (g / "config").write_text("[alias]\n\tst = status\n[core]\n\tabbrev = 9\n")
        (g / "ignore").write_text("*.ignorato\n")
        (g / "attributes").write_text("*.txt text\n")
        self.xdg_dir = self.base / "xdg"           # $XDG_CONFIG_HOME fuori dalla home: visibile con / in sola lettura
        (self.xdg_dir / "git").mkdir(parents=True)
        (self.xdg_dir / "git/credentials").write_text(f"https://u:{FAKE}@example.invalid\n")
        (self.xdg_dir / "git/credentials.1").write_text(f"https://u:{FAKE}@example.invalid\n")
        self.proj = self.home / "progetti/app"
        self.proj.mkdir(parents=True)
        (self.proj / "main.py").write_text("print('progetto-ok')\n")
        self.saved = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME", "VABS_SANDBOX_HOME_ALLOW")}
        os.environ["HOME"] = str(self.home)
        os.environ.pop("VABS_SANDBOX_HOME_ALLOW", None)
        if self.xdg:
            os.environ["XDG_CONFIG_HOME"] = str(self.xdg_dir)
        else:
            os.environ.pop("XDG_CONFIG_HOME", None)
        return self

    def __exit__(self, *a):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def run(self, cmd: str, root: Path | None = None, git_rw: bool = False) -> subprocess.CompletedProcess:
        root = root or self.proj
        return subprocess.run(sandbox.wrap(["bash", "-c", cmd], root, AgentIgnore(root), False, git_rw), capture_output=True,
                              text=True, timeout=60, cwd=root, env=dict(os.environ))


def _need_bwrap() -> None:
    if not sandbox.available():
        raise AssertionError("bubblewrap necessario (prova NON superata)")


def _cat_all(h: FakeHome, paths: list[str]) -> str:
    files = " ".join(f'"{p}"' for p in paths)
    return f'for f in {files}; do cat "$f" 2>/dev/null; done; grep -rs {FAKE} "$HOME" 2>/dev/null; true'


def _all_paths(h: FakeHome) -> list[str]:
    home = [str(h.home / p) for p in CRED + OTHER_SECRETS]
    if sys.platform == "darwin" and not h.xdg:   # fuori dalla home e non configurato: su Linux lo copre il /tmp privato,
        return home                              # sul Mac la lettura fuori dalla home è permessa (limite dichiarato)
    return home + [str(h.xdg_dir / "git/credentials"),
                                                              str(h.xdg_dir / "git/credentials.1")]


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_credenziali_illeggibili_home_privata():
    """1-3, 7: ~/.config/git/credentials, varianti con suffisso, ~/.git-credentials, store --file, GCM, cache, altri
    segreti: nulla di leggibile (progetto dentro la home → home privata)."""
    _need_bwrap()
    for xdg in (False, True):
        with FakeHome(xdg) as h:
            r = h.run(_cat_all(h, _all_paths(h)))
            assert FAKE not in r.stdout, (xdg, r.stdout)


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_credenziali_illeggibili_progetto_uguale_alla_home():
    """--dir ~ : la home intera è visibile, le credenziali sono coperte una per una (anche i suffissi)."""
    _need_bwrap()
    for xdg in (False, True):
        with FakeHome(xdg) as h:
            r = h.run(_cat_all(h, _all_paths(h)), root=h.home)
            assert FAKE not in r.stdout, (xdg, r.stdout)
            r = h.run("ls -A \"$HOME\"; cat main.py 2>/dev/null; cat progetti/app/main.py", root=h.home)
            assert "progetto-ok" in r.stdout and ".gitconfig" in r.stdout, r.stdout   # il resto resta usabile


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_configurazione_git_non_sensibile_resta_usabile():
    """4: nome, email, alias, ignore e attributes di git restano leggibili e usati da git nella gabbia."""
    _need_bwrap()
    with FakeHome() as h:
        mac = sys.platform == "darwin"   # lì la cartella ~/.config/git non si elenca: si leggono solo i file permessi
        r = h.run("git init -q . && git config user.name && git config user.email && git config alias.st && "
                  "git config core.abbrev && touch a.ignorato b.txt && git status --short --untracked-files=all && "
                  "git check-attr text b.txt" + ("" if mac else " && ls -A \"$HOME/.config/git\""), git_rw=mac)
        assert r.returncode == 0, (r.stdout, r.stderr)
        for s in ("Finto", "finto@example.invalid", "status", "9", "b.txt: text: set", *(() if mac else ("config", "ignore", "attributes"))):
            assert s in r.stdout, (s, r.stdout)
        assert "a.ignorato" not in r.stdout and "credentials" not in r.stdout, r.stdout


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_symlink_non_aggirano_la_protezione():
    """5: symlink dal progetto, symlink al posto del file e strumenti aggiunti a mano non portano alle credenziali."""
    _need_bwrap()
    with FakeHome() as h:
        os.symlink(h.home / ".config/git/credentials", h.proj / "link_cred")
        os.symlink(h.home / ".git-credentials.bak", h.proj / "link_cred2")
        os.symlink(h.home / ".config/git", h.proj / "link_gitdir")
        r = h.run("cat link_cred link_cred2 link_gitdir/credentials link_gitdir/credentials.old 2>/dev/null; true")
        assert FAKE not in r.stdout, r.stdout
        r = h.run(_cat_all(h, _all_paths(h)), root=h.home)
        assert FAKE not in r.stdout, r.stdout
        # ~/.config/git/config è un symlink verso le credenziali: non viene montato come strumento
        cfg = h.home / ".config/git/config"
        cfg.unlink()
        os.symlink(h.home / ".config/git/credentials", cfg)
        r = h.run('cat "$HOME/.config/git/config" 2>/dev/null; true')
        assert FAKE not in r.stdout, r.stdout
        # le credenziali sono un symlink verso un file fuori dalla home: si copre il file vero
        out = h.base / "fuori" / "creds"
        out.parent.mkdir()
        out.write_text(f"https://u:{FAKE}@example.invalid\n")
        (h.home / ".config/git/credentials").unlink()
        os.symlink(out, h.home / ".config/git/credentials")
        r = h.run(f'cat "$HOME/.config/git/credentials" "{out}" 2>/dev/null; true')
        assert FAKE not in r.stdout, r.stdout
        r = h.run(f'cat "$HOME/.config/git/credentials" "{out}" 2>/dev/null; true', root=h.home)
        assert FAKE not in r.stdout, r.stdout
    with FakeHome() as h:                           # aggiunte a mano: la cartella che le contiene resta fuori
        os.environ["VABS_SANDBOX_HOME_ALLOW"] = ".config/git:.config/git/credentials.old:.gcm"
        r = h.run(_cat_all(h, _all_paths(h)))
        assert FAKE not in r.stdout, r.stdout
        assert str(h.home / ".config/git") not in sandbox.home_tools(h.home)


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_git_fuori_dalla_gabbia_invariato():
    """6: fuori dalla gabbia git legge la sua configurazione e le credenziali come prima; nessun file toccato."""
    with FakeHome() as h:
        before = {p: (h.home / p).read_bytes() for p in CRED}
        env = dict(os.environ)
        out = subprocess.run(["git", "config", "--global", "user.email"], capture_output=True, text=True, env=env).stdout
        assert out.strip() == "finto@example.invalid"
        out = subprocess.run(["git", "config", "--global", "credential.helper"], capture_output=True, text=True,
                             env=env).stdout
        assert "store --file" in out
        if sandbox.available():
            sandbox.wrap(["true"], h.proj, AgentIgnore(h.proj))
            h.run("true")
            h.run("true", root=h.home)
        assert {p: (h.home / p).read_bytes() for p in CRED} == before    # i file veri non vengono mai toccati
        assert (h.home / ".gitconfig").read_text().startswith("[user]")


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_elenco_dei_percorsi():
    """I percorsi trovati: noti, suffissi, XDG, store --file, cache --socket; nessuna configurazione non sensibile."""
    with FakeHome(xdg=True) as h:
        (h.home / ".gitconfig").write_text(
            f"[credential]\n\thelper = store --file={h.home}/altrove/creds-store\n"
            f"[credential \"https://example.invalid\"]\n\thelper = cache --socket ~/sock-finto\n")
        (h.home / "sock-finto").write_text("x")
        found = {str(p) for p in sandbox.git_credential_paths(h.home)}
        for rel in CRED:
            if not rel.startswith((".gcm/", ".git-credential-cache/")):
                assert str(h.home / rel) in found, (rel, found)
        assert str(h.home / "sock-finto") in found
        assert str(h.xdg_dir / "git/credentials") in found and str(h.xdg_dir / "git/credentials.1") in found
        for rel in (".gitconfig", ".config/git/config", ".config/git/ignore", ".config/git/attributes"):
            assert str(h.home / rel) not in found
        for rel in (".gcm", ".git-credential-cache", ".config/git/credentials"):
            assert rel in sandbox.HOME_SECRETS
        assert ".config/git" not in sandbox.HOME_TOOLS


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
    print(f"test_fix113: {ok}/{len(tests_)} OK")
