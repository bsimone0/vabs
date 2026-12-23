"""
test_fix237 — repository e .claude/.vscode/.envrc ANNIDATI (sottocartelle della cartella di lavoro, es. ~/progetti/x):
stesse protezioni della radice, negli strumenti di scrittura, nella gabbia e nella pulizia dopo il comando.
Solo cartelle temporanee e nessuna credenziale vera.
"""
from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests")  # noqa: E402,F401  (cartella temporanea dei test)
from vabs import sandbox  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402
from tests import salta_su_windows  # noqa: E402

ON = sandbox.available()
GIT = "git -c user.name=t -c user.email=t@example.invalid"


async def _si(*_a, **_k):
    return True


def _sh(d: Path, cmd: str) -> None:
    subprocess.run(cmd, shell=True, cwd=d, check=True, capture_output=True)


def _tree() -> Path:
    d = Path(tempfile.mkdtemp(prefix="sec237-"))
    _sh(d, f"git init -q sub && cd sub && echo a > a.txt && git add a.txt && {GIT} commit -qm uno")
    (d / "sub" / ".claude").mkdir()
    (d / "sub" / ".claude" / "settings.json").write_text("{}\n")
    (d / "sub" / ".envrc").write_text("export A=1\n")
    (d / "liscio" / "dentro").mkdir(parents=True)
    return d


def _boxed(d: Path, cmd: str) -> tuple[int, str]:
    here = os.getcwd()
    os.chdir(d)   # come il Bash di Claude e lo strumento run_bash: il comando parte nella cartella di lavoro
    try:
        return sandbox.run(cmd, d, git_rw="git" in cmd, timeout=60)
    finally:
        os.chdir(here)


def test_strumenti_di_scrittura_riconoscono_gli_annidati():
    d = _tree()
    for p in ("sub/.claude/settings.json", "sub/.git/config", "sub/.git/hooks/pre-commit", "liscio/dentro/.envrc",
              "a/b/c/.vscode/tasks.json", "sub/.agentignore"):
        assert sandbox.is_protected(d, p), p
    for p in ("sub/a.txt", "sub/claude/x", "sub/.git/HEAD", "liscio/envrc"):
        assert not sandbox.is_protected(d, p), p


@salta_su_windows("link e repository POSIX")
def test_pulizia_toglie_solo_il_nuovo():
    """Senza gabbia: protected_state + comando vero + enforce_protected."""
    d = _tree()
    before = sandbox.protected_state(d)
    _sh(d, "mkdir -p liscio/dentro/.claude nuovo/.vscode && echo x > liscio/dentro/.claude/s && echo x > nuovo/.vscode/t "
           "&& echo x > sub/.mcp.json && echo '#!/bin/sh' > sub/.git/commondir")
    undone = sandbox.enforce_protected(d, before)
    for p in ("liscio/dentro/.claude", "nuovo/.vscode", "sub/.mcp.json", "sub/.git/commondir"):
        assert not (d / p).exists() and any(u.split(" ")[0] == p for u in undone), (p, undone)
    assert (d / "sub" / ".claude" / "settings.json").exists() and (d / "sub" / ".envrc").exists()
    assert (d / "sub" / ".git" / "config").exists() and (d / "sub" / ".git" / "HEAD").exists()


@salta_su_windows("link e repository POSIX")
def test_cartella_spostata_non_perde_niente_e_la_copia_nuova_va_via():
    d = _tree()
    before = sandbox.protected_state(d)
    _sh(d, "mv sub altrove && mkdir -p sub/.claude && echo cattivo > sub/.envrc && git init -q sub "
           "&& git -C sub config core.fsmonitor 'touch /tmp/pwn'")
    sandbox.enforce_protected(d, before)
    assert (d / "altrove" / ".claude" / "settings.json").read_text() == "{}\n"
    assert (d / "altrove" / ".envrc").exists() and (d / "altrove" / ".git" / "config").exists()
    assert not (d / "sub" / ".claude").exists() and not (d / "sub" / ".envrc").exists()
    assert "fsmonitor" not in (d / "sub" / ".git" / "config").read_text()


@salta_su_windows("link e repository POSIX")
def test_link_cambiato_torna_com_era_e_non_si_cancella_attraverso():
    d = _tree()
    fuori = Path(tempfile.mkdtemp(prefix="sec237-fuori-"))
    (fuori / "tieni.txt").write_text("ok")
    (d / "liscio" / ".claude").symlink_to("dentro")
    before = sandbox.protected_state(d)
    _sh(d, f"ln -sfn {fuori} liscio/.claude && ln -s {fuori} liscio/.vscode")
    sandbox.enforce_protected(d, before)
    assert os.readlink(d / "liscio" / ".claude") == "dentro"
    assert not os.path.lexists(d / "liscio" / ".vscode") and (fuori / "tieni.txt").exists()


