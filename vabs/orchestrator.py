"""
vabs/orchestrator.py — Sceglie da solo la "difficoltà" (task del router) di ogni richiesta. Gratuito: nessuna chiamata LLM.

  fast  → chiacchiere e domande brevi, nessun file/codice: parte dai modelli leggeri (Groq) e risparmia la quota di Gemini
  smart → lavoro vero (codice, file, comandi, errori, richieste lunghe): parte dai modelli migliori
  long  → conversazione già molto lunga: parte dai provider con contesto ampio

Regole prudenti: nel dubbio 'smart'. Se un turno 'fast' si rivela non banale (il modello chiede uno strumento),
l'agente passa a 'smart' per i passi successivi (vedi Agent.run_turn). Sempre automatico (i comandi /fast /smart /long /auto sono stati tolti in).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .config import atomic_write

FAST_MAX_CHARS = 90          # oltre, la richiesta è "articolata": smart
FAST_MAX_CTX_TOKENS = 2500   # Groq free accetta ~5K token per richiesta (system prompt + strumenti inclusi): oltre non ci sta
LONG_CTX_TOKENS = 14000      # cronologia già grande: meglio chi ha contesto ampio

# verbi/nomi che indicano lavoro sul progetto (italiano e inglese)
_WORK = re.compile(
    r"\b(file|cartella|directory|codice|script|funzion\w*|class\w*|modul\w*|bug|error\w*|errore|eccezion\w*|traceback|test\w*|"
    r"readme|config\w*|implement\w*|scrivi|riscrivi|modific\w*|cambia\w*|correg\w*|sistem\w*|aggiung\w*|rimuov\w*|togli|elimin\w*|"
    r"crea\w*|genera\w*|leggi|apri|cerca|trova|analizz\w*|spiega\w*|riassum\w*|confront\w*|installa\w*|esegui|lancia\w*|avvia|"
    r"commit|git|pip|npm|bash|comando|refactor\w*|debug\w*|fix|vai|continua|procedi|ripeti|riprova|"
    r"provider|modello|api|web|sito|url|http)\b", re.I)
_CODEY = re.compile(r"(```|`[^`]+`|\w+\.(py|md|json|sh|txt|toml|yml|yaml|js|ts|html|css)\b|[/\\~]\w|\$\(|&&|\|\|)")


# parole troppo comuni per essere un indizio (e saluti): non si imparano mai
_STOP = set("""come cosa sono sei stai stato anche allora ancora altro altri bene bravo buon buona buongiorno buonasera buonanotte
ciao dammi dimmi della delle degli dello dove ecco fammi fare fatto grazie hanno hello io lui lei loro molto negli nella nello
niente noi nulla perch perché poco potresti puoi quale quali quando quanto questa queste questi questo quindi sempre solo
sono stessa stesso tanto tutti tutto ultimo una uno vorrei voglio okay perfetto davvero certo giusto bene male""".split())
_WORD = re.compile(r"[a-zàèéìòù]{4,}")
MIN_HITS = 2        # una parola diventa "indizio di lavoro" dopo 2 conferme (evita di imparare per un caso isolato)
MAX_WORDS = 300


class Learner:
    """Impara DAI FATTI quali parole indicano lavoro vero: se un messaggio classificato 'fast' ha poi richiesto strumenti,
    le sue parole (meno quelle comuni) guadagnano un voto; a MIN_HITS voti la parola manda i messaggi futuri su 'smart'.
    Sono solo DATI (JSON in ~/.local/share/vabs/orchestrator.json), mai codice. Con path=None resta in memoria."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else None
        self.counts: dict[str, int] = {}
        self.forgotten: set[str] = set()
        if self.path and self.path.is_file():
            try:
                d = json.loads(self.path.read_text(encoding="utf-8"))
                self.counts = {str(k): int(v) for k, v in (d.get("counts") or {}).items()}
                self.forgotten = {str(w) for w in d.get("forgotten") or []}
            except (OSError, ValueError, AttributeError):
                pass   # file rovinato: si riparte da zero, nessun danno

    def active(self) -> set[str]:
        return {w for w, n in self.counts.items() if n >= MIN_HITS and w not in self.forgotten}

    @staticmethod
    def words(text: str) -> set[str]:
        return {w for w in _WORD.findall((text or "").lower()) if w not in _STOP and not _WORK.search(w)}

    def learn(self, text: str) -> list[str]:
        """Dà un voto alle parole del messaggio. Restituisce quelle appena diventate attive."""
        if getattr(self, "private", False):
            return []
        before = self.active()
        for w in self.words(text):
            if w not in self.forgotten:
                self.counts[w] = self.counts.get(w, 0) + 1
        if len(self.counts) > MAX_WORDS:   # tiene le più confermate
            keep = sorted(self.counts.items(), key=lambda kv: -kv[1])[:MAX_WORDS]
            self.counts = dict(keep)
        self._save()
        return sorted(self.active() - before)

    def _save(self) -> None:
        if self.path:
            try:
                atomic_write(self.path, json.dumps({"counts": self.counts, "forgotten": sorted(self.forgotten)}, ensure_ascii=False, indent=1))
            except OSError:
                pass


