"""Condizioni d'uso dei provider che V.A.B.S non può verificare da solo: la conferma dell'utente, salvata sul PC.

Gemini API (https://ai.google.dev/gemini-api/terms, in vigore dal 2026-03-23, letta il 2026-12-14):
  - è «for developers building with Google AI models for professional or business purposes, not for consumer use»;
  - «You may use only Paid Services when making API Clients available to users in the European Economic Area,
    Switzerland, or the United Kingdom»: per questo gli OSPITI dell'app web non usano mai Gemini (vedi agent.py);
  - con i servizi non a pagamento Google può usare input e risposte (anche con revisori umani): niente dati personali.

NVIDIA API Trial Terms of Service (v. 19 settembre 2025, PDF su assets.ngc.nvidia.com, letto il 2026-12-14):
  - §1.2 accesso «for limited trial purposes only and without use of the API Service or Generated Content in production»;
  - §4.2 vietato «make available to others any portion of the API Service or Generated Content»: ospiti mai su NVIDIA;
  - §2.3/§3.3 niente conservazione a fine sessione, ma log per sicurezza/abusi condivisi con fornitori terzi.
  Se l'uso personale come agente sia «trial» è un dubbio: NVIDIA resta spento finché l'utente non conferma
  (`./vabs.sh --nvidia-terms`, revoca `--nvidia-terms revoke`).

Groq Services Agreement (https://console.groq.com/docs/legal/services-agreement, letto il 2026-12-15):
  - Cloud Services e AI Model Services «are not for consumer use»: per sviluppatori, aziende, organizzazioni;
  - servono 18 anni. Groq resta spento finché l'utente non conferma (`./vabs.sh --groq-terms`, revoca `revoke`).

Finché l'utente non conferma (`./vabs.sh --gemini-terms`), il router non manda nessuna richiesta a Gemini; gli altri
provider funzionano come prima. La conferma è una dichiarazione dell'utente, non una prova di conformità: V.A.B.S non
può sapere dalla chiave se il progetto Google ha la fatturazione attiva. Si revoca con `--gemini-terms revoke`.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .config import atomic_write, data_dir

__all__ = ["GEMINI", "TERMS_URL", "gemini_ok", "confirm_gemini", "revoke_gemini", "status_line", "cli", "INFO",
           "NVIDIA", "NV_TERMS_URL", "nvidia_ok", "confirm_nvidia", "revoke_nvidia", "nv_status_line", "cli_nvidia",
           "NV_INFO", "GUEST_EXCLUDED", "GUEST_ALLOWED", "GUEST_MODELS", "guest_models", "guest_exclusions", "GROQ", "GROQ_TERMS_URL", "groq_ok", "confirm_groq", "revoke_groq",
           "groq_status_line", "cli_groq", "GROQ_INFO"]

GEMINI = "gemini"
TERMS_URL = "https://ai.google.dev/gemini-api/terms"
FILE = "provider_terms.json"
NVIDIA = "nvidia"
NV_TERMS_URL = "https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf"
GROQ = "groq"
GROQ_TERMS_URL = "https://console.groq.com/docs/legal/services-agreement"
GUEST_ALLOWED = frozenset({"openrouter", "groq"})   # ALLOWLIST ospiti: solo provider cloud con condizioni verificate; ogni altro (anche personalizzato) è escluso
GUEST_EXCLUDED = frozenset({GEMINI, NVIDIA, "chatgpt", "model:gemma", "model:nvidia", "model:nemotron", "model:gemini", "local"})   # anche per MODELLO (nvidia/… via OpenRouter)   # mai per gli ospiti dell'app web: condizioni dei due provider; Gemma = «Hosted Service»; "local" = niente modelli Ollama (Qwen/Llama: licenze di ricerca/uso via servizio)

GUEST_MODELS = frozenset({"openai/gpt-oss-120b", "openai/gpt-oss-20b"})   # ALLOWLIST per ID esatto (Groq, Apache-2.0); altri: VABS_GUEST_MODELS


def guest_models() -> frozenset[str]:
    """Modelli ammessi agli ospiti: quelli di serie + quelli che il PROPRIETARIO ha verificato (VABS_GUEST_MODELS=id1,id2)."""
    import os
    extra = {m.strip() for m in os.getenv("VABS_GUEST_MODELS", "").split(",") if m.strip()}
    return GUEST_MODELS | extra


def guest_exclusions(provider_names: Any) -> frozenset[str]:
    """Esclusioni per un turno ospite: quelle fisse + OGNI provider non nell'allowlist + «allow:<id>» (solo questi modelli esatti)."""
    return (GUEST_EXCLUDED | frozenset(n for n in provider_names if n not in GUEST_ALLOWED)
            | frozenset("allow:" + m for m in guest_models()))

