"""Marcatura dei contenuti generati dall'IA (AI Act art. 50): un solo posto per TUI, CLI, trascrizioni ed eventi web.

Due livelli: (1) etichetta VISIBILE a fine risposta («IA»); (2) campo LEGGIBILE DA MACCHINA «ai_generated»: true
nei dati strutturati (trascrizione della chat, eventi web). Il codice sorgente generato non è soggetto (linee guida UE),
ma il testo sì: lo si marca comunque, senza modificare il testo del modello (niente caratteri nascosti: romperebbero i comandi).
"""
from __future__ import annotations

LABEL = "IA/AI"                     # etichetta breve nel piè di risposta (TUI e CLI)
FIELD = "ai_generated"
ROLES = frozenset({"assistant"})  # ruoli il cui testo è prodotto dal modello


def flag(role: str) -> dict[str, bool]:
    """{'ai_generated': True} per il testo del modello, {} per quello dell'utente o di sistema."""
    return {FIELD: True} if role in ROLES else {}
