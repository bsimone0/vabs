"""
vabs/web_tools.py — I comandi diventati pulsanti nelle Impostazioni dell'app: /api/tools, solo admin.
Da anche la memoria delle chat (accesa, spenta, dimentica) e il livello di pensiero; da i lavori avviati dalla chat (/bg),
le cartelle tenute d'occhio (/watch) e l'autocollaudo.

Modelli (cerca, metti in ordine, riprova quelli in pausa, Claude acceso o spento), lavori programmati, controllo di salute e
riparazione. Fanno esattamente ciò che fanno i comandi scritti (stesse funzioni, stesse regole). In più, solo dal PC e da un
dispositivo principale, si accende il controllo dello schermo. Ciò che
dura a lungo gira da solo e la pagina chiede a che punto è: si può chiudere e riaprire.
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

from . import i18n, kinds, selfimprove

__all__ = ["tools", "running"]

_LONG = {"search", "order", "health", "repair", "watch"}            # girano da soli; il resto risponde subito
_ALONE = {"search", "order", "repair", "claude", "screen_on", "selftest", "dislike"}   # cambiano i modelli o ciò che può fare: non mentre V.A.B.S risponde
BUSY = "V.A.B.S sta lavorando: riprova quando ha finito"
SCREEN_ON = "acceso: ogni azione ti chiede Sì/No. Non usarlo con password, pagamenti o dati bancari"
LOCAL_ALONE = "acceso. Su questo PC non c'è ancora un modello: in incognito non risponderà nessuno finché non ne aggiungi uno"
SCREEN_NO = "si accende dall'app aperta sul PC, se è un dispositivo principale ★, oppure da un terminale: ./vabs.sh --schermo on"


START_WAIT = 20      # secondi per vedere partire l'autocollaudo
RESULT_MAX = 8000   # del risultato di un lavoro: il resto è nella sua chat, fra quelle salvate


def running(srv: Any) -> bool:
    task = getattr(srv, "care_task", None)
    return task is not None and not task.done()


def _team(router: Any) -> dict[str, list[str]]:
    return {s.name: list(ms) for s, ms in router.active_providers()}


def _models(srv: Any) -> dict[str, Any]:
    router, now, rows = srv.router, time.monotonic(), []
    for name, models in _team(router).items():
        slots = router._by_provider.get(name, [])
        alive = [s for s in slots if not s.dead]
        apart = not router._terms_ok(name) or name in (getattr(router.guard, "aside", None) or {})
        state = "off" if apart or not alive else "wait" if all(s.cooldown_until > now for s in alive) else "ok"
        rows.append({"name": name, "local": bool(slots) and all(s.local for s in slots), "paid": bool(slots and slots[0].provider.paid), "models": models, "state": state})
    core = getattr(srv.agent, "core", None)
    return {"team": rows, "waiting": sum(not s.dead and s.cooldown_until > now for s in router.slots),
            "last": float(selfimprove._cache(srv.data).get("ts", 0) or 0),
            "claude": bool(getattr(core, "enabled", False)) if getattr(core, "available", False) else None}


def _jobs(srv: Any) -> list[dict[str, Any]]:
    from . import scheduler
    store = getattr(srv.commands, "jobs", None)
    jobs = store.all() if store is not None else []
    when = scheduler.next_runs() if jobs else {}
    return [{"name": j.name, "when": j.schedule, "what": j.prompt if j.action == "agent" else "", "action": j.action,
             "write": j.policy == "write", "on": bool(j.enabled), "next": when.get(j.name, "")} for j in jobs]


def _plain(srv: Any, text: str) -> str:
    """Ciò che ha scritto l'utente o un modello, e i percorsi: senza segreti, mai tradotti."""
    from .webui import tilde
    return srv.redact(tilde(text))


def _bg(srv: Any) -> list[dict[str, Any]]:
    """i lavori avviati dalla chat (/bg), dal più recente. Stanno in memoria: dopo un riavvio restano solo le loro chat."""
    from .background import short
    code = {"in corso": "run", "finito": "ok", "errore": "err"}
    out = []
    for j in reversed(list(srv.bg.jobs) if srv.bg is not None else []):
        what, text = _plain(srv, j.task), _plain(srv, j.result) if j.state in ("finito", "errore") else ""
        out.append({"id": j.id, "name": short(what, 70), "what": what[:2000], "state": code.get(j.state, "stop"), "at": j.started, "text": text[:RESULT_MAX], "cut": len(text) > RESULT_MAX})
    return out


