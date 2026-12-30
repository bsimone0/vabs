"""
Smistamento delle richieste col cervello acceso: CHI risponde (gratuiti, Claude Haiku, Claude Sonnet) e con quanto
ragionamento. Prima le PAROLE CHIAVE (zero token): regole fisse (escalate.is_hard) e parole imparate; solo se non bastano
una domanda brevissima a Haiku (misurata: ~900 token, ~0,0002 $, ~2 s), che restituisce anche le parole chiave della
scelta → imparate (dopo MIN_HITS conferme concordi la stessa scelta si fa senza Haiku).
i modelli Claude NON sono più fissi: Haiku sceglie tra quelli del piano letti dal CLI (claude_models.Catalog, si aggiorna
da solo se il piano cambia) e indica anche le skill utili (skills.SkillIndex: l'elenco si rifà da solo se ne aggiungi).

review: Haiku ricontrolla le risposte dei gratuiti alle domande generali; bocciata → risponde Claude e le parole della
domanda vengono legate a Claude (punish), così la volta dopo non si riprova coi gratuiti.
Niente testo nei log: solo metadati e costo (logs/claude_core.jsonl, evento TRIAGE).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from .kinds import LOCAL_ONLY
from .orchestrator import _STOP, _WORD

EFFORTS = ("low", "medium", "high")
GENERIC = set("richiesta richieste domanda domande problema problemi risposta risposte volte modo cose aiuto".split())
BLOCK_DAYS = 7         # parole tolte ai gratuiti dopo una bocciatura: si riprova dopo 7 giorni o quando la squadra cambia
MIN_HITS = 2          # una parola decide da sola dopo 2 scelte concordi di Haiku
MAX_WORDS = 400
LEARN_MAX_WORDS = 25  # le parole imparate decidono solo per richieste brevi; quelle lunghe le giudica Haiku
TIMEOUT = float(os.getenv("VABS_TRIAGE_TIMEOUT", "40"))

_CHANGE_VERB = re.compile(r"\b(modific\w*|correg\w*|aggiung\w*|implement\w*|scriv\w*|crea\w*|rifa\w*|refactor\w*|"
                          r"sistem\w*|ripar\w*|fix\w*|cambi\w*|riscriv\w*|elimin\w*|rimuov\w*|togli\w*|sposta\w*)\b", re.I)
_CODE_OBJ = re.compile(r"\b(codice|funzion\w*|script|test\w*|class[ei]|modul\w*|bug|metodo|api|endpoint|parser|"
                       r"programma|libreria|import)\b|\.(py|js|ts|sh|go|rs|java|c|cpp|html|css)\b|\w+\(\)", re.I)


_SECURITY = re.compile(
    r"\b(sicurezz\w*|aggir\w*|attacc\w*|vulnerab\w*|injection|iniezion\w*|sanitiz\w*|permess\w*|autentic\w*|"
    r"autorizz\w*|password|token|segret\w*|cifr\w*|crittograf\w*|firewall|guardia|safety|agentignore|heredoc|"
    r"sudo|exploit|escape|whitelist|blacklist|allowlist|blocklist)\b", re.I)


# confronto 2026-12-08: «crea da zero una guardia» su Opus xhigh = 28 min e 4,4 $ (Claude diretto 2,1 $); Sonnet
# high + attaccante = 0 aggiramenti, 0,9 $. I compiti difficili vanno al modello MEDIO ragionamento alto; il più potente
# solo se lo chiedi («usa opus», «massima potenza») o con VABS_HARD_TIER=3.
HARD_TIER = int(os.getenv("VABS_HARD_TIER", "2"))
_WANT_TOP = re.compile(r"\b(opus|fable|modello\s+pi[uù]\s+potente|massima\s+potenza|massimo\s+ragionamento)\b", re.I)


def hard_tier(text: str) -> int:
    return 3 if _WANT_TOP.search(text or "") else HARD_TIER


def is_security(text: str) -> bool:
    """richiesta che tocca codice di SICUREZZA (Z2: Haiku low scrisse un controllo aggirabile)."""
    return bool(_SECURITY.search(text or ""))


def is_code_change(text: str) -> bool:
    """Richiesta che chiede di MODIFICARE codice (non solo leggerlo o spiegarlo)."""
    t = text or ""
    return bool(_CHANGE_VERB.search(t) and _CODE_OBJ.search(t))


def decide_prompt(models: str, aliases: list[str], skills: str = "") -> str:
    """Prompt dello smistamento costruito sui modelli DEL PIANO (dal più leggero al più potente) e sulle skill presenti."""
    sk = (',"skill":["nomi dall\'elenco skill, SOLO se la richiesta ne ha davvero bisogno, max 2"]' if skills else "")
    return ("Smisti le richieste di un assistente che lavora sul PC e sul progetto software dell'utente. Rispondi SOLO con JSON: "
            '{"chi":"gratis|' + "|".join(aliases) + '","ragionamento":"low|medium|high","parole":["2-3 parole SINGOLE copiate '
            'dalla richiesta, le più tipiche dell\'argomento (niente verbi generici, niente frasi)"]' + sk + "}. "
            "gratis = domande generali non sul PC: cultura, ricette, consigli, traduzioni, chiacchiere. Altrimenti un modello "
            "Claude, dal più leggero al più potente:\n" + models + "\nScegli il PIÙ LEGGERO che basta (i più potenti consumano "
            "l'abbonamento più in fretta): il più leggero per compiti semplici sul computer o sul progetto (leggere, cercare, "
            "piccoli comandi, modifiche minime); i più potenti solo per codice difficile, piani lunghi, problemi complessi. "
            "ragionamento high solo se serve davvero." + ("\nSkill disponibili:\n" + skills if skills else ""))
REVIEW_PROMPT = (
    "Controlli la risposta di un modello piccolo a una domanda. Rispondi SOLO con JSON: "
    '{"ok":true|false,"motivo":"max 12 parole"}. ok=false solo se è sbagliata, gravemente incompleta, fuori tema o un '
    "rifiuto, o se la domanda è ambigua e la risposta inventa un senso invece di chiedere cosa si intende. "
    "Stile e lunghezza non contano.")


@dataclass
class Decision:
    chi: str                 # gratis | alias di un modello Claude del piano (haiku, sonnet, opus, fable, …)
    effort: str = "medium"
    source: str = ""         # parole | imparato | haiku | ripiego
    words: list[str] = field(default_factory=list)
    skills: list[str] | None = None   # None = lo smistamento non si è espresso (decide l'indice delle skill)

    @property
    def model(self) -> str | None:
        return None if self.chi == "gratis" else self.chi


def _json(text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}


class Triage:
    def __init__(self, data: Path | str | None, binary: str | None = None, log_path: Path | str | None = None,
                 runner: Callable[[str, str], Awaitable[dict[str, Any]]] | None = None,
                 team_file: Path | str | None = None, catalog: Any = None, skills: Any = None) -> None:
        from .claude_models import Catalog
        self.catalog = catalog if catalog is not None else Catalog(None)
        self.skills = skills                                        # SkillIndex o None
        self.team_file = Path(team_file) if team_file else None   # providers.json: se cambia, la squadra è cambiata
        self.path = Path(data) / "triage.json" if data else None
        self.binary = binary
        self.log_path = Path(log_path) if log_path else None
        self.runner = runner or (self._run_claude if binary else None)
        self.words: dict[str, dict[str, Any]] = {}
        if self.path and self.path.is_file():
            try:
                self.words = dict(json.loads(self.path.read_text(encoding="utf-8")).get("words") or {})
            except (OSError, ValueError, AttributeError):
                self.words = {}

    # ------------------------------------------------------------------ parole chiave
    def team_sig(self) -> str:
        import hashlib
        try:
            if not self.team_file:
                return ""
            own = self.team_file.with_name("providers.local.json")   # i modelli aggiunti dall'app stanno qui
            return hashlib.sha1(self.team_file.read_bytes() + (own.read_bytes() if own.is_file() else b""), usedforsecurity=False).hexdigest()[:12]
        except OSError:
            return ""

    def expire(self) -> list[str]:
        """Sblocca le parole tolte ai gratuiti se è cambiata la squadra (nuovo modello) o sono passati BLOCK_DAYS."""
        sig, now = self.team_sig(), time.time()
        gone = [w for w, r in self.words.items() if (b := r.get("block")) and (now > b.get("until", 0) or b.get("team") != sig)]
        for w in gone:
            del self.words[w]   # si riparte da zero: Haiku sceglie di nuovo e (se gratis) ricontrolla la risposta
        if gone:
            self.save()
        return gone

    def match(self, text: str) -> Decision | None:
        self.expire()
        low = (text or "").lower()
        if len(low.split()) > LEARN_MAX_WORDS:   # «file», «test», «python» non dicono quanto è difficile un compito lungo
            return None
        hits = [(w, r) for w, r in self.words.items() if r.get("n", 0) >= MIN_HITS and re.search(rf"\b{re.escape(w)}\b", low)]
        if not hits:
            return None
        chi = max((r["chi"] for _, r in hits), key=self.rank)   # nel dubbio vince il più capace
        eff = max((r.get("rag", "medium") for _, r in hits), key=lambda e: EFFORTS.index(e) if e in EFFORTS else 1)
        return Decision(chi, eff, "imparato", [w for w, _ in hits])

    def learn(self, text: str, words: list[str], chi: str, effort: str, hits: int = 1) -> list[str]:
        low, new = (text or "").lower(), []
        if getattr(self, "private", False):   # in incognito non si impara dai messaggi
            return new
        flat = [x for w in words or [] for x in (str(w).split() if len(str(w).split()) > 2 else [str(w)])]
        for w in flat:   # frasi lunghe → parole singole (riusabili)
            w = w.strip(" .,;:!?«»\"'").lower()
            if len(w) < 4 or w in _STOP or w in GENERIC or w not in low or len(w) > 40:
                continue
            r = self.words.get(w)
            if r and r.get("chi") == chi:
                r["n"] = max(r.get("n", 0) + 1, hits)
                r["rag"] = effort
            else:
                self.words[w] = {"chi": chi, "rag": effort, "n": hits}
            self.words[w]["t"] = int(time.time())
            new.append(w)
        if len(self.words) > MAX_WORDS:
            for w, _ in sorted(self.words.items(), key=lambda x: (x[1].get("n", 0), x[1].get("t", 0)))[:len(self.words) - MAX_WORDS]:
                del self.words[w]
        self.save()
        return new

    def punish(self, text: str) -> list[str]:
        """I gratuiti hanno sbagliato: le parole della domanda vanno a Claude Haiku FINCHÉ la squadra non cambia (Claude
        intanto cerca un modello gratuito migliore) o per BLOCK_DAYS giorni; poi si riprova coi gratuiti."""
        cand = [w for w in _WORD.findall((text or "").lower()) if w not in _STOP and w not in GENERIC]
        cand = sorted(set(cand), key=len, reverse=True)[:3]
        new = self.learn(text, cand, self.catalog.best(1), "medium", hits=MIN_HITS)
        block = {"until": time.time() + BLOCK_DAYS * 86400, "team": self.team_sig()}
        for w in new:
            self.words[w]["block"] = block
        self.save()
        return new

    def rank(self, chi: str) -> int:
        return 0 if chi == "gratis" else self.catalog.tier(chi)

    def save(self) -> None:
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"words": self.words}, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    # ------------------------------------------------------------------ decisione
    async def decide(self, text: str, redact: Callable[[str], str] | None = None) -> Decision:
        """ (proposta «più capace»): una MODIFICA di codice va almeno al modello medio (sonnet), ragionamento ≥ medium.
        Haiku resta per leggere/spiegare (in Z1-Z2 Haiku low su codice: Sì/No falsi e un aggiramento di sicurezza)."""
        d = await self._decide(text, redact)
        if d.chi != "gratis" and self.catalog.tier(d.chi) < 2 and is_code_change(text):
            d.chi = self.catalog.best(2)
            d.effort = d.effort if d.effort in ("medium", "high") else "medium"
            d.source = (d.source + "; modifica di codice → almeno " + d.chi) if d.source else d.chi
        if d.chi != "gratis" and is_security(text) and (is_code_change(text) or self.catalog.tier(d.chi) >= 2):
            if self.catalog.tier(d.chi) < 2:   # codice di sicurezza → almeno sonnet
                d.chi = self.catalog.best(2)
            # ragionamento «medium» (non più forzato a high): la revisione da attaccante INDIPENDENTE (Sonnet, dopo la
            # modifica, verify.redteam) resta. Benchmark 14/12: T5 sicurezza 3× il tempo di Claude Code a pari risultato;
            # ricerca: high ≈ 2,5× token di uscita con gli stessi risultati. Se Claude manca la verifica lo dice.
            d.effort = d.effort if d.effort in ("medium", "high", "xhigh", "max") else "medium"
            d.source = (d.source + "; " if d.source else "") + "sicurezza → almeno sonnet + revisione da attaccante"
        return d

    async def _decide(self, text: str, redact: Callable[[str], str] | None = None) -> Decision:
        from .escalate import ASKED, is_hard
        cat = self.catalog
        if why := is_hard(text):
            if why == ASKED:   # «chiedi a Claude» = Claude sì, ma il modello lo sceglie il triage (non opus fisso)
                d = await self._decide_rest(text, redact)
                if d.chi == "gratis":
                    d.chi, d.source = cat.best(1), (d.source + "; chiesto Claude → " + cat.best(1))
                return d
            # difficile → modello più forte ma ragionamento medium (prima high: ~2,5× token, stessi risultati)
            return Decision(cat.best(hard_tier(text)), "medium", "parole", [why])
        return await self._decide_rest(text, redact)

    async def _decide_rest(self, text: str, redact: Callable[[str], str] | None = None) -> Decision:
        from .orchestrator import is_general
        cat = self.catalog
        d = self.match(text)
        # domanda generale (anche di programmazione, senza progetto) → gratuiti + Haiku rivede, senza chiedere a Haiku
        # chi deve rispondere (prima «python»/«righe» imparate la mandavano a Haiku + delega: 26k token). Restano i blocchi
        # di punish(): se i gratuiti hanno già sbagliato su quelle parole, decide la parola (Claude).
        blocked = d is not None and d.chi != "gratis" and any(self.words.get(w, {}).get("block") for w in d.words)
        if is_general(text) and not blocked:
            return Decision("gratis", "low", "generale")
        if d:
            return d
        if is_code_change(text) and not is_general(text):
            # una modifica di codice va comunque almeno a sonnet (decide), quindi chiedere a Haiku (~5 s) non
            # cambia la scelta: regola fissa, zero token. Le skill le sceglie l'indice lessicale (agent: skills.pick).
            return Decision(cat.best(2), "medium", "regole: modifica di codice")
        if self.runner is not None:
            sk = self.skills.catalog(text) if self.skills is not None else []
            prompt = decide_prompt(cat.lines(), cat.aliases(), "\n".join(f"- {s.name}: {s.desc[:150]}" for s in sk))
            r = await self._ask("decide", prompt, "Richiesta: " + (redact or (lambda s: s))(text)[:2000])
            chi, eff = str(r.get("chi", "")).lower(), str(r.get("ragionamento", "medium")).lower()
            if chi == "gratis" or chi in cat.aliases():
                eff = eff if eff in EFFORTS else "medium"
                if chi == "gratis" and not is_general(text):   # parla del PC/progetto/codice: mai ai gratuiti senza controllo
                    chi = cat.best(1)
                words = self.learn(text, list(r.get("parole") or []), chi, eff)
                chosen = None
                if self.skills is not None and isinstance(r.get("skill"), list):
                    chosen = self.skills.valid(r["skill"])
                    if not getattr(self, "private", False):
                        self.skills.learn(text, chosen)
                return Decision(chi, eff, "haiku", words, chosen)
        return Decision("gratis" if is_general(text) else cat.best(2), "medium", "ripiego")

    async def review(self, question: str, answer: str, redact: Callable[[str], str] | None = None) -> tuple[bool, str]:
        """(ok, motivo). Senza Haiku o con errore: ok (non si blocca la risposta)."""
        if self.runner is None or not (answer or "").strip():
            return True, ""
        red = redact or (lambda s: s)
        r = await self._ask("review", REVIEW_PROMPT, f"Domanda: {red(question)[:1500]}\n\nRisposta: {red(answer)[:3000]}")
        if r.get("ok") is False:
            return False, str(r.get("motivo") or "risposta non affidabile")[:120]
        return True, ""

    # ------------------------------------------------------------------ Haiku
    async def _ask(self, kind: str, system: str, user: str, model: str | None = None,
                   timeout: float | None = None) -> dict[str, Any]:
        """model=None: il runner (Haiku). model="sonnet": revisione da attaccante del codice di sicurezza."""
        if LOCAL_ONLY.get():   # in incognito l'utente vuole solo il PC: niente nemmeno a chi smista
            return {}
        t0 = time.monotonic()
        try:
            real = getattr(self.runner, "__func__", None) is Triage._run_claude   # runner finto (test): lo si usa così com'è
            call = self._run_claude(system, user, model) if model and real else self.runner(system, user)   # type: ignore[misc]
            raw = await asyncio.wait_for(call, timeout or TIMEOUT)
        except (asyncio.TimeoutError, OSError, ValueError) as e:
            self._log(kind, False, time.monotonic() - t0, error=type(e).__name__)
            return {}
        except asyncio.CancelledError:   # turno interrotto (Esc) mentre Haiku smistava: resta traccia nel log
            self._log(kind, False, time.monotonic() - t0, error="interrotto")
            raise
        self._log(kind, not raw.get("is_error"), time.monotonic() - t0, cost_usd=raw.get("total_cost_usd"),
                  tokens=sum(int((raw.get("usage") or {}).get(k) or 0) for k in
                             ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")))
        return _json(str(raw.get("result") or ""))

    async def _run_claude(self, system: str, user: str, model: str = "haiku") -> dict[str, Any]:
        from .core import ISOLATION_ENV, child_env
        env = child_env()   # come il cervello: senza le chiavi di V.A.B.S
        env.update(ISOLATION_ENV)
        p = await asyncio.create_subprocess_exec(
            str(self.binary), "-p", "--model", model, "--output-format", "json", "--tools", "", "--setting-sources", "",
            "--disable-slash-commands", "--strict-mcp-config", "--no-session-persistence", "--system-prompt", system,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=env)
        try:
            out, _ = await p.communicate(user.encode())
        except asyncio.CancelledError:
            p.kill()
            raise
        return json.loads(out or b"{}")

    def _log(self, kind: str, ok: bool, seconds: float, **kw: Any) -> None:
        if not self.log_path:
            return
        from . import claude_access
        row = {"t": time.time(), "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": "TRIAGE", "kind": kind, "ok": ok, "auth": claude_access.mode(),
               "seconds": round(seconds, 1), **kw}
        try:
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        except OSError:
            pass
