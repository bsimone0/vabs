"""Dispositivi (G9): elenco con nome, fiducia e approvazione dal telefono principale.

- Ogni browser che apre l'app riceve un cookie `vabs_d` = id firmato (HMAC col segreto LOCALE data/web_secret,
  prima col token dell'app, che ogni ospite conosce), valido 1 anno.
- BLOCCATO = tutte le sue sessioni revocate e niente nuovo accesso da quel dispositivo; con il link pubblico
  acceso un dispositivo nuovo non fidato resta IN ATTESA finché il principale non lo lascia entrare (`admitted`).
- data/devices.json (0600): {"devices": {id: {name, kind, trusted, primary, created, seen, ua, asked}}}.
- FIDATO = può usare la chat completa (file del PC, modelli, comandi «/»). Lo decide SOLO un dispositivo già
  fidato (notifica «nuovo dispositivo: fidarsi?» → Sì/No nell'app) oppure il PC (`./vabs.sh --dispositivi`).
- Avvio: se nessun dispositivo è ancora fidato, il primo che entra con la password admin diventa fidato e principale
  (è il telefono già collegato). Da lì in poi ogni nuovo dispositivo aspetta l'approvazione.
- NON FIDATO = ospite: chat separata coi soli modelli gratuiti e strumenti web; niente file del PC, niente
  informazioni sui modelli o su come è fatto V.A.B.S, niente comandi «/» (vedi webui.GuestChat).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

FILE = "devices.json"
COOKIE = "vabs_d"
DAYS = 365
ASK_EVERY = 6 * 3600          # una notifica di approvazione ogni 6 ore al massimo per dispositivo
MAX_DEVICES = 50


def _load(data: Path) -> dict[str, Any]:
    try:
        d = json.loads((data / FILE).read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("devices"), dict):
            return d
    except (OSError, ValueError):
        pass
    return {"devices": {}}


def _save(data: Path, d: dict[str, Any]) -> None:
    data.mkdir(parents=True, exist_ok=True)
    tmp = data / (FILE + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(tmp, data / FILE)


def _sig(key: bytes, did: str) -> str:
    return hmac.new(key, b"device:" + did.encode(), hashlib.sha256).hexdigest()[:32]


def cookie_value(data: Path, did: str) -> str:
    from . import websession
    return f"{did}.{_sig(websession.secret(data), did)}"


def _split(value: str) -> tuple[str, str]:
    did, _, sig = (value or "").partition(".")
    return (did, sig) if did and len(did) == 16 and did.isalnum() else ("", "")


def parse_cookie(data: Path, value: str) -> str:
    """id del dispositivo se il cookie è firmato bene col segreto locale, altrimenti ''.
    il segreto nasce QUI, anche senza cookie, cioè prima che una richiesta registri un dispositivo nuovo: prima
    nasceva solo al primo cookie_value, dopo touch, e il primo dispositivo di un'installazione nuova veniva segnato
    «legacy» (falsificabile una volta da chi ha il token)."""
    from . import websession
    key = websession.secret(data)
    did, sig = _split(value)
    return did if did and hmac.compare_digest(sig, _sig(key, did)) else ""


def legacy_days() -> float:
    """giorni in cui un vecchio cookie (firmato col token) vale ancora UNA volta. VABS_LEGACY_DAYS, di serie 14."""
    try:
        return max(0.0, float(os.getenv("VABS_LEGACY_DAYS", "14")))
    except ValueError:
        return 14.0


def mark_legacy(data: Path, now: float | None = None) -> None:
    """dispositivi registrati prima del segreto locale → accettati UNA volta col vecchio cookie.
    con la data, così il passaggio scade (legacy_days)."""
    d = _load(data)
    if d["devices"]:
        t = time.time() if now is None else now
        for v in d["devices"].values():
            v["legacy"] = t
        _save(data, d)


def _legacy_since(dev: dict[str, Any], now: float) -> float | None:
    v = dev.get("legacy")
    if v is True:                       # formato di (senza data): la finestra parte dal primo controllo
        return None
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def expire_legacy(data: Path, now: float | None = None) -> int:
    """toglie i segni legacy scaduti; quelli di (True) ricevono la data di oggi. Restituisce quanti ne toglie."""
    now = time.time() if now is None else now
    d = _load(data)
    gone, changed = 0, False
    for v in d["devices"].values():
        if "legacy" not in v:
            continue
        since = _legacy_since(v, now)
        if since is None:
            v["legacy"], changed = now, True
        elif now - since > legacy_days() * 86400:
            v.pop("legacy", None)
            gone, changed = gone + 1, True
    if changed:
        _save(data, d)
    return gone


def close_legacy(data: Path) -> int:
    """dal PC (--dispositivi chiudi-vecchi): nessun vecchio cookie vale più. Restituisce quanti segni toglie."""
    d = _load(data)
    n = sum(1 for v in d["devices"].values() if v.pop("legacy", None) is not None)
    if n:
        _save(data, d)
    return n


def legacy_count(data: Path) -> tuple[int, float | None]:
    """(dispositivi ancora col passaggio legacy, scadenza più lontana o None)."""
    ts = [_legacy_since(v, 0) for v in all_devices(data).values() if "legacy" in v]
    left = [t + legacy_days() * 86400 for t in ts if t is not None]
    return len(ts), (max(left) if left else None)


def parse_legacy(data: Path, token: str, value: str, now: float | None = None) -> str:
    """Vecchio cookie (firmato col token, prima di): vale una sola volta e solo per un dispositivo registrato
    prima dell'aggiornamento; chi lo usa riceve subito il cookie nuovo. solo entro legacy_days dal segno."""
    did, sig = _split(value)
    if not did:
        return ""
    expire_legacy(data, now)
    d = _load(data)
    dev = d["devices"].get(did)
    if not dev or "legacy" not in dev or not hmac.compare_digest(sig, _sig(token.encode(), did)):
        return ""
    dev.pop("legacy", None)
    _save(data, d)
    return did


