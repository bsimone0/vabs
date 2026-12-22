"""
Test fix17: autostart che apre sempre la TUI (anche se il lanciatore era stato generato da una versione vecchia) e
/diagnostica (--diagnostica [--live]). Esecuzione:   python -m tests.test_fix17      (niente rete: ci sono gli stub)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_step11 import GROQ_KEY, env, run  # noqa: E402  (installa gli stub di openai/httpx)

from vabs import autostart, diagnostics  # noqa: E402
from vabs.diagnostics import ERR, OK, WARN  # noqa: E402
from tests import come_linux   # noqa: E402
from tests import salta_su_windows, solo_linux   # noqa: E402

OLD_LAUNCHER = """#!/usr/bin/env bash
# Generato da ./vabs.sh --autostart on — apre V.A.B.S nella cartella di lavoro scelta.
cd '{wd}' || exit 1
{home}/vabs.sh
echo; read -r -p 'V.A.B.S terminato. Premi Invio per chiudere questa finestra… '
"""


def _fake_home(root: Path, textual_ok: bool) -> Path:
    """Progetto finto: python del venv che 'ha' o 'non ha' Textual, vabs.sh che stampa argomenti e VABS_UI."""
    home = root / "vabs agent"
    (home / ".venv" / "bin").mkdir(parents=True)
    py = home / ".venv" / "bin" / "python"
    py.write_text(f"#!/usr/bin/env bash\nexit {0 if textual_ok else 1}\n")
    js = home / "vabs.sh"
    js.write_text('#!/usr/bin/env bash\necho "AVVIO args=$* ui=$VABS_UI auto=$VABS_AUTOSTART pwd=$PWD"\n')
    for f in (py, js):
        f.chmod(0o755)
    return home


def _run_launcher(path: Path) -> str:
    r = subprocess.run(["bash", str(path)], input="\n\n\n", capture_output=True, text=True, timeout=20)
    return r.stdout + r.stderr


def _with_cfg(tmp: Path):
    return mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(tmp / "cfg")})


def _term(n: str):
    return "/usr/bin/" + n if n == "x-terminal-emulator" else None


# ---------------------------------------------------------------------- autostart
@solo_linux("lanciatore bash di Linux; macOS usa launchd (test_fix137)")
def test_launcher_always_starts_tui_and_is_valid_bash():
    tmp = Path(tempfile.mkdtemp())
    try:
        with _with_cfg(tmp), mock.patch.object(autostart.shutil, "which", _term):
            home, work, data = _fake_home(tmp, True), tmp / "mia cartella", tmp / "data"
            work.mkdir()
            assert autostart.enable(home, work, data)[0].startswith("✓")
            sh = data / "autostart.sh"
            txt = sh.read_text(encoding="utf-8")
            assert autostart.LAUNCHER_MARK in txt and "VABS_UI=tui" in txt and "vabs.sh' --tui\n" in txt
            assert subprocess.run(["bash", "-n", str(sh)]).returncode == 0
            out = _run_launcher(sh)
            assert "AVVIO args=--tui ui=tui auto=1" in out and f"pwd={work}" in out, out
            assert "Textual non è installato" not in out
            assert "Exec=x-terminal-emulator -e" in autostart.desktop_file().read_text(encoding="utf-8")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@salta_su_windows("lanciatore bash di Linux")
@come_linux
def test_launcher_fallback_without_textual_is_visible():
    tmp = Path(tempfile.mkdtemp())
    try:
        with _with_cfg(tmp), mock.patch.object(autostart.shutil, "which", _term):
            home, work, data = _fake_home(tmp, False), tmp / "w", tmp / "data"
            work.mkdir()
            autostart.enable(home, work, data)
            out = _run_launcher(data / "autostart.sh")
            assert "Textual non è installato" in out and "CLASSICA" in out and "pip" in out and "requirements.txt" in out, out
            assert "AVVIO args=--tui" in out, "dopo l'avviso parte comunque (con --tui: main.py mostra di nuovo il motivo)"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@come_linux
def test_stale_launcher_from_old_version_is_repaired_keeping_workdir():
    """Il bug reale: autostart.sh generato prima del fix16 (senza --tui) → si apriva l'interfaccia classica."""
    tmp = Path(tempfile.mkdtemp())
    try:
        with _with_cfg(tmp), mock.patch.object(autostart.shutil, "which", _term):
            home, work, data = _fake_home(tmp, True), tmp / "la mia cartella", tmp / "data"
            work.mkdir()
            autostart.enable(home, work, data)
            sh = data / "autostart.sh"
            sh.write_text(OLD_LAUNCHER.format(wd=work, home=home), encoding="utf-8")
            assert autostart.is_stale(sh)
            assert any("ATTENZIONE" in c.level for c in diagnostics.check_autostart(data))
            st = autostart.status(data, home)
            assert any("rigenerato" in ln for ln in st), st
            assert not autostart.is_stale(sh) and "--tui" in sh.read_text(encoding="utf-8")
            assert f"pwd={work}" in _run_launcher(sh), "la cartella di lavoro scelta resta quella"
            assert autostart.repair(home, data) is None, "seconda volta: niente da fare"
            autostart.disable(data)
            assert autostart.repair(home, data) is None and not sh.exists(), "autostart spento: non ricrea nulla"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_main_tui_fallback_is_not_limited_to_importerror():
    src = (Path(__file__).resolve().parent.parent / "main.py").read_text(encoding="utf-8")
    i = src.index("from vabs.tui import run_tui")
    block = src[i:i + 600]
    assert "except Exception" in block and "CLASSICA" in block and "autostart.repair(HERE, data)" in src


