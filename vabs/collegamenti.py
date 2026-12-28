"""
vabs/collegamenti.py — Le chiavi delle altre IA: riconoscerle, dire se sono gratis o a pagamento, accenderle e spegnerle.

Scelta dell'utente (STATO.md, 2026-12-28): V.A.B.S resta gratuito, ma chi ha già una chiave o un piano a pagamento può usarlo.
  * il fornitore si riconosce dall'inizio della chiave; se due fornitori hanno chiavi uguali sceglie l'utente: una chiave non
    si prova MAI presso un fornitore diverso dal suo;
  * «gratis» o «a pagamento» lo dice il fornitore quando può (OpenRouter), oppure si deduce da ciò che risponde (Gemini, Groq),
    oppure è scritto nel catalogo (OpenAI, Anthropic, xAI, DeepSeek vendono solo a credito). Se non si sa, si chiede all'utente;
  * ciò che è a pagamento parte solo se l'utente permette la spesa, con un tetto di richieste al giorno. La spesa in denaro
    V.A.B.S non la vede: il tetto vero si mette sul sito del fornitore;
  * spento o in dubbio = messo da parte solo quel collegamento: gli altri continuano.
Chi cambia queste scelte è l'utente (pagina Collegamenti dal PC o terminale), mai un modello: lo stato è in <dati>/collegamenti.json
(0600), cartella che gli strumenti dell'agente non leggono e non scrivono. Le chiavi restano nel file .env.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import httpx

from . import chatgpt
from .config import atomic_write, data_dir, remove_env_var, set_env_var
from .providers import BUILTIN, ProviderSpec

__all__ = ["CATALOG", "Fornitore", "Esito", "FREE", "PAID", "guess", "check", "load", "record", "add", "remove", "update",
           "off", "extend", "tune", "paid_names", "over", "reserve", "claude_key_on", "stamp", "rows", "cli", "KeyClient"]

FILE = "collegamenti.json"
FREE, PAID, UNKNOWN = "free", "paid", ""
DAY_LIMIT = 30            # richieste al giorno di serie per un collegamento a pagamento (0 = nessun tetto)
CLAUDE_USD = 5            # per la chiave di Claude il tetto è in dollari: una sua richiesta ne contiene molte, e la spesa la riporta Claude Code
USED = "collegamenti_uso.log"   # una riga per ogni richiesta a pagamento, scritta PRIMA di mandarla
PAID_INPUT = 60_000       # token per richiesta: ogni token si paga
CREDIT_WAIT = 3600.0      # credito finito: si riprova dopo un'ora
TIMEOUT = 20.0


@dataclass(frozen=True)
class Fornitore:
    name: str
    label: str
    prefix: str                        # regex dell'inizio della chiave ("" = nessun inizio proprio)
    page: str                          # dove si crea la chiave
    plan: str = UNKNOWN                # FREE/PAID quando vale per tutti i conti; vuoto = va controllato o chiesto
    spend_page: str = ""               # dove si vede e si limita la spesa
    spec: ProviderSpec | None = None   # come si usa (i fornitori inclusi stanno in providers.BUILTIN)
    prefer: tuple[str, ...] = ()       # modelli da proporre, in ordine (regex)
    api: str = "chat"                  # chat | responses (OpenAI) | claude (la chiave serve al programma claude)
    shape: str = ""                    # forma della chiave usata anche da altri: si propone, ma conferma l'utente


def _paid_spec(name: str, base: str, env: str, **kw: Any) -> ProviderSpec:
    return ProviderSpec(name, base, env, (), PAID_INPUT, shared_quota=True, **kw)


CATALOG: dict[str, Fornitore] = {f.name: f for f in (
    Fornitore("gemini", "Google Gemini", r"AIza|AQ\.", "https://aistudio.google.com/apikey", spend_page="https://aistudio.google.com/usage"),
    Fornitore("groq", "Groq", r"gsk_", "https://console.groq.com/keys", spend_page="https://console.groq.com/settings/billing",
              prefer=(r"gpt-oss-120b", r"gpt-oss-20b")),
    Fornitore("openrouter", "OpenRouter", r"sk-or-", "https://openrouter.ai/keys", spend_page="https://openrouter.ai/settings/credits"),
    Fornitore("nvidia", "NVIDIA", r"nvapi-", "https://build.nvidia.com/settings/api-keys"),
    Fornitore("cerebras", "Cerebras", r"csk-", "https://cloud.cerebras.ai", spend_page="https://cloud.cerebras.ai",
              spec=ProviderSpec("cerebras", "https://api.cerebras.ai/v1", "CEREBRAS_API_KEY", (), 30_000, shared_quota=True,
                                free_evidence="https://inference-docs.cerebras.ai/support/rate-limits", needs_attestation=True),
              prefer=(r"gpt-oss-120b", r"qwen", r"llama")),
    Fornitore("mistral", "Mistral", "", "https://console.mistral.ai/api-keys", spend_page="https://console.mistral.ai/billing",
              shape=r"[A-Za-z0-9]{32}$",
              spec=_paid_spec("mistral", "https://api.mistral.ai/v1", "MISTRAL_API_KEY", free_evidence="https://mistral.ai/pricing",
                              needs_attestation=True),
              prefer=(r"mistral-medium-latest", r"mistral-small-latest", r"mistral-large-latest")),
    Fornitore("openai", "OpenAI (API)", r"sk-(proj|svcacct|admin)-", "https://platform.openai.com/api-keys", PAID,
              "https://platform.openai.com/settings/organization/limits", shape=r"sk-[A-Za-z0-9]{40,}$",
              spec=_paid_spec("openai", chatgpt.API, "OPENAI_API_KEY", min_output_tokens=16_000), api="responses",
              prefer=(r"gpt-[\d.]+-sol$", r"gpt-[\d.]+-terra$", r"gpt-[\d.]+-luna$", r"gpt-[\d.]+(-mini)?$")),
    Fornitore("xai", "xAI (Grok)", r"xai-", "https://console.x.ai", PAID, "https://console.x.ai",
              spec=_paid_spec("xai", "https://api.grok.com/v1", "XAI_API_KEY", max_tokens_field="max_completion_tokens",
                              min_output_tokens=8_000),
              prefer=(r"grok-[\d.]+$", r"grok-")),
    # col ragionamento acceso DeepSeek rifiuta (400) le richieste con strumenti se non gli si rimanda il suo ragionamento
    # (https://api-docs.deepseek.com/guides/thinking_mode, letta il 2026-12-28): qui si usa spento
    Fornitore("deepseek", "DeepSeek", "", "https://platform.deepseek.com/api_keys", PAID, "https://platform.deepseek.com/usage",
              shape=r"sk-[0-9a-f]{32}$",
              spec=_paid_spec("deepseek", "https://api.deepseek.com", "DEEPSEEK_API_KEY",
                              extra=(("extra_body", {"thinking": {"type": "disabled"}}), ("stream_options", {"include_usage": True}))),
              prefer=(r"deepseek-flash", r"deepseek-v[\d.]+-pro", r"deepseek")),
    Fornitore("anthropic", "Claude (API)", r"sk-ant-", "https://platform.claude.com/settings/keys", PAID,
              "https://platform.claude.com/settings/limits",
              spec=_paid_spec("anthropic", "https://api.anthropic.com/v1", "ANTHROPIC_API_KEY"), api="claude"),
)}

_FREE_PLAN = ("gemini", "groq", "openrouter", "nvidia")   # hanno un piano gratuito (gli altri: lo dice il loro sito)
# modelli Gemini senza piano gratuito (https://ai.google.dev/gemini-api/docs/pricing, letta il 2026-12-28): con un conto
# gratuito rispondono con un errore che contiene «free_tier», con un conto a pagamento rispondono (1 token)
_GEMINI_PAID = ("gemini-3.1-pro-preview", "gemini-4-neon", "gemini-4-carbon")
_GROQ_PROBE = 9_000       # più del limite al minuto del piano gratuito (8.000): Groq rifiuta prima di lavorare e dice di che piano sei
_NOT_CHAT = re.compile(r"embed|image|imagine|tts|audio|whisper|moderation|realtime|transcri|dall|sora|video|search|cyber|rosalind"
                       r"|instruct|ocr|live|voxtral|guard|babbage|davinci|codestral-mamba|deep-research|computer-use", re.I)


@dataclass
class Esito:
    ok: bool
    plan: str = UNKNOWN
    source: str = ""          # fornitore (lo dice lui) | dedotto | catalogo
    detail: str = ""
    models: tuple[str, ...] = ()
    mute: bool = False        # il fornitore non ha risposto alla prova (limite o guasto): non dimostra niente


# ------------------------------------------------------------------ stato
def _path(data: Path | None = None) -> Path:
    return Path(data or data_dir()) / FILE


_cache: tuple[str, Any, str] = ("", None, "{}")   # il router chiede lo stato a ogni scelta del modello


def stamp(data: Path | None = None) -> tuple[int, ...]:
    """Cambia quando l'utente cambia un collegamento: i router aperti (anche in altri processi) si ricostruiscono.
    Non basta la data: due scelte nello stesso istante hanno la stessa (ogni salvataggio però è un file nuovo)."""
    try:
        st = _path(data).stat()
    except OSError:
        return ()
    return st.st_mtime_ns, st.st_size, st.st_ino


def load(data: Path | None = None) -> dict[str, dict[str, Any]]:
    global _cache
    p = _path(data)
    try:
        now = stamp(data)
        if not now or _cache[:2] != (str(p), now):
            _cache = (str(p), now, p.read_text(encoding="utf-8"))
        d = json.loads(_cache[2])
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in d.items() if k in CATALOG and isinstance(v, dict)} if isinstance(d, dict) else {}


def _save(d: dict[str, Any], data: Path | None = None) -> None:
    global _cache
    text = json.dumps(d, indent=1, ensure_ascii=False)
    atomic_write(_path(data), text)
    _cache = (str(_path(data)), stamp(data), text)


def record(name: str, data: Path | None = None) -> dict[str, Any]:
    return load(data).get(name, {})


def touch(data: Path | None = None) -> None:
    _save(load(data), data)


def _spec(name: str) -> ProviderSpec:
    f = CATALOG[name]
    return f.spec or BUILTIN[name]


def _env_keys(name: str) -> str:
    env = _spec(name).key_env
    return (os.getenv(env) or os.getenv(env + "S") or "").strip()


def _key(name: str) -> str:
    return re.split(r"[,\s]+", _env_keys(name))[0]


def _ready(name: str, rec: dict[str, Any]) -> bool:
    """Acceso e deciso: gratis, oppure a pagamento con la spesa permessa."""
    return bool(rec.get("on")) and (rec.get("plan") == FREE or (rec.get("plan") == PAID and rec.get("spend") is True))


def off(name: str, data: Path | None = None) -> bool:
    """Collegamento che non va usato. Un fornitore incluso senza una scelta salvata resta com'era prima di questa pagina."""
    rec = record(name, data)
    return not _ready(name, rec) if rec else name not in BUILTIN