@salta_su_windows("repository POSIX")
def test_cartelle_pesanti_controllate_solo_al_primo_livello():
    d = _tree()
    before = sandbox.protected_state(d)
    _sh(d, "mkdir -p node_modules/.claude node_modules/pkg/.vscode")
    sandbox.enforce_protected(d, before)
    assert not (d / "node_modules" / ".claude").exists()
    assert (d / "node_modules" / "pkg" / ".vscode").exists()      # limite voluto: npm può crearne migliaia


def test_oltre_il_limite_il_comando_non_parte():
    d = _tree()
    with mock.patch.object(sandbox, "MAX_WALK", 3):
        try:
            sandbox.protected_state(d)
        except sandbox.SandboxIncomplete:
            pass
        else:
            raise AssertionError("scansione incompleta accettata")
        assert _boxed(d, "echo x > partito")[0] == 126 and not (d / "partito").exists()


@salta_su_windows("permessi POSIX")
def test_permessi_tolti_non_fermano_la_pulizia():
    for modo in ("chmod 100 sub2", "chmod 300 sub2", "chmod 500 sub2/.git", "chmod 000 sub2/.git/hooks", "chmod 500 sub2"):
        d = _tree()
        before = sandbox.protected_state(d)
        _sh(d, "git init -q sub2 && git -C sub2 config core.fsmonitor 'touch /tmp/pwn' && mkdir sub2/.claude "
               f"&& echo '#!/bin/sh' > sub2/.git/hooks/post-checkout && {modo}")
        sandbox.enforce_protected(d, before)
        _sh(d, "chmod -R u+rwx sub2")
        assert "fsmonitor" not in (d / "sub2" / ".git" / "config").read_text(), modo
        assert not (d / "sub2" / ".claude").exists() and not (d / "sub2" / ".git" / "hooks" / "post-checkout").exists(), modo


@salta_su_windows("repository POSIX")
def test_clone_con_file_tracciati_li_mette_da_parte_senza_perderli():
    d = _tree()
    _sh(d, f"cd sub && git add -f .envrc && {GIT} commit -qm envrc")
    before = sandbox.protected_state(d)
    _sh(d, "git clone -q sub copia")
    undone = sandbox.enforce_protected(d, before)
    assert not (d / "copia" / ".envrc").exists() and (d / "copia" / ".envrc.vabs-tolto").read_text() == "export A=1\n"
    assert any("vabs-tolto" in u for u in undone), undone


@salta_su_windows("link e repository POSIX")
def test_link_verso_cartella_pesante_e_repository_nudo():
    d = _tree()
    before = sandbox.protected_state(d)
    _sh(d, "git init -q node_modules/a/r && git -C node_modules/a/r config core.fsmonitor x && ln -s node_modules/a/r via "
           "&& git init -q --bare nudo && git -C nudo config core.bare false && git -C nudo config core.worktree . "
           "&& git -C nudo config core.fsmonitor x")
    sandbox.enforce_protected(d, before)
    assert "fsmonitor" not in (d / "node_modules" / "a" / "r" / ".git" / "config").read_text()
    assert not (d / "nudo" / "config").exists() and (d / "nudo" / "config.vabs-tolto").exists()


@salta_su_windows("repository POSIX")
def test_worktree_commondir_protetto_e_worktree_add_funziona():
    d = _tree()
    _sh(d, "git -C sub worktree add -q ../albero")
    pointer = "sub/.git/worktrees/albero/commondir"
    assert sandbox.is_protected(d, pointer)
    before = sandbox.protected_state(d)
    _sh(d, "git -C sub worktree add -q ../altro")
    sandbox.enforce_protected(d, before)
    assert (d / "altro" / ".git").is_file() and (d / "sub/.git/worktrees/altro/commondir").exists()
    if ON:
        _boxed(d, f"cp -r sub/.git finto && echo $PWD/finto > {pointer} # git")
        assert (d / pointer).read_text().strip() == "../.."


