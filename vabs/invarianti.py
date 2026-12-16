"""INVARIANTI DI SICUREZZA: impostazioni di serie che non devono MAI diventare meno sicure.

Controllate a ogni avvio (integrity.check_invariants: con una violazione V.A.B.S non parte) e dal test.
Servono perché un difetto grave spedito di serie (app web aperta, ospiti con strumenti di amministrazione, accesso
a internet che resta acceso) è l'unico rischio in cui la clausola «così com'è» della GPL non protegge l'autore
(dolo/colpa grave, art. 1229 c.c.). Per ALLENTARE un'invariante serve la scelta esplicita e motivata dell'utente,
scritta in STATO.md: non basta una richiesta fatta di passaggio.
"""
from __future__ import annotations

import inspect
import re
from pathlib import Path


def violations(home: Path | None = None) -> list[str]:
    from . import funnel, provider_terms, webui
    home = home or Path(__file__).resolve().parent.parent
    bad: list[str] = []
    sig = inspect.signature(webui.serve).parameters
    if sig["host"].default != "127.0.0.1":
        bad.append("webui.serve: host di serie non è 127.0.0.1")
    if inspect.signature(webui.WebServer.start).parameters["host"].default != "127.0.0.1":
        bad.append("WebServer.start: host di serie non è 127.0.0.1")
    if sig["allow_outside"].default is not False:
        bad.append("webui.serve: allow_outside di serie non è False")
    if sig["mode"].default not in ("normal", "strict"):
        bad.append("webui.serve: modalità di serie senza conferme")
    if funnel.MAX_HOURS > 24 or funnel.DEFAULT_HOURS > 6:
        bad.append("funnel: durata di serie/massima troppo lunga")
    if funnel.is_on(Path("/nonexistent-vabs-dir")):
        bad.append("funnel: acceso senza stato")
    if not provider_terms.GUEST_ALLOWED <= {"openrouter", "groq"}:
        bad.append("ospiti: provider ammessi allargati")
    for need in ("local", provider_terms.GEMINI, provider_terms.NVIDIA):
        if need not in provider_terms.GUEST_EXCLUDED:
            bad.append(f"ospiti: «{need}» non più escluso")
    # nessun ascolto su tutte le interfacce nel codice che apre socket/server
    for f in ("vabs/webui.py", "vabs/osservice.py", "vabs/autostart.py", "vabs/cli_admin.py"):
        p = home / f
        if p.is_file() and re.search(r"""(host|bind|ListenStream|serve)[^\n]{0,40}(["'=:])0\.0\.0\.0""", p.read_text(encoding="utf-8")):
            bad.append(f"{f}: ascolto su 0.0.0.0")
    return bad
