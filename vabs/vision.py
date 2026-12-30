"""
vabs/vision.py — i modelli GRATUITI guardano le immagini (strumento view_image).

Prima solo il cervello Claude (Read) vedeva le immagini; read_file rifiuta i binari. Ora l'agente chiama view_image:
l'immagine (PNG, JPEG, GIF, WebP, max 8 MB, dentro la cartella o dove /allow-outside permette, .agentignore vale) va a
UN modello gratuito con visione, insieme alla domanda; torna solo il testo della risposta, ripulito dal sanitizer.

Modelli provati in quest'ordine: VABS_VISION_MODELS (es. "groq/qwen/qwen3.8-27b,ollama/llava"),
poi, per ogni provider nell'ordine del router, i modelli configurati che hanno la visione nel nome e quelli di serie in
DEFAULT_VISION. OpenRouter solo se scritto in VABS_VISION_MODELS. Stesse regole dei gratuiti: FreeGuard, condizioni
(Gemini/NVIDIA solo se accettate), tetti, modello «:free» su OpenRouter. Senza internet restano i modelli locali di Ollama con visione (llava, qwen2.5vl, gemma3…).
L'immagine NON passa dal sanitizer (non si può oscurare un'immagine): per questo vale il .agentignore e la si manda
solo quando l'utente lo chiede.
"""
from __future__ import annotations

import base64
import os
import re
from pathlib import Path
from typing import Any

from . import collegamenti
from .kinds import LOCAL_ONLY

MAX_BYTES = 8 * 2**20
MAGIC = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF87a", "image/gif"),
         (b"GIF89a", "image/gif"))
VISION_RE = re.compile(r"vision|[-_.:/]vl\b|-vl-|vl[-:]|llava|bakllava|llama-4|llama4|gemma-?[34]|pixtral|qwen2\.5-?vl|qwen3-vl|"
                       r"minicpm-v|moondream|gemini|granite3?\.?\d*-vision|kimi-vl|mistral-small-3", re.I)
DEFAULT_VISION = {   # verificati il 2026-12-27: leggono giusto il testo di una foto
    "groq": ["qwen/qwen3.8-27b"],
    "gemini": ["gemini-3.5-flash-lite"]}
NO_IMAGES = ("openrouter",)   # scelta dell'utente: resta per il testo. I suoi modelli per immagini hanno fallito 3 volte su 3 (errore 503 o oltre 55 s)


class VisionError(Exception):
    pass


def mime_of(data: bytes) -> str:
    for magic, mime in MAGIC:
        if data.startswith(magic):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return ""


def data_url(p: Path) -> str:
    size = p.stat().st_size
    if size > MAX_BYTES:
        raise VisionError(f"immagine troppo grande ({size // 2**20} MB, massimo {MAX_BYTES // 2**20} MB)")
    raw = p.read_bytes()
    mime = mime_of(raw)
    if not mime:
        raise VisionError("non è un'immagine PNG, JPEG, GIF o WebP")
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def candidates(router: Any) -> list[tuple[str, Any, str, bool]]:
    """(provider, client, modello, locale) in ordine di prova, senza doppioni."""
    by_prov: dict[str, list[Any]] = getattr(router, "_by_provider", {})
    out: list[tuple[str, Any, str, bool]] = []
    seen: set[tuple[str, str]] = set()

    def add(prov: str, model: str) -> None:
        slots = by_prov.get(prov) or []
        if not slots or (prov, model) in seen:
            return
        spec = slots[0].provider
        pat = getattr(spec, "model_pattern", "")
        if pat and not re.search(pat, model):    # es. OpenRouter: solo modelli «:free»
            return
        seen.add((prov, model))
        out.append((prov, slots[0].client, model, bool(slots[0].local)))

    for item in [x.strip() for x in os.getenv("VABS_VISION_MODELS", "").split(",") if x.strip()]:
        prov, _, model = item.partition("/")
        if model:
            add(prov, model)
    order = list(router._order("smart")) if hasattr(router, "_order") else list(by_prov)
    order += [p for p in by_prov if p not in order]   # anche i provider fuori dall'ordine (es. ollama locale)
    order.sort(key=lambda p: bool(by_prov.get(p)) and getattr(by_prov[p][0].provider, "paid", False))   # quelli a pagamento per ultimi
    for prov in order:
        if prov in NO_IMAGES:   # solo se l'utente lo scrive in VABS_VISION_MODELS (sopra)
            continue
        for s in by_prov.get(prov) or []:
            if VISION_RE.search(s.model):
                add(prov, s.model)
        for m in DEFAULT_VISION.get(prov, []):
            add(prov, m)
    return out


async def describe(router: Any, p: Path, question: str = "", offline: bool | None = None) -> tuple[bool, str, str]:
    """(ok, testo, modello usato). Prova i candidati finché uno risponde."""
    if router is None:
        return False, "router non disponibile", ""
    if getattr(router, "guard", None) is not None:
        router.guard.assert_ok()             # SOLO GRATUITO
    url = data_url(p)
    san = getattr(router, "san", None)
    q = (question or "").strip() or "Descrivi questa immagine con precisione: testo visibile, elementi, errori mostrati."
    if san is not None:
        q = san.redact(q)
    if offline is None:
        try:
            import asyncio
            from . import netcheck
            offline = not await asyncio.to_thread(netcheck.online)
        except Exception:  # noqa: BLE001 - nel dubbio si prova anche in rete
            offline = False
    errors: list[str] = []
    by_prov = getattr(router, "_by_provider", {})
    for prov, client, model, local in candidates(router):
        if (offline or LOCAL_ONLY.get()) and not local:   # in incognito, se l'utente vuole solo il PC, nemmeno le immagini escono
            continue
        if hasattr(router, "_terms_ok") and not router._terms_ok(prov):
            continue
        if getattr(router, "guard", None) is not None and not router.guard.allows(prov, model):
            continue
        slot = (by_prov.get(prov) or [None])[0]
        if getattr(getattr(slot, "provider", None), "paid", False) and not collegamenti.claim(prov):   # conta nel tetto di richieste al giorno
            continue
        try:
            r = await client.chat.completions.create(
                model=model, max_tokens=2000, temperature=0.1,   # 900 non bastavano per una pagina di testo
                messages=[{"role": "user", "content": [{"type": "text", "text": q},
                                                        {"type": "image_url", "image_url": {"url": url}}]}])
            text = (r.choices[0].message.content or "").strip() if r.choices else ""
        except Exception as e:  # noqa: BLE001 - modello senza visione, quota, rete: si passa al prossimo
            errors.append(f"{prov}/{model}: {type(e).__name__}")
            continue
        if text:
            if san is not None:
                text = san.redact(san.restore(text))
            if getattr(r.choices[0], "finish_reason", "") == "length":
                text += "\n…[RISPOSTA TRONCATA: c'era altro da leggere; chiedi una parte per volta]"
            return True, text, f"{prov}/{model}"
        errors.append(f"{prov}/{model}: risposta vuota")
    hint = ("nessun modello gratuito con visione disponibile" + (" senza internet (installa un modello locale con "
            "visione: ollama pull qwen2.5vl:3b)" if offline else "") + ". Imposta VABS_VISION_MODELS=provider/modello")
    return False, hint + (f" — provati: {'; '.join(errors[:6])}" if errors else ""), ""