INFO = (
    "Gemini API — condizioni di Google (" + TERMS_URL + ", lette il 2026-12-14):\n"
    "  • servono 18 anni; il servizio è per sviluppatori con finalità professionali o aziendali, NON per uso consumer;\n"
    "  • con la quota gratuita Google può usare i testi inviati e le risposte per migliorare i suoi prodotti, anche con\n"
    "    revisori umani: non inviare dati personali, riservati o sensibili;\n"
    "  • nel SEE, in Svizzera e nel Regno Unito le app rese disponibili ad ALTRI utenti devono usare i servizi a\n"
    "    pagamento: per questo gli ospiti dell'app web di V.A.B.S non usano mai Gemini;\n"
    "  • se colleghi un account di fatturazione al progetto Google, l'uso può avere dei costi.\n"
    "V.A.B.S non può verificare queste cose: la conferma è una tua dichiarazione, non una prova di conformità."
)

NV_INFO = (
    "NVIDIA API (build.nvidia.com) — NVIDIA API Trial Terms of Service, v. 19 settembre 2025 (letti il 2026-12-14):\n"
    "  • accesso di PROVA: «for limited trial purposes only», niente uso in produzione delle API o delle risposte;\n"
    "  • vietato rendere disponibili ad ALTRI le API o le risposte: gli ospiti dell'app web non usano mai NVIDIA;\n"
    "  • NVIDIA non conserva i contenuti a fine sessione, ma registra l'uso per sicurezza e abusi (anche con terzi);\n"
    "  • serve la maggiore età; niente dati personali salvo dove un servizio lo permette.\n"
    "Se il tuo uso di V.A.B.S sia una «prova» lo decidi tu: la conferma è una tua dichiarazione, non una prova di\n"
    "conformità. Testo: " + NV_TERMS_URL
)

GROQ_INFO = (
    "Groq API — Groq Services Agreement (" + GROQ_TERMS_URL + ", letto il 2026-12-15):\n"
    "  • i servizi cloud e i modelli AI di Groq «are not for consumer use»: sono per sviluppatori, aziende e\n"
    "    organizzazioni (uso professionale), non per l'uso privato da consumatore;\n"
    "  • servono 18 anni; sei responsabile della tua chiave e dei dati che invii.\n"
    "Se il tuo uso rientra lo decidi tu: la conferma è una tua dichiarazione, non una prova di conformità.\n"
    "Senza conferma usa OpenRouter (modelli «:free») o i modelli locali con Ollama."
)


# testo e domande delle condizioni, le stesse nel terminale e nella pagina Collegamenti
READ = "Hai letto le condizioni e non invierai dati personali di altre persone?"
QUESTIONS = {
    GEMINI: (INFO, ("Hai almeno 18 anni e usi Gemini come sviluppatore per finalità professionali o aziendali?", READ)),
    GROQ: (GROQ_INFO, ("Hai almeno 18 anni e usi Groq come sviluppatore per finalità professionali, non da consumatore?", READ)),
    NVIDIA: (NV_INFO, ("Sei maggiorenne e usi NVIDIA solo per prova, non in produzione?", READ)),
}


def _path(data: Path | None = None) -> Path:
    return (data or data_dir()) / FILE