def is_admitted(data: Path, did: str) -> bool:
    """Può usare l'app senza essere fidato (ospite lasciato entrare dal principale). Vale anche per i fidati."""
    dev = get(data, did)
    return bool(dev and not dev.get("blocked") and (dev.get("trusted") or dev.get("admitted")))


def set_admitted(data: Path, did: str, ok: bool = True) -> bool:
    d = _load(data)
    dev = d["devices"].get(did)
    if not dev or dev.get("blocked"):
        return False
    dev["admitted"] = bool(ok)
    _save(data, d)
    return True


def guess_kind(ua: str) -> str:
    u = (ua or "").lower()
    return "telefono" if any(k in u for k in ("iphone", "android", "mobile")) else "computer"


CHANNEL_ORDER = {"app": 0, "pc": 1, "web": 2}


def channel(dev: dict[str, Any]) -> str:
    """«app» = l'app Android (WebView: «; wv)» nello user-agent), «pc» = l'app desktop («VabsDesktop» nello user-agent),
    «web» = qualsiasi browser/PWA. Serve a tenere UN principale per canale."""
    u = str(dev.get("ua", "")).lower()
    if "vabsdesktop" in u:
        return "pc"
    return "app" if ("; wv)" in u or "vabsapp" in u) else "web"


def guess_name(ua: str) -> str:
    u = (ua or "").lower()
    for key, name in (("iphone", "iPhone"), ("ipad", "iPad"), ("android", "Android"), ("windows", "PC Windows"),
                      ("mac os", "Mac"), ("linux", "PC Linux")):
        if key in u:
            return name
    return "dispositivo"


def get(data: Path, did: str) -> dict[str, Any] | None:
    return _load(data)["devices"].get(did) if did else None


