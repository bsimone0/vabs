"""
vabs/web_links.py — Le pagine «Collegamenti» e «Skill» delle Impostazioni dell'app: /api/links e /api/skills, solo admin.

Le chiavi, ciò che è gratis o a pagamento, il permesso di spendere e le condizioni dei fornitori si decidono SOLO dal browser del
PC su cui gira V.A.B.S (indirizzo locale, nessun passaggio da Tailscale o dal link pubblico): resta vero che nessuna chiave
passa dal telefono. Da un altro dispositivo admin si vede lo stato e si accende o si spegne ciò che è già deciso.
La risposta non contiene mai una chiave.
"""
from __future__ import annotations

import asyncio
import threading
from typing import Any
from urllib.parse import urlsplit

import httpx

from . import chatgpt, claude_access, collegamenti, i18n, provider_terms

__all__ = ["is_here", "links", "skills"]

_PROXY = ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "forwarded", "tailscale-user-login", "tailscale-funnel-request", "via")
FROM_PC = "questa scelta si fa solo dal PC su cui gira V.A.B.S"
_ANYWHERE = {"toggle"}                       # il resto solo dal PC
_login: dict[str, str] = {"state": "", "url": "", "text": ""}


def is_here(headers: dict[str, str]) -> bool:
    """La richiesta arriva dal browser di questo PC? `tailscale serve` e il link pubblico passano da un proxy che lo dichiara."""
    host = urlsplit("//" + headers.get("host", "")).hostname or ""
    return host in ("127.0.0.1", "localhost", "::1") and not any(h in headers for h in _PROXY)


def _state(srv: Any, here: bool) -> dict[str, Any]:
    router, guard = srv.router, getattr(srv.router, "guard", None)
    if guard is not None:
        guard.refresh()
    rows = collegamenti.rows(srv.data, router.log_path, guard, router.providers)
    for r in rows:
        if r.get("terms"):
            text, ask = provider_terms.QUESTIONS[r["name"]]
            r["terms_text"], r["terms_ask"] = i18n.tr(text), [i18n.tr(q) for q in ask]
        if r["key"]:
            r["spend_text"] = collegamenti.spend_parts(r["name"])   # questi li traduce la pagina, in tutte le sue lingue
            r["why"] = i18n.tr(r["why"])
    others = [{"name": s.name, "local": all(x.local for x in router._by_provider.get(s.name, [])), "models": ms}
              for s, ms in router.active_providers() if s.name not in collegamenti.CATALOG and s.name != chatgpt.NAME]
    d = chatgpt.load(srv.data)
    on = chatgpt.connected(srv.data)
    models = getattr(srv.agent, "models", None)
    claude = {"mode": claude_access.mode(), "plan": str(getattr(models, "plan", "") or ""),
              "on": bool(getattr(getattr(srv.agent, "core", None), "enabled", False))}
    return {"here": here, "links": rows, "others": others, "claude": claude,
            "chatgpt": {"on": on, "email": d.get("email", "") if here else "", "model": d.get("model", ""), "models": d.get("models") or [],
                        "usage": chatgpt.USAGE_URL, "info": i18n.tr(chatgpt.INFO.strip()), "login": dict(_login) if here else {"state": _login["state"]}}}


def _start_login(srv: Any, other: bool) -> dict[str, str]:
    """L'accesso lo fa l'utente sul sito di OpenAI: qui si prepara l'indirizzo e si aspetta il ritorno su 127.0.0.1."""
    if _login["state"] == "attesa":
        return _login
    ready = threading.Event()
    _login.update(state="attesa", url="", text="")

    def opened(url: str) -> None:
        _login["url"] = url
        ready.set()

    def run() -> None:
        try:
            chatgpt.login(open_url=opened, say=lambda *_: None, data=srv.data, other=other)
            _login.update(state="ok", url="", text="")
            collegamenti.touch(srv.data)   # i router aperti si accorgono del nuovo collegamento
        except (chatgpt.ChatGPTError, httpx.HTTPError, OSError, ValueError) as e:
            _login.update(state="errore", url="", text=str(e)[:300])
        finally:
            ready.set()

    threading.Thread(target=run, daemon=True).start()
    ready.wait(8)
    return _login


