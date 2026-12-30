"""
vabs/diagnostics.py — Controllo di salute in un colpo:  /diagnostica [live]   oppure   ./vabs.sh --diagnostica [--live]

Di default NON chiama nessun LLM (zero token): chiavi presenti (mai stampate, solo quante), slot e cooldown, FreeGuard,
strumenti (read/list/grep/edit in una cartella temporanea), sessioni, lavori programmati, autostart, orchestratore, RAM.
Con live=True fa anche un ping reale (risposta di pochi token) a una chiave alla volta di ogni provider.
Ogni riga: OK / ATTENZIONE / ERRORE, con il rimedio accanto.
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from . import oscompat

OK, WARN, ERR = "OK", "ATTENZIONE", "ERRORE"
_ICON = {OK: "✓", WARN: "!", ERR: "✗"}


@dataclass
class Check:
    area: str
    level: str
    msg: str
    fix: str = ""

    def line(self) -> str:
        from .i18n import tr   # lingua dell'interfaccia: si traduce PRIMA di allineare le colonne
        from .oscompat import hint
        tail = f"  → {hint(tr(self.fix))}" if self.fix and self.level != OK else ""
        return f"{_ICON[self.level]} {tr(self.level):<10} {tr(self.area):<13} {tr(self.msg)}{tail}"


def _redact(router: Any, s: str) -> str:
    san = getattr(router, "san", None)
    return san.redact(s) if san is not None else s


# ---------------------------------------------------------------------- singoli controlli (sincroni, senza rete)
def check_keys(router: Any) -> list[Check]:
    per: dict[str, set[str]] = {}
    for s in router.slots:
        per.setdefault(s.provider.name, set()).add(s.key_tag)
    out = [Check("chiavi", OK, f"{name}: {len(tags)} chiave/i") for name, tags in sorted(per.items())]
    missing = sorted(set(getattr(router, "providers", {}) or {}) - set(per))
    if missing:
        out.append(Check("chiavi", OK if per else ERR, ("senza chiave (facoltativi): " if per else "nessuna chiave per: ") + ", ".join(missing),
                         "aggiungi la chiave gratuita nel file .env (vedi README.it.md, sezione «Chiavi gratuite»)"))
    if not per and not missing:
        out.append(Check("chiavi", ERR, "nessuna API key valida", "compila .env partendo da .env.example"))
    for e in getattr(router, "config_errors", []) or []:
        out.append(Check("config", WARN, str(e)[:160], "correggi providers.toml / la configurazione indicata"))
    return out


def check_slots(router: Any) -> list[Check]:
    if not router.slots:
        return [Check("slot", ERR, "nessuno slot attivo", "servono chiavi valide in .env")]
    now = time.monotonic()
    ready = [s for s in router.slots if s.available(now)]
    dead = [s for s in router.slots if s.dead]
    cool = [s for s in router.slots if not s.dead and now < s.cooldown_until]
    msg = f"{len(ready)}/{len(router.slots)} pronti, {len(cool)} in cooldown, {len(dead)} disattivati"
    out = []
    if not ready:
        wait = min((s.cooldown_until - now for s in cool), default=0)
        out.append(Check("slot", ERR, msg + (f" (il primo torna tra {wait:.0f}s)" if cool else ""),
                         "aspetta, oppure /quota riprova per azzerare i cooldown (anche quelli rimasti da prima del riavvio)"))
    elif cool or dead:
        out.append(Check("slot", WARN, msg, "/quota per i dettagli; /quota riprova azzera i cooldown"))
    else:
        out.append(Check("slot", OK, msg))
    for s in dead[:4]:
        out.append(Check("slot", WARN, f"{s.label} [{s.key_tag}] disattivato: {s.dead_reason[:80]}", "/maintain per un sostituto gratuito"))
    return out


def _ollama_here(slots: list[Any]) -> bool:
    """Ollama è installato, o risponde all'indirizzo di uno degli slot locali."""
    import shutil
    import socket
    from urllib.parse import urlsplit
    if shutil.which("ollama"):
        return True
    for base in {str(getattr(getattr(s, "provider", None), "base_url", "")) for s in slots}:
        try:
            u = urlsplit(base)
            with socket.create_connection((u.hostname or "", u.port or 80), timeout=0.5):
                return True
        except (OSError, ValueError):
            continue
    return False


