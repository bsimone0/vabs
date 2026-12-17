"""vabs/phone_actions.py — azioni sul telefono (chiamata, SMS, mappa) preparate dal PC, eseguite SOLO dal tocco dell'utente.

Il PC non chiama e non invia nulla: manda all'app web un evento `phone_action` con dati già validati; l'app mostra un pulsante
e apre `tel:` / `sms:` / `geo:` quando l'utente lo tocca (il tocco è la conferma). Niente permessi speciali, niente app nativa.
Tipi in lista FISSA; nessun URL libero, nessun `intent:`. Solo admin dall'app (l'ingresso voce e gli ospiti non possono).
"""
from __future__ import annotations

import re
from typing import Any

KINDS = ("call", "sms", "map")
SMS_MAX = 500
QUERY_MAX = 200
_NUM = re.compile(r"^\+?[0-9][0-9 ()./-]{2,24}$")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_number(number: str) -> str | None:
    n = str(number or "").strip()
    if not _NUM.match(n):
        return None
    digits = re.sub(r"[^0-9+]", "", n)
    if digits.count("+") > 1 or ("+" in digits and not digits.startswith("+")) or not 3 <= len(digits.lstrip("+")) <= 15:
        return None
    return digits


def build(kind: str, number: str = "", text: str = "", query: str = "") -> tuple[bool, str, dict[str, Any] | None]:
    """(ok, motivo, azione). L'azione contiene solo campi validati e un'etichetta da mostrare."""
    kind = str(kind or "").strip().lower()
    if kind not in KINDS:
        return False, f"tipo non consentito: usa {', '.join(KINDS)}", None
    if kind in ("call", "sms"):
        n = clean_number(number)
        if n is None:
            return False, "numero di telefono non valido (es. +39 333 1234567)", None
        if kind == "call":
            return True, "", {"kind": "call", "number": n, "label": f"Chiama {n}"}
        body = _CTRL.sub("", str(text or "")).strip()
        if not body or len(body) > SMS_MAX:
            return False, f"testo dell'SMS vuoto o più lungo di {SMS_MAX} caratteri", None
        return True, "", {"kind": "sms", "number": n, "text": body, "label": f"SMS a {n}"}
    q = _CTRL.sub("", str(query or "")).strip()
    if not q or len(q) > QUERY_MAX:
        return False, f"luogo vuoto o più lungo di {QUERY_MAX} caratteri", None
    return True, "", {"kind": "map", "query": q, "label": f"Mappa: {q}"}