def _watching(srv: Any) -> dict[str, Any]:
    """le cartelle di /watch; `here` = quella in uso, se si può aggiungere (in incognito no: resterebbe scritta)."""
    from . import watcher
    cfg, here = watcher.WatchConfig(srv.data), str(Path(srv.commands.workdir).resolve())
    can = here not in cfg.paths and not getattr(srv.agent, "private", False)
    return {"dirs": [{"id": cfg.snap_file(p).stem, "path": _plain(srv, p)} for p in cfg.paths], "here": _plain(srv, here) if can else ""}


def _selftest(srv: Any) -> dict[str, Any] | None:
    """None = qui non c'è (copia pubblica: mancano i documenti delle prove), e la pagina non mostra il pulsante."""
    from . import autotest
    home = Path(srv.router.home)
    return None if autotest.missing_private(home) else {"on": autotest.running(srv.data), "lines": _clean(srv, autotest.progress(home))}


def _clean(srv: Any, rows: list[str]) -> list[str]:
    from .webui import tilde
    return [srv.redact(tilde(i18n.tr(x))) for x in rows]


def _may_screen(srv: Any, req: Any) -> bool:
    """ (scelta dell'utente del 28/12/2026, rischio scritto in STATO.md): accendere il controllo dello schermo si può anche
    dall'app, ma solo da un dispositivo principale e aperto su questo PC. Dal telefono e da internet mai."""
    from . import web_links
    return web_links.is_here(req.headers) and srv.is_primary(req)


def _screen_on(srv: Any) -> str:
    from . import screen
    rows = screen.switch(srv.data, "on")
    if not screen.enabled(srv.data):
        raise ValueError(rows[0])
    warn = [x[2:] for x in rows if x.startswith("! ")]   # manca un programma, o il titolo delle finestre non si legge
    return ". ".join([i18n.tr(SCREEN_ON), *warn]) if warn else SCREEN_ON


def _state(srv: Any, req: Any) -> dict[str, Any]:
    from . import screen
    done = getattr(srv, "care", None) or {}   # letto per primo: se finisce mentre si legge il resto, la pagina richiede e non resta coi modelli di prima
    return {**_models(srv), **_memory(srv), **_permits(srv), "jobs": _jobs(srv), "bg": _bg(srv), "watch": _watching(srv), "selftest": _selftest(srv), "screen": screen.enabled(srv.data), "private_local": kinds.private_local(srv.data), "screen_can": _may_screen(srv, req), "done": done}


def _permits(srv: Any) -> dict[str, Any]:
    """quando V.A.B.S chiede Sì/No, e che cosa l'utente ha permesso per sempre."""
    from .webui import tilde
    p = getattr(srv.ui, "permits", None)
    if p is None:
        return {"perm": None}
    st = p.state()
    from . import oscompat, sandbox
    return {"perm": {"setup": srv._set_now()["mode"], "caged": not oscompat.IS_WIN and sandbox.available(), "kinds": st["kinds"], "rules": [{**r, "root": tilde(r["root"])} for r in st["rules"]]}}


def _memory(srv: Any) -> dict[str, Any]:
    """chat salvate per tipo, memoria accesa o spenta e quanti riassunti ci sono."""
    from . import memory, personal
    store = getattr(srv.commands, "store", None)
    mine = {"card": personal.card(srv.data), "second": personal.second_on(srv.data)}
    if store is None:
        return {"chats": None, "memory": None, **mine}
    return {**mine, "chats": srv._chats_count(), "memory": memory.enabled(srv.data), "memory_env": memory.forced_off(), "memos": memory.count(srv.data, store, _where(srv))}


def _where(srv: Any) -> list[Any]:
    return [x for x in (getattr(srv.agent, "cwd", None), srv.base) if x]


async def _search(srv: Any) -> dict[str, Any]:
    before = _team(srv.router)
    lines = await selfimprove.maintain(srv.router, srv.router.guard, apply=True, data=srv.data)
    after = _team(srv.router)
    pairs = lambda a, b: [f"{p}/{m}" for p, ms in a.items() for m in ms if m not in b.get(p, [])]   # noqa: E731
    now = {f"{p}/{m}" for p, ms in after.items() for m in ms}
    return {"lines": lines, "added": pairs(after, before), "gone": pairs(before, after), "mute": [x for ln in lines if ln.startswith("✗ ") and (x := ln[2:].split(" ")[0]) in now],
            "warn": [ln[2:] for ln in lines if ln.startswith("! ")] + list(dict.fromkeys(f"{ln[2:].split('/')[0]} ({i18n.tr(ln[ln.index(' (') + 2:].rstrip().removesuffix(')'))})" for ln in lines if ln.startswith("⊘ ") and " (" in ln))}


