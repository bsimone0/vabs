"""Sì/No a VOCE per l'admin nella modalità PARLA.

Scelta dell'utente (2026-12-21): «chiedimi a voce se faccio lo stesso, e io rispondo sì o no», solo con l'admin
verificato e l'opzione accesa. PARERE SUL RISCHIO: una voce «sì» può venire anche da una TV o da una persona vicina
(nessuna impronta vocale: non esiste in modo affidabile senza modelli a pagamento). Per questo: opzione SPENTA di serie,
solo sessione admin (lo stesso controllo del tocco), solo azioni «piccole» (questo elenco, deciso dal SERVER), la domanda
legge l'azione ad alta voce, il «sì» deve essere una risposta breve e isolata, qualsiasi dubbio = No, silenzio = No.
Tutto il resto (rm, sudo, schermo, chiavi, provider, programmazione, rete, comandi non recuperabili) resta a mano."""
from __future__ import annotations

import re

SAFE_TITLES = ("Copiare ", "Creare ", "Sovrascrivere ", "Modificare ")   # scritture di file (hanno l'annulla/undo)
SAFE_CMDS = {"mv", "cp", "mkdir", "touch"}                               # solo spostare/copiare/creare, un comando solo
_UNSAFE = re.compile(r"[;&|<>`$\\\n]|\b(?:sudo|rm|dd|chmod|chown|mkfs|kill)\b")
_BAD_DETAIL = ("NON recuperabile", "SENZA isolamento", "SENZA gabbia", "Sovrascrivere /", "NON recuperabile con")


def eligible(title: str, detail: str) -> bool:
    """True se questa richiesta può essere confermata a voce. Deciso dal server, mai dal browser."""
    t, d = (title or "").strip(), detail or ""
    if any(b in d or b in t for b in _BAD_DETAIL):
        return False
    if t.startswith(SAFE_TITLES):
        return "NON recuperabile" not in t
    if t.startswith("Eseguire questo comando?"):
        m = re.search(r"^\$ (.+)$", d, re.M)
        cmd = m.group(1).strip() if m else ""
        words = cmd.split()
        return bool(words) and words[0] in SAFE_CMDS and not _UNSAFE.search(cmd)
    return False
