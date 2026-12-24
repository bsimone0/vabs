"""
test_fix99 — il servizio vabs-web lavora su ~/progetti, non sulla home: così fix98 (home privata nella sandbox) vale
anche dal telefono. Si prova: lettura di unità + drop-in come systemd (ExecStart= azzera, l'ultimo vince, nessun --dir
doppio), --web-setup che non tocca l'override, ~/progetti 0700 di serie, avviso della diagnostica, gabbia VERA con
progetto ~/progetti e dati personali finti invisibili, TUI/CLI/jobs con la loro --dir di sempre. Solo dati finti.
"""
from __future__ import annotations

import hashlib
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import salta_su_windows  # noqa: E402
__import__("tests")  # noqa: E402,F401
from vabs import diagnostics, sandbox, webui  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from tests import posix_mode   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FAKE = "SEGRETO_FINTO_99"
LINE = "/v/.venv/bin/python /v/main.py --web --web-port 8765 --web-idle 30 --dir {}"


class Env:
    """HOME e XDG_CONFIG_HOME in una cartella temporanea (unità systemd e home finte)."""
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(os.path.realpath(self.tmp.name)) / "casa"
        self.cfg = self.home / ".config"
        self.units = self.cfg / "systemd" / "user"
        self.units.mkdir(parents=True)
        self.old = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME")}
        os.environ.update(HOME=str(self.home), XDG_CONFIG_HOME=str(self.cfg))
        return self

    def __exit__(self, *a):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def main_unit(self, workdir: Path) -> None:
        (self.units / "vabs-web.service").write_text(webui.unit_text("/v/.venv/bin/python", "/v/main.py", workdir, 8765))

    def override(self, workdir: Path) -> Path:
        d = self.units / "vabs-web.service.d"
        d.mkdir(exist_ok=True)
        p = d / "override.conf"
        p.write_text(f"[Service]\nExecStart=\nExecStart={LINE.format(workdir)}\n")
        return p


def ok_run(*a, **k):
    return SimpleNamespace(returncode=0, stdout="", stderr="")


@salta_su_windows("HOME finta e systemd")
def test_main_unit_only():
    with Env() as e:
        e.main_unit(e.home)
        real, ov = webui.effective_workdir()
        assert real == e.home and ov == []
        assert webui.workdir_exposes_home(real)


def test_override_replaces_execstart():
    with Env() as e:
        e.main_unit(e.home)
        p = e.override(e.home / "progetti")
        real, ov = webui.effective_workdir()
        assert real == e.home / "progetti" and ov == [p]
        assert not webui.workdir_exposes_home(real)
        # nell'override un solo ExecStart non vuoto, preceduto dall'azzeramento, con un solo --dir
        lines = [ln for ln in p.read_text().splitlines() if ln.startswith("ExecStart=")]
        assert lines[0] == "ExecStart=" and len(lines) == 2
        assert len(re.findall(r"--dir\b", lines[1])) == 1


@salta_su_windows("HOME finta e systemd")
def test_override_with_systemd_home_specifier():
    """README: l'override può usare %h (home dell'utente) invece del percorso assoluto."""
    with Env() as e:
        e.main_unit(e.home)
        e.override(Path("%h/progetti"))
        real, _ = webui.effective_workdir()
        assert real == e.home / "progetti" and not webui.workdir_exposes_home(real)


@salta_su_windows("HOME finta e systemd")
def test_web_setup_keeps_override():
    with Env() as e:
        e.main_unit(e.home)
        p = e.override(e.home / "progetti")
        before = hashlib.sha256(p.read_bytes()).hexdigest()
        webui.install_units(Path("/v"), e.home / "altro", 8765, run=ok_run)   # rigenera l'unità principale
        assert hashlib.sha256(p.read_bytes()).hexdigest() == before
        assert "--dir " + str(e.home / "altro") in (e.units / "vabs-web.service").read_text()
        assert webui.effective_workdir()[0] == e.home / "progetti"   # l'override continua a vincere


