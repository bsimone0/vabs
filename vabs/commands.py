"""
vabs/commands.py — Comandi `/` nuovi, condivisi dall'interfaccia classica e dalla TUI. Restituiscono testo semplice.

  /history [attive|chiuse|programmate]   /resume [id|ultima]   /new
  /free [confirm <provider..>|all|recheck]   /providers   /tune [apply]   /maintain [apply]
  /diagnostica [live]   /watch [add P|remove P|list|check|summary]   /jobs [list|on N|off N|remove N|run N]   /memory   /voice [lingua]
Nessuno di questi comandi è invocabile dal modello: sono tue decisioni (in particolare /free confirm).
"""
from __future__ import annotations

import asyncio
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import collegamenti, i18n, kinds, languages, scheduler, selfimprove, voice, watcher
from .freeguard import FreeGuard, FreeGuardLocked
from .orchestrator import Learner
from .sessions import SessionStore

__all__ = ["Commands", "CmdResult", "HELP_ROWS", "CORE_ROWS", "history_lines", "suggest"]

KEY_PAGES = {   # dove si crea la chiave (gratis)
    "openrouter": "https://openrouter.ai/settings/keys",
    "gemini": "https://aistudio.google.com/apikey", "groq": "https://console.groq.com/keys",
    "nvidia": "https://build.nvidia.com/settings/api-keys",
}

# come si ATTIVA ogni chiave, passo passo (verificato sulle pagine ufficiali il 2026-12-07). Mai carta di credito:
# se un sito la chiede per la chiave, quel piano NON è gratuito e V.A.B.S non va collegato.
KEY_HOWTO = {
    "gemini": ["apri https://aistudio.google.com/apikey e accedi con un account Google",
               "accetta i termini: Google crea da solo un progetto e una chiave (altrimenti «Create API key»)",
               "copia la chiave (piano gratuito: nessuna carta; NON attivare la fatturazione)",
               "nel terminale: ./vabs.sh --gemini-terms: senza la tua conferma delle condizioni Gemini resta spento",
               "qui scrivi /chiave gemini e incollala nel campo nascosto"],
    "groq": ["apri https://console.groq.com e accedi (email, Google o GitHub)",
             "menu «API Keys» (https://console.groq.com/keys) → «Create API Key», dai un nome",
             "copia la chiave subito (dopo non si rivede); piano Free, nessuna carta",
             "nel terminale: ./vabs.sh --groq-terms (solo uso professionale, non consumer): senza conferma Groq resta spento",
             "qui scrivi /chiave groq e incollala nel campo nascosto"],
    "openrouter": ["apri https://openrouter.ai e accedi (Sign in)",
                   "vai su https://openrouter.ai/settings/keys → «Create Key» (limite di credito 0 va benissimo)",
                   "copia la chiave; NON comprare crediti: V.A.B.S usa solo i modelli «:free» (50 richieste al giorno)",
                   "qui scrivi /chiave openrouter e incollala nel campo nascosto"],
    "nvidia": ["apri https://build.nvidia.com e crea l'account NVIDIA (Login → registrati), poi verifica l'account se te lo chiede",
               "in alto a destra: profilo → «API Keys» (https://build.nvidia.com/settings/api-keys) → «Generate API Key»",
               "copiala: inizia con «nvapi-» (gratis per sviluppo e prove, ~40 richieste al minuto; NON comprare piani Enterprise)",
               "nel terminale: ./vabs.sh --nvidia-terms (solo prova, niente produzione): senza conferma NVIDIA resta spento",
               "qui scrivi /chiave nvidia e incollala nel campo nascosto"],
}


def key_howto(name: str) -> list[str]:
    return [f"    {i}. {step}" for i, step in enumerate(KEY_HOWTO.get(name, []), 1)]


HELP_ROWS = [
    ("/history [attive|chiuse|programmate]", "cronologia delle chat"), ("/resume [id|ultima]", "riprende una chat salvata"),
    ("/new", "nuova chat (la precedente resta in cronologia)"), ("/cartella [percorso]", "cambia la cartella di lavoro senza riavviare (chat nuova)"), ("/allega [N|percorso]", "allega un file (copiato in allegati/): senza argomenti elenca i file recenti"), ("/voice [lingua]", "detta il prompt con il microfono"),
    ("/free [confirm X|all|recheck]", "stato 'solo gratuito' e conferme di gratuità"), ("/providers", "provider, modelli, stato"),
    ("/collegamenti", "le chiavi delle altre IA: gratis o a pagamento, accese o spente (si cambiano da Impostazioni o dal terminale)"),
    ("/chiave [openrouter|gemini|groq|nvidia] [togli|come]", "aggiunge (o toglie) la chiave di un provider gratuito: la digiti solo tu, finisce in .env"),
    ("/tune [apply]", "riordina i provider in base ai risultati reali"), ("/maintain [prova]", "cerca i modelli gratuiti nuovi, cambia quelli ritirati e aggiorna le impostazioni (prova = guarda soltanto)"),
    ("/watch add|remove|list|check|summary", "cambiamenti di file e salute del sistema (senza token)"),
    ("/jobs [on|off|remove|run NOME]", "lavori programmati"), ("/memory", "mostra VABS.md (memoria di progetto)"),
    ("/note [parole]", "memoria lunga (vault ~/vabs-vault, apribile con Obsidian): senza parole dice dov'è e quante note ha"),
    ("/skill [installa FONTE|togli NOME|esiti]", "skill (formato Agent Skills): elenco · installa di terzi da cartella o https github/gitlab/codeberg, controllata e con Sì/No · esiti = quanto aiutano"),
    ("/quota [riprova]", "token usati, stato e tra quanto si ricaricano i modelli"),
    ("/diagnostica [live]", "controllo di salute: chiavi, slot, strumenti, lavori, autostart, RAM (live = ping ai provider)"),
    ("/ripara [solo]", "autoriparazione: riparazioni sicure senza LLM; se restano problemi li passa a Claude (solo = senza Claude)"),
    ("/cervello [on|off]", "Claude Code (abbonamento): stato, consumi, acceso/spento. Sceglie da solo modello e ragionamento"),
    ("/autocollaudo [completo|rapido|parallelo|ripristina]", "V.A.B.S rifà da solo tutte le prove (backup prima, si corregge in modalità auto, torna al backup se peggiora); in sottofondo, avviso alla fine"),
    ("/annulla [lista]", "annulla l'ultima modifica ai file (istantanea automatica, chiede Sì/No) · lista = istantanee recenti"),
    ("/collega [ORE|stato|annulla]", "collega un telefono all'app web: link + QR usa-e-getta (24 h, come --web-setup) · stato = dispositivi e sessioni · annulla = invalida i link non ancora usati"),
    ("/lingua [nome | aggiungi nome | togli nome]", "lingua di V.A.B.S sul PC: risposte, voce e frase di avvio (it, en, es, fr, de, pt e quelle aggiunte) · aggiungi = una nuova, anche per l'app"),
    ("/schermo [on|off]", "controllo di schermo, mouse e tastiera per V.A.B.S (spento di serie, ogni azione chiede Sì/No; solo dal PC)"),
]

