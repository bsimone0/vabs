"""Strumenti a due livelli: ai modelli piccoli pochi schemi brevi; gli altri si caricano con altri_strumenti.

Gli argomenti restano identici agli schemi completi (tools.py): si accorciano solo le descrizioni, quindi nessuna
funzione si perde. Si lavora SOLO sull'elenco già filtrato per ruolo/modalità: mai aggiungere ciò che non c'è."""
from __future__ import annotations

import json
import re
from typing import Any

__all__ = ["SMALL_LIMIT", "ALTRI", "PRELOADABLE", "MAX_CHOSEN", "bare", "compact", "load", "chosen", "extra_from", "hidden_call"]

SMALL_LIMIT = 12_000      # sotto questi token di ingresso il modello è «piccolo»
ALTRI = "altri_strumenti"

ESSENTIAL = {
    "read_file": "Legge un file (start/end = righe).",
    "list_dir": "Elenca una cartella.",
    "find_files": "Cerca file per nome (glob).",
    "grep": "Cerca una regex nei file.",
    "edit_file": "Sostituisce old_str (copiato esatto, senza numeri di riga, unico) con new_str.",
    "write_file": "Crea o riscrive un file.",
    "run_bash": "Esegue un comando bash.",
    "web_search": "Cerca sul web.",
    "web_fetch": "Legge una pagina web.",
    "remember": "Salva una nota.",
    "search_notes": "Cerca nelle note.",
    "notify_me": "Manda una notifica all'utente (seconds = ritardo).",
    "chiedi_a_claude": "Passa a Claude un compito oltre le tue capacità.",
}

HINTS = {
    "list_providers": "provider",
    "add_provider": "nuovo provider",
    "add_language": "lingue",
    "check_changes": "stato e diff git",
    "analyze_binary": "binari",
    "view_image": "immagini",
    "export_file": "salva fuori progetto",
    "offer_file": "invia file",
    "phone_action": "telefono",
    "screen_control": "schermo",
    "analyze_video": "video",
    "schedule_job": "lavori ricorrenti",
}


def _languages() -> str:
    """Nomi italiani e inglesi delle lingue che si possono aggiungere («aggiungi il polacco» non contiene la parola «lingua»)."""
    from .languages_table import LANGUAGES
    return "|".join(sorted({re.escape(n.casefold()) for v in LANGUAGES.values() for n in v[1:3] if len(n) > 3}, key=len, reverse=True))