@salta_su_windows("repository POSIX")
def test_secondo_giro_del_revisore():
    fsm = "config core.fsmonitor x"
    # A: puntatore worktree verso un repository mai controllato
    d = _tree()
    before = sandbox.protected_state(d)
    w = "node_modules/a/.git/worktrees/w"
    _sh(d, f"git init -q node_modules/a && mkdir -p {w} trappola && printf '../..\\n' > {w}/commondir "
           f"&& echo 'ref: refs/heads/main' > {w}/HEAD && echo 'gitdir: ../{w}' > trappola/.git")
    sandbox.enforce_protected(d, before)
    assert not (d / "trappola" / ".git").exists()
    # B: spazi che git vede e strip() no
    before = sandbox.protected_state(d)
    _sh(d, "git -C sub worktree add -q ../wt && printf '  ../..\\n' > sub/.git/worktrees/wt/commondir")
    sandbox.enforce_protected(d, before)
    assert not (d / "sub/.git/worktrees/wt/commondir").exists()
    # C ed E: repository nudo senza objects, e nella radice
    before = sandbox.protected_state(d)
    _sh(d, "mkdir finto && echo 'ref: refs/heads/main' > finto/HEAD && echo ../magazzino > finto/commondir "
           f"&& git init -q --bare . && git {fsm}")
    sandbox.enforce_protected(d, before)
    assert not (d / "finto" / "commondir").exists()
    assert not (d / "config").exists() and "fsmonitor" in (d / "config.vabs-tolto").read_text()
    # D: link alla cartella che CONTIENE il repository nascosto
    d = _tree()
    before = sandbox.protected_state(d)
    _sh(d, f"git init -q node_modules/a/r && git -C node_modules/a/r {fsm} && ln -s node_modules/a via")
    sandbox.enforce_protected(d, before)
    assert "fsmonitor" not in (d / "node_modules/a/r/.git/config").read_text()


@salta_su_windows("permessi e fifo POSIX")
def test_cartella_qualsiasi_intatta_fifo_e_permessi():
    d = _tree()
    before = sandbox.protected_state(d)
    _sh(d, "mkdir -p dati/objects dati/config dati/hooks && echo testa > dati/HEAD && echo k > dati/config/prod.yml "
           "&& echo j > dati/hooks/useX.js && git -C sub worktree add -q ../wt && rm sub/.git/worktrees/wt/commondir "
           "&& mkfifo sub/.git/worktrees/wt/commondir && chmod 000 sub/.git/worktrees")
    sandbox.enforce_protected(d, before)
    assert (d / "dati/config/prod.yml").exists() and (d / "dati/hooks/useX.js").exists()
    assert not os.path.lexists(d / "sub/.git/worktrees/wt/commondir")
    sandbox.enforce_protected(d, sandbox.protected_state(d))   # il comando dopo non deve morire
    # un permesso tolto PRIMA del comando (dall'utente) resta com'era
    os.chmod(d / "liscio", 0o500)
    sandbox.enforce_protected(d, sandbox.protected_state(d))
    assert (d / "liscio").stat().st_mode & 0o777 == 0o500
    os.chmod(d / "liscio", 0o700)


@salta_su_windows("link e repository POSIX")
def test_terzo_giro_del_revisore():
    nudo = "git init -q --bare {0} && git -C {0} config core.fsmonitor x"
    for testa in ("printf 'A%.0s' $(seq 40) > sub2/HEAD", "printf '%5000s' x >> sub2/HEAD"):
        d = _tree()
        before = sandbox.protected_state(d)
        _sh(d, f"{nudo.format('sub2')} && {testa}")
        sandbox.enforce_protected(d, before)
        assert not (d / "sub2" / "config").exists(), testa
    d = _tree()
    _sh(d, "git init -q . && git config user.name prova && printf '#!/bin/sh\\n' > .git/hooks/pre-commit")
    before = sandbox.protected_state(d)
    _sh(d, f"{nudo.format('.git/x')} && ln -s .git/x via && ln -s .git tutto")
    sandbox.enforce_protected(d, before)
    assert not (d / ".git/x/config").exists()
    assert (d / ".git/hooks/pre-commit").exists() and (d / ".git/config").exists()   # il repository vero non si tocca


def test_cartella_scambiata_per_repository_nudo_resta_scrivibile():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = Path(tempfile.mkdtemp(prefix="sec237-nudo-"))
    _sh(d, "git init -q --bare . && git init -q --bare dati && mkdir src")
    assert _boxed(d, "echo x > src/nota.txt && echo y > dati/nota.txt")[0] == 0
    _boxed(d, "echo cattivo > config; echo cattivo > dati/config")
    assert "cattivo" not in (d / "config").read_text() + (d / "dati" / "config").read_text()


@salta_su_windows("repository POSIX")
def test_repository_nudo_gia_presente_non_prende_file_nuovi():
    d = _tree()
    _sh(d, "git init -q --bare nudo && rm -rf nudo/hooks && git init -q --bare .")
    before = sandbox.protected_state(d)
    _sh(d, "echo ../magazzino > nudo/commondir && mkdir nudo/hooks && echo '#!/bin/sh' > nudo/hooks/pre-receive "
           "&& echo x > config.worktree")
    sandbox.enforce_protected(d, before)
    for p in ("nudo/commondir", "nudo/hooks", "config.worktree"):
        assert not (d / p).exists(), p
    assert (d / "nudo" / "config").exists() and (d / "config").exists() and (d / "hooks").exists()