def all_devices(data: Path) -> dict[str, dict[str, Any]]:
    return _load(data)["devices"]


def is_trusted(data: Path, did: str) -> bool:
    dev = get(data, did)
    return bool(dev and dev.get("trusted"))


def touch(data: Path, did: str, ua: str = "", now: float | None = None) -> tuple[str, bool]:
    """Registra/aggiorna il dispositivo. did vuoto o sconosciuto → nuovo id. Ritorna (id, nuovo)."""
    now = time.time() if now is None else now
    d = _load(data)
    devs = d["devices"]
    new = not did or did not in devs
    if new:
        did = did if did and len(did) == 16 and did.isalnum() else secrets.token_hex(8)
        if len(devs) >= MAX_DEVICES:   # i non fidati più vecchi lasciano il posto
            old = sorted((k for k, v in devs.items() if not v.get("trusted")), key=lambda k: devs[k].get("seen", 0))
            for k in old[: len(devs) - MAX_DEVICES + 1]:
                del devs[k]
        devs[did] = {"name": guess_name(ua), "kind": guess_kind(ua), "trusted": False, "primary": False,
                     "created": int(now), "seen": int(now), "ua": (ua or "")[:160], "asked": 0}
        _save(data, d)
    elif now - devs[did].get("seen", 0) > 60:
        devs[did]["seen"] = int(now)
        _save(data, d)
    return did, new


def bootstrap(data: Path, did: str) -> bool:
    """Nessun dispositivo fidato ancora: questo (entrato con la password admin) diventa fidato e principale."""
    d = _load(data)
    devs = d["devices"]
    if did not in devs or any(v.get("trusted") for v in devs.values()):
        return False
    devs[did].update(trusted=True, primary=True)
    _save(data, d)
    return True


def should_ask(data: Path, did: str, now: float | None = None) -> bool:
    """True (e segna l'ora) se va mandata la richiesta di approvazione per questo dispositivo."""
    now = time.time() if now is None else now
    d = _load(data)
    dev = d["devices"].get(did)
    if not dev or dev.get("trusted") or dev.get("denied") or now - dev.get("asked", 0) < ASK_EVERY:
        return False
    dev["asked"] = int(now)
    _save(data, d)
    return True


def set_trust(data: Path, did: str, ok: bool, name: str = "") -> bool:
    """Sì = fidato (con nome); No = resta ospite. Il principale non si può togliere da qui (si cambia con make_primary)."""
    d = _load(data)
    dev = d["devices"].get(did)
    if not dev or (dev.get("primary") and not ok):
        return False
    dev["trusted"] = bool(ok)
    dev["admitted"] = True          # risposto (Sì o «resta ospite») = lasciato entrare
    dev["denied"] = not ok          # rifiutato/revocato: niente più richieste (per richiederlo: toglierlo dall'elenco)
    dev["asked"] = int(time.time())
    if name.strip():
        dev["name"] = name.strip()[:40]
    _save(data, d)
    from . import websession
    if ok:
        websession.extend_admin(data, did, True)
    else:   # revoca = sessioni admin del dispositivo CANCELLATE (anche i cookie copiati), da app e da PC
        websession.revoke_device(data, did, "admin")
    return True


def rename(data: Path, did: str, name: str) -> bool:
    d = _load(data)
    dev = d["devices"].get(did)
    if not dev or not name.strip():
        return False
    dev["name"] = name.strip()[:40]
    _save(data, d)
    return True


def is_blocked(data: Path, did: str) -> bool:
    dev = get(data, did)
    return bool(dev and dev.get("blocked"))


def set_blocked(data: Path, did: str, on: bool) -> bool:
    """il principale blocca un dispositivo (perde fiducia e accesso). Il principale non si blocca."""
    d = _load(data)
    dev = d["devices"].get(did)
    if not dev or dev.get("primary"):
        return False
    dev["blocked"] = bool(on)
    if on:
        dev["trusted"] = dev["admitted"] = False
    _save(data, d)
    if on:   # il blocco chiude SUBITO ogni sessione del dispositivo (anche i cookie copiati altrove)
        from . import websession
        websession.revoke_device(data, did)
    return True


