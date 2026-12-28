"""Come V.A.B.S può usare Claude (il cervello) senza toccare le credenziali di Anthropic.

Due modalità, stesso programma `claude` ufficiale e non modificato, stessa orchestrazione (core.py):
  A. chiave API personale: ANTHROPIC_API_KEY nell'ambiente o nel .env (condizioni commerciali di Anthropic, costi a
     carico di chi possiede la chiave). Sempre disponibile.
  B. account personale: il login che l'utente fa DENTRO `claude` (flusso ufficiale di Anthropic). V.A.B.S non legge,
     non copia e non conserva quelle credenziali. Disponibile solo se SUBSCRIPTION_LOGIN_ALLOWED è True.

SUBSCRIPTION_LOGIN_ALLOWED è una decisione del proprietario del progetto, scritta qui e verificabile nel codice: non
esiste una variabile d'ambiente che la cambi. Nella copia pubblica l'esportazione la mette a False
(pubblico/personalizza.py) finché le condizioni di Anthropic per eseguire Claude Code dentro un prodotto di terzi
(https://code.claude.com/docs/en/legal-and-compliance) non sono state risolte.

Il token di `claude setup-token` (CLAUDE_CODE_OAUTH_TOKEN) non viene mai passato a `claude` da V.A.B.S: un login
ottenuto fuori dal flusso di `claude` stesso non è più supportato (vedi vault.py per i vecchi token salvati).
"""
from __future__ import annotations

import os

__all__ = ["SUBSCRIPTION_LOGIN_ALLOWED", "API_KEY_ENV", "OAUTH_ENV", "mode", "blocked", "reason", "scrub_env"]

SUBSCRIPTION_LOGIN_ALLOWED = False

API_KEY_ENV = "ANTHROPIC_API_KEY"
OAUTH_ENV = "CLAUDE_CODE_OAUTH_TOKEN"
LEGAL_URL = "https://code.claude.com/docs/en/legal-and-compliance"


def _key_on() -> bool:
    from . import collegamenti   # l'utente può spegnere la chiave senza toglierla
    return collegamenti.claude_key_on()


def mode() -> str:
    """api_key | account | blocked."""
    if (os.getenv(API_KEY_ENV) or "").strip() and _key_on():
        return "api_key"
    return "account" if SUBSCRIPTION_LOGIN_ALLOWED else "blocked"


def blocked() -> bool:
    return mode() == "blocked"


def reason() -> str:
    m = mode()
    if m == "api_key":
        return "Claude con la tua chiave API Anthropic (costi secondo il tuo contratto Anthropic)"
    if m == "account":
        return "Claude con il login fatto dentro il programma claude (V.A.B.S non tocca le credenziali)"
    return ("Claude con l'abbonamento non è disponibile in questa versione pubblica (condizioni di Anthropic per i "
            f"prodotti di terzi ancora da risolvere: {LEGAL_URL}). Per usarlo come cervello metti ANTHROPIC_API_KEY "
            "nel .env (a pagamento); intanto rispondono i modelli gratuiti")


def scrub_env(env: dict[str, str]) -> dict[str, str]:
    """Ambiente per `claude`: mai il token OAuth passato da V.A.B.S."""
    env.pop(OAUTH_ENV, None)
    if not _key_on():
        env.pop(API_KEY_ENV, None)
    return env
