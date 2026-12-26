"""
vabs/scheduler.py — Chat/lavori programmati con i timer di systemd (utente): ogni giorno, ogni ora, all'accesso, ecc.
su macOS agenti launchd, su Windows Utilità di pianificazione (vabs/osservice.py); cal:<…> solo su Linux.

  jobs = JobStore(data_dir)
  jobs.add(Job(name="report", schedule="daily 09:00", prompt="riassumi i cambiamenti in ~/progetti", directory="~/progetti"))
  install(job)      scrive ~/.config/systemd/user/vabs-job-<nome>.{service,timer} e fa  systemctl --user enable --now
  remove(name)

SCHEDULE:  boot (o login) · hourly · daily [HH:MM] · weekly [lun..dom] [HH:MM] · every 30m|6h|2d · cal:<espressione OnCalendar>
           Persistent=true: se il PC era spento all'ora prevista, il lavoro parte alla prima accensione.
ACTION:    agent (default: esegue il prompt con l'agente) · maintain (controllo modelli) · watch (controllo file/sistema, senza LLM)
POLICY:    readonly (default: nessuna scrittura, nessun comando che non sia di sola lettura) · write (scrive nella cartella
           di lavoro; i comandi che richiederebbero conferma vengono RIFIUTATI: nessuno può rispondere y/N)
Ogni esecuzione passa prima dal FreeGuard: se qualcosa non è gratuito il lavoro NON parte (codice di uscita 3).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from .config import atomic_write, vabs_home

__all__ = ["Job", "JobStore", "parse_schedule", "unit_texts", "install", "uninstall", "NAME_RE", "UNIT_DIR"]

NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
UNIT_DIR = Path.home() / ".config" / "systemd" / "user"
DOW = {"lun": "Mon", "mar": "Tue", "mer": "Wed", "gio": "Thu", "ven": "Fri", "sab": "Sat", "dom": "Sun",
       "mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu", "fri": "Fri", "sat": "Sat", "sun": "Sun"}
ACTIONS = ("agent", "maintain", "watch", "watchdog")
POLICIES = ("readonly", "write")
_HHMM = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


@dataclass
class Job:
    name: str
    schedule: str
    prompt: str = ""
    directory: str = "~"
    action: str = "agent"
    policy: str = "readonly"
    fresh: bool = False            # True: ogni esecuzione parte da una chat nuova; False: continua la stessa chat
    enabled: bool = True
    session: str = ""              # id della chat del lavoro (compare in /history come "programmata")
    notify: list[str] | None = None   # G9b: dove arriva l'avviso ("pc" + id dispositivi fidati); None = ovunque (lavori di prima)
    kind: str = ""                 # "chat" = programmato da una Chat, gira con i suoi limiti; vuoto = Code


def parse_schedule(text: str) -> list[str]:
    """Testo libero -> righe [Timer] di systemd. Solleva ValueError."""
    t = " ".join(text.lower().split())
    if t in ("boot", "login", "avvio", "all'avvio", "all'accensione"):
        return ["OnStartupSec=90s"]
    if t == "hourly" or t == "ogni ora":
        return ["OnCalendar=hourly", "Persistent=true", "RandomizedDelaySec=60"]
    m = re.fullmatch(r"every (\d+)\s*([mhd])", t) or re.fullmatch(r"ogni (\d+)\s*([mhd])", t)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        if n < 1 or (unit == "m" and n < 15):
            raise ValueError("intervallo minimo: 15 minuti (le quote gratuite sono limitate)")
        return ["OnStartupSec=5min", f"OnUnitActiveSec={n}{'min' if unit == 'm' else unit}"]
    if t.startswith("cal:"):
        expr = text.strip()[4:].strip()
        if not expr or "\n" in expr:
            raise ValueError("espressione OnCalendar vuota")
        return [f"OnCalendar={expr}", "Persistent=true"]
    parts = t.split()
    if parts and parts[0] in ("daily", "ogni-giorno", "giornaliero"):
        hh = parts[1] if len(parts) > 1 else "09:00"
        mm = _HHMM.match(hh)
        if not mm or len(parts) > 2:
            raise ValueError("formato: daily HH:MM")
        return [f"OnCalendar=*-*-* {int(mm.group(1)):02d}:{mm.group(2)}:00", "Persistent=true", "RandomizedDelaySec=60"]
    if parts and parts[0] in ("weekly", "settimanale"):
        rest = parts[1:]
        day = "Mon"
        if rest and rest[0] in DOW:
            day, rest = DOW[rest[0]], rest[1:]
        hh = rest[0] if rest else "09:00"
        mm = _HHMM.match(hh)
        if not mm or len(rest) > 1:
            raise ValueError("formato: weekly [lun..dom] HH:MM")
        return [f"OnCalendar={day} *-*-* {int(mm.group(1)):02d}:{mm.group(2)}:00", "Persistent=true", "RandomizedDelaySec=60"]
    raise ValueError("schedule non riconosciuto: usa boot · hourly · daily HH:MM · weekly lun HH:MM · every 6h · cal:<OnCalendar>")


class JobStore:
    def __init__(self, data: str | Path) -> None:
        self.file = Path(data) / "jobs.json"

    def all(self) -> list[Job]:
        try:
            raw = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        out = []
        for d in raw if isinstance(raw, list) else []:
            try:
                out.append(Job(**d))
            except TypeError:
                continue
        return out

    def _save(self, jobs: list[Job]) -> None:
        # `kind` si scrive solo se serve: una versione di prima salta i lavori con campi che non conosce, e poi li perde
        rows = [{k: v for k, v in asdict(j).items() if k != "kind" or v} for j in jobs]
        atomic_write(self.file, json.dumps(rows, indent=1, ensure_ascii=False))

    def get(self, name: str) -> Job | None:
        return next((j for j in self.all() if j.name == name), None)

    def add(self, job: Job) -> Job:
        if not NAME_RE.match(job.name):
            raise ValueError("nome: minuscole, cifre e '-', 2-31 caratteri, deve iniziare con una lettera")
        if job.action not in ACTIONS or job.policy not in POLICIES:
            raise ValueError(f"action in {ACTIONS}, policy in {POLICIES}")
        if job.action == "agent" and not job.prompt.strip():
            raise ValueError("serve un prompt")
        parse_schedule(job.schedule)
        from . import osservice
        if osservice.current() != "linux":
            osservice.schedule_spec(job.schedule)   # cal:<…> esiste solo con systemd
        if not Path(job.directory).expanduser().is_dir():
            raise ValueError(f"cartella inesistente: {job.directory}")
        jobs = [j for j in self.all() if j.name != job.name]
        jobs.append(job)
        self._save(jobs)
        return job

    def remove(self, name: str) -> bool:
        jobs = self.all()
        kept = [j for j in jobs if j.name != name]
        if len(kept) == len(jobs):
            return False
        self._save(kept)
        return True

    def update(self, job: Job) -> None:
        self._save([job if j.name == job.name else j for j in self.all()])

    def names(self, enabled_only: bool = True) -> set[str]:
        return {j.name for j in self.all() if j.enabled or not enabled_only}


def _q(p: str | Path) -> str:
    s = str(p)
    return '"' + s.replace('"', '\\"') + '"' if re.search(r"\s", s) else s


def unit_texts(job: Job, python: str | None = None, main_py: str | Path | None = None) -> tuple[str, str]:
    python = python or sys.executable
    main_py = main_py or (vabs_home() / "main.py")
    workdir = Path(job.directory).expanduser().resolve()
    service = f"""[Unit]
