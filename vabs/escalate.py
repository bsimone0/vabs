"""
vabs/escalate.py — Ponte verso Claude Code (`claude -p`) per le richieste troppo difficili per i modelli gratuiti.

ECCEZIONE ESPLICITA alla regola "tutto gratuito", decisa dall'utente: Claude Code usa il SUO abbonamento.
Non passa dal router né dal FreeGuard (non è un provider di V.A.B.S); si spegne con `/cervello off` o VABS_CLAUDE=off.

Quando interviene (solo nelle sessioni presidiate, mai nei lavori programmati):
  1. la richiesta sembra difficile già in partenza (is_hard: parole come refactoring/architettura/da zero, richiesta lunga,
     oppure "chiedi a claude");
  2. il modello gratuito chiama lo strumento `chiedi_a_claude` (capisce da solo che non ce la fa);
  3. l'anti-stallo si arrende (2 cambi di strategia senza successo);
  4. tutti i provider gratuiti falliscono;
  5. a parole: «chiedi a Claude …», «usa Claude …» (niente comando).

 (audit di sicurezza): il ponte NON avvia più Claude (saltava i permessi). Restano qui le parti comuni usate dal
cervello (core.py): find_claude, child_env, DENY_TOOLS, is_hard, _kill. Claude lavora solo da core.py.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import signal
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import oscompat

TOOL_NAME = "chiedi_a_claude"

TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": ("Passa la richiesta dell'utente a Claude Code, un agente molto più capace (ma non gratuito). Usalo SOLO se il "
                        "compito è chiaramente oltre le tue capacità: modifiche su molti file, architettura, refactoring ampi, bug che "
                        "non riesci a trovare dopo tentativi seri. NON usarlo per domande semplici, letture o modifiche piccole. "
                        "Claude lavora da solo nella cartella e ti restituisce un riepilogo."),
        "parameters": {"type": "object", "properties": {
            "motivo": {"type": "string", "description": "perché il compito è troppo difficile per te (una riga)"},
            "dettagli": {"type": "string", "description": "cosa hai già scoperto o provato, utile a Claude (facoltativo)"}},
            "required": ["motivo"]},
    },
}

APPEND_PROMPT = (
    "Sei stato chiamato da V.A.B.S, un agente da terminale che usa modelli gratuiti, perché la richiesta era troppo difficile per lui. "
    "Lavori nella cartella corrente con permessi pieni: puoi modificare file ed eseguire comandi e test. Regole: rispondi in italiano; "
    "non leggere, stampare o modificare .env né file con chiavi o segreti né quelli elencati in .agentignore; niente sudo, niente "
    "git push, niente comandi distruttivi fuori dalla cartella di lavoro. Verifica il lavoro (test, se esistono). "
    "Alla fine scrivi un riepilogo di massimo 15 righe: cosa hai fatto, file toccati, test eseguiti ed esito, cosa resta da fare.")

_SECRET_GLOBS = ("./.env", "**/.env", "**/.env.*", "**/*.pem", "**/*.key", "**/*.p12", "**/*.pfx", "**/*.kdbx",
                 "**/id_rsa*", "**/id_ed25519*", "**/id_ecdsa*", "**/.ssh/**", "**/.gnupg/**", "**/.aws/**", "**/.netrc",
                 "**/.git-credentials", "**/.claude/.credentials.json")
# regole deny di Claude Code (valgono anche per Grep/Glob): seconda barriera dietro core.decide
DENY_TOOLS = [f"{t}({g})" for g in _SECRET_GLOBS for t in ("Read", "Edit", "Write")] + ["Bash(sudo:*)", "Bash(git push:*)"]

_HARD_WORDS = re.compile(
    r"\b(refactor\w*|rifattorizz\w*|architettur\w*|riprogett\w*|progetta\w*|migra\w*|porting|"
    r"da\s+zero|intero\s+progetto|tutto\s+il\s+progetto|"
    r"race\s+condition|deadlock|concorrenza|memory\s+leak|perdita\s+di\s+memoria|"
    r"non\s+riesc\w+\s+a|troppo\s+difficile|molto\s+complesso|complicat\w*)\b", re.I)
# «Claude,» conta solo come vocativo A INIZIO messaggio; «cervello Claude, squadra…» nel testo non è una richiesta
_ASK_CLAUDE = re.compile(r"\b(chiedi|passa|fai\s+fare|delega)\w*\s+(a|al|a\s+te)?\s*claude\b|^\W*(?:ehi\s+|hey\s+|ciao\s+)?claude\s*,|\busa\s+claude\b", re.I)
_SECRET_ENV = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)", re.I)
HARD_WORDS_LIMIT = 150


def find_claude() -> str | None:
    """Programma `claude`: VABS_CLAUDE_BIN, PATH, poi le cartelle dell'installatore ufficiale (~/.local/bin, ~/.claude/local).
    I servizi systemd utente (vabs-web) non hanno ~/.local/bin nel PATH: senza questo ripiego il cervello non partiva dal telefono.
    None anche quando la modalità di accesso a Claude non è consentita (claude_access): un solo punto di controllo."""
    from . import claude_access
    if claude_access.blocked():
        return None
    if env := os.getenv("VABS_CLAUDE_BIN"):
        return env
    if found := shutil.which("claude"):
        return found
    name = "claude.exe" if oscompat.IS_WIN else "claude"
    for cand in (Path.home() / ".local" / "bin" / name, Path.home() / ".claude" / "local" / name):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None


ASKED = "l'hai chiesto tu"


def is_hard(text: str) -> str:
    """Motivo per cui la richiesta va subito a Claude, o "" se V.A.B.S può provarci da solo."""
    if _ASK_CLAUDE.search(text):
        return ASKED
    n = len(text.split())
    if n > HARD_WORDS_LIMIT:
        return f"richiesta lunga ({n} parole)"
    m = _HARD_WORDS.search(text)
    if m and n >= 4:   # "refactoring?" da solo è una domanda, non un compito
        return f"compito complesso ('{m.group(0).lower()}')"
    return ""


def child_env() -> dict[str, str]:
    """Ambiente per claude: senza le chiavi dei provider di V.A.B.S (restano quelle di Anthropic/Claude per l'accesso)."""
    env = {}
    for k, v in os.environ.items():
        if _SECRET_ENV.search(k) and not k.startswith(("ANTHROPIC_", "CLAUDE_")):
            continue
        env[k] = v
    env.pop("VABS_AUTOSTART", None)
    from . import claude_access
    return claude_access.scrub_env(env)


@dataclass
class Outcome:
    ok: bool
    text: str
    seconds: float = 0.0
    turns: int = 0
    cost_usd: float | None = None


class ClaudeBridge:
    def __init__(self, data: Path | str | None = None, log_path: Path | str | None = None, binary: str | None = None) -> None:
        self.state_path = Path(data) / "claude.json" if data else None
        self.log_path = Path(log_path) if log_path else None
        self.binary = binary or find_claude()
        self.timeout = float(os.getenv("VABS_CLAUDE_TIMEOUT", "1800"))
        self.enabled = True
        self.busy = False
        if self.state_path and self.state_path.is_file():
            try:
                self.enabled = bool(json.loads(self.state_path.read_text(encoding="utf-8")).get("enabled", True))
            except (OSError, ValueError, AttributeError):
                pass
        if os.getenv("VABS_CLAUDE", "").lower() in ("off", "0", "no"):
            self.enabled = False

    # ------------------------------------------------------------------ stato
    @property
    def available(self) -> bool:
        return bool(self.binary) and (Path(self.binary).is_file() or shutil.which(self.binary) is not None)

    @property
    def active(self) -> bool:
        return self.enabled and self.available

    def set_enabled(self, on: bool) -> None:
        self.enabled = on
        if self.state_path:
            try:
                self.state_path.parent.mkdir(parents=True, exist_ok=True)
                self.state_path.write_text(json.dumps({"enabled": on}), encoding="utf-8")
            except OSError:
                pass

    def usage(self, days: float = 1.0) -> tuple[int, float]:
        """(chiamate, secondi) nelle ultime `days` giornate, dal log."""
        if not self.log_path or not self.log_path.is_file():
            return 0, 0.0
        since, n, secs = time.time() - days * 86400, 0, 0.0
        try:
            for ln in self.log_path.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if r.get("t", 0) >= since:
                    n, secs = n + 1, secs + float(r.get("seconds", 0))
        except OSError:
            pass
        return n, secs

    def status_lines(self) -> list[str]:
        n, secs = self.usage()
        state = ("ACCESO" if self.enabled else "SPENTO") + ("" if self.available else " (comando 'claude' non trovato)")
        return [f"Claude Code: {state}  · oggi {n} chiamate, {secs / 60:.0f} min",
                "Interviene da solo sulle richieste troppo difficili (non è gratuito: usa il tuo abbonamento).",
                "/claude on|off · /claude <richiesta> lo forza · VABS_CLAUDE=off lo spegne all'avvio"]

    # ------------------------------------------------------------------ prompt
    @staticmethod
    def build_prompt(request: str, reason: str, history: str = "", attempts: str = "") -> str:
        parts = [f"Richiesta dell'utente:\n{request.strip()}", f"Perché la passa V.A.B.S: {reason}"]
        if history.strip():
            parts.append("Conversazione recente con V.A.B.S (riassunta):\n" + history.strip())
        if attempts.strip():
            parts.append("Cosa ha già provato V.A.B.S:\n" + attempts.strip())
        return "\n\n".join(parts)

    # ------------------------------------------------------------------ esecuzione (disattivata)
    async def run(self, prompt: str, cwd: Path | str, ui: Any, reason: str = "",
                  redact: Callable[[str], str] | None = None) -> Outcome:
        """Il vecchio ponte avviava `claude -p --dangerously-skip-permissions`: Claude eseguiva comandi e modifiche SENZA
        passare da .agentignore, safety e Sì/No. Audit 2026-12-09: percorso tolto. Claude lavora solo dal cervello
        (core.py), dove ogni strumento passa da core.decide() e i comandi girano isolati."""
        self._log(reason, False, 0.0, 0, None, cancelled=True)
        return Outcome(False, "ponte legacy verso Claude Code disattivato per sicurezza (saltava i permessi): "
                              "accendi il cervello (/cervello on, VABS_CORE non «off»).")

    def _log(self, reason: str, ok: bool, seconds: float, turns: int, cost: Any, cancelled: bool = False) -> None:
        if not self.log_path:
            return
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            rec = {"t": time.time(), "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": "CLAUDE_ESCALATION", "reason": reason[:120],
                   "ok": ok, "seconds": round(seconds, 1), "turns": turns, "cost_usd": cost, "cancelled": cancelled}
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass


def _short(obj: Any) -> str:
    if isinstance(obj, dict):
        for k in ("file_path", "path", "command", "pattern", "description"):
            if obj.get(k):
                return str(obj[k]).replace("\n", " ")[:100]
    return ""


def _kill(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is not None:
        return
    try:
        if not hasattr(os, "killpg"):   # Windows: taskkill /T ferma anche il server MCP figlio di claude
            from . import oscompat
            oscompat.kill_tree(proc.pid, hard=True)
            return
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass


__all__ = ["ClaudeBridge", "Outcome", "is_hard", "child_env", "TOOL_NAME", "TOOL_SCHEMA", "APPEND_PROMPT", "DENY_TOOLS"]