SYSTEM_DIRS = ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib64", "/proc", "/root", "/run", "/sbin", "/sys", "/usr",
               "/System", "/Library", "/Applications",
               "/private/etc", "/private/var/db", "/private/var/root")   # macOS: /etc → /private/etc dopo resolve()


def forbidden_workdir(p: Path) -> bool:
    """Cartelle di sistema (Linux, macOS, Windows) che non devono diventare la cartella di lavoro."""
    s = str(p)
    if any(s == d or s.startswith(d + "/") for d in SYSTEM_DIRS):
        return True
    low = s.lower().replace("/", "\\")
    return bool(re.match(r"^[a-z]:\\(windows|program files|program files \(x86\)|programdata)(\\|$)", low)) or \
        bool(re.fullmatch(r"[a-z]:\\?", low))


# comandi gestiti direttamente dalle interfacce (TUI/classica/web), mostrati nell'anteprima insieme a HELP_ROWS
CORE_ROWS = [
    ("/help", "elenco dei comandi"), ("/status", "stato degli slot LLM"),
    ("/mode plan|strict|normal|auto", "plan = solo la scaletta, non cambia niente · strict = conferma tutto · auto = niente Sì/No, opzioni solo per comandi fuori dalla cartella"),
    ("/ctx", "riassunto della sessione"), ("/clear", "azzera la conversazione"),
    ("/allow-outside", "consenti LETTURE fuori dalla cartella di lavoro"), ("/quit", "esci"),
]


def suggest(text: str, rows: list[tuple[str, str]], limit: int = 8) -> list[tuple[str, str]]:
    """Anteprima mentre si scrive: con «/» e senza spazi, i comandi che iniziano con ciò che è stato scritto."""
    if not text.startswith("/") or " " in text:
        return []
    t = text.lower()
    rows = [(i18n.cmd_label(c), i18n.tr(d)) for c, d in rows]   # in inglese: /undo, /key … e descrizioni tradotte
    return [r for r in rows if r[0].split()[0].startswith(t)][:limit]