Description=V.A.B.S - lavoro programmato '{job.name}'

[Service]
Type=oneshot
WorkingDirectory={_q(workdir)}
ExecStart={_q(python)} {_q(main_py)} --run-job {job.name}
Nice=10
TimeoutStartSec=1800
"""
    timer = "[Unit]\nDescription=V.A.B.S - timer '%s'\n\n[Timer]\n%s\n\n[Install]\nWantedBy=timers.target\n" % (
        job.name, "\n".join(parse_schedule(job.schedule)))
    return service, timer


def _systemctl(*args: str) -> tuple[bool, str]:
    if not shutil.which("systemctl"):
        return False, "systemctl non disponibile"
    r = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=30, check=False)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def _other_install(job: Job, activate: bool) -> list[str]:
    """macOS (launchd) e Windows (Utilità di pianificazione / Esecuzione automatica) al posto di systemd."""
    from . import osservice
    from .config import data_dir
    spec = osservice.schedule_spec(job.schedule)          # ValueError se l'orario non vale su questo sistema
    if not activate:
        return [f"lavoro '{job.name}' pronto ({osservice.current()}, non attivato)"]
    home = Path(vabs_home())
    argv = [osservice.python_for(home, windowless=True), str(home / "main.py"), "--run-job", job.name]
    ok, where = osservice.install(f"job-{job.name}", argv, Path(job.directory).expanduser(), data_dir(), spec)
    return [f"lavoro attivato: {where}"] if ok else [f"ATTENZIONE: attivazione non riuscita ({where[:300]})"]


def install(job: Job, unit_dir: Path | None = None, activate: bool = True) -> list[str]:
    from . import osservice
    if unit_dir is None and osservice.current() != "linux":
        return _other_install(job, activate)
    d = unit_dir or UNIT_DIR
    d.mkdir(parents=True, exist_ok=True)
    service, timer = unit_texts(job)
    (d / f"vabs-job-{job.name}.service").write_text(service, encoding="utf-8")
    (d / f"vabs-job-{job.name}.timer").write_text(timer, encoding="utf-8")
    msgs = [f"unità scritte in {d}"]
    if activate:
        ok1, e1 = _systemctl("daemon-reload")
        ok2, e2 = _systemctl("enable", "--now", f"vabs-job-{job.name}.timer")
        msgs.append("timer attivato" if ok1 and ok2 else f"ATTENZIONE: attivazione non riuscita ({e1 or e2}). Esegui: systemctl --user enable --now vabs-job-{job.name}.timer")
    return msgs


def uninstall(name: str, unit_dir: Path | None = None, activate: bool = True) -> list[str]:
    from . import osservice
    if unit_dir is None and osservice.current() != "linux":
        if activate:
            osservice.remove(f"job-{name}")
        return [f"lavoro '{name}' disinstallato"]
    d = unit_dir or UNIT_DIR
    if activate:
        _systemctl("disable", "--now", f"vabs-job-{name}.timer")
    for ext in ("service", "timer"):
        try:
            (d / f"vabs-job-{name}.{ext}").unlink()
        except OSError:
            pass
    if activate:
        _systemctl("daemon-reload")
    return [f"lavoro '{name}' disinstallato"]


def next_runs() -> dict[str, str]:
    """nome lavoro -> prossima esecuzione (da systemctl list-timers / schtasks), se disponibile."""
    from . import osservice
    if osservice.current() == "win":
        return osservice.schtasks_next("job-")
    if not shutil.which("systemctl"):
        return {}
    r = subprocess.run(["systemctl", "--user", "list-timers", "--all", "--no-legend", "--plain"], capture_output=True, text=True, timeout=10, check=False)
    out: dict[str, str] = {}
    for ln in r.stdout.splitlines():
        m = re.search(r"vabs-job-([a-z0-9-]+)\.timer", ln)
        if m:
            out[m.group(1)] = " ".join(ln.split()[:3])
    return out


SCHEDULE_RE = re.compile(r"\b(ogni|tutti i|tutte le)\s+(giorn|mattin|sera|sere|nott|or[ae]\b|settiman|mes|lun|mart|merc|giov|vener|"
                         r"sab|domen|\d)|\b(programm|pianific)\w*\s+(un|il|lo|una|la|uno)?\s*(lavoro|attivit|promemoria|riepilog|"
                         r"controll|pulizi|backup|notizi)", re.I)


# «Pianifica il lavoro, implementa…» (benchmark T7) è un piano di lavoro, non un lavoro a orario: «pianifica
# un lavoro» vale solo con un'indicazione di TEMPO; «programma un lavoro» e «ogni giorno/lunedì/…» bastano da sole.
_EVERY_RE = re.compile(SCHEDULE_RE.pattern.split(")|\\b(programm", 1)[0] + ")", re.I)
WHEN_RE = re.compile(r"\b(alle\s+\d|all'\s*\d|domani|stasera|stanotte|stamattina|giornalier|settimanal|mensil|"
                     r"quotidian|ricorrent|periodic|cron|ogni\s+\d|tra\s+\d+\s*(minut|or[ae])|fra\s+\d+\s*(minut|or[ae])|"
                     r"(il|di|ogni)\s+(luned|marted|mercoled|gioved|venerd|sabat|domenic)|\d{1,2}[:.]\d{2})", re.I)


def is_schedule_request(text: str) -> bool:
    """Richiesta di un lavoro programmato: la crea l'agente con schedule_job (Sì/No + scelta dei dispositivi), non Claude."""
    text = text or ""
    m = SCHEDULE_RE.search(text)
    if not m:
        return False
    if not m.group(0).lower().startswith("pianific"):   # «ogni giorno…», «programma un lavoro…»: richiesta di orario
        return True
    return bool(_EVERY_RE.search(text) or WHEN_RE.search(text))   # «pianifica»: anche «piano di lavoro» → serve un tempo


def describe(job: Job) -> str:
    what = job.prompt[:60] if job.action == "agent" else job.action
    return f"{job.name:<16} {job.schedule:<18} {job.policy:<8} {'on ' if job.enabled else 'off'} {what}"