async def _health(srv: Any) -> dict[str, Any]:
    from . import diagnostics
    checks = await diagnostics.run_all(srv.router, srv.router.guard, srv.data, live=False)
    bad = [c for c in checks if c.level != diagnostics.OK]
    return {"lines": [c.line() for c in checks], "ok": len(checks) - len(bad), "bad": [x if len(x) < 170 else x[:160].rsplit(" ", 1)[0] + "…" for x in (f"{i18n.tr(c.area)}: {i18n.tr(c.msg)}" for c in bad)]}


async def _repair(srv: Any) -> dict[str, Any]:
    from . import watchdog
    rep = await watchdog.run(srv.router, srv.router.guard, srv.data, Path(srv.router.home))
    core = getattr(srv.agent, "core", None)
    return {"lines": rep.lines(), "ok": len(rep.fixed), "bad": rep.problems, "ask": bool(rep.problems and getattr(core, "active", False))}


async def _watch(srv: Any) -> dict[str, Any]:
    from . import watcher
    rep = await watcher.acheck(watcher.WatchConfig(srv.data), commit=True)
    return {"lines": rep.text.splitlines(), "dirs": [{"path": _plain(srv, p), **n} for p, n in rep.dirs], "bad": rep.alerts}


async def _order(srv: Any) -> dict[str, Any]:
    lines = (await srv.commands._c_tune("apply")).lines
    return {"lines": lines, "ok": sum(x.startswith("✓") for x in lines)}


async def _work(srv: Any, act: str) -> None:
    try:
        out = {"state": "ok", **await {"search": _search, "health": _health, "repair": _repair, "order": _order, "watch": _watch}[act](srv)}
    except Exception as e:  # noqa: BLE001 — l'esito si legge nella pagina
        out = {"state": "errore", "lines": [f"{type(e).__name__}: {str(e)[:200]}"]}
    for k in ("lines", "bad", "warn"):
        if k in out:
            out[k] = _clean(srv, out[k])
    srv.care = {"act": act, "at": time.time(), **out}


async def _act(srv: Any, act: str, b: dict[str, Any], req: Any) -> str:
    if act in _ALONE and (srv.busy() or (srv.bg is not None and srv.bg.running())):   # anche mentre lavora in background
        raise ValueError(BUSY)
    if act in _LONG:
        if running(srv):
            raise ValueError("sto già facendo un controllo: aspetta che finisca")
        if act == "watch" and not _watching(srv)["dirs"]:
            raise ValueError("prima scegli una cartella da tenere d'occhio")
        srv.care = {"act": act, "state": "attesa", "at": time.time()}
        srv.care_task = asyncio.create_task(_work(srv, act))
        return ""
    if act == "retry":
        srv.router.reset_cooldowns()
        return "li riprovo dal prossimo messaggio"
    if act == "claude":
        await srv.commands._c_cervello("on" if b.get("on") is True else "off")
        return ""
    if act == "screen_on":
        if not _may_screen(srv, req):
            raise ValueError(SCREEN_NO)
        return _screen_on(srv)
    if act == "screen_off":   # spegnere si può da ogni dispositivo admin
        from . import screen
        screen.switch(srv.data, "off")
        return ""
    if act in ("local_on", "local_off"):   # in incognito solo i modelli su questo PC
        kinds.set_private_local(srv.data, act == "local_on")
        return LOCAL_ALONE if act == "local_on" and not any(getattr(s, "local", False) for s in getattr(srv.router, "slots", [])) else ""
    if act == "think":   # vale per i messaggi scritti, da qui in avanti e dopo un riavvio
        from .agent import THINK_ROOM
        level = b.get("level")
        if level not in ("", *THINK_ROOM):
            raise ValueError("livello di pensiero sconosciuto")
        srv.set_think(level)
        return ""
    if act == "web":
        from .webtools import CHOICES
        when = b.get("level")
        if when not in CHOICES:
            raise ValueError("scelta sul web sconosciuta")
        srv.set_web(when)
        return ""
    if act == "perm_setup":
        srv.set_setup(str(b.get("level", "")))
        return ""
    if act in ("perm_kind", "perm_remove"):
        p = srv.ui.permits
        if p is None:
            raise ValueError("non disponibile qui")
        if act == "perm_kind":
            p.set_kind(str(b.get("name", "")), b.get("ask") is not False)   # nel dubbio si chiede
        else:
            p.remove(str(b.get("name", "")))
        return ""
    if act in ("memory_on", "memory_off"):
        from . import memory
        if act == "memory_on" and memory.forced_off():
            raise ValueError("la tiene spenta la variabile VABS_MEMORY: toglila dal file .env o dall'ambiente")
        memory.set_enabled(srv.data, act == "memory_on")
        return ""
    if act == "card":
        from . import personal
        personal.save_card(srv.data, srv.redact(str(b.get("text", ""))))
        return "salvata: vale dal prossimo messaggio" if personal.card(srv.data) else "tolta"
    if act in ("second_on", "second_off"):
        from . import personal
        personal.set_second(srv.data, act == "second_on")
        return ""
    if act == "dislike":
        return srv.agent.dislike()
    if act == "memory_forget":
        from . import memory
        return f"riassunti cancellati: {await asyncio.to_thread(memory.forget, srv.data, srv.commands.store, _where(srv))}"
    if act in ("job_on", "job_off", "job_run", "job_remove"):
        name = str(b.get("name", ""))
        if srv.commands.jobs.get(name) is None:
            raise ValueError("questo lavoro non c'è più")
        said = (await srv.commands._c_jobs(f"{act[4:]} {name}")).text
        if "✗" in said or "ATTENZIONE" in said:
            if act == "job_on" and (job := srv.commands.jobs.get(name)) is not None:   # non attivato dal sistema: non si mostra acceso
                job.enabled = False
                srv.commands.jobs.update(job)
            raise ValueError(said[:300])
        return {"job_run": "avviato: lo trovi fra le chat quando finisce", "job_remove": "lavoro eliminato"}.get(act, "")
    if act == "bg_stop":
        name = str(b.get("name", ""))
        job = srv.bg.get(int(name)) if srv.bg is not None and name.isdecimal() else None
        if job is None or not srv.bg.stop(job.id):
            raise ValueError("questo lavoro è già finito")
        await asyncio.wait([job.runner], timeout=5)
        return "lo sto fermando" if job in srv.bg.running() else "lavoro fermato"
    if act in ("watch_add", "watch_remove"):
        return await _watch_set(srv, act, str(b.get("name", "")))
    if act == "selftest":
        return await _selftest_start(srv, b.get("level"))
    raise ValueError("richiesta sconosciuta")


