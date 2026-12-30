"""
vabs/selfimprove.py — Auto-miglioramento SICURO: tutto ciò che cambia è DATO (providers.json), mai codice, e ogni modifica
richiede la tua conferma. Nessuna di queste funzioni consuma token (tranne i ping di verifica, 1 richiesta minima ciascuno).

  tune      legge logs/router_events.jsonl e propone un ordine migliore dei provider (tasso di successo, poi latenza)
  maintain  confronta i modelli configurati con il catalogo reale del provider, fa un ping, propone sostituti gratuiti
  discover PROVA i modelli del catalogo non ancora usati: gratuito? veloce? usa gli strumenti? → propone i buoni
            (un 429 «limit: 0» = non gratuito; un 429 di quota finita NON è un modello rotto: prima /maintain lo sostituiva)
  rows      trasforma i pivot registrati (agent_pivots.jsonl / PIVOT del router) in righe per la tabella del README (sez. 7)
Ogni modifica applicata passa dal FreeGuard (un candidato non gratuito viene scartato prima di essere salvato).
"""
from __future__ import annotations

import asyncio
import difflib
import json
import re
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from .providers import BUILTIN, TASKS, load_config, save_config

__all__ = ["read_events", "propose_order", "local_providers", "refresh_from_catalog", "discover", "discover_due", "DISCOVER_FILE", "apply_order", "ModelCheck", "check_models", "candidates", "apply_models", "strategy_rows"]

_NOT_PROVIDER_FAULT = ("contesto", "tool non supportati", "errore BadRequestError")   # un 400 è una richiesta sbagliata di V.A.B.S
_UNUSABLE = re.compile(r"embed|whisper|tts|guard|moderat|rerank|audio|transcri|image|imagen|veo|dall|vision-only|live|robotics|orpheus|speech|playai|safety|nemoguard|clip|detector|retriever|gliner|pii|calibration|translate|decider", re.I)


# ---------------------------------------------------------------------- riordino provider
def read_events(path: str | Path, days: float = 14.0) -> list[dict[str, Any]]:
    p = Path(path)
    out: list[dict[str, Any]] = []
    cutoff = time.time() - days * 86400
    for f in (p.with_suffix(".jsonl.1"), p):
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for ln in lines:
            try:
                rec = json.loads(ln)
                ts = time.mktime(time.strptime(rec["ts"], "%Y-%m-%dT%H:%M:%S"))
            except (ValueError, KeyError, OverflowError):
                continue
            if ts >= cutoff:
                out.append(rec)
    return out