def _is_paid(rec: dict[str, Any]) -> bool:
    return rec.get("plan") == PAID and rec.get("spend") is True and bool(rec.get("on"))


def paid_names(data: Path | None = None) -> frozenset[str]:
    return frozenset(n for n, r in load(data).items() if _is_paid(r))


def claude_key_on(data: Path | None = None) -> bool:
    """La chiave API di Claude va usata? Senza una scelta salvata vale quello che c'è nel .env, come sempre.
    Se il file delle scelte c'è ma non si legge, la chiave resta spenta: poteva esserci scritto «spenta»."""
    if not record("anthropic", data):
        return not _unreadable(data)
    return not off("anthropic", data)


def _unreadable(data: Path | None = None) -> bool:
    try:
        return not isinstance(json.loads(_path(data).read_text(encoding="utf-8")), dict)
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True


def claude_cap(data: Path | None = None) -> int:
    """Dollari al giorno per la chiave di Claude (0 = nessun tetto qui). Vale anche per una chiave messa nel .env a mano, a meno che
    l'utente abbia già scelto il suo tetto con VABS_BUDGET_CLAUDE_USD_DAY."""
    from . import budget
    rec = record("anthropic", data)
    return 0 if rec.get("limit") is None and budget.claude_usd_limit() else _limit("anthropic", rec)


