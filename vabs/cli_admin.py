"""
vabs/cli_admin.py — Operazioni da riga di comando (senza interfaccia) e ESECUZIONE NON PRESIDIATA dei lavori programmati.

  --free · --free-confirm P..          stato "solo gratuito" / conferma di gratuità
  --history [attive|chiuse|...]        cronologia chat
  --job-add NOME --schedule S --job-prompt TESTO [--dir D --policy P --action A --fresh]      programma un lavoro · --jobs · --job-remove NOME · --run-job NOME (chiamato da systemd)
  --maintain [--apply] · --tune [--apply] · --history-rows
  --watch add|remove|list|check|summary [CARTELLA]
Codici di uscita: 0 ok · 2 lavoro sconosciuto/argomenti · 3 BLOCCATO dal FreeGuard · 4 tutti i provider falliti · 1 errore.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from . import kinds, oscompat, progress, scheduler, selfimprove, watcher
from .agent import Agent, UI
from .agentignore import AgentIgnore
from .commands import history_lines
from .freeguard import FreeGuard, FreeGuardLocked
from .sessions import SessionStore
from .tools import ToolBox

__all__ = ["run_admin", "run_job", "notify"]

EXIT_LOCKED = 3


def _notify(title: str, body: str, targets: list[str] | None = None, url: str = "/") -> None:
    """targets (G9b) = destinazioni scelte per il lavoro: "pc" = desktop, altri = id dei dispositivi fidati; None = ovunque."""
    from . import osservice   # notify-send su Linux, Centro notifiche su Mac, fumetto su Windows
    if targets is None or "pc" in targets:
        osservice.notify(title, body)
    from . import push   # anche sul telefono iscritto (notifiche push dell'app web), se ce n'è uno
    from .config import data_dir
    if targets is None:
        push.send_all(data_dir(), title, body, tag="job", url=url)
    elif only := {t for t in targets if t != "pc"}:
        if push.send_all(data_dir(), title, body, tag="job", only=only, url=url) == 0:
            # il telefono scelto non è iscritto (o l'iscrizione è scaduta): dirlo invece di tacere
            try:
                osservice.notify("Telefono non raggiunto",
                                 "La notifica non è arrivata al telefono: apri l'app e, nel pannello delle chat, tocca «Notifiche» per riattivarle.")
            except (OSError, subprocess.SubprocessError):
                pass


notify = _notify


class _LogUI(UI):
    """UI senza schermo per i lavori programmati: scrive su file."""
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = path.open("a", encoding="utf-8")
        self.f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")

    def text(self, delta: str) -> None:
        self.f.write(delta)

    def tool_start(self, name: str, args: dict[str, Any]) -> None:
        self.f.write(f"\n▸ {name} {str(args)[:160]}\n")

    def tool_end(self, name: str, result: Any) -> None:
        self.f.write(f"  {'✓' if result.ok else ('⊘' if result.refused else '✗')} {result.summary}\n")

    def notice(self, message: str) -> None:
        self.f.write(f"◆ {message}\n")

    def turn_end(self) -> None:
        self.f.flush()


async def run_job(name: str, router: Any, free: FreeGuard, san: Any, home: Path, data: Path) -> int:
    jobs = scheduler.JobStore(data)
    job = jobs.get(name)
    if job is None or not job.enabled:
        print(f"lavoro '{name}' sconosciuto o disattivato")
        return 2

    def notify(title: str, body: str) -> None:   # G9b: solo dove l'utente ha scelto (None = ovunque, lavori di prima)
        fn = globals()["notify"]
        url = f"/#job-{name}"   # toccando la notifica l'app mostra il risultato completo del lavoro
        fn(title, body, None, url) if job.notify is None else fn(title, body, job.notify, url)
    logdir = data / "jobs"
    logdir.mkdir(parents=True, exist_ok=True)
    lock = (logdir / f"{name}.lock").open("w")
    try:
        oscompat.lock_file(lock, blocking=False)
    except OSError:
        print("già in esecuzione: salto")
        return 0
    log = _LogUI(logdir / f"{name}.log")
    workdir = Path(job.directory).expanduser().resolve()
    try:
        bad = free.halted(force=True)
        if bad:   # nessun modello che si possa usare: il lavoro non parte
            log.text("BLOCCATO dal FreeGuard:\n" + free.format(bad) + "\n")
            notify(f"V.A.B.S · {name}: BLOCCATO", "Nessun modello si può usare finché non decidi. Apri V.A.B.S e usa /free.")
            return EXIT_LOCKED
        if job.action == "watch":
            rep = await watcher.acheck(watcher.WatchConfig(data), commit=True)
            log.text(rep.text + "\n")
            if rep.interesting:
                notify(f"V.A.B.S · {name}", san.redact(rep.text))
            return 0
        if job.action == "watchdog":   # autoriparazione sicura, senza LLM; i problemi rimasti → notifica
            from . import watchdog
            rep = await watchdog.run(router, free, data, home)
            log.text("\n".join(rep.lines()) + "\n")
            if rep.problems or rep.fixed:
                notify(f"V.A.B.S · {name}", san.redact("; ".join((rep.problems or rep.fixed)[:3]))
                       + (" — apri V.A.B.S e usa /ripara" if rep.problems else ""))
            return 0
        if job.action == "maintain":
            lines = await selfimprove.maintain(router, free, apply=False, data=data)
            log.text("\n".join(lines) + "\n")
            if any(x.startswith("✗") for x in lines):
                notify(f"V.A.B.S · {name}", "Alcuni modelli non rispondono: esegui /maintain.")
            return 0

        async def deny(title: str, detail: str) -> bool:
            log.text(f"⊘ RIFIUTATO (nessuno può confermare): {title}\n")
            return False

        toolbox = ToolBox(workdir, AgentIgnore(workdir), deny, mode="strict" if job.policy == "readonly" else "normal",
                          router=router, free=free, ask_secret=None, data=data, unattended=True)
        toolbox.kind = kinds.CODE if job.kind in ("", kinds.CODE) else kinds.CHAT   # nel dubbio i limiti restano
        toolbox.web_ok = True   # lavoro approvato dall'utente: leggere il web non chiede conferma
        store = SessionStore(data)
        loaded = store.load(job.session) if (job.session and not job.fresh) else None
        meta = loaded[0] if loaded else store.new(workdir, toolbox.mode, "smart", origin=f"job:{name}", title=f"[{name}] {job.prompt[:50]}")
        agent = Agent(router, toolbox, log, workdir, free=free, store=store, session=meta, unattended=True, pivot_log=home / "logs" / "agent_pivots.jsonl")
        if loaded:
            agent.restore(*loaded)
        job.session = meta.id
        jobs.update(job)
        store.mark_live(meta.id)
        try:
            await asyncio.wait_for(agent.run_turn(job.prompt), 1500)
        finally:
            store.release(meta.id)
        notify(f"V.A.B.S · {name}", san.redact(agent.last_reply.strip() or "completato"))
        return 0
    except FreeGuardLocked as e:
        log.text(str(e) + "\n")
        notify(f"V.A.B.S · {name}: BLOCCATO", "Nessun modello si può usare finché non decidi. Apri V.A.B.S e usa /free.")
        return EXIT_LOCKED
    except Exception as e:  # noqa: BLE001
        from .llm_router import AllProvidersFailed
        log.text(f"ERRORE {type(e).__name__}: {san.redact(str(e))[:400]}\n")
        notify(f"V.A.B.S · {name}: errore", san.redact(str(e))[:200])
        return 4 if isinstance(e, AllProvidersFailed) else 1
    finally:
        log.turn_end()
        lock.close()


async def run_admin(args: argparse.Namespace, router: Any, free: FreeGuard, san: Any, home: Path, data: Path) -> int | None:
    """None = nessuna operazione amministrativa richiesta: prosegui con la modalità interattiva."""
    jobs = scheduler.JobStore(data)
    if args.run_job:
        return await run_job(args.run_job, router, free, san, home, data)
    if args.free_confirm is not None or args.free:
        if args.free_confirm:
            known = {s.name for s, _ in router.active_providers()} | {"stt"}
            targets = sorted(v.subject for v in free.refresh() if v.code in ("NO_ATTESTATION", "ATTESTATION_EXPIRED")) if args.free_confirm == ["all"] else args.free_confirm
            bad = [t for t in targets if t not in known]
            if bad:
                print(f"sconosciuti: {', '.join(bad)} (attivi: {', '.join(sorted(known))})")
                return 2
            for t in targets:
                free.attest(t)
            print(f"✓ confermato (valido {free.attest_days} giorni): {', '.join(targets)} — hai dichiarato che non c'è fatturazione/piano a pagamento.")
        else:
            await free.verify_live(0)
        free.refresh(force=True)
        print(free.report())
        return 3 if free.locked else 0
    if args.history is not None:
        st = {"attive": "attiva", "chiuse": "chiusa", "programmate": "programmata"}.get(args.history or "")
        print("\n".join(history_lines(SessionStore(data), jobs.names(), st)))
        return 0
    if args.jobs:
        nxt = scheduler.next_runs()
        for j in jobs.all():
            print(scheduler.describe(j) + (f"   prossima: {nxt[j.name]}" if j.name in nxt else ""))
        if not jobs.all():
            print("Nessun lavoro programmato.")
        return 0
    if args.job_add:
        try:
            job = scheduler.Job(args.job_add, args.schedule or "", args.job_prompt or "", args.dir if args.dir != "." else os.getcwd(),
                                args.action, args.policy, args.fresh)
            jobs.add(job)
            bad = free.halted()
            if bad:
                jobs.remove(job.name)
                print("✗ FreeGuard:\n" + free.format(bad))
                return EXIT_LOCKED
            print("\n".join(scheduler.install(job)))
        except ValueError as e:
            print(f"✗ {e}")
            return 2
        return 0
    if args.job_remove:
        ok = jobs.remove(args.job_remove)
        print("\n".join(scheduler.uninstall(args.job_remove)) if ok else "lavoro non trovato")
        return 0 if ok else 2
    if args.maintain:
        print("\n".join(await progress.with_status(progress.notice("maintain") or "", selfimprove.maintain(router, free, apply=args.apply, data=data))))
        return 0
    if args.tune:
        ev = selfimprove.read_events(router.log_path)
        new, notes = selfimprove.propose_order(ev, router.task_order, local=selfimprove.local_providers(router))
        print("\n".join(notes) or "Ancora pochi dati.")
        for t in new:
            if new[t] != router.task_order[t]:
                print(f"  {t}: {' > '.join(router.task_order[t])}  →  {' > '.join(new[t])}")
        if args.apply:
            selfimprove.apply_order(router.home, new)
            print("✓ salvato in providers.local.json")
        return 0
    if args.history_rows:
        rows = selfimprove.strategy_rows(home / "logs" / "agent_pivots.jsonl", router.log_path)
        out = home / "logs" / "strategie_proposte.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("| Data | Strategia | Perché è fallita | Sostituita da |\n|---|---|---|---|\n" + "\n".join(rows) + "\n", encoding="utf-8")
        print(f"{len(rows)} righe proposte per lo storico delle strategie scritte in {out}")
        return 0
    if args.watch:
        cfg = watcher.WatchConfig(data)
        action, path = args.watch[0], (args.watch[1] if len(args.watch) > 1 else None)
        if action == "add":
            print(f"✓ sorvegliata: {cfg.add(path or os.getcwd())}")
        elif action == "remove":
            print("✓ rimossa" if cfg.remove(path or os.getcwd()) else "non era sorvegliata")
        elif action == "list":
            print("\n".join(cfg.paths) or "nessuna cartella sorvegliata")
        elif action in ("check", "summary"):
            rep = await progress.with_status(progress.notice("watch", action) or "", watcher.acheck(cfg, commit=True))
            print(await watcher.summarize(router, rep.text) if action == "summary" and rep.interesting else rep.text)
            if args.notify and rep.interesting:
                notify("V.A.B.S: cambiamenti", san.redact(rep.text))
        else:
            print("uso: --watch add|remove|list|check|summary [CARTELLA]")
            return 2
        return 0
    return None

