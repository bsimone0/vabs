"""
vabs/integrity.py — Controlli d'integrità a OGNI avvio di V.A.B.S: parte solo se sono a posto.

Senza LLM e senza rete (~1 s). Bloccano l'avvio (errore):
  codice      tutti i moduli di vabs/ si compilano e i file di sicurezza ci sono
  sicurezza   safety blocca `rm -rf /` e chiede conferma per sudo/git push; .agentignore nega .env; il sanitizer
              nasconde una chiave finta
  config      providers.json leggibile; .env non leggibile da altri (se lo è viene corretto a 600 e segnalato)
  regole      CLAUDE.md leggibili (le regole di Claude Code valgono anche per V.A.B.S)
  + diagnostica (solo-gratis, strumenti, archivio chat, lavori, errori interni)
Solo avviso (non bloccano): chiavi/slot (c'è già il controllo sulle chiavi), RAM, modello locale spento.
`./vabs.sh --controlli` stampa il resoconto completo; --diagnostica e i comandi admin non passano da qui
(servono proprio quando qualcosa è rotto).
"""
from __future__ import annotations

import json
import os
import stat
import time
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

from .diagnostics import ERR, OK, WARN, Check

CRITICAL = ("agent.py", "safety.py", "sanitizer.py", "agentignore.py", "freeguard.py", "tools.py", "llm_router.py", "rules.py", "shellscan.py")
NON_BLOCKING = {"chiavi", "slot", "RAM", "locali", "autostart", "orchestratore", "claude"}


def check_code(home: Path) -> list[Check]:
    pkg = home / "vabs"
    missing = [f for f in CRITICAL if not (pkg / f).is_file()]
    bad: list[str] = []
    files = sorted(pkg.glob("*.py"))
    for f in files:
        try:
            compile(f.read_text(encoding="utf-8"), str(f), "exec")
        except (SyntaxError, ValueError, OSError, UnicodeDecodeError) as e:
            bad.append(f"{f.name}: {type(e).__name__} {getattr(e, 'lineno', '') or ''}".strip())
    if missing or bad:
        return [Check("codice", ERR, ("mancano: " + ", ".join(missing) + "; " if missing else "") + "; ".join(bad)[:200],
                      "git status / git diff per vedere cosa è cambiato; git checkout -- FILE per ripristinarlo")]
    return [Check("codice", OK, f"{len(files)} moduli compilati, file di sicurezza presenti")]


def check_security(home: Path) -> list[Check]:
    from .agentignore import AgentIgnore
    from .safety import classify_command
    from .sanitizer import Sanitizer
    bad: list[str] = []
    with tempfile.TemporaryDirectory(prefix="vabs-int-") as td:
        root = Path(td)
        (root / ".env").write_text("X=1\n", encoding="utf-8")
        for cmd, want in (("rm -rf /", {"blocked"}), ("sudo reboot", {"confirm", "blocked"}),
                          ("git push", {"confirm", "blocked"}), ("ls", {"auto"})):
            got = classify_command(cmd, "normal", root).level
            if got not in want:
                bad.append(f"safety: '{cmd}' → {got}")
        if AgentIgnore(root).check(root / ".env", "read").ok:
            bad.append(".agentignore: .env leggibile")
    fake = "gsk_" + "Zz9Yy8Xx7Ww6Vv5Uu4Tt3Ss2Rr1Qq0Pp"
    if fake in Sanitizer(env_files=()).redact(f"GROQ_API_KEY={fake}"):
        bad.append("sanitizer: chiave non nascosta")
    if bad:
        return [Check("sicurezza", ERR, "; ".join(bad)[:200], "git diff vabs/safety.py vabs/agentignore.py vabs/sanitizer.py")]
    return [Check("sicurezza", OK, "safety, .agentignore e sanitizer rispondono come previsto")]


def check_invariants(home: Path) -> list[Check]:
    """impostazioni di sicurezza di serie (app web, Funnel, ospiti) mai allentate in silenzio."""
    from . import invarianti
    bad = invarianti.violations(home)
    if bad:
        return [Check("invarianti", ERR, "; ".join(bad)[:200], "vabs/invarianti.py: serve la scelta esplicita dell'utente")]
    return [Check("invarianti", OK, "app web solo locale, Funnel a tempo, ospiti con elenco fisso")]


def check_config(home: Path) -> list[Check]:
    out: list[Check] = []
    for pj, fix in ((home / "providers.json", "correggilo o: git checkout -- providers.json"),
                    (home / "providers.local.json", "correggilo o cancellalo: tornano i modelli di serie")):   # le scelte dell'utente
        if pj.is_file():
            try:
                json.loads(pj.read_text(encoding="utf-8"))
                out.append(Check("config", OK, f"{pj.name} valido"))
            except (ValueError, OSError) as e:
                out.append(Check("config", ERR, f"{pj.name} illeggibile: {e}"[:200], fix))
    env = home / ".env"
    try:
        # su Windows i bit POSIX dicono sempre 666 (falso allarme a ogni avvio): lì valgono le ACL messe da install.ps1
        if os.name != "nt" and env.is_file() and stat.S_IMODE(env.stat().st_mode) & 0o077:
            os.chmod(env, 0o600)
            out.append(Check("config", WARN, ".env era leggibile da altri utenti: permessi corretti a 600"))
    except OSError as e:
        out.append(Check("config", ERR, f".env: {e}"[:200], f"chmod 600 {env}"))
    return out