# ---------------------------------------------------------------------- diagnostica
def _slot(name, tag, model="m", cool=0.0, dead=False, client=None):
    s = types.SimpleNamespace(provider=types.SimpleNamespace(name=name), key_tag=tag, model=model, cooldown_until=cool,
                              dead=dead, dead_reason="404 modello rimosso" if dead else "", client=client)
    s.label = f"{name}/{model}"
    s.available = lambda now, s=s: not s.dead and now >= s.cooldown_until
    return s


def _router(slots, providers=("gemini", "groq")):
    san = types.SimpleNamespace(redact=lambda t: t.replace(GROQ_KEY, "[REDACTED]"))
    return types.SimpleNamespace(slots=slots, providers={p: None for p in providers}, config_errors=[], san=san)


def test_diag_keys_and_slots_levels():
    r = _router([_slot("groq", "groq#1"), _slot("groq", "groq#2")])
    k = diagnostics.check_keys(r)
    assert k[0].level == OK and "2 chiave" in k[0].msg and k[1].level == OK and "gemini" in k[1].msg
    none = diagnostics.check_keys(_router([]))[0]
    assert none.level == ERR and "facoltativi" not in none.msg
    now = time.monotonic()
    assert diagnostics.check_slots(r)[0].level == OK
    cooled = _router([_slot("groq", "groq#1", cool=now + 300)])
    c = diagnostics.check_slots(cooled)[0]
    assert c.level == ERR and "/quota riprova" in c.fix and "torna tra" in c.msg
    mixed = _router([_slot("groq", "groq#1"), _slot("gemini", "gemini#1", dead=True)])
    lv = [x.level for x in diagnostics.check_slots(mixed)]
    assert lv[0] == WARN and WARN in lv[1:]


def test_diag_tools_run_in_temp_dir_only():
    before = set(Path.cwd().iterdir())
    c = run(diagnostics.check_tools())
    assert c[0].level == OK, c[0].msg
    assert set(Path.cwd().iterdir()) == before


def test_diag_run_all_without_llm_and_never_prints_keys():
    with env() as e:
        calls = []
        for s in e.router.slots:
            s.client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(
                create=lambda **kw: calls.append(kw))))
        with _with_cfg(e.root):
            checks = run(diagnostics.run_all(e.router, e.free, e.data, live=False))
        txt = "\n".join(diagnostics.report(checks))
        assert not calls, "senza live nessuna chiamata LLM"
        assert GROQ_KEY not in txt
        areas = {c.area for c in checks}
        assert {"chiavi", "slot", "solo-gratis", "strumenti", "sessioni", "lavori", "autostart", "orchestratore", "RAM"} <= areas, areas
        assert "groq: 1 chiave" in txt and "autostart     spento" in txt.replace("✓ OK         ", "")
        free = next(c for c in checks if c.area == "solo-gratis")
        assert free.level == ERR and "/free" in free.fix, "qui groq non è confermato gratuito: deve risultare bloccato"
        assert diagnostics.exit_code(checks) == 2


def test_diag_live_ping_ok_and_errors_with_remedy_and_redaction():
    async def ok(**kw):
        assert kw["max_tokens"] <= 16
        return {"ok": 1}

    async def boom(**kw):
        raise RuntimeError(f"Error code: 429 rate limit for key {GROQ_KEY}")

    def cli(fn):
        return types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=fn)))

    r = _router([_slot("gemini", "gemini#1", client=cli(ok)), _slot("gemini", "gemini#1", model="altro", client=cli(boom)),
                 _slot("groq", "groq#1", client=cli(boom))])
    free = types.SimpleNamespace(locked=False)
    res = run(diagnostics.check_live(r, free))
    assert len(res) == 2, "un ping per chiave, non per modello"
    assert res[0].level == OK and res[1].level == WARN and "aspetta" in res[1].fix
    assert GROQ_KEY not in res[1].line() and "[REDACTED]" in res[1].line()
    assert run(diagnostics.check_live(r, types.SimpleNamespace(locked=True)))[0].msg.startswith("saltato")


def test_diagnostica_command_shared_by_both_interfaces():
    from vabs.commands import HELP_ROWS, Commands
    from vabs.orchestrator import Learner
    with env() as e, _with_cfg(e.root):
        ag = types.SimpleNamespace(learner=Learner(None))
        cm = Commands(ag, e.router, None, e.free, None, e.data, e.work)
        out = run(cm.run("/diagnostica", "")).text
        assert out.startswith("Diagnostica V.A.B.S") and "strumenti" in out and "ping" not in out.split("\n", 1)[1]
        assert run(cm.run("/diag", "")).text.startswith("Diagnostica")
        assert diagnostics.wants_live("live") and diagnostics.wants_live("--live") and not diagnostics.wants_live("")
        assert any(c.startswith("/diagnostica") for c, _ in HELP_ROWS)


def test_cli_flag_is_wired():
    src = (Path(__file__).resolve().parent.parent / "main.py").read_text(encoding="utf-8")
    assert '"--diagnostica"' in src and '"--live"' in src and "diagnostics.run_all(router, free, data, live=args.live)" in src
    assert src.index("if args.diagnostica") < src.index("if not router.has_providers"), "deve girare anche senza chiavi"


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f) and f.__module__ == __name__]
    fails = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
        except Exception:  # noqa: BLE001
            fails += 1
            print(f"  FAIL  {name}\n" + "".join("      " + l for l in traceback.format_exc().splitlines(True)))
    print(f"\n{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