# Parole che precaricano lo strumento: il 3B locale spesso non pensa a chiederlo (prova vera: 4 casi su 5 persi)
TRIGGERS = {   # IT, EN, ES, FR, DE, PT; l'ordine conta: se ne precarica uno solo
    "view_image": r"immagin|\bfoto|screenshot|\.(png|jpe?g|gif|webp)\b|\bimage|picture"
                  r"|captura de (pantalla|tela)|capture d.écran|\bbild(er|schirmfoto)?\b",
    "offer_file": r"\b(mandami|inviami|passami|send me)\b|sul telefono|scaricar"
                  r"|\b(env[ií]ame|m[áa]ndame|p[áa]same)\b|descargar|\benvo(ie|yez)[- ]moi\b|télécharger"
                  r"|\b(schicke?|sende) mir\b|aufs handy|herunterladen|\bme (envi[ae]|manda)\b|\b(envia|manda)-me\b|\bbaixar\b",
    "check_changes": r"cambiat|\bcommit|\bdiff\b|git status|modifiche|changed"
                     r"|cambi[óo]\b|cambiad|\bcambios\b|modificaciones|changements?\b|modifications|geändert|änderungen"
                     r"|\bmudou\b|mudanças|alterações",
    "phone_action": r"\bchiama|telefona|\bsms\b|whatsapp|\bcall\b"
                    r"|\bll[áa]mame\b|\bllamar\b|\bllama al? (número|\+?\d|mi )|\bappelle[rz]? (le |au |mon |ma )?(numéro|\+?\d)"
                    r"|téléphone[rz]? (à|au)\b|\banruf(en)?\b|\brufe? [^.\n]{0,40}\ban\b|\bliga(r)? (para|pro|pra)\b",
    "analyze_video": r"v[ií]deo|vidéo|youtube|\.(mp4|mkv|webm|mov)\b",
    "schedule_job": r"ogni (giorno|ora|settimana|mese|mattina|sera|\d)|programma (un|il) lavoro|ricorrente|schedul|every (day|hour|week)"
                    r"|\bcada (d[ií]a|hora|semana|mes|mañana|noche)\b|todos los d[ií]as|programa una tarea"
                    r"|\b(chaque|tous les|toutes les) (jours?|heures?|semaines?|mois|matins?|soirs?)\b|planifie"
                    r"|\bjede[nrs]? (tag|stunde|woche|monat|morgen|abend)|täglich|stündlich|wöchentlich"
                    r"|\b(cada|todo|toda|todos os|todas as) (dias?|horas?|semanas?|mês|manhãs?|noites?)\b|diariamente|\bagende\b",
    "screen_control": r"schermo|clicca|finestra|\bscreen\b"
                      r"|pantalla|\bhaz clic\b|ventana|\bécran|\bclique|fenêtre|bildschirm|\bklick|\bfenster\b|\btela\b|ecrã|janela",
    "export_file": r"esporta|scrivania|scaricati|documenti|export"
                   r"|\bescritorio\b|mis documentos|\bbureau\b|téléchargements|mes documents|schreibtisch|meine dokumente"
                   r"|área de trabalho|meus documentos",
    "analyze_binary": r"bin[aá]ri|eseguibile|\.(exe|dll|so|apk|elf|bin)\b|binaire|binär|ejecutable|exécutable|ausführbare|executável",
    "list_providers": r"provider|proveedor|fournisseur|\banbieter|provedor|fornecedor",
    "add_provider": r"(aggiungi|add)\b.*provider|(añade|agrega)\b.*proveedor|ajoute.*fournisseur|füge\b.*anbieter"
                    r"|adicion[ae]\b.*(provedor|fornecedor)|api key|clave (de )?api|clé api|api-schlüssel|chave (de |da )?api",
    "add_language": r"\b(aggiung|mett|install|impar|togli|rimuov|add\b|learn|remove|añad|agreg|quit|ajout|apprend|lern|füge|entfern|adicion|remov)\w*\b[^.\n]{0,40}"
                    r"\b(lingu[ae]|languages?|idiomas?|langues?|sprachen?|" + _languages() + r")\b"
                    r"|\b(app|v\.?a\.?b\.?s|interfaccia|interface)\b\.?[^.\n]{0,20}\b(in|en|auf|em) (lingua )?(" + _languages() + r")\b",
}
MAX_PRELOAD = 1          # il contesto piccolo è stretto: gli altri si chiedono con altri_strumenti
MAX_LOADED = 2           # strumenti già usati che restano allegati (un compito può usarne due)
SHORT_REPLY = 40         # «sì, fallo», «riprova»: vale la richiesta di prima
# scelta di Claude in `delega`. Solo gli strumenti che in una delega funzionano senza Sì/No anche in sola
# lettura; fuori gli altri di HINTS (export_file/screen_control: conferma sempre negata; add_provider/schedule_job:
# vietati senza presidio; offer_file/phone_action: nessun dispositivo collegato).
PRELOADABLE = ("view_image", "analyze_video", "analyze_binary", "check_changes", "list_providers")
MAX_CHOSEN = 2           # la coppia più pesante aggiunge ~600 token stimati agli slot da 6000: tre stringono il compito


def bare(name: Any, allowed: Any) -> Any:
    """gpt-oss a volte scrive `functions.nome`: si toglie il prefisso SOLO se il nome che resta è tra quelli ammessi,
    così non diventa chiamabile nulla che non lo fosse già (permessi e conferme vedono il nome vero)."""
    if isinstance(name, str) and name.startswith("functions.") and name[10:] in allowed:
        return name[10:]
    return name


def _short(schema: dict[str, Any], description: str) -> dict[str, Any]:
    f = schema["function"]
    p = f["parameters"]
    props = {k: {kk: vv for kk, vv in v.items() if kk != "description"} for k, v in p.get("properties", {}).items()}
    return {"type": "function", "function": {"name": f["name"], "description": description,
            "parameters": {"type": "object", "properties": props, "required": p.get("required", [])}}}


def _deferred(tools: list[dict[str, Any]]) -> list[str]:
    return [t["function"]["name"] for t in tools if t["function"]["name"] in HINTS]   # sconosciuti: mai nascosti


