"""
webui.py — V.A.B.S da remoto: server web (solo libreria standard, asyncio) + app installabile (PWA) per telefono/tablet/PC.

  ./vabs.sh --web [--web-port 8765] [--dir CARTELLA]     server (di solito lo avvia il servizio systemd)
  ./vabs.sh --web-setup                                   token, tailscale serve, servizio all'avvio

Sicurezza:
- ascolta SOLO su 127.0.0.1: si raggiunge da fuori con `tailscale serve` (HTTPS valido *.ts.net, solo dentro la tua tailnet);
- accesso con token (file web_token, permessi 0600) → cookie HttpOnly/SameSite=Strict; le POST vogliono l'header X-Vabs
  (blocca i siti terzi: CSRF); login sbagliato = 1 s di attesa;
- le chiavi API non passano mai dal web (ask_secret rifiutato), le azioni pericolose chiedono conferma sul telefono come nel terminale.
"""
from __future__ import annotations

import asyncio
import contextlib
import functools
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import struct
import sys
import subprocess
import time
import zlib
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from vabs import attachments, background, devices, funnel, i18n, kinds, languages, oscompat, permits, power, push, redo, roles, safety, usage, voiceconfirm, websession
from vabs.agent import UI
from vabs.kinds import VOICE_NOTE
from vabs.results import ToolResult
from vabs.sessions import find_text, fold

STATIC = Path(__file__).resolve().parent / "web_static"
STATIC_FILES = {"index.html": "text/html; charset=utf-8", "sw.js": "text/javascript; charset=utf-8",
                "manifest.json": "application/manifest+json", "privacy.html": "text/html; charset=utf-8"}
DEFAULT_PORT = 8765
COOKIE = "vabs_s"
MAX_BODY = 64 * 1024
CONFIRM_TIMEOUT = 300
PUSH_AFTER = 8          # secondi: risposte più lente arrivano anche come notifica (il telefono può essere in tasca)
PENDING_OK = {"/api/role", "/api/events", "/api/logout", "/api/admin/login", "/api/admin/logout"}   # in attesa
FAIL_DELAY = 1.0          # attesa dopo un token sbagliato (rallenta i tentativi a caso)
LANG_MARK, CAT_MARK, MORE_MARK = b"__VABS_LANG__", b"__VABS_I18N__", b"__VABS_LANGS__"   # in index.html: lingua, catalogo e lingue aggiunte
TR_EVENTS = {"choose", "command", "confirm", "device_new", "device_ask", "error", "notice", "status", "tool_end"}
IN_USE = "questa chat è in uso altrove (terminale o lavoro in background): chiudila prima lì"
VER_MARK = b"__VABS_VER__"   # in index.html e sw.js: sostituito con la versione dei file (l'app installata si accorge degli aggiornamenti)
# intestazioni di sicurezza per ogni risposta (niente iframe altrui, niente fotocamera/posizione)
AI_EVENTS = frozenset({"text", "thinking", "old_reply"})   # eventi con testo del modello (AI Act art. 50)
SEC_HEADERS = {"X-Frame-Options": "DENY", "Cross-Origin-Opener-Policy": "same-origin",
               "Permissions-Policy": "camera=(), geolocation=(), payment=(), usb=(), microphone=(self)"}
_INLINE_SCRIPT = re.compile(rb"<script>(.*?)</script>", re.S)
PAIR_CODE_RE = re.compile(r"[A-Za-z0-9_-]{8,100}")
BOUNCE = "b"   # segno del secondo passaggio del link di collegamento (vedi bounce_page)


def _go_code() -> frozenset[str]:
    """«Continua in Code» in ogni lingua dell'app: il modello risponde in quella dell'interfaccia e può tradurre il nome del pulsante."""
    from .i18n_en import WEB
    from .i18n_web import catalog
    return frozenset(x.casefold() for x in (kinds.GO_CODE, *(c.get(kinds.GO_CODE, kinds.GO_CODE) for c in (WEB, *map(catalog, i18n.extras())))))


def bounce_page(code: str) -> bytes:
    """il link /?t=CODICE aperto da un'altra app (QR, fotocamera, messaggi) è una navigazione «cross-site»: il
    browser NON manda i cookie SameSite=Strict, quindi neanche vabs_d (il dispositivo). Prima il server creava un
    dispositivo nuovo e col Set-Cookie SOVRASCRIVEVA sul telefono il cookie del principale: il telefono diventava un
    ospite non fidato, per sempre. Ora questa pagina riapre lo stesso link dall'interno del sito (same-site): il
    browser manda i suoi cookie e il dispositivo già noto viene riconosciuto. Nessuno script (meta refresh + link),
    il codice non viene consumato qui."""
    url = f"/?t={code}&amp;{BOUNCE}=1"   # code già validato da PAIR_CODE_RE: niente caratteri da escapare
    return ("<!doctype html><html><head><meta charset=utf-8><meta name=referrer content=no-referrer>"
            f"<meta http-equiv=refresh content=\"0;url={url}\"><title>V.A.B.S</title></head>"
            f"<body><p>V.A.B.S… <a href=\"{url}\">continua</a></p></body></html>").encode()


def csp_for(body: bytes) -> str:
    """Content-Security-Policy della pagina: script SOLO dai file del server e dagli script inline di questa
    versione (hash sha256, calcolato sul testo servito); niente eval, niente risorse esterne, niente iframe."""
    import base64
    hashes = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(m).digest()).decode()}'"
                      for m in _INLINE_SCRIPT.findall(body))
    return ("default-src 'self'; script-src 'self' " + hashes + "; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; media-src 'self' blob: data:; connect-src 'self'; worker-src 'self'; "
            "manifest-src 'self'; object-src 'none'; frame-src 'none'; child-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
WEB_SKIP = {"/voice", "/copy", "/allega", "/schermo"}  # comandi del terminale che dal web non hanno senso


def static_version() -> str:
    h = hashlib.sha1(usedforsecurity=False)
    for name in sorted(STATIC_FILES):
        h.update((STATIC / name).read_bytes())
    return h.hexdigest()[:10]


def tilde(text: str, home: str | None = None) -> str:
    """«~/progetti» invece di «/home/[REDACTED_USER_1]/progetti» nelle risposte ai comandi: leggibile e senza nome utente."""
    home = home or str(Path.home())
    return re.sub(re.escape(home) + r"(?![\w.\-])", "~", text) if len(home) > 1 else text


def web_rows() -> list[tuple[str, str]]:
    from vabs.commands import CORE_ROWS, HELP_ROWS
    core = [r for r in CORE_ROWS if r[0].split()[0] not in ("/ctx", "/allow-outside", "/quit")]
    bg = [("/bg [TESTO|N|stop N]", "lavori in background: elenco · avvia · risultato · ferma (oppure «… e avvisami»)"),
          ("/spegni [MINUTI|annulla|stato]", "spegne il PC in modo pulito (default tra 1 minuto, chiede conferma) · annulla = fermalo"),
          ("/telefono", "app telefono: indirizzo, token e download dell'APK (solo admin)"),
          ("/dispositivi", "dispositivi collegati: fidati, in attesa, blocca/rimuovi (solo admin)"),
          ("/notifiche", "attiva o spegne le notifiche push di questo telefono"),
          ("/consumi", "pannello dei consumi (token, quota Claude)"),
          ("/esci-admin", "esci dalla modalità admin senza chiudere l'app"),
          ("/collega [ORE|off|stato]", "link + QR per collegare un telefono da fuori casa (link pubblico a tempo) · off = chiudilo")]
    return core + bg + [r for r in HELP_ROWS if r[0].split()[0] not in WEB_SKIP]


# comandi che nell'app hanno un pulsante. Funzionano ancora se si scrivono, ma non riempiono più l'elenco di «/» (chiesto dall'utente)
WEB_BUTTONS = {
    "Impostazioni → Modelli": ("/maintain", "/tune", "/quota", "/cervello", "/providers"),
    "Impostazioni → Collegamenti": ("/collegamenti", "/chiave", "/free"),
    "Impostazioni → Lavori": ("/jobs", "/watch"),
    "Impostazioni → Manutenzione": ("/diagnostica", "/ripara", "/autocollaudo"),
    "Impostazioni → Telefono": ("/telefono", "/dispositivi", "/collega"),
    "Impostazioni → Notifiche": ("/notifiche",),
    "il pannello delle chat": ("/new", "/clear", "/history", "/resume", "/note", "/status", "/consumi", "/spegni", "/esci-admin"),
    "sotto la casella, in Code": ("/cartella", "/mode"),
}


def web_typed() -> list[tuple[str, str]]:
    """I comandi che nell'app si possono solo scrivere: quelli senza pulsante."""
    done = {c for cs in WEB_BUTTONS.values() for c in cs}
    return [r for r in web_rows() if r[0].split()[0] not in done]


def help_text() -> str:
    return "\n".join(["**Comandi da scrivere**", *(f"`{i18n.cmd_label(c)}` — {i18n.tr(d)}" for c, d in web_typed()), "",
                      i18n.tr("**Il resto è nei pulsanti** (scritti funzionano ancora)"),
                      *(f"{i18n.tr(where)}: " + " ".join(f"`{i18n.cmd_label(c)}`" for c in cs) for where, cs in WEB_BUTTONS.items())])


def _cols(header: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group()) for m in re.finditer(r"\S+(?: \S+)*", header)]


def webify(text: str) -> str:
    """Tabelle a colonne fisse del terminale → schede leggibili sul telefono (una riga = un blocco «titolo + etichetta: valore»)."""
    lines, out, i = text.split("\n"), [], 0
    while i < len(lines):
        cols = _cols(lines[i])
        rows: list[str] = []
        j = i + 1
        while len(cols) >= 3 and j < len(lines) and lines[j].strip() and len(re.split(r"\s{2,}", lines[j].strip())) >= 2:
            rows.append(lines[j])
            j += 1
        if not rows:
            out.append(lines[i])
            i += 1
            continue
        for r in rows:
            cut, shift = [0], 0
            for k in [c[0] for c in cols[1:]]:   # un valore che sborda sposta le colonne seguenti (come nel terminale)
                k += shift
                while k < len(r) and k > 0 and r[k - 1] != " ":
                    k += 1
                shift = k - (cols[len(cut)][0])
                cut.append(min(k, len(r)))
            cells = [r[a:b].strip() for a, b in zip(cut, cut[1:] + [None])]
            body = " · ".join(f"{cols[k][1].lower()}: {v}" for k, v in enumerate(cells) if k and v)
            out.append(f"**{cells[0]}**" + (f"\n  {body}" if body else ""))
        i = j
    return "\n".join(out)


# ───────────────────────────── token e icone ─────────────────────────────
def token_path(data: Path) -> Path:
    return data / "web_token"


def ensure_token(data: Path) -> str:
    p = token_path(data)
    if p.is_file() and (t := p.read_text().strip()):
        return t
    data.mkdir(parents=True, exist_ok=True)
    t = secrets.token_urlsafe(24)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(t + "\n")
    return t


