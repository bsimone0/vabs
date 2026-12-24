"""
Consumi in forma strutturata (G5): pannello «📊 consumi» dell'app web (/api/usage) e `core.consumption()` (/cervello, --consumi).

- quota dell'abbonamento Claude (finestre 5 ore / 7 giorni, livello ok/risparmio/stop) da data/core_quota.json
- cervello Claude: richieste, token per modello, subagenti, deleghe alla squadra, smistamento Haiku (evento TRIAGE)
- modelli gratuiti: richieste/token/errori per provider dal log del router, stato degli slot (pronto/in ricarica/spento)
- andamento degli ultimi giorni: richieste Claude, Haiku, gratuiti, locali
Solo metadati: nessun testo delle chat.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

__all__ = ["claude_stats", "free_stats", "daily", "snapshot"]


def _rows(path: Path | str | None, limit: int = 20000) -> list[dict[str, Any]]:
    p = Path(path) if path else None
    if p is None or not p.is_file():
        return []
    out = []
    try:
        lines = p.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []
    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def _epoch(r: dict[str, Any]) -> float:
    if r.get("t"):
        return float(r["t"])
    try:
        return time.mktime(time.strptime(str(r.get("ts", ""))[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0.0


def claude_stats(log_path: Path | str | None, days: float = 1.0, now: float | None = None) -> dict[str, Any]:
    since = (now or time.time()) - days * 86400
    st: dict[str, Any] = {"requests": 0, "models": {}, "subagents": {}, "team": {}, "claude_tools": 0, "cost_usd": 0.0,
                          "triage": {"count": 0, "kinds": {}, "tokens": 0, "cost_usd": 0.0}}
    for r in _rows(log_path):
        if _epoch(r) < since:
            continue
        if r.get("event") == "TRIAGE":
            tr = st["triage"]
            tr["count"] += 1
            k = str(r.get("kind", "?"))
            tr["kinds"][k] = tr["kinds"].get(k, 0) + 1
            tr["cost_usd"] += float(r.get("cost_usd") or 0)
            tr["tokens"] += int(r.get("tokens") or 0)
        elif r.get("event") == "CORE_TURN":
            st["requests"] += 1
            st["claude_tools"] += int(r.get("claude_tools") or 0)
            st["cost_usd"] += float(r.get("cost_usd") or 0)
            for m, u in (r.get("by_model") or {}).items():
                row = st["models"].setdefault(m, {"in": 0, "out": 0, "cache_read": 0})
                for k in row:
                    row[k] += int(float(u.get(k) or 0))
            for key in ("subagents", "team"):
                for k, v in (r.get(key) or {}).items():
                    st[key][k] = st[key].get(k, 0) + int(v)
    return st


def free_stats(router: Any, days: float = 1.0, now: float | None = None) -> dict[str, Any]:
    """Per provider: richieste, token (dall'API se comunicati, se no stima), entrata/uscita, errori; stato degli slot."""
    since = (now or time.time()) - days * 86400
    prov: dict[str, dict[str, Any]] = {}
    local_names = {s.provider.name for s in getattr(router, "slots", []) if getattr(s, "local", False)}
    for r in _rows(getattr(router, "log_path", None)):
        if _epoch(r) < since:
            continue
        name = str(r.get("slot", "?")).split("/", 1)[0]
        p = prov.setdefault(name, {"req": 0, "tok": 0, "tin": 0, "tout": 0, "api": 0, "fail": 0,
                                   "local": name in local_names, "_ms": []})
        if r.get("event") == "ok":
            p["req"] += 1
            p["tok"] += int(r.get("tokens") or 0)
            p["tin"] += int(r.get("tin") or 0)        # entrata/uscita; "api" = risposte con i numeri del provider
            p["tout"] += int(r.get("tout") or 0)
            p["api"] += r.get("src") == "api"
            if isinstance(r.get("ms"), int) and r["ms"] > 0:
                p["_ms"].append(r["ms"])
        elif r.get("event") in ("failure", "PIVOT"):
            p["fail"] += 1
        elif r.get("event") == "tool_retry":   # richiesta rifiutata e ritentata: conta nella quota del provider
            p["req"] += 1
    perf = getattr(router, "perf", None)
    for name, p in prov.items():   # latenza (mediana e 90° percentile) e salute recente usata dal router
        ms = sorted(p.pop("_ms"))
        p["ms_med"] = ms[len(ms) // 2] if ms else 0
        p["ms_p90"] = ms[min(len(ms) - 1, int(len(ms) * 0.9))] if ms else 0
        p["declassato"] = bool(perf(name)["bad"]) if callable(perf) else False
    mono = time.monotonic()
    slots = []
    for s in getattr(router, "slots", []):
        state = "spento" if s.dead else ("ricarica" if mono < s.cooldown_until else "pronto")
        slots.append({"slot": s.label, "state": state, "local": bool(getattr(s, "local", False)),
                      "back_in": int(max(0.0, s.cooldown_until - mono)) if state == "ricarica" else 0})
    return {"providers": prov, "slots": slots,
            "req": sum(p["req"] for p in prov.values()), "tok": sum(p["tok"] for p in prov.values())}


def daily(core_log: Path | str | None, router_log: Path | str | None, days: int = 7, now: float | None = None,
          local_names: set[str] | None = None) -> list[dict[str, Any]]:
    now = now or time.time()
    keys = [time.strftime("%Y-%m-%d", time.localtime(now - i * 86400)) for i in range(days - 1, -1, -1)]
    out = {k: {"day": k, "claude": 0, "haiku": 0, "free": 0, "local": 0} for k in keys}
    for r in _rows(core_log):
        d = out.get(time.strftime("%Y-%m-%d", time.localtime(_epoch(r))))
        if d is not None:
            if r.get("event") == "CORE_TURN":
                d["claude"] += 1
            elif r.get("event") == "TRIAGE":
                d["haiku"] += 1
    for r in _rows(router_log):
        d = out.get(time.strftime("%Y-%m-%d", time.localtime(_epoch(r))))
        if d is not None and r.get("event") in ("ok", "tool_retry"):
            local = str(r.get("slot", "")).split("/", 1)[0] in (local_names or set())
            d["local" if local else "free"] += 1
    return list(out.values())


def _quota(core: Any) -> dict[str, Any]:
    from .core import pressure_of
    q = getattr(core, "quota", None) or {}
    names = {"five_hour": "5 ore", "seven_day": "7 giorni"}
    wins = []
    for k, w in (q.get("windows") or {}).items():
        r = float(w.get("resetsAt") or 0)
        used = float(w.get("utilization", 0))
        if r and r <= time.time():   # finestra già finita: 0% e nessuna data (prima restava quella passata)
            used = r = 0.0
        wins.append({"name": names.get(k, k), "used": round(used, 3), "resets_at": r})
    level, used, reset = pressure_of(q) if q else ("ok", 0.0, 0.0)
    return {"known": bool(wins), "windows": wins, "level": level, "used": round(used, 3), "resets_at": reset,
            "paused_until": float(getattr(core, "paused_until", 0) or 0)}


def snapshot(router: Any, core: Any, days: int = 7) -> dict[str, Any]:
    log = getattr(core, "log_path", None)
    local = {s.provider.name for s in getattr(router, "slots", []) if getattr(s, "local", False)}
    return {"at": time.time(),
            "claude_on": bool(core is not None and getattr(core, "enabled", True)),
            "quota": _quota(core) if core is not None else {"known": False, "windows": [], "level": "ok"},
            "claude": claude_stats(log),
            "free": free_stats(router),
            "days": daily(log, getattr(router, "log_path", None), days, local_names=local)}
