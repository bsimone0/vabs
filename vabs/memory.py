"""
Memoria condivisa (G6): ogni chat CHIUSA della cartella viene riassunta dai modelli GRATUITI (task fast, 1-2 righe) nella
sezione «Chat recenti» di VABS.md, che vale per tutti: vecchio agente (system prompt), cervello Claude (primo messaggio),
TUI, app web, lavori in background e programmati.

- Si parte alla prima richiesta di una nuova chat (la precedente non è più «viva»), in sottofondo, max MAX_PER_RUN chat.
- Chat brevi o senza nulla da ricordare: il modello risponde NIENTE → nessuna riga.
- Indice data/memory_done.json: ogni chat si riassume una volta sola, anche con più interfacce aperte (prenotazione).
- Al primo avvio le chat vecchie si segnano come fatte (niente raffica di richieste); solo le ultime FIRST_RUN_KEEP restano.
- Segreti: testo già oscurato dal sanitizer del router + controllo _leaks; .agentignore rispettato.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable

__all__ = ["SECTION", "remember_request", "pending", "add_entry", "insert_note", "summarize", "memorize", "section_entries"]

SECTION = "## Chat recenti (riassunti automatici)"
MAX_ENTRIES = 15
MAX_SECTION = 3000
MAX_PER_RUN = 3
MIN_CHARS = 400
MAX_AGE_DAYS = 14
FIRST_RUN_KEEP = 3
PROMPT = ("Riassumi la chat qui sotto in UNA o DUE frasi (max 250 caratteri, italiano) con SOLO ciò che serve ricordare "
          "nelle prossime chat su questo progetto: decisioni prese, file o comandi toccati, problemi ancora aperti. "
          "Niente saluti, niente dati personali o segreti. Se non c'è nulla di utile da ricordare (domande generiche, "
          "chiacchiere, ricette…) rispondi esattamente: NIENTE")


def _done_path(data: Path) -> Path:
    return Path(data) / "memory_done.json"


def _load_done(data: Path) -> dict[str, Any] | None:
    try:
        d = json.loads(_done_path(data).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}


def _save_done(data: Path, d: dict[str, Any]) -> None:
    p = _done_path(data)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    os.replace(tmp, p)


def _text_of(store: Any, sid: str, limit: int = 6000) -> str:
    rows = [f"{'utente' if r == 'user' else 'V.A.B.S'}: {' '.join(t.split())}" for r, t in store.transcript(sid)]
    text = "\n".join(rows)
    if len(text) > limit:   # inizio + fine: di solito lì ci sono richiesta e conclusione
        text = text[: limit // 2] + "\n[…]\n" + text[-limit // 2:]
    return text


def pending(store: Any, cwd: Path | str, data: Path | str, now: float | None = None) -> list[Any]:
    """Chat chiuse della cartella da riassumere (le più recenti prima). Al primo avvio segna le vecchie come fatte."""
    now, cwd, data = now or time.time(), str(Path(cwd).resolve()), Path(data)
    done = _load_done(data)
    metas = [m for m in store._metas() if str(Path(m.cwd).resolve()) == cwd and now - m.updated <= MAX_AGE_DAYS * 86400
             and m.origin != "claude"]   # i compiti delegati dal cervello non sono chat dell'utente
    closed = [m for m in metas if not store.live_pid(m.id)]
    if done is None:   # prima volta: niente raffica sulle chat di ieri e prima
        done = {m.id: {"t": now, "skip": "prima volta"} for m in closed[FIRST_RUN_KEEP:]}
        _save_done(data, done)
    return [m for m in closed if m.id not in done]


def section_entries(text: str) -> tuple[str, list[str]]:
    """(testo senza la sezione, righe della sezione)."""
    if SECTION not in text:
        return text, []
    head, _, rest = text.partition(SECTION)
    lines = [ln for ln in rest.splitlines() if ln.startswith("- ")]
    return head.rstrip("\n") + "\n", lines


def add_entry(path: Path, line: str) -> None:
    old = path.read_text(encoding="utf-8") if path.is_file() else "# Memoria di progetto (V.A.B.S)\n"
    head, lines = section_entries(old)
    lines = (lines + ["- " + line])[-MAX_ENTRIES:]
    while lines and sum(len(x) + 1 for x in lines) > MAX_SECTION:
        lines.pop(0)
    path.write_text(head.rstrip("\n") + "\n\n" + SECTION + "\n" + "\n".join(lines) + "\n", encoding="utf-8")


def insert_note(old: str, note: str) -> str:
    """Nota di `remember`: va PRIMA della sezione automatica (che si accorcia da sola)."""
    head, lines = section_entries(old)
    out = head.rstrip("\n") + "\n- " + note + "\n"
    return out + ("\n" + SECTION + "\n" + "\n".join(lines) + "\n" if SECTION in old else "")


_REMEMBER = re.compile(r"^\s*(?:per favore\s+|ehi\s+)?(?:(?:ricorda(?:ti)?|memorizza|tieni a mente|segnati)\b\s*(?:che\b|:|,)?|remember\s*(?:that\b|:)|(?:recuerda|memoriza|apunta)\s*(?:que\b|:)|(?:souviens-toi|rappelle-toi|retiens|mémorise)\s*(?:que\b|qu[\x27’]|:)|(?:merke? dir|erinnere dich daran)\s*(?:,?\s*dass\b|:)|(?:lembra(?:-te)?|anota)\s*(?:de\s+)?(?:que\b|:))\s*(.+)$",
                       re.I | re.S)


def remember_request(text: str) -> str | None:
    """«ricorda che …» = nota da salvare, senza modelli (un gratuito rispose «Ricevuto» senza salvare nulla).
    Non: «ricordami di …» (promemoria), domande («ti ricordi…?»), testi lunghi o su più righe (richieste composte)."""
    m = _REMEMBER.match(text or "")
    if not m or "\n" in text.strip() or text.strip().endswith("?"):
        return None
    note = " ".join(m.group(1).split()).rstrip(".!")
    return note if 3 <= len(note) <= 300 else None


def _clip(text: str, limit: int) -> str:
    """Taglia a parola intera (in VABS.md restavano frasi mozzate a metà di una parola)."""
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    return (cut.rsplit(" ", 1)[0] if " " in cut else cut).rstrip(" ,;:(«") + "…"


async def summarize(router: Any, text: str) -> str | None:
    res = await router.chat([{"role": "system", "content": PROMPT}, {"role": "user", "content": text}],
                            task="fast", max_tokens=200)
    out = " ".join(re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", str(res.get("text") or "")).split()).strip().strip('"«»')
    if not out or re.fullmatch(r"[A-Z\W]{1,12}", out) or re.fullmatch(r"\W*niente\W*", out, re.I) or out.upper().startswith("NIENTE"):
        return None
    # fermato dal tetto di token = frase a metà; si vede («…») invece di sembrare una nota completa
    return _clip(out, min(300, len(out) - 1) if res.get("finish") == "length" else 300)


async def memorize(router: Any, store: Any, cwd: Path | str, data: Path | str,
                   leaks: Callable[[str], bool] = lambda s: False, can_write: Callable[[Path], bool] = lambda p: True,
                   log: Callable[[str], None] = lambda s: None) -> list[str]:
    """Riassume fino a MAX_PER_RUN chat chiuse in VABS.md. Ritorna le righe aggiunte. Mai eccezioni."""
    added: list[str] = []
    try:
        path, data = Path(cwd) / "VABS.md", Path(data)
        if not can_write(path):
            return added
        for m in pending(store, cwd, data)[:MAX_PER_RUN]:
            done = _load_done(data) or {}
            if m.id in done:            # un'altra interfaccia l'ha già presa
                continue
            done[m.id] = {"t": time.time(), "state": "in corso"}
            _save_done(data, done)
            text = _text_of(store, m.id)
            summary = None
            if len(text) >= MIN_CHARS:
                try:
                    summary = await summarize(router, text)
                except Exception as e:  # noqa: BLE001 — quota finita ecc.: si riprova alla prossima chat
                    done = _load_done(data) or {}
                    done.pop(m.id, None)
                    _save_done(data, done)
                    log(f"memoria: riassunto rimandato ({type(e).__name__})")
                    break
            if summary and leaks(summary):
                summary = None
            if summary:
                day = time.strftime("%Y-%m-%d", time.localtime(m.updated))
                title = _clip(" ".join((m.title or "chat").split()), 50)
                line = f"{day} «{title}»: {summary}"
                from . import notes   # anche nella memoria lunga (prima, così l'import iniziale non la duplica)
                notes.write_note(cwd, summary, "chat", title=title, when=m.updated)
                add_entry(path, line)
                added.append(line)
            done = _load_done(data) or {}
            done[m.id] = {"t": time.time(), "state": "fatto" if summary else "niente"}
            _save_done(data, done)
    except Exception as e:  # noqa: BLE001
        log(f"memoria: errore {type(e).__name__}")
    return added