def rotate_token(data: Path) -> str:
    """token nuovo; ogni sessione nata col vecchio (app e admin, di tutti i dispositivi) smette di valere."""
    from . import websession
    data.mkdir(parents=True, exist_ok=True)
    t = secrets.token_urlsafe(24)
    p = token_path(data)
    tmp = p.with_name(p.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(t + "\n")
    os.replace(tmp, p)
    websession.revoke_all(data)
    websession.clear_pair_codes(data)   # anche i link/QR ancora validi
    return t


def session_value(token: str) -> str:
    """Solo per il server senza cartella dati (test vecchi, tutti admin): con i dati le sessioni sono lato server."""
    return hmac.new(token.encode(), b"vabs-web-session", hashlib.sha256).hexdigest()


_V_POLY = ((30, 32), (42, 32), (54, 68), (66, 32), (78, 32), (60, 82), (48, 82))   # stessa «V» di android/res/drawable/ic_launcher.xml (viewport 108)


def _in_poly(x: float, y: float) -> bool:
    inside, n = False, len(_V_POLY)
    for i in range(n):
        (x1, y1), (x2, y2) = _V_POLY[i], _V_POLY[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


_W_PTS = ((40, 77), (47, 91), (54, 80), (61, 91), (68, 77))   # «w» piccola sotto la V: distingue la PWA web dall'app Android


def _v_web(x: float, y: float) -> bool:
    """La V dell'app, rimpicciolita e alzata per far posto alla «w» (resta nella zona sicura maskable)."""
    return _in_poly(54 + (x - 54) / 0.72, 57 + (y + 6 - 57) / 0.72)


def _w_hit(x: float, y: float, r: float = 2.3) -> bool:
    for (x1, y1), (x2, y2) in zip(_W_PTS, _W_PTS[1:]):
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
        if (x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2 <= r * r:
            return True
    return False


@functools.lru_cache(maxsize=4)
def icon_png(size: int) -> bytes:
    """Icona PNG generata al volo (niente file binari nel repo): «V» azzurra con una «w» bianca sotto (= versione web),
    su fondo scuro; l'app Android ha la V grande senza «w». si calcolano solo i punti nel riquadro del disegno (V: y 33-69, w: y 74-94)."""
    k, rows, flat = 108 / size, [], bytes((8, 13, 24))
    x0, x1 = int(35 / k), min(size, int(73 / k) + 1)
    for y in range(size):
        v, w = (y + 1) * k > 32 and y * k < 70, (y + 1) * k > 73 and y * k < 95
        if not (v or w):
            rows.append(b"\0" + flat * size)
            continue
        row = bytearray(b"\0" + flat * x0)
        for x in range(x0, x1):
            pts = [((x + dx) * k, (y + dy) * k) for dx in (0.25, 0.75) for dy in (0.25, 0.75)]
            tv = sum(_v_web(px, py) for px, py in pts) / 4 if v else 0
            tw = sum(_w_hit(px, py) for px, py in pts) / 4 if w else 0
            col = [bg + (fg - bg) * tv for bg, fg in zip((8, 13, 24), (34, 211, 238))]
            col = [c + (255 - c) * tw for c in col]
            row += bytes(int(c) for c in col)
        rows.append(bytes(row) + flat * (size - x1))

    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")


def badge_png(size: int = 96) -> bytes:
    """Icona per la barra di stato di Android: SOLO la «V» come trasparenza (RGBA). Android usa il canale alfa e ignora i colori:
    un PNG pieno (come icon_png) diventa un quadrato/triangolo bianco."""
    k, rows = 108 / size, []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            pts = [((x + dx) * k, (y + dy) * k) for dx in (0.25, 0.75) for dy in (0.25, 0.75)]
            a = sum(_in_poly(px, py) for px, py in pts) / 4
            row += bytes((255, 255, 255, int(255 * a)))
        rows.append(bytes(row))

    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")


# ───────────────────────────── eventi ─────────────────────────────
class Hub:
    """Coda di eventi numerati: ogni dispositivo collegato (telefono, PC ospite, …) li legge con long-poll."""

    def __init__(self, cap: int = 3000) -> None:
        self.events: list[dict[str, Any]] = []
        self.seq = 0
        self.life = secrets.token_hex(4)   # cambia a ogni accensione: una pagina rimasta aperta capisce che i numeri sono ripartiti da zero
        self.cap = cap
        self._wake: asyncio.Event | None = None
        self.closing = False

    def _event(self) -> asyncio.Event:
        if self._wake is None:
            self._wake = asyncio.Event()
        return self._wake

    def push(self, kind: str, **kw: Any) -> None:
        if kind in TR_EVENTS:     # lingua dell'interfaccia: mai i testi del modello o dell'utente (text/thinking/user)
            kw = i18n.tr_payload(kw)
        elif isinstance(kw.get("text"), str):
            kw["text"] = i18n.raw(kw["text"])   # user, old_reply, to_code: la risposta HTTP ripassa dal catalogo
        self.seq += 1
        if kind in AI_EVENTS:
            kw["ai_generated"] = True   # marca nel dato stesso (resta con l'evento anche fuori dall'intestazione HTTP)
        self.events.append({"seq": self.seq, "type": kind, **kw})
        if len(self.events) > self.cap:
            del self.events[: len(self.events) - self.cap]
        ev, self._wake = self._event(), asyncio.Event()
        ev.set()

    def close(self) -> None:
        """il servizio sta per riavviarsi: chi aspetta riceve subito risposta e la richiesta dopo la prende quello nuovo."""
        self.closing = True
        ev, self._wake = self._event(), asyncio.Event()
        ev.set()

    def forget(self, pred: Any) -> None:
        """P1: toglie dalla coda gli eventi che rispondono a pred (la chat azzerata non deve tornare riaprendo l'app)."""
        self.events = [e for e in self.events if not pred(e)]

    def since(self, seq: int) -> list[dict[str, Any]]:
        return [e for e in self.events if e["seq"] > seq]

    async def wait(self, seq: int, timeout: float, pred: Any = None, fresh: Any = None) -> list[dict[str, Any]]:
        """pred = filtro (G9: la chat di un ospite vede solo i suoi eventi, gli altri non vedono quelli degli ospiti).
        fresh = funzione che lo ricalcola a ogni risveglio: durante l'attesa il dispositivo può diventare fidato
        (la prima risposta dopo la password andava persa) o smettere di esserlo."""
        end = time.monotonic() + timeout
        while True:
            see = fresh() if fresh else pred or (lambda e: True)
            if out := [e for e in self.since(seq) if see(e)]:
                break
            left = end - time.monotonic()
            if left <= 0 or self.closing:
                break
            ev = self._event()
            try:
                await asyncio.wait_for(ev.wait(), left)
            except asyncio.TimeoutError:
                break
        return out


def short(obj: Any, n: int = 240) -> str:
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, default=str)
    return s if len(s) <= n else s[: n - 1] + "…"


class Streamed:
    """Corpo di risposta letto a blocchi da un file aperto (download grandi, APK): il server lo chiude a fine invio."""

    def __init__(self, fh: Any, size: int) -> None:
        self.fh, self.size = fh, size


# strumenti (gratuiti, di Claude e del ponte) dopo i quali una risposta si può rigenerare: leggono e basta
ONLY_READS = frozenset({"read_file", "view_image", "analyze_video", "list_dir", "find_files", "grep", "web_search", "web_fetch", "search_notes", "list_providers", "analyze_binary",
                        "Read", "Grep", "Glob", "LS", "WebSearch", "WebFetch", "cerca_web", "leggi_pagina", "cerca_note", "quota"})
# questi dicono dopo se e come si disfa ciò che hanno fatto (ToolResult.back). Tutti gli altri: non si rifà
MAY_UNDO = frozenset({"run_bash", "remember", "schedule_job", "Bash", "ricorda", "programma_lavoro"})


class WebUI(UI):
    """Implementa l'interfaccia UI dell'agente trasformando tutto in eventi per il browser."""

    def __init__(self, hub: Hub, redact: Any = None) -> None:
        self.hub = hub
        self.redact = (lambda s: redact(tilde(s))) if redact else (lambda s: s)   # «~» anche nelle righe degli strumenti
        self.pending: dict[str, asyncio.Future[bool]] = {}
        self.permits: permits.Permits | None = None   # «non chiedermelo più», in questa chat o per sempre
        self.offers: dict[str, permits.Offer] = {}    # che cosa si può ricordare per ogni richiesta aperta: lo decide il server
        self.acted = False                   # in questo turno un modello ha fatto qualcosa che non si può disfare: rigenerare la rifarebbe
        self.wrote: list[str] = []           # file scritti in questo turno: «Rigenera» li può rimettere com'erano
        self.open: list[str] = []            # strumenti di MAY_UNDO di cui non si sa ancora com'è andata
        self.backs: list[dict[str, Any]] = []   # e come si disfa ciò che hanno fatto gli altri
        self.harmless: Any = None            # (comando) → è di sola lettura?
        self.voice_cids: set[str] = set()   # richieste che si possono confermare a voce (le decide il server)
        self.choices: dict[str, asyncio.Future[list[str]]] = {}   # scelte multiple in attesa (G9b)
        self._notify_tasks: set[Any] = set()   # notifiche ritardate in attesa
        self.deny_confirms = False       # turno chiesto dall'ingresso NORMALE (voce): nessuno può dire Sì
        self.wants_code = False          # in questo turno uno strumento è stato rifiutato perché siamo in una Chat
        self.push_data: Path | None = None   # data/ con push.json: notifiche al telefono anche ad app chiusa (G2)

    def provider(self, name: str, model: str) -> None:
        self.hub.push("provider", name=name, model=model)

    def text(self, delta: str) -> None:
        self.hub.push("text", delta=delta)

    def thinking(self, delta: str) -> None:
        self.hub.push("thinking", delta=delta)

    def reset(self) -> None:
        self.hub.push("reset")

    def rejected(self) -> None:
        self.hub.push("rejected")

    def fallback(self, source: str, reason: str) -> None:
        self.hub.push("notice", text=f"↪ {source}: {self.redact(reason)}")

    def status(self, message: str) -> None:
        self.hub.push("status", text=message)

    def notice(self, message: str) -> None:
        self.hub.push("notice", text=self.redact(message))

    def how(self, message: str) -> None:
        """Chi risponde e perché: la pagina lo mette fra i dettagli del turno («ⓘ»)."""
        self.hub.push("notice", text=self.redact(message), meta=True)

    def used(self, name: str, args: dict[str, Any] | None = None) -> None:
        name, args = name.removeprefix("mcp__vabs__"), args or {}
        if name in ("write_file", "edit_file", "Write", "Edit") and (path := str(args.get("path") or args.get("file_path") or "")):
            self.wrote.append(path)
        elif name in ONLY_READS or (name in ("run_bash", "Bash") and self.harmless is not None and self.harmless(str(args.get("command") or ""))):
            return
        elif name in MAY_UNDO:
            self.open.append(name)
        else:
            self.acted = True

    def did(self, name: str, back: dict[str, Any] | None) -> None:
        """com'è finito uno strumento di MAY_UNDO. None = non si può disfare; {} = non ha fatto niente (rifiutato)."""
        if name in self.open:
            self.open.remove(name)
        if back is None:
            self.acted = True
        elif back:
            self.backs.append(back)

    def tool_start(self, name: str, args: dict[str, Any]) -> None:
        self.used(name, args)
        self.hub.push("tool_start", name=name, args=self.redact(short(args)))

    def tool_end(self, name: str, result: ToolResult) -> None:
        self.wants_code |= result.text == kinds.DENIED
        if name in self.open:
            self.did(name, {} if result.refused else result.back)
        self.hub.push("tool_end", name=name, ok=result.ok, refused=result.refused,
                      summary=self.redact(short(result.summary or (result.text.splitlines()[0] if result.text else ""), 200)))

    def turn_end(self) -> None:
        self.hub.push("turn_end")

    # job=True: lo chiede un lavoro in background, avviato dall'admin: il divieto riguarda solo il turno a voce che è in corso adesso
    def _in_push(self, text: str) -> str:
        """in incognito la notifica dice solo che c'è una domanda: il testo (nomi di file, ricerche) resterebbe fra quelle del telefono."""
        private = self.permits is not None and str(self.permits.where()[0]).startswith(kinds.PRIVATE_ID)
        return "" if private else self.redact(text)

    async def confirm_scoped(self, title: str, detail: str, offer: permits.Offer) -> bool:
        """solo dal turno scritto dell'admin. A voce senza password si rifiuta come sempre, anche se il permesso c'è già."""
        if self.permits is None or self.deny_confirms:
            return await self.confirm(title, detail)
        had = self.permits.allowed(offer)
        if had:
            self.how(i18n.tr("permesso dato in questa chat: {0}" if had == "chat" else "permesso dato per sempre: {0}").format(i18n.tr(offer.label)))
            return True
        return await self.confirm(title, detail, offer=offer)

    async def confirm(self, title: str, detail: str, job: bool = False, offer: permits.Offer | None = None) -> bool:
        if self.deny_confirms and not job:
            self.hub.push("notice", text=f"⊘ «{title}»: a voce non posso fare questo tipo di richieste (richiede l'admin: azione non eseguita)")
            return False
        cid = secrets.token_hex(4)
        fut: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self.pending[cid] = fut
        vok = self.push_data is not None and roles.voice_confirm_enabled(self.push_data) and voiceconfirm.eligible(title, detail)
        if vok:
            self.voice_cids.add(cid)
        more = {}
        if offer is not None:
            self.offers[cid] = offer
            exact = offer.key.startswith("comando:")
            more = {"more": {"what": "" if exact else offer.label, "scopes": self.permits.scopes(offer) if self.permits is not None else ["chat"]}}
        self.hub.push("confirm", id=cid, title=title, detail=safety.shown(self.redact(detail), 4000), voice_ok=vok, **more)
        push.notify_bg(self.push_data, "V.A.B.S chiede un Sì/No", self._in_push(title), tag="confirm", urgency="high")
        try:
            return await asyncio.wait_for(fut, CONFIRM_TIMEOUT)
        except asyncio.TimeoutError:
            self.hub.push("notice", text=f"nessuna risposta in {CONFIRM_TIMEOUT // 60} minuti: azione annullata")
            return False
        finally:
            self.pending.pop(cid, None)
            self.voice_cids.discard(cid)
            self.offers.pop(cid, None)
            self.hub.push("confirm_done", id=cid)

    def offer_file(self, rels: list[str], name: str, size: int, job: bool = False) -> bool:
        """il PC propone un file; sul dispositivo compare «⬇ Scarica» (il file parte solo dal tocco). Non dall'ingresso voce."""
        if self.deny_confirms and not job:
            return False
        shown = rels[0] if len(rels) == 1 else (rels[0].rsplit("/", 1)[0] if rels and "/" in rels[0] else "")   # relativo, mai assoluto
        self.hub.push("download", id=secrets.token_hex(4), paths=list(rels), name=name, size=size, path=shown)
        return True

    def notify_me(self, text: str, seconds: int, job: bool = False) -> tuple[bool, str]:
        """notifica (Web Push + riga in chat) subito o tra `seconds` s. Non dall'ingresso voce; al massimo 10 in attesa."""
        if self.deny_confirms and not job:
            return False, "questo ingresso (voce) non può mandare notifiche: solo l'admin."
        live = [t for t in self._notify_tasks if not t.done()]
        if len(live) >= 10:
            return False, "troppe notifiche già in attesa (max 10)."
        safe = self.redact(text)

        async def _go() -> None:
            if seconds:
                await asyncio.sleep(seconds)
            self.hub.push("notice", text=f"🔔 {safe}")
            push.notify_bg(self.push_data, "V.A.B.S", safe, tag="avviso", urgency="high")
        t = asyncio.get_running_loop().create_task(_go())
        self._notify_tasks.add(t)
        t.add_done_callback(self._notify_tasks.discard)
        return True, ""

    def phone_action(self, act: dict[str, Any], job: bool = False) -> bool:
        """l'app sul telefono mostra un pulsante; l'utente lo tocca (nessuna esecuzione dal PC). Non dall'ingresso voce."""
        if self.deny_confirms and not job:
            return False
        self.hub.push("phone_action", id=secrets.token_hex(4), what=str(act.get("kind", "")),
                      **{k: self.redact(str(v)) for k, v in act.items() if k != "kind"})
        push.notify_bg(self.push_data, "V.A.B.S: azione sul telefono", self._in_push(str(act.get("label", ""))), tag="confirm", urgency="high")
        return True

    async def choose(self, title: str, options: list[tuple[str, str]], pre: list[str], job: bool = False) -> list[str] | None:
        """G9b: scelta multipla (es. dispositivi a cui mandare l'avviso di un lavoro). None = nessuna risposta."""
        if self.deny_confirms and not job:
            return None
        cid = secrets.token_hex(4)
        fut: asyncio.Future[list[str]] = asyncio.get_running_loop().create_future()
        self.choices[cid] = fut
        self.hub.push("choose", id=cid, title=title, options=[{"id": i, "label": lab, "on": i in pre} for i, lab in options])
        push.notify_bg(self.push_data, "V.A.B.S ti chiede una scelta", self._in_push(title), tag="confirm", urgency="high")
        try:
            return await asyncio.wait_for(fut, CONFIRM_TIMEOUT)
        except asyncio.TimeoutError:
            return None
        finally:
            self.choices.pop(cid, None)
            self.hub.push("confirm_done", id=cid)

    def answer_choice(self, cid: str, ids: list[str]) -> bool:
        fut = self.choices.get(cid)
        if fut is None or fut.done():
            return False
        fut.set_result([str(i) for i in ids][:60])
        return True

    def answer(self, cid: str, ok: bool, voice: bool = False, scope: str = "") -> bool:
        fut = self.pending.get(cid)
        if fut is None or fut.done():
            return False
        if ok and scope:   # vale solo ciò che il server ha offerto per QUESTA richiesta, e mai a voce
            offer = self.offers.get(cid)
            if voice or offer is None or self.permits is None or not self.permits.grant(offer, scope):
                return False
        if voice and ok and cid not in self.voice_cids:   # un «sì» a voce vale solo per le richieste idonee (un «no» sempre)
            return False
        fut.set_result(ok)
        return True

    secrets_remote = True   # /chiave dal web rifiutato SUBITO, senza il Sì/No sulla gratuità

    async def ask_secret(self, prompt: str) -> str | None:
        self.hub.push("notice", text="🔑 Le chiavi API si inseriscono solo dal PC (per sicurezza non passano dal web).")
        return None


class GuestUI(UI):
    """UI della chat ospite (G9): eventi marcati guest=id, niente nomi di modelli/provider, nessun Sì/No."""

    def __init__(self, hub: Hub, did: str, redact: Any) -> None:
        self.hub, self.did, self.redact = hub, did, redact

    def _p(self, kind: str, **kw: Any) -> None:
        self.hub.push(kind, guest=self.did, **kw)

    def text(self, delta: str) -> None:
        self._p("text", delta=delta)

    def thinking(self, delta: str) -> None:
        self._p("thinking", delta=delta)

    def reset(self) -> None:
        self._p("reset")

    def tool_start(self, name: str, args: dict[str, Any]) -> None:
        self._p("tool_start", name=name, args=self.redact(short(args)))

    def tool_end(self, name: str, result: ToolResult) -> None:
        self._p("tool_end", name=name, ok=result.ok, refused=result.refused, summary=self.redact(short(result.summary or "", 200)))

    def turn_end(self) -> None:
        self._p("turn_end")

    async def confirm(self, title: str, detail: str) -> bool:
        return False

    secrets_remote = True

    async def ask_secret(self, prompt: str) -> str | None:
        return None


GUEST_HELP = ("**ospite** (assistente IA, non una persona) — questo dispositivo non è ancora fidato: puoi chattare e cercare sul web, ma non accedere ai file "
              "del PC né alle impostazioni di V.A.B.S. Un dispositivo fidato riceve la richiesta di approvarti.\n"
              "/clear = nuova chat")


class GuestChats:
    """Chat separate per i dispositivi non fidati: agente coi soli modelli gratuiti e strumenti web (Agent(guest=True))."""
    MAX = 3

    def __init__(self, hub: Hub, make_agent: Any, redact: Any) -> None:
        self.hub, self.make_agent, self.redact = hub, make_agent, redact
        self.agents: dict[str, Any] = {}
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.guest_root: Path | None = None   # impostata da serve(): data/guest

    def busy(self, did: str) -> bool:
        t = self.tasks.get(did)
        return t is not None and not t.done()

    def stop(self, did: str) -> bool:
        if self.busy(did):
            self.tasks[did].cancel()
            return True
        return False

    def purge(self, did: str) -> None:
        """cancella DAVVERO i dati di un ospite: ferma il lavoro, toglie agente e chat dalla RAM, svuota la coda eventi."""
        t = self.tasks.pop(did, None)
        self.agents.pop(did, None)          # prima dell'annullamento: _run non scrive più eventi per un ospite rimosso
        if t is not None and not t.done():
            t.cancel()
        self.hub.forget(lambda e: e.get("guest") == did)
        if self.guest_root is not None and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", did or ""):   # via anche la cartella vuota dell'ospite
            shutil.rmtree(self.guest_root / did, ignore_errors=True)

    def send(self, did: str, text: str) -> tuple[dict[str, Any], str]:
        text = i18n.norm_command(text)
        if not text:
            return {"error": "testo vuoto"}, "400 Bad Request"
        if self.busy(did):
            return {"error": "sto già rispondendo: aspetta o premi Stop"}, "409 Conflict"
        if self.make_agent is None:
            return {"error": "chat ospite non disponibile"}, "503 Service Unavailable"
        if did not in self.agents:
            if len(self.agents) >= self.MAX:   # libera la chat ospite ferma da più tempo
                idle = [k for k in self.agents if not self.busy(k)]
                if not idle:
                    return {"error": "troppe chat ospite attive: riprova tra poco"}, "429 Too Many Requests"
                del self.agents[idle[0]]
            self.agents[did] = self.make_agent(did, GuestUI(self.hub, did, self.redact))
        self.hub.push("user", guest=did, text=text, voice=False)
        self.tasks[did] = asyncio.get_running_loop().create_task(self._run(did, text))
        return {"ok": True}, "202 Accepted"

    async def _run(self, did: str, text: str) -> None:
        a = self.agents[did]
        live = lambda: self.agents.get(did) is a   # noqa: E731 — falso dopo purge(): niente più eventi per quel dispositivo
        try:
            if text.startswith("/"):
                cmd = text.split()[0]
                if cmd in ("/clear", "/new"):
                    a.clear()
                    self.hub.forget(lambda e: e.get("guest") == did)
                    self.hub.push("cleared", guest=did)
                    out = "conversazione azzerata"
                else:
                    out = GUEST_HELP
                self.hub.push("command", guest=did, text=out)
            else:
                await a.run_turn(text)
        except asyncio.CancelledError:
            if live():
                self.hub.push("notice", guest=did, text="■ interrotto")
        except Exception:  # noqa: BLE001 — niente dettagli (nomi di modelli/provider) a un dispositivo non fidato
            if live():
                self.hub.push("error", guest=did, text="non riesco a rispondere adesso: riprova tra un minuto")
        finally:
            if live():
                self.hub.push("idle", guest=did)


# ───────────────────────────── server HTTP ─────────────────────────────
class Request:
    def __init__(self, method: str, target: str, headers: dict[str, str], body: bytes) -> None:
        u = urlsplit(target)
        self.method, self.path, self.query = method, u.path, parse_qs(u.query)
        self.headers, self.body = headers, body
        self.device = ""             # G9: id del dispositivo (dalla sessione; cookie vabs_d solo per riconoscerlo al login)
        self.extra_cookie = ""       # Set-Cookie del dispositivo da aggiungere alla risposta
        self.session: dict[str, Any] | None = None   # sessione app valida (lato server)
        self.dev_found: tuple[str, bool] | None = None   # dispositivo letto dal cookie (una volta per richiesta)
        self.unread = 0              # byte del corpo non letti perché non autorizzato

    def json(self) -> dict[str, Any]:
        try:
            d = json.loads(self.body or b"{}")
            return d if isinstance(d, dict) else {}
        except ValueError:
            return {}

    def cookie(self, name: str) -> str:
        for part in self.headers.get("cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == name:
                return v
        return ""


class WebServer:
    """Server HTTP minimale nello stesso event loop dell'agente (niente thread, niente dipendenze)."""
    sending = 0   # download in corso

    def __init__(self, token: str, ui: WebUI, hub: Hub, agent: Any = None, commands: Any = None,
                 toolbox: Any = None, router: Any = None, redact: Any = None, data: Path | None = None) -> None:
        self._token, self._tok_m = token, None
        self.sess = session_value(token)   # solo senza cartella dati (test vecchi); con i dati: new_session()
        self.data = data                  # admin.json (password admin, voce normale); None = tutti admin (test vecchi)
        ui.push_data = data
        self.admin_fails: list[float] = []
        self.ui, self.hub, self.agent, self.commands = ui, hub, agent, commands
        self.toolbox, self.router = toolbox, router
        self.redact = redact or (lambda s: s)
        self.task: asyncio.Task[None] | None = None
        self.server: asyncio.AbstractServer | None = None
        self.last = time.monotonic()      # ultima richiesta (per lo spegnimento dopo inattività)
        self.acted = self.last            # ultima cosa fatta davvero (non la pagina che chiede se ci sono novità)
        self.held = 0.0                   # fino a quando non riavviarsi (bozza, allegati o voce in corso nella pagina)
        self.wake_phrase = ""                # frase di avvio vocale (la stessa del PC): l'app la ascolta finché è aperta
        self.version = static_version()   # cambia quando cambiano i file dell'app → l'app installata si ricarica
        self.base: Path | None = None      # cartella del servizio (/cartella parte da qui)
        self._last: dict[str, tuple[str, Path]] = {}   # per tipo, la chat e la cartella da cui si è usciti l'ultima volta
        self.bg: Any = None                # background.BgManager (G3): «fai X e avvisami», /bg
        self.guests = GuestChats(hub, None, self.redact)   # G9: chat dei dispositivi non fidati (agente impostato da serve)

    @property
    def token(self) -> str:
        """Token attuale: riletto se il file cambia (rotazione dal PC con --web-token-nuovo mentre il server gira)."""
        if self.data is not None:
            p = token_path(self.data)
            try:
                m = p.stat().st_mtime_ns
                if m != self._tok_m:
                    self._tok_m = m
                    self._token = p.read_text().strip() or self._token
            except OSError:
                pass
        return self._token

    def new_session(self, did: str = "") -> str:
        """Sessione app nuova (id casuale lato server). did vuoto = si lega al primo dispositivo che la usa."""
        if self.data is None:
            return self.sess
        return websession.create(self.data, self.token, "app", did)

    def new_admin(self, did: str = "") -> str:
        """Sessione admin nuova (dopo la password). Legata al dispositivo; dura di più se è fidato."""
        trusted = bool(did) and self.data is not None and devices.is_trusted(self.data, did)
        return websession.create(self.data, self.token, "admin", did, trusted) if self.data is not None else ""

    # ── avvio ──
    async def start(self, host: str = "127.0.0.1", port: int = DEFAULT_PORT, sock: socket.socket | None = None) -> int:
        if sock is not None:     # socket passato da systemd (avvio su richiesta)
            self.server = await asyncio.start_server(self._client, sock=sock)
        else:
            self.server = await asyncio.start_server(self._client, host, port)
        return self.server.sockets[0].getsockname()[1]

    def working(self) -> bool:
        from . import web_tools
        return bool(self.busy() or self.ui.pending or self.sending or web_tools.running(self) or (self.bg is not None and self.bg.running()))

    def idle_for(self) -> float:
        return 0.0 if self.working() else time.monotonic() - self.last   # mai spegnersi con un lavoro (anche in background) a metà

    async def serve_forever(self) -> None:
        assert self.server is not None
        async with self.server:
            await self.server.serve_forever()

    # ── protocollo ──
    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            req = await asyncio.wait_for(self._read(reader), 15)
            if req is None:
                return
            status, headers, body = await self.handle(req)
            head = f"HTTP/1.1 {status}\r\nContent-Length: {body.size if isinstance(body, Streamed) else len(body)}\r\nConnection: close\r\n" \
                   "X-Content-Type-Options: nosniff\r\nReferrer-Policy: no-referrer\r\n"
            head += "".join(f"{k}: {v}\r\n" for k, v in SEC_HEADERS.items() if k not in headers)
            head += "".join(f"{k}: {v}\r\n" for k, v in headers.items())
            for c in filter(None, req.extra_cookie.split("\n")):   # più cookie: uno per riga
                head += f"Set-Cookie: {c}\r\n"
            if isinstance(body, Streamed):   # a blocchi dal file, mai tutto in memoria
                writer.write(head.encode() + b"\r\n")
                self.sending += 1   # un download in corso è lavoro: niente spegnimento né riavvio a metà
                try:
                    while chunk := await asyncio.to_thread(body.fh.read, 1 << 16):
                        writer.write(chunk)
                        await writer.drain()
                finally:
                    self.sending -= 1
                    self.last = self.acted = time.monotonic()
                    body.fh.close()
            else:
                writer.write(head.encode() + b"\r\n" + body)
                await writer.drain()
            if req.unread:   # corpo rifiutato: si scarta a blocchi, così il client riceve la risposta
                await asyncio.wait_for(self._discard(reader, req.unread), 15)
        except (asyncio.TimeoutError, ConnectionError, asyncio.IncompleteReadError, ValueError):
            pass
        finally:
            try:
                writer.close()
            except Exception:  # noqa: BLE001
                pass

    @staticmethod
    async def _discard(reader: asyncio.StreamReader, n: int) -> None:
        while n > 0 and (chunk := await reader.read(min(n, 1 << 16))):
            n -= len(chunk)

    def _may_upload(self, req: Request) -> bool:
        """dagli soli header, stesse condizioni di /api/upload in handle: senza, i 10 MB non si leggono.
        Non registra dispositivi e non consuma vecchi cookie."""
        if self.data is None or req.headers.get("x-vabs") != "1":
            return False
        if funnel.from_internet(req.headers) and not funnel.is_on(self.data):
            return False
        try:
            if not self.authed(req):
                return False
            req.device = (req.session or {}).get("did") or devices.parse_cookie(self.data, req.cookie(devices.COOKIE))
            return bool(req.device) and not devices.is_blocked(self.data, req.device) and self.is_admin(req)
        except devices.DevicesError:
            return False
        finally:
            req.device, req.session = "", None

    async def _read(self, reader: asyncio.StreamReader) -> Request | None:
        raw = await reader.readuntil(b"\r\n\r\n")
        if len(raw) > 16 * 1024:
            return None
        lines = raw.decode("latin-1").split("\r\n")
        parts = lines[0].split(" ")
        if len(parts) < 2:
            return None
        headers = {}
        for ln in lines[1:]:
            k, _, v = ln.partition(":")
            if k:
                headers[k.strip().lower()] = v.strip()
        n = int(headers.get("content-length", "0") or 0)
        req = Request(parts[0].upper(), parts[1], headers, b"")
        upload = req.method == "POST" and req.path == "/api/upload"
        if n > (attachments.MAX_BYTES if upload else MAX_BODY):
            return None
        if n > 0 and upload and not self._may_upload(req):   # prima l'autenticazione, poi il corpo
            req.unread = n
        elif n:
            req.body = await reader.readexactly(n)
        return req

    def _wake(self) -> str:
        """Frase di avvio per l'app: letta a ogni richiesta, così segue /lingua senza riavviare il server."""
        if self.wake_phrase and self.data is not None:
            from vabs import wakeword
            return wakeword.phrase_for(wakeword.load_conf(self.data))
        return self.wake_phrase

    @staticmethod
    def _json(obj: Any, status: str = "200 OK") -> tuple[str, dict[str, str], bytes]:
        return status, {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"}, \
            json.dumps(i18n.tr_payload(obj), ensure_ascii=False).encode()

    def authed(self, req: Request) -> bool:
        if self.data is None:
            return devices.same(req.cookie(COOKIE), self.sess)
        if req.session is None:
            req.session = websession.check(self.data, self.token, req.cookie(COOKIE), "app")
        return req.session is not None

    def logged(self, req: Request) -> bool:
        """Password admin data (sessione admin lato server) — da sola NON basta: serve anche un dispositivo
        fidato (G9). La sessione vale solo sul dispositivo che l'ha aperta, fino a logout/revoca/scadenza
        (VABS_ADMIN_HOURS; VABS_TRUST_DAYS se il dispositivo è fidato): la fiducia non è più admin per sempre."""
        if self.data is None:
            return True
        if not req.device or not roles.has_password(self.data):
            return False
        sid = req.cookie(roles.ADMIN_COOKIE)
        rec = websession.check(self.data, self.token, sid, "admin")
        if rec is None:
            return False
        if not rec.get("did"):
            websession.bind(self.data, sid, req.device)
            return True
        return rec["did"] == req.device

    def trusted(self, req: Request) -> bool:
        return self.data is None or devices.is_trusted(self.data, req.device)

    def is_admin(self, req: Request) -> bool:
        """Admin completo = password + dispositivo fidato."""
        return self.logged(req) and self.trusted(req)

    def is_guest(self, req: Request) -> bool:
        """Dispositivo NON fidato entrato con la password (o con l'ingresso voce acceso): chat ospite separata."""
        return (self.data is not None and not self.trusted(req)
                and (self.logged(req) or roles.voice_enabled(self.data)))

    def role(self, req: Request) -> dict[str, Any]:
        d = self.data
        dev = devices.get(d, req.device) if d is not None else None
        return {"admin": self.is_admin(req), "admin_set": d is None or roles.has_password(d),
                "voice": d is not None and (roles.voice_enabled(d) or self.is_admin(req)),
                "voice_on": d is not None and roles.voice_enabled(d),
                "voice_confirm": d is not None and self.is_admin(req) and roles.voice_confirm_enabled(d), "trusted": self.trusted(req),
                "guest": self.is_guest(req), "logged": self.logged(req), "pending": self.pending(req),
                "device": {"id": req.device, "name": dev.get("name", ""), "primary": bool(dev.get("primary"))} if dev else None}

    def pending(self, req: Request) -> bool:
        """col link pubblico, un dispositivo da internet non fidato e non ancora lasciato entrare aspetta il principale."""
        return (self.data is not None and bool(req.device) and funnel.from_internet(req.headers)
                and not devices.is_admitted(self.data, req.device))

    def _device_of(self, req: Request) -> tuple[str, bool]:
        """Dispositivo della richiesta: quello della sessione se c'è (cancellare o cambiare il cookie vabs_d non lo
        cambia); altrimenti dal cookie firmato col segreto locale (o, una volta, dal vecchio cookie).
        il risultato vale per tutta la richiesta: il vecchio cookie si consuma una volta sola (prima il QR e
        /api/login lo consumavano e, alla seconda ricerca, creavano un dispositivo nuovo e non fidato)."""
        raw = req.cookie(devices.COOKIE)
        bound = (req.session or {}).get("did", "")
        if bound:
            return bound, devices.parse_cookie(self.data, raw) != bound
        if getattr(req, "dev_found", None) is None:
            did = devices.parse_cookie(self.data, raw)
            # il vecchio cookie è firmato col token (noto anche agli ospiti): dal link pubblico non vale
            old = "" if did else devices.parse_legacy(self.data, self.token, raw, internet=funnel.from_internet(req.headers))
            req.dev_found = (did, False) if did else (old, True)
            if old and not devices.is_blocked(self.data, old):
                req.legacy_used = req.dev_found[0]   # si avvisa il principale (_identify)
        return req.dev_found

    def _identify(self, req: Request) -> None:
        """G9: riconosce il dispositivo, lo registra, fa scattare la richiesta di approvazione."""
        if self.data is None:
            return
        did, reissue = self._device_of(req)
        did2, new = devices.touch(self.data, did, req.headers.get("user-agent", ""))
        if did2 != did or reissue:
            req.extra_cookie = (f"{devices.COOKIE}={devices.cookie_value(self.data, did2)}; Path=/; HttpOnly; SameSite=Strict; "
                                f"Max-Age={devices.DAYS * 86400}{self._secure(req)}")
        if req.session is not None and not req.session.get("did"):
            websession.bind(self.data, req.cookie(COOKIE), did2)
            req.session["did"] = did2
        req.device = did2
        if getattr(req, "legacy_used", "") == did2:   # un vecchio cookie è stato usato (una volta sola)
            name = (devices.get(self.data, did2) or {}).get("name", did2[:6])
            msg = f"🔑 «{name}» è rientrato col vecchio cookie (passaggio unico dopo l'aggiornamento). Se non eri tu: Blocca."
            self.hub.push("notice", text=msg)
            push.notify_bg(self.data, "Vecchio cookie usato", msg, tag="legacy", urgency="high")
        if devices.is_blocked(self.data, did2):
            req.blocked = True
            return
        if new and not self.logged(req):
            self.notify_new(did2, funnel.from_internet(req.headers))
        if not self.logged(req) or devices.is_trusted(self.data, did2):
            return
        if devices.bootstrap(self.data, did2):   # primo dispositivo con la password: il telefono principale
            websession.extend_admin(self.data, did2, True)
            self.hub.push("notice", text="📱 questo dispositivo è ora quello PRINCIPALE e fidato: approverà i nuovi dispositivi")
            return
        if devices.should_ask(self.data, did2):
            self.ask_trust(did2)

    def notify_new(self, did: str, internet: bool) -> None:
        """un dispositivo NUOVO ha aperto il link (senza password) → avviso al telefono principale.
        Al massimo 5 avvisi ogni 10 minuti (chi ha il link non può riempire il telefono di notifiche)."""
        now = time.monotonic()
        self.new_notes = [t for t in getattr(self, "new_notes", []) if now - t < 600]
        if len(self.new_notes) >= 5:
            return
        self.new_notes.append(now)
        dev = devices.get(self.data, did) or {}
        where = "da INTERNET (link pubblico)" if internet else "dalla tailnet"
        what = ("ASPETTA che tu lo lasci entrare" if internet else
                "senza password " + ("può solo usare la chat vocale ospite" if roles.voice_enabled(self.data) else "non usa nulla"))
        text = (f"«{dev.get('name', 'dispositivo')}» ({dev.get('kind', '')}) ha aperto il link {where}: {what}"
                ". Non sei tu? Tocca ⛔ Blocca")
        self.hub.push("device_new", id=did, text=text, public=funnel.is_on(self.data))
        push.notify_bg(self.data, "Nuovo collegamento", text, tag="device-new", url=f"/#nuovo-{did}", urgency="high")

    def ask_trust(self, did: str) -> None:
        dev = devices.get(self.data, did) or {}
        name = dev.get("name", "dispositivo")
        self.hub.push("device_ask", id=did, name=name, dkind=dev.get("kind", ""))
        push.notify_bg(self.data, "Nuovo dispositivo", f"«{name}» ({dev.get('kind', '')}) chiede di entrare: lo aggiungo ai fidati?",
                       tag="device", url="/#dispositivi", urgency="high")

    def _events_pred(self, req: Request) -> Any:
        if self.data is None or self.trusted(req):
            return lambda e: "guest" not in e
        did = req.device
        return lambda e: e.get("guest") == did

    @staticmethod
    def _secure(req: Request) -> str:
        return "; Secure" if (req.headers.get("x-forwarded-proto") == "https" or "tailscale-user-login" in req.headers
                              or funnel.HEADER in req.headers) else ""   # anche dal link pubblico (Funnel, HTTPS)

    APK_MAX = 150 * 1024 * 1024   # un APK più grande non è la nostra app

    def _telefono(self, download: bool) -> tuple[str, dict[str, str], bytes]:
        """l'app Android la compila l'utente sul proprio PC (android/build.sh → <dati>/android/vabs.apk).
        Qui solo informazioni e download, SOLO admin; nessuna firma né distribuzione nostra."""
        apk = (self.data / "android" / "vabs.apk") if self.data is not None else None
        ok = bool(apk and apk.is_file() and 0 < apk.stat().st_size <= self.APK_MAX)
        if not download:
            info: dict[str, Any] = {"apk": ok, "build": "./android/build.sh"}
            if ok and apk is not None:
                info["size"] = apk.stat().st_size
                h = hashlib.sha256()
                with open(apk, "rb") as f_:
                    while chunk := f_.read(1 << 20):
                        h.update(chunk)
                info["sha256"] = h.hexdigest()
            return self._json(info)
        if not ok or apk is None:
            return self._json({"error": "app non ancora compilata: ./android/build.sh"}, "404 Not Found")
        return "200 OK", {"Content-Type": "application/vnd.android.package-archive", "Cache-Control": "no-store",
                          "Content-Disposition": 'attachment; filename="vabs.apk"'}, Streamed(open(apk, "rb"), apk.stat().st_size)

    CHATS_PAGE, CHATS_FOUND = 80, 50

    def _chats(self, req: Request | None = None) -> dict[str, Any]:
        """/263: le chat salvate, dalla più recente, a pagine (?n=) o cercate (?q=, titolo, cartella e testo).
        Fuori le deleghe di Claude alla squadra e le chat vuote."""
        store = getattr(self.commands, "store", None)
        if store is None:
            return {"error": "cronologia non disponibile"}
        arg = lambda k: ((req.query.get(k) if req else None) or [""])[0]   # noqa: E731
        want = fold(" ".join(arg("q")[:80].split()))
        n = max(int(arg("n")), self.CHATS_PAGE) if arg("n").isdigit() and len(arg("n")) < 6 else self.CHATS_PAGE
        only = arg("kind") if arg("kind") in kinds.KINDS and not want else None   # la ricerca guarda in tutte e due
        jobs = getattr(self.commands, "jobs", None)
        me = getattr(getattr(self.agent, "session", None), "id", "")
        cwd = Path(getattr(self.agent, "cwd", None) or Path.cwd())
        rows = [(m, st) for m, st in store.list(jobs.names() if jobs else frozenset(), limit=100_000)
                if m.origin != "claude" and (m.messages or m.id == me) and only in (None, kinds.kind_of(m))]
        total, hits, may, more = len(rows), {}, {}, False
        if want:
            found = []
            for m, st in rows:
                if want not in fold(self.redact(m.title)) and want not in fold(Path(m.cwd).name):
                    hits[m.id] = self._find_in(store, m.id, want)
                    if hits[m.id] is None:
                        continue
                if more := len(found) == self.CHATS_FOUND:   # fermarsi senza dirlo faceva credere che le altre non ci fossero
                    break
                found.append((m, st))
            rows, total = found, len(found)
        else:
            rows = rows[:n] + [r for r in rows[n:] if r[0].id == me]   # quella aperta c'è sempre
        for m, _ in rows:
            if m.cwd not in may:
                may[m.cwd] = Path(m.cwd) != cwd and self.may_go(m.cwd)
        return {"total": total, **({"more": True} if more else {}), "chats": [
            {"id": m.id, "kind": kinds.kind_of(m), "title": i18n.raw(self.redact(m.title or "(senza titolo)")[:120]), "updated": m.updated, "messages": m.messages,
             "state": st, "folder": i18n.raw(Path(m.cwd).name or m.cwd), "here": Path(m.cwd) == cwd, "go": may[m.cwd],
             "current": m.id == me, "open": st == "attiva" and m.id != me, "hit": [i18n.raw(x) for x in hits.get(m.id) or []]}
            for m, st in rows]}

    def _find_in(self, store: Any, sid: str, want: str) -> list[str] | None:
        """punto del testo che contiene `want`. Vale solo se c'è anche DOPO il filtro: un segreto non si trova cercandolo."""
        for _, text in store.transcript(sid):
            if find_text(text, want) and (hit := find_text(self.redact(text), want)):
                return hit
        return None

    def _elsewhere(self, key: str) -> bool:
        """la chat indicata è aperta da qualcun altro (altro processo o lavoro in background)? Due agenti sulla stessa chat la rovinano."""
        store = getattr(self.commands, "store", None)
        meta = store.find(key or "ultima", self._kind()) if store is not None else None
        return meta is not None and meta.id != self._chat_id() and store.live_pid(meta.id) is not None

    # ── Chat e Code ──
    def _kind(self) -> str:
        return getattr(self.agent, "kind", kinds.CODE)

    def _moved(self, was: Any, cwd: Any = "", private: Any = None) -> dict[str, Any] | None:
        """l'agente è uno solo e un altro dispositivo può averlo spostato: ciò che era per una Chat non parte in Code (lì ci sono i comandi).
        né ciò che era per un progetto parte in un altro."""
        now, here = self._kind(), str(getattr(self.agent, "cwd", "") or "")
        secret = bool(getattr(self.agent, "private", False))
        if was == now == kinds.CHAT and isinstance(private, bool) and private != secret:   # mai salvare ciò che era per l'incognito
            return {"error": "la chat in incognito è finita: questo messaggio non è partito. Se premi ancora Invia va in una chat normale, che si salva" if private
                    else "ora qui c'è una chat in incognito (aperta da un altro dispositivo): premi ancora Invia per mandarlo lì, o apri una chat nuova",
                    "kind": now, "cwd": here, **self._set_now()}
        if was not in kinds.KINDS or (was == now and (not cwd or not isinstance(cwd, str) or cwd == here)):
            return None
        at = {"kind": now, "cwd": here, **self._set_now()}   # come state(): la pagina si riallinea subito
        if was == now:
            return {"error": self.redact(tilde(f"questo messaggio era per la cartella {cwd}, ma ora V.A.B.S è in {here} (l'ha cambiata un altro dispositivo): premi ancora Invia per mandarlo qui")), **at}
        a, b = was.capitalize(), now.capitalize()
        return {"error": f"questo messaggio era per {a}, ma ora V.A.B.S è in {b} (l'ha cambiato un altro dispositivo): premi ancora Invia per mandarlo qui, o torna in {a}", **at}

    def _kind_info(self) -> dict[str, Any]:
        """Dove siamo e, per Code, le cartelle fra cui scegliere."""
        from . import web_folders
        here = Path(getattr(self.agent, "cwd", None) or Path.cwd())
        rows = web_folders.choices(self.base, self.data) if self.base is not None and self.data is not None else []
        return {"kind": self._kind(), **self._set_now(), "folder": tilde(str(here)), "cwd": str(here),
                "folders": [{"name": p.name, "path": tilde(str(p)), "here": p == here} for p in rows]}

    def _switch(self, kind: str, folder: Path | None = None) -> str:
        """Passa a Chat o a Code con una conversazione vuota: tipo, cartella e cervello insieme. '' = fatto, altrimenti il motivo e nulla
        è cambiato. `folder` = cartella voluta in Code (se l'app può usarla); in Chat è sempre la sua."""
        if self.base is None or self.data is None or self.commands is None:
            return "comando non disponibile"
        if self.bg is not None and self.bg.running():
            return "ci sono lavori in background nella cartella attuale: aspetta che finiscano o fermali (/bg)"
        a = self.agent
        left = (a.kind, (self._chat_id(), Path(a.cwd)))
        try:
            if kind == kinds.CHAT:
                to = kinds.chat_dir(self.base)
            else:
                back = a.cwd if a.kind == kind else self._last.get(kind, ("", self.base))[1]
                to = next((p for p in (folder, back) if p is not None and self.may_go(p)), self.base)
            a.set_kind(kind, to)
        except (OSError, ValueError) as e:
            return f"la cartella non si può aprire: {self.redact(tilde(str(e)))[:200]}"
        self._last[left[0]] = left[1]
        self.commands.workdir = a.cwd
        try:
            (self.data / "web_kind").write_text(kind, encoding="utf-8")
        except OSError:   # serve solo a ritrovare il tipo dopo un riavvio
            pass
        return ""

    def set_think(self, level: str) -> None:
        """quanto pensare prima di rispondere, scelto sopra la casella. Resta anche dopo un riavvio del servizio."""
        self.agent.think = level
        if self.data is not None:
            (self.data / "web_think").write_text(level, encoding="utf-8")

    def set_web(self, when: str) -> None:
        """ricerca sul web: decide V.A.B.S, sempre o mai. Come il pensiero, resta anche dopo un riavvio."""
        self.toolbox.web = when
        if self.data is not None:
            (self.data / "web_search").write_text(when, encoding="utf-8")

    def _set_now(self) -> dict[str, Any]:
        """Le scelte sopra la casella, per tutte le pagine aperte."""
        mode, p = getattr(self.toolbox, "setup", ""), self.ui.permits
        return {"mode": "custom" if mode == "normal" and p is not None and p.custom else mode, "think": getattr(self.agent, "think", ""), "web": getattr(self.toolbox, "web", ""),
                "private": bool(getattr(self.agent, "private", False)), "private_local": kinds.private_local(self.data)}

    def set_setup(self, name: str) -> None:
        """quando chiedere Sì/No. «Personalizzato» = decide l'utente voce per voce, e resta dopo un riavvio."""
        if self.toolbox is None or name not in permits.SETUPS or (name == "custom" and self.ui.permits is None):
            raise ValueError("impostazione sconosciuta")
        self.toolbox.setup = "normal" if name == "custom" else name
        if self.ui.permits is not None:
            self.ui.permits.setup(name)

    def _drop_private(self) -> None:
        """allegati di una chat in incognito rimasti perché il PC o il servizio si sono spenti a metà."""
        try:
            home = kinds.chat_dir(self.base) / attachments.DIR_NAME
            if home.is_symlink():
                return
            for d in home.glob(kinds.PRIVATE_ID + "*"):
                if d.is_dir() and not d.is_symlink():
                    shutil.rmtree(d, ignore_errors=True)
        except (OSError, ValueError, TypeError):
            pass

    def back_to_kind(self) -> None:
        """Il servizio si spegne da fermo e riparte alla prima richiesta: una pagina rimasta aperta su una Chat non deve ritrovarsi in Code."""
        self._drop_private()
        try:
            f = self.data / "web_think" if self.data is not None else None
            if f is not None and f.is_file() and self.agent is not None:
                from .agent import THINK_ROOM
                self.agent.think = lv if (lv := f.read_text(encoding="utf-8").strip()) in THINK_ROOM else ""
            f = self.data / "web_search" if self.data is not None else None
            if f is not None and f.is_file():
                from .webtools import CHOICES
                self.toolbox.web = w if (w := f.read_text(encoding="utf-8").strip()) in CHOICES else ""
            f = self.data / "web_kind" if self.data is not None else None
            store = getattr(self.commands, "store", None)
            if f is not None and f.is_file():
                was = f.read_text(encoding="utf-8")
            else:   # chi non ha mai scelto e non ha ancora nessuna conversazione parte da Chat; chi usava già V.A.B.S resta in Code
                was = kinds.CHAT if f is not None and store is not None and not store.list(limit=1) else ""
        except (OSError, ValueError):
            return
        if was == kinds.CHAT:
            self._switch(kinds.CHAT)

    def _set_kind(self, body: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """POST /api/kind {"kind", "new"}: torna all'ultima chat di quel tipo (di questa sessione del servizio) o ne apre una nuova.
        Tutto nel ciclo principale, senza attese: nessun messaggio può partire nel mezzo."""
        kind, new, private = body.get("kind"), body.get("new") is True, body.get("private") is True
        if kind not in kinds.KINDS:
            return {"error": "tipo di chat sconosciuto"}, "400 Bad Request"
        if private and (kind != kinds.CHAT or not new):
            return {"error": "l'incognito c'è solo nelle Chat nuove"}, "400 Bad Request"
        if self.busy():
            return {"error": "sto già rispondendo: aspetta o premi Stop"}, "409 Conflict"
        if kind != self._kind() or new:
            store = self.commands.store
            sid = "" if new else self._last.get(kind, ("",))[0]
            found = store.load(sid) if store.get(sid) and not store.live_pid(sid) else None
            if kind == self._kind():   # chat nuova dove si è già, come /new (anche con un lavoro in background)
                self.agent.clear(private)
            elif why := self._switch(kind):
                return {"error": why}, "409 Conflict"
            elif private:
                self.agent.clear(True)
            if found and kinds.kind_of(found[0]) == kind:
                self.agent.restore(*found)
            self._show_resumed()
            if found and Path(found[0].cwd) != self.agent.cwd:   # come /resume
                self.hub.push("command", text=self.redact(tilde(f"⚠ la chat era nella cartella {found[0].cwd}, ora sei in {self.agent.cwd}")))
        out = {"ok": True, **self._kind_info()}
        if kind == kinds.CODE and new and isinstance(body.get("files"), list):
            out["files"] = self._bring(body["files"])
        return out, "200 OK"

    def _bring(self, rels: list[Any]) -> list[dict[str, Any]]:
        """«Continua in Code» porta con sé gli allegati della richiesta: copiati fra quelli della chat nuova. Solo file della cartella allegati delle Chat."""
        out: list[dict[str, Any]] = []
        try:
            home = kinds.chat_dir(self.base)
        except (OSError, ValueError):
            return out
        for rel in [r for r in rels[:20] if isinstance(r, str)]:
            try:
                src = Path(os.path.realpath(home / rel))
                if not src.is_relative_to(home / attachments.DIR_NAME):
                    continue
                ok, res = attachments.copy_file(Path(self.agent.cwd), src, self._chat_id())
                if ok:
                    out.append({"path": res, "name": src.name, "size": src.stat().st_size})
            except (OSError, ValueError):   # percorso impossibile o file sparito: la pagina dice quale manca
                continue
        return out

    def _cross(self, key: str) -> str:
        """/resume di una chat dell'altro tipo: prima si passa di là. Solo se si legge davvero, o si resterebbe di là con una chat vuota."""
        store = getattr(self.commands, "store", None)
        found = store.load(key or "ultima", self._kind()) if store is not None else None
        if found is None or kinds.kind_of(found[0]) == self._kind():
            return ""
        return self._switch(kinds.kind_of(found[0]), Path(found[0].cwd))

    def _offer_code(self) -> None:
        """L'ultima risposta di una Chat rimanda a Code → la pagina mostra il pulsante, con la richiesta da riscrivere lì."""
        rows = list(getattr(self.agent, "transcript", None) or [])
        if self._kind() != kinds.CHAT or not rows or getattr(self.agent, "private", False):   # in incognito niente va altrove da un pulsante
            return
        ask = next((text for role, text in reversed(rows) if role == "user"), "")
        said = rows[-1][1] if rows[-1][0] == "assistant" else ""
        if self.ui.wants_code or any(x in said.casefold() for x in _go_code()):
            self.hub.push("to_code", text=ask)

    def _chat_edit(self, what: str, body: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """rinomina o elimina UNA chat (id esatto). Quella aperta si chiude prima, altrimenti il prossimo salvataggio la ricrea."""
        store = getattr(self.commands, "store", None)
        meta = store.get(body.get("id")) if store is not None else None
        if meta is None or meta.origin == "claude":
            return {"error": "chat non trovata"}, "404 Not Found"
        cur = getattr(self.agent, "session", None)
        mine = cur is not None and cur.id == meta.id
        if not mine and store.live_pid(meta.id):
            return {"error": IN_USE}, "409 Conflict"
        if what == "rename":
            clean = "".join(c for c in str(body.get("title") or "") if c.isprintable() or c.isspace() or c == "\u200d")   # via controlli e testo capovolto
            title = " ".join(clean.split())[:120].strip()
            if not title:
                return {"error": "il titolo non può essere vuoto"}, "400 Bad Request"
            if mine:
                cur.title = title   # o il prossimo salvataggio rimette quello vecchio
            store.rename(meta.id, title)
            return {"ok": True, "title": i18n.raw(self.redact(title))}, "200 OK"
        if mine:
            if self.busy():
                return {"error": "sto già rispondendo: aspetta o premi Stop"}, "409 Conflict"
            self.agent.clear()
            self.hub.forget(lambda e: "guest" not in e)
            self.hub.push("cleared")
        if store.delete(meta.id):
            self._drop_memos([meta])
        return {"ok": True}, "200 OK"

    def _drop_memos(self, gone: list[Any]) -> None:
        """con la chat va via anche il suo riassunto."""
        from . import memory
        if self.data is not None and gone:
            memory.drop_chats(self.data, self.commands.store, gone)
        if self.ui.permits is not None:
            self.ui.permits.drop({m.id for m in gone})

    def _chats_clear(self, body: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """elimina tutte le chat, o solo quelle di un tipo (Impostazioni → Chat salvate). Le chat a voce stanno nel tipo in cui sono nate.
        Restano quelle in uso altrove (terminale, lavori in background): si dice quante. Nel ciclo principale, come _chat_edit."""
        store, kind = getattr(self.commands, "store", None), body.get("kind")
        if store is None or kind not in (*kinds.KINDS, "all"):
            return {"error": "tipo di chat sconosciuto"}, "400 Bad Request"
        if self.busy():
            return {"error": "sto già rispondendo: aspetta o premi Stop"}, "409 Conflict"
        metas = [m for m in store._metas() if kind in ("all", kinds.kind_of(m))]
        if any(m.id == self._chat_id() for m in metas):   # quella aperta si chiude prima, o il prossimo salvataggio la ricrea
            self.agent.clear()
            self.hub.forget(lambda e: "guest" not in e)
            self.hub.push("cleared")
        gone, kept, via = 0, 0, []
        for m in metas:
            seen = m.origin != "claude" and bool(m.messages)   # le deleghe di Claude e le vuote non si vedono: via anche loro, senza contarle
            if store.live_pid(m.id):
                kept += seen
            elif store.delete(m.id):
                gone += seen
                via.append(m)
        self._drop_memos(via)
        if kind == "all":
            store.drop_loose()
        return {"ok": True, "gone": gone, "kept": kept, **self._chats_count()}, "200 OK"

    def _chats_count(self) -> dict[str, int]:
        store = getattr(self.commands, "store", None)
        rows = [kinds.kind_of(m) for m in store._metas() if m.origin != "claude" and m.messages] if store is not None else []
        return {k: rows.count(k) for k in kinds.KINDS}

    def _diff(self) -> dict[str, Any]:
        """modifiche dell'ultima richiesta. I file di .agentignore non si mostrano; i segreti passano dal filtro."""
        from . import undo
        from .agentignore import AgentIgnore
        if not undo.enabled():
            return {"error": "istantanee spente (VABS_UNDO=off) o git non installato"}
        root = Path(getattr(self.agent, "cwd", None) or Path.cwd())
        ign = AgentIgnore(root)
        try:
            d = undo.diff_last(root, ign.is_ignored, redact=self.redact)
        except Exception as e:  # noqa: BLE001 — git occupato, cartella troppo grande…
            return {"error": f"modifiche non leggibili: {self.redact(str(e))[:200]}"}
        d["request"] = self.redact(d["request"])[:200]
        return {"project": root.name, **d}

    def _show_resumed(self) -> None:
        """ripresa una chat, la pagina mostra i suoi ultimi messaggi al posto di quelli della chat di prima."""
        self.hub.forget(lambda e: "guest" not in e)
        self.hub.push("cleared")
        rows = list(getattr(self.agent, "transcript", None) or [])
        if len(rows) > 40:
            self.hub.push("notice", text=f"… {len(rows) - 40} messaggi più vecchi non mostrati")
        for role, text in rows[-40:]:
            self.hub.push("user" if role == "user" else "old_reply", text=self.redact(str(text))[:20000])
        if rows and getattr(self.agent, "redo_ok", False):
            self.hub.push("can_redo")
        self.ui.wants_code = False
        self._offer_code()

    def _notes(self, req: Request) -> dict[str, Any]:
        from . import notes
        v = notes.vault_dir()
        if v is None:
            return {"error": "memoria lunga spenta (VABS_NOTES=off)"}
        cwd = Path(getattr(self.agent, "cwd", None) or Path.cwd())
        if req.method == "POST":
            body = req.json()
            text = " ".join(str(body.get("text", "")).split()) if not body.get("id") else str(body.get("text", ""))
            if body.get("id") and body.get("delete") is True:
                if not notes.delete_note(str(body["id"])):
                    return {"error": "nota non trovata"}
            elif not text.strip() or len(text) > notes.MAX_NOTE:
                return {"error": f"testo vuoto o oltre {notes.MAX_NOTE} caratteri"}
            elif body.get("id"):
                if not notes.update_note(str(body["id"]), text):
                    return {"error": "nota non trovata"}
            elif notes.write_note(cwd, text, "nota") is None:
                return {"error": "nota non salvata"}
        q = (req.query.get("q") or [""])[0].strip()
        every = (req.query.get("all") or [""])[0] == "1"
        where = None if every else cwd
        rows = [(p, b) for p, _, b in notes.search(q, where, 30)] if q else notes.recent(where, 40)
        return {"vault": str(v), "project": cwd.name, "notes": [
            {"id": notes.note_id(p), "title": p.stem, "project": p.parent.name if p.parent != v else "",
             "text": b[:notes.MAX_NOTE]} for p, b in rows]}

    async def _admin_login(self, req: Request) -> tuple[str, dict[str, str], bytes]:
        if self.data is None or not roles.has_password(self.data):
            return self._json({"error": "password admin non impostata: sul PC ./vabs.sh --admin-password"}, "409 Conflict")
        now = time.monotonic()
        # 5 tentativi in 5 minuti PER DISPOSITIVO; in più un tetto di 20 per tutti i dispositivi NON fidati
        # (cambiare cookie non moltiplica i tentativi). Prima il tetto era unico: un ospite col token, sbagliando 5
        # volte, bloccava anche la password del telefono principale.
        dev = req.device or ""
        trusted = bool(dev) and devices.is_trusted(self.data, dev)
        self.admin_fails = [t for t in self.admin_fails if now - t < 300]
        fails_dev = getattr(self, "admin_fails_dev", {})
        self.admin_fails_dev = {k: kept for k, v in fails_dev.items() if (kept := [t for t in v if now - t < 300])}
        mine = self.admin_fails_dev.setdefault(dev, [])
        if len(mine) >= 5 or (not trusted and len(self.admin_fails) >= 20):
            return self._json({"error": "troppi tentativi: riprova tra 5 minuti"}, "429 Too Many Requests")
        mine.append(now)   # il tentativo conta SUBITO (prima: richieste in parallelo saltavano il tetto)
        if not trusted:
            self.admin_fails.append(now)
        if await asyncio.to_thread(roles.check_password, self.data, str(req.json().get("password", ""))):
            self.admin_fails_dev.pop(dev, None)
            old = req.cookie(roles.ADMIN_COOKIE)
            if old:
                websession.revoke(self.data, old)
            sid = self.new_admin(req.device)
            req.headers["cookie"] = f"{roles.ADMIN_COOKIE}={sid}; {req.headers.get('cookie', '')}"
            self._identify(req)    # G9: primo dispositivo = principale; gli altri → richiesta di approvazione
            st, h, b = self._json({"ok": True, **self.role(req)})
            age = int(websession.ttl("admin", devices.is_trusted(self.data, req.device)))
            h["Set-Cookie"] = (f"{roles.ADMIN_COOKIE}={sid}; Path=/; HttpOnly; "
                               f"SameSite=Strict; Max-Age={age}{self._secure(req)}")
            return st, h, b
        await asyncio.sleep(FAIL_DELAY)
        return self._json({"error": "password errata"}, "401 Unauthorized")

    def _token_ok(self, given: str) -> bool:
        """Token principale (app installata, telecomando) oppure codice di collegamento usa-e-getta (QR/link)."""
        if not given.isascii():   # mai validi; compare_digest/encode lancerebbero
            return False
        if devices.same(given, self.token):
            return True
        return self.data is not None and websession.use_pair_code(self.data, given)

    def _set_cookie(self, req: Request, sid: str) -> str:
        age = int(websession.ttl("app")) if self.data is not None else 31536000
        return f"{COOKIE}={sid}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{self._secure(req)}"

    def _open_session(self, req: Request) -> str | None:
        """Token giusto → sessione app NUOVA legata al dispositivo. None = dispositivo bloccato (niente accesso)."""
        if self.data is None:
            return self.sess
        old = req.cookie(COOKIE)
        if old:
            websession.revoke(self.data, old)
        req.session = None
        did, _ = self._device_of(req)
        if did and devices.is_blocked(self.data, did):
            return None
        sid = self.new_session(did)   # legata subito al dispositivo riconosciuto (anche col vecchio cookie)
        req.session = websession.check(self.data, self.token, sid, "app")
        req.headers["cookie"] = f"{COOKIE}={sid}; {req.headers.get('cookie', '')}"
        self._identify(req)
        return sid

    async def handle(self, req: Request) -> tuple[str, dict[str, str], bytes | Streamed]:
        try:
            return await self._handle(req)
        except devices.DevicesError:   # elenco dei dispositivi rovinato = tutto chiuso
            return self._json({"error": devices.BROKEN}, "503 Service Unavailable")

    async def _handle(self, req: Request) -> tuple[str, dict[str, str], bytes | Streamed]:
        p = req.path
        self.last = time.monotonic()
        if p not in ("/api/events", "/api/ping"):
            self.acted = self.last
        if self.hub.closing and req.method == "POST":   # accettarla ora vorrebbe dire perderla: la pagina tiene il testo e si riprova
            return self._json({"error": "V.A.B.S si sta aggiornando: riprova fra qualche secondo"}, "503 Service Unavailable")
        i18n.use(req.cookie("vabs_lang") or i18n.from_accept(req.headers.get("accept-language", "")))   # scelta nella home; senza: lingua del telefono/browser; poi quella del PC
        if self.data is not None and funnel.from_internet(req.headers) and not funnel.is_on(self.data):
            return "403 Forbidden", {"Content-Type": "text/plain; charset=utf-8"}, \
                "link pubblico spento o scaduto: usa l'app con Tailscale".encode()
        if req.method == "GET" and p == "/" and "t" in req.query:   # link con codice (QR): cookie e via il token dall'URL
            code = req.query["t"][0]
            if (self.data is not None and not req.cookie(devices.COOKIE) and BOUNCE not in req.query
                    and PAIR_CODE_RE.fullmatch(code)):   # senza cookie del dispositivo → secondo passaggio same-site
                return "200 OK", {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
                                  "Referrer-Policy": "no-referrer",
                                  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"}, bounce_page(code)
            if self._token_ok(code):
                sid = self._open_session(req)
                if sid is None:
                    return "403 Forbidden", {"Content-Type": "text/plain; charset=utf-8"}, "accesso bloccato".encode()
                return "302 Found", {"Location": "/", "Set-Cookie": self._set_cookie(req, sid)}, b""
            await asyncio.sleep(FAIL_DELAY)
        if req.method == "GET" and (p == "/" or p.lstrip("/") in STATIC_FILES):
            name = "index.html" if p == "/" else p.lstrip("/")
            src = STATIC / name
            if name == "privacy.html" and self.data is not None and (self.data / "privacy.html").is_file():   # informativa del gestore (titolare, base giuridica, trasferimenti) ha la precedenza
                src = self.data / "privacy.html"
            body = src.read_bytes().replace(VER_MARK, self.version.encode())
            if name.endswith(".html"):   # su Windows git scrive \r\n, il browser lo toglie prima di controllare l'impronta degli script: senza questo la pagina resta ferma
                body = body.replace(b"\r\n", b"\n")
            if name == "privacy.html":   # modelli davvero abilitati per gli ospiti (elenco dinamico, testo già escapato)
                import html as _h
                from . import provider_terms
                ids = ", ".join(_h.escape(m) for m in sorted(provider_terms.guest_models()))
                body = body.replace(b"<!--MODELLI-->", ids.encode())
            if name == "index.html":   # lingua: catalogo come DATI (non eseguibile: la CSP resta quella degli script)
                body = body.replace(LANG_MARK, i18n.web_lang().encode()).replace(CAT_MARK, i18n.web_catalog_json().encode())
                body = body.replace(MORE_MARK, json.dumps(languages.page_list(), ensure_ascii=False).encode())   # solo dati della tabella del programma
                if oscompat.IS_WIN:   # lì ./vabs.sh non esiste; sta solo dentro stringhe JS e JSON, dove la barra va raddoppiata
                    body = body.replace(b"./vabs.sh", b".\\\\vabs.cmd")
            hdr = {"Content-Type": STATIC_FILES[name], "Cache-Control": "no-cache"}
            if name == "index.html":
                hdr["Content-Security-Policy"] = csp_for(body)
            return "200 OK", hdr, body
        if req.method == "GET" and p in ("/icon-192.png", "/icon-512.png", "/apple-touch-icon.png"):
            size = 512 if "512" in p else (180 if "apple" in p else 192)
            return "200 OK", {"Content-Type": "image/png", "Cache-Control": "no-cache"}, await asyncio.to_thread(icon_png, size)   # 5 s di calcolo, l'app non deve fermarsi
        if req.method == "GET" and p == "/badge-96.png":   # icona monocromatica trasparente per la barra di stato (notifiche)
            return "200 OK", {"Content-Type": "image/png", "Cache-Control": "no-cache"}, await asyncio.to_thread(badge_png, 96)
        if p == "/api/ping":
            return self._json({"ok": True, "app": "vabs"})   # senza login, niente nome del PC
        if not p.startswith("/api/"):
            return "404 Not Found", {"Content-Type": "text/plain"}, b"non trovato"
        if req.method == "POST" and req.headers.get("x-vabs") != "1":
            return self._json({"error": "header X-Vabs mancante"}, "403 Forbidden")
        if self.authed(req):
            self._identify(req)
            if getattr(req, "blocked", False):
                return self._json({"error": "accesso bloccato dal telefono principale", "blocked": True}, "403 Forbidden")
            if self.pending(req) and p not in PENDING_OK:
                return self._json({"error": "in attesa: il telefono principale deve lasciarti entrare", "pending": True},
                                  "403 Forbidden")
        if p == "/api/login" and req.method == "POST":
            if self._token_ok(str(req.json().get("token", "")).strip()):
                sid = self._open_session(req)
                if sid is None:
                    return self._json({"error": "accesso bloccato dal telefono principale", "blocked": True}, "403 Forbidden")
                st, h, b = self._json({"ok": True})
                h["Set-Cookie"] = self._set_cookie(req, sid)
                return st, h, b
            await asyncio.sleep(FAIL_DELAY)
            return self._json({"error": "token errato"}, "401 Unauthorized")
        if not self.authed(req):
            return self._json({"error": "accesso richiesto"}, "401 Unauthorized")
        if p == "/api/role":
            return self._json(self.role(req))
        if p == "/api/admin/login" and req.method == "POST":
            return await self._admin_login(req)
        if p == "/api/admin/logout" and req.method == "POST":
            if self.data is not None:   # la sessione sparisce dal server: un cookie copiato non vale più
                websession.revoke(self.data, req.cookie(roles.ADMIN_COOKIE))
            st, h, b = self._json({"ok": True})
            h["Set-Cookie"] = f"{roles.ADMIN_COOKIE}=; Path=/; Max-Age=0"
            return st, h, b
        admin = self.is_admin(req)
        if p == "/api/admin/voice" and req.method == "POST":
            if not admin or self.data is None:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            body = req.json()
            if "confirm" in body:   # Sì/No a voce (solo admin, spento di serie)
                roles.set_voice_confirm(self.data, bool(body.get("confirm")))
            if "on" in body:
                roles.set_voice(self.data, bool(body.get("on")))
            return self._json({"ok": True, **self.role(req)})
        if p == "/api/admin/token/rotate" and req.method == "POST":
            if not admin or self.data is None:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            if not self.is_primary(req):   # fa uscire TUTTI, principale compreso: solo il principale o il PC
                return self._json({"error": "solo dal dispositivo principale (o dal PC: ./vabs.sh --web-token-nuovo)"},
                                  "403 Forbidden")
            new = await asyncio.to_thread(rotate_token, self.data)
            sid, asid = self.new_session(req.device), self.new_admin(req.device)
            st, h, b = self._json({"ok": True, "token": new, "info": "token nuovo: tutti gli altri dispositivi devono rientrare"})
            h["Set-Cookie"] = self._set_cookie(req, sid)
            req.extra_cookie = "\n".join(filter(None, [req.extra_cookie, f"{roles.ADMIN_COOKIE}={asid}; Path=/; HttpOnly; SameSite=Strict; "
                                f"Max-Age={int(websession.ttl('admin', devices.is_trusted(self.data, req.device)))}{self._secure(req)}"]))
            return st, h, b
        if p == "/api/logout" and req.method == "POST":
            if self.data is not None:
                websession.revoke(self.data, req.cookie(COOKIE))
                websession.revoke(self.data, req.cookie(roles.ADMIN_COOKIE))
            st, h, b = self._json({"ok": True})
            h["Set-Cookie"] = f"{COOKIE}=; Path=/; Max-Age=0"
            return st, h, b
        if p == "/api/events" and req.method == "GET":
            since = int((req.query.get("since") or ["0"])[0] or 0)
            wait = min(float((req.query.get("wait") or ["25"])[0] or 25), 50)
            if admin and req.query.get("hold"):
                self.held = time.monotonic() + wait + 30
            life = (req.query.get("life") or [""])[0]
            if again := since > 0 and (since > self.hub.seq or bool(life) and life != self.hub.life):   # il servizio è ripartito: tutto da capo, subito
                since, wait = 0, 0
            evs = await self.hub.wait(since, wait, fresh=lambda: self._events_pred(req))   # wait=0: risponde subito
            self.last = time.monotonic()
            first = self.hub.events[0]["seq"] if self.hub.events else self.hub.seq + 1
            st = self.state() if self.trusted(req) else self.guest_state(req.device)
            r = self._json({"events": evs, "seq": self.hub.seq, "life": self.hub.life, "gap": again or (since + 1 < first and since > 0), "state": st,
                            "ver": self.version})
            if any(e.get("type") in AI_EVENTS for e in evs):   # marcatura SOLO dove c'è testo generato dall'IA
                r[1]["X-AI-Generated"] = "true"
            return r
        if p.startswith("/api/devices"):
            return await self._devices(req, p, admin)
        if p == "/api/tools":   # i comandi diventati pulsanti nelle Impostazioni (solo admin)
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            from . import web_tools
            return self._json(*await web_tools.tools(self, req))
        if p in ("/api/links", "/api/skills"):   # Impostazioni → Collegamenti e Skill (solo admin; le chiavi solo dal PC)
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            from . import web_links
            return self._json(*await (web_links.links if p == "/api/links" else web_links.skills)(self, req))
        if p == "/api/usage":
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            return self._json(await asyncio.to_thread(usage.snapshot, self.router, getattr(self.agent, "core", None)))
        if p in ("/api/telefono", "/api/telefono/apk") and req.method == "GET":   # app Android compilata dall'utente (solo admin)
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            return await asyncio.to_thread(self._telefono, p.endswith("/apk"))
        if p == "/api/telefono/token" and req.method == "GET":   # il token d'accesso per scriverlo sul telefono (SOLO admin, mai in cache né tradotto)
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            return "200 OK", {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"}, \
                json.dumps({"token": self.token}).encode()
        if p == "/api/notes":   # memoria lunga dal telefono (solo admin: gli ospiti non vedono nulla del PC)
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            return self._json(await asyncio.to_thread(self._notes, req))
        if p in ("/api/chats", "/api/diff"):   # elenco delle chat e modifiche dell'ultima richiesta (solo admin, solo lettura)
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            if req.method != "GET":
                return self._json({"error": "solo lettura"}, "405 Method Not Allowed")
            if p == "/api/diff" and self.busy():
                return self._json({"error": "sto lavorando: le modifiche si vedono a fine risposta"}, "409 Conflict")
            return self._json(await (asyncio.to_thread(self._chats, req) if p == "/api/chats" else asyncio.to_thread(self._diff)))
        if p == "/api/kind":   # Chat o Code (solo admin)
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            if req.method == "GET":
                return self._json(self._kind_info())
            if req.method != "POST":
                return self._json({"error": "serve una POST"}, "405 Method Not Allowed")
            return self._json(*self._set_kind(req.json()))
        if p in ("/api/chats/rename", "/api/chats/delete", "/api/chats/clear"):   # solo admin
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            if req.method != "POST":
                return self._json({"error": "serve una POST"}, "405 Method Not Allowed")
            if p.endswith("clear"):
                return self._json(*self._chats_clear(req.json()))
            return self._json(*self._chat_edit(p.rsplit("/", 1)[1], req.json()))   # nel ciclo principale: nessun messaggio può partire nel mezzo
        if p.startswith("/api/push/"):
            return await self._push(req, p, admin)
        if p == "/api/tts" and req.method == "POST":   # voce che risponde (Piper locale); niente = voce del browser
            from . import tts
            if not (admin or self.trusted(req) or self.is_guest(req)):   # anche il ruolo «voce» (dispositivo fidato non admin)
                return self._json({"error": "non autorizzato"}, "403 Forbidden")
            body = req.json()
            wav = await asyncio.to_thread(tts.synth, str(body.get("text", "")), str(body.get("voice") or "") or None) \
                if tts.available() else None
            if not wav:
                if i18n.web_lang() in i18n.extras():   # voce della lingua scelta non ancora scaricata: parte ora, intanto parla il browser
                    tts.ensure_background(i18n.web_lang())
                return self._json({"error": "voce locale non disponibile"}, "404 Not Found")
            return "200 OK", {"Content-Type": "audio/wav", "Cache-Control": "no-store"}, wav
        if p == "/api/job":   # risultato completo dell'ultima esecuzione di un lavoro (dalla notifica)
            if not admin:
                return self._json({"error": "solo admin"}, "403 Forbidden")
            name = (req.query.get("name") or [""])[0]
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name) or self.data is None:
                return self._json({"error": "nome non valido"}, "400 Bad Request")
            f = self.data / "jobs" / f"{name}.log"
            if not f.exists():
                return self._json({"error": "nessuna esecuzione registrata"}, "404 Not Found")
            raw = f.read_text(encoding="utf-8", errors="replace")
            last = raw[raw.rfind("===== "):] if "===== " in raw else raw
            return self._json({"name": name, "text": last[-12000:]})
        if p == "/api/commands":
            if not admin:
                return self._json({"commands": [], "wake": self._wake(), "langs": languages.page_list()})
            return self._json({"commands": [{"c": i18n.cmd_label(c), "d": i18n.tr(d)} for c, d in web_typed()], "wake": self._wake(), "langs": languages.page_list()})
        guest = self.is_guest(req)
        if p == "/api/guest/ack" and req.method == "POST":
            if not (guest and self.data and req.device and req.json().get("ok") is True):
                return self._json({"error": "non consentito"}, "403 Forbidden")
            return self._json({"ok": devices.set_guest_ack(self.data, req.device)})
        if p == "/api/state":
            return self._json(self.state() if self.trusted(req) else self.guest_state(req.device))
        if p == "/api/send" and req.method == "POST":
            text = str(req.json().get("text", "")).strip()
            if guest:
                if not (self.data and devices.guest_acked(self.data, req.device)):   # prima maggiore età + condizioni
                    return self._json({"error": "Prima conferma di avere almeno 18 anni e di accettare le condizioni.", "ack": False}, "403 Forbidden")
                return self._json(*self.guests.send(req.device, text))
            if not self.trusted(req):
                return self._json({"error": "dispositivo non fidato: entra con la password admin"}, "403 Forbidden")
            if not admin:
                if self.data is None or not roles.voice_enabled(self.data):
                    return self._json({"error": "ingresso vocale spento: lo accende l'admin"}, "403 Forbidden")
                if text.startswith("/"):
                    return self._json({"error": "i comandi «/» sono solo per l'admin"}, "403 Forbidden")
            if admin and (moved := self._moved(req.json().get("kind"), req.json().get("cwd"), req.json().get("private"))):
                return self._json(moved, "409 Conflict")
            if req.json().get("redo") is True:
                return self._json(*await self.redo(req.json().get("files") is True)) if admin else self._json({"error": "solo admin"}, "403 Forbidden")
            return self._json(*self.send(text, admin))
        if p == "/api/download":   # un file del PC (cartelle dell'utente) sul dispositivo che lo chiede; solo admin
            if not admin:
                return self._json({"error": "solo l'admin dal telefono fidato"}, "403 Forbidden")
            ok, name, fh, size = await asyncio.to_thread(attachments.open_download, req.query.get("p") or [])
            if not ok:
                return self._json({"error": name}, "404 Not Found")
            from urllib.parse import quote
            return "200 OK", {"Content-Type": "application/zip" if name.endswith(".zip") else "application/octet-stream",
                              "Cache-Control": "no-store", "Content-Disposition": "attachment; filename*=UTF-8''" + quote(name)}, Streamed(fh, size)
        if p == "/api/pcfiles":   # sfoglia le cartelle dell'utente sul PC (solo admin, sola lettura)
            if not admin:
                return self._json({"error": "solo l'admin dal telefono fidato"}, "403 Forbidden")
            res = await asyncio.to_thread(attachments.listing, (req.query.get("p") or [""])[0])
            return self._json(res, "404 Not Found" if res.get("error") else "200 OK")
        if p == "/api/upload" and req.method == "POST":   # allegati, solo admin dal dispositivo fidato
            if not admin or self.data is None:
                return self._json({"error": "solo l'admin dal telefono fidato"}, "403 Forbidden")
            from urllib.parse import unquote
            if moved := self._moved(req.headers.get("x-kind"), unquote(req.headers.get("x-cwd", "")), {"1": True, "0": False}.get(req.headers.get("x-private", ""))):   # scelto in una Chat non deve finire in un progetto
                return self._json(moved, "409 Conflict")
            wd = Path(getattr(self.agent, "cwd", None) or Path.cwd())
            pc = unquote(req.headers.get("x-from-pc", ""))   # file scelto tra le cartelle del PC
            if pc:
                src = attachments.resolve_in_roots(pc)
                if src is None:
                    return self._json({"error": "file non disponibile"}, "404 Not Found")
                ok, res = await asyncio.to_thread(attachments.copy_file, wd, src, self._chat_id())
            else:
                ok, res = await asyncio.to_thread(attachments.save, wd, unquote(req.headers.get("x-filename", "")), req.body, self._chat_id())
            if not ok:
                return self._json({"error": res}, "400 Bad Request")
            return self._json({"ok": True, "path": res})
        if p == "/api/poweroff" and req.method == "POST":   # spegnere il PC dal telefono
            if not admin or self.data is None:
                return self._json({"error": "solo l'admin dal telefono fidato"}, "403 Forbidden")
            res = await asyncio.to_thread(power.command, str(req.json().get("what") or ""))
            if res.get("scheduled") or (res.get("cancel") and "ANNULLATO" in res["msg"]):
                self.hub.push("notice", text=("🔌 " if res.get("scheduled") else "✓ ") + res["msg"])
                push.notify_bg(self.data, "Spegnimento PC", res["msg"], tag="poweroff", urgency="high")
            return self._json(res)
        if p == "/api/pair" and req.method == "POST":   # link + QR per collegare un telefono da fuori casa
            if not admin or self.data is None:
                return self._json({"error": "solo l'admin dal telefono fidato"}, "403 Forbidden")
            port = getattr(self, "port", DEFAULT_PORT)
            what = str(req.json().get("hours") or "").strip().lower()
            if what in ("off", "chiudi", "spegni"):   # chiude il link pubblico chiunque l'abbia aperto
                ok, msg = await asyncio.to_thread(funnel.off, self.data, port)
                return self._json({"ok": ok, "closed": True, "msg": msg})
            if what in ("stato", "status"):
                return self._json({"ok": True, "closed": True, "msg": await asyncio.to_thread(funnel.status, self.data)})
            try:
                hours = float(what.replace(",", ".") or funnel.DEFAULT_HOURS)
            except ValueError:
                hours = funnel.DEFAULT_HOURS
            res = await asyncio.to_thread(funnel.pair, self.data, port, hours)
            return self._json(res)
        if p == "/api/confirm" and req.method == "POST":
            if not admin:
                return self._json({"error": "solo l'admin può autorizzare"}, "403 Forbidden")
            d = req.json()
            by_voice = d.get("via") == "voice"
            if by_voice and (self.data is None or not roles.voice_confirm_enabled(self.data)):
                return self._json({"error": "Sì/No a voce spenti: accendili dal pannello admin"}, "403 Forbidden")
            scope = str(d.get("scope") or "")
            if scope not in ("", "chat", "always"):
                return self._json({"error": "risposta sconosciuta"}, "400 Bad Request")
            ok = self.ui.answer(str(d.get("id", "")), bool(d.get("ok")), voice=by_voice, scope=scope)
            return self._json({"ok": ok}, "200 OK" if ok else "409 Conflict")
        if p == "/api/choose" and req.method == "POST":
            if not admin:
                return self._json({"error": "solo l'admin può scegliere"}, "403 Forbidden")
            d = req.json()
            ids = d.get("ids") if isinstance(d.get("ids"), list) else []
            ok = self.ui.answer_choice(str(d.get("id", "")), ids)
            return self._json({"ok": ok}, "200 OK" if ok else "409 Conflict")
        if p == "/api/stop" and req.method == "POST":
            if guest:
                return self._json({"ok": self.guests.stop(req.device)})
            return self._json({"ok": self.trusted(req) and self.stop()})
        return self._json({"error": "sconosciuto"}, "404 Not Found")

    def is_primary(self, req: Request) -> bool:
        return self.data is not None and bool((devices.get(self.data, req.device) or {}).get("primary"))

    def _may_manage(self, req: Request, p: str, did: str, d: dict[str, Any]) -> bool:
        """un admin su dispositivo fidato NON principale fa solo le operazioni di routine: lascia entrare o
        blocca un ospite (notifica «Nuovo collegamento»), rifiuta la fiducia a un ospite, rinomina/toglie/declassa SÉ
        STESSO. Fiducia ad altri, revoca, sblocco, rimozione e cambio del principale: solo il principale (o il PC, CLI).
        Si legge devices.json a ogni richiesta: vale subito anche per sessioni già aperte e dopo un riavvio."""
        if self.data is None or self.is_primary(req):
            return True
        target = devices.get(self.data, did) or {}
        guest = bool(target) and not target.get("trusted") and not target.get("primary")
        me = did == req.device
        if p == "/api/devices/admit":
            return guest
        if p == "/api/devices/block":
            return guest and bool(d.get("ok", True))
        if p == "/api/devices/trust":
            return not d.get("ok") and (guest or me)
        if p in ("/api/devices/rename", "/api/devices/remove"):
            return me
        return False   # /api/devices/primary e ogni percorso nuovo: solo il principale

    async def _devices(self, req: Request, p: str, admin: bool) -> tuple[str, dict[str, str], bytes]:
        """Elenco dispositivi e fiducia: solo admin su dispositivo fidato."""
        if not admin or self.data is None:
            return self._json({"error": "solo da un dispositivo fidato"}, "403 Forbidden")
        if p == "/api/devices" and req.method == "GET":
            return self._json({"devices": devices.public_list(self.data, req.device)})
        if req.method != "POST":
            return self._json({"error": "sconosciuto"}, "404 Not Found")
        d = req.json()
        did, name = str(d.get("id", "")), str(d.get("name", ""))
        if not self._may_manage(req, p, did, d):   # la gestione vera spetta al principale (o al PC)
            return self._json({"error": "solo dal dispositivo principale (o dal PC: ./vabs.sh --dispositivi)"}, "403 Forbidden")
        if p == "/api/devices/admit":   # «Lascia entrare» (link pubblico): resta ospite, ma può usare l'app
            ok = devices.set_admitted(self.data, did, bool(d.get("ok", True)))
            if ok:
                self.hub.push("role", guest=did)
                self.hub.push("device_done", id=did)
        elif p == "/api/devices/trust":
            ok = devices.set_trust(self.data, did, bool(d.get("ok")), name)   # con «No» chiude le sessioni admin
            if ok:
                dev = devices.get(self.data, did) or {}
                self.hub.push("notice", text=f"📱 «{dev.get('name')}»: {'aggiunto ai fidati' if d.get('ok') else 'NON fidato'}")
                self.hub.push("role", guest=did)   # il dispositivo approvato ricarica il suo ruolo
                self.hub.push("device_done", id=did)
        elif p == "/api/devices/block":   # «Blocca» dalla notifica o dalla scheda; close = spegne anche il link pubblico
            ok = devices.set_blocked(self.data, did, bool(d.get("ok", True)))
            if ok and d.get("ok", True):
                self.guests.purge(did)
                dev = devices.get(self.data, did) or {}
                self.hub.push("notice", text=f"⛔ «{dev.get('name')}» bloccato")
                self.hub.push("notice", text=devices.ROTATE_HINT)
                self.hub.push("device_done", id=did)
                if d.get("close") and funnel.is_on(self.data):
                    port = int(json.loads(funnel.state_path(self.data).read_text()).get("port", DEFAULT_PORT))
                    _ok, msg = await asyncio.to_thread(funnel.off, self.data, port)
                    self.hub.push("notice", text="🔒 " + msg)
        elif p == "/api/devices/rename":
            ok = devices.rename(self.data, did, name)
        elif p == "/api/devices/remove":
            ok = devices.remove(self.data, did)
            if ok:
                self.guests.purge(did)
        elif p == "/api/devices/primary":
            ok = devices.make_primary(self.data, did)
        else:
            return self._json({"error": "sconosciuto"}, "404 Not Found")
        return self._json({"ok": ok, "devices": devices.public_list(self.data, req.device)}, "200 OK" if ok else "409 Conflict")

    async def _push(self, req: Request, p: str, admin: bool) -> tuple[str, dict[str, str], bytes]:
        """Notifiche push (solo admin): chiave pubblica VAPID, iscrizione/disiscrizione del telefono, prova."""
        if not admin or self.data is None:
            return self._json({"error": "solo admin"}, "403 Forbidden")
        if p == "/api/push/key":
            return self._json({"key": await asyncio.to_thread(push.public_key, self.data), "devices": push.count(self.data)})
        if req.method != "POST":
            return self._json({"error": "sconosciuto"}, "404 Not Found")
        if p == "/api/push/subscribe":
            why = await asyncio.to_thread(push.subscribe, self.data, req.json().get("sub") or {}, req.device)
            return self._json({"error": why}, "400 Bad Request") if why else self._json({"ok": True, "devices": push.count(self.data)})
        if p == "/api/push/unsubscribe":
            return self._json({"ok": push.unsubscribe(self.data, str(req.json().get("endpoint", "")))})
        if p == "/api/push/test":
            n = await asyncio.to_thread(push.send_all, self.data, "V.A.B.S", "Le notifiche funzionano ✓", tag="test")
            return self._json({"ok": n > 0, "sent": n})
        return self._json({"error": "sconosciuto"}, "404 Not Found")

    # ── azioni ──
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def state(self) -> dict[str, Any]:
        a = self.agent
        return {"busy": self.busy(), "host": socket.gethostname(),
                "cwd": str(getattr(a, "cwd", "")) if a else "", "kind": self._kind(),
                **self._set_now(), "task": getattr(a, "task_label", "") if a else "", "empty": self._no_model(),
                "confirm": [{"id": k} for k in self.ui.pending]}

    def _no_model(self) -> bool:
        """appena installato, senza chiavi (o tutte ancora da confermare), modelli sul PC né Claude: la pagina porta ai Collegamenti."""
        core = getattr(self.agent, "core", None)
        none = not getattr(self.router, "slots", True) or getattr(getattr(self.router, "guard", None), "stuck", False)
        return self.router is not None and none and not (core is not None and getattr(core, "active", False))

    def guest_state(self, did: str) -> dict[str, Any]:
        return {"busy": self.guests.busy(did), "host": "", "cwd": "", "mode": "", "task": "", "confirm": [], "guest": True,
                "ack": bool(self.data and devices.guest_acked(self.data, did))}

    def stop(self) -> bool:
        if self.busy():
            assert self.task is not None
            self.task.cancel()
            return True
        return False

    async def redo(self, files: bool = False) -> tuple[dict[str, Any], str]:
        """ «Rigenera»: la stessa richiesta da capo, al posto dell'ultima risposta. Se la nuova non arriva torna quella di prima.
        Se la risposta aveva scritto dei file, prima si rimettono com'erano: solo dopo il Sì dell'utente (files). lo stesso per
        i comandi rimasti nella gabbia, le note e i lavori programmati."""
        from . import undo
        turn, pv, made = getattr(self.agent, "redo_turn", ""), None, list(getattr(self.agent, "redo_made", ()))
        if (turn or made) and getattr(self.agent, "redo_ok", False) and not self.busy():
            root = Path(self.agent.cwd)
            if turn:
                try:
                    pv = await asyncio.to_thread(undo.last_turn, root, turn)
                except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                    pv = None
                if pv is None:
                    return {"error": "i file sono cambiati dopo questa risposta: non la posso rifare senza perdere qualcosa"}, "409 Conflict"
            if made and not await asyncio.to_thread(redo.same, self.toolbox.data, root, made):
                return {"error": redo.GONE}, "409 Conflict"
            changes = [p for _, p in pv["changes"]] if pv else []
            if not files and (changes or made):
                return {"ask": changes[:6], "more": max(0, len(changes) - 6), **redo.told(made)}, "200 OK"
        if self.busy() or turn != getattr(self.agent, "redo_turn", "") or made != list(getattr(self.agent, "redo_made", ())):   # nel frattempo è partito altro, o la chat è cambiata
            return {"error": "sto già rispondendo: aspetta o premi Stop"}, "409 Conflict"
        gone: list[dict[str, Any]] = []
        if made and self.agent.redo_ok:   # nel ciclo principale, come i file qui sotto; prima di loro: se non riesce non si è toccato niente
            with contextlib.suppress(*redo.BAD):
                gone = redo.take(self.toolbox.data, self.agent.cwd, made) if redo.same(self.toolbox.data, self.agent.cwd, made) else []
            if not gone:
                return {"error": redo.GONE}, "409 Conflict"
        had = self.agent.take_back() if self.agent is not None else None
        if had is None:
            if gone:
                redo.put(self.toolbox.data, self.agent.cwd, gone)
            return {"error": "questa risposta non si può rigenerare: riscrivi la richiesta"}, "409 Conflict"
        had["gone"] = gone
        if pv is not None:
            try:
                undo.restore(self.agent.cwd, pv)   # nel ciclo principale: fra il controllo e il ripristino non deve passare nessun altro
                redo.unline(self.agent.cwd, made)   # VABS.md può essere tornato a un momento in cui la nota c'era già
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):   # a metà non si resta
                self.agent.put_back(had)
                with contextlib.suppress(OSError, RuntimeError, subprocess.SubprocessError):
                    undo.bring_back(self.agent.cwd, pv)
                redo.put(self.toolbox.data, self.agent.cwd, gone)
                return {"error": "questa risposta non si può rigenerare: riscrivi la richiesta"}, "409 Conflict"
            had["files"] = pv
        last = max((e["seq"] for e in self.hub.events if e["type"] == "user" and "guest" not in e), default=0)
        self.hub.forget(lambda e: "guest" not in e and e["seq"] > last)
        self.hub.push("redo")
        self.ui.deny_confirms = False
        self.task = asyncio.get_running_loop().create_task(self._run(had["ask"].split(VOICE_NOTE)[0], had))
        return {"ok": True}, "202 Accepted"

    def send(self, text: str, admin: bool = True) -> tuple[dict[str, Any], str]:
        text = i18n.norm_command(text)   # /undo → /annulla … (comandi in inglese)
        if not text:
            return {"error": "testo vuoto"}, "400 Bad Request"
        if admin and self.bg is not None:
            if text == "/bg" or text.startswith("/bg "):
                self.hub.push("user", text=text, voice=False)
                self.hub.push("command", text=self.redact(self._bg_command(text[3:].strip())))
                return {"ok": True}, "200 OK"
            task = None if text.startswith("/") else background.strip_request(text)
            if task and getattr(self.agent, "private", False):   # un lavoro si salva
                return {"error": "in incognito niente lavori in background: lasciano una chat salvata"}, "409 Conflict"
            if task:
                self.hub.push("user", text=text, voice=False)
                job, why = self.bg.start(task)
                self.hub.push("notice", text=f"⏳ lavoro {job.id} avviato in background: la chat resta libera, ti avviso quando "
                                             f"finisce (/bg = elenco, /bg {job.id} = risultato)" if job else "✗ " + why)
                return ({"ok": True}, "202 Accepted") if job else ({"error": why}, "409 Conflict")
        if self.busy():
            return {"error": "V.A.B.S sta già lavorando: aspetta o premi Stop (per lavorare in parallelo: «… e avvisami»)"}, "409 Conflict"
        self.hub.push("user", text=text, voice=not admin)   # chi parla resta dove V.A.B.S sta già lavorando, Chat o Code
        self.ui.deny_confirms = not admin
        self.task = asyncio.get_running_loop().create_task(self._run(text))
        return {"ok": True}, "202 Accepted"

    def _bg_command(self, rest: str) -> str:
        """/bg · /bg TESTO (avvia) · /bg N (risultato) · /bg stop N."""
        bg = self.bg
        if not rest:
            return "**lavori in background**\n" + "\n".join("- " + ln for ln in bg.lines())
        parts = rest.split()
        if parts[0] in ("stop", "ferma") and len(parts) == 2 and parts[1].lstrip("#").isdigit():
            n = int(parts[1].lstrip("#"))
            return f"■ lavoro {n}: fermo in corso" if bg.stop(n) else f"lavoro {n} non in corso"
        if len(parts) == 1 and parts[0].lstrip("#").isdigit():
            j = bg.get(int(parts[0].lstrip("#")))
            if j is None:
                return "lavoro non trovato (/bg = elenco)"
            return j.line() + ("\n\n" + j.result if j.result else "") + (f"\n\n(chat salvata: /resume {j.session_id})" if j.session_id and j.state != "in corso" else "")
        if getattr(self.agent, "private", False):   # valeva solo per «… e avvisami»
            return "✗ in incognito niente lavori in background: lasciano una chat salvata"
        job, why = bg.start(rest)
        return f"⏳ lavoro {job.id} avviato in background: {job.task[:80]}" if job else "✗ " + why

    def _chat_id(self) -> str:
        """Id della chat in corso (sottocartella degli allegati); /new e /resume lo cambiano da soli."""
        return str(getattr(getattr(self.agent, "session", None), "id", "") or "")

    async def _run(self, text: str, had: dict[str, Any] | None = None) -> None:
        t0, stopped = time.monotonic(), False
        self.ui.acted, self.ui.wrote, self.ui.open, self.ui.backs = False, [], [], []
        print(f"[turno] inizio ({len(text)} car.)", file=sys.stderr, flush=True)   # traccia nel journal (turno appeso = «elaboro» senza fine)
        self.ui.wants_code = False
        try:
            if text.startswith("/"):
                await self._command(text)
            elif self.agent is not None:
                if self.ui.deny_confirms:   # ingresso voce = nessun Sì/No possibile → l'agente lo dice e basta
                    text += VOICE_NOTE
                await self.agent.run_turn(text)
                self._offer_code()
        except asyncio.CancelledError:
            stopped = True
            self.hub.push("notice", text="■ interrotto")
        except Exception as e:  # noqa: BLE001
            name = type(e).__name__
            hint = " — tutti i provider hanno fallito: riprova tra un minuto" if name == "AllProvidersFailed" else ""
            hint = " — bloccato dal FreeGuard (vedi /free dal PC)" if name == "FreeGuardLocked" else hint
            self.hub.push("error", text=self.redact(str(e)) if name == "NobodyToAsk" else f"{name}: {self.redact(str(e))}{hint}")   # lì il testo dice già che cosa fare
        finally:
            print(f"[turno] fine dopo {time.monotonic() - t0:.1f}s", file=sys.stderr, flush=True)
            self.ui.deny_confirms = False
            if had is not None and (stopped or not (self.agent.last_reply or "").strip()):
                said = [e for e in self.hub.events if e["type"] in ("error", "notice") and "guest" not in e and not e.get("meta")][-1:]
                self.agent.put_back(had)
                if had.get("files"):
                    from . import undo
                    try:
                        await asyncio.to_thread(undo.bring_back, self.agent.cwd, had["files"])
                    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
                        self.hub.push("error", text=f"i file non sono tornati com'erano: {self.redact(str(e))[:200]}")
                new = [b for b in self.ui.backs if redo.changed(b)]
                if had.get("gone") or new:
                    try:
                        await asyncio.to_thread(redo.put, self.toolbox.data, self.agent.cwd, had.get("gone", []), new)
                    except redo.BAD as e:
                        self.hub.push("error", text=f"la nota o il lavoro programmato di prima non è tornato: {self.redact(str(e))[:200]}")
                self._show_resumed()
                for e in said:
                    self.hub.push(e["type"], text=e["text"])
                self.hub.push("notice", text="ho rimesso la risposta di prima")
            elif self.agent is not None and not text.startswith("/") and getattr(self.agent, "redo_ok", False):
                self.hub.push("can_redo")
            if self.agent is not None and not text.startswith("/") and getattr(self.agent, "_by", ("",))[0] and not self.agent.private and (self.agent.last_reply or "").strip():
                self.hub.push("can_learn")   # il pollice giù qui può insegnare qualcosa
            self.hub.push("idle")
            reply = (getattr(self.agent, "last_reply", "") or "").strip()
            if reply and time.monotonic() - t0 >= PUSH_AFTER and not text.startswith("/"):
                push.notify_bg(self.data, "V.A.B.S ha risposto", "" if getattr(self.agent, "private", False) else self.redact(reply)[:200], tag="reply")

    def may_go(self, path: Path | str) -> bool:
        """l'app può lavorare in quella cartella? Mai con lavori in background aperti: usano la cartella attuale."""
        from . import web_folders
        if self.data is None or self.base is None or (self.bg is not None and self.bg.running()):
            return False
        real, bad = web_folders.check(path, self.base, self.data)
        return not bad and real == Path(path)

    async def _folder(self, rest: str) -> str:
        """/cartella dall'app (solo admin: i comandi «/» lo sono tutti). Senza argomenti: dove siamo e dove si può andare."""
        from . import web_folders
        if self.data is None or self.base is None or self.commands is None:
            return "comando non disponibile"
        here = Path(getattr(self.agent, "cwd", None) or self.base)
        if self._kind() == kinds.CHAT:
            return f"le Chat stanno sempre nella loro cartella ({here}): per lavorare in un'altra passa a Code"
        rest = rest.strip().strip("\"'")
        if not rest:
            rows = [f"- `{p}`" + (" ◀" if p == here else "") for p in web_folders.choices(self.base, self.data)]
            return "\n".join([f"cartella di lavoro: {here}", "cambiala con: /cartella NOME oppure /cartella PERCORSO", *rows,
                              "per aggiungerne altre, dal PC: ./vabs.sh --web-cartelle aggiungi PERCORSO"])
        if self.bg is not None and self.bg.running():
            return "✗ ci sono lavori in background nella cartella attuale: aspetta che finiscano o fermali (/bg)"
        real, bad = web_folders.check(rest, self.base, self.data)
        if bad:
            return f"✗ {real}: {bad}"
        res = await self.commands._c_cartella(str(real))
        if res.text.startswith("✓"):
            self.hub.forget(lambda e: "guest" not in e)
            self.hub.push("cleared")
        return res.text.replace("la precedente è in /history", "la precedente è nell'elenco delle chat")   # nell'app c'è la barra

    async def _command(self, line: str) -> None:
        cmd, _, rest = line.partition(" ")
        rest = rest.strip()
        a = self.agent
        from . import web_tools
        if cmd in ("/maintain", "/tune", "/ripara") and web_tools.running(self):   # due insieme scrivevano lo stesso elenco
            out = "sto già facendo un controllo: aspetta che finisca"
        elif cmd in ("/help", "/?", "/aiuto"):
            out = help_text()
        elif cmd in ("/clear", "/new") and a is not None:
            was = getattr(a, "private", False)
            a.clear()
            self.hub.forget(lambda e: "guest" not in e)      # P1: via la chat vecchia (le chat ospite restano)
            self.hub.push("cleared")
            out = "✓ nuova chat (quella in incognito è sparita)" if was else "✓ nuova chat (la precedente è nell'elenco delle chat)"
        elif cmd == "/mode" and (rest := "plan" if rest == "piano" else rest) in permits.SETUPS and self.toolbox is not None:
            self.set_setup(rest)
            out = f"modalità: {rest}"
        elif cmd == "/status" and self.router is not None:
            out = "\n".join(f"**{r['slot']}**\n  {r['state']} · fallimenti {r['fails']}" for r in self.router.status())
        elif cmd in ("/voice", "/quit", "/exit", "/q"):
            out = "dal web: usa il pulsante 🎤 per la voce; il server resta acceso (spegnilo dal PC)"
        elif cmd == "/schermo":   # lo schermo del PC si accende solo dal PC
            from . import screen
            off = rest.lower() in screen.OFF_WORDS   # spegnere e vedere lo stato sì, accendere no: per quello c'è il pulsante
            how = oscompat.hint(i18n.tr("Si accende in Impostazioni → Privacy dall'app aperta sul PC, se è un dispositivo principale ★, oppure da un terminale: {0}").format(screen.HOW_ON))
            out = "\n".join(screen.switch(self.commands.data, rest if off else "") + ([] if off else [how]))
        elif cmd == "/cartella":   # solo cartelle autorizzate (mai la home)
            out = await self._folder(rest)
        elif cmd in ("/telefono", "/dispositivi", "/notifiche", "/consumi", "/esci-admin"):
            out = "questo comando apre un pannello dell'app: usa l'app (o il pulsante con lo stesso nome)"
        elif cmd == "/collega":   # nell'app lo gestisce la pagina (/api/pair); quello del PC non è per il web
            out = "/collega nell'app: scrivilo nella chat dell'app o usa 🔗 dal telefono principale (solo admin)"
        elif self.commands is not None:
            from . import progress
            _msg = progress.notice(cmd, rest)
            if _msg:   # «in elaborazione» subito, il risultato arriva dopo
                self.hub.push("command", text=_msg)
            if cmd == "/resume" and self._elsewhere(rest):   # /resume guarda solo gli altri processi, i lavori in background sono in questo
                self.hub.push("command", text=IN_USE)
                return
            if cmd == "/resume" and (why := self._cross(rest)):
                self.hub.push("command", text=self.redact(tilde("✗ " + why)))
                return
            res = await self.commands.run(cmd, rest)
            if res is None:
                out = "comando sconosciuto — /help"
            elif res.go_code:   # lavoro da Code, chiesto in una Chat
                self.hub.push("command", text=self.redact(tilde(res.text)))
                self.hub.push("to_code", text=f"{cmd} {rest}".strip())
                return
            elif res.submit and a is not None:
                self.hub.push("command", text=res.text)
                await a.run_turn(res.submit)
                return
            else:
                out = webify(res.text)
                if cmd == "/resume" and res.text.startswith("✓"):
                    self._show_resumed()
                    out = out.splitlines()[0] + "".join("\n" + x for x in out.splitlines()[1:] if x.startswith(("⚠", "✓ cartella")))   # la coda è già in chat
        else:
            out = "comando non disponibile"
        self.hub.push("command", text=self.redact(tilde(out)))


async def serve(workdir: Path, router: Any, free: Any, store: Any, data: Path, san: Any, *, mode: str = "normal",
                allow_outside: bool = False, port: int = DEFAULT_PORT, host: str = "127.0.0.1",
                pivot_log: Path | None = None, claude: Any = None, out: Any = print, idle_min: float = 0) -> int:
    """Avvia agente + server web. Con idle_min > 0 si spegne da solo dopo tanti minuti senza richieste
    (avviato da vabs-web.socket: la prossima connessione lo riaccende)."""
    from vabs.agent import Agent
    from vabs.agentignore import AgentIgnore
    from vabs.commands import Commands
    from vabs.core import make as make_core
    from vabs.tools import ToolBox

    hub = Hub()
    ui = WebUI(hub, san.redact)
    guard = AgentIgnore(workdir, allow_outside_read=allow_outside)
    toolbox = ToolBox(workdir, guard, ui.confirm, mode=mode, router=router, free=free, ask_secret=ui.ask_secret, data=data)
    toolbox.choose = ui.choose
    toolbox.asks = lambda kind: ui.permits is not None and ui.permits.wants(kind)
    toolbox.scoped = ui.confirm_scoped   # solo la chat dell'admin; lavori in background e ospiti chiedono come prima
    toolbox.phone = ui.phone_action
    toolbox.offer = ui.offer_file
    toolbox.notify = ui.notify_me
    agent = Agent(router, toolbox, ui, workdir, pivot_log=pivot_log, free=free, store=store,
                  session=store.new(workdir, mode, "smart"), claude=claude, core=make_core(workdir, data))
    ui.permits = permits.Permits(data, lambda: (str(getattr(agent.session, "id", "")), str(toolbox.root), toolbox.mode), san.redact, lambda: setattr(toolbox, "setup", "normal"))
    ui.harmless = lambda cmd: toolbox._planned("run_bash", {"command": cmd})
    if ui.permits.base:
        toolbox.setup = ui.permits.base
    commands = Commands(agent, router, toolbox, free, store, data, workdir)
    store.mark_live(agent.session.id)
    srv = WebServer(ensure_token(data), ui, hub, agent, commands, toolbox, router, san.redact, data)
    srv.port = port
    srv.base = Path(workdir).resolve()   # cartella del servizio, punto di partenza di /cartella
    commands.follow = srv.may_go
    srv.back_to_kind()

    def make_bg_agent(bg_ui: Any, confirm: Any) -> tuple[Any, Any]:
        workdir = agent.cwd   # quella attuale, con un guard suo
        tb = ToolBox(workdir, AgentIgnore(workdir, allow_outside_read=guard.allow_outside_read), confirm, mode="strict" if permits.tight(toolbox) else toolbox.mode, router=router, free=free, data=data)
        tb.web = toolbox.web
        tb.plan = toolbox.plan   # un lavoro partito in «piano» legge e basta
        tb.kind = toolbox.kind   # «…e avvisami» da una Chat resta nei limiti di una Chat
        tb.choose = functools.partial(ui.choose, job=True)
        tb.phone = functools.partial(ui.phone_action, job=True)   # prima da /bg «mandami il file» falliva e le notifiche restavano sul PC
        tb.offer = functools.partial(ui.offer_file, job=True)
        tb.notify = functools.partial(ui.notify_me, job=True)
        bg_core = make_core(workdir, data)
        meta = store.new(workdir, toolbox.mode, "smart", origin="background")
        a = Agent(router, tb, bg_ui, workdir, pivot_log=pivot_log, free=free, store=store, session=meta, claude=claude, core=bg_core)
        store.mark_live(meta.id)

        async def cleanup() -> None:
            store.release(meta.id)
            if bg_core is not None:
                bg_core.reset()
                await bg_core.close()
        return a, cleanup

    def bg_notify(title: str, body: str) -> None:
        m = re.search(r"lavoro (\d+)", title)
        more = f"\n(/bg {m.group(1)} = risultato completo)" if m and len(body) > 800 else ""
        hub.push("notice", text=san.redact(title + "\n" + background.short(body, 800) + more))
        # toccando la notifica l'app apre il risultato del lavoro (#bg-N → /bg N)
        push.notify_bg(data, title, background.short(san.redact(body), 200), tag="job", url=f"/#bg-{m.group(1)}" if m else "/")

    srv.bg = background.BgManager(make_bg_agent, functools.partial(ui.confirm, job=True), bg_notify, san.redact)

    def make_guest_agent(did: str, gui: Any) -> Any:
        """G9: chat ospite in una cartella vuota e privata, solo strumenti web, solo modelli gratuiti."""
        gdir = data / "guest" / did
        gdir.mkdir(parents=True, exist_ok=True, mode=0o700)
        tb = ToolBox(gdir, AgentIgnore(gdir), gui.confirm, mode="strict", router=router, free=free, data=data)
        tb.web_ok = True   # la ricerca web annunciata agli ospiti funziona (letture pubbliche, SSRF/segreti già filtrati)
        return Agent(router, tb, gui, gdir, pivot_log=pivot_log, free=free, guest=True)

    srv.guests.make_agent = make_guest_agent
    srv.guests.guest_root = data / "guest"
    from vabs import renew, wakeword
    await renew.back(srv)   # dopo un riavvio da sé, di nuovo nella chat di prima
    srv.wake_phrase = wakeword.phrase_for(wakeword.load_conf(data))   # predefinita della lingua attiva
    from vabs import tts
    tts.ensure_background(i18n.web_lang())   # voci della lingua attiva mancanti: si scaricano in sottofondo (impronte verificate)
    sock = systemd_socket()
    fresh = renew.Renewer() if sock is not None and idle_min > 0 else None   # solo dove systemd lo riaccende
    try:
        real = await srv.start(host, port, sock)
    except OSError as e:
        out(f"✗ porta {port} non disponibile ({e}): c'è già un V.A.B.S web acceso? (systemctl --user status vabs-web)")
        return 2
    out(f"V.A.B.S web in ascolto su http://{host}:{real} — cartella {workdir}")
    out(f"  da remoto: {public_url() or '(tailscale serve non configurato: ./vabs.sh --web-setup)'}")
    forever = asyncio.ensure_future(srv.serve_forever())
    try:
        while not forever.done():
            await asyncio.wait([forever], timeout=30)
            if fresh is not None and await fresh.ready(srv):
                out("il codice è cambiato: mi riavvio con quello nuovo (si riaccende alla prossima connessione)")
                renew.leave(srv)
                srv.server.close()   # prima si smette di ascoltare, poi si risponde a chi aspetta: la sua prossima richiesta è già per quello nuovo
                hub.close()
                await asyncio.wait([forever], timeout=8)
                forever.cancel()
                await asyncio.wait([forever], timeout=2)   # mai aspettare senza limite: chiude solo quando se ne vanno tutti, e un client fermo lasciava l'app spenta
                break
            if idle_min > 0 and srv.idle_for() > idle_min * 60:
                out(f"nessuna attività da {idle_min:g} minuti: mi spengo (si riaccende alla prossima connessione)")
                forever.cancel()
                await asyncio.wait([forever], timeout=2)
                break
    finally:
        store.release(agent.session.id)
    return 0


def systemd_socket() -> socket.socket | None:
    """Socket ereditato da systemd (LISTEN_FDS): il server è stato avviato da vabs-web.socket."""
    if os.getenv("LISTEN_PID") != str(os.getpid()) or int(os.getenv("LISTEN_FDS", "0") or 0) < 1:
        return None
    s = socket.socket(fileno=3)
    s.setblocking(False)
    return s


# ───────────────────────────── configurazione (tailscale, systemd) ─────────────────────────────
def _ts(*args: str, timeout: float = 20) -> tuple[int, str]:
    from . import osservice   # anche la CLI dentro le app Tailscale di macOS/Windows
    exe = osservice.tailscale_exe()
    if not exe:
        return 127, "tailscale non installato"
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired as e:   # tailscale a volte aspetta in silenzio: dillo con quel che ha scritto
        part = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return 124, (part.strip() + f"\n(tailscale non ha risposto in {int(timeout)} s)").strip()
    except OSError as e:
        return 1, str(e)


def ts_info() -> dict[str, Any]:
    rc, out = _ts("status", "--json")
    if rc != 0:
        return {"ok": False, "error": out}
    try:
        d = json.loads(out)
    except ValueError:
        return {"ok": False, "error": "risposta di tailscale non leggibile"}
    s = d.get("Self") or {}
    return {"ok": True, "state": d.get("BackendState"), "dns": (s.get("DNSName") or "").rstrip("."),
            "ips": s.get("TailscaleIPs") or [], "https": bool(d.get("CertDomains"))}


PAIR_TTL = 24 * 3600   # validità del link/QR di collegamento di --web-setup e /collega


def phone_link(data: Path, url: str, ttl: float = PAIR_TTL, run: Any = subprocess.run) -> tuple[str, list[str]]:
    """Link usa-e-getta + QR (righe di testo) per collegare un telefono: la UNICA procedura, usata da --web-setup e
    da /collega nella chat del PC. Il link porta un codice di collegamento, mai il token principale."""
    link = f"{url}/?t={websession.new_pair_code(data, ttl)}"
    qr: list[str] = []
    if shutil.which("qrencode"):
        try:
            r = run(["qrencode", "-t", "UTF8", "-m", "2", "-o", "-", link], capture_output=True, text=True, timeout=10)
            qr = r.stdout.rstrip("\n").splitlines() if r.returncode == 0 else []
        except (OSError, subprocess.SubprocessError):
            qr = []
    return link, qr


def pair_state(data: Path) -> list[str]:
    """Stato del collegamento per /collega stato: dispositivi fidati, sessioni dell'app, link ancora validi. Niente segreti."""
    from . import devices
    try:
        devs = devices.all_devices(data)
    except devices.DevicesError:
        return [devices.BROKEN]
    trusted = [d for d in devs.values() if d.get("trusted")]
    main = next((d.get("name", "?") for d in devs.values() if d.get("primary")), "")
    return [f"dispositivi fidati: {len(trusted)}" + (f" (★ principale: {main})" if main else ""),
            f"sessioni dell'app attive: {websession.count(data)}",
            f"link di collegamento ancora validi: {websession.pending_pair_codes(data)}",
            "codice d'accesso: " + ("presente" if token_path(data).is_file() else "MANCANTE → ./vabs.sh --web-setup")]


def public_url() -> str:
    """URL HTTPS se `tailscale serve` è già attivo verso V.A.B.S, altrimenti ''."""
    rc, out = _ts("serve", "status", timeout=5)
    if rc != 0 or "No serve config" in out:
        return ""
    for word in out.split():
        if word.startswith("https://"):
            return word.rstrip("/")
    return ""


IDLE_MIN = 30


def unit_text(python: str, main_py: str, workdir: Path, port: int) -> str:
    """Servizio SENZA [Install]: non parte all'accensione, lo avvia solo vabs-web.socket alla prima connessione."""
    return ("[Unit]\nDescription=V.A.B.S web (controllo remoto via Tailscale, avvio su richiesta)\n"
            "Requires=vabs-web.socket\nAfter=vabs-web.socket\n\n"
            f"[Service]\nExecStart={python} {main_py} --web --web-port {port} --web-idle {IDLE_MIN} --dir {workdir}\n"
            "Nice=10\nMemoryMax=700M\nEnvironment=PYTHONUNBUFFERED=1\n")


def socket_text(port: int) -> str:
    """Porta «dormiente» tenuta da systemd: 0% CPU, nessun processo V.A.B.S finché nessuno si collega."""
    return ("[Unit]\nDescription=V.A.B.S web: porta in attesa (avvia V.A.B.S solo quando ti colleghi)\n\n"
            f"[Socket]\nListenStream=127.0.0.1:{port}\n\n[Install]\nWantedBy=sockets.target\n")



def unit_dir() -> Path:
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"


def default_workdir(home: Path | None = None) -> Path:
    """cartella di lavoro di serie del servizio web: ~/progetti (0700), NON la home. Con la home come progetto la
    sandbox non può renderla privata (sandbox.home_private) e dal telefono sarebbe raggiungibile tutta."""
    p = (home or Path.home()) / "progetti"
    p.mkdir(mode=0o700, exist_ok=True)
    return p


def effective_workdir(units: Path | None = None) -> tuple[Path | None, list[Path]]:
    """--dir che systemd userà davvero per vabs-web: unità principale poi drop-in (vabs-web.service.d/*.conf in
    ordine), dove `ExecStart=` vuoto azzera e l'ultimo ExecStart vince. Restituisce (cartella, drop-in che la cambiano)."""
    units = units or unit_dir()
    files = [units / "vabs-web.service"] + sorted((units / "vabs-web.service.d").glob("*.conf"))
    line, overrides = "", []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            continue
        for ln in text.splitlines():
            k, _, v = ln.strip().partition("=")
            if k.strip() != "ExecStart":
                continue
            line = v.strip()
            if f.parent.name == "vabs-web.service.d" and f not in overrides:
                overrides.append(f)
    m = re.search(r"--dir\s+(\S+)", line)
    if not m:
        return None, overrides
    raw = m.group(1).replace("%h", str(Path.home()))   # specificatore systemd: la home dell'utente
    return Path(os.path.expanduser(raw)), overrides


def workdir_exposes_home(workdir: Path | None, home: Path | None = None) -> bool:
    """vero se la cartella è la home o la contiene (la home privata della gabbia non può essere la home stessa)."""
    if workdir is None:
        return False
    from .sandbox import home_private
    home = Path(os.path.realpath(home or Path.home()))
    return not home_private(Path(os.path.realpath(workdir)), home)


def install_units(home: Path, workdir: Path, port: int = DEFAULT_PORT, run: Any = subprocess.run) -> Any:
    """Scrive vabs-web.service + vabs-web.socket e attiva la porta in attesa. Restituisce l'esito di systemctl enable.
    I drop-in in vabs-web.service.d (l'override con --dir) non si toccano: se cambiano ExecStart, vincono loro."""
    from . import osservice
    if (os_name := osservice.current()) != "linux":   # niente porta «dormiente»: servizio leggero all'accesso
        from types import SimpleNamespace
        argv = [osservice.python_for(home, os_name, windowless=True), str(home / "main.py"), "--web", "--web-port",
                str(port), "--dir", str(workdir)]
        from .config import data_dir
        ok, where = osservice.install("web", argv, home, data_dir(), at_login=True, keep_alive=True, os_name=os_name, run=run)
        if ok:
            osservice.start_now("web", argv, home, os_name, run=run)
        return SimpleNamespace(returncode=0 if ok else 1, stdout=where, stderr="" if ok else where)
    udir = unit_dir()
    udir.mkdir(parents=True, exist_ok=True)
    py = home / ".venv" / "bin" / "python"
    run(["systemctl", "--user", "disable", "--now", "vabs-web.service"], capture_output=True, text=True)  # versioni vecchie
    (udir / "vabs-web.service").write_text(unit_text(str(py if py.exists() else "python3"), str(home / "main.py"), workdir, port))
    (udir / "vabs-web.socket").write_text(socket_text(port))
    run(["systemctl", "--user", "daemon-reload"], capture_output=True, text=True)
    return run(["systemctl", "--user", "enable", "--now", "vabs-web.socket"], capture_output=True, text=True)


def setup(home: Path, data: Path, workdir: Path, port: int = DEFAULT_PORT,
          out: Any = print, run: Any = subprocess.run) -> int:
    """Configura tutto quello che si può senza sudo e spiega con precisione il resto. 0 = pronto, 1 = manca qualcosa."""
    todo: list[str] = []
    ensure_token(data)
    out(f"✓ token di accesso: {token_path(data)} (permessi 0600)")
    # 1. servizio systemd utente
    r = install_units(home, workdir, port, run)
    real, overrides = effective_workdir()
    if overrides:   # l'override non si sovrascrive; si dice quale cartella userà davvero il servizio
        out(f"ℹ override mantenuto ({', '.join(str(o) for o in overrides)}): cartella effettiva {real}")
    if workdir_exposes_home(real):   # scelta esplicita dell'utente: si avvisa, l'esito di setup non cambia
        out(f"⚠ il servizio web lavora su {real}: la home non può essere privata nella sandbox → meglio --dir ~/progetti")
    from . import osservice
    if r.returncode == 0 and osservice.current() != "linux":
        out(f"✓ servizio web: parte a ogni accesso, a bassa priorità ({r.stdout})")
        out("  (su Linux c'è solo una porta in attesa a 0% CPU; su macOS/Windows il server resta acceso ma fermo)")
    elif r.returncode == 0:
        out(f"✓ avvio su richiesta: V.A.B.S web parte quando ti colleghi e si spegne dopo {IDLE_MIN} min di inattività")
        out("  (all'accensione del PC non parte nulla: systemd tiene solo la porta in attesa, 0% CPU)")
    else:
        todo.append(f"socket non attivato: {(r.stderr or r.stdout).strip()[:200]}")
    # 2. tailscale serve (HTTPS valido: serve al microfono del browser)
    info = ts_info()
    url = ""
    if not info.get("ok"):
        todo.append(f"Tailscale: {info.get('error')} → installalo da https://tailscale.com/download")
    elif info.get("state") != "Running":
        todo.append(f"Tailscale è «{info.get('state')}»: " + ("esegui  sudo tailscale up" if osservice.current() == "linux"
                                                               else "apri l'app Tailscale e accedi"))
    else:
        if not info.get("https"):
            todo.append("abilita «HTTPS Certificates» in https://login.tailscale.com/admin/dns (serve per il microfono)")
        rc, msg = _ts("serve", "--bg", f"http://127.0.0.1:{port}", timeout=30)
        url = public_url()
        if rc == 0 and url:
            out(f"✓ tailscale serve attivo: {url}")
        else:
            low = msg.lower()
            if "access denied" in low or "operator" in low or "permission" in low:
                todo.append(f"permetti a {os.getenv('USER', 'te')} di usare tailscale serve:  sudo tailscale set --operator=$USER  (poi rilancia --web-setup)")
            elif "https" in low or "cert" in low:
                todo.append("HTTPS non abilitato nella tailnet: https://login.tailscale.com/admin/dns → HTTPS Certificates → Enable")
            else:
                todo.append(f"tailscale serve: {msg[:300]}")
        if not url and info.get("ips"):
            url = f"http://{info['dns'] or info['ips'][0]}"
            out(f"  (ripiego senza HTTPS: {url} non è raggiungibile finché serve non è attivo)")
    # 3. telefono
    if url.startswith("https://"):
        link, qr = phone_link(data, url, PAIR_TTL, run)   # codice usa-e-getta, non il token
        out(f"\nTelefono (con l'app Tailscale accesa): apri questo link una volta, poi «Aggiungi a schermata Home»:\n  {link}")
        for line in qr:
            out(line)
    if todo:
        out("\nDa fare (una volta sola):")
        for i, t in enumerate(todo, 1):
            out(f"  {i}. {t}")
        return 1
    out("\nTutto pronto.")
    return 0