def _run_job_now(name: str, os_name: str | None = None, run: Any = None) -> tuple[bool, str]:
    """/jobs run: Linux systemd --user; macOS launchctl kickstart; Windows schtasks /Run. Esito onesto se non c'è."""
    import subprocess
    from . import osservice
    os_name = os_name or osservice.current()
    if os_name == "linux":
        return scheduler._systemctl("start", "--no-block", f"vabs-job-{name}.service")
    run = run or subprocess.run
    if os_name == "mac":
        cmd = ["launchctl", "kickstart", f"{osservice._gui()}/{osservice.LABEL_PREFIX}job-{name}"]
    elif os_name == "win":
        cmd = ["schtasks", "/Run", "/TN", f"{osservice.TASK_FOLDER}\\job-{name}"]
    else:
        return False, "sistema non supportato"
    try:
        r = run(cmd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{cmd[0]} non disponibile: {e}"
    ok = getattr(r, "returncode", 1) == 0
    return ok, "" if ok else (str(getattr(r, "stderr", "") or getattr(r, "stdout", "")).strip()[:300] or "avvio non riuscito (il lavoro è installato?)")


def _restart_wake_other(wakeword: Any, osservice: Any, data: Any, run: Any) -> list[str]:
    """macOS/Windows: il servizio di sveglia si riavvia con osservice (launchd / Esecuzione automatica), non con systemctl."""
    try:
        if data is None or not osservice.active("wake", run=run):
            return []
        d = Path(data)
        from .config import vabs_home
        buf: list[str] = []
        try:   # Windows: l'ascolto in corso si ferma dal pid che ha scritto, poi riparte con la frase/modello nuovi
            from .oscompat import kill_tree
            kill_tree(int((d / "wake.pid").read_text().strip()), hard=True)
        except (OSError, ValueError):
            pass
        wakeword.cli(["on"], Path(vabs_home()), d, Path(wakeword.load_conf(d).get("workdir") or Path.cwd()), run=run, out=buf.append)
        conf = wakeword.load_conf(d)
        return [i18n.tr("avvio vocale: ora ascolta «{0}»").format(wakeword.phrase_for(conf))]
    except Exception as e:   # mai bloccare il cambio lingua
        return [i18n.tr("avvio vocale: riavvio non riuscito ({0}): spegni e riaccendi con --wake off / --wake on").format(str(e)[:120])]


def switch_voice_language(code: str, data: Any = None, run: Any = None) -> list[str]:
    """Dopo /lingua: anche la voce cambia lingua. Voci di Piper mancanti → scaricate in sottofondo (impronte SHA-256);
    avvio vocale acceso → riavviato col modello e la frase della nuova lingua (un modello mancante lo scarica lui).
    Restituisce righe da mostrare (in italiano: tr() le traduce)."""
    import subprocess
    from . import tts, wakeword
    out: list[str] = []
    voices = tts.voices_for(code)
    if tts.ensure_background(code):
        out.append(i18n.tr("voce che risponde: scarico in sottofondo {0} (gratuita, ~{1} MB, una volta sola)").format(", ".join(voices), 65 * len(voices)))
    elif voices and tts.available(voices[0]):
        out.append(i18n.tr("voce che risponde: {0}").format(voices[0]))
    run = run or subprocess.run
    from . import osservice
    if osservice.current() != "linux":
        return out + _restart_wake_other(wakeword, osservice, data, run)
    try:
        active = run(["systemctl", "--user", "is-active", wakeword.UNIT], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        active = ""
    if active == "active":
        try:
            run(["systemctl", "--user", "restart", wakeword.UNIT], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            pass
        conf = wakeword.load_conf(Path(data)) if data is not None else {}
        out.append(i18n.tr("avvio vocale: ora ascolta «{0}»").format(wakeword.phrase_for(conf)))
    return out


@dataclass
class CmdResult:
    lines: list[str] = field(default_factory=list)
    submit: str | None = None     # da inviare all'agente come prompt
    fill: str | None = None       # da mettere nel campo di input (es. testo dettato), senza inviarlo
    go_code: bool = False         # in una Chat non si può fare: l'app mostra «Continua in Code» con questo comando

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def _when(ts: float) -> str:
    return time.strftime("%d/%m %H:%M", time.localtime(ts))


def history_lines(store: SessionStore, jobs: set[str], state: str | None = None, current: str = "") -> list[str]:
    rows = store.list(jobs, state)
    if not rows:
        return ["Nessuna chat salvata."]
    out = [f"{'id':<20} {'stato':<12} {'ultimo uso':<12} {'msg':>4}  cartella · titolo"]
    for m, st in rows:
        tag = " ◀ questa" if m.id == current else ""
        out.append(f"{m.id:<20} {st:<12} {_when(m.updated):<12} {m.messages:>4}  {Path(m.cwd).name or m.cwd} · {m.title[:48]}{tag}")
    out.append("Riprendi con /resume <id> (basta l'inizio dell'id).")
    return out


class Commands:
    def __init__(self, agent: Any, router: Any, toolbox: Any, free: FreeGuard, store: SessionStore, data: Path, workdir: Path) -> None:
        self.agent, self.router, self.toolbox, self.free, self.store = agent, router, toolbox, free, store
        self.data, self.workdir = data, workdir
        self.follow: Any = None   # (cartella) → bool; l'app web dice se una chat ripresa può riportare alla sua cartella
        self.jobs = scheduler.JobStore(data)
        if hasattr(agent, "learner") and agent.learner.path is None:   # l'orchestratore ricorda ciò che impara anche dopo il riavvio
            agent.learner = Learner(data / "orchestrator.json")

    async def run(self, cmd: str, rest: str, stop: asyncio.Event | None = None,
                  on_level: Callable[[float, str], None] | None = None) -> CmdResult | None:
        name = cmd.lstrip("/")
        fn = getattr(self, f"_c_{name}", None)
        if fn is None:
            return None
        try:
            return await fn(rest.strip(), stop, on_level)
        except FreeGuardLocked as e:
            return CmdResult(["✗ " + str(e)])
        except Exception as e:  # noqa: BLE001
            return CmdResult([f"✗ {type(e).__name__}: {self.router.san.redact(str(e))[:300]}"])

    # ------------------------------------------------------------------ cervello Claude (V.A.B.S 2)
    async def _c_cervello(self, rest: str, *_: Any) -> CmdResult:
        core = getattr(self.agent, "core", None)
        word = rest.lower()
        if core is None:
            br = getattr(self.agent, "claude", None)   # VABS_CORE=off: resta il vecchio ponte per i casi difficili
            if br is None:
                return CmdResult(["Cervello Claude non collegato (lavoro programmato): rispondono i modelli gratuiti."])
            if word in ("on", "acceso", "attiva", "off", "spento", "disattiva"):
                br.set_enabled(word in ("on", "acceso", "attiva"))
                return CmdResult(["✓ Claude Code " + ("acceso (solo casi difficili)" if br.enabled else "spento: solo modelli gratuiti")])
            return CmdResult(br.status_lines())
        br = getattr(self.agent, "claude", None)
        if br is not None and word in ("on", "acceso", "attiva", "off", "spento", "disattiva"):
            br.set_enabled(word in ("on", "acceso", "attiva"))   # escalation dei gratuiti: segue il cervello
        if word in ("on", "acceso", "attiva"):
            core.set_enabled(True)
            return CmdResult(["✓ Cervello Claude acceso: risponde lui e delega ai modelli gratuiti."]
                             + ([] if core.available else ["! ma il comando 'claude' non è installato"]))
        if word in ("off", "spento", "disattiva"):
            core.set_enabled(False)
            await core.close()
            return CmdResult(["✓ Cervello Claude spento: rispondono solo i modelli gratuiti."])
        return CmdResult(core.status_lines())

    async def _c_autocollaudo(self, rest: str, *_: Any) -> CmdResult:
        """parte come processo separato; il risultato arriva come notifica e in logs/autocollaudo-*.md."""
        from . import autotest
        mode = rest.split()[0] if rest else "completo"
        if mode not in ("completo", "rapido", "parallelo", "ripristina"):
            return CmdResult(["uso: /autocollaudo [completo|rapido|parallelo|ripristina [FILE]]"])
        home = Path(self.router.home)
        if mode == "ripristina":
            rc = await autotest.cli(rest, home, self.data, None)
            return CmdResult(["✓ progetto riportato all'ultimo backup dell'autocollaudo" if rc == 0 else "✗ ripristino non riuscito"])
        miss = autotest.missing_private(home)
        if miss:   # copia pubblica senza i documenti del collaudo → messaggio onesto, nessun processo avviato
            return CmdResult([autotest.unavailable_message(miss)])
        if autotest.running(self.data):   # prima diceva «partito» anche se il secondo si fermava subito
            return CmdResult(["✗ un autocollaudo è già in corso"])
        log = autotest.launch_background(home, mode)
        return CmdResult([f"🧪 autocollaudo {mode} partito in sottofondo: backup, suite, prove con modelli veri"
                          + ("" if mode in ("rapido", "parallelo") else ", controllo teorico e correzioni in modalità auto")
                          + ". Dura da 30 minuti a qualche ora; alla fine arriva un avviso. Avanzamento: " + log,
                          "Modalità parallelo: puoi continuare le tue prove (usa ~/prova-vabs-auto, niente app web, non corregge né ripristina)."
                          if mode == "parallelo" else "Intanto non lavorare su ~/vabs né su ~/prova-vabs: le prove li usano."])

    async def _c_collega(self, rest: str, *_: Any) -> CmdResult:
        """/collega dalla chat del PC. Stessa procedura del telefono di --web-setup (webui.phone_link: codice
        usa-e-getta, mai il token); non crea né cambia il codice d'accesso. Nell'app web /collega resta quello dell'app
        (link pubblico a tempo, solo admin): il web non arriva mai qui (webui._command)."""
        from . import webui, websession
        arg = rest.strip().lower()
        if arg in ("stato", "status"):
            return CmdResult(["Collegamento del telefono:", *("  " + x for x in webui.pair_state(self.data))])
        if arg in ("annulla", "off", "cancel", "chiudi"):
            n = websession.pending_pair_codes(self.data)
            websession.clear_pair_codes(self.data)
            return CmdResult([f"✓ link di collegamento non ancora usati invalidati: {n}. I telefoni già collegati restano "
                              "collegati (per chiudere tutto: ./vabs.sh --web-token-nuovo)."])
        hours = 24.0
        if arg:
            try:
                hours = float(arg.replace(",", "."))
            except ValueError:
                hours = -1.0
            if not 0.25 <= hours <= 72:
                return CmdResult(["uso: /collega [ORE da 0,25 a 72] · /collega stato · /collega annulla"])
        if not webui.token_path(self.data).is_file():
            return CmdResult(["✗ l'app web non è ancora configurata su questo PC (manca il codice d'accesso).",
                              "  Esegui nel terminale:  ./vabs.sh --web-setup"])
        url = await asyncio.to_thread(webui.public_url)
        if not url.startswith("https://"):
            why = "tailscale serve non è attivo (Tailscale spento, non installato, o --web-setup mai completato)."
            return CmdResult([f"✗ nessun indirizzo HTTPS per il telefono: {why}",
                              "  Esegui nel terminale:  ./vabs.sh --web-setup  e segui i punti «Da fare»; poi riprova /collega."])
        link, qr = await asyncio.to_thread(webui.phone_link, self.data, url, hours * 3600)
        out = [f"Telefono (con l'app Tailscale accesa e lo stesso account): apri questo link UNA volta, oppure inquadra "
               f"il QR, poi «Aggiungi a schermata Home». Vale {hours:g} h e al massimo {websession.PAIR_USES} aperture.",
               "  " + link]
        out += qr or ["  (QR non disponibile: installa qrencode, oppure copia il link sul telefono)"]
        if websession.count(self.data):
            out.append("ℹ c'è già almeno una sessione attiva dell'app: il link serve solo per un dispositivo nuovo o "
                       "dopo il cambio del codice d'accesso. Dispositivi: /collega stato · ./vabs.sh --dispositivi")
        out.append("Se il telefono dice «accesso bloccato» o «link scaduto»: /collega di nuovo. Link mandato per errore a "
                   "qualcun altro: /collega annulla. Non condividere il link: chi lo apre entra nell'app.")
        return CmdResult(out)

    async def _c_annulla(self, rest: str, *_: Any) -> CmdResult:
        from . import undo
        root = getattr(self.toolbox, "root", self.workdir)
        if rest == "lista":
            rows = await asyncio.to_thread(undo.history, root)
            return CmdResult(rows or ["nessuna istantanea in questa cartella"])
        return CmdResult((await undo.undo_last(root, self.toolbox.confirm)).splitlines())

    async def _c_ripara(self, rest: str, *_: Any) -> CmdResult:
        from . import watchdog
        rep = await watchdog.run(self.router, self.free, self.data, Path(self.router.home))
        lines = rep.lines()
        core = getattr(self.agent, "core", None)
        if not rep.problems:
            return CmdResult(lines)
        if rest.lower() in ("solo", "no", "senza") or core is None or not core.active:
            return CmdResult(lines + ["(Claude non coinvolto: correggi a mano o usa /ripara con il cervello acceso)"])
        if self.agent.kind == kinds.CHAT:
            return CmdResult(lines + ["→ per farli correggere a Claude serve Code"], go_code=True)
        return CmdResult(lines + ["→ passo i problemi a Claude (ogni modifica rischiosa ti chiede Sì/No)"],
                         submit=rep.claude_prompt(Path(self.router.home)))

    # ------------------------------------------------------------------ Claude Code
    # ------------------------------------------------------------------ diagnostica
    async def _c_diagnostica(self, rest: str, *_: Any) -> CmdResult:
        from . import diagnostics
        live = diagnostics.wants_live(rest)
        return CmdResult(diagnostics.report(await diagnostics.run_all(self.router, self.free, self.data, live=live), live))

    _c_diag = _c_diagnostica

    # ------------------------------------------------------------------ quota e orchestratore
    async def _c_quota(self, rest: str, *_: Any) -> CmdResult:
        if rest.lower() in ("riprova", "retry", "reset"):
            n = self.router.reset_cooldowns()
            return CmdResult([f"cooldown azzerati su {n} slot: al prossimo messaggio li riprovo (se la quota è ancora finita rispondono 429)"])
        lines = list(self.router.quota_text())
        core = getattr(self.agent, "core", None)
        if core is not None:   # abbonamento Claude (cervello): finestre 5 ore / 7 giorni dall'ultima risposta
            from .core import consumption, quota_lines
            lines += ["", "Abbonamento Claude (cervello):", *quota_lines(core.quota), *consumption(core.log_path)[:1]]
        return CmdResult(lines)

    _c_token = _c_quota

    # ------------------------------------------------------------------ cronologia
    async def _c_history(self, rest: str, *_: Any) -> CmdResult:
        wanted = {"attive": "attiva", "chiuse": "chiusa", "programmate": "programmata"}.get(rest)
        return CmdResult(history_lines(self.store, self.jobs.names(), wanted, self.agent.session.id if self.agent.session else ""))

    async def _c_resume(self, rest: str, *_: Any) -> CmdResult:
        found = self.store.load(rest or "ultima", self.agent.kind)
        if found is None:
            return CmdResult(["Chat non trovata (o prefisso ambiguo): vedi /history."])
        meta, msgs, summary = found
        if kinds.kind_of(meta) != self.agent.kind:   # nell'app ci ha già pensato webui._cross
            return CmdResult([kinds.NOT_HERE])
        pid = self.store.live_pid(meta.id)
        import os
        if pid and pid != os.getpid():
            return CmdResult([f"Questa chat è attiva nel processo {pid}: chiudila prima di riprenderla qui."])
        follow = getattr(self, "follow", None)
        if Path(meta.cwd) != self.workdir and self.agent.kind == kinds.CODE and follow is not None and follow(Path(meta.cwd)):
            self.workdir = self.agent.change_dir(meta.cwd)
            note = [f"✓ cartella di lavoro: {self.workdir}"]
        elif Path(meta.cwd) != self.workdir:
            note = [f"⚠ la chat era nella cartella {meta.cwd}, ora sei in {self.workdir}"]
        else:
            note = []
        self.agent.restore(meta, msgs, summary)
        last = [m for m in msgs if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) and m["content"].strip()][-2:]
        tail = [f"  {'tu' if m['role'] == 'user' else 'vabs'}: {' '.join(m['content'].split())[:160]}" for m in last]
        return CmdResult([f"✓ ripresa «{meta.title[:60]}» ({meta.messages} messaggi)", *note, *tail])

    async def _c_cartella(self, rest: str = "", *_: Any) -> CmdResult:
        """cambia la cartella di lavoro senza riavviare. Mai «/», cartelle di sistema o la home intera
        (la gabbia non può renderla privata/99): per quella resta --dir ~ all'avvio, scelta esplicita."""
        arg = rest.strip().strip('"').strip("'")
        if not arg:
            return CmdResult([f"cartella di lavoro: {self.workdir}", "  cambiala con: /cartella PERCORSO"])
        new = Path(os.path.expanduser(arg))
        if not new.is_absolute():
            new = self.workdir / new
        new = new.resolve()
        if not new.is_dir():
            return CmdResult([f"✗ cartella inesistente: {new}"])
        if new == new.parent or new == Path.home().resolve() or forbidden_workdir(new):
            return CmdResult([f"✗ {new} non può essere la cartella di lavoro (tutto il disco, la home o una cartella di "
                              "sistema): scegli la cartella di un progetto"])
        if new == self.workdir:
            return CmdResult([f"sei già in {new}"])
        try:
            self.agent.change_dir(new)
        except (OSError, ValueError) as e:   # niente è cambiato
            return CmdResult([f"✗ la cartella non si può aprire: {e}"])
        self.workdir = new
        return CmdResult([f"✓ cartella di lavoro: {new}", "  chat nuova (la precedente è in /history); .agentignore e "
                          "VABS.md sono quelli di questa cartella"])

    async def _c_allega(self, rest: str = "", *_: Any) -> CmdResult:
        """/allega → elenco numerato dei file recenti (Scrivania, Documenti, Scaricati…); /allega N o /allega PERCORSO
        copia il file in allegati/ e mette «[allegato: …]» nel campo di input (poi aggiungi la domanda)."""
        from vabs import attachments
        arg = rest.strip().strip('"').strip("'")
        if not arg:
            self._att = attachments.recent()
            if not self._att:
                return CmdResult(["nessun file nelle cartelle Scrivania/Documenti/Scaricati…", "  /allega PERCORSO per indicarne uno"])
            home = Path.home()
            return CmdResult(["file recenti (/allega N per allegarlo):", *[f"  {i}. {p.relative_to(home)}" for i, p in enumerate(self._att, 1)],
                              "  oppure: /allega PERCORSO (anche trascinando il file nel terminale)"])
        if arg.isdigit():
            lst = getattr(self, "_att", [])
            if not 1 <= int(arg) <= len(lst):
                return CmdResult(["✗ numero non valido: prima /allega per l'elenco"])
            src = lst[int(arg) - 1]
        else:
            src = Path(os.path.expanduser(arg.replace("\\ ", " ")))
            if not src.is_absolute():
                src = self.workdir / src
        ok, res = attachments.copy_file(self.workdir, src.resolve())
        if not ok:
            return CmdResult([f"✗ {res}"])
        return CmdResult([f"✓ allegato: {res}  (scrivi la domanda e premi Invio)"], fill=f"[allegato: {res}] ")

    async def _c_new(self, *_: Any) -> CmdResult:
        self.agent.new_session()
        return CmdResult(["✓ nuova chat (la precedente è in /history)"])

    # ------------------------------------------------------------------ solo gratuito
    async def _c_free(self, rest: str, *_: Any) -> CmdResult:
        parts = rest.split()
        if parts and parts[0] == "confirm":
            targets = parts[1:]
            if not targets:
                return CmdResult(["uso: /free confirm <provider...>  oppure  /free confirm all  (e  /free confirm stt)"])
            if targets == ["all"]:
                targets = sorted({v.subject for v in self.free.refresh() if v.code in ("NO_ATTESTATION", "ATTESTATION_EXPIRED")})
                if not targets:
                    return CmdResult(["Niente da confermare."])
            known = {s.name for s, _ in self.router.active_providers()} | {"stt"}
            bad = [t for t in targets if t not in known]
            if bad:
                return CmdResult([f"sconosciuti: {', '.join(bad)} (provider attivi: {', '.join(sorted(known - {'stt'}))})"])
            for t in targets:
                self.free.attest(t)
                if collegamenti.record(t):   # la stessa dichiarazione vale nella pagina Collegamenti
                    collegamenti.update(t, guard=self.free, plan=collegamenti.FREE)
            self.router.reload()
            self.free.refresh()
            return CmdResult([f"✓ confermato (valido {self.free.attest_days} giorni): {', '.join(targets)}. "
                              "Hai dichiarato che quegli account non hanno fatturazione/piani a pagamento.", self.free.report()])
        if parts and parts[0] == "recheck":
            await self.free.verify_live(0)
            self.router.reload()
            return CmdResult([self.free.report()])
        self.free.refresh(force=True)
        return CmdResult([self.free.report(), "Comandi: /free confirm <provider|all|stt> · /free recheck (verifica prezzi online)"])

    async def _c_collegamenti(self, *_: Any) -> CmdResult:
        """solo lo stato; si cambia dalla pagina o dal terminale del PC, mai da una chat."""
        return CmdResult(collegamenti.status_lines(log_path=self.router.log_path, guard=self.free, active=self.router.providers)
                         + ["Si cambiano da Impostazioni → Collegamenti (sul PC) o con ./vabs.sh --collegamenti"])

    async def _c_chiave(self, rest: str, *_: Any) -> CmdResult:
        """chiavi dei provider gratuiti inclusi (OpenRouter, NVIDIA, …) senza aprire .env.
        La chiave la digiti tu in un campo nascosto (mai al modello, mai dal web); prova reale; niente risposta = niente modifiche."""
        import os
        from .config import remove_env_var, set_env_var
        from .providers import BUILTIN, RETIRED
        parts = rest.lower().split()
        if not parts:
            rows = ["Chiavi dei provider gratuiti (facoltative: più ce ne sono, meno attese per i limiti):"]
            for n, sp in BUILTIN.items():
                on = "✓ presente" if os.getenv(sp.key_env) else "— manca"
                rows.append(f"  {n:<11}{on:<12}{KEY_PAGES.get(n, sp.free_evidence)}")
                rows += key_howto(n) if on != "✓ presente" else []
            for n, (_, why) in RETIRED.items():
                rows.append(f"  {n:<11}{'✗ chiuso':<12}{why}")
            return CmdResult(rows + ["Aggiungi: /chiave <nome> · togli: /chiave <nome> togli · istruzioni: /chiave <nome> come"])
        name = parts[0]
        spec = BUILTIN.get(name)
        if name in RETIRED:   # chiuso dal fornitore; si può solo togliere una chiave rimasta
            key_env, why = RETIRED[name]
            if len(parts) > 1 and parts[1] in ("togli", "rimuovi", "elimina") and os.getenv(key_env) is not None:
                if not await self.toolbox.confirm(f"Togliere la chiave di {name}?", f"Viene cancellata la riga {key_env} da .env."):
                    return CmdResult(["annullato"])
                remove_env_var(self.router.env_path, key_env)
                os.environ.pop(key_env, None)
                self.free.revoke(name)
                return CmdResult([f"✓ chiave di {name} tolta.", why])
            return CmdResult([why])
        if spec is None:
            more = f". {collegamenti.CATALOG[name].label}: Impostazioni → Collegamenti, oppure ./vabs.sh --collegamenti aggiungi" if name in collegamenti.CATALOG else ""
            return CmdResult([f"provider sconosciuto: {name} (inclusi: {', '.join(BUILTIN)})" + more])
        if len(parts) > 1 and parts[1] in ("come", "aiuto", "help", "istruzioni"):
            return CmdResult([f"Come attivare la chiave gratuita di {name}:"] + key_howto(name))
        tb = self.toolbox
        env_path = self.router.env_path
        before = env_path.read_text(encoding="utf-8") if env_path.exists() else None
        if len(parts) > 1 and parts[1] in ("togli", "rimuovi", "elimina"):
            if not await tb.confirm(f"Togliere la chiave di {name}?", f"Viene cancellata la riga {spec.key_env} da .env."):
                return CmdResult(["annullato"])
            collegamenti.remove(name, env_path, guard=self.free)
            self.router.reload()
            self.free.refresh()
            return CmdResult([f"✓ chiave di {name} tolta: il provider non viene più usato."])
        if getattr(tb, "ask_secret", None) is None or getattr(tb, "unattended", False) \
                or getattr(getattr(tb.ask_secret, "__self__", None), "secrets_remote", False):
            return CmdResult(["le chiavi si inseriscono solo dal PC (TUI o terminale), mai dal telefono o da un lavoro programmato"])
        auto = f"\nPoi la conferma si rinnova DA SOLA quando {name} stesso lo dimostra (i suoi avvisi di limite riservati ai piani gratuiti)." \
            if spec.free_signal else f"\nLa conferma vale {self.free.attest_days} giorni: poi V.A.B.S te la richiede."
        detail = (f"Provider: {name} · variabile {spec.key_env}\nDove prenderla: {KEY_PAGES.get(name, spec.free_evidence)}\n"
                  + ("Come attivarla:\n" + "\n".join(key_howto(name)) + "\n" if name in KEY_HOWTO else "")
                  + f"Piano gratuito documentato in: {spec.free_evidence}\n\n"
                  + ("Rispondendo SÌ dichiari che l'account NON ha fatturazione né piani a pagamento attivi." + auto
                     if spec.needs_attestation else "Si usano solo i modelli «:free» (prezzo zero verificato online)."))
        if not await tb.confirm(f"Aggiungere la chiave di {name}?", detail):
            return CmdResult(["annullato: nessuna modifica"])
        key = ((await tb.ask_secret(f"Incolla la chiave di {name} ({spec.key_env}). Non verrà mostrata né inviata al modello.")) or "").strip()
        if not key:
            return CmdResult(["nessuna chiave inserita (dal telefono non si può): nessuna modifica"])
        old_env, had = os.environ.get(spec.key_env), self.free.attestation_age(name) is not None
        from .providers import load_config, save_config
        cfg_before = load_config(self.router.home) if getattr(self.router, "home", None) else None
        notes: list[str] = []
        try:
            set_env_var(env_path, spec.key_env, key)
            os.environ[spec.key_env] = key
            collegamenti.forget(name)
            self.router.reload()
            if spec.needs_attestation:
                self.free.attest(name, how="utente (/chiave)")
            if cfg_before is not None:   # modelli predefiniti spariti dal catalogo → si scelgono quelli di oggi
                notes = await selfimprove.refresh_from_catalog(self.router, self.free, name)
            pings = await self.router.ping(every_model=True, provider=name)
            good = [lab.split("/", 1)[1] for lab, ok, _ in pings if ok]
            if not good:
                why = "; ".join(f"{lab}: {self.router.san.redact(info)[:100]}" for lab, _, info in pings) or "nessun modello configurato"
                raise ValueError(f"nessun modello risponde ({why})")
        except Exception as e:  # noqa: BLE001 - qualsiasi problema = tutto come prima
            if before is None:
                env_path.unlink(missing_ok=True)
            else:
                from .config import atomic_write
                atomic_write(env_path, before)
            if old_env is None:
                os.environ.pop(spec.key_env, None)
            else:
                os.environ[spec.key_env] = old_env
            if spec.needs_attestation and not had:
                self.free.revoke(name)
            if cfg_before is not None and notes:
                save_config(self.router.home, cfg_before)
            self.router.reload()
            self.free.refresh()
            return CmdResult([f"✗ chiave NON salvata, tutto come prima: {self.router.san.redact(str(e))[:300]}"])
        bad = self.free.problems(name)
        return CmdResult([*notes, f"✓ {name}: chiave salvata in .env (chmod 600), modelli attivi: {', '.join(good)}",
                          *([self.free.report()] if bad else [])])

    async def _c_providers(self, *_: Any) -> CmdResult:
        return CmdResult([(await self.toolbox._t_list_providers()).text])

    # ------------------------------------------------------------------ auto-miglioramento
    async def _c_tune(self, rest: str, *_: Any) -> CmdResult:
        ev = selfimprove.read_events(self.router.log_path)
        new, notes = selfimprove.propose_order(ev, self.router.task_order, local=selfimprove.local_providers(self.router))
        lines = notes or ["Ancora pochi dati: usa V.A.B.S per un po'."]
        changed = {t: (self.router.task_order[t], new[t]) for t in new if new[t] != self.router.task_order.get(t)}
        if not changed:
            return CmdResult(lines + ["L'ordine attuale è già il migliore secondo i dati."])
        for t, (a, b) in changed.items():
            lines.append(f"  {t}: {' > '.join(a)}  →  {' > '.join(b)}")
        if rest == "apply":
            selfimprove.apply_order(self.router.home, new)
            self.router.reload()
            lines.append("✓ ordine salvato in providers.local.json" + ("" if not self.free.violations else "\n" + self.free.report()))
        else:
            lines.append("Per applicare: /tune apply")
        return CmdResult(lines)

    async def _c_maintain(self, rest: str, *_: Any) -> CmdResult:
        """cerca e aggiorna le impostazioni (chiesto dall'utente); «prova» = solo guardare. «apply» si può ancora scrivere."""
        look = rest.strip().lower().lstrip("-") in ("prova", "guarda", "check", "dry-run")
        return CmdResult(await selfimprove.maintain(self.router, self.free, apply=not look, data=self.data))

    # ------------------------------------------------------------------ controllo del dispositivo
    async def _c_watch(self, rest: str, *_: Any) -> CmdResult:
        cfg = watcher.WatchConfig(self.data)
        sub, _, arg = rest.partition(" ")
        arg = arg.strip()
        if sub == "add":
            return CmdResult([f"✓ sorvegliata: {cfg.add(arg or self.workdir)} (la prima scansione crea il riferimento)"])
        if sub == "remove":
            return CmdResult(["✓ rimossa" if cfg.remove(arg or self.workdir) else "non era sorvegliata"])
        if sub in ("check", "summary"):
            if not cfg.paths:
                return CmdResult(["Nessuna cartella sorvegliata: /watch add <cartella>"])
            rep = await watcher.acheck(cfg, commit=True)
            text = rep.text
            if sub == "summary" and rep.interesting:
                text = await watcher.summarize(self.router, rep.text)
            return CmdResult([text])
        head = ["Cartelle sorvegliate:", *[f"  {p}" for p in cfg.paths]] if cfg.paths else ["Nessuna cartella sorvegliata."]
        return CmdResult(head + ["Uso: /watch add <cartella> · remove · check · summary"])

    # ------------------------------------------------------------------ lavori programmati
    async def _c_jobs(self, rest: str, *_: Any) -> CmdResult:
        sub, _, name = rest.partition(" ")
        name = name.strip()
        jobs = self.jobs.all()
        if sub in ("on", "off", "remove", "run"):
            job = self.jobs.get(name)
            if not job:
                return CmdResult([f"lavoro '{name}' non trovato"])
            if sub == "remove":
                self.jobs.remove(name)
                return CmdResult(scheduler.uninstall(name))
            if sub == "run":
                ok, err = _run_job_now(name)
                return CmdResult(["✓ avviato (vedi /history tra poco)" if ok else f"✗ {err}"])
            job.enabled = sub == "on"
            self.jobs.update(job)
            return CmdResult(scheduler.install(job) if job.enabled else scheduler.uninstall(name) + ["(definizione conservata: /jobs on " + name + " per riattivarlo)"])
        if not jobs:
            return CmdResult(["Nessun lavoro programmato.", "Crealo chiedendolo a V.A.B.S (\"ogni giorno alle 9 controlla...\") oppure:",
                              "  ./vabs.sh --job-add NOME --schedule \"daily 09:00\" --job-prompt \"...\""])
        nxt = scheduler.next_runs()
        return CmdResult([scheduler.describe(j) + (f"   prossima: {nxt[j.name]}" if j.name in nxt else "") for j in jobs])

    # ------------------------------------------------------------------ memoria di progetto
    async def _c_lingua(self, rest: str = "", *_: Any) -> CmdResult:
        """Lingua di V.A.B.S sul PC, ricordata per i prossimi avvii: it, en e le aggiuntive (con queste ciò che non è tradotto resta in inglese). Senza
        argomento: quella attiva e le altre. «aggiungi»/«togli» passano dallo strumento add_language (stesse regole e stesso Sì/No)."""
        verb, _, what = rest.strip().partition(" ")
        if verb.lower() in ("aggiungi", "add", "togli", "remove"):
            if not what.strip():
                return CmdResult([i18n.tr("Scrivi anche quale, per esempio: /lingua aggiungi polacco")])
            r = await self.toolbox.execute("add_language", {"language": what.strip(), "remove": verb.lower() in ("togli", "remove")})
            return CmdResult(r.text.splitlines())
        have = [*i18n.LANGS, *i18n.extras()]
        if not verb:
            return CmdResult([i18n.tr("Lingua: {0}. Per cambiarla: /lingua e il nome ({1})").format(languages.names(i18n.web_lang())[0], ", ".join(languages.names(c)[0] for c in have)),
                              i18n.tr("Per averne un'altra: /lingua aggiungi polacco, oppure chiedila a parole")])
        code = languages.find(rest)
        if code and code not in have:
            return CmdResult([i18n.tr("✗ {0} non c'è ancora: /lingua aggiungi {1}").format(languages.names(code)[0], languages.names(code)[1 if i18n.is_en() else 2])])
        if not code or not i18n.set_lang(code):
            return CmdResult([i18n.tr("✗ Lingua sconosciuta: {0} (ci sono: {1})").format(rest.strip()[:40], ", ".join(have))])
        lines = [i18n.tr("✓ Lingua: {0}").format(languages.names(code)[0])]
        if code not in i18n.LANGS:
            own = code not in languages.LANGUAGES or code in languages.SHIPPED   # i messaggi del programma ci sono solo per le lingue di serie
            lines.append(i18n.tr("risposte, voce, frase di avvio e messaggi in questa lingua; ciò che non è tradotto resta in inglese" if own else
                                 "risposte, voce e frase di avvio in questa lingua; i testi del terminale restano in inglese"))
        lines += await asyncio.to_thread(switch_voice_language, code, getattr(self, "data", None))
        return CmdResult(lines)

    async def _c_schermo(self, rest: str = "", *_: Any) -> CmdResult:
        """accende/spegne lo strumento screen_control (opt-in; ogni azione chiede comunque Sì/No)."""
        from . import screen
        return CmdResult(screen.switch(self.data, rest))

    async def _c_memory(self, *_: Any) -> CmdResult:
        p = self.workdir / "VABS.md"
        return CmdResult([p.read_text(encoding="utf-8")] if p.is_file() else ["Nessun VABS.md: chiedi a V.A.B.S di ricordare un fatto (strumento remember)."])

    async def _c_skill(self, rest: str = "", *_: Any) -> CmdResult:
        """skill di terzi installate in modo controllato (skill_import.py) + esiti delle skill."""
        from . import skill_import as si
        if self.data is None:
            return CmdResult(["cartella dati di V.A.B.S non disponibile"])
        root = Path(self.data) / "skills" / si.THIRD_DIR
        idx = getattr(self.agent, "skills", None)
        words = rest.split(maxsplit=1)
        op, arg = (words[0].lower() if words else ""), (words[1].strip() if len(words) > 1 else "")
        if op in ("installa", "install"):
            taken = {n for n, sk in (idx.skills().items() if idx is not None else []) if not sk.origin}
            try:
                plan = await asyncio.to_thread(si.prepare, arg, root, taken)
            except si.SkillImportError as e:
                return CmdResult([f"✗ skill non installata: {e}"])
            if plan.blocked:
                return CmdResult(["✗ skill RIFIUTATA per sicurezza (non si può forzare):", *plan.summary()])
            if not await self.toolbox.confirm(f"Installare la skill di terzi «{plan.name}»?", "\n".join(plan.summary())):
                return CmdResult(["installazione annullata: nulla è cambiato"])
            dest = await asyncio.to_thread(si.commit, plan, root)
            return CmdResult([f"✓ skill «{plan.name}» installata in {dest}", "V.A.B.S la proporrà a Claude quando il messaggio "
                              "c'entra, marcata «di terzi». Se un suo file cambia, smette di essere usata."])
        if op in ("togli", "rimuovi", "remove"):
            if not arg or not await self.toolbox.confirm(f"Togliere la skill di terzi «{arg}»?", f"Viene cancellata {root / arg}."):
                return CmdResult(["uso: /skill togli NOME (solo skill di terzi)"] if not arg else ["nulla è cambiato"])
            ok = await asyncio.to_thread(si.remove, arg, root)
            return CmdResult([f"✓ skill «{arg}» tolta" if ok else f"«{arg}» non è una skill di terzi installata"])
        if op == "esiti":
            rows = idx.report() if idx is not None else []
            return CmdResult(rows or ["nessun esito ancora: si conta dopo le verifiche automatiche e gli «annulla»"])
        own = sorted(n for n, sk in idx.skills().items() if not sk.origin) if idx is not None else []
        third = si.listing(root)
        out = [f"Skill proprie ({len(own)}): " + (", ".join(own) if own else "nessuna"),
               f"Skill di terzi ({len(third)}):", *(["  " + r for r in third] or ["  nessuna"])]
        if idx is not None and idx.rejected:
            out += ["Ignorate: " + "; ".join(f"{n} ({w})" for n, w in sorted(idx.rejected.items()))]
        return CmdResult(out + ["Comandi: /skill installa CARTELLA|https://github.com/…/tree/RIF/percorso · /skill togli NOME · /skill esiti"])

    async def _c_note(self, rest: str = "", *_: Any) -> CmdResult:
        """memoria lunga in un vault compatibile Obsidian."""
        from . import notes
        v = notes.vault_dir()
        if v is None:
            return CmdResult(["Memoria lunga spenta (VABS_NOTES=off)."])
        if rest.strip():
            hits = notes.search(rest, self.workdir)
            return CmdResult([notes.format_hits(hits)])
        d = notes.project_dir(self.workdir)
        n = len(list(d.glob("*.md"))) if d is not None and d.is_dir() else 0
        return CmdResult([f"Memoria lunga: {v} (questo progetto: {n} note in {d}).",
                          "Aprila con Obsidian («Apri cartella come vault») per leggere, correggere o aggiungere note: V.A.B.S le legge tutte.",
                          "Cerca: /note parole chiave"])

    # ------------------------------------------------------------------ voce
    async def _c_voice(self, rest: str, stop: asyncio.Event | None = None, on_level: Callable[[float, str], None] | None = None) -> CmdResult:
        self.free.refresh()
        self.free.assert_ok()                               # niente microfono se qualcosa non è gratuito
        text = await voice.listen(rest or languages.whisper(i18n.web_lang()), stop, on_level)
        return CmdResult([f"🎤 {text}"], fill=text)