def check_network(router: Any) -> list[Check]:
    """G4: senza internet funzionano solo i modelli locali."""
    from . import netcheck
    local = [s for s in getattr(router, "slots", []) if getattr(s, "local", False)]
    if local and not _ollama_here(local):   # gli slot locali sono configurati di serie, Ollama può non esserci
        local = []
    if netcheck.online(force=True):
        return [Check("rete", OK, "in linea" + (f" · offline userei {len(local)} modello/i locale/i" if local else " · nessun modello locale per l'offline"))]
    if local:
        return [Check("rete", WARN, f"OFFLINE: uso solo {len(local)} modello/i locale/i", "controlla la connessione; Ollama acceso? (si accende da solo all'avvio di V.A.B.S; permesso: ./vabs.sh --ollama-permesso)")]
    return [Check("rete", WARN, "OFFLINE e nessun modello locale: V.A.B.S non può rispondere", "ripristina la connessione")]  # mai ERR: bloccherebbe l'avvio


def check_free(free: Any) -> list[Check]:
    if free is None:
        return [Check("solo-gratis", WARN, "FreeGuard non attivo", "avvia V.A.B.S normalmente")]
    if free.locked:
        n = len(getattr(free, "stop", []) or [])
        return [Check("solo-gratis", ERR, f"BLOCCATO ({n} problema/i)", "/free per i dettagli e il rimedio")]
    if getattr(free, "stuck", False):
        return [Check("solo-gratis", ERR, "nessun modello usabile finché non decidi: " + ", ".join(free.aside), "Impostazioni → Collegamenti, oppure /free")]
    if getattr(free, "aside", None):
        return [Check("solo-gratis", WARN, "messi da parte: " + ", ".join(free.aside), "decidi in Impostazioni → Collegamenti (o /free)")]
    paid = free._paid() if hasattr(free, "_paid") else []
    return [Check("solo-gratis", OK, "a pagamento per tua scelta: " + ", ".join(paid) if paid else "nessun piano a pagamento rilevato")]


async def check_tools() -> list[Check]:
    """read/list/grep/edit veri, ma in una cartella temporanea usa-e-getta: il progetto non viene toccato."""
    from .agentignore import AgentIgnore
    from .tools import ToolBox

    async def yes(_t: str, _d: str) -> bool:
        return True

    out: list[Check] = []
    with tempfile.TemporaryDirectory(prefix="vabs-diag-") as td:
        root = Path(td)
        (root / "prova.py").write_text("x = 1\ndef f():\n    return x\n", encoding="utf-8")
        box = ToolBox(root, AgentIgnore(root), yes, snapshots=False)   # niente archivi undo a ogni avvio
        steps = [("read_file", {"path": "prova.py"}, "return x"),
                 ("list_dir", {"path": "."}, "prova.py"),
                 ("grep", {"pattern": "def f", "path": "."}, "prova.py"),
                 ("edit_file", {"path": "prova.py", "old_str": "x = 1", "new_str": "x = 2"}, None)]
        bad = []
        for name, args, expect in steps:
            try:
                r = await box.execute(name, args)
                if not r.ok or (expect and expect not in r.text):
                    bad.append(f"{name}: {r.text[:80]}")
            except Exception as e:  # noqa: BLE001
                bad.append(f"{name}: {type(e).__name__} {str(e)[:60]}")
        if not bad and "x = 2" not in (root / "prova.py").read_text(encoding="utf-8"):
            bad.append("edit_file: il file non è cambiato")
    if bad:
        out.append(Check("strumenti", ERR, "; ".join(bad)[:200], "python -m tests.test_step3 per il dettaglio"))
    else:
        out.append(Check("strumenti", OK, "read_file, list_dir, grep, edit_file funzionano"))
    return out


def check_sessions(data: Path) -> list[Check]:
    from .sessions import SessionStore
    try:
        n = len(SessionStore(data).list(limit=10_000))
        return [Check("sessioni", OK, f"{n} chat salvate in {data}")]
    except Exception as e:  # noqa: BLE001
        return [Check("sessioni", ERR, f"archivio illeggibile: {type(e).__name__}", f"controlla i permessi di {data}")]