def reserve(name: str, task: str = "smart", data: Path | None = None) -> bool:
    """A pagamento e «di riserva»: risponde solo quando i gratuiti in rete non possono (prima dei modelli di questo PC, più deboli)."""
    rec = record(name, data)
    return _is_paid(rec) and not (rec.get("first") and task == "smart")   # «primo» vale solo per i lavori difficili


def _limit(name: str, rec: dict[str, Any]) -> int:
    """Il tetto al giorno: quello scelto (0 = nessuno), altrimenti quello di serie."""
    n = rec.get("limit")
    return int(n) if n is not None else CLAUDE_USD if CATALOG[name].api == "claude" else DAY_LIMIT


def over(name: str, data: Path | None = None) -> bool:
    """Tetto di richieste al giorno raggiunto (ultime 24 ore)."""
    rec = record(name, data)
    if not _is_paid(rec) or not (limit := _limit(name, rec)):
        return False
    try:
        return used(name, data) >= limit
    except OSError:
        return True   # il conteggio non si legge: non si spende, ma i gratuiti continuano


def _uses(data: Path | None = None) -> list[tuple[float, str]]:
    try:
        lines = _path(data).with_name(USED).read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return []
    out, since = [], time.time() - 86400
    for ln in lines:
        when, _, name = ln.partition(" ")
        try:
            if float(when) > since:
                out.append((float(when), name))
        except ValueError:
            continue
    return out


def used(name: str, data: Path | None = None) -> int:
    """Richieste a pagamento mandate nelle ultime 24 ore, comprese quelle fallite o fermate a metà."""
    return sum(1 for _, n in _uses(data) if n == name)


def claim(name: str, data: Path | None = None) -> bool:
    """Segna una richiesta a pagamento prima di mandarla. False = tetto raggiunto o spesa non permessa: non va mandata.
    Con il blocco del file due richieste insieme, anche di programmi diversi, non superano il tetto."""
    from . import oscompat
    if name not in CATALOG:   # l'abbonamento ChatGPT ha i limiti del suo piano
        return True
    rec = record(name, data)
    if not _is_paid(rec):
        return False
    p = _path(data).with_name(USED)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.with_suffix(".lock").open("a+") as lock:
            oscompat.lock_file(lock)
            rows = _uses(data)
            if (limit := _limit(name, rec)) and sum(1 for _, n in rows if n == name) >= limit:
                return False
            if p.exists() and p.stat().st_size > 512_000:   # si tengono solo le ultime 24 ore, che sono quelle che contano
                atomic_write(p, "".join(f"{t} {n}\n" for t, n in rows))
            with p.open("a", encoding="utf-8") as f:
                f.write(f"{time.time()} {name}\n")
    except OSError:
        return False   # se non si può contare non si spende
    return True


