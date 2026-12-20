"""vabs/progress.py — i comandi lunghi dicono subito che stanno lavorando (prima restavano muti fino alla fine).

`--maintain` provava decine di modelli senza stampare nulla per minuti: sembrava appeso. Qui c'è l'elenco dei comandi lenti
(`notice`) e `with_status`, che per la riga di comando stampa «in elaborazione» subito e un segno di vita ogni pochi secondi
(su stderr: l'uscita normale resta pulita per le pipe). TUI, interfaccia classica e web usano `notice` prima di aspettare.
"""
from __future__ import annotations

import asyncio
import sys
import time
from typing import Any, Awaitable, TextIO

SLOW: dict[str, str] = {
    "maintain": "⏳ In elaborazione: provo tutti i modelli configurati e cerco quelli nuovi (da 30 secondi a qualche minuto)…",
    "diagnostica": "⏳ In elaborazione: ping ai provider (alcuni secondi)…",
    "watch": "⏳ In elaborazione: controllo le cartelle sorvegliate…",
    "tune": "⏳ In elaborazione: leggo la cronologia dei modelli…",
}
TICK = 10.0


def notice(cmd: str, rest: str = "") -> str | None:
    """Messaggio «in elaborazione» per un comando lento (/maintain, /diagnostica live, /watch check…), altrimenti None."""
    name = cmd.strip().lstrip("/-").lower()
    msg = SLOW.get(name)
    if msg is None:
        return None
    arg = rest.strip().lower().lstrip("-")
    if name == "diagnostica" and arg not in ("live", "ping", "vivo"):
        return None
    if name == "watch" and arg.split(" ", 1)[0] not in ("check", "summary"):
        return None
    return msg


async def with_status(label: str, work: Awaitable[Any], out: TextIO | None = None, tick: float = TICK) -> Any:
    """Esegue `work` stampando subito `label` e un segno di vita ogni `tick` secondi; alla fine il tempo impiegato."""
    out = out or sys.stderr
    t0 = time.monotonic()
    print(label, file=out, flush=True)

    async def beat() -> None:
        while True:
            await asyncio.sleep(tick)
            print(f"  … ancora al lavoro ({int(time.monotonic() - t0)} s)", file=out, flush=True)

    hb = asyncio.create_task(beat())
    try:
        res = await work
    except BaseException:
        print(f"✗ interrotto dopo {int(time.monotonic() - t0)} s", file=out, flush=True)
        raise
    finally:
        hb.cancel()
    print(f"✓ finito in {time.monotonic() - t0:.0f} s", file=out, flush=True)
    return res


__all__ = ["SLOW", "notice", "with_status"]
