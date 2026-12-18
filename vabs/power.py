"""
power.py — spegnere il PC dal telefono in modo pulito (richiesta utente 2026-12-09: meglio che staccare la ciabatta).

«/spegni [MINUTI|annulla|stato]» nell'app (solo admin): timer systemd utente `vabs-poweroff` → `systemctl poweroff`
(su macOS «System Events» shut down, su Windows shutdown /s, con un processo che aspetta; logind/polkit: per l'utente con la sessione attiva non serve password). Default 1 minuto: la risposta arriva al
telefono e c'è tempo per «/spegni annulla». Dopo lo spegnimento il PC si riaccende solo a mano (o con la presa smart).
"""
from __future__ import annotations

import subprocess
import time
from typing import Any

UNIT = "vabs-poweroff"
DEFAULT_MIN = 1.0
MAX_MIN = 24 * 60.0
_LOGIN1 = ["busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager"]


def can_poweroff(run: Any = subprocess.run) -> str:
    """'yes' | 'challenge' (serve password) | 'no' | '' (non si sa)."""
    try:
        r = run(_LOGIN1 + ["CanPowerOff"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    out = (getattr(r, "stdout", "") or "").strip()
    return out.split('"')[1] if getattr(r, "returncode", 1) == 0 and out.count('"') >= 2 else ""


def _other() -> str:
    from . import osservice   # macOS (System Events) e Windows (shutdown /s)
    return "" if osservice.current() == "linux" else osservice.current()


def _data() -> Any:
    from .config import data_dir
    return data_dir()


def pending(run: Any = subprocess.run) -> bool:
    if _other():
        from . import osservice
        return osservice.pending_delayed("poweroff", _data()) > 0
    try:
        r = run(["systemctl", "--user", "is-active", f"{UNIT}.timer"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return (getattr(r, "stdout", "") or "").strip() == "active"


def schedule(minutes: float = DEFAULT_MIN, run: Any = subprocess.run, now: float | None = None) -> tuple[bool, str]:
    minutes = max(0.25, min(float(minutes), MAX_MIN))
    if os_name := _other():
        from . import osservice
        end = osservice.delayed("poweroff", minutes * 60, osservice.poweroff_cmds(os_name), _data(), now=now)
        return True, f"il PC si spegne alle {time.strftime('%H:%M:%S', time.localtime(end))}. Per fermarlo: /spegni annulla"
    can = can_poweroff(run)
    if can in ("challenge", "no"):
        return False, ("il sistema non lascia spegnere senza password (CanPowerOff=" + can + "): forse c'è un altro "
                       "utente collegato. Sul PC: sudo systemctl poweroff")
    run(["systemctl", "--user", "stop", f"{UNIT}.timer"], capture_output=True)
    run(["systemctl", "--user", "reset-failed", f"{UNIT}.service"], capture_output=True)
    r = run(["systemd-run", "--user", f"--unit={UNIT}", "--collect", f"--on-active={int(minutes * 60)}",
             "systemctl", "poweroff"], capture_output=True, text=True)
    if getattr(r, "returncode", 1) != 0:
        return False, "non riesco a programmare lo spegnimento: " + ((getattr(r, "stderr", "") or "").strip()[:200] or "errore")
    if not pending(run):   # returncode 0 non basta, il timer deve risultare attivo (mai «si spegne» senza timer)
        return False, "il timer di spegnimento non risulta attivo: il PC NON si spegne. Sul PC: systemctl poweroff"
    when = time.strftime("%H:%M:%S", time.localtime((time.time() if now is None else now) + minutes * 60))
    return True, f"il PC si spegne alle {when}. Per fermarlo: /spegni annulla"


def cancel(run: Any = subprocess.run) -> tuple[bool, str]:
    if not pending(run):
        return True, "nessuno spegnimento programmato"
    if _other():
        from . import osservice
        osservice.cancel_delayed("poweroff", _data())
        return True, "spegnimento ANNULLATO: il PC resta acceso"
    run(["systemctl", "--user", "stop", f"{UNIT}.timer"], capture_output=True)
    return True, "spegnimento ANNULLATO: il PC resta acceso"


def status(run: Any = subprocess.run) -> str:
    return "spegnimento programmato (annulla: /spegni annulla)" if pending(run) else "nessuno spegnimento programmato"


def command(arg: str, run: Any = subprocess.run) -> dict[str, Any]:
    a = (arg or "").strip().lower()
    if a in ("annulla", "stop", "no", "off"):
        ok, msg = cancel(run)
        return {"ok": ok, "msg": msg, "cancel": True}
    if a in ("stato", "status"):
        return {"ok": True, "msg": status(run)}
    try:
        minutes = float(a.replace(",", ".")) if a else DEFAULT_MIN
    except ValueError:
        return {"ok": False, "msg": "uso: /spegni [MINUTI] | annulla | stato"}
    ok, msg = schedule(minutes, run)
    return {"ok": ok, "msg": msg, "scheduled": ok}