def check_jobs(data: Path) -> list[Check]:
    from . import scheduler
    try:
        jobs = scheduler.JobStore(data).all()
    except Exception as e:  # noqa: BLE001
        return [Check("lavori", ERR, f"elenco illeggibile: {type(e).__name__}", "./vabs.sh --jobs")]
    if not jobs:
        return [Check("lavori", OK, "nessun lavoro programmato")]
    try:
        timers = scheduler.next_runs()
    except Exception:  # noqa: BLE001
        timers = {}
    on = [j for j in jobs if j.enabled]
    missing = [j.name for j in on if timers and j.name not in timers]
    if missing:
        return [Check("lavori", WARN, f"{len(jobs)} lavori, senza timer systemd: {', '.join(missing)}",
                      "/jobs off NOME e /jobs on NOME per ricrearlo")]
    return [Check("lavori", OK, f"{len(jobs)} lavori ({len(on)} attivi)")]


def check_autostart(data: Path) -> list[Check]:
    from . import autostart
    if not autostart.desktop_file().is_file():
        return [Check("autostart", OK, "spento")]
    if autostart.is_stale(data / "autostart.sh"):
        return [Check("autostart", WARN, "acceso ma il lanciatore è mancante/obsoleto (apre l'interfaccia classica)",
                      "./vabs.sh --autostart on   (o --autostart status, che lo ripara)")]
    if not oscompat.module_available("textual"):
        return [Check("autostart", WARN, "acceso, ma Textual manca: partirebbe l'interfaccia classica",
                      ".venv/bin/pip install --require-hashes --no-deps -r requirements.lock")]
    return [Check("autostart", OK, "acceso, apre la TUI")]



def check_orchestrator(data: Path) -> list[Check]:
    from .orchestrator import Learner, classify
    try:
        lr = Learner(data / "orchestrator.json")
        task, _ = classify("ciao", 0, lr.active())
        return [Check("orchestratore", OK, f"{len(lr.active())} parole imparate; 'ciao' → {task}")]
    except Exception as e:  # noqa: BLE001
        return [Check("orchestratore", WARN, f"{type(e).__name__}: {str(e)[:80]}", f"/orch, o elimina {data / 'orchestrator.json'}")]


def check_terms(data: Path) -> list[Check]:
    """Condizioni dei provider da confermare (provider_terms.py): Gemini non riceve nulla senza conferma."""
    from . import provider_terms
    out: list[Check] = []
    from . import chatgpt
    if chatgpt.connected(data):
        out.append(Check("chatgpt", OK, chatgpt.status_line(data)))
    if os.getenv("GEMINI_API_KEY"):
        out.append(Check("gemini-termini", OK, provider_terms.status_line(data)) if provider_terms.gemini_ok(data)
                   else Check("gemini-termini", WARN, provider_terms.status_line(data), "./vabs.sh --gemini-terms"))
    if os.getenv("GROQ_API_KEY"):   # Groq solo uso professionale
        out.append(Check("groq-termini", OK, provider_terms.groq_status_line(data)) if provider_terms.groq_ok(data)
                   else Check("groq-termini", WARN, provider_terms.groq_status_line(data), "./vabs.sh --groq-terms"))
    if os.getenv("NVIDIA_API_KEY"):   # condizioni di prova NVIDIA
        out.append(Check("nvidia-termini", OK, provider_terms.nv_status_line(data)) if provider_terms.nvidia_ok(data)
                   else Check("nvidia-termini", WARN, provider_terms.nv_status_line(data), "./vabs.sh --nvidia-terms"))
    return out