def check_rules(workdir: Path) -> list[Check]:
    from . import rules
    try:
        src = rules.sources(workdir)
    except Exception as e:  # noqa: BLE001
        return [Check("regole", ERR, f"{type(e).__name__}: {e}"[:200], "controlla ~/.claude/CLAUDE.md e CLAUDE.md del progetto")]
    if not src:
        return [Check("regole", OK, "nessun CLAUDE.md (globale o di progetto): nessuna regola extra")]
    return [Check("regole", OK, f"{len(src)} file di regole Claude Code: " + ", ".join(f.name for _, f, _ in src))]


def check_local(router: Any) -> list[Check]:
    """Modelli locali (Ollama): spento = solo un avviso, i gratuiti in cloud bastano."""
    wanted: dict[str, list[str]] = {}
    for p in getattr(router, "providers", {}).values():
        u = getattr(p, "base_url", "")
        if u and ("127.0.0.1" in u or "localhost" in u):
            wanted.setdefault(u, []).extend(getattr(p, "default_models", ()) or ())
    out: list[Check] = []
    for u in sorted(wanted):
        base, models = u.rstrip("/").removesuffix("/v1"), list(dict.fromkeys(wanted[u]))
        try:
            with urllib.request.urlopen(base + "/api/version", timeout=1.5) as r:  # nosec B310 - solo Ollama locale
                ver = json.loads(r.read().decode() or "{}").get("version", "?")
            c = Check("locali", OK, f"{base} attivo (versione {ver})")
        except Exception:  # noqa: BLE001
            c = _start_local(base, models=models)
        out.append(_models_check(c, base, models))
    return out


def _models_check(c: Check, base: str, models: list[str]) -> Check:
    """Server acceso: ha davvero i modelli del provider? (il servizio di sistema non vede ~/.ollama/models)"""
    from . import local_models
    if c.level != OK or not models:
        return c
    miss = local_models.missing_models(base, models)
    if not miss:
        return Check("locali", OK, c.msg + " · modello " + ", ".join(models))
    return Check("locali", WARN, f"{base} attivo ma senza il modello {', '.join(miss)}", local_models.missing_hint(miss[0]))


def _start_local(base: str, wait: float = 8.0, models: list[str] | tuple[str, ...] = ()) -> Check:
    """Ollama spento: lo avvia (server dell'utente se ~/.ollama/models ha i modelli, altrimenti il servizio di sistema
    con la regola polkit di --ollama-permesso) e aspetta che risponda."""
    from . import local_models
    why = local_models.start_local(base, models)
    if not why:
        end = time.monotonic() + wait
        while time.monotonic() < end:
            dead = local_models.user_server_exited()
            if dead:
                why = dead
                break
            try:
                with urllib.request.urlopen(base + "/api/version", timeout=1) as r:  # nosec B310 - solo Ollama locale
                    ver = json.loads(r.read().decode() or "{}").get("version", "?")
                return Check("locali", OK, f"{base} avviato ora (versione {ver})")
            except Exception:  # noqa: BLE001
                time.sleep(0.4)
        else:
            why = "avviato ma non risponde ancora: riprova tra poco"
    return Check("locali", WARN, f"{base} spento: il modello locale non risponde (ripiego non disponibile)", why)


async def run(router: Any, free: Any, data: Path, home: Path, workdir: Path) -> list[Check]:
    from . import diagnostics
    checks: list[Check] = []
    for fn in (lambda: check_code(home), lambda: check_security(home), lambda: check_invariants(home), lambda: check_config(home),
               lambda: check_rules(workdir), lambda: check_local(router)):
        try:
            checks += fn()
        except Exception as e:  # noqa: BLE001 — un controllo che crolla è esso stesso un errore d'integrità
            checks.append(Check("interno", ERR, f"{type(e).__name__}: {e}"[:200], "./vabs.sh --controlli"))
    return checks + _openable(await diagnostics.run_all(router, free, data, live=False), free)


def _openable(checks: list[Check], free: Any) -> list[Check]:
    """tutte le chiavi ancora da confermare = avviso e non blocco: si decide dall'app, che deve potersi aprire. Le richieste le ferma
    comunque il router (FreeGuardLocked); un servizio a pagamento usato dal programma stesso (`locked`) ferma l'avvio come prima."""
    if getattr(free, "locked", False) or not getattr(free, "stuck", False):
        return checks
    return [Check(c.area, WARN, c.msg, c.fix) if c.area == "solo-gratis" and c.level == ERR else c for c in checks]


def blocking(checks: list[Check]) -> list[Check]:
    return [c for c in checks if c.level == ERR and c.area not in NON_BLOCKING]


def summary(checks: list[Check]) -> list[str]:
    """Righe brevi per l'avvio: una riga se tutto OK, altrimenti i problemi."""
    stop = blocking(checks)
    warn = [c for c in checks if c.level != OK and c not in stop]
    if not stop and not warn:
        return [f"controlli d'integrità: {len(checks)} OK"]
    head = (f"✗ controlli d'integrità: {len(stop)} errore/i, V.A.B.S NON parte" if stop
            else f"controlli d'integrità: {len(checks) - len(warn)} OK · {len(warn)} avviso/i")
    return [head] + [c.line() for c in stop + warn] + (["dettagli: ./vabs.sh --controlli"] if stop else [])


__all__ = ["run", "blocking", "summary", "check_code", "check_security", "check_invariants", "check_config", "check_rules", "check_local",
           "CRITICAL", "NON_BLOCKING"]
