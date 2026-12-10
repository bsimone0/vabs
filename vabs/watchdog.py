"""
vabs/watchdog.py — Autoriparazione di V.A.B.S (F3), senza LLM e senza costi.

Riparazioni SICURE fatte da sole:
  - provider gratuiti tutti in cooldown → cooldown azzerati (il router li rimette in pausa se servono davvero);
  - servizi systemd utente di V.A.B.S attivi all'installazione ma in stato «failed» → riavviati (vabs-web.socket, vabs-wake);
  - socket/cartelle temporanee del cervello rimasti da processi morti → eliminati.
Il resto (diagnostica in ERRORE) NON si ripara da solo: `/ripara` lo passa a Claude come richiesta normale (con i test,
sempre con ulimit/timeout, e i permessi Sì/No dell'utente); il lavoro programmato «watchdog» manda solo una notifica.
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

UNITS = ("vabs-web.socket", "vabs-wake.service")
TEST_CMD = ("source .venv/bin/activate && for t in tests/test_*.py; do n=$(basename $t .py); "
            "(ulimit -v 2000000; timeout -s KILL 120 python -m tests.$n | tail -1); done")


@dataclass
class Report:
    fixed: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = [f"✓ riparato: {x}" for x in self.fixed] + [f"✗ {x}" for x in self.problems] + [f"· {x}" for x in self.notes]
        return out or ["✓ tutto a posto: niente da riparare"]

    def claude_prompt(self, home: Path) -> str:
        """Richiesta per il cervello quando restano problemi (passa dai permessi Sì/No come ogni richiesta)."""
        return ("Autoriparazione di V.A.B.S: la diagnostica segnala questi problemi che le riparazioni automatiche non hanno "
                "risolto:\n- " + "\n- ".join(self.problems) + f"\n\nIl codice di V.A.B.S è in {home}. Trova la causa (delega la "
                "lettura dei log e del codice ai modelli gratuiti), proponi la correzione più piccola, applicala e verifica con "
                f"i test SEMPRE limitati in memoria e tempo: `cd {home} && {TEST_CMD}`. Niente .env, niente sudo, niente push. "
                "Se il problema è di configurazione (chiavi, account, rete) non toccare il codice: spiega all'utente cosa fare.")


def _systemctl(args: list[str], run: Callable[..., Any] = subprocess.run) -> str:
    try:
        r = run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=15)
        return (r.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def fix_router(router: Any, rep: Report) -> None:
    rows = router.status() if router is not None else []
    alive = [r for r in rows if not str(r.get("state", "")).startswith("disattivato")]
    if alive and all(str(r.get("state", "")).startswith("cooldown") for r in alive):
        n = router.reset_cooldowns()
        rep.fixed.append(f"tutti i provider gratuiti erano in pausa: azzerati {n} cooldown")
    elif rows and not alive:
        rep.problems.append("tutti i modelli gratuiti risultano disattivati (/maintain per i sostituti)")


def fix_units(rep: Report, run: Callable[..., Any] = subprocess.run) -> None:
    if not shutil.which("systemctl"):
        return
    for unit in UNITS:
        if _systemctl(["is-enabled", unit], run) != "enabled":
            continue   # spento per scelta dell'utente: non si riaccende
        if _systemctl(["is-failed", unit], run) == "failed":
            _systemctl(["reset-failed", unit], run)
            _systemctl(["restart", unit], run)
            if _systemctl(["is-failed", unit], run) == "failed":
                rep.problems.append(f"servizio {unit} in errore anche dopo il riavvio (journalctl --user -u {unit})")
            else:
                rep.fixed.append(f"servizio {unit} era in errore: riavviato")


def clean_core_sockets(rep: Report, tmp: str | None = None, max_age: float = 86400) -> None:
    now = time.time()
    n = 0
    for d in glob.glob(os.path.join(tmp or tempfile.gettempdir(), "vabs-core-*")):
        try:
            if now - os.path.getmtime(d) > max_age:
                shutil.rmtree(d)
                n += 1
        except OSError:
            continue
    if n:
        rep.fixed.append(f"eliminate {n} cartelle temporanee del cervello rimaste da processi chiusi")


async def run(router: Any, free: Any, data: Path, home: Path, sysrun: Callable[..., Any] = subprocess.run,
              tmp: str | None = None) -> Report:
    from . import diagnostics
    rep = Report()
    fix_router(router, rep)
    fix_units(rep, sysrun)
    clean_core_sockets(rep, tmp)
    try:
        checks = await diagnostics.run_all(router, free, data, live=False)
    except Exception as e:  # noqa: BLE001 — una diagnostica rotta è essa stessa un problema da riparare
        rep.problems.append(f"la diagnostica stessa si è rotta: {type(e).__name__}: {str(e)[:200]}")
        return rep
    for c in checks:
        if c.level == diagnostics.ERR:
            rep.problems.append(f"{c.area}: {c.msg}" + (f" (suggerimento: {c.fix})" if c.fix else ""))
        elif c.level == diagnostics.WARN:
            rep.notes.append(f"{c.area}: {c.msg}")
    return rep