# lavoro sul PC/progetto o seguito di un lavoro: resta al cervello Claude (le domande generali vanno ai gratuiti)
_PROJECT = re.compile(
    r"\b(file|cartella|directory|codice|script|funzion\w*|class[ei]|modul\w*|bug|errore|eccezion\w*|traceback|test\w*|"
    r"readme|config\w*|implement\w*|programm\w*|modific\w*|correg\w*|sistem\w*|aggiung\w*|rimuov\w*|togli|elimin\w*|"
    r"installa\w*|esegui|lancia\w*|avvia|commit|git|pip|npm|bash|comando|terminale|refactor\w*|debug\w*|fix|vai|continua|"
    r"procedi|ripeti|riprova|provider|modell\w*|api|vabs|v\.a\.b\.s|claude|server|servizio|log|ripara\w*|quota|pc|computer)\b",
    re.I)
GENERAL_MIN_CHARS = 12   # sotto è un seguito («e perché?», «ok fallo»): decide il contesto, resta a chi rispondeva


def is_general(text: str) -> bool:
    """Domanda generale (ricette, cultura, consigli, traduzioni…) senza lavoro sul PC/progetto: la può fare un modello gratuito."""
    t = (text or "").strip()
    return (GENERAL_MIN_CHARS <= len(t) <= 400 and t.count("\n") < 3
            and not _CODEY.search(t) and not _PROJECT.search(t))


# saluti/ringraziamenti/conferme veri. Un messaggio breve che NON è questo («Frase dal telefono») è ambiguo:
# lo fanno i gratuiti ma Haiku ricontrolla (prima un 3B rispose «Chiamata in corso.» senza controllo).
_GW = (r"(?:ciao|salve|hey|ehi|ei|buon\w*|buona\w*|grazie\w*|prego|ok\w*|va bene|perfetto|ottimo|bene|benissimo|bravo|brava|"
       r"come (?:stai|va|va la vita)|tutto (?:bene|ok)|chi sei|cosa sai fare|che sai fare|arrivederci|a dopo|a presto|notte|"
       r"sì|si|no|d'accordo|capito|esatto|giusto|wow|hello|hi|thanks|thank you|bye|mille|tante|davvero|a te|anche a te|"
       r"v\.?a\.?b\.?s\.?|vabs|agente|amico|allora|ancora|tutto|così|cosi|e tu|te|tu)")
_GREETING = re.compile(rf"^{_GW}(?:[\s,!?.;:)]+{_GW})*[\s!?.,;:)]*$", re.I)


def is_greeting(text: str) -> bool:
    """Saluto, ringraziamento o conferma riconoscibile (risposta ovvia: nessuna revisione)."""
    return bool(_GREETING.match((text or "").strip()))


def classify(text: str, ctx_tokens: int = 0, learned: set[str] | frozenset[str] = frozenset()) -> tuple[str, str]:
    """Restituisce (task, motivo)."""
    t = (text or "").strip()
    if ctx_tokens >= LONG_CTX_TOKENS:
        return "long", f"conversazione lunga (~{ctx_tokens} tk)"
    if len(t) > 400 or t.count("\n") >= 3:
        return "smart", "richiesta lunga"
    if _CODEY.search(t):
        return "smart", "riferimenti a file/codice/comandi"
    if _WORK.search(t):
        return "smart", "richiesta di lavoro sul progetto"
    hit = sorted(set(_WORD.findall(t.lower())) & set(learned))
    if hit:
        return "smart", f"parola imparata: {hit[0]}"
    if len(t) <= FAST_MAX_CHARS and ctx_tokens <= FAST_MAX_CTX_TOKENS:
        return "fast", "messaggio breve senza lavoro sul progetto"
    return "smart", "default"
