"""
vabs/llm_router.py — Router multi-provider (SDK OpenAI) con fallback automatico sui piani gratuiti.

Provider (tutti con endpoint compatibile OpenAI):  Gemini (AI Studio) · Groq · OpenRouter (:free) · NVIDIA ·
Ollama locale (Mistral e GitHub Models ritirati: providers.RETIRED). Una chiave per provider.

Comportamento:
  * 429 (rate limit)        -> cooldown dello slot (Retry-After / "try again in..." / default 60s, 1h se quota giornaliera)
  * 401/403                 -> chiave disattivata per la sessione
  * 404 / modello rimosso   -> modello marcato "dead" e saltato
  * 5xx / timeout / vuoto   -> cooldown breve e passaggio al prossimo slot
  * REGOLA ANTI-STALLO      -> 4 fallimenti consecutivi dello stesso slot = PIVOT: slot abbandonato per 15 min,
                               evento registrato in logs/router_events.jsonl (storico strategie abbandonate)
  * Fallback anche a stream già iniziato: viene emesso {"type": "reset"} e la risposta riparte dal provider successivo
  * Il Sanitizer è integrato: tutto ciò che esce viene oscurato, tutto ciò che rientra (testo e argomenti dei tool) ripristinato.

Eventi di stream() (dict):
  provider {provider, model} | status {message} | thinking {delta} | text {delta} | reset
  fallback {from, reason}    | tool_calls {calls:[{id,name,arguments,raw_arguments,arguments_error}]} | done {usage}

CLI:  python -m vabs.llm_router --status | --models | --ping | --chat "ciao"
"""
from __future__ import annotations

import argparse
import asyncio
import contextvars
import json
import os
import re
import statistics
import time
from collections import deque
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator

import httpx
from dotenv import load_dotenv

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)

from .lean_tools import ALTRI, SMALL_LIMIT, bare, compact, extra_from, hidden_call
from .config import vabs_home
from .kinds import LOCAL_NONE, LOCAL_ONLY
from .freeguard import FreeGuard, FreeGuardLocked
from .providers import BUILTIN, BUILTIN_ORDER, ProviderSpec, is_local_url, load_providers
from . import budget as tetti, chatgpt, collegamenti, netcheck, provider_terms
from .sanitizer import Sanitizer

ABANDON_AFTER = 4          # fallimenti consecutivi -> pivot
ABANDON_COOLDOWN = 900.0   # secondi
MAX_AUTO_WAIT = 20.0       # se tutti sono in cooldown, attende al massimo questo tempo per ogni pausa
NEAR_FIT = 1.25           # margine della stima dei token prima di preferire il modello locale
LOCAL_AVOID_WAIT = 30.0    # meglio attendere un remoto che si libera entro 30 s che rispondere col 3B locale (sbaglia anche 7×8)
MAX_TOTAL_WAIT = 90.0      # ...e al massimo questo tempo in totale per richiesta (i limiti TPM si azzerano entro un minuto)


OFFLINE_ON = "📴 nessuna connessione a internet: uso solo i modelli locali (Ollama), più lenti e meno capaci; Claude e ricerche web non disponibili"
OFFLINE_OFF = "🌐 connessione tornata: di nuovo tutti i modelli"
OFFLINE_HINT = "Senza internet servono i modelli locali: Ollama è acceso? (si accende da solo all'avvio di V.A.B.S; permesso: ./vabs.sh --ollama-permesso)"
OFFLINE_NONE = ("Nessuna connessione a internet e nessun modello locale configurato. Quando torna la rete chiedi "
                "«aggiungi un modello locale» (Ollama) per poter lavorare anche offline.")


# provider esclusi per il compito in corso (contesto asyncio): la chat ospite dell'app web esclude Gemini
_HOSTED = re.compile(r"[:-]cloud$", re.I)   # Ollama: questi nomi passano dal PC ma rispondono i server di Ollama
EXCLUDE: contextvars.ContextVar[frozenset[str]] = contextvars.ContextVar("vabs_router_exclude", default=frozenset())


class AllProvidersFailed(RuntimeError):
    pass


class NobodyToAsk(AllProvidersFailed):
    """non c'è nessuno a cui chiedere (niente chiavi, tetto raggiunto, solo il PC e il PC non ha modelli): riprovare non serve, il testo dice che cosa fare."""


class EmptyResponse(RuntimeError):
    pass


TASK_ORDER: dict[str, list[str]] = {k: list(v) for k, v in BUILTIN_ORDER.items()}

_PLACEHOLDER_KEYS = ("your", "inserisci", "changeme", "xxxx", "example", "<")


def _split(value: str) -> list[str]:
    return [v.strip() for v in re.split(r"[,\s]+", value or "") if v.strip()]