def provider_stats(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    st: dict[str, dict[str, Any]] = defaultdict(lambda: {"ok": 0, "fail": 0, "ms": []})
    for e in events:
        prov = str(e.get("slot", "")).split("/")[0]
        if not prov:
            continue
        if e.get("event") == "ok":
            st[prov]["ok"] += 1
            if isinstance(e.get("ms"), int):
                st[prov]["ms"].append(e["ms"])
        elif e.get("event") in ("failure", "PIVOT", "PAID") and not str(e.get("reason", "")).startswith(_NOT_PROVIDER_FAULT):
            st[prov]["fail"] += 1
    return st


def local_providers(router: Any) -> set[str]:
    """Provider sul PC (Ollama): ripiego lento e debole, mai davanti ai remoti nel riordino."""
    from .providers import is_local_url
    return {s.provider.name for s in getattr(router, "slots", []) if is_local_url(s.provider.base_url) or _owner_decides(s.provider)}


def _owner_decides(spec: Any) -> bool:
    """posto, modello e prove di un collegamento a pagamento (o aggiunto dalla pagina) li decide l'utente."""
    from . import collegamenti
    from .providers import BUILTIN
    return bool(getattr(spec, "paid", False)) or (spec.name in collegamenti.CATALOG and spec.name not in BUILTIN)


def propose_order(events: list[dict[str, Any]], current: dict[str, list[str]], min_samples: int = 8,
                  local: set[str] | frozenset[str] = frozenset({"ollama"})) -> tuple[dict[str, list[str]], list[str]]:
    """Riordina SOLO i provider remoti con dati sufficienti, mantenendo le posizioni occupate dagli altri (locali compresi:
    /tune metteva ollama 3B primo perché sbagliava meno). Il task 'fast' resta com'è."""
    st = provider_stats(events)
    measured = {p: s for p, s in st.items() if s["ok"] + s["fail"] >= min_samples and p not in local}
    notes = [f"{p}: {s['ok']} ok, {s['fail']} errori, latenza mediana {int(statistics.median(s['ms'])) if s['ms'] else '?'} ms"
             for p, s in sorted(st.items())]

    def score(p: str) -> tuple[float, float]:
        s = measured[p]
        return (-(s["ok"] / (s["ok"] + s["fail"])), statistics.median(s["ms"]) if s["ms"] else 1e9)

    new = {k: list(v) for k, v in current.items()}
    for task in ("smart", "long"):
        order = new.get(task, [])
        idx = [i for i, p in enumerate(order) if p in measured]
        for i, p in zip(idx, sorted((order[i] for i in idx), key=score)):
            order[i] = p
    return new, notes


def apply_order(home: str | Path, order: dict[str, list[str]]) -> None:
    cfg = load_config(home)
    cfg["task_order"] = {t: order[t] for t in TASKS if t in order}
    save_config(home, cfg)


# ---------------------------------------------------------------------- manutenzione modelli
@dataclass
class ModelCheck:
    provider: str
    model: str
    in_catalog: bool | None      # None = catalogo non disponibile
    ping_ok: bool | None
    detail: str = ""

    @property
    def limited(self) -> bool:
        """Ping fallito solo per la quota (429): il modello funziona, oggi ha finito le richieste gratuite."""
        return self.ping_ok is False and self.detail.startswith("429")

    @property
    def broken(self) -> bool:
        if self.ping_ok is None:
            return self.in_catalog is False
        return not self.ping_ok and not self.limited and not self.skipped   # se risponde funziona, anche quando l'elenco non lo nomina

    @property
    def skipped(self) -> bool:
        """Non provato di proposito (condizioni non confermate, messo da parte): non è rotto e non si sostituisce."""
        return self.ping_ok is False and self.detail.startswith("saltato")

    @property
    def gone(self) -> bool:
        """ritirato davvero. Chi non risponde per un guasto o per la rete resta dov'è, anche se l'elenco non lo nomina (ce ne sono
        che funzionano lo stesso, e tolti non tornavano più): domani può funzionare."""
        return self.broken and (self.ping_ok is None or self.detail.startswith(("modello non disponibile", "402")))


def _listed(ids: list[str]) -> bool:
    """un elenco vero. Senza condizioni confermate arriva la frase «saltato: …», che veniva presa per il nome di un modello."""
    return bool(ids) and not str(ids[0]).startswith(("errore", "saltato"))


async def check_models(router: Any, ping: bool = True) -> tuple[list[ModelCheck], dict[str, list[str]]]:
    """-> (esiti per modello, catalogo per provider). Con ping=True 1 richiesta minima per ogni modello configurato."""
    catalogs: dict[str, list[str]] = {}
    for key_tag, ids in (await router.list_models()).items():
        prov = key_tag.split("#")[0]
        if _listed(ids):
            catalogs.setdefault(prov, [])
            catalogs[prov] += [i.removeprefix("models/") for i in ids]
    pings: dict[str, tuple[bool, str]] = {}
    if ping:
        for label, ok, info in await router.ping(every_model=True):
            pings[label] = (ok, info)
    out = []
    for spec, models in router.active_providers():
        cat = catalogs.get(spec.name)
        for m in models:
            p = pings.get(f"{spec.name}/{m}")
            out.append(ModelCheck(spec.name, m, (m in cat) if cat else None, p[0] if p else None, p[1] if p else ""))
    return out, catalogs


def candidates(provider: str, dead: str, catalog: list[str], current: list[str], pattern: str = "", n: int = 5) -> list[str]:
    pool = [m for m in dict.fromkeys(catalog) if m not in current and not _UNUSABLE.search(m) and (not pattern or re.search(pattern, m))]
    return sorted(pool, key=lambda m: -difflib.SequenceMatcher(None, dead.lower(), m.lower()).ratio())[:n]


async def apply_models(router: Any, free: Any, provider: str, models: list[str]) -> list[str]:
    """Salva i modelli di un provider, ricarica e ri-verifica: se il FreeGuard protesta, ripristina tutto.
    Se esiste <PROVIDER>_MODELS (in .env o nell'ambiente) ha la precedenza su providers.json: viene aggiornata anch'essa."""
    import os
    from .config import atomic_write, remove_env_var, set_env_var
    cfg = load_config(router.home)
    before = json.loads(json.dumps(cfg))
    entries = [e for e in cfg["providers"] if e.get("name") != provider]
    prev = next((e for e in cfg["providers"] if e.get("name") == provider), None)
    if prev is None and provider in BUILTIN:
        prev = {"name": provider}
    if prev is None:
        raise ValueError(f"provider sconosciuto: {provider}")
    prev["models"] = models = list(dict.fromkeys(models))   # mai due volte lo stesso
    cfg["providers"] = entries + [prev]

    var = f"{provider.upper()}_MODELS"
    env_before = router.env_path.read_text(encoding="utf-8") if router.env_path.exists() else None
    os_before = os.environ.get(var)
    save_config(router.home, cfg)
    if os_before:
        set_env_var(router.env_path, var, ",".join(models))
        os.environ[var] = ",".join(models)
    router.reload()
    bad = free.problems(provider) if free else []
    if bad:
        save_config(router.home, before)
        if os_before:
            os.environ[var] = os_before
            if env_before is None:
                remove_env_var(router.env_path, var)
            else:
                atomic_write(router.env_path, env_before)
        router.reload()
        return ["annullato: il FreeGuard ha respinto la modifica:\n" + free.format(bad)]
    return [f"{provider}: modelli = {', '.join(models)}"]


# ---------------------------------------------------------------------- storico strategie
def strategy_rows(pivot_log: str | Path, router_log: str | Path | None = None) -> list[str]:
    rows: list[str] = []
    try:
        for ln in Path(pivot_log).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            lines = [x.lstrip("- ").strip() for x in str(r.get("attempts", "")).splitlines() if x.strip()]
            first = lines[0].split(" → ")[0][:90] if lines else "?"
            last_err = lines[-1].split(" → ")[-1][:100] if lines else "?"
            rows.append(f"| {str(r.get('ts', ''))[:10]} | {first.replace('|', '/')} | 4 fallimenti: {last_err.replace('|', '/')} | (da compilare) |")
    except OSError:
        pass
    if router_log:
        for e in read_events(router_log, days=365):
            if e.get("event") == "PIVOT":
                rows.append(f"| {str(e.get('ts', ''))[:10]} | slot {e.get('slot', '?')} | {str(e.get('last', e.get('reason', '')))[:100].replace('|', '/')} | fallback su altri slot |")
    return rows


def _models_of(router: Any, provider: str) -> list[str]:
    return next((list(ms) for spec, ms in router.active_providers() if spec.name == provider), [])


def local_hint(router: Any) -> list[str]:
    """modelli LOCALI (Ollama) di QUESTO pc: installati (in squadra? nel budget? strumenti? ragionano?) e da installare.
    Solo informazione: non scarica nulla (il download chiede sempre Sì/No; si fa dicendo a V.A.B.S «scarica X e provalo»)."""
    try:
        from . import local_models
        in_use = list(_models_of(router, "ollama"))
        pl = local_models.plan(in_use, hw_fn=local_models.hardware)   # hardware cercato adesso (non fissato alla definizione)
        hw = pl["hw"]
        out = [f"Locale (Ollama): RAM {hw['ram_total']} GB, {'GPU ' + str(hw['vram']) + ' GB' if hw.get('vram') else 'senza GPU NVIDIA'} → budget {pl['budget']} GB"
               + ("" if pl["server"] else " · Ollama spento (elenco letto dall'archivio)")]
        for m in pl["installed"]:
            flags = ["in squadra" if m["in_team"] else "NON in squadra"]
            if m["fits"] is False:
                flags.append("oltre il budget: troppo pesante per questo PC")
            if m["tools"] is False:
                flags.append("senza strumenti")
            if m["thinking"]:
                flags.append("ragiona: lento, con pochi token resta muto")
            out.append(f"  installato: {m['model']}" + (f" ({m['gb']} GB)" if m["gb"] else "") + " · " + ", ".join(flags))
        for m in in_use:
            if m not in {i["model"] for i in pl["installed"]}:
                out.append(f"  in squadra ma NON installato: {m} (la squadra lo prova e fallisce: va scaricato o tolto)")
        if pl["to_install"]:
            out.append("  da installare (nel budget, con strumenti, senza ragionamento): "
                       + " · ".join(f"{c['model']} ~{c['ram_gb']} GB" for c in pl["to_install"]))
            out.append(f"  per provarne uno: «scarica {pl['to_install'][0]['model']} e provalo» (Sì/No; la prova misura velocità, RAM, strumenti e ragionamento, "
                       "e V.A.B.S lo aggiunge da sé solo se la prova è ok)")
        else:
            out.append("  nessun modello migliore da installare per questo PC")
        return out
    except Exception:  # noqa: BLE001 - informazione accessoria: non deve mai rompere il controllo dei modelli
        return []


async def maintain(router: Any, free: Any, apply: bool = False, data: Path | None = None) -> list[str]:
    """Controlla ogni modello configurato (catalogo + ping). Con apply=True sostituisce quelli rotti con il primo candidato
    gratuito che risponde; ogni modifica è verificata dal FreeGuard e ripristinata se non va."""
    checks, catalogs = await check_models(router, ping=True)
    lines: list[str] = []
    for c in checks:
        extra = "" if c.in_catalog is not False else " (non più nel catalogo)"
        if c.limited:
            extra += " (quota gratuita finita per ora: funziona, non va sostituito)"
        elif c.skipped:
            extra += f" ({c.detail})"
        elif c.ping_ok is False:
            extra += f" (ping fallito: {c.detail[:80]})"
        lines.append(f"{'✗' if c.broken else '⏳' if c.limited else '⊘' if c.skipped else '✓'} {c.provider}/{c.model}{extra}")
    broken = [c for c in checks if c.broken]
    lines += await discover(router, free, data, apply=apply)
    if apply and data is not None:   # anche l'elenco da cui l'utente sceglie il modello dei suoi collegamenti (modello, spesa e piano restano suoi)
        from . import chatgpt, collegamenti
        lines += collegamenti.refresh_models(catalogs, data)
        lines += await asyncio.to_thread(chatgpt.refresh_models, data)
    if not broken:
        return lines + ["Tutti i modelli configurati funzionano."] + local_hint(router)
    tried = _cache(data).get("models", {})
    for c in broken:
        spec = router.providers[c.provider]
        cur = _models_of(router, c.provider)
        if apply and not c.gone:
            lines.append(f"  {c.provider}/{c.model} non risponde adesso: lo lascio, può essere un guasto del momento")
            continue
        good = [m for m in catalogs.get(c.provider, []) if tried.get(f"{c.provider}/{m}", {}).get("state") not in (*_REJECTED, _UNSURE)]   # chi è appena stato scartato non è un sostituto; né chi non si sa se risponde
        cands = candidates(c.provider, c.model, good, cur, spec.model_pattern)
        lines.append(f"  sostituti per {c.model}: {', '.join(cands) or 'nessuno (catalogo non disponibile)'}")
        if _owner_decides(spec):
            lines.append("  scegli tu il modello da Impostazioni → Collegamenti")
            continue
        if not apply:
            continue
        for cand in cands[:3]:
            cur = _models_of(router, c.provider)
            new = [cand if m == c.model else m for m in cur] if c.model in cur else cur + [cand]
            lines += ["  " + x for x in await apply_models(router, free, c.provider, new)]
            res = await router.ping(every_model=True, provider=c.provider)
            if any(lab.endswith("/" + cand) and ok for lab, ok, _ in res):
                lines.append(f"  ✓ {c.model} → {cand}")
                break
            await apply_models(router, free, c.provider, cur)   # il candidato non risponde: ripristina
            lines.append(f"  ✗ {cand} non risponde, ripristinato")
        else:   # nessun sostituto (o i nuovi sono già stati aggiunti qui sopra): il ritirato esce, se ne restano altri
            rest = [m for m in _models_of(router, c.provider) if m != c.model]
            if rest:
                lines += ["  " + x for x in await apply_models(router, free, c.provider, rest)]
                lines.append(f"  ✓ {c.model} tolto: il fornitore non lo offre più")
    if not apply:
        lines.append("Per applicare: Impostazioni → Modelli → «Cerca modelli nuovi», /maintain oppure --maintain --apply")
    return lines + local_hint(router)


# ---------------------------------------------------------------------- modelli spariti dal catalogo
_PREFER = ("ultra", "super", "31b", "120b", "70b", "coder", "large", "flash", "medium", "small")
_TINY = re.compile(r"\b(?:0\.\d+|1(?:\.\d)?|2|3)b\b|nano|tiny|mini-?1|lightning", re.I)


def _rank(m: str) -> tuple[int, int]:
    low = m.lower()
    return (1 if _TINY.search(low) else 0, next((i for i, k in enumerate(_PREFER) if k in low), len(_PREFER)))


async def refresh_from_catalog(router: Any, free: Any, provider: str, n: int = 3) -> list[str]:
    """Se i modelli configurati di un provider non sono più nel suo catalogo (OpenRouter cambia spesso i «:free»),
    sceglie dal catalogo dal vivo quelli ammessi (model_pattern) e li salva. [] = niente da cambiare o catalogo assente."""
    cur = _models_of(router, provider)
    spec = router.providers.get(provider)
    if spec is None or getattr(spec, "paid", False):
        return []
    catalog: list[str] = []
    for key_tag, ids in (await router.list_models()).items():
        if key_tag.split("#")[0] == provider and _listed(ids):
            catalog += [i.removeprefix("models/") for i in ids]
    if not catalog:
        return []
    alive = [m for m in cur if m in catalog]
    if len(alive) == len(cur) and cur:
        return []
    pool = [m for m in dict.fromkeys(catalog) if m not in alive and not _UNUSABLE.search(m)
            and (not spec.model_pattern or re.search(spec.model_pattern, m))]
    picks = alive + sorted(pool, key=_rank)[: max(0, n - len(alive))]
    if not picks:
        return []
    gone = [m for m in cur if m not in catalog]
    return [f"{provider}: modelli non più offerti ({', '.join(gone) or '—'}) → scelti dal catalogo di oggi: {', '.join(picks)}"] \
        + await apply_models(router, free, provider, picks)


# ---------------------------------------------------------------------- scoperta di modelli gratuiti nuovi
DISCOVER_FILE = "models_discovered.json"
DISCOVER_EVERY = 86400.0       # in automatico al massimo una volta al giorno
TEAM_MAX = 8                   # modelli per fornitore, al massimo, quando si aggiungono da soli
DISCOVER_MAX = 8               # modelli provati per provider a ogni giro (1-2 richieste minime ciascuno, 3 per chi ragiona molto)
DISCOVER_SLOW_MS = 20_000      # oltre: troppo lento per una chat
_SKIP_DAYS = 7                 # «non gratuito» / «non disponibile»: non si riprova prima di una settimana
PROBE_TOKENS = 2000            # con 200 chi ragiona li finiva prima di rispondere e veniva scartato come «scarso»
PROBE_MORE = 4000              # secondo e ultimo tentativo per chi li finisce tutti ragionando; con di più supererebbe comunque DISCOVER_SLOW_MS
_UNSURE = "non_so"             # neanche così ha risposto: né buono né scartato. Si riprova fra _SKIP_DAYS, per non spendere ogni giorno la quota gratuita
_EMPTY = "risposta vuota"
_CUT = "ragiona a lungo: i token finiscono prima della risposta"
_REJECTED = ("non_gratuito", "non_disponibile", "lento", "scarso", "senza_strumenti")
_TOOL = [{"type": "function", "function": {"name": "ora_attuale", "description": "Restituisce l'ora attuale",
                                            "parameters": {"type": "object", "properties": {}}}}]


def _cache(data: Path | None) -> dict[str, Any]:
    if data is None:
        return {}
    try:
        return json.loads((Path(data) / DISCOVER_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def discover_due(data: Path | None, every: float = DISCOVER_EVERY) -> bool:
    return time.time() - float(_cache(data).get("ts", 0)) >= every


def _verdict(exc: Exception) -> tuple[str, str]:
    """Esito di un candidato che ha dato errore: (stato, motivo)."""
    msg, code = str(exc), getattr(exc, "status_code", 0)
    low = msg.lower()
    if code == 429:   # NB: il 429 di Gemini dice «check your plan and billing details» anche col piano gratuito
        if re.search(r"limit:\s*0\b", msg):
            return "non_gratuito", "quota gratuita 0 (solo a pagamento)"
        return "quota", "gratuito ma quota finita per ora"
    if code == 402 or "requires usage credits" in low or "payment required" in low:
        return "non_gratuito", "a pagamento"
    if code in (400, 404) and ("model" in low or "not found" in low or "no longer available" in low):
        return "non_disponibile", f"errore {code}"
    return "errore", f"{type(exc).__name__} {code or ''}".strip()


def _answer(r: Any, room: int) -> tuple[str, bool]:
    """(testo, tagliata mentre ragionava). chi finisce i token prima di rispondere non ha sbagliato; «vuota e basta» è un'altra cosa."""
    if not r.choices:
        return "", False
    msg, end = r.choices[0].message, getattr(r.choices[0], "finish_reason", None)
    text = msg.content or ""
    think = any(isinstance(x, str) and x.strip() for x in (getattr(msg, "reasoning_content", None), getattr(msg, "reasoning", None))) or "<think" in text
    used = getattr(getattr(r, "usage", None), "completion_tokens", 0)
    full = end == "length" or (isinstance(used, int) and used >= room) or (think and not end)   # non tutti i fornitori dicono «length»
    return text, full and "42" not in text and (think or not text.strip())


def _least(provider: str, model: str) -> dict[str, Any]:
    """come chiedere a un modello di ragionare il meno possibile ({} = con lui non si sa). Le famiglie sono quelle di llm_router."""
    from .llm_router import SHORT_ANSWER, _less_reasoning, _more_reasoning
    who = SimpleNamespace(provider=SimpleNamespace(name=provider), model=model, no_think=False)
    return _less_reasoning(who, 0) or _more_reasoning(who, "low", SHORT_ANSWER)   # type: ignore[arg-type]


async def _probe(slot: Any, model: str, timeout: float) -> tuple[str, str, int]:
    opt = getattr(slot.client, "with_options", None)
    cli = opt(max_retries=0, timeout=timeout) if callable(opt) else slot.client
    room, less, again = PROBE_TOKENS, {}, False
    while True:
        t0 = time.monotonic()
        try:
            r = await cli.chat.completions.create(model=model, max_tokens=room, **less,
                                                  messages=[{"role": "user", "content": "Quanto fa 6 per 7? Solo il numero."}])
        except Exception as exc:  # noqa: BLE001 — ogni errore è un esito; al secondo tentativo no: il modello c'è e ragionava
            st, why = (_UNSURE, _CUT) if again else _verdict(exc)
            return st, why, int((time.monotonic() - t0) * 1000)
        ms = int((time.monotonic() - t0) * 1000)
        try:
            text, cut = _answer(r, room)
        except (AttributeError, IndexError, TypeError):   # risposta inattesa (stream, formato diverso): non è un esito «ok»
            return "errore", "risposta in formato inatteso", ms
        if not cut:
            break
        if not again:   # una volta sola, con meno ragionamento dove si sa come chiederlo e più spazio dove i token richiesti non contano nella quota
            less, room = _least(slot.provider.name, model), PROBE_TOKENS if getattr(slot.provider, "max_output_tokens", 0) else PROBE_MORE
        if again or (not less and room == PROBE_TOKENS):
            return _UNSURE, _CUT, ms
        again = True
    if ms > DISCOVER_SLOW_MS:
        return "lento", f"{ms / 1000:.0f} s", ms
    if not text.strip():   # non è una risposta sbagliata: è un guasto del momento («errore» si riprova al prossimo giro)
        return (_UNSURE, _CUT, ms) if again else ("errore", _EMPTY, ms)
    if "42" not in text:
        return "scarso", f"risposta sbagliata ({text.strip()[:20]!r})", ms
    if slot.provider.supports_tools:
        try:
            await cli.chat.completions.create(model=model, max_tokens=PROBE_TOKENS, tools=_TOOL, **less,
                                              messages=[{"role": "user", "content": "Che ore sono? Usa lo strumento."}])
        except Exception as exc:  # noqa: BLE001
            st, why = _verdict(exc)
            if st == "errore" and "tool" in str(exc).lower():
                return "senza_strumenti", "non usa gli strumenti", ms
    return "ok", f"{ms / 1000:.1f} s", ms


async def discover(router: Any, free: Any, data: Path | None = None, apply: bool = False,
                   per_provider: int = DISCOVER_MAX, timeout: float = 30.0) -> list[str]:
    """Prova i modelli del catalogo NON ancora usati dei provider gratuiti attivi (non i locali). Esiti salvati in
    <data>/models_discovered.json. apply=True aggiunge in coda i modelli «ok» (gratuiti, giusti, veloci, con strumenti)
    passando dal FreeGuard; non toglie mai niente."""
    from .providers import is_local_url
    cache = _cache(data)
    known: dict[str, Any] = cache.get("models", {})
    catalogs: dict[str, list[str]] = {}
    for key_tag, ids in (await router.list_models()).items():
        if _listed(ids):
            catalogs.setdefault(key_tag.split("#")[0], []).extend(i.removeprefix("models/") for i in ids)
    now = time.time()
    lines: list[str] = []
    found: dict[str, list[str]] = {}
    sem = asyncio.Semaphore(3)
    for spec, cur in router.active_providers():
        if is_local_url(spec.base_url) or spec.name not in catalogs or _owner_decides(spec):   # mai prove che costano
            continue
        slot = next(s for s in router.slots if s.provider.name == spec.name)

        def fresh(m: str) -> bool:
            k = known.get(f"{spec.name}/{m}")
            return not (k and k.get("state") in ("non_gratuito", "non_disponibile", "lento", "scarso", _UNSURE)
                        and not str(k.get("why")).startswith("ragiona troppo")   # scartati dalla prova vecchia, si riprovano subito
                        and now - float(k.get("t", 0)) < _SKIP_DAYS * 86400)
        pool = [m for m in dict.fromkeys(catalogs[spec.name]) if m not in cur and not _UNUSABLE.search(m)
                and (not spec.model_pattern or re.search(spec.model_pattern, m)) and fresh(m)]
        pool.sort(key=lambda m: -max((difflib.SequenceMatcher(None, m.lower(), c.lower()).ratio() for c in cur), default=0))
        pool = pool[:per_provider]

        async def one(m: str) -> tuple[str, tuple[str, str, int]]:
            async with sem:
                return m, await _probe(slot, m, timeout)
        for m, (st, why, ms) in await asyncio.gather(*(one(m) for m in pool)):
            if why == _EMPTY and known.get(f"{spec.name}/{m}", {}).get("why") == _EMPTY:
                st = "scarso"   # muto due giri di fila: non è un guasto del momento, si riprova fra una settimana e non ogni giorno
            known[f"{spec.name}/{m}"] = {"state": st, "why": why, "ms": ms, "t": now}
            if st == "ok":
                found.setdefault(spec.name, []).append(m)
        ok = found.get(spec.name, [])
        unsure = [m for m in pool if known[f"{spec.name}/{m}"]["state"] == _UNSURE]
        others = [f"{m} ({known[f'{spec.name}/{m}']['why']})" for m in pool if m not in ok and m not in unsure]
        if pool:
            lines.append(f"  nuovi per {spec.name}: " + (", ".join(f"✓ {m}" for m in ok) or "nessuno buono")
                         + (" · scartati: " + "; ".join(others) if others else ""))
        if unsure:
            lines.append(f"  {spec.name}: non lo so, li lascio dove sono (ragionano a lungo, la prova finisce prima della risposta): {', '.join(unsure)}")
    if data is not None:
        from .config import atomic_write
        try:
            atomic_write(Path(data) / DISCOVER_FILE, json.dumps({"ts": now, "found": found, "models": known}, ensure_ascii=False))
        except OSError:
            pass
    if not found:
        return lines + ["Nessun modello gratuito nuovo da aggiungere."] if lines else []
    if not apply:
        return lines + ["Per aggiungerli (in coda, non tolgono niente): Impostazioni → Modelli → «Cerca modelli nuovi», oppure /maintain"]
    for prov, new_models in found.items():
        cur = _models_of(router, prov)
        room = max(0, TEAM_MAX - len(cur))   # ogni modello in più è una prova in più a ogni ricerca: oltre un certo numero non serve
        if new_models[:room]:
            lines += ["  " + x for x in await apply_models(router, free, prov, cur + new_models[:room])]
        if new_models[room:]:
            lines.append(f"  {prov}: buoni ma non aggiunti, ce ne sono già {TEAM_MAX}: {', '.join(new_models[room:])}")
    return lines
