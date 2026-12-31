"""
vabs/personal.py — Tre cose piccole che l'utente decide su come gli si risponde:

  SCHEDA           chi sono e come voglio le risposte, scritta da lui in Impostazioni → Memoria. Resta in un file nei dati (0600) e va ai modelli
                   con ogni chat nuova; mai a ospiti, lavori non presidiati, incognito, voce senza password.
  SECONDO PARERE   per chi non ha Claude: un modello gratuito di un ALTRO fornitore ricontrolla la risposta e, se non è d'accordo, lo si dice.
                   Spento di serie: consuma quota e manda domanda e risposta anche a quel fornitore. Mai a pagamento.
  POLLICE GIÙ      la risposta non andava: vedi `agent.dislike`. Resta tutto sul PC.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any

__all__ = ["card", "save_card", "second_on", "set_second", "second_opinion", "CARD_MAX"]

CARD_MAX = 1200
_CARD, _SECOND = "scheda.txt", "secondo_parere"
SECOND_TIMEOUT = 20


def card(data: Path | str | None) -> str:
    if data is None:
        return ""
    try:
        return (Path(data) / _CARD).read_text(encoding="utf-8").strip()[:CARD_MAX]
    except (OSError, UnicodeDecodeError):
        return ""


def save_card(data: Path | str, text: str) -> str:
    """Salva (vuota = si toglie). Ritorna il testo tenuto."""
    f = Path(data) / _CARD
    text = re.sub(r"[^\S\n]+", " ", "".join(c for c in str(text).replace("\r\n", "\n") if c in "\n\t" or c.isprintable())).strip()
    if len(text) > CARD_MAX:
        raise ValueError("troppo lunga: al massimo 1200 caratteri")
    if not text:
        f.unlink(missing_ok=True)
        return ""
    tmp = f.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as h:
        h.write(text)
    os.replace(tmp, f)
    return text


def second_on(data: Path | str | None) -> bool:
    return data is not None and (Path(data) / _SECOND).is_file()


def set_second(data: Path | str, on: bool) -> None:
    f = Path(data) / _SECOND
    f.write_text("on", encoding="utf-8") if on else f.unlink(missing_ok=True)


def _verdict(text: str) -> dict[str, Any]:
    """Il primo oggetto JSON con «ok»: attorno il modello può aver scritto altro, anche con graffe."""
    for m in re.finditer(r"\{", text):
        try:
            d = json.JSONDecoder().raw_decode(text, m.start())[0]
        except ValueError:
            continue
        if isinstance(d, dict) and "ok" in d:
            return d
    return {}


async def second_opinion(router: Any, provider: str, question: str, answer: str) -> str:
    """Il motivo per cui un modello di un altro fornitore non è d'accordo; '' se è d'accordo o se nessuno può controllare (mai un errore)."""
    from .llm_router import EXCLUDE
    from .triage import REVIEW_PROMPT
    out = {provider, "local"} | {s.provider.name for s in getattr(router, "slots", []) if getattr(s.provider, "paid", False)}
    tok = EXCLUDE.set(EXCLUDE.get() | frozenset(out))
    try:
        r = await asyncio.wait_for(router.chat(
            [{"role": "system", "content": REVIEW_PROMPT}, {"role": "user", "content": f"Domanda: {question[:1500]}\n\nRisposta: {answer[:3000]}"}],
            task="fast", temperature=0, max_tokens=400), SECOND_TIMEOUT)
        d = _verdict(r.get("text") or "")
    except Exception:  # noqa: BLE001 - nessun altro modello, quota finita, risposta storta: la risposta che c'è resta valida
        return ""
    finally:
        EXCLUDE.reset(tok)
    if d.get("ok") is not False:
        return ""
    return " ".join(str(d.get("motivo") or "risposta non affidabile").split())[:120]