def _without_extra(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Copia superficiale dei messaggi senza 'extra_content' nei tool_calls (firme di ragionamento, lunghe e solo di Gemini 3)."""
    out: list[dict[str, Any]] = []
    for m in messages:
        tcs = m.get("tool_calls")
        if tcs and any("extra_content" in tc for tc in tcs):
            m = {**m, "tool_calls": [{k: v for k, v in tc.items() if k != "extra_content"} for tc in tcs]}
        out.append(m)
    return out


def _extra_of(tc: Any) -> dict[str, Any] | None:
    """'extra_content' di un tool call in streaming (Gemini ci mette la thought_signature), se presente."""
    ex = getattr(tc, "extra_content", None)
    if ex is None:
        me = getattr(tc, "model_extra", None)
        ex = me.get("extra_content") if isinstance(me, dict) else None
    return ex if isinstance(ex, dict) else None


# Gemini 3 rifiuta (400 "Function call is missing a thought_signature") la cronologia con chiamate di strumenti senza firma.
# Per le chiamate nate da altri modelli (o senza firma salvata) la documentazione Google prevede questo valore fittizio.
DUMMY_THOUGHT_SIGNATURE = "skip_thought_signature_validator"


def _is_gemini3(slot: "Slot") -> bool:
    """Endpoint Google che vuole la thought_signature nelle chiamate a strumento: dal 2026-12 anche gemini-2.5-* (
    400 «Function call is missing a thought_signature» al secondo passo), quindi ogni modello Gemini di Google."""
    return "generativelanguage.googleapis.com" in slot.provider.base_url and "gemini" in slot.model


# max_tokens conta anche il ragionamento. Con un tetto corto (i riassunti: 200-700) gpt-oss e nemotron finivano i token
# prima di scrivere (risposta vuota) e gemini-3-flash si fermava a metà frase. Solo famiglie provate dal vero: un parametro
# sconosciuto fa rifiutare la richiesta. Su Gemini «low» non basta; i turni normali (tetto più alto) ragionano come prima.
SHORT_ANSWER = 1000
_LESS_REASONING: tuple[tuple[str, str, dict[str, Any]], ...] = (
    ("groq", r"gpt-oss", {"reasoning_effort": "low"}),
    ("gemini", r"gemini-3[\d.]*-flash", {"reasoning_effort": "minimal"}),
    ("openrouter", r"nemotron", {"extra_body": {"reasoning": {"enabled": False}}}),
)


def _less_reasoning(slot: "Slot", max_tokens: int) -> dict[str, Any]:
    if max_tokens >= SHORT_ANSWER:
        return {}
    return next((kw for prov, model, kw in _LESS_REASONING if prov == slot.provider.name and re.search(model, slot.model)), {})


# il livello di pensiero scelto dall'utente. Provato dal vero il 2026-12-28 sui modelli in uso: su Gemini e Groq i token di
# ragionamento cambiano davvero (gemini-3.1-flash-lite 0 → 130 → 590, gpt-oss-120b 68 → 895); chi non è in elenco risponde come sempre.
THINK = ("low", "medium", "high", "xhigh")
_THINKERS: tuple[tuple[str, str], ...] = (("groq", r"gpt-oss|qwen3"), ("gemini", r"gemini-(?:[23]|flash)"), ("openrouter", r""))
HIGH_NEEDS = 2000                # «alto» su gpt-oss usa ~900 token prima di scrivere: con un tetto corto (Groq, 1000) la risposta resta vuota


def _more_reasoning(slot: "Slot", level: str, max_tokens: int) -> dict[str, Any]:
    if slot.no_think or level not in THINK or max_tokens < SHORT_ANSWER \
            or not any(p == slot.provider.name and re.search(m, slot.model) for p, m in _THINKERS):
        return {}
    eff = level if level in ("low", "medium") else "high" if max_tokens >= HIGH_NEEDS else "medium"
    return {"extra_body": {"reasoning": {"effort": eff}}} if slot.provider.name == "openrouter" else {"reasoning_effort": eff}


def estimate_tokens(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> int:
    n = len(json.dumps(_without_extra(messages), ensure_ascii=False)) + (len(json.dumps(tools)) if tools else 0)
    return n // 3  # stima prudente senza tokenizer (niente tiktoken: RAM/download inutili)


@dataclass
class Slot:
    provider: ProviderSpec
    key_tag: str
    model: str
    client: AsyncOpenAI
    cooldown_until: float = 0.0
    fails: int = 0
    dead: bool = False
    dead_reason: str = ""
    no_tools: bool = False
    no_think: bool = False     # ha rifiutato il livello di pensiero, non glielo si chiede più
    too_big_at: int = 0        # token stimati con cui lo slot ha risposto 413: inutile riprovare con richieste uguali o più grandi
    local: bool = False        # modello sul PC (Ollama): l'unico usabile senza internet (G4)

    @property
    def label(self) -> str:
        return f"{self.provider.name}/{self.model}"

    def available(self, now: float) -> bool:
        return not self.dead and now >= self.cooldown_until


# ordine ADATTIVO dai risultati recenti (solo tempi ed esiti, mai il testo; solo dentro l'ordine già deciso per il
# task, quindi mai un provider in più). Un provider che ultimamente fallisce spesso (non per quota: quella ha i cooldown)
# va in fondo; per le richieste «fast» a parità di salute parte il più veloce. VABS_ROUTER_ADAPT=off = ordine fisso.
PERF_WINDOW = 2 * 3600      # secondi di storia considerati
PERF_KEEP = 30              # esiti tenuti per provider
PERF_MIN = 6                # sotto, nessun giudizio
PERF_BAD = 0.5              # quota di fallimenti oltre cui il provider va in fondo
PERF_BUCKET_MS = 2000       # «fast»: latenze nella stessa fascia di 2 s contano uguali (resta l'ordine configurato)


class LLMRouter:
    def __init__(
        self,
        sanitizer: Sanitizer | None = None,
        env_path: str | Path | None = None,
        log_path: str | Path = "logs/router_events.jsonl",
        request_timeout: float = 90.0,
        home: str | Path | None = None,
        guard: FreeGuard | None = None,
    ) -> None:
        self.env_path = Path(env_path or Path.cwd() / ".env")
        load_dotenv(self.env_path, override=False)
        self.home = Path(home) if home else vabs_home()
        self.san = sanitizer or Sanitizer()
        self.san.refresh_env()
        self.log_path = Path(log_path)
        self._timeout = httpx.Timeout(request_timeout, connect=10.0)
        self.slots: list[Slot] = []
        self.offline = False          # ultimo stato visto (avviso solo al cambio)
        self._by_provider: dict[str, list[Slot]] = {}
        self.providers: dict[str, ProviderSpec] = dict(BUILTIN)
        self.task_order: dict[str, list[str]] = {k: list(v) for k, v in BUILTIN_ORDER.items()}
        self.config_errors: list[str] = []
        self.guard = guard
        self._perf: dict[str, deque[tuple[float, bool, int]]] = {}
        self._told_paid = ""              # ultimo collegamento a pagamento annunciato in chat
        self._links: Any = ()             # versione dei collegamenti scelti dall'utente (collegamenti.stamp)
        self._build_slots()
        self._restore_cooldowns()
        self._seed_perf()
        if guard is not None:
            guard.bind(self)
            guard.refresh(force=True)

    def reload(self) -> None:
        """Rilegge .env e providers.json e ricostruisce gli slot (dopo add_provider / maintenance)."""
        load_dotenv(self.env_path, override=True)
        self.san.refresh_env()
        self.slots, self._by_provider = [], {}
        self._build_slots()
        self._restore_cooldowns()
        if self.guard is not None:
            self.guard.refresh(force=True)

    def active_providers(self) -> list[tuple[ProviderSpec, list[str]]]:
        """Provider con almeno una chiave valida, con l'elenco dei modelli realmente configurati."""
        out = []
        for name, slots in self._by_provider.items():
            if slots:
                out.append((self.providers[name], list(dict.fromkeys(s.model for s in slots))))
        return out

    # ------------------------------------------------------------------ setup
    def _keys(self, spec: ProviderSpec) -> list[str]:
        """UNA sola chiave per provider (la prima valida): niente rotazione tra più chiavi."""
        keys: list[str] = []
        for k in _split(os.getenv(spec.key_env, "")):
            if len(k) >= 8 and not any(p in k.lower() for p in _PLACEHOLDER_KEYS):
                keys.append(k)
                break
        if not keys and is_local_url(spec.base_url):   # modello locale (Ollama): nessuna chiave richiesta
            keys.append("locale-senza-chiave")
        return keys

    def _build_slots(self) -> None:
        self.providers, self.task_order, self.config_errors = load_providers(self.home)
        self._links = collegamenti.stamp()
        collegamenti.extend(self.providers, self.task_order)   # le chiavi accese dall'utente nella pagina Collegamenti
        for name in list(self.providers):
            if name in collegamenti.CATALOG:
                self.providers[name] = collegamenti.tune(self.providers[name])
        for spec in self.providers.values():
            linked = spec.name in collegamenti.CATALOG
            if linked and collegamenti.off(spec.name) and (spec.builtin or collegamenti.record(spec.name)):
                continue
            own = linked and spec.builtin and (spec.name not in BUILTIN or spec.paid)   # modello e indirizzo dalla pagina
            base = spec.base_url if own and spec.name not in BUILTIN else os.getenv(f"{spec.name.upper()}_BASE_URL", spec.base_url)
            models = ([] if own else _split(os.getenv(f"{spec.name.upper()}_MODELS", ""))) or list(spec.default_models)
            for i, key in enumerate(self._keys(spec), 1):
                self.san.add_secret(key, "KEY")
                client: Any = AsyncOpenAI(
                    api_key=key, base_url=base, timeout=self._timeout, max_retries=0,
                    default_headers=dict(spec.headers) or None,
                )
                if spec.name == "openai" and spec.paid:
                    client = collegamenti.KeyClient(key, base, self._timeout)
                for model in models:
                    slot = Slot(spec, f"{spec.name}#{i}", model, client, local=is_local_url(base))
                    self.slots.append(slot)
                    self._by_provider.setdefault(spec.name, []).append(slot)
        if chatgpt.connected():   # il piano ChatGPT dell'utente: primo per il lavoro difficile, ultimo per il resto
            plan = chatgpt.spec()
            self.providers[plan.name] = plan
            slot = Slot(plan, plan.name, plan.default_models[0], chatgpt.Client(self._timeout, on_token=lambda t: self.san.add_secret(t, "KEY")))
            self.slots.append(slot)
            self._by_provider[plan.name] = [slot]
            for task, order in self.task_order.items():
                if plan.name not in order:
                    order.insert(0 if task == "smart" else len(order), plan.name)

    def _order(self, task: str) -> list[str]:
        override = _split(os.getenv("VABS_PROVIDER_ORDER", ""))
        order = self.task_order.get(task, self.task_order["smart"])
        if override and task == "smart":   # i collegamenti dell'utente ci sono sempre: al loro posto (primi o di riserva)
            mine = [p for p in order if p not in override and p in self.providers and (self.providers[p].paid or p == chatgpt.NAME)]
            head = [p for p in mine if not collegamenti.reserve(p, task)]
            order = head + override + [p for p in mine if p not in head]
        return self._adapt([p for p in order if p in self._by_provider], task)

    # ------------------------------------------------------------------ salute recente
    def _note_perf(self, provider: str, ok: bool, ms: int, when: float | None = None) -> None:
        q = self._perf.setdefault(provider, deque(maxlen=PERF_KEEP))
        q.append((time.time() if when is None else when, ok, int(ms)))

    def _seed_perf(self) -> None:
        since = time.time() - PERF_WINDOW
        for r in self._read_log():
            when = self._epoch(r.get("ts", ""))
            if when < since:
                continue
            name = str(r.get("slot", "")).split("/", 1)[0]
            if r.get("event") == "ok":
                self._note_perf(name, True, int(r.get("ms") or 0), when)
            elif r.get("event") == "failure" and not re.search(r"429|contesto troppo grande|tool non supportati",
                                                               str(r.get("reason", ""))):
                self._note_perf(name, False, 0, when)

    def perf(self, provider: str) -> dict[str, Any]:
        """Esiti recenti: n, fallimenti (quota), latenza mediana in ms (solo risposte riuscite)."""
        since = time.time() - PERF_WINDOW
        rows = [r for r in self._perf.get(provider, ()) if r[0] >= since]
        ms = [r[2] for r in rows if r[1] and r[2] > 0]
        n = len(rows)
        fail = (sum(1 for r in rows if not r[1]) / n) if n else 0.0
        return {"n": n, "fail": round(fail, 2), "ms": int(statistics.median(ms)) if ms else 0,
                "bad": n >= PERF_MIN and fail >= PERF_BAD}

    def _adapt(self, order: list[str], task: str) -> list[str]:
        if os.getenv("VABS_ROUTER_ADAPT", "on").lower() == "off" or not self._perf:
            return order
        info = {p: self.perf(p) for p in order}
        good = [p for p in order if not info[p]["bad"]]
        if task == "fast":   # stabile: misurati più veloci avanti, i non misurati restano nella fascia «normale»
            good.sort(key=lambda p: 99 if p == chatgpt.NAME else (info[p]["ms"] // PERF_BUCKET_MS) if info[p]["n"] >= PERF_MIN and info[p]["ms"] else 1)
        out = good + [p for p in order if info[p]["bad"]]
        return [p for p in out if not collegamenti.reserve(p, task)] + [p for p in out if collegamenti.reserve(p, task)]   # chi costa non passa avanti perché è veloce

    def demoted(self) -> list[str]:
        return [p for p in self._by_provider if self.perf(p)["bad"]]

    @property
    def has_providers(self) -> bool:
        return bool(self.slots)

    # ------------------------------------------------------------------ selezione
    def _terms_ok(self, provider: str) -> bool:
        """Condizioni del provider: Gemini solo con la conferma dell'utente (provider_terms.py) e mai per gli ospiti."""
        if provider in EXCLUDE.get():
            return False
        if tetti.provider_limit(provider) and tetti.provider_over(self.log_path, provider):   # tetto utente
            return False
        if provider in self.providers and self.providers[provider].paid:   # mai gli ospiti, mai oltre il tetto al giorno
            if "local" in EXCLUDE.get() or collegamenti.over(provider):
                return False
        if provider == provider_terms.GROQ:     # Groq «not for consumer use», conferma dell'utente
            return provider_terms.groq_ok()
        if provider == provider_terms.NVIDIA:   # condizioni di prova NVIDIA, conferma dell'utente
            return provider_terms.nvidia_ok()
        if provider != provider_terms.GEMINI:
            return True
        return provider_terms.gemini_ok()

    @staticmethod
    def _est(s: Slot, est: int, est_small: int | None) -> int:
        """agli slot piccoli si mandano gli strumenti ridotti, quindi la richiesta pesa meno."""
        return est_small if est_small is not None and s.provider.max_input_tokens < SMALL_LIMIT else est

    def _allowed(self, s: Slot) -> bool:
        """Condizioni del provider ed esclusioni del turno (ospiti)."""
        return (
            self._terms_ok(s.provider.name)
            and (self.guard is None or self.guard.allows(s.provider.name, s.model))   # solo lui messo da parte
            and not any(m.startswith("model:") and m[6:] in s.model.lower() for m in EXCLUDE.get())   # modelli esclusi (Gemma per gli ospiti)
            and not (any(m.startswith("allow:") for m in EXCLUDE.get()) and "allow:" + s.model not in EXCLUDE.get())   # ospiti = solo modelli dell'allowlist (ID esatto)
            and not (s.local and "local" in EXCLUDE.get())   # niente modelli sul PC per gli ospiti
            and (not LOCAL_ONLY.get() or (s.local and not _HOSTED.search(s.model)))   # incognito solo sul PC
        )

    def _pick(self, task: str, est_tokens: int, tried: set[int], need_tools: bool, local_only: bool = False,
              est_small: int | None = None) -> Slot | None:
        now = time.monotonic()
        ordered = [s for p in self._order(task) for s in self._by_provider[p]]
        if local_only:   # senza internet: solo i modelli sul PC, anche se non sono nell'ordine del task
            ordered = [s for s in ordered if s.local] + [s for s in self.slots if s.local and s not in ordered]
        pool = [
            s for s in ordered
            if id(s) not in tried and s.available(now)
            and not (s.too_big_at and self._est(s, est_tokens, est_small) >= s.too_big_at)
            and not (need_tools and (s.no_tools or not s.provider.supports_tools))
            and self._allowed(s)
        ]
        fit = [s for s in pool if self._est(s, est_tokens, est_small) <= s.provider.max_input_tokens]
        if not local_only:
            remote_fit = [s for s in fit if not s.local]
            if est_small is not None:   # finché c'è un modello grande, va a lui (ha tutti gli strumenti)
                remote_fit.sort(key=lambda s: s.provider.max_input_tokens < SMALL_LIMIT)
            free_fit = [s for s in remote_fit if not collegamenti.reserve(s.provider.name, task)]   # un gratuito piccolo viene prima di uno grande che costa
            if free_fit:
                return free_fit[0]
            # stima prudente (car./3) appena sopra i 5000 di Groq → rispondeva qwen 3B locale.
            # Un remoto «quasi» capiente si prova prima: se è davvero troppo grande lo segna too_big_at e tocca al locale.
            near = [s for s in pool if not s.local and self._est(s, est_tokens, est_small) <= s.provider.max_input_tokens * NEAR_FIT]
            near.sort(key=lambda s: collegamenti.reserve(s.provider.name, task))
            if near and not collegamenti.reserve(near[0].provider.name, task):
                return near[0]
            if remote_fit or near:
                return (remote_fit or near)[0]
        if fit:
            return fit[0]
        pool.sort(key=lambda s: -s.provider.max_input_tokens)  # nessuno ci sta: scegli il più capiente
        return pool[0] if pool else None

    def _remote_wait(self, task: str, est_tokens: int, need_tools: bool, est_small: int | None = None) -> float | None:
        """Secondi prima che si liberi un modello REMOTO del task (in pausa per un limite), o None se nessuno."""
        now = time.monotonic()
        waits = [s.cooldown_until - now for p in self._order(task) for s in self._by_provider[p]
                 if not s.local and not s.dead and not s.provider.paid and self._allowed(s) and s.cooldown_until > now
                 and not (s.too_big_at and self._est(s, est_tokens, est_small) >= s.too_big_at)
                 and self._est(s, est_tokens, est_small) <= s.provider.max_input_tokens * NEAR_FIT
                 and not (need_tools and (s.no_tools or not s.provider.supports_tools))]
        return min(waits) if waits else None

    def _min_wait(self, est_tokens: int = 0, est_small: int | None = None, need_tools: bool = False,
                  local_only: bool = False) -> float | None:
        """Secondi prima che si liberi uno slot che `_pick` potrebbe scegliere (altrimenti si attenderebbe a vuoto)."""
        now = time.monotonic()
        waits = [max(0.0, s.cooldown_until - now) for s in self.slots
                 if not s.dead and not (s.too_big_at and self._est(s, est_tokens, est_small) >= s.too_big_at)
                 and (s.local or not local_only) and self._allowed(s)
                 and not (need_tools and (s.no_tools or not s.provider.supports_tools))]
        return min(waits) if waits else None

    def context_budget(self, task: str = "smart") -> int:
        """Token di input prudenti per il context manager: quelli del modello che risponderà (stesso insieme di `_pick`).
        Se c'è un remoto grande utilizzabile va a lui anche quando il primo in ordine è piccolo: non si comprime."""
        now = time.monotonic()
        ordered = [s for p in self._order(task) for s in self._by_provider[p]]
        local_only = self.offline or LOCAL_ONLY.get() or bool(tetti.free_over(self.log_path))
        if local_only:
            ordered = [s for s in ordered if s.local] + [s for s in self.slots if s.local and s not in ordered]
        usable = [s for s in ordered if s.available(now) and self._allowed(s)]
        if any(not s.local and not collegamenti.reserve(s.provider.name, task) for s in usable):   # finché un gratuito può rispondere il testo si prepara per lui
            usable = [s for s in usable if not collegamenti.reserve(s.provider.name, task)]
        if not usable:
            return min((p.max_input_tokens for p in self.providers.values()), default=7_000)
        big = None if local_only else next(
            (s for s in usable if not s.local and s.provider.max_input_tokens >= SMALL_LIMIT
             and not s.no_tools and s.provider.supports_tools), None)
        first = usable[0] if local_only else next((s for s in usable if not s.local), usable[0])   # come `_pick`: quelli in rete prima del PC
        return (big or first).provider.max_input_tokens

    # ------------------------------------------------------------------ gestione errori
    @staticmethod
    def _retry_after(exc: Exception) -> float | None:
        resp = getattr(exc, "response", None)
        if resp is not None:
            ra = resp.headers.get("retry-after")
            if ra:
                try:
                    return min(float(ra), 86400.0)
                except ValueError:
                    pass
        msg = str(exc)
        m = re.search(r"try again in\s*(?:(\d+)h)?\s*(?:(\d+)m(?!s))?\s*(?:([\d.]+)s)?", msg, re.I)
        if m and any(m.groups()):
            h, mi, s = (float(g) if g else 0.0 for g in m.groups())
            return min(h * 3600 + mi * 60 + s, 86400.0)
        m = re.search(r"retry(?:Delay)?\W{1,6}(?:in\s+)?([\d.]+)\s*s", msg, re.I)
        return min(float(m.group(1)), 86400.0) if m else None

    def _cooldown(self, slot: Slot, seconds: float, whole_key: bool = False) -> None:
        until = time.monotonic() + seconds
        targets = [s for s in self.slots if s.client is slot.client] if whole_key else [slot]
        for s in targets:
            s.cooldown_until = max(s.cooldown_until, until)

    def _on_failure(self, slot: Slot, exc: Exception) -> str:
        msg = str(exc).lower()
        counts = True
        observe = getattr(self.guard, "observe", None)
        if observe is not None:   # i messaggi di limite dei piani gratuiti rinnovano da soli la conferma di gratuità
            try:
                observe(slot.provider.name, str(exc))
            except Exception:  # noqa: BLE001
                pass
        if slot.provider.paid and (getattr(exc, "status_code", 0) == 402 or "insufficient_quota" in msg):   # credito finito
            self._cooldown(slot, collegamenti.CREDIT_WAIT, whole_key=True)
            self._log("failure", slot, reason="credito finito", detail=str(exc)[:200])
            return "credito finito presso il fornitore"
        if getattr(exc, "status_code", 0) == 402:
            slot.dead, slot.dead_reason = True, "richiede un pagamento (402)"
            reason = "402 richiede un pagamento"
            self._log("PAID", slot, reason=reason)
            if self.guard is not None:
                self.guard.report_paid(f"{slot.provider.name}/{slot.model}", "402 Payment Required")
            return reason
        if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
            for s in self.slots:
                if s.client is slot.client:
                    s.dead, s.dead_reason = True, "chiave non valida/non autorizzata"
            reason = "auth"
        elif isinstance(exc, RateLimitError):
            daily = bool(re.search(r"per day|daily|\brpd\b|\btpd\b", msg))
            wait = self._retry_after(exc) or (3600.0 if daily else 60.0)
            self._cooldown(slot, wait, whole_key=slot.provider.shared_quota)
            reason = f"429 rate limit ({wait:.0f}s)"
        elif isinstance(exc, NotFoundError) or (
            isinstance(exc, BadRequestError)
            and "model" in msg
            and any(w in msg for w in ("not found", "does not exist", "decommissioned", "unknown", "not supported", "invalid model"))
        ):
            slot.dead, slot.dead_reason = True, "modello non disponibile"
            reason = "modello non disponibile"
        elif isinstance(exc, (BadRequestError, APIStatusError)) and (
            getattr(exc, "status_code", 0) == 413 or re.search(r"context.{0,20}(length|window)|too large|too many tokens", msg)
        ):
            counts = False
            self._cooldown(slot, 10.0)
            reason = "contesto troppo grande per questo slot"
        elif isinstance(exc, BadRequestError) and "tool" in msg and any(w in msg for w in ("support", "no endpoints", "not available")):
            slot.no_tools = True
            counts = False
            reason = "tool non supportati dal modello"
        elif isinstance(exc, (APIConnectionError, APITimeoutError, EmptyResponse)) or getattr(exc, "status_code", 0) >= 500:
            self._cooldown(slot, 20.0 * min(slot.fails + 1, 3))
            reason = f"errore transitorio ({type(exc).__name__})"
        else:
            self._cooldown(slot, 30.0)
            reason = f"errore {type(exc).__name__}"

        if counts:
            slot.fails += 1
        if slot.fails >= ABANDON_AFTER and not slot.dead:  # REGOLA ANTI-STALLO
            slot.fails = 0
            self._cooldown(slot, ABANDON_COOLDOWN)
            self._log("PIVOT", slot, reason=f"{ABANDON_AFTER} fallimenti consecutivi: slot abbandonato {ABANDON_COOLDOWN:.0f}s", last=reason)
            return f"PIVOT: {reason}"
        self._log("failure", slot, reason=reason, detail=str(exc)[:200])
        return reason

    @staticmethod
    def _on_success(slot: Slot) -> None:
        slot.fails = 0

    def _log(self, kind: str, slot: Slot, **extra: Any) -> None:
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            rec = {"t": round(time.time(), 3), "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": kind, "slot": slot.label,
                   "key": slot.key_tag, **({"local": True} if getattr(slot, "local", False) else {}), **extra}
            line = self.san.redact(json.dumps(rec, ensure_ascii=False))  # i messaggi d'errore possono contenere chiavi
            if self.log_path.exists() and self.log_path.stat().st_size > 5_000_000:  # rotazione semplice
                self.log_path.replace(self.log_path.with_suffix(".jsonl.1"))
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    # ------------------------------------------------------------------ streaming
    async def stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        task: str = "smart",
        temperature: float | None = 0.2,
        max_tokens: int = 4096,
        preload: tuple[str, ...] = (),
        think: str = "",
    ) -> AsyncIterator[dict[str, Any]]:
        if collegamenti.stamp() != self._links:   # l'utente ha cambiato un collegamento, anche da un'altra finestra
            self.reload()
        if self.guard is not None:
            self.guard.assert_ok()  # il programma stesso chiama servizi a pagamento: nessuna richiesta parte
            if self.guard.stuck:
                raise FreeGuardLocked([v for bad in self.guard.aside.values() for v in bad])   # niente da usare finché l'utente non decide
        if not self.slots:
            raise NobodyToAsk("Non c'è ancora un modello che possa rispondere: collegane uno da Impostazioni → Collegamenti (ce ne sono di gratuiti) o con ./vabs.sh --collegamenti aggiungi.")
        over = tetti.free_over(self.log_path)   # tetto dei gratuiti scelto dall'utente
        if over and not any(s.local for s in self.slots):
            raise NobodyToAsk("STOP: " + over)
        if LOCAL_ONLY.get() and not any(s.local and self._allowed(s) for s in self.slots):
            raise NobodyToAsk(LOCAL_NONE)
        local_budget_only = bool(over) or LOCAL_ONLY.get()   # restano solo i modelli sul PC (senza quote)
        safe = self.san.redact_messages(messages)
        est = estimate_tokens(safe, tools)
        lean = compact(tools, extra_from(messages, preload))   # strumenti ridotti per gli slot piccoli
        est_small = estimate_tokens(safe, lean) if lean else None
        tried: set[int] = set()
        waited_total = 0.0
        errors: list[str] = []
        again: Slot | None = None      # stesso slot, una volta sola, con lo strumento chiamato ma non allegato
        recovered = False
        offline = not await asyncio.to_thread(netcheck.online)
        went_offline = offline and not self.offline   # il contesto può essere stato dimensionato per un remoto grande
        big_tried = False
        if offline != self.offline:
            self.offline = offline
            yield {"type": "notice", "message": OFFLINE_ON if offline else OFFLINE_OFF}
        if offline and not any(s.local for s in self.slots):
            raise NobodyToAsk(OFFLINE_NONE)

        while True:
            slot, again = again or self._pick(task, est, tried, bool(tools), local_only=offline or local_budget_only,
                                              est_small=est_small), None
            if slot is None:
                wait = self._min_wait(est, est_small, bool(tools), offline or local_budget_only)
                budget = MAX_TOTAL_WAIT if getattr(self, "wait_budget", None) is None else self.wait_budget  # type: ignore[attr-defined]
                if wait is not None and wait <= MAX_AUTO_WAIT and waited_total + wait <= budget:
                    # limiti a breve scadenza (TPM): conviene aspettare e riprovare, più volte, invece di arrendersi
                    waited_total += wait + 0.5
                    yield {"type": "status", "message": f"Limite di velocità dei provider: attendo {wait:.0f}s e riprovo"}
                    await asyncio.sleep(wait + 0.5)
                    tried.clear()
                    continue
                hint = ("\n" + (OFFLINE_HINT if offline else LOCAL_NONE)) if offline or LOCAL_ONLY.get() else ""
                raise AllProvidersFailed("Tutti i provider hanno fallito." + hint + "\n" + "\n".join(errors[-8:] or self.status_text()))
            if (slot.local or collegamenti.reserve(slot.provider.name, task)) and not offline:   # prima di spendere si aspetta un gratuito
                wait = self._remote_wait(task, est, bool(tools), est_small)
                budget = MAX_TOTAL_WAIT if getattr(self, "wait_budget", None) is None else self.wait_budget  # type: ignore[attr-defined]
                if wait is not None and wait <= LOCAL_AVOID_WAIT and waited_total + wait <= max(budget, LOCAL_AVOID_WAIT):
                    waited_total += wait + 0.5
                    yield {"type": "status", "message": f"Limite di velocità dei provider: attendo {wait:.0f}s " + (
                        "un modello migliore di quello locale" if slot.local else "un modello gratuito prima di usare quello a pagamento")}
                    await asyncio.sleep(wait + 0.5)
                    tried.clear()
                    continue
            tried.add(id(slot))
            if slot.provider.paid and not await asyncio.to_thread(collegamenti.claim, slot.provider.name):   # si conta PRIMA di mandare
                errors.append(f"- {slot.label}: tetto di richieste al giorno raggiunto, o spesa non più permessa")
                continue
            small = est_small is not None and slot.provider.max_input_tokens < SMALL_LIMIT
            slot_tools, slot_est = (lean, est_small) if small else (tools, est)
            limit = slot.provider.max_input_tokens
            if limit >= SMALL_LIMIT:
                big_tried = True
            elif (big_tried or went_offline) and slot_est > limit * NEAR_FIT:
                # contesto preparato per un modello grande che non risponde: al piccolo non si manda (413, e Ollama
                # lo taglierebbe in silenzio); l'agente lo ricomprime e riprova
                slot.too_big_at = min(slot.too_big_at or slot_est, slot_est)
                errors.append(f"- {slot.label}: contesto troppo grande per questo slot")
                continue
            yield {"type": "provider", "provider": slot.provider.name, "model": slot.model}
            if not slot.provider.paid or slot.provider.name == chatgpt.NAME:
                self._told_paid = ""
            elif self._told_paid != slot.provider.name:   # chi paga deve vederlo: una riga quando comincia, non a ogni richiesta
                self._told_paid = slot.provider.name
                yield {"type": "notice", "message": f"€ risponde {slot.provider.name}, a pagamento"}
            cap = slot.provider.max_output_tokens
            slot_max = min(max_tokens, cap) if cap else max_tokens
            emitted = False
            out_chars, usage = 0, None
            t0 = time.monotonic()
            more = _more_reasoning(slot, think, slot_max) if think else {}
            try:
                async for ev in self._run_slot(slot, safe, slot_tools, temperature, slot_max, **({"more": more} if more else {})):
                    if ev["type"] == "text":
                        emitted = True
                        out_chars += len(ev["delta"])
                    elif ev["type"] == "done":
                        usage = ev.get("usage")
                    elif ev["type"] == "tool_calls":   # `functions.nome` (gpt-oss): solo verso gli strumenti del turno
                        names = {t["function"]["name"] for t in tools or []} | ({ALTRI} if tools else set())
                        for c in ev["calls"]:
                            c["name"] = bare(c["name"], names)
                    yield ev
                self._on_success(slot)
                api = bool(usage and usage.get("prompt"))
                tin = int(usage["prompt"]) if api else slot_est
                tout = int(usage.get("completion") or 0) if api else out_chars // 3
                ms = int((time.monotonic() - t0) * 1000)
                self._log("ok", slot, ms=ms, tokens=tin + tout, tin=tin, tout=tout, src="api" if api else "stima")
                self._note_perf(slot.provider.name, True, ms)
                return
            except Exception as exc:  # GeneratorExit/CancelledError non vengono catturati (BaseException)
                if more and not emitted and getattr(exc, "status_code", 0) in (400, 422) and re.search(r"reasoning|thinking|effort", str(exc), re.I):
                    slot.no_think, again = True, slot   # stesso modello, senza il livello
                    self._log("no_think", slot)
                    continue
                name = hidden_call(exc, slot_tools, tools) if small and not recovered else None
                if name:
                    wider = compact(tools, extra_from(messages, preload) | {name})
                    size = estimate_tokens(safe, wider)
                    if size < slot.provider.max_input_tokens:
                        lean, est_small, again, recovered = wider, size, slot, True
                        self._log("tool_retry", slot, tool=name)
                        if emitted:
                            yield {"type": "reset"}
                        continue
                reason = self._on_failure(slot, exc)
                if not re.search(r"429|contesto troppo grande|tool non supportati", reason):   # non è «salute»
                    self._note_perf(slot.provider.name, False, 0)
                if reason.startswith("contesto troppo grande"):
                    slot.too_big_at = min(slot.too_big_at or slot_est, slot_est)
                errors.append(f"- {slot.label}: {reason}")
                if emitted:
                    yield {"type": "reset"}
                yield {"type": "fallback", "from": slot.label, "reason": reason}

    async def _run_slot(
        self, slot: Slot, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None,
        temperature: float | None, max_tokens: int, more: dict[str, Any] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        kwargs: dict[str, Any] = {"model": slot.model, "messages": self._prepare_for_slot(slot, messages),
                                  slot.provider.max_tokens_field: max(max_tokens, slot.provider.min_output_tokens), "stream": True,
                                  **_less_reasoning(slot, max_tokens), **(more or {}), **dict(slot.provider.extra)}
        if temperature is not None:
            kwargs["temperature"] = temperature
        if tools and slot.provider.supports_tools:
            kwargs["tools"] = tools

        restorer = self.san.stream_restorer()
        calls: list[dict[str, Any]] = []
        by_id: dict[str, dict[str, Any]] = {}
        by_idx: dict[int, dict[str, Any]] = {}
        text_len, usage, finish = 0, None, None

        stream = await slot.client.chat.completions.create(**kwargs)
        async for chunk in stream:
            if getattr(chunk, "usage", None):
                usage = {"prompt": chunk.usage.prompt_tokens, "completion": chunk.usage.completion_tokens}
            if not chunk.choices:
                continue
            finish = getattr(chunk.choices[0], "finish_reason", None) or finish   # «length» = tagliata
            delta = chunk.choices[0].delta
            think = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
            if isinstance(think, str) and think:
                yield {"type": "thinking", "delta": self.san.restore(think)}
            if delta.content:
                out = restorer.feed(delta.content)
                if out:
                    text_len += len(out)
                    yield {"type": "text", "delta": out}
            for tc in delta.tool_calls or []:
                idx = tc.index if tc.index is not None else 0
                name = tc.function.name if tc.function and tc.function.name else ""
                if tc.id and tc.id in by_id:
                    cur = by_id[tc.id]
                elif tc.id:
                    cur = {"id": tc.id, "name": "", "args": ""}
                    calls.append(cur)
                    by_id[tc.id] = by_idx[idx] = cur
                elif idx in by_idx and not (name and by_idx[idx]["name"] and name != by_idx[idx]["name"]):
                    cur = by_idx[idx]
                else:  # alcuni provider riusano index=0 per chiamate parallele: il nome arriva una sola volta per chiamata
                    cur = {"id": "", "name": "", "args": ""}
                    calls.append(cur)
                    by_idx[idx] = cur
                if name and not cur["name"]:
                    cur["name"] = name
                ex = _extra_of(tc)
                if ex:
                    cur.setdefault("extra", {}).update(ex)   # thought_signature di Gemini 3: va rimandata indietro con la chiamata
                if tc.function and tc.function.arguments:
                    cur["args"] += tc.function.arguments

        tail = restorer.flush()
        if tail:
            text_len += len(tail)
            yield {"type": "text", "delta": tail}

        parsed = [self._finalize_call(c) for c in calls if c["name"]]
        if text_len == 0 and not parsed:
            raise EmptyResponse("risposta vuota" + (": tetto di token finito prima della risposta" if finish == "length" else ""))
        if parsed:
            yield {"type": "tool_calls", "calls": parsed}
        yield {"type": "done", "usage": usage, "finish": finish}

    @staticmethod
    def _prepare_for_slot(slot: Slot, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Gemini 3: ogni tool call della cronologia deve avere la sua thought_signature (vera, o quella fittizia se manca).
        Tutti gli altri slot non conoscono 'extra_content' e potrebbero rifiutarlo: lo togliamo."""
        if not _is_gemini3(slot):
            return _without_extra(messages)
        out: list[dict[str, Any]] = []
        for m in messages:
            tcs = m.get("tool_calls")
            if not tcs:
                out.append(m)
                continue
            new = []
            for tc in tcs:
                ex = dict(tc.get("extra_content") or {})
                g = dict(ex.get("google") or {})
                g.setdefault("thought_signature", DUMMY_THOUGHT_SIGNATURE)
                ex["google"] = g
                new.append({**tc, "extra_content": ex})
            out.append({**m, "tool_calls": new})
        return out

    def _finalize_call(self, c: dict[str, Any]) -> dict[str, Any]:
        raw = c["args"].strip() or "{}"
        err = None
        try:
            args = self.san.restore_obj(json.loads(raw))  # parse PRIMA, ripristino DOPO: sicuro per le virgolette
            if not isinstance(args, dict):
                raise ValueError("gli argomenti devono essere un oggetto JSON")
            raw_out = json.dumps(args, ensure_ascii=False)
        except (json.JSONDecodeError, ValueError) as e:
            args, raw_out, err = {}, self.san.restore(raw), f"JSON argomenti non valido: {e}"
        return {
            "id": c["id"] or f"call_{uuid.uuid4().hex[:12]}",
            "name": self.san.restore(c["name"]),
            "arguments": args,
            "raw_arguments": raw_out,
            "arguments_error": err,
            "extra_content": c.get("extra") or None,
        }

    # ------------------------------------------------------------------ API di comodo
    @staticmethod
    def assistant_message(text: str, calls: list[dict[str, Any]]) -> dict[str, Any]:
        msg: dict[str, Any] = {"role": "assistant", "content": text or None}
        if calls:
            msg["tool_calls"] = [
                {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["raw_arguments"]},
                 **({"extra_content": c["extra_content"]} if c.get("extra_content") else {})}
                for c in calls
            ]
        return msg

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None,
                   task: str = "smart", **kw: Any) -> dict[str, Any]:
        """Versione non interattiva: consuma lo stream e restituisce {text, tool_calls, message, provider, model, usage, finish}."""
        text: list[str] = []
        calls: list[dict[str, Any]] = []
        info: dict[str, Any] = {}
        async for ev in self.stream(messages, tools, task, **kw):
            t = ev["type"]
            if t == "text":
                text.append(ev["delta"])
            elif t == "reset":
                text.clear()
            elif t == "tool_calls":
                calls = ev["calls"]
            elif t == "provider":
                info.update(provider=ev["provider"], model=ev["model"])
            elif t == "done":
                info.update(usage=ev.get("usage"), finish=ev.get("finish"))
        body = "".join(text)
        return {"text": body, "tool_calls": calls, "message": self.assistant_message(body, calls), **info}

    # ------------------------------------------------------------------ stato / diagnostica
    def status(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        rows = []
        for s in self.slots:
            if s.dead:
                state = f"disattivato: {s.dead_reason}"
            elif now < s.cooldown_until:
                state = f"cooldown {s.cooldown_until - now:.0f}s"
            else:
                state = "pronto"
            rows.append({"slot": s.label, "key": s.key_tag, "state": state, "fails": s.fails, "no_tools": s.no_tools})
        return rows

    # ------------------------------------------------------------------ quota / ricariche
    def _read_log(self) -> list[dict[str, Any]]:
        try:
            rows = []
            for line in self.log_path.read_text(encoding="utf-8").splitlines()[-4000:]:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
            return rows
        except OSError:
            return []

    @staticmethod
    def _epoch(ts: str) -> float:
        try:
            return time.mktime(time.strptime(ts, "%Y-%m-%dT%H:%M:%S"))
        except (ValueError, TypeError):
            return 0.0

    def _restore_cooldowns(self) -> None:
        """Riavviando V.A.B.S i cooldown in RAM sparivano: li rileggo dal log (es. quota giornaliera di Gemini esaurita)."""
        wall, mono = time.time(), time.monotonic()
        last: dict[tuple[str, str], float] = {}
        for r in self._read_log():
            k = (r.get("slot", ""), r.get("key", ""))   # i vecchi log non hanno la chiave: valgono per la #1
            m = re.match(r"429 rate limit \((\d+)s\)", str(r.get("reason", ""))) if r.get("event") == "failure" else None
            if m:
                last[k] = self._epoch(r.get("ts", "")) + float(m.group(1))
            elif r.get("event") == "ok":
                last.pop(k, None)      # da allora ha risposto: la quota è tornata
        for s in self.slots:
            until = max(last.get((s.label, s.key_tag), 0.0), last.get((s.label, ""), 0.0) if s.key_tag.endswith("#1") else 0.0)
            if until and until > wall:
                s.cooldown_until = max(s.cooldown_until, mono + (until - wall))

    def reset_cooldowns(self) -> int:
        n = 0
        for s in self.slots:
            if not s.dead and s.cooldown_until > time.monotonic():
                s.cooldown_until, n = 0.0, n + 1
        return n

    @staticmethod
    def _dur(sec: float) -> str:
        sec = int(sec)
        h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
        return f"{h}h {m:02d}m" if h else (f"{m}m {s:02d}s" if m else f"{s}s")

    @staticmethod
    def _k(n: int) -> str:
        return f"{n / 1000:.1f}k" if n >= 1000 else str(n)

    def quota_text(self) -> list[str]:
        wall, mono, today = time.time(), time.monotonic(), time.strftime("%Y-%m-%d")
        agg: dict[str, dict[str, Any]] = {}
        for r in self._read_log():
            ts = str(r.get("ts", ""))
            if not ts.startswith(today):
                continue
            a = agg.setdefault((r.get("slot", ""), r.get("key", "")), {"req": 0, "tok": 0, "fail": 0, "mreq": 0, "mtok": 0,
                                                                       "tin": 0, "tout": 0, "api": 0})
            recent = wall - self._epoch(ts) <= 60
            if r.get("event") == "tool_retry":   # richiesta rifiutata e ritentata: per il provider conta (RPD)
                a["req"] += 1
                a["mreq"] += recent
            elif r.get("event") == "ok":
                a["req"] += 1
                a["tok"] += int(r.get("tokens") or 0)
                a["tin"] += int(r.get("tin") or 0)      # entrata/uscita separate (righe vecchie: 0)
                a["tout"] += int(r.get("tout") or 0)
                a["api"] += r.get("src") == "api"
                if recent:
                    a["mreq"] += 1
                    a["mtok"] += int(r.get("tokens") or 0)
            elif r.get("event") in ("failure", "PIVOT"):
                a["fail"] += 1
        out = [f"{'SLOT':<44} {'STATO / RICARICA':<38} {'OGGI':<28} ULTIMO MINUTO"]
        for s in self.slots:
            a = {"req": 0, "tok": 0, "fail": 0, "mreq": 0, "mtok": 0, "tin": 0, "tout": 0, "api": 0}
            for k in {(s.label, s.key_tag)} | ({(s.label, "")} if s.key_tag.endswith("#1") else set()):
                for f, v in agg.get(k, {}).items():
                    a[f] += v
            if s.dead:
                state = f"✗ disattivato ({s.dead_reason})"
            elif mono < s.cooldown_until:
                left = s.cooldown_until - mono
                when = time.localtime(wall + left)
                clock = time.strftime("%H:%M", when) + ("" if time.strftime("%Y-%m-%d", when) == today else " di domani")
                state = f"⏳ ricarica tra {self._dur(left)} (alle {clock})"
            else:
                state = "● pronto"
            today_txt = f"{a['req']} ric · ~{self._k(a['tok'])} tk" + (f" · {a['fail']} err" if a["fail"] else "")
            if a["tin"] or a["tout"]:
                today_txt += f" (in {self._k(a['tin'])}/out {self._k(a['tout'])}, api {a['api']}/{a['req']})"
            name = s.label + (f" [{s.key_tag}]" if len(self._by_provider.get(s.provider.name, [])) > len({x.model for x in self._by_provider.get(s.provider.name, [])}) else "")
            out.append(f"{name:<44} {state:<38} {today_txt:<28} {a['mreq']} ric · ~{self._k(a['mtok'])} tk")
        out += ["",
                "Token = quelli comunicati dall'API quando ci sono ('api N/M' = N risposte su M con i numeri del provider), altrimenti "
                "stime di V.A.B.S (caratteri / 3). La quota residua i provider gratuiti non la comunicano. 'ric' = richieste, 'err' = rifiutate.",
                "Costo dei modelli gratuiti: 0. Quelli a pagamento li accendi tu: la spesa in denaro si vede sul sito del fornitore.",
                *tetti.status_lines(self.log_path, None),
                "L'orario di ricarica è quello comunicato dal provider con l'errore 429. Per riprovare subito gli slot in attesa:  /quota riprova"]
        return out

    def status_text(self) -> list[str]:
        return [f"  {r['slot']:<48} [{r['key']}] {r['state']}" for r in self.status()]

    async def ping(self, every_model: bool = False, provider: str | None = None) -> list[tuple[str, bool, str]]:
        results, seen = [], set()
        for slot in self.slots:
            if provider and slot.provider.name != provider:
                continue
            if not every_model and id(slot.client) in seen:
                continue
            if slot.provider.paid and provider is None:   # un controllo generale non spende
                results.append((slot.label, True, "a pagamento: non provato per non spendere"))
                continue
            seen.add(id(slot.client))
            if provider is None and self.guard is not None and not self.guard.allows(slot.provider.name, slot.model):
                results.append((slot.label, False, "saltato: messo da parte finché non decidi (Impostazioni → Collegamenti)"))
                continue
            if not self._terms_ok(slot.provider.name) or (slot.provider.paid and not collegamenti.claim(slot.provider.name)):   # nessuna richiesta senza le condizioni confermate
                results.append((slot.label, False, "saltato: condizioni del provider non confermate o escluso"))
                continue
            t0 = time.monotonic()
            try:
                await slot.client.chat.completions.create(
                    model=slot.model, max_tokens=64, messages=[{"role": "user", "content": "Rispondi solo con: ok"}]
                )
                results.append((slot.label, True, f"{(time.monotonic() - t0) * 1000:.0f} ms"))
                self._on_success(slot)
            except Exception as exc:
                results.append((slot.label, False, f"{self._on_failure(slot, exc)} — {str(exc)[:120]}"))
        return results

    async def list_models(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        seen = set()
        for slot in self.slots:
            if id(slot.client) in seen:
                continue
            seen.add(id(slot.client))
            if not self._terms_ok(slot.provider.name):   # neanche l'elenco dei modelli senza conferma
                out[slot.key_tag] = ["saltato: condizioni del provider non confermate"]
                continue
            if self.guard is not None and slot.provider.name in self.guard.aside:
                out[slot.key_tag] = ["errore: messo da parte finché non decidi (Impostazioni → Collegamenti)"]
                continue
            try:
                page = await slot.client.models.list()
                ids = sorted(getattr(m, "id", str(m)) for m in page.data)
                out[slot.key_tag] = ids
            except Exception as exc:
                out[slot.key_tag] = [f"errore: {self.san.redact(str(exc))[:120]}"]
        return out


# ---------------------------------------------------------------------- CLI
async def _main() -> None:
    ap = argparse.ArgumentParser(description="Diagnostica del router LLM")
    ap.add_argument("--status", action="store_true", help="mostra gli slot configurati (nessuna chiamata di rete)")
    ap.add_argument("--ping", action="store_true", help="1 chiamata minima per ogni chiave")
    ap.add_argument("--all", action="store_true", help="con --ping: prova ogni modello")
    ap.add_argument("--models", action="store_true", help="elenca i modelli realmente disponibili per ogni chiave")
    ap.add_argument("--chat", metavar="TESTO", help="invia un prompt di prova in streaming")
    ap.add_argument("--task", default="smart", choices=list(TASK_ORDER))
    args = ap.parse_args()

    router = LLMRouter()
    if not router.has_providers:
        print("Nessuna API key valida in .env — copia .env.example in .env e compilalo (README, sezione «Chiavi gratuite»).")
        return
    if args.status or not (args.ping or args.models or args.chat):
        print("Slot configurati (ordine di priorità per task 'smart'):")
        print("\n".join(router.status_text()))
    if args.models:
        for key, ids in (await router.list_models()).items():
            print(f"\n[{key}]\n  " + "\n  ".join(ids[:60]))
    if args.ping:
        for label, ok, info in await router.ping(args.all):
            print(f"{'OK ' if ok else 'ERR'} {label:<48} {info}")
    if args.chat:
        async for ev in router.stream([{"role": "user", "content": args.chat}], task=args.task):
            if ev["type"] == "text":
                print(ev["delta"], end="", flush=True)
            elif ev["type"] in ("provider", "fallback", "status", "reset"):
                print(f"\n<{ev['type']}: {ev.get('provider', '')}/{ev.get('model', '')}{ev.get('reason', '')}{ev.get('message', '')}>")
        print()


if __name__ == "__main__":
    asyncio.run(_main())