async def _watch_set(srv: Any, act: str, name: str) -> str:
    from . import watcher
    cfg = watcher.WatchConfig(srv.data)
    if act == "watch_remove":
        path = next((p for p in cfg.paths if cfg.snap_file(p).stem == name), None)
        if path is None or not cfg.remove(path):
            raise ValueError("questa cartella non è più nell'elenco")
        return "non la guardo più"
    if not _watching(srv)["here"]:   # si aggiunge solo quella in uso, mai un percorso mandato dalla pagina
        raise ValueError("questa cartella non si può aggiungere")
    path = str(cfg.add(srv.commands.workdir))
    await watcher.acheck(cfg, paths=[path], with_health=False)   # il punto di partenza si prende subito: vale «da adesso»
    return "da adesso la tengo d'occhio"


async def _selftest_start(srv: Any, mode: Any) -> str:
    """lo stesso /autocollaudo, dopo che la pagina ha detto quanto dura e che cosa consuma. «parallelo» = solo le prove."""
    from . import autotest
    if mode not in ("parallelo", "completo"):
        raise ValueError("scegli quali prove fare")
    if getattr(srv, "selftest_starting", False):   # due tocchi: il secondo cancellerebbe il diario del primo
        raise ValueError("le prove stanno già partendo")
    srv.selftest_starting = True
    try:
        said = (await srv.commands._c_autocollaudo(mode)).text
        if said.startswith("✗"):
            raise ValueError(said)
        for _ in range(START_WAIT * 4):   # è un altro programma: si dice «partite» solo quando lo sono davvero
            if autotest.running(srv.data):
                return "prove partite: alla fine arriva un avviso"
            await asyncio.sleep(0.25)
    finally:
        srv.selftest_starting = False
    raise ValueError("le prove non sono ancora partite: guarda qui fra un minuto")


async def tools(srv: Any, req: Any) -> tuple[dict[str, Any], str]:
    text = ""
    if srv.router is None or srv.commands is None:
        return {"error": "non disponibile qui"}, "400 Bad Request"
    if req.method == "POST":
        b = req.json()
        try:
            text = await _act(srv, str(b.get("act", "")), b, req)
        except (ValueError, OSError) as e:
            return {"error": srv.redact(str(e))[:300]}, "400 Bad Request"
    elif req.method != "GET":
        return {"error": "serve una POST"}, "405 Method Not Allowed"
    return {"ok": True, "text": text, **await asyncio.to_thread(_state, srv, req)}, "200 OK"