async def links(srv: Any, req: Any) -> tuple[dict[str, Any], str]:
    here = is_here(req.headers)
    if req.method == "GET":
        return await asyncio.to_thread(_state, srv, here), "200 OK"
    if req.method != "POST":
        return {"error": "serve una POST"}, "405 Method Not Allowed"
    b = req.json()
    act, name = str(b.get("act", "")), str(b.get("name", ""))
    if act not in _ANYWHERE and not here:
        return {"error": FROM_PC}, "403 Forbidden"
    said = ""
    try:
        said, extra = await _act(srv, act, name, b)
    except (ValueError, OSError) as e:
        return {"error": str(e)[:300]}, "400 Bad Request"
    except httpx.HTTPError as e:
        return {"error": f"il fornitore non risponde ({type(e).__name__}): controlla la connessione e riprova"}, "502 Bad Gateway"
    if collegamenti.stamp(srv.data) != srv.router._links:   # nel ciclo principale: nessun turno sceglie un modello nel mezzo
        srv.router.reload()
    return {"ok": True, "text": said, **extra, **await asyncio.to_thread(_state, srv, here)}, "200 OK"


async def _act(srv: Any, act: str, name: str, b: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    data, env = srv.data, srv.router.env_path
    guard = getattr(srv.router, "guard", None)
    if act == "add":
        key = collegamenti.clean_key(str(b.get("key", "")))
        names, sure = collegamenti.guess(key)
        if not sure and name not in collegamenti.CATALOG:   # la prova manda la chiave al fornitore: chi è lo conferma l'utente
            return "", {"need": names or list(collegamenti.CATALOG)}
        name = names[0] if sure else name
        e = await asyncio.to_thread(collegamenti.check, name, key)
        label = collegamenti.CATALOG[name].label
        if not e.ok:
            raise ValueError(f"{label} rifiuta la chiave: {e.detail}")
        srv.router.san.add_secret(key, "KEY")
        collegamenti.add(name, key, e, env, data, guard)
        await _claude_changed(srv, name)
        return f"{label}: chiave salvata su questo PC", {"added": name}
    if act.startswith("chatgpt_"):
        return await _chatgpt(srv, act, b), {}
    if name not in collegamenti.CATALOG:
        raise ValueError("questo collegamento non c'è")
    if act == "terms":
        if b.get("yes") is not True:
            raise ValueError("servono entrambe le conferme")
        {"gemini": provider_terms.confirm_gemini, "groq": provider_terms.confirm_groq, "nvidia": provider_terms.confirm_nvidia}[name](data)
        collegamenti.touch(data)
        return "conferma registrata su questo PC", {}
    if act == "check":
        e = await asyncio.to_thread(collegamenti.recheck, name, data, guard)
        if not e.ok:
            raise ValueError(f"{collegamenti.CATALOG[name].label} rifiuta la chiave: {e.detail}")
        return e.detail, {}
    if act == "remove":
        collegamenti.remove(name, env, data, guard)
        await _claude_changed(srv, name)
        return "chiave tolta da questo PC", {}
    field = {"plan": "plan", "spend": "spend", "toggle": "on", "first": "first", "limit": "limit", "model": "model"}.get(act)
    if field is None:
        raise ValueError("richiesta sconosciuta")
    collegamenti.update(name, data, guard, **{field: b.get("value")})
    await _claude_changed(srv, name)
    return "", {}


async def _claude_changed(srv: Any, name: str) -> None:
    """La chiave di Claude vale dal prossimo avvio del programma `claude`: si chiude quello aperto, la conversazione riprende."""
    core = getattr(srv.agent, "core", None)
    if name == "anthropic" and core is not None and not srv.busy():   # se sta lavorando lo fa core.start() alla richiesta dopo
        await core.close()


async def _chatgpt(srv: Any, act: str, b: dict[str, Any]) -> str:
    if act == "chatgpt_login":
        await asyncio.to_thread(_start_login, srv, b.get("other") is True)
        return ""
    if act == "chatgpt_logout":
        ok = await asyncio.to_thread(chatgpt.logout, srv.data)
        _login.update(state="", url="", text="")
        collegamenti.touch(srv.data)
        return "ChatGPT scollegato" if ok else "ChatGPT tolto da questo PC, ma OpenAI non ha confermato: togli V.A.B.S anche da ChatGPT → Impostazioni"
    if act == "chatgpt_model":
        chatgpt.set_model(str(b.get("value", "")), srv.data)
        collegamenti.touch(srv.data)
        return ""
    raise ValueError("richiesta sconosciuta")


async def skills(srv: Any, req: Any) -> tuple[dict[str, Any], str]:
    """Elenco delle skill e interruttore: da ogni dispositivo admin (spegnere una skill non dà poteri a nessuno)."""
    index = getattr(srv.agent, "skills", None)
    if index is None:
        return {"skills": [], "off": True}, "200 OK"
    if req.method == "POST":
        b = req.json()
        try:
            await asyncio.to_thread(index.switch, str(b.get("name", "")), b.get("on") is True)
        except (ValueError, OSError) as e:
            return {"error": str(e)[:200]}, "400 Bad Request"
    elif req.method != "GET":
        return {"error": "serve una POST"}, "405 Method Not Allowed"
    return {"skills": await asyncio.to_thread(index.listing)}, "200 OK"