GUEST_TERMS_VERSION = "2026-12-16"   # cambiala a mano quando cambiano le condizioni ESTERNE (OpenRouter, Groq, fornitori dei modelli): terms_version() rileva da solo solo testo informativa e modelli


def terms_version(data: Path) -> str:
    """versione REALE delle condizioni agli ospiti = costante + testo dell'informativa (locale o di serie)
    + elenco dei modelli ammessi. Cambia uno dei tre → chi aveva accettato deve accettare di nuovo."""
    import hashlib
    from . import provider_terms
    local = Path(data) / "privacy.html"
    src = local if local.is_file() else Path(__file__).resolve().parent / "web_static" / "privacy.html"
    try:
        txt = src.read_bytes()
    except OSError:
        txt = b""
    h = hashlib.sha256()
    for part in (GUEST_TERMS_VERSION.encode(), txt, ",".join(sorted(provider_terms.guest_models())).encode()):
        h.update(part + b"\0")
    return f"{GUEST_TERMS_VERSION}-{h.hexdigest()[:10]}"


def guest_acked(data: Path, did: str) -> bool:
    """l'ospite ha dichiarato di essere maggiorenne e ha accettato le condizioni (provider, modelli, privacy).
    vale solo per la versione ATTUALE delle condizioni (guest_ack_v), non per una vecchia."""
    dev = get(data, did)
    return bool(dev and dev.get("guest_ack") and dev.get("guest_ack_v") == terms_version(data))


def set_guest_ack(data: Path, did: str) -> bool:
    d = _load(data)
    dev = d["devices"].get(did)
    if not dev:
        return False
    dev["guest_ack"] = int(time.time())
    dev["guest_ack_v"] = terms_version(data)   # quale versione delle condizioni (privacy.html) ha visto   # solo la data: nessuna data di nascita (minimizzazione)
    _save(data, d)
    return True


def remove(data: Path, did: str) -> bool:
    d = _load(data)
    dev = d["devices"].get(did)
    if not dev or dev.get("primary"):
        return False
    del d["devices"][did]
    _save(data, d)
    from . import websession
    websession.revoke_device(data, did)
    return True


def make_primary(data: Path, did: str) -> bool:
    d = _load(data)
    dev = d["devices"].get(did)
    if not dev or not dev.get("trusted"):
        return False
    for v in d["devices"].values():   # un principale PER CANALE (uno app, uno web): l'altro canale non cambia
        if channel(v) == channel(dev):
            v["primary"] = False
    dev["primary"] = True
    _save(data, d)
    return True


def find(data: Path, ref: str) -> str:
    """id da id, prefisso di id o nome (senza maiuscole). '' se ambiguo o assente."""
    ref = ref.strip().lower()
    if not ref:   # un ID vuoto prendeva l'unico dispositivo (il telefono principale)
        return ""
    devs = all_devices(data)
    if ref in devs:
        return ref
    hits = [k for k, v in devs.items() if k.startswith(ref) or str(v.get("name", "")).lower() == ref]
    return hits[0] if len(hits) == 1 else ""


PC = "pc"   # destinazione «questo computer» (avviso sul desktop con notify-send)