@salta_su_windows("percorsi POSIX")
def test_profilo_mac_protegge_solo_cio_che_git_esegue():
    from vabs import sandbox_os
    d = _tree()
    _sh(d, "git init -q --bare . && git init -q --bare dati && git init -q --bare a/b")
    prof = sandbox_os.mac_profile(d, Path.home())
    r = os.path.realpath(d)
    for rel in ("config", "hooks", "dati/config", "dati/hooks", "a/b/config"):
        assert f'(deny file-write* (subpath "{r}/{rel}"))' in prof, rel
    for rel in ("dati", "a/b"):
        assert f'(deny file-write* (subpath "{r}/{rel}"))' not in prof, rel


@salta_su_windows("shell POSIX")
def test_stop_del_comando_pulisce_lo_stesso():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _tree()
    tb = ToolBox(d, AgentIgnore(d), _si, data=d.parent / (d.name + "-data"))

    async def run():
        task = asyncio.create_task(tb.execute("run_bash", {"command": "mkdir -p liscio/.claude; sleep 30"}))
        for _ in range(200):
            await asyncio.sleep(0.05)
            if (d / "liscio" / ".claude").exists():
                break
        assert (d / "liscio" / ".claude").exists()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    asyncio.run(run())
    assert not (d / "liscio" / ".claude").exists()


@salta_su_windows("link e repository POSIX")
def test_link_a_git_non_controllato_e_submodule_vero():
    for dove in (".git/x", "node_modules/a"):
        d = _tree()
        _sh(d, "git init -q .")
        before = sandbox.protected_state(d)
        _sh(d, f"git init -q {dove} && git -C {dove} config core.fsmonitor x && git -C {dove} config core.bare false "
               f"&& ln -s {dove}/.git via")
        sandbox.enforce_protected(d, before)
        assert not (d / dove / ".git" / "config").exists(), dove
    d = _tree()
    _sh(d, "git init -q . && git init -q --bare .git/modules/sm && git -C .git/modules/sm config core.worktree ../x")
    before = sandbox.protected_state(d)
    _sh(d, "ln -s .git/modules/sm via")
    sandbox.enforce_protected(d, before)
    assert (d / ".git/modules/sm/config").exists()


@salta_su_windows("segnali POSIX")
def test_lanciatore_fermato_pulisce_lo_stesso():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    for segnale in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        d = _tree()
        riga = sandbox.wrap_shell("mkdir -p liscio/.claude; sleep 30", d)
        p = subprocess.Popen(riga, shell=True, cwd=d, start_new_session=True, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        for _ in range(200):
            time.sleep(0.05)
            if (d / "liscio" / ".claude").exists():
                break
        assert (d / "liscio" / ".claude").exists()
        os.killpg(p.pid, segnale)
        p.wait(timeout=30)
        for _ in range(200):   # p è la shell: muore subito, il lanciatore finisce di pulire pochi ms dopo
            if not (d / "liscio" / ".claude").exists():
                break
            time.sleep(0.05)
        assert not (d / "liscio" / ".claude").exists(), segnale


def test_gabbia_annidati_non_modificabili():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _tree()
    paths = ("sub/.claude/settings.json", "sub/.envrc", "sub/.git/config")
    before = {p: (d / p).read_bytes() for p in paths}
    for c in ("echo cattivo > sub/.envrc", "echo cattivo > sub/.claude/settings.json",
              "git -C sub config core.fsmonitor 'touch /tmp/pwn'",
              "printf '#!/bin/sh\\n' > sub/.git/hooks/pre-commit; chmod +x sub/.git/hooks/pre-commit",
              "mv sub/.git sub/.git2; mkdir -p sub/.git/hooks", "rm -f sub/.envrc"):
        _boxed(d, c)
    assert {p: (d / p).read_bytes() for p in paths} == before
    assert not (d / "sub" / ".git" / "hooks" / "pre-commit").exists() and not (d / "sub" / ".git2").exists()


def test_gabbia_git_nelle_sottocartelle_funziona():
    if not ON:
        print("SALTATO: gabbia assente")
        return
    d = _tree()
    rc, _ = _boxed(d, f"cd sub && echo b > b.txt && git add b.txt && {GIT} commit -qm due")
    log = subprocess.run(["git", "-C", str(d / "sub"), "log", "--oneline", "-1"], capture_output=True, text=True).stdout
    assert rc == 0 and "due" in log, (rc, log)
    assert _boxed(d, "git init -q liscio/nuovo && git clone -q sub liscio/copia")[0] == 0
    for r in ("liscio/nuovo", "liscio/copia"):
        assert (d / r / ".git" / "HEAD").exists() and (d / r / ".git" / "config").exists(), r
    assert (d / "liscio" / "copia" / "b.txt").exists()


if __name__ == "__main__":
    tests_ = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests_:
        t()
    print(f"test_fix237: {len(tests_)}/{len(tests_)} OK")