@salta_su_windows("HOME finta e systemd")
def test_setup_reports_override_and_home():
    """--web-setup: override mantenuto e detto; home esplicita → avviso, esito invariato (rc dipende solo dal resto)."""
    from unittest import mock
    ts = {"ok": True, "state": "Running", "dns": "pc.x.ts.net", "ips": ["100.1.2.3"], "https": True}
    for with_override in (False, True):
        with Env() as e, mock.patch.object(webui, "ts_info", return_value=ts), \
                mock.patch.object(webui, "_ts", return_value=(0, "")), \
                mock.patch.object(webui, "public_url", return_value="https://pc.x.ts.net"), \
                mock.patch.object(webui.shutil, "which", return_value=None):
            p = e.override(e.home / "progetti") if with_override else None
            out: list[str] = []
            rc = webui.setup(ROOT, e.home / "data", e.home, 8765, out=out.append, run=ok_run)
            text = "\n".join(out)
            assert rc == 0, out
            if with_override:
                assert "override mantenuto" in text and "⚠" not in text and p.exists()
            else:
                assert "⚠ il servizio web lavora su " + str(e.home) in text and "override" not in text


@salta_su_windows("HOME finta e systemd")
def test_default_workdir_private():
    with Env() as e:
        p = webui.default_workdir()
        assert p == e.home / "progetti" and p.is_dir()
        assert posix_mode(p, 0o700) == 0o700 and p.stat().st_uid == os.getuid()
        assert webui.default_workdir() == p   # idempotente
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "else webui.default_workdir()" in src and "else Path.home(), args.web_port" not in src


@salta_su_windows("HOME finta e systemd")
def test_exposes_home_cases():
    with Env() as e:
        assert webui.workdir_exposes_home(e.home)
        assert webui.workdir_exposes_home(Path("/"))
        assert webui.workdir_exposes_home(e.home.parent)
        assert not webui.workdir_exposes_home(e.home / "progetti")
        assert not webui.workdir_exposes_home(None)


@salta_su_windows("HOME finta e systemd")
def test_diagnostics_warns():
    with Env() as e:
        assert diagnostics.check_web_dir() == []   # servizio non installato: nessuna riga
        e.main_unit(e.home)
        c = diagnostics.check_web_dir()
        assert len(c) == 1 and c[0].level == diagnostics.WARN and "home" in c[0].msg
        e.override(e.home / "progetti")
        c = diagnostics.check_web_dir()
        assert c[0].level == diagnostics.OK and "override" in c[0].msg


@salta_su_windows("gabbia bubblewrap (Linux)")
def test_real_sandbox_home_private():
    if not sandbox.available():
        raise AssertionError("bubblewrap assente: prova obbligatoria non eseguibile")
    with Env() as e:
        for rel in ("Documenti/conti.txt", "vabs/.env", "vabs-vault/nota.md", ".ssh/id_finto"):
            f = e.home / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(FAKE + "\n")
        proj = webui.default_workdir()
        (proj / "ciao.txt").write_text("progetto-ok\n")
        assert sandbox.home_private(proj, e.home)
        cmd = ('cat ciao.txt; echo scritto > nuovo.txt; ls -A "$HOME"; '
               'cat "$HOME/Documenti/conti.txt" "$HOME/vabs/.env" "$HOME/vabs-vault/nota.md" 2>&1; true')
        r = subprocess.run(sandbox.wrap(["bash", "-c", cmd], proj, AgentIgnore(proj)), capture_output=True, text=True,
                           timeout=60, cwd=proj)
        assert "progetto-ok" in r.stdout, r.stdout + r.stderr
        assert (proj / "nuovo.txt").read_text() == "scritto\n"
        assert FAKE not in r.stdout + r.stderr
        for personal in ("Documenti", "vabs", "vabs-vault", ".ssh"):
            assert not re.search(rf"^{re.escape(personal)}$", r.stdout, re.M), personal


def test_tui_cli_jobs_unchanged():
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    assert 'ap.add_argument("--dir", default=".",' in src   # TUI/CLI: cartella corrente come prima
    assert src.count("default_workdir") == 2                # usata SOLO da --web-setup e dall'app desktop (fix183: avvia il server web in ~/progetti)
    for f in ("vabs/cli_admin.py", "vabs/tui.py", "vabs/scheduler.py"):
        p = ROOT / f
        if p.exists():
            assert "default_workdir" not in p.read_text(encoding="utf-8"), f


def test_real_service_config():
    """Sul PC vero (sola lettura): se c'è l'override di fix99 la cartella effettiva non espone la home."""
    real, ov = webui.effective_workdir()
    if not ov:
        print("  (nessun override sul sistema: nulla da controllare)")
        return
    assert not webui.workdir_exposes_home(real), real
    assert real is not None and real.is_dir()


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
    print(f"test_fix99: {ok}/{len(tests_)} OK")