def check_claude(data: Path) -> list[Check]:
    from .escalate import ClaudeBridge
    from . import claude_access
    br = ClaudeBridge(data)
    if claude_access.blocked():
        return [Check("claude", WARN, claude_access.reason(), "ANTHROPIC_API_KEY nel .env, oppure solo modelli gratuiti")]
    if not br.available:
        return [Check("claude", WARN if br.enabled else OK, "comando 'claude' non trovato: niente aiuto sulle richieste difficili",
                      "installa Claude Code e fai il login, oppure /cervello off")]
    if not br.enabled:
        return [Check("claude", OK, "spento (solo modelli gratuiti) — /cervello on per riattivarlo")]
    n, secs = br.usage()
    out = [Check("claude", OK, f"acceso per le richieste difficili (oggi {n} chiamate, {secs / 60:.0f} min)")]
    from . import budget
    if claude_access.mode() == "api_key" and not budget.claude_usd_limit():   # spesa vera senza tetto
        out.append(Check("claude-tetto", WARN, "chiave API di Anthropic senza tetto di spesa giornaliero",
                         "VABS_BUDGET_CLAUDE_USD_DAY=2 (o la cifra che vuoi) nel .env: superata, Claude si ferma"))
    from . import clicheck   # dopo un aggiornamento del CLI, le opzioni che V.A.B.S usa ci sono ancora?
    from .escalate import find_claude
    r = clicheck.check(data, find_claude())
    if r.get("missing"):
        out.append(Check("claude-cli", WARN, f"claude {r.get('version')}: mancano {', '.join(r['missing'])[:160]}",
                         "il cervello potrebbe non funzionare: aggiorna V.A.B.S o torna alla versione precedente di claude"))
    elif r.get("version"):
        out.append(Check("claude-cli", OK, f"claude {r['version']} compatibile" + (" (controllato ora)" if r.get("checked") else "")))
    return out


