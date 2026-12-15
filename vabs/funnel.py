"""
funnel.py — link dell'app raggiungibile da QUALSIASI telefono, anche senza l'app Tailscale (scelta utente 2026-12-09).

Usa Tailscale Funnel (gratis): stesso indirizzo https://…ts.net, ma aperto a internet e solo PER QUALCHE ORA:
  ./vabs.sh --web-pubblico [ORE]   accende (default 3 h) e stampa link + QR · --web-pubblico off · --web-pubblico stato
Lo spegnimento automatico è un timer systemd utente (vabs-funnel-off) che chiama direttamente tailscale: funziona anche
se V.A.B.S è spento. In più il server rifiuta le richieste arrivate da internet dopo la scadenza (header di Funnel).
Accessi «come oggi»: senza il token del link → 401; senza password → al massimo la chat vocale ospite (se accesa);
ogni dispositivo nuovo fa partire una notifica al telefono principale.
"""
from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

HEADER = "tailscale-funnel-request"   # tailscaled lo aggiunge alle richieste arrivate da internet via Funnel
UNIT = "vabs-funnel-off"
DEFAULT_HOURS = 3.0
PAIR_TTL = 30 * 60   # un link/QR di collegamento vale 30 minuti (e pochi ingressi)
MAX_HOURS = 24.0


def state_path(data: Path) -> Path:
    return data / "funnel.json"


def until(data: Path) -> float:
    try:
        return float(json.loads(state_path(data).read_text()).get("until", 0))
    except (OSError, ValueError, AttributeError):
        return 0.0


def is_on(data: Path, now: float | None = None) -> bool:
    return until(data) > (time.time() if now is None else now)


def from_internet(headers: dict[str, str]) -> bool:
    return HEADER in headers


def _tailscale() -> str:
    from vabs import osservice   # anche la CLI dentro le app Tailscale di macOS/Windows
    return osservice.tailscale_exe() or "tailscale"


def off_script(port: int, data: Path) -> str:
    """Comandi di spegnimento: via il Funnel, di nuovo `tailscale serve` solo nella tailnet, via lo stato."""
    ts = shlex.quote(_tailscale())
    return (f"{ts} funnel --https=443 off; {ts} serve --bg http://127.0.0.1:{int(port)}; "
            f"rm -f {shlex.quote(str(state_path(data)))}")


def explain(msg: str) -> str:
    low = msg.lower()
    if "funnel" in low and ("not" in low or "attr" in low or "policy" in low or "enable" in low):
        return ("Funnel non è permesso nella tua tailnet: apri https://login.tailscale.com/admin/acls e accetta "
                "«Enable Funnel» (o aggiungi nodeAttrs funnel), poi riprova. Dettaglio: " + msg[:200])
    if "access denied" in low or "operator" in low or "permission" in low:
        return "permetti al tuo utente di usare tailscale:  sudo tailscale set --operator=$USER  (dettaglio: " + msg[:150] + ")"
    return msg[:300] or "errore sconosciuto di tailscale"


def funnel_allowed(ts: Any) -> tuple[bool | None, str]:
    """(True/False, id del nodo) dalle capacità del nodo; None se non si sa (allora si prova lo stesso)."""
    rc, out = ts("status", "--json", timeout=10)
    if rc != 0:
        return None, ""
    try:
        me = json.loads(out).get("Self") or {}
    except ValueError:
        return None, ""
    caps = list((me.get("CapMap") or {}).keys()) + list(me.get("Capabilities") or [])
    return any("funnel" in str(c).lower() for c in caps), str(me.get("ID") or "")


def on(data: Path, port: int, hours: float = DEFAULT_HOURS, ts: Any = None, run: Any = subprocess.run,
       now: float | None = None) -> tuple[bool, str]:
    """Accende il link pubblico per `hours` ore (1 minuto … 24 h). Ritorna (ok, messaggio)."""
    from vabs import webui
    ts = ts or webui._ts
    hours = max(1 / 60, min(float(hours), MAX_HOURS))
    allowed, node = funnel_allowed(ts)
    if allowed is False:   # senza permesso tailscale funnel resta appeso in silenzio
        return False, ("Funnel non è ancora permesso nella tua tailnet (si fa una volta sola): apri "
                       + (f"https://login.tailscale.com/f/funnel?node={node}" if node else "https://login.tailscale.com/admin/acls")
                       + " e conferma «Enable Funnel», poi rilancia ./vabs.sh --web-pubblico")
    rc, msg = ts("funnel", "--bg", "--yes", f"http://127.0.0.1:{int(port)}", timeout=30)
    if rc != 0:
        return False, explain(msg)
    end = (time.time() if now is None else now) + hours * 3600
    end = max(end, until(data))   # già acceso (da PC o telefono) → si allunga, non si accorcia
    hours = (end - (time.time() if now is None else now)) / 3600
    data.mkdir(parents=True, exist_ok=True)
    state_path(data).write_text(json.dumps({"until": end, "port": int(port)}))
    from vabs import osservice
    if osservice.current() != "linux":   # niente systemd-run → processo staccato che aspetta e spegne
        ts_exe = _tailscale()
        osservice.delayed("funnel-off", end - (time.time() if now is None else now),
                          [[ts_exe, "funnel", "--https=443", "off"], [ts_exe, "serve", "--bg", f"http://127.0.0.1:{int(port)}"]],
                          data)
        return True, (f"link pubblico ACCESO fino alle {time.strftime('%H:%M', time.localtime(end))} (si spegne da solo; "
                      "se il PC si riavvia prima, chi arriva da internet viene comunque rifiutato: spegnilo con --web-public off)")
    run(["systemctl", "--user", "stop", f"{UNIT}.timer"], capture_output=True)   # un timer vecchio non deve spegnerlo prima
    run(["systemctl", "--user", "reset-failed", f"{UNIT}.service"], capture_output=True)
    r = run(["systemd-run", "--user", f"--unit={UNIT}", "--collect", f"--on-active={int(hours * 3600)}",
             "sh", "-c", off_script(port, data)], capture_output=True, text=True)
    when = time.strftime("%H:%M", time.localtime(end))
    if getattr(r, "returncode", 1) != 0:
        return True, (f"link pubblico ACCESO fino alle {when}, ma il timer di spegnimento non è partito "
                      f"({(getattr(r, 'stderr', '') or '').strip()[:120]}): spegnilo tu con --web-pubblico off "
                      "(dopo la scadenza il server rifiuta comunque chi arriva da internet)")
    return True, f"link pubblico ACCESO fino alle {when} (si spegne da solo)"