def compact(tools: list[dict[str, Any]] | None, extra: str | set[str] | None) -> list[dict[str, Any]] | None:
    """Versione per i modelli piccoli, o None se non c'è nulla da togliere (ospiti, chiacchiere).
    `extra` = strumenti chiesti o precaricati: passano interi (le loro descrizioni servono per usarli)."""
    if not tools or not _deferred(tools):
        return None
    hidden = set(_deferred(tools)) - ({extra} if isinstance(extra, str) else set(extra or ()))
    out = [_short(t, ESSENTIAL[n]) if n in ESSENTIAL else t for t in tools if (n := t["function"]["name"]) not in hidden]
    listed = ", ".join(f"{n} ({HINTS[n]})" for n in _deferred(tools))
    out.append({"type": "function", "function": {"name": ALTRI,
                "description": "Carica uno strumento, poi chiamalo: " + listed + ".",
                "parameters": {"type": "object", "properties": {"nome": {"type": "string"}}, "required": ["nome"]}}})
    return out


def load(tools: list[dict[str, Any]] | None, name: Any) -> tuple[str | None, str]:
    """(nome da caricare o None, risposta per il modello)."""
    names = [t["function"]["name"] for t in tools or []]
    name = bare(name, names)
    if name in names:
        return name, f"Strumento {name} caricato: chiamalo adesso."
    return None, "ERRORE: strumento non disponibile. Disponibili: " + ", ".join(_deferred(tools or []))


def hidden_call(exc: Exception, sent: list[dict[str, Any]] | None, tools: list[dict[str, Any]] | None) -> str | None:
    """Groq rifiuta (400 tool_use_failed) la chiamata a uno strumento non allegato. Nome da allegare e riprovare,
    solo se NON era tra quelli mandati ed È nell'elenco già filtrato del turno; altrimenti None (errore normale).
    `functions.nome`: vale anche se lo strumento era già allegato (rifiutato è il nome, non l'elenco): si riprova."""
    body = getattr(exc, "body", None)
    body = body if isinstance(body, dict) else {}
    body = body["error"] if isinstance(body.get("error"), dict) else body
    text = str(exc)
    if body.get("code") != "tool_use_failed" and "tool_use_failed" not in text:
        return None
    try:
        name = json.loads(body.get("failed_generation") or "")["name"]
    except (ValueError, TypeError, KeyError):
        hit = re.search(r"attempted to call tool '([\w.-]+)'", text)
        name = hit.group(1) if hit else None
    allowed = {t["function"]["name"] for t in tools or []}
    real = bare(name, allowed)
    if real != name:
        return real
    allowed -= {t["function"]["name"] for t in sent or []}
    return name if isinstance(name, str) and name in allowed else None


def chosen(names: Any) -> tuple[str, ...]:
    """nomi validi fra quelli passati a `delega`, al massimo MAX_CHOSEN; input malformato = niente."""
    if not isinstance(names, list):
        return ()
    valid = dict.fromkeys(n for n in names if isinstance(n, str) and n in PRELOADABLE)
    return tuple(valid)[:MAX_CHOSEN]


def extra_from(messages: list[dict[str, Any]], preload: tuple[str, ...] = ()) -> set[str]:
    """Strumenti da aggiungere, letti dalla cronologia (nessuno stato condiviso tra agenti): gli ultimi usati
    (chiesti con altri_strumenti o chiamati) e quelli richiamati dalle parole dell'ultima richiesta. compact li include solo se sono
    nell'elenco filtrato: un nome inventato non aggiunge niente.
    `preload` = scelta di Claude: se c'è, sostituisce le parole chiave (gli ultimi usati restano)."""
    used: dict[str, None] = {}          # chiesti con altri_strumenti O chiamati direttamente, dal più recente
    for m in reversed(messages):
        for c in reversed(m.get("tool_calls") or []):
            f = c.get("function") or {}
            name = f.get("name")
            if name == ALTRI:
                try:
                    name = bare(json.loads(f.get("arguments") or "{}").get("nome"), HINTS)
                except (ValueError, AttributeError):
                    continue
            if isinstance(name, str) and name in HINTS and len(used) < MAX_LOADED:
                used[name] = None
    out = set(used)
    if preload:
        return out | set(preload)
    for m in reversed(messages):
        text = str(m.get("content") or "")
        if m.get("role") != "user" or text.startswith(("NOTA DI SISTEMA", "(La tua risposta si è interrotta")):
            continue
        hit = [n for n, rx in TRIGGERS.items() if re.search(rx, text, re.I)][:MAX_PRELOAD]
        out.update(hit)
        if hit or len(text) >= SHORT_REPLY:
            break
    return out