def ram_available_mb() -> int | None:
    try:
        import psutil
        return int(psutil.virtual_memory().available // 2**20)
    except Exception:  # noqa: BLE001
        try:
            for ln in Path("/proc/meminfo").read_text().splitlines():
                if ln.startswith("MemAvailable:"):
                    return int(ln.split()[1]) // 1024
        except (OSError, ValueError):
            pass
    return None


def check_sandbox() -> list[Check]:
    """isolamento vero dei comandi (bubblewrap). Mai ERR: senza, V.A.B.S chiede Sì/No per ogni esecuzione di codice."""
    from . import sandbox
    if sandbox.available():   # una protezione che manca (seccomp, cgroup, rete isolata) = avviso, non OK
        miss = sandbox.degraded()
        if miss:
            return [Check("isolamento", WARN, sandbox.status(), "non attivo: " + "; ".join(miss))]
        return [Check("isolamento", OK, sandbox.status())]
    return [Check("isolamento", WARN, sandbox.status(), "su Linux: sudo apt install bubblewrap")]


def check_voice() -> list[Check]:
    """Voce SENZA microfono né audio: Python, Vosk + modello, registratore, trascrittore, sintesi, motore dell'app. Linux/Mac/Windows."""
    from .voice import unavailable_reason, recorder_cmd, VoiceError
    reason = unavailable_reason()
    if reason:
        return [Check("voce", OK, "Python 3.10: voce non disponibile (richiede 3.11+), il resto funziona normalmente")]
    out: list[Check] = []
    from . import osservice
    osn = osservice.current()
    if not oscompat.module_available("vosk"):
        out.append(Check("voce: vosk", WARN, "modulo vosk assente (ascolto continuo e frase di avvio)", "esegui ./setup_voice.sh (Windows: install.ps1 -Voice)"))
    else:
        try:
            from . import wakeword
            from .config import data_dir
            md = wakeword.model_dir(data_dir())
            out.append(Check("voce: modello", OK, f"modello Vosk presente ({md.name})") if md.is_dir() and any(md.iterdir())
                       else Check("voce: modello", WARN, f"modello Vosk {md.name} non scaricato", "parte da solo al primo avvio vocale (serve internet una volta) oppure ./setup_voice.sh"))
        except Exception as e:  # noqa: BLE001
            out.append(Check("voce: modello", WARN, f"controllo non riuscito ({type(e).__name__})", "./setup_voice.sh"))
    try:
        rec = recorder_cmd()
        out.append(Check("voce: registratore", OK, f"registratore: {rec[0]}"))
    except VoiceError as e:
        fix = {"win": "winget install ffmpeg", "mac": "brew install ffmpeg"}.get(osn, "sudo apt install alsa-utils (oppure ffmpeg)")
        out.append(Check("voce: registratore", WARN, str(e).split(":")[0][:90], fix + " — oppure VABS_REC_CMD"))
    stt_ok = bool(os.getenv("VABS_STT_CMD", "").strip()) or oscompat.module_available("faster_whisper")
    out.append(Check("voce: trascrittore", OK, "trascrizione locale disponibile") if stt_ok
               else Check("voce: trascrittore", WARN, "faster-whisper assente (ripiego Whisper per l'app)", "./setup_voice.sh"))
    try:
        from . import tts
        broken = oscompat.module_available("onnxruntime") and not oscompat.native_loads("onnxruntime")
        out.append(Check("voce: sintesi", WARN, "la libreria della voce (onnxruntime) non si carica su questo PC", oscompat.VCREDIST) if broken
                   else Check("voce: sintesi", OK, "voce locale (Piper) disponibile") if tts.available()
                   else Check("voce: sintesi", OK, "voce locale: si scarica da sola al primo avvio dell'app (serve internet una volta)") if tts.installed()   # dopo install.ps1 -Voice consigliava di rilanciarlo
                   else Check("voce: sintesi", WARN, "voce locale assente: si usa quella del browser/telefono", "facoltativo: ./setup_voice.sh (Piper)"))
    except Exception as e:  # noqa: BLE001
        out.append(Check("voce: sintesi", WARN, f"controllo non riuscito ({type(e).__name__})", ""))
    try:
        from . import desktop
        eng = desktop.engine()
        out.append(Check("voce: app", OK if eng != "browser" else WARN, f"motore dell'app: {eng}",
                         "" if eng != "browser" else "installa pywebview (setup.sh) o Chrome/Chromium/Edge per la finestra dell'app"))
    except Exception as e:  # noqa: BLE001
        out.append(Check("voce: app", WARN, f"controllo non riuscito ({type(e).__name__})", ""))
    return out


def check_legacy(data: Path) -> list[Check]:
    """dispositivi che possono ancora rientrare UNA volta col vecchio cookie (firmato col token)."""
    from . import devices
    if not (Path(data) / "devices.json").exists():
        return []
    try:
        n, until = devices.legacy_count(Path(data))
    except devices.DevicesError:
        return [Check("cookie vecchi", WARN, devices.BROKEN, "ripristina data/devices.json da una copia")]
    if not n:
        return []
    when = time.strftime("%d/%m/%Y", time.localtime(until)) if until else "al primo controllo + " + str(int(devices.legacy_days())) + " gg"
    return [Check("cookie vecchi", WARN, f"{n} dispositivi possono rientrare una volta col vecchio cookie (fino al {when})",
                  "quando i tuoi dispositivi sono rientrati: ./vabs.sh --dispositivi chiudi-vecchi")]


def check_web_dir() -> list[Check]:
    """il servizio vabs-web con la home (o una sua antenata) come cartella: la sandbox non può renderla privata."""
    from . import webui
    real, overrides = webui.effective_workdir()
    if real is None:
        return []   # servizio web non installato
    where = f"{real}" + (" (override)" if overrides else "")
    if webui.workdir_exposes_home(real):
        return [Check("cartella web", WARN, f"{where}: la home è il progetto, nella sandbox non è privata",
                      "override systemd con --dir ~/progetti (vedi README)")]
    return [Check("cartella web", OK, where)]


def check_ram() -> list[Check]:
    mb = ram_available_mb()
    if mb is None:
        return [Check("RAM", WARN, "non misurabile", "")]
    if mb < 200:
        return [Check("RAM", ERR, f"{mb} MB liberi", "chiudi programmi (browser) prima di usare V.A.B.S")]
    if mb < 500:
        return [Check("RAM", WARN, f"{mb} MB liberi", "chiudi qualche programma")]
    return [Check("RAM", OK, f"{mb} MB liberi")]


# ---------------------------------------------------------------------- ping reale (solo con live)
async def check_live(router: Any, free: Any, timeout: float = 20) -> list[Check]:
    if free is not None and free.locked:
        return [Check("ping", ERR, "saltato: solo-gratis BLOCCATO", "/free")]
    seen: set[str] = set()
    targets = []
    skipped: list[Check] = []
    for s in router.slots:                      # il primo slot vivo di ogni chiave
        if s.key_tag not in seen and not s.dead:
            seen.add(s.key_tag)
            if getattr(getattr(s, "provider", None), "paid", False):   # un controllo generale non spende
                skipped.append(Check("ping", OK, f"{s.label}: a pagamento, non provato per non spendere"))
            elif hasattr(router, "_allowed") and not router._allowed(s):
                skipped.append(Check("ping", WARN, f"{s.label}: saltato, aspetta una tua scelta", "Impostazioni → Collegamenti"))
            else:
                targets.append(s)

    async def ping(s: Any) -> Check:
        t0 = time.monotonic()
        try:
            await asyncio.wait_for(s.client.chat.completions.create(
                model=s.model, messages=[{"role": "user", "content": "Rispondi solo: ok"}], max_tokens=16), timeout)
            return Check("ping", OK, f"{s.label} [{s.key_tag}] {time.monotonic() - t0:.1f}s")
        except Exception as e:  # noqa: BLE001
            m = _redact(router, f"{type(e).__name__}: {e}")[:120]
            low = m.lower()
            fix = ("limite gratuito raggiunto: aspetta la ricarica (/quota)" if "429" in m or "rate" in low or "quota" in low else
                   "chiave non valida/revocata: rigenerala e aggiorna .env" if "401" in m or "403" in m or "auth" in low else
                   "modello non più disponibile: /maintain" if "404" in m else "controlla rete/servizio e riprova")
            quota = fix.startswith("limite gratuito")   # quota finita = modello sano, solo da aspettare
            return Check("ping", WARN if quota else ERR, f"{s.label} [{s.key_tag}] {m}", fix)

    if not targets and not skipped:
        return [Check("ping", ERR, "nessuna chiave da provare", "compila .env")]
    return list(await asyncio.gather(*(ping(s) for s in targets))) + skipped


# ---------------------------------------------------------------------- insieme
async def run_all(router: Any, free: Any, data: Path, live: bool = False) -> list[Check]:
    checks: list[Check] = []
    for fn in (lambda: check_keys(router), lambda: check_slots(router), lambda: check_network(router), lambda: check_free(free)):
        try:
            checks += fn()
        except Exception as e:  # noqa: BLE001 — una diagnostica non deve mai crollare per un singolo controllo
            checks.append(Check("interno", ERR, f"{type(e).__name__}: {_redact(router, str(e))[:100]}", "segnalalo"))
    checks += await check_tools()
    for fn2 in (check_sessions, check_jobs, check_autostart, check_orchestrator, check_claude, check_terms, check_legacy):
        try:
            checks += fn2(Path(data))
        except Exception as e:  # noqa: BLE001
            checks.append(Check("interno", ERR, f"{type(e).__name__}: {str(e)[:100]}", "segnalalo"))
    checks += check_sandbox()
    checks += check_voice()
    try:
        checks += check_web_dir()
    except Exception as e:  # noqa: BLE001
        checks.append(Check("interno", ERR, f"{type(e).__name__}: {str(e)[:100]}", "segnalalo"))
    checks += check_ram()
    if live:
        checks += await check_live(router, free)
    return checks


def report(checks: list[Check], live: bool = False) -> list[str]:
    n = {lv: sum(c.level == lv for c in checks) for lv in (OK, WARN, ERR)}
    head = f"Diagnostica V.A.B.S — {n[OK]} OK · {n[WARN]} attenzione · {n[ERR]} errori" + ("" if live else "   (senza LLM; '/diagnostica live' per il ping)")
    return [head] + [c.line() for c in checks]


def exit_code(checks: list[Check]) -> int:
    return 2 if any(c.level == ERR for c in checks) else 1 if any(c.level == WARN for c in checks) else 0


def wants_live(rest: str) -> bool:
    return rest.strip().lower().lstrip("-") in ("live", "ping", "vivo")


__all__ = ["Check", "run_all", "report", "exit_code", "wants_live", "OK", "WARN", "ERR"]
