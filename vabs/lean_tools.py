"""Strumenti a due livelli: ai modelli piccoli pochi schemi brevi; gli altri si caricano con altri_strumenti.

Gli argomenti restano identici agli schemi completi (tools.py): si accorciano solo le descrizioni, quindi nessuna
funzione si perde. Si lavora SOLO sull'elenco già filtrato per ruolo/modalità: mai aggiungere ciò che non c'è."""
from __future__ import annotations

import json
import re
from typing import Any

__all__ = ["SMALL_LIMIT", "ALTRI", "compact", "load", "extra_from"]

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
    "list_providers": "provider LLM",
    "add_provider": "nuovo provider",
    "check_changes": "stato e diff git",
    "analyze_binary": "binari",
    "view_image": "guarda un'immagine",
    "export_file": "salva fuori progetto",
    "offer_file": "invia file",
    "phone_action": "telefono",
    "screen_control": "schermo",
    "analyze_video": "video",
    "schedule_job": "lavori ricorrenti",
}


# Parole che precaricano lo strumento: il 3B locale spesso non pensa a chiederlo (prova vera: 4 casi su 5 persi)
TRIGGERS = {
    "view_image": r"immagin|\bfoto|screenshot|\.(png|jpe?g|gif|webp)\b|\bimage|picture",
    "offer_file": r"\b(mandami|inviami|passami|send me)\b|sul telefono|scaricar",
    "check_changes": r"cambiat|\bcommit|\bdiff\b|git status|modifiche|changed",
    "phone_action": r"\bchiama|telefona|\bsms\b|whatsapp|\bcall\b",
    "analyze_video": r"video|youtube|\.(mp4|mkv|webm|mov)\b",
    "schedule_job": r"ogni (giorno|ora|settimana|mese|mattina|sera|\d)|programma (un|il) lavoro|ricorrente|schedul|every (day|hour|week)",
    "screen_control": r"schermo|clicca|finestra|\bscreen\b",
    "export_file": r"esporta|scrivania|scaricati|documenti|export",
    "analyze_binary": r"binari|eseguibile|\.(exe|dll|so|apk|elf|bin)\b",
    "list_providers": r"provider",
    "add_provider": r"(aggiungi|add)\b.*provider|api key",
}
MAX_PRELOAD = 1          # il contesto piccolo è stretto: gli altri si chiedono con altri_strumenti
SHORT_REPLY = 40         # «sì, fallo», «riprova»: vale la richiesta di prima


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
    if name in names:
        return name, f"Strumento {name} caricato: chiamalo adesso."
    return None, "ERRORE: strumento non disponibile. Disponibili: " + ", ".join(_deferred(tools or []))


def extra_from(messages: list[dict[str, Any]]) -> set[str]:
    """Strumenti da aggiungere, letti dalla cronologia (nessuno stato condiviso tra agenti): l'ultimo chiesto con
    altri_strumenti e quelli richiamati dalle parole dell'ultima richiesta. compact() li include solo se sono
    nell'elenco filtrato: un nome inventato non aggiunge niente."""
    out: set[str] = set()
    for m in reversed(messages):
        for c in reversed(m.get("tool_calls") or []):
            f = c.get("function") or {}
            if f.get("name") == ALTRI and not out:
                try:
                    name = json.loads(f.get("arguments") or "{}").get("nome")
                except (ValueError, AttributeError):
                    continue
                if isinstance(name, str):
                    out.add(name)
    for m in reversed(messages):
        text = str(m.get("content") or "")
        if m.get("role") != "user" or text.startswith(("NOTA DI SISTEMA", "(La tua risposta si è interrotta")):
            continue
        hit = [n for n, rx in TRIGGERS.items() if re.search(rx, text, re.I)][:MAX_PRELOAD]
        out.update(hit)
        if hit or len(text) >= SHORT_REPLY:
            break
    return out