def targets(data: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """G9b: destinazioni possibili per gli avvisi (computer + dispositivi FIDATI) e quelle preselezionate (computer + principale)."""
    opts, pre = [(PC, "💻 questo computer (avviso sul desktop)")], [PC]
    for v in public_list(data):
        if v["trusted"]:
            opts.append((v["id"], f"{'📱' if v['kind'] == 'telefono' else '💻'} {v['name']}" + (" ★" if v["primary"] else "")))
            if v["primary"]:
                pre.append(v["id"])
    return opts, pre


def target_names(data: Path, ids: list[str] | None) -> str:
    if ids is None:
        return "tutti"
    names = dict(targets(data)[0])
    return ", ".join(names.get(i, "?").split(" ", 1)[-1].replace(" (avviso sul desktop)", "") for i in ids) or "nessuno"


def parse_choice(ans: str, options: list[tuple[str, str]], pre: list[str]) -> list[str]:
    """Risposta testuale a una scelta multipla: '' = preselezionati, '0' = nessuno, '1,3' / '1 3' = quelle voci."""
    ans = ans.strip()
    if not ans:
        return list(pre)
    out: list[str] = []
    for tok in ans.replace(",", " ").split():
        if tok.isdigit() and 1 <= int(tok) <= len(options) and options[int(tok) - 1][0] not in out:
            out.append(options[int(tok) - 1][0])
    return out


def public_list(data: Path, me: str = "") -> list[dict[str, Any]]:
    out = []
    for k, v in sorted(all_devices(data).items(), key=lambda kv: (CHANNEL_ORDER.get(channel(kv[1]), 9), not kv[1].get("primary"), not kv[1].get("trusted"),
                                                                  -kv[1].get("seen", 0))):
        out.append({"id": k, "name": v.get("name", ""), "kind": v.get("kind", ""), "trusted": bool(v.get("trusted")),
                    "primary": bool(v.get("primary")), "seen": v.get("seen", 0), "me": k == me, "via": channel(v),
                    "blocked": bool(v.get("blocked"))})
    return out


def lines(data: Path) -> list[str]:
    rows = []
    for v in public_list(data):
        tag = ("★ principale " + v["via"]) if v["primary"] else ("fidato" if v["trusted"] else "NON fidato")
        seen = time.strftime("%d/%m %H:%M", time.localtime(v["seen"])) if v["seen"] else "-"
        rows.append(f"{v['id'][:6]}  {v['name']:<20} {v['kind']:<9} {tag:<13} visto {seen}")
    return rows or ["(nessun dispositivo: apri l'app dal telefono)"]


def _revoke(data: Path, did: str) -> bool:
    """Fiducia tolta dal PC: stessa strada dell'app (set_trust chiude le sessioni admin del dispositivo)."""
    return set_trust(data, did, False)


def cli(data: Path, args: list[str], out: Any = print) -> int:
    """./vabs.sh --dispositivi [fidati|revoca|nome|principale|togli ID [NOME]] — dal PC, sempre autorizzato."""
    if not args:
        for ln in lines(data):
            out(ln)
        out("comandi: --dispositivi fidati ID [NOME] · revoca ID · blocca ID · sblocca ID · nome ID NOME · principale ID · togli ID"
            " · chiudi-vecchi")
        return 0
    act, ref, rest = args[0], (args[1] if len(args) > 1 else ""), " ".join(args[2:])
    if act == "chiudi-vecchi":   # fine immediata del passaggio dai vecchi cookie (dopo)
        out(f"✓ vecchi cookie non più validi ({close_legacy(data)} dispositivi)")
        return 0
    did = find(data, ref)
    if not did:
        out(f"✗ dispositivo «{ref}» non trovato o ambiguo")
        return 1
    ok = {"fidati": lambda: set_trust(data, did, True, rest), "revoca": lambda: _revoke(data, did),
          "blocca": lambda: set_blocked(data, did, True), "sblocca": lambda: set_blocked(data, did, False),
          "nome": lambda: rename(data, did, rest), "principale": lambda: make_primary(data, did),
          "togli": lambda: remove(data, did)}.get(act, lambda: None)()
    if ok is None:
        out(f"✗ azione sconosciuta: {act}")
        return 1
    out("✓ fatto" if ok else "✗ non possibile (il principale non si revoca/toglie; principale solo se fidato)")
    return 0 if ok else 1