def off(data: Path, port: int, ts: Any = None, run: Any = subprocess.run) -> tuple[bool, str]:
    from vabs import webui
    ts = ts or webui._ts
    from vabs import osservice
    if osservice.current() != "linux":
        osservice.cancel_delayed("funnel-off", data)
    else:
        run(["systemctl", "--user", "stop", f"{UNIT}.timer"], capture_output=True)
    ts("funnel", "--https=443", "off", timeout=30)
    rc, msg = ts("serve", "--bg", f"http://127.0.0.1:{int(port)}", timeout=30)
    try:
        state_path(data).unlink()
    except OSError:
        pass
    if rc != 0:
        return False, "Funnel spento, ma tailscale serve non è ripartito: " + explain(msg) + " → rilancia --web-setup"
    return True, "link pubblico SPENTO: l'app funziona di nuovo solo con Tailscale"


def status(data: Path, ts: Any = None) -> str:
    from vabs import webui
    ts = ts or webui._ts
    rc, out = ts("funnel", "status", timeout=10)
    live = rc == 0 and "funnel on" in out.lower()
    end = until(data)
    if live and end > time.time():
        return f"link pubblico ACCESO fino alle {time.strftime('%H:%M', time.localtime(end))}"
    if live:
        return ("ATTENZIONE: Funnel acceso senza scadenza valida (aperto fuori da V.A.B.S o timer saltato): chi arriva da "
                "internet viene comunque rifiutato. Chiudilo: /collega off (telefono) o ./vabs.sh --web-pubblico off (PC)")
    return "link pubblico spento (l'app funziona solo con Tailscale)"


def qr_svg(text: str, run: Any = subprocess.run) -> str:
    """QR come data-URI SVG (qrencode, gratuito, già usato da --web-setup); '' se non c'è."""
    import base64
    if not shutil.which("qrencode"):
        return ""
    try:
        r = run(["qrencode", "-t", "SVG", "-m", "2", "-o", "-", text], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    out = r.stdout if isinstance(r.stdout, bytes) else (r.stdout or "").encode()
    return "data:image/svg+xml;base64," + base64.b64encode(out).decode() if r.returncode == 0 and out else ""


def pair_code(data: Path) -> str:
    """nel link/QR un codice usa-e-getta (PAIR_TTL, pochi ingressi), mai il token principale."""
    from vabs import websession
    return websession.new_pair_code(data, PAIR_TTL)


def pair(data: Path, port: int, hours: float = DEFAULT_HOURS, ts: Any = None, run: Any = subprocess.run,
         url: str | None = None) -> dict[str, Any]:
    """«/collega» dal telefono principale: accende il link pubblico e ridà link + QR da mostrare nell'app."""
    from vabs import webui
    ok, msg = on(data, port, hours, ts=ts, run=run)
    url = webui.public_url() if url is None else url
    if not url.startswith("https://"):
        return {"ok": False, "msg": msg if not ok else "tailscale serve non attivo: sul PC ./vabs.sh --web-setup"}
    link = f"{url}/?t={pair_code(data)}"
    return {"ok": True, "public": ok, "msg": msg if ok else msg + " — il link funziona solo per telefoni con Tailscale",
            "link": link, "qr": qr_svg(link, run=run)}


def cli(arg: str, data: Path, port: int, out: Any = print, run: Any = subprocess.run) -> int:
    from vabs import webui
    a = (arg or "").strip().lower()
    if a in ("off", "spegni", "no"):
        ok, msg = off(data, port, run=run)
        out(("✓ " if ok else "✗ ") + msg)
        return 0 if ok else 1
    if a in ("stato", "status"):
        out(status(data))
        return 0
    try:
        hours = float(a.replace(",", ".")) if a else DEFAULT_HOURS
    except ValueError:
        out("uso: --web-pubblico [ORE] | off | stato")
        return 2
    ok, msg = on(data, port, hours, run=run)
    out(("✓ " if ok else "✗ ") + msg)
    if not ok:
        return 1
    url = webui.public_url()
    if url.startswith("https://"):
        link = f"{url}/?t={pair_code(data)}"
        out(f"\nQualsiasi telefono (anche senza Tailscale): apri questo link. Per usare tutto serve la password;\n"
            f"ogni dispositivo nuovo ti arriva come notifica sul telefono principale.\n  {link}")
        if shutil.which("qrencode"):
            run(["qrencode", "-t", "ANSIUTF8", link])
    out("Spegnere prima: ./vabs.sh --web-pubblico off")
    return 0