# ------------------------------------------------------------------ per il router
def tune(spec: ProviderSpec, data: Path | None = None) -> ProviderSpec:
    """Un fornitore incluso di cui l'utente permette la spesa: niente limiti del piano gratuito, modelli scelti da lui."""
    rec = record(spec.name, data)
    if spec.name not in CATALOG or not _is_paid(rec):
        return spec
    first = (rec["model"],) if rec.get("model") else ()   # poi quelli di serie, se il primo non risponde
    models = first + tuple(m for m in spec.default_models if m not in first)
    return replace(spec, paid=True, default_models=models, model_pattern="", max_output_tokens=0,
                   max_input_tokens=max(spec.max_input_tokens, PAID_INPUT))


def extend(providers: dict[str, ProviderSpec], order: dict[str, list[str]], data: Path | None = None) -> None:
    """Aggiunge i collegamenti accesi che non sono già tra i fornitori inclusi, e li mette al posto giusto nell'ordine."""
    for name, rec in load(data).items():
        f = CATALOG[name]
        if f.api == "claude" or not _ready(name, rec):
            continue
        if f.spec is not None and rec.get("model"):
            providers[name] = replace(f.spec, default_models=(rec["model"],), paid=_is_paid(rec))
        if name not in providers:
            continue
        for task, seq in order.items():
            if _is_paid(rec):
                seq[:] = [n for n in seq if n != name]
                seq.insert(0 if rec.get("first") and task == "smart" else len(seq), name)
            elif name not in seq:
                seq.append(name)


class KeyClient(chatgpt.Client):
    """OpenAI con una chiave: la stessa traduzione di chatgpt.py (i modelli nuovi usano gli strumenti solo su /v1/responses)."""

    def __init__(self, key: str, base: str, timeout: Any = None) -> None:
        super().__init__(timeout)
        self._key, self._base = key, base

    async def _create(self, *, max_tokens: int = 0, **kw: Any) -> Any:
        self._max = max_tokens
        return await super()._create(**kw)

    async def _list(self) -> Any:
        return await self._open_sdk().models.list()

    def _open_sdk(self) -> Any:
        import openai
        if self._sdk[1] is None:
            self._sdk = (self._key, openai.AsyncOpenAI(api_key=self._key, base_url=self._base, timeout=self._timeout, max_retries=0))
        return self._sdk[1]

    async def _open(self, req: dict[str, Any]) -> Any:
        if req.get("tools"):   # gli spazi di nomi servono solo sulla strada dell'abbonamento
            req["tools"] = req["tools"][0]["tools"]
            for it in req["input"]:
                it.pop("namespace", None)
        if getattr(self, "_max", 0):
            req["max_output_tokens"] = self._max
        return await self._open_sdk().responses.create(**req)


# ------------------------------------------------------------------ riconoscere una chiave
def guess(key: str) -> tuple[list[str], bool]:
    """(fornitori possibili, sicuro). Sicuro solo se la chiave ha un inizio che usa un fornitore solo: altrimenti conferma
    l'utente, perché la prova manda la chiave a quel fornitore."""
    key = key.strip()
    mine = [n for n, f in CATALOG.items() if f.prefix and re.match(f.prefix, key)]
    return (mine, True) if len(mine) == 1 else (mine or [n for n, f in CATALOG.items() if f.shape and re.match(f.shape, key)], False)


def clean_key(key: str) -> str:
    key = re.sub(r"^(?:export\s+)?[A-Z][A-Z0-9_]*=", "", key.strip()).strip("\"'")   # va bene anche la riga di un .env
    if not 16 <= len(key) <= 400 or re.search(r"[\s\"'#\\,]", key) or not key.isascii():
        raise ValueError("non sembra una chiave: niente spazi, virgole o virgolette, almeno 16 caratteri")
    return key


def _http(method: str, url: str, headers: dict[str, str], body: dict[str, Any] | None = None) -> httpx.Response:
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as c:   # mai seguire un rimando con la chiave in mano
        return c.request(method, url, headers=headers, json=body)


def _base(name: str) -> str:
    env = os.getenv(f"{name.upper()}_BASE_URL") if name in BUILTIN else ""   # come il router: OPENAI_BASE_URL di altri programmi no
    return (env or _spec(name).base_url).rstrip("/")


def _reason(r: httpx.Response, key: str) -> str:
    try:
        d = r.json()
        d = d[0] if isinstance(d, list) and d else d
        e = d.get("error", d.get("detail", d)) if isinstance(d, dict) else d
        text = e.get("message") if isinstance(e, dict) else e
    except (ValueError, AttributeError):
        text = ""
    return re.sub(r"\s+", " ", str(text or "")).replace(key, "…")[:200]


def check(name: str, key: str) -> Esito:
    """Prova la chiave presso il SUO fornitore. Non salva niente. Rete assente → httpx.HTTPError a chi chiama."""
    f, base = CATALOG[name], _base(name)
    auth = {"Authorization": f"Bearer {key}"}
    if f.api == "claude":
        auth = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    r = _http("GET", base + "/models", auth)
    if r.status_code in (400, 401, 403):
        return Esito(False, detail=_reason(r, key) or "chiave non valida")
    if r.status_code != 200:
        return Esito(False, detail=f"{f.label} ha risposto {r.status_code}: riprova più tardi")
    try:
        ids = [str(m.get("id") or "").removeprefix("models/") for m in r.json().get("data", [])]
    except (ValueError, AttributeError):
        ids = []
    models = tuple(i for i in ids if i and not _NOT_CHAT.search(i))
    if f.plan == PAID:
        return Esito(True, PAID, "catalogo", f"{f.label} non ha un piano gratuito per le chiavi: ogni richiesta si paga", models)
    return replace_models(_PROBES.get(name, _probe_ask)(name, base, auth, key, models), models)