def _read(data: Path | None = None) -> dict:
    try:
        d = json.loads(_path(data).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def gemini_ok(data: Path | None = None) -> bool:
    g = _read(data).get(GEMINI)
    return isinstance(g, dict) and g.get("purpose") == "professional" and g.get("age18") is True


def confirm_gemini(data: Path | None = None) -> None:
    d = _read(data)
    d[GEMINI] = {"purpose": "professional", "age18": True, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "terms": TERMS_URL}
    atomic_write(_path(data), json.dumps(d, indent=2))


def revoke_gemini(data: Path | None = None) -> bool:
    d = _read(data)
    if d.pop(GEMINI, None) is None:
        return False
    atomic_write(_path(data), json.dumps(d, indent=2))
    return True


def nvidia_ok(data: Path | None = None) -> bool:
    n = _read(data).get(NVIDIA)
    return isinstance(n, dict) and n.get("purpose") == "trial" and n.get("adult") is True


def confirm_nvidia(data: Path | None = None) -> None:
    d = _read(data)
    d[NVIDIA] = {"purpose": "trial", "adult": True, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "terms": NV_TERMS_URL}
    atomic_write(_path(data), json.dumps(d, indent=2))


def revoke_nvidia(data: Path | None = None) -> bool:
    d = _read(data)
    if d.pop(NVIDIA, None) is None:
        return False
    atomic_write(_path(data), json.dumps(d, indent=2))
    return True


def nv_status_line(data: Path | None = None) -> str:
    if nvidia_ok(data):
        return "NVIDIA: condizioni di prova confermate dall'utente (niente produzione; mai per gli ospiti dell'app web)"
    return "NVIDIA: NON usato finché non confermi le condizioni di prova: ./vabs.sh --nvidia-terms"


def cli_nvidia(arg: str = "") -> int:
    """`--nvidia-terms [revoke]`: mostra le condizioni di prova di NVIDIA e registra (o revoca) la conferma."""
    if arg.strip().lower() in ("revoke", "revoca", "off"):
        print("✓ conferma per NVIDIA revocata: V.A.B.S non lo userà più" if revoke_nvidia()
              else "nessuna conferma per NVIDIA da revocare")
        return 0
    print(NV_INFO)
    try:
        a = _ask("Sei maggiorenne e usi NVIDIA solo per prova, non in produzione? [s/N] ")
        b = _ask("Hai letto le condizioni e non invierai dati personali di altre persone? [s/N] ") if _yes(a) else ""
    except (EOFError, KeyboardInterrupt):
        print("\nannullato: NVIDIA resta spento")
        return 2
    if not (_yes(a) and _yes(b)):
        print("NVIDIA resta spento; gli altri provider funzionano come prima")
        return 1
    confirm_nvidia()
    print(f"✓ conferma registrata sul PC ({_path()}); revoca: ./vabs.sh --nvidia-terms revoke")
    return 0


def groq_ok(data: Path | None = None) -> bool:
    g = _read(data).get(GROQ)
    return isinstance(g, dict) and g.get("purpose") == "professional" and g.get("age18") is True


def confirm_groq(data: Path | None = None) -> None:
    d = _read(data)
    d[GROQ] = {"purpose": "professional", "age18": True, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "terms": GROQ_TERMS_URL}
    atomic_write(_path(data), json.dumps(d, indent=2))


def revoke_groq(data: Path | None = None) -> bool:
    d = _read(data)
    if d.pop(GROQ, None) is None:
        return False
    atomic_write(_path(data), json.dumps(d, indent=2))
    return True


def groq_status_line(data: Path | None = None) -> str:
    if groq_ok(data):
        return "Groq: condizioni confermate dall'utente (uso professionale, non consumer)"
    return "Groq: NON usato finché non confermi le condizioni di Groq: ./vabs.sh --groq-terms"


def cli_groq(arg: str = "") -> int:
    """`--groq-terms [revoke]`: mostra le condizioni di Groq e registra (o revoca) la conferma, sul PC."""
    if arg.strip().lower() in ("revoke", "revoca", "off"):
        print("✓ conferma per Groq revocata: V.A.B.S non lo userà più" if revoke_groq()
              else "nessuna conferma per Groq da revocare")
        return 0
    print(GROQ_INFO)
    try:
        a = _ask("Hai almeno 18 anni e usi Groq come sviluppatore per finalità professionali, non da consumatore? [s/N] ")
        b = _ask("Hai letto le condizioni e non invierai dati personali di altre persone? [s/N] ") if _yes(a) else ""
    except (EOFError, KeyboardInterrupt):
        print("\nannullato: Groq resta spento")
        return 2
    if not (_yes(a) and _yes(b)):
        print("Groq resta spento; gli altri provider funzionano come prima")
        return 1
    confirm_groq()
    print(f"✓ conferma registrata sul PC ({_path()}); revoca: ./vabs.sh --groq-terms revoke")
    return 0


def status_line(data: Path | None = None) -> str:
    if gemini_ok(data):
        return "Gemini: condizioni confermate dall'utente (uso professionale; mai per gli ospiti dell'app web)"
    return "Gemini: NON usato finché non confermi le condizioni di Google: ./vabs.sh --gemini-terms"


def cli(arg: str = "") -> int:
    """`--gemini-terms [revoke]`: mostra le condizioni e registra (o revoca) la conferma, sul PC."""
    if arg.strip().lower() in ("revoke", "revoca", "off"):
        print("✓ conferma per Gemini revocata: V.A.B.S non lo userà più" if revoke_gemini()
              else "nessuna conferma per Gemini da revocare")
        return 0
    print(INFO)
    try:
        a = _ask("Hai almeno 18 anni e usi Gemini come sviluppatore per finalità professionali o aziendali? [s/N] ")
        b = _ask("Hai letto le condizioni e non invierai dati personali di altre persone? [s/N] ") if _yes(a) else ""
    except (EOFError, KeyboardInterrupt):
        print("\nannullato: Gemini resta spento")
        return 2
    if not (_yes(a) and _yes(b)):
        print("Gemini resta spento; gli altri provider funzionano come prima")
        return 1
    confirm_gemini()
    print(f"✓ conferma registrata sul PC ({_path()}); revoca: ./vabs.sh --gemini-terms revoke")
    return 0


def _ask(prompt: str) -> str:
    """input scrive la domanda senza passare dal traduttore."""
    from .i18n import tr
    return input(tr(prompt))


def _yes(s: str) -> bool:
    return s.strip().lower() in ("s", "si", "sì", "y", "yes")
