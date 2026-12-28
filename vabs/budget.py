"""
budget.py — tetti di consumo configurati dall'utente, con stop controllato.

Variabili (nel .env; vuote o 0 = nessun tetto):
  VABS_BUDGET_CLAUDE_USD_DAY=2          spesa di Claude nelle ultime 24 ore, in dollari. È la cifra che Claude Code stesso
                                        riporta (total_cost_usd): con ANTHROPIC_API_KEY è spesa vera, con l'abbonamento
                                        è solo l'equivalente a prezzi API. Superata → Claude fermo, rispondono i gratuiti.
  VABS_BUDGET_FREE_TOKENS_DAY=500000    token dei modelli gratuiti nelle ultime 24 ore (tutti i provider insieme).
  VABS_BUDGET_TOKENS_DAY_GROQ=200000    lo stesso per un solo provider (nome in maiuscolo: GROQ, GEMINI, OPENROUTER…).
Superato un tetto dei gratuiti il router non manda più richieste a quel provider (o a nessuno) e lo dice.

I conteggi vengono dai log locali (logs/router.jsonl, logs/claude_core.jsonl): token comunicati dall'API quando ci
sono, altrimenti stimati (caratteri / 3), e il resoconto distingue le due fonti. Finestra mobile di 24 ore.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

__all__ = ["claude_usd_limit", "free_limit", "provider_limit", "claude_over", "free_over", "provider_over",
           "status_lines"]

DAY = 86400.0
_cache: dict[str, tuple[float, int, Any]] = {}


def _num(name: str) -> float:
    try:
        v = float((os.getenv(name) or "0").strip())
    except ValueError:
        return 0.0
    return v if v > 0 else 0.0


def claude_usd_limit() -> float:
    return _num("VABS_BUDGET_CLAUDE_USD_DAY")


def free_limit() -> int:
    return int(_num("VABS_BUDGET_FREE_TOKENS_DAY"))


def provider_limit(provider: str) -> int:
    return int(_num("VABS_BUDGET_TOKENS_DAY_" + provider.upper().replace("-", "_")))


def _rows(path: Path, now: float) -> list[dict[str, Any]]:
    """Righe del log delle ultime 24 ore; rilette solo se il file è cambiato (dimensione o data)."""
    try:
        st = path.stat()
    except OSError:
        return []
    key = str(path)
    hit = _cache.get(key)
    if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
        rows = hit[2]
    else:
        rows = []
        try:
            with path.open(encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(r, dict):
                        rows.append(r)
        except OSError:
            return []
        _cache[key] = (st.st_mtime, st.st_size, rows)
    since = now - DAY
    return [r for r in rows if _epoch(r) >= since]


def _epoch(r: dict[str, Any]) -> float:
    if r.get("t"):
        return float(r["t"])
    try:   # righe vecchie del router: solo "ts" (ora locale)
        return time.mktime(time.strptime(str(r.get("ts", ""))[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return 0.0


def claude_spent(log_path: Path | str, now: float | None = None, key_only: bool = False) -> float:
    """key_only: solo ciò che si è speso con la chiave API (con l'abbonamento la cifra è un equivalente, non una spesa)."""
    total = 0.0
    for r in _rows(Path(log_path), now or time.time()):
        if r.get("event") in ("CORE_TURN", "TRIAGE") and (not key_only or r.get("auth") == "api_key"):
            total += float(r.get("cost_usd") or 0)
    return total


def free_used(log_path: Path | str, provider: str | None = None, now: float | None = None) -> int:
    n = 0
    for r in _rows(Path(log_path), now or time.time()):
        if r.get("event") != "ok" or r.get("local"):   # i modelli locali (Ollama) non hanno quote
            continue
        if provider is not None and str(r.get("slot", "")).split("/", 1)[0] != provider:
            continue
        n += int(r.get("tokens") or 0)
    return n


def claude_over(log_path: Path | str, now: float | None = None) -> str:
    from . import claude_access, collegamenti   # il tetto messo in Collegamenti vale solo per la chiave API
    cap = collegamenti.claude_cap() if claude_access.mode() == "api_key" else 0
    if cap and (spent := claude_spent(log_path, now, key_only=True)) >= cap:
        return (f"tetto al giorno della chiave di Claude raggiunto: {spent:.2f} $ su {cap} nelle ultime 24 ore, cifra riportata da Claude Code "
                "(si cambia in Impostazioni → Collegamenti); rispondono gli altri modelli")
    lim = claude_usd_limit()
    if not lim:
        return ""
    spent = claude_spent(log_path, now)
    if spent >= lim:
        return (f"tetto di spesa di Claude raggiunto: {spent:.2f} $ nelle ultime 24 ore (VABS_BUDGET_CLAUDE_USD_DAY="
                f"{lim:g}, cifra riportata da Claude Code); rispondono i modelli gratuiti")
    return ""


def free_over(log_path: Path | str, now: float | None = None) -> str:
    lim = free_limit()
    if lim and (used := free_used(log_path, None, now)) >= lim:
        return (f"tetto dei modelli gratuiti raggiunto: {used} token nelle ultime 24 ore "
                f"(VABS_BUDGET_FREE_TOKENS_DAY={lim}); nessuna nuova richiesta finché la finestra non scorre")
    return ""


def provider_over(log_path: Path | str, provider: str, now: float | None = None) -> bool:
    lim = provider_limit(provider)
    return bool(lim) and free_used(log_path, provider, now) >= lim


def status_lines(router_log: Path | str | None, claude_log: Path | str | None) -> list[str]:
    out = []
    if claude_usd_limit() and claude_log:
        out.append(f"  tetto Claude: {claude_spent(claude_log):.2f} / {claude_usd_limit():g} $ nelle ultime 24 ore")
    if free_limit() and router_log:
        out.append(f"  tetto gratuiti: {free_used(router_log)} / {free_limit()} token nelle ultime 24 ore")
    return out