def replace_models(e: Esito, models: tuple[str, ...]) -> Esito:
    e.models = e.models or models
    return e


def _say(base: str, auth: dict[str, str], model: str, max_tokens: int) -> httpx.Response:
    return _http("POST", base + "/chat/completions", auth,
                 {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": "ok"}]})


def _probe_openrouter(name: str, base: str, auth: dict[str, str], key: str, models: tuple[str, ...]) -> Esito:
    r = _http("GET", base + "/key", auth)   # l'elenco dei modelli è pubblico: è questa richiesta che prova la chiave
    if r.status_code != 200:
        return Esito(False, detail=_reason(r, key) or "chiave non valida")
    d = r.json().get("data") or {}
    if d.get("is_free_tier") is True:
        return Esito(True, FREE, "fornitore", "OpenRouter dice che non hai comprato crediti: si usano i modelli «:free»")
    return Esito(True, FREE, "fornitore", "nel conto ci sono crediti, ma V.A.B.S usa solo i modelli «:free», che costano zero. "
                                          "Per usare anche gli altri scegli «A pagamento»")


def _probe_gemini(name: str, base: str, auth: dict[str, str], key: str, models: tuple[str, ...]) -> Esito:
    model = next((m for m in _GEMINI_PAID if m in models), "")
    if not model:
        return _ask("Google non dice se il conto è gratuito")
    r = _say(base, auth, model, 1)
    if "free_tier" in r.text:
        return Esito(True, FREE, "dedotto", "Google applica a questa chiave i limiti del piano gratuito")
    if r.status_code == 200:
        return Esito(True, PAID, "dedotto", f"risponde anche {model}, che esiste solo a pagamento: il progetto Google ha la fatturazione attiva")
    return _ask("Google non dice se il conto è gratuito", r)


def _probe_groq(name: str, base: str, auth: dict[str, str], key: str, models: tuple[str, ...]) -> Esito:
    model = next((m for m in ("openai/gpt-oss-20b", "openai/gpt-oss-120b") if m in models), "")
    if not model:
        return _ask("Groq non dice se il conto è gratuito")
    r = _say(base, auth, model, _GROQ_PROBE)
    if re.search(_spec("groq").free_signal, r.text, re.I):
        return Esito(True, FREE, "dedotto", "Groq applica a questa chiave i limiti del piano gratuito")
    if r.status_code == 200:
        return Esito(True, PAID, "dedotto", "Groq accetta richieste più grandi di quelle del piano gratuito")
    return _ask("Groq non dice se il conto è gratuito", r)


def _probe_ask(name: str, base: str, auth: dict[str, str], key: str, models: tuple[str, ...]) -> Esito:
    """Nessun modo ufficiale di saperlo: una richiesta minima prova la chiave, poi decide l'utente."""
    want = _spec(name).default_models or tuple(m for p in CATALOG[name].prefer for m in models if re.search(p, m))
    model = next((m for m in want if m in models), want[0] if want else (models[0] if models else ""))
    r = _say(base, auth, model, 1)
    if r.status_code in (401, 403):
        return Esito(False, detail=_reason(r, key) or "chiave non valida")
    if r.status_code == 402:
        return Esito(True, PAID, "fornitore", f"{CATALOG[name].label} chiede un pagamento per rispondere")
    return _ask(f"{CATALOG[name].label} non dice se il conto è gratuito", r)


def _ask(why: str, r: httpx.Response | None = None) -> Esito:
    return Esito(True, UNKNOWN, "", why + ": dillo tu", mute=r is not None and (r.status_code == 429 or r.status_code >= 500))


_PROBES = {"openrouter": _probe_openrouter, "gemini": _probe_gemini, "groq": _probe_groq}


def _best(name: str, models: tuple[str, ...]) -> str:
    """Il modello proposto: il primo che corrisponde, il più nuovo della famiglia (numero di versione più alto)."""
    def ver(m: str) -> tuple[float, ...]:
        return tuple(float(x) for x in re.findall(r"\d+(?:\.\d+)?", m)[:1])
    for p in CATALOG[name].prefer:
        hits = sorted((m for m in models if re.search(p, m)), key=ver, reverse=True)
        if hits:
            return hits[0]
    return models[0] if models else ""


# ------------------------------------------------------------------ scelte dell'utente
def add(name: str, key: str, esito: Esito, env_path: Path, data: Path | None = None, guard: Any = None) -> dict[str, Any]:
    """Salva la chiave già provata. Gratis = acceso subito; a pagamento o in dubbio = spento finché l'utente non decide."""
    f = CATALOG[name]
    set_env_var(env_path, _spec(name).key_env, clean_key(key))
    os.environ[_spec(name).key_env] = key.strip()
    return _settle(name, esito, data, guard) | {"label": f.label}


def _settle(name: str, e: Esito, data: Path | None, guard: Any) -> dict[str, Any]:
    d = load(data)
    old = d.get(name) or {}
    rec = {**old, "plan": e.plan, "source": e.source, "detail": e.detail, "at": time.strftime("%Y-%m-%d"), "models": list(e.models)[:400]}
    rec.pop("removed", None)
    if e.plan != PAID:
        rec["spend"] = False
    rec["on"] = e.plan == FREE or (e.plan == PAID and rec.get("spend") is True and bool(old.get("on")))
    if CATALOG[name].api != "claude" and rec.get("model") not in rec["models"]:
        rec["model"] = _best(name, tuple(rec["models"])) if CATALOG[name].spec is not None else ""
    d[name] = rec
    _save(d, data)
    _attest(name, rec, guard)
    return rec


def _attest(name: str, rec: dict[str, Any], guard: Any) -> None:
    if guard is None or not _spec(name).needs_attestation:
        return
    if rec.get("plan") == FREE:
        guard.attest(name, how="utente (Collegamenti)" if rec.get("source") == "utente" else "riconosciuta: " + str(rec.get("detail", ""))[:120])
    else:
        guard.revoke(name)


def forget(name: str, data: Path | None = None) -> None:
    """Nessuna scelta salvata: vale di nuovo il comportamento di serie (/chiave)."""
    d = load(data)
    if d.pop(name, None) is not None:
        _save(d, data)


def recheck(name: str, data: Path | None = None, guard: Any = None) -> Esito:
    """Riprova la chiave già salvata. Se non è più valida la scelta resta, ma il collegamento si spegne."""
    e = check(name, _key(name))
    d = load(data)
    rec = d.get(name) or {}
    if e.ok and not e.plan:   # il fornitore non lo dice (o in questo momento non risponde): resta tutto com'era
        if rec.get("plan") == PAID and rec.get("source") in _PROVED and not e.mute:
            d[name] = {**rec, "source": "", "detail": ""}   # non è più dimostrato: l'utente può dire che è gratis
            _save(d, data)
        if rec.get("plan") or not rec:
            e.detail = "il fornitore non dice se il conto è gratuito: resta com'era"
        return e
    if e.ok:
        if not rec and CATALOG[name].api == "claude":   # chiave messa nel .env prima di questa pagina: era già in uso
            d[name] = _before(name)
            _save(d, data)
        _settle(name, e, data, guard)
    return e


def refresh_models(catalogs: dict[str, list[str]], data: Path | None = None) -> list[str]:
    """la ricerca dei modelli aggiorna l'elenco da cui l'utente sceglie. Il modello scelto, il piano e la spesa non si toccano."""
    d, out, changed = load(data), [], False
    for name, ids in catalogs.items():
        rec = d.get(name)
        if name not in CATALOG or not rec or rec.get("removed"):
            continue
        models, old = [i for i in ids if i and not _NOT_CHAT.search(i)][:400], rec.get("models") or []
        if not models:
            continue
        if set(models) != set(old):
            d[name], changed = {**rec, "models": models}, True
            out.append(f"{CATALOG[name].label}: elenco dei modelli aggiornato, {len(set(models) - set(old))} nuovi")
        if rec.get("model") and rec["model"] not in models:
            out.append(f"! {CATALOG[name].label}: il modello che hai scelto ({rec['model']}) non c'è più, scegline un altro in Collegamenti")
    if changed:
        _save(d, data)
    return out


_PROVED = ("fornitore", "dedotto")


def _before(name: str) -> dict[str, Any]:
    """Com'era un collegamento prima che l'utente scegliesse qualcosa qui."""
    if CATALOG[name].api == "claude":
        return {"on": True, "plan": PAID, "spend": True, "source": "", "models": []}
    return {"on": True, "plan": FREE if name in BUILTIN else PAID, "source": "", "models": []}


def update(name: str, data: Path | None = None, guard: Any = None, **ch: Any) -> dict[str, Any]:
    """Una scelta dell'utente: plan, spend, on, first, limit, model. Solleva ValueError se non si può."""
    if name not in CATALOG or not _env_keys(name):
        raise ValueError("questo collegamento non c'è")
    d = load(data)
    rec = d.get(name) or _before(name)
    if rec.get("removed"):   # tolta e rimessa a mano nel .env: si riparte da spento
        rec = {**_before(name), "on": False, "spend": False}
    if "plan" in ch:
        if ch["plan"] not in (FREE, PAID):
            raise ValueError("scegli «Gratis» o «A pagamento»")
        if ch["plan"] == FREE and CATALOG[name].plan == PAID:
            raise ValueError(f"{CATALOG[name].label} non ha un piano gratuito per le chiavi: ogni richiesta si paga")
        if ch["plan"] == FREE and rec.get("plan") == PAID and rec.get("source") in _PROVED:
            raise ValueError("il fornitore tratta questa chiave come a pagamento: se hai cambiato piano, tocca «Ricontrolla»")
        rec.update(plan=ch["plan"], source="utente", detail="", spend=False, on=ch["plan"] == FREE, at=time.strftime("%Y-%m-%d"))
        _attest(name, rec, guard)
    if "spend" in ch:
        if rec.get("plan") != PAID:
            raise ValueError("la spesa si permette solo per un collegamento a pagamento")
        rec.update(spend=ch["spend"] is True, on=ch["spend"] is True)
        rec.setdefault("limit", CLAUDE_USD if CATALOG[name].api == "claude" else DAY_LIMIT)
    if "on" in ch:
        if ch["on"] is True and not _ready(name, {**rec, "on": True}):
            raise ValueError("prima scegli se è gratis o a pagamento")
        rec["on"] = ch["on"] is True
    if "first" in ch:
        rec["first"] = ch["first"] is True
    if "limit" in ch:
        n = ch["limit"]
        if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n <= 100_000:
            raise ValueError("il tetto è un numero intero (0 = nessun tetto)")
        rec["limit"] = n
    if "model" in ch:
        if ch["model"] and ch["model"] not in (rec.get("models") or []):
            raise ValueError("questo modello non è nell'elenco del fornitore")
        rec["model"] = ch["model"]
    d[name] = rec
    _save(d, data)
    return rec


def remove(name: str, env_path: Path, data: Path | None = None, guard: Any = None) -> None:
    """Toglie la chiave. Resta il segno «tolto»: un altro V.A.B.S aperto ha ancora la chiave in memoria e non deve usarla."""
    env = _spec(name).key_env
    for v in (env, env + "S"):
        remove_env_var(env_path, v)
        os.environ.pop(v, None)
    d = load(data)
    d[name] = {"on": False, "removed": True}
    _save(d, data)
    if guard is not None:
        guard.revoke(name)


# ------------------------------------------------------------------ per la pagina e il terminale (mai la chiave)
def terms_missing(name: str, data: Path | None = None) -> bool:
    from . import provider_terms as t
    ok = {t.GEMINI: t.gemini_ok, t.GROQ: t.groq_ok, t.NVIDIA: t.nvidia_ok}.get(name)
    return ok is not None and not ok(data)


def _claude_spent(log_path: Path | str) -> float:
    from . import budget
    return round(budget.claude_spent(Path(log_path).with_name("claude_core.jsonl"), key_only=True), 2) if log_path else 0.0


def rows(data: Path | None = None, log_path: Path | str = "", guard: Any = None, active: Any = ()) -> list[dict[str, Any]]:
    """Un elenco per la pagina: ogni collegamento con chiave, poi i fornitori che si possono aggiungere."""
    st, out = load(data), []
    aside = getattr(guard, "aside", None) or {}
    for name, f in CATALOG.items():
        rec, has = st.get(name) or {}, bool(_env_keys(name))
        if rec.get("removed"):
            rec = {}
        row: dict[str, Any] = {"name": name, "label": f.label, "page": f.page, "spend_page": f.spend_page, "key": has,
                               "free": f.plan or (FREE if name in _FREE_PLAN else "")}
        if has:
            plan = rec.get("plan", "")
            source, detail = rec.get("source", ""), rec.get("detail", "")
            if not rec:   # chiave messa prima di questa pagina
                plan = PAID if f.plan == PAID else FREE if guard is not None and guard.attestation_age(name) is not None or not _spec(name).needs_attestation else ""
            on = claude_key_on(data) if name == "anthropic" else not off(name, data) or (not rec and name in active)
            row |= {"plan": plan, "source": source, "detail": detail, "on": on, "at": rec.get("at", ""),
                    "spend": rec.get("spend") is True or (name == "anthropic" and not rec), "first": bool(rec.get("first")),
                    "limit": claude_cap(data) if f.api == "claude" else _limit(name, rec), "model": rec.get("model", ""), "models": rec.get("models") or [],
                    "fixed": f.plan == PAID, "claude": f.api == "claude", "terms": terms_missing(name, data),
                    "why": "; ".join(v.message for v in aside.get(name, [])) if on else ""}
            if plan == PAID:
                try:
                    row["used"] = _claude_spent(log_path) if f.api == "claude" else used(name, data)
                except OSError:
                    row["used"], row["why"] = 0, f"non riesco a contare le richieste ({USED} non si legge): finché è così non spendo"
        out.append(row)
    return out


_PLAN_TEXT = {FREE: "gratis", PAID: "a pagamento", UNKNOWN: "non si sa: dillo tu"}


def status_lines(data: Path | None = None, log_path: Path | str = "", guard: Any = None, active: Any = ()) -> list[str]:
    from .i18n import tr as t
    out = [t("Collegamenti (chiavi delle altre IA):")]
    for r in rows(data, log_path, guard, active):
        if not r["key"]:
            continue
        line = f"  {r['name']:<11}{t(_PLAN_TEXT[r['plan']]):<26}{t('acceso') if r['on'] else t('spento')}"
        if r["plan"] == PAID and r["on"] and not r["claude"]:
            line += " · " + (t("oggi {n} richieste su {m}").replace("{m}", str(r["limit"])) if r["limit"] else t("oggi {n} richieste")).replace("{n}", str(r.get("used", 0)))
            line += " · " + (t("prima per i lavori difficili") if r["first"] else t("di riserva"))
        if r["claude"] and r["on"]:
            line += " · " + (t("oggi {n} $ su {m}").replace("{m}", str(r["limit"])) if r["limit"] else t("oggi {n} $")).replace("{n}", str(r.get("used", 0)))
        if r["terms"]:
            line += " · " + t("condizioni da confermare: {0}").format(f"./vabs.sh --{r['name']}-terms")
        if r["why"]:
            line += " · " + t("messo da parte: {0}").format(t(r["why"]))
        out.append(line)
    if len(out) == 1:
        out.append(t("  nessuna chiave"))
    return out


USAGE = "uso: ./vabs.sh --collegamenti [stato|aggiungi|togli NOME|gratis NOME|pagamento NOME|accendi NOME|spegni NOME|controlla NOME]"


def cli(args: list[str], env_path: Path, ask: Any = None, secret: Any = None, data: Path | None = None) -> int:
    """`--collegamenti …`: le stesse scelte della pagina, dal terminale del PC."""
    from .freeguard import FreeGuard
    from .provider_terms import _ask as term_ask, _yes
    guard, ask = FreeGuard(data=data), ask or term_ask
    cmd, name = (args[0] if args else "stato").lower(), (args[1] if len(args) > 1 else "").lower()
    if cmd in ("stato", "status"):
        print("\n".join(status_lines(data, guard=guard)))
        return 0
    if ask is term_ask and not sys.stdin.isatty():   # i comandi lanciati da un modello non hanno un terminale vero
        print("queste scelte si fanno da un terminale del PC")
        return 2
    if cmd in ("aggiungi", "add"):
        return _cli_add(env_path, guard, ask, secret, data)
    if name not in CATALOG:
        print(USAGE + "\n" + "NOME: " + ", ".join(CATALOG))
        return 2
    try:
        if cmd in ("togli", "remove"):
            remove(name, env_path, data, guard)
        elif cmd in ("gratis", "free"):
            update(name, data, guard, plan=FREE)
        elif cmd in ("pagamento", "paid"):
            if record(name, data).get("plan") != PAID:
                update(name, data, guard, plan=PAID)
            print(spend_text(name))
            if not _yes(ask("Permetti a V.A.B.S di spendere con questa chiave? [s/N] ")):
                print("resta spento")
                return 1
            update(name, data, guard, spend=True)
        elif cmd in ("accendi", "on", "spegni", "off"):
            update(name, data, guard, on=cmd in ("accendi", "on"))
        elif cmd in ("controlla", "check"):
            e = recheck(name, data, guard)
            print(("✓ " if e.ok else "✗ ") + e.detail)
        else:
            print(USAGE)
            return 2
    except (ValueError, OSError, httpx.HTTPError) as e:
        print(f"✗ {e}")
        return 1
    print("\n".join(status_lines(data, guard=guard)))
    return 0


def _cli_add(env_path: Path, guard: Any, ask: Any, secret: Any, data: Path | None) -> int:
    import getpass
    try:
        key = clean_key((secret or getpass.getpass)("Incolla la chiave (non si vede): "))
        names, sure = guess(key)
        name = names[0] if sure else ask(f"Di chi è questa chiave? ({', '.join(names or CATALOG)}) ").strip().lower()
        if name not in CATALOG:
            print("fornitore sconosciuto: nessuna modifica")
            return 1
        e = check(name, key)
        if not e.ok:
            print(f"✗ {CATALOG[name].label}: {e.detail}")
            return 1
        add(name, key, e, env_path, data, guard)
    except (EOFError, KeyboardInterrupt):
        print("\nannullato: nessuna modifica")
        return 2
    except (ValueError, OSError, httpx.HTTPError) as e2:
        print(f"✗ {e2}")
        return 1
    print(f"✓ {CATALOG[name].label}: {_PLAN_TEXT[e.plan]}. {e.detail}")
    if e.plan == UNKNOWN:
        print(f"./vabs.sh --collegamenti gratis {name}   oppure   ./vabs.sh --collegamenti pagamento {name}")
    elif e.plan == PAID:
        print(f"È spento: per usarlo ./vabs.sh --collegamenti pagamento {name}")
    return 0


def spend_text(name: str) -> str:
    return " ".join(spend_parts(name))


def spend_parts(name: str) -> list[str]:
    f = CATALOG[name]
    if f.api == "claude":
        return [f"{f.label}: ogni richiesta costa denaro vero, al prezzo del fornitore. Il tetto sicuro è quello che metti qui: {f.spend_page or f.page}. "
                f"V.A.B.S ferma Claude dopo {CLAUDE_USD} $ in 24 ore (si cambia), secondo la cifra che riporta Claude Code: il lavoro in corso "
                "finisce e può superarla. Gli ospiti non la usano mai.",
                "Con questa chiave accesa Claude lavora a consumo invece che col tuo abbonamento."]
    return [f"{f.label}: ogni richiesta costa denaro vero, al prezzo del fornitore. V.A.B.S non vede quanto spendi: il tetto in denaro "
            f"si mette qui: {f.spend_page or f.page}. V.A.B.S si ferma a {DAY_LIMIT} richieste al giorno (si cambia). "
            "Lo usano anche le deleghe, le traduzioni e i lavori programmati; gli ospiti mai."]
