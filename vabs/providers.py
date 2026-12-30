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

providers.json arriva con il codice e l'app non lo scrive più. Ciò che cambia dall'app (modelli, ordine, provider aggiunti) va in
providers.local.json, fuori da git: solo le differenze, unite alla lettura. Prima «Cerca modelli nuovi» modificava un file tracciato e
l'aggiornamento si fermava. In più ha "removed": [nomi di serie tolti]; un task_order nullo toglie quello di serie.
  python -m vabs.providers --mostra | --sposta [FILE]     porta le modifiche già fatte a providers.json (o a una sua copia) nel file nuovo
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .config import atomic_write

__all__ = ["ProviderSpec", "BUILTIN", "RETIRED", "BUILTIN_ORDER", "TASKS", "NAME_RE", "KEY_ENV_RE", "load_config", "save_config",
           "load_providers", "validate_new_provider", "spec_to_dict", "providers_path", "local_path", "base_config", "sposta", "is_local_url"]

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


def local_path(home: str | Path) -> Path:
    """Le scelte di chi usa V.A.B.S: accanto a .env, ignorato da git."""
    return Path(home) / "providers.local.json"


def is_local_url(url: str) -> bool:
    return (urlparse(url).hostname or "") in ("localhost", "127.0.0.1", "::1")


def _parse(text: str, name: str = "providers.json") -> dict[str, Any]:
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ValueError(f"{name}: {e}") from e
    if not isinstance(data, dict) or not isinstance(data.get("providers", []), list) or not isinstance(data.get("task_order") or {}, dict):
        raise ValueError(f"{name} deve essere un oggetto JSON")
    data.setdefault("providers", [])
    data["task_order"] = data.get("task_order") or {}
    return data


def _read(p: Path) -> dict[str, Any]:
    return _parse(p.read_text(encoding="utf-8"), p.name) if p.exists() else {"providers": [], "task_order": {}}


def _name(entry: Any) -> str:
    return str(entry.get("name", "")).strip().lower() if isinstance(entry, dict) else ""


def base_config(home: str | Path) -> dict[str, Any]:
    """Solo il file di serie, senza le scelte dell'utente."""
    return _read(providers_path(home))


def _merge(base: dict[str, Any], mine: dict[str, Any]) -> dict[str, Any]:
    own = {_name(e): e for e in mine["providers"] if _name(e)}
    gone = {str(n).strip().lower() for n in mine.get("removed") or []}
    used = {_name(e) for e in base["providers"]}
    order = {**base["task_order"], **mine["task_order"]}
    return {**base, **{k: v for k, v in mine.items() if k != "removed"},
            "providers": [own.get(_name(e), e) for e in base["providers"] if _name(e) not in gone or _name(e) in own]
            + [e for e in mine["providers"] if _name(e) not in used or not _name(e)],
            "task_order": {t: v for t, v in order.items() if v is not None}}


def _diff(base: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Ciò che cfg ha di diverso dalla serie: il resto continua ad arrivare con gli aggiornamenti."""
    entries, order = list(cfg.get("providers") or []), dict(cfg.get("task_order") or {})
    names = {_name(e) for e in entries}
    out: dict[str, Any] = {k: v for k, v in cfg.items() if k not in ("providers", "task_order", "removed") and base.get(k) != v}
    changed = [e for e in entries if e not in base["providers"]]
    gone = [_name(e) for e in base["providers"] if _name(e) and _name(e) not in names]
    tasks = {**{t: v for t, v in order.items() if base["task_order"].get(t) != v}, **{t: None for t in base["task_order"] if t not in order}}
    return {**out, **({"providers": changed} if changed else {}), **({"removed": gone} if gone else {}), **({"task_order": tasks} if tasks else {})}


def load_config(home: str | Path) -> dict[str, Any]:
    """Il file di serie con sopra le scelte dell'utente."""
    return _merge(base_config(home), _read(local_path(home)))


def _write_local(home: str | Path, diff: dict[str, Any]) -> None:
    if diff:
        atomic_write(local_path(home), json.dumps(diff, indent=2, ensure_ascii=False) + "\n", mode=0o600)
    else:
        local_path(home).unlink(missing_ok=True)


def save_config(home: str | Path, cfg: dict[str, Any]) -> None:
    _write_local(home, _diff(base_config(home), cfg))


def sposta(home: str | Path, source: str | Path | None = None, dry: bool = False) -> list[str]:
    """Le modifiche già fatte a providers.json (o a una copia messa da parte) passano nel file dell'utente; quello di serie torna com'è in git."""
    def git(*a: str) -> str:
        r = subprocess.run(["git", *a], cwd=str(home), capture_output=True, text=True, encoding="utf-8", timeout=30)
        if r.returncode:
            raise ValueError(f"git {a[0]}: {r.stderr.strip()[:200]}")
        return r.stdout
    base = _parse(git("show", "HEAD:./providers.json"))
    cfg = _merge(_read(Path(source) if source else providers_path(home)), _read(local_path(home)))
    diff = _diff(base, cfg)
    out = [f"  {_name(e)}: {', '.join(map(str, e.get('models') or []))}" for e in diff.get("providers", [])]
    out += [f"  {t}: {' > '.join(v) if v else '-'}" for t, v in diff.get("task_order", {}).items()] + [f"  - {n}" for n in diff.get("removed", [])]
    if not dry:
        _write_local(home, diff)   # prima si salva, poi si rimette quello di serie: se ci si ferma a metà non si perde niente
        git("checkout", "--", "providers.json")
    return out or ["  ="]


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
        return specs, _order(specs, {}), [f"configurazione dei modelli illeggibile: {e}"]
    for i, entry in enumerate(cfg.get("providers", [])):
        try:
            if not isinstance(entry, dict):
                raise ValueError("deve essere un oggetto JSON")
            name = _name(entry)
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


if __name__ == "__main__":   # lo chiamano update.sh e install.ps1 -Update prima di scaricare
    if sys.argv[1:2] not in (["--mostra"], ["--sposta"]) or len(sys.argv) > 3:
        sys.exit("uso: python -m vabs.providers --mostra | --sposta [FILE]")
    try:
        for riga in sposta(Path(__file__).resolve().parent.parent, sys.argv[2] if len(sys.argv) == 3 else None, dry=sys.argv[1] == "--mostra"):
            print(riga.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8"))
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        sys.exit(f"X {err}")
