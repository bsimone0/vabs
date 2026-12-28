"""
vabs/providers.py — Registro dei provider LLM: default + providers.json (dati, non codice).

providers.json (accanto a .env), tutto opzionale:
{
  "providers": [
    {"name": "cerebras", "base_url": "https://api.cerebras.ai/v1", "key_env": "CEREBRAS_API_KEY",
     "models": ["llama-3.3-70b"], "max_input_tokens": 30000, "shared_quota": true,
     "supports_tools": true, "free_evidence": "https://...pagina che documenta il piano gratuito"},
    {"name": "groq", "models": ["openai/gpt-oss-120b"]}          <- override di un provider incluso (solo models / max_input_tokens / supports_tools)
  ],
  "task_order": {"smart": ["gemini", "groq", "cerebras"]}
}
I provider non elencati in un task_order vengono accodati in fondo (fallback).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .config import atomic_write

__all__ = ["ProviderSpec", "BUILTIN", "RETIRED", "BUILTIN_ORDER", "TASKS", "NAME_RE", "KEY_ENV_RE", "load_config", "save_config",
           "load_providers", "validate_new_provider", "spec_to_dict", "providers_path", "is_local_url"]

NAME_RE = re.compile(r"^[a-z][a-z0-9]{1,23}$")
KEY_ENV_RE = re.compile(r"^[A-Z][A-Z0-9_]{3,48}$")
TASKS = ("smart", "fast", "long")


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    base_url: str
    key_env: str                       # es. GEMINI_API_KEY
    default_models: tuple[str, ...]
    max_input_tokens: int              # budget prudente per i limiti TPM dei piani free
    shared_quota: bool = False         # True: il 429 vale per tutti i modelli della stessa chiave
    supports_tools: bool = True
    headers: tuple[tuple[str, str], ...] = ()
    free_evidence: str = ""            # pagina che documenta il piano gratuito (obbligatoria per il FreeGuard)
    needs_attestation: bool = False    # l'utente deve confermare periodicamente che l'account non ha fatturazione attiva
    model_pattern: str = ""            # regex che OGNI modello deve soddisfare per essere gratuito (es. ':free$')
    builtin: bool = True
    max_output_tokens: int = 0         # tetto ai token di risposta richiesti (0 = nessuno). Groq conta i max_tokens richiesti nel TPM
    free_signal: str = ""              # regex: testo che il provider scrive SOLO agli account gratuiti (rinnova da sola la conferma)
    # li imposta solo collegamenti.py (mai providers.json):
    paid: bool = False                 # l'utente ha permesso la spesa con questa chiave
    max_tokens_field: str = "max_tokens"
    min_output_tokens: int = 0         # i modelli che ragionano finirebbero i token prima di scrivere
    extra: tuple[tuple[str, Any], ...] = ()   # parametri fissi della richiesta


BUILTIN: dict[str, ProviderSpec] = {
    p.name: p
    for p in (
        ProviderSpec("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY",
                     ("gemini-3-flash-preview", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"), 200_000,   # provati il 2026-12-27
                     free_evidence="https://ai.google.dev/gemini-api/docs/pricing", needs_attestation=True,
                     free_signal=r"free_tier"),   # 429: «Quota exceeded for metric: …generate_content_free_tier_requests»
        ProviderSpec("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY",
                     ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"), 5_000,
                     free_evidence="https://console.groq.com/docs/rate-limits", needs_attestation=True,
                     max_output_tokens=1_000,    # free: 8K TPM per modello (6K qwen) = input + max_tokens richiesti
                     free_signal=r"upgrade to dev tier"),   # 429/413 del piano free: «Need more tokens? Upgrade to Dev Tier»
        ProviderSpec("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY",
                     ("nvidia/nemotron-3.5-super-vl:free", "nvidia/nemotron-3.5-lightning:free",
                      "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"),   # provati il 2026-12-27
                     50_000, shared_quota=True,
                     headers=(("HTTP-Referer", "https://localhost/vabs"), ("X-Title", "vabs")),
                     free_evidence="https://openrouter.ai/models?max_price=0", model_pattern=r":free$"),
        # NVIDIA NIM (build.nvidia.com): gratis per prototipi/sviluppo, ~40 richieste al minuto, niente crediti né carta
        ProviderSpec("nvidia", "https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY",
                     ("nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nemotron-3.5-super-vl-120b-a12b", "mistralai/mistral-large-4-1t-a52b"),
                     60_000, shared_quota=True,
                     free_evidence="https://build.nvidia.com/", needs_attestation=True),
    )
}

# provider gratuiti CHIUSI dal fornitore: /chiave li spiega invece di provare una chiave che non può funzionare.
RETIRED: dict[str, tuple[str, str]] = {
    "github": ("GITHUB_MODELS_TOKEN", "GitHub Models è stato chiuso da GitHub il 30/07/2026 (le chiamate rispondono 410): "
                                      "non è più usabile. Alternative gratuite: /chiave openrouter o /chiave nvidia."),
    "mistral": ("MISTRAL_API_KEY", "Mistral è stato tolto da V.A.B.S (2026-12-07): la sua API risponde 402 «You need a subscription», "
                                   "non esiste più un piano gratuito. Alternative gratuite: /chiave openrouter o /chiave nvidia."),
}

BUILTIN_ORDER: dict[str, list[str]] = {
    "smart": ["gemini", "groq", "openrouter", "nvidia"],
    "fast": ["groq", "gemini", "openrouter", "nvidia"],
    "long": ["gemini", "openrouter", "groq", "nvidia"],
}

_OVERRIDABLE = {"models", "max_input_tokens", "supports_tools"}


def providers_path(home: str | Path) -> Path:
    return Path(home) / "providers.json"


def is_local_url(url: str) -> bool:
    return (urlparse(url).hostname or "") in ("localhost", "127.0.0.1", "::1")


def load_config(home: str | Path) -> dict[str, Any]:
    p = providers_path(home)
    if not p.exists():
        return {"providers": [], "task_order": {}}
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("providers.json deve essere un oggetto JSON")
    data.setdefault("providers", [])
    data.setdefault("task_order", {})
    return data


def save_config(home: str | Path, cfg: dict[str, Any]) -> None:
    atomic_write(providers_path(home), json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", mode=0o644)


def spec_to_dict(s: ProviderSpec) -> dict[str, Any]:
    d: dict[str, Any] = {"name": s.name, "base_url": s.base_url, "key_env": s.key_env, "models": list(s.default_models),
                         "max_input_tokens": s.max_input_tokens, "shared_quota": s.shared_quota,
                         "supports_tools": s.supports_tools, "free_evidence": s.free_evidence}
    if s.model_pattern:
        d["model_pattern"] = s.model_pattern
    if s.headers:
        d["headers"] = [list(h) for h in s.headers]
    return d


def validate_new_provider(d: dict[str, Any]) -> ProviderSpec:
    """Valida un provider NUOVO (non incluso). Solleva ValueError con un messaggio chiaro."""
    name = str(d.get("name", "")).strip().lower()
    if not NAME_RE.match(name):
        raise ValueError("name: 2-24 caratteri, minuscole e cifre, deve iniziare con una lettera")
    if name == "chatgpt":   # si collega solo con l'accesso ufficiale (chatgpt.py)
        raise ValueError("'chatgpt' non si aggiunge qui: ./vabs.sh --chatgpt login")
    if name in BUILTIN:
        raise ValueError(f"'{name}' è già un provider incluso: usa un override con solo 'models'")
    url = str(d.get("base_url", "")).strip()
    u = urlparse(url)
    if not (u.scheme == "https" or (u.scheme == "http" and is_local_url(url))) or not u.hostname:
        raise ValueError("base_url: deve essere https (http solo per localhost)")
    if u.username or u.password:
        raise ValueError("base_url: niente credenziali nell'URL")
    key_env = str(d.get("key_env", "")).strip()
    if not KEY_ENV_RE.match(key_env):
        raise ValueError("key_env: nome di variabile MAIUSCOLO (es. CEREBRAS_API_KEY)")
    models = d.get("models")
    if not isinstance(models, list) or not models or not all(isinstance(m, str) and m.strip() and not re.search(r"\s", m) for m in models):
        raise ValueError("models: lista non vuota di identificatori senza spazi")
    try:
        mit = int(d.get("max_input_tokens", 0))
    except (TypeError, ValueError):
        mit = 0
    if not 1000 <= mit <= 2_000_000:
        raise ValueError("max_input_tokens: intero tra 1000 e 2000000 (stima prudente dei limiti del piano gratuito)")
    ev = str(d.get("free_evidence", "")).strip()
    if not is_local_url(url) and urlparse(ev).scheme != "https":
        raise ValueError("free_evidence: URL https della pagina che documenta il piano GRATUITO (obbligatorio)")
    pat = str(d.get("model_pattern", "") or "")
    if pat:
        try:
            re.compile(pat)
        except re.error as e:
            raise ValueError(f"model_pattern non valida: {e}") from e
    hdrs = tuple((str(k), str(v)) for k, v in (d.get("headers") or []))
    return ProviderSpec(name, url, key_env, tuple(m.strip() for m in models), mit, bool(d.get("shared_quota", True)),
                        bool(d.get("supports_tools", True)), hdrs, ev, False, pat, builtin=False)


def load_providers(home: str | Path) -> tuple[dict[str, ProviderSpec], dict[str, list[str]], list[str]]:
    """-> (provider attivi nel registro, ordine per task, errori di configurazione). Non solleva mai."""
    specs = dict(BUILTIN)
    errors: list[str] = []
    try:
        cfg = load_config(home)
    except (OSError, ValueError) as e:
        return specs, _order(specs, {}), [f"providers.json illeggibile: {e}"]
    for i, entry in enumerate(cfg.get("providers", [])):
        try:
            name = str(entry.get("name", "")).strip().lower()
            if name in BUILTIN:
                extra = set(entry) - _OVERRIDABLE - {"name"}
                if extra:
                    raise ValueError(f"per '{name}' (incluso) si possono sovrascrivere solo {sorted(_OVERRIDABLE)}; trovato {sorted(extra)}")
                base = specs[name]
                specs[name] = replace(
                    base,
                    default_models=tuple(entry["models"]) if entry.get("models") else base.default_models,
                    max_input_tokens=int(entry.get("max_input_tokens", base.max_input_tokens)),
                    supports_tools=bool(entry.get("supports_tools", base.supports_tools)),
                )
            else:
                specs[name] = validate_new_provider(entry)
        except (ValueError, TypeError, KeyError) as e:
            errors.append(f"providers.json, voce {i + 1}: {e}")
    return specs, _order(specs, cfg.get("task_order") or {}), errors


def _order(specs: dict[str, ProviderSpec], custom: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for task in TASKS:
        base = custom.get(task) if isinstance(custom.get(task), list) else BUILTIN_ORDER[task]
        seen: list[str] = []
        for n in list(base) + list(specs):
            if n in specs and n not in seen:
                seen.append(n)
        out[task] = seen
    return out
