"""
vabs/chatgpt.py — Il piano ChatGPT dell'utente come modello in più del router (scelta dell'utente: STATO.md).

Strada ufficiale di OpenAI per i programmi open source che girano sul PC dell'utente («ChatGPT plan usage»,
https://developers.openai.com/siwc/token-sharing-open-source, letta il 2026-12-28; anteprima, può cambiare):
  1. l'utente accede sul SITO di OpenAI, nel suo browser (OAuth con PKCE, ritorno su 127.0.0.1): V.A.B.S non vede la password;
  2. OpenAI rilascia a V.A.B.S un permesso limitato (chatgpt.tokens.use.direct), revocabile da ChatGPT → Impostazioni;
  3. le richieste vanno a POST /v1/responses con quel permesso; il consumo conta sul piano dell'utente.
Mai chiavi API di OpenAI, mai token di altri programmi, mai gli ospiti dell'app web, mai un indirizzo diverso da quelli fissi
qui sotto. I permessi stanno in <dati>/chatgpt.json (0600), fuori dalle copie giornaliere e dalla gabbia dei comandi.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import secrets
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any, AsyncIterator, Iterator
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from .config import atomic_write, data_dir
from .providers import ProviderSpec

__all__ = ["NAME", "FILE", "load", "connected", "spec", "Client", "cli"]

NAME = "chatgpt"
FILE = "chatgpt.json"
API = "https://api.openai.com/v1"
ISSUER = "https://auth.openai.com"
AUTHORIZE = ISSUER + "/api/accounts/authorize"
TOKEN = ISSUER + "/api/accounts/oauth/token"
REVOKE = ISSUER + "/api/accounts/oauth/revoke"
JWKS = ISSUER + "/.well-known/jwks.json"
USAGE_URL = "https://chatgpt.com/settings/usage"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
SCOPES = "openid profile email offline_access resource.invoke " + PLAN_SCOPE
CALLBACK = "/auth/callback"
LOGIN_WAIT = 300          # secondi per completare l'accesso nel browser
EARLY = 120               # rinnova il permesso due minuti prima della scadenza
MAX_INPUT = 100_000       # token per richiesta: prudente, il piano ha un limite d'uso
LIMIT_WAIT = "try again in 30m0s"   # il codice di limite non dice quando si ricarica: si riprova dopo mezz'ora
_PAUSE = {"subscription_sharing_usage_limit_exceeded", "payment_required"}   # V.A.B.S non spende altro: si ferma e passa agli altri
_DEAD_REFRESH = {"invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired",
                 "refresh_token_invalidated", "refresh_token_reused"}

INFO = (
    "ChatGPT col tuo abbonamento — cosa succede:\n"
    "  • l'accesso si fa sul sito di OpenAI, nel tuo browser: V.A.B.S non vede la password;\n"
    "  • V.A.B.S userà ChatGPT insieme agli altri modelli; i messaggi e i pezzi di file che servono vanno a OpenAI\n"
    "    (chiavi e segreti vengono tolti prima, come per gli altri);\n"
    "  • NON è gratuito: consuma i limiti del tuo piano. Se nel tuo account hai attivato i crediti, oltre il limite può\n"
    "    spenderli. V.A.B.S non può vederlo né impedirlo: tetto per questa app e crediti si regolano in\n"
    "    " + USAGE_URL + ";\n"
    "  • gli ospiti dell'app web non lo usano mai; si toglie con ./vabs.sh --chatgpt logout.\n"
)


class ChatGPTError(RuntimeError):
    pass


# ------------------------------------------------------------------ file dei permessi
def _path(data: Path | None = None) -> Path:
    return Path(data or data_dir()) / FILE


def load(data: Path | None = None) -> dict[str, Any]:
    try:
        d = json.loads(_path(data).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _save(d: dict[str, Any], data: Path | None = None) -> None:
    atomic_write(_path(data), json.dumps(d, indent=1))


@contextlib.contextmanager
def _locked(data: Path | None = None) -> Iterator[None]:
    """Chi legge e riscrive il file lo fa da solo: un rinnovo in corso altrove non deve perdersi (il permesso vale una volta)."""
    from . import oscompat
    with _path(data).with_suffix(".lock").open("a+", encoding="utf-8") as f:
        oscompat.lock_file(f)
        yield


def _ready(d: dict[str, Any]) -> bool:
    return bool(d.get("refresh_token") and d.get("client_id") and d.get("model") and PLAN_SCOPE in (d.get("scopes") or []))


def connected(data: Path | None = None) -> bool:
    return _ready(load(data))


def spec(data: Path | None = None) -> ProviderSpec:
    """Il provider, costruito solo qui: indirizzo fisso, un solo modello (quello scelto dall'utente)."""
    return ProviderSpec(NAME, API, "", (str(load(data).get("model") or ""),), MAX_INPUT, shared_quota=True)


# ------------------------------------------------------------------ OAuth
def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _http(method: str, url: str, **kw: Any) -> httpx.Response:
    return httpx.request(method, url, timeout=30, follow_redirects=False, **kw)


def verify_id_token(token: str, client_id: str, nonce: str) -> dict[str, Any]:
    """Firma RS256 con le chiavi pubblicate da OpenAI, poi emittente, destinatario, scadenza e nonce. ChatGPTError se non torna."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    try:
        head, body, sig = token.split(".")
        h, claims = json.loads(_unb64(head)), json.loads(_unb64(body))
        if h.get("alg") != "RS256":
            raise ChatGPTError("firma dell'identità non riconosciuta")
        r = _http("GET", JWKS)
        r.raise_for_status()
        key = next(k for k in r.json()["keys"] if k.get("kid") == h.get("kid") and k.get("kty") == "RSA")
        pub = rsa.RSAPublicNumbers(int.from_bytes(_unb64(key["e"]), "big"), int.from_bytes(_unb64(key["n"]), "big")).public_key()
        pub.verify(_unb64(sig), f"{head}.{body}".encode(), padding.PKCS1v15(), hashes.SHA256())
    except ChatGPTError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration, InvalidSignature, httpx.HTTPError) as e:
        raise ChatGPTError(f"identità non verificata ({type(e).__name__})") from e
    aud = claims.get("aud")
    ok = (claims.get("iss") == ISSUER and client_id in (aud if isinstance(aud, list) else [aud])
          and float(claims.get("exp") or 0) > time.time() - 60 and nonce and claims.get("nonce") == nonce and claims.get("sub"))
    if not ok:
        raise ChatGPTError("identità non verificata (dati non corrispondenti)")
    return claims


def _token_fields(t: dict[str, Any]) -> dict[str, Any]:
    out = {k: str(t[k]) for k in ("access_token", "refresh_token") if t.get(k)}
    if t.get("scope"):
        out["scopes"] = str(t["scope"]).split()
    out["expires_at"] = time.time() + float(t.get("expires_in") or 3600)
    early = t.get("earliest_refresh_at")
    out["not_before"] = float(early) if isinstance(early, (int, float)) else 0.0
    return out


def _wait_callback(server: HTTPServer, box: dict[str, str], wait: float) -> None:
    end = time.monotonic() + wait
    server.timeout = 1
    while not box and time.monotonic() < end:
        server.handle_request()


def _make_server(state: str, box: dict[str, str]) -> HTTPServer:
    class H(BaseHTTPRequestHandler):
        timeout = 3   # il browser può aprire una connessione e non usarla: non deve bloccare l'attesa

        def do_GET(self) -> None:  # noqa: N802
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            good = u.path == CALLBACK and secrets.compare_digest(q.get("state", "").encode(), state.encode())
            if good:   # una risposta senza il nostro `state` non è di questo accesso: si ignora
                box.update(q)
            page = ("<!doctype html><meta charset=utf-8><title>V.A.B.S</title><p style='font:18px sans-serif;margin:3em'>"
                    + ("V.A.B.S ✓ — puoi chiudere questa pagina / you can close this page" if good else "404")).encode()
            self.send_response(200 if good else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *a: Any) -> None:   # l'indirizzo contiene il codice: mai nei log
            return

    return HTTPServer(("127.0.0.1", 0), H)


def login(open_url: Any = webbrowser.open, say: Any = print, data: Path | None = None, wait: float = LOGIN_WAIT,
          other: bool = False) -> dict[str, Any]:
    """Accesso completo. Salva solo alla fine, a controlli superati. `other`: un altro account (registrazione nuova)."""
    old = load(data)
    host_id = old.get("host_id") or "urn:uuid:" + str(uuid.uuid4())
    if other:
        old = {}
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    box: dict[str, str] = {}
    server = _make_server(state, box)
    try:
        redirect = f"http://127.0.0.1:{server.server_address[1]}{CALLBACK}"
        q = {"client_id": old.get("client_id") or "dynamic_agent_client", "ext_agent_host_id": host_id, "response_type": "code",
             "redirect_uri": redirect, "scope": SCOPES, "resource": API, "state": state, "nonce": nonce,
             "code_challenge_method": "S256", "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest())}
        if not old.get("client_id"):
            q["agent_name_hint"] = "V.A.B.S"
        plain = AUTHORIZE + "?" + urlencode(q)
        hints = {k: v for k, v in (("id_token_hint", old.get("id_token")), ("login_hint", old.get("email"))) if v}
        url = plain + ("&" + urlencode(hints) if hints else "")   # a schermo l'indirizzo senza l'identità
        say("Si apre il browser sul sito di OpenAI. Se non si apre, copia questo indirizzo nel browser di QUESTO PC:")
        say(plain)
        threading.Thread(target=lambda: open_url(url), daemon=True).start()
        _wait_callback(server, box, wait)
    finally:
        server.server_close()
    if not box:
        raise ChatGPTError("accesso non completato in tempo")
    if box.get("error") or not box.get("code"):
        raise ChatGPTError("accesso rifiutato o annullato")
    cid = box.get("client_id") or old.get("client_id")
    if not cid or cid == "dynamic_agent_client" or (old.get("client_id") and cid != old["client_id"]):
        raise ChatGPTError("registrazione incompleta: OpenAI non ha dato un identificativo valido a questa app")
    r = _http("POST", TOKEN, data={"grant_type": "authorization_code", "client_id": cid, "code": box["code"],
                                   "code_verifier": verifier, "redirect_uri": redirect, "resource": API})
    if r.status_code != 200:
        raise ChatGPTError(f"OpenAI non ha concluso l'accesso (codice {r.status_code})")
    t = r.json()
    claims = verify_id_token(str(t.get("id_token") or ""), cid, nonce)
    if old.get("sub") and claims["sub"] != old["sub"]:
        raise ChatGPTError("è un account diverso da quello di prima: per cambiarlo ./vabs.sh --chatgpt login altro")
    ident = {"client_id": cid, "sub": claims["sub"], "email": str(claims.get("email") or ""), "id_token": str(t["id_token"])}
    new = {**ident, **_token_fields(t)}
    if PLAN_SCOPE not in new.get("scopes", []) or not new.get("refresh_token") or not new.get("access_token"):
        if not connected(data):   # la registrazione resta (regole di OpenAI), ma non prende il posto di un account che funziona
            _store(ident, host_id, data)
        raise ChatGPTError("non hai dato a V.A.B.S il permesso di usare il piano ChatGPT: niente è stato collegato")
    models = list_models(new["access_token"])
    if not models:
        raise ChatGPTError("il tuo account non mette a disposizione nessun modello per questa app")
    new["models"] = models
    new["model"] = old["model"] if old.get("model") in models else models[0]
    _store(new, host_id, data)
    return new


def _account(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if k not in ("host_id", "others")}


def _store(rec: dict[str, Any], host_id: str, data: Path | None = None) -> None:
    """`rec` diventa l'account attivo; ogni altro account conserva la sua registrazione e i suoi permessi."""
    with _locked(data):
        _activate(rec, host_id, data)


def _activate(rec: dict[str, Any], host_id: str, data: Path | None) -> None:   # solo dentro _locked
    d = load(data)
    rest = [a for a in [_account(d), *(d.get("others") or [])] if a.get("client_id") and a["client_id"] != rec["client_id"]]
    _save({"host_id": host_id, **rec, "others": rest}, data)


def switch(email: str, data: Path | None = None) -> bool:
    """Rende attivo un altro account già collegato."""
    with _locked(data):   # anche la lettura: un rinnovo nel frattempo renderebbe vecchio il permesso letto
        d = load(data)
        rec = next((a for a in d.get("others") or [] if a.get("email", "").lower() == email.lower()), None)
        if rec:
            _activate(rec, d["host_id"], data)
    return rec is not None


def list_models(access: str) -> list[str]:
    r = _http("GET", API + "/models", headers={"Authorization": "Bearer " + access})
    if r.status_code != 200:
        raise ChatGPTError(f"elenco dei modelli non disponibile (codice {r.status_code})")
    return [str(m["slug"]) for m in r.json().get("models") or [] if m.get("visibility") == "list" and m.get("slug")]


def access_token(data: Path | None = None, force: str = "") -> str:
    """Il permesso valido, rinnovato se sta per scadere. `force` = quello appena rifiutato: rinnova se è ancora lui.
    Un solo rinnovo alla volta fra i processi di V.A.B.S: il permesso di rinnovo vale una volta sola."""
    def fresh(d: dict[str, Any]) -> bool:
        now, end = time.time(), float(d.get("expires_at") or 0)
        return bool(d.get("access_token")) and d["access_token"] != force and (end > now + EARLY or now < min(end, float(d.get("not_before") or 0)))

    d = load(data)
    if fresh(d):
        return str(d["access_token"])
    with _locked(data):
        d = load(data)   # un altro processo può averlo già rinnovato
        if fresh(d):
            return str(d["access_token"])
        if not d.get("refresh_token"):
            raise ChatGPTError("ChatGPT non è collegato: ./vabs.sh --chatgpt login")
        r = _http("POST", TOKEN, data={"grant_type": "refresh_token", "client_id": d["client_id"],
                                       "refresh_token": d["refresh_token"], "resource": API})
        if r.status_code != 200:
            try:
                e = r.json().get("error")
                code = str(e.get("code") if isinstance(e, dict) else e)
            except (ValueError, AttributeError):
                code = ""
            if code in _DEAD_REFRESH:   # permesso revocato o scaduto: si tiene la registrazione, si rifà l'accesso
                for k in ("access_token", "refresh_token", "expires_at"):
                    d.pop(k, None)
                _save(d, data)
                raise ChatGPTError("il collegamento con ChatGPT è scaduto o è stato tolto: ./vabs.sh --chatgpt login")
            raise httpx.TransportError(f"rinnovo del permesso ChatGPT non riuscito (codice {r.status_code})")
        d.update(_token_fields(r.json()))
        _save(d, data)
        return str(d["access_token"])


def logout(data: Path | None = None) -> bool:
    """Toglie i permessi dell'account attivo dal PC e li revoca da OpenAI. False se la revoca non è confermata. La registrazione resta (regole di OpenAI)."""
    ok = True
    with _locked(data):
        d = load(data)
        if d.get("refresh_token"):
            ok = False
            for i in range(3):
                try:
                    r = _http("POST", REVOKE, data={"token": d["refresh_token"], "token_type_hint": "refresh_token", "client_id": d["client_id"]})
                    ok = r.status_code == 200
                    if ok or r.status_code < 500:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.5 * (i + 1))
        if d:
            _save({k: d[k] for k in ("host_id", "client_id", "sub", "model", "others") if d.get(k)}, data)
    return ok


# ------------------------------------------------------------------ traduzione chat.completions ⇄ responses
def _content(c: Any, role: str) -> Any:
    if not isinstance(c, list):
        return str(c or "")
    out = []
    for p in c:
        if p.get("type") == "text":
            out.append({"type": "output_text" if role == "assistant" else "input_text", "text": p.get("text") or ""})
        elif p.get("type") == "image_url":
            out.append({"type": "input_image", "image_url": (p.get("image_url") or {}).get("url") or ""})
    return out


def to_request(model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """I campi non ammessi (temperature, max_output_tokens…) non si mandano; i ruoli «system» diventano istruzioni."""
    system: list[str] = []
    items: list[dict[str, Any]] = []
    for m in messages:
        role, c = m.get("role"), m.get("content")
        if role == "system":
            if items:
                items.append({"role": "developer", "content": _content(c, "developer")})
            else:
                system.append(str(c or ""))
        elif role == "tool" and not tools:
            items.append({"role": "user", "content": f"[risultato dello strumento] {c or ''}"})
        elif role == "tool":
            items.append({"type": "function_call_output", "call_id": m.get("tool_call_id") or "", "output": c if isinstance(c, str) else json.dumps(c, ensure_ascii=False) if c else ""})
        else:
            if c:
                items.append({"role": role, "content": _content(c, str(role))})
            for tc in m.get("tool_calls") or []:
                if not tools:   # la richiesta non dichiara strumenti: la cronologia va come testo, valido comunque
                    items.append({"role": "assistant", "content": f"[strumento {tc['function']['name']}] {tc['function'].get('arguments') or ''}"})
                    continue
                items.append({"type": "function_call", "call_id": tc["id"], "name": tc["function"]["name"], "namespace": "vabs",
                              "arguments": tc["function"].get("arguments") or "{}"})
    req: dict[str, Any] = {"model": model, "input": items, "store": False, "stream": True}
    if system:
        req["instructions"] = "\n\n".join(system)
    if tools:   # su questa strada le funzioni vanno raggruppate in uno spazio di nomi
        req["tools"] = [{"type": "namespace", "name": "vabs", "description": "Strumenti di V.A.B.S sul PC dell'utente.",
                         "tools": [{"type": "function", "name": t["function"]["name"], "description": t["function"].get("description") or "",
                                    "parameters": t["function"].get("parameters") or {"type": "object", "properties": {}}, "strict": False}
                                   for t in tools]}]
    return req


def _chunk(content: str = "", calls: Any = None, finish: str | None = None, usage: Any = None) -> NS:
    return NS(usage=usage, choices=[NS(delta=NS(content=content, tool_calls=calls), finish_reason=finish)])


def _fail(code: str, msg: str) -> Exception:
    """L'errore di OpenAI come eccezione che il router sa già trattare."""
    import openai
    text = f"{code}: {msg}"[:400]
    kind: Any = openai.APIStatusError
    status = 500
    if code in _PAUSE or code == "rate_limit_exceeded":
        kind, status = openai.RateLimitError, 429
        text += f" — limite del piano ChatGPT o di questa app ({USAGE_URL}); " + (LIMIT_WAIT if code in _PAUSE else "")
    elif code in ("context_length_exceeded",):
        kind, status, text = openai.BadRequestError, 400, text + " (context length)"
    elif code in ("subscription_sharing_user_not_eligible", "subscription_sharing_route_not_supported"):
        kind, status = openai.PermissionDeniedError, 403
    return kind(text, response=httpx.Response(status, request=httpx.Request("POST", API + "/responses")), body=None)


class Client:
    """Stessa forma di AsyncOpenAI per ciò che il router usa: `chat.completions.create` e `models.list`."""

    def __init__(self, timeout: Any = None, data: Path | None = None, on_token: Any = None) -> None:
        self._data, self._timeout, self._on_token = data, timeout, on_token
        self._sdk: tuple[str, Any] = ("", None)
        self.chat = NS(completions=NS(create=self._create))
        self.models = NS(list=self._list)

    async def _token(self, force: str = "") -> str:
        import asyncio
        tok = await asyncio.to_thread(access_token, self._data, force)
        if self._on_token:   # il filtro dei segreti deve conoscere anche i permessi rinnovati
            self._on_token(tok)
        return tok

    async def _list(self) -> Any:
        import asyncio
        ids = await asyncio.to_thread(list_models, await self._token())
        return NS(data=[NS(id=i) for i in ids])

    async def _open(self, req: dict[str, Any]) -> Any:
        import openai
        tok = await self._token()
        for again in (True, False):
            if self._sdk[0] != tok:
                self._sdk = (tok, openai.AsyncOpenAI(api_key=tok, base_url=API, timeout=self._timeout, max_retries=0))
            try:
                return await self._sdk[1].responses.create(**req)
            except openai.AuthenticationError:
                if not again:
                    raise
                tok = await self._token(force=tok)
            except openai.APIStatusError as e:
                code = "payment_required" if e.status_code == 402 else str(getattr(e, "code", "") or "")
                raise (_fail(code, str(e)) if code in _PAUSE else e) from e

    async def _create(self, *, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None,
                      stream: bool = False, **_unsupported: Any) -> Any:
        events = self._events(await self._open(to_request(model, messages, tools)))
        if stream:
            return events
        text, usage, finish = "", None, None
        calls: list[Any] = []
        async for ch in events:
            d = ch.choices[0]
            calls += d.delta.tool_calls or []
            text, usage, finish = text + (d.delta.content or ""), ch.usage or usage, d.finish_reason or finish
        return NS(choices=[NS(message=NS(content=text, tool_calls=calls or None), finish_reason=finish)], usage=usage)

    @staticmethod
    async def _events(stream: Any) -> AsyncIterator[Any]:
        n, done = 0, False
        try:
            async for ev in stream:
                t = ev.type
                if t in ("response.output_text.delta", "response.refusal.delta"):
                    yield _chunk(ev.delta)
                elif t == "response.output_item.done" and ev.item.type == "function_call":
                    yield _chunk(calls=[NS(index=n, id=ev.item.call_id, function=NS(name=ev.item.name, arguments=ev.item.arguments))])
                    n += 1
                elif t in ("response.completed", "response.incomplete"):
                    u = ev.response.usage
                    why = getattr(ev.response.incomplete_details, "reason", "") if t == "response.incomplete" else ""
                    yield _chunk(finish="length" if why == "max_output_tokens" else ("content_filter" if why else ("tool_calls" if n else "stop")),
                                 usage=NS(prompt_tokens=u.input_tokens, completion_tokens=u.output_tokens) if u else None)
                    done = True
                elif t == "response.failed":
                    e = ev.response.error
                    raise _fail(str(getattr(e, "code", "") or "unknown_error"), str(getattr(e, "message", "") or ""))
                elif t == "error":
                    raise _fail(str(getattr(ev, "code", "") or "unknown_error"), str(getattr(ev, "message", "") or ""))
            if not done:   # senza «completed» la risposta non è finita: mai spacciarla per intera
                raise _fail("stream_interrupted", "risposta interrotta")
        finally:
            await stream.close()


def refresh_models(data: Path | None = None) -> list[str]:
    """rilegge i modelli del piano collegato (solo l'elenco, nessuna domanda). Il modello scelto resta dell'utente."""
    if not connected(data):
        return []
    try:
        models = list_models(access_token(data))
    except (ChatGPTError, httpx.HTTPError, OSError, ValueError):
        return ["ChatGPT: elenco dei modelli non disponibile adesso"]
    with _locked(data):
        d = load(data)
        old = d.get("models") or []
        if not models or not d.get("model") or set(models) == set(old):
            return []
        _save({**d, "models": models}, data)
    out = [f"ChatGPT: elenco dei modelli aggiornato, {len(set(models) - set(old))} nuovi"]
    return out if d["model"] in models else out + [f"! ChatGPT: il modello che hai scelto ({d['model']}) non c'è più, scegline un altro in Collegamenti"]


def set_model(name: str, data: Path | None = None) -> None:
    if name not in (load(data).get("models") or []):
        raise ValueError("questo modello non è nell'elenco del tuo piano ChatGPT")
    with _locked(data):
        _save({**load(data), "model": name}, data)


# ------------------------------------------------------------------ comando
def status_line(data: Path | None = None) -> str:
    d = load(data)
    if connected(data):
        return f"ChatGPT: collegato col tuo abbonamento (modello {d['model']}); consumi e tetto: {USAGE_URL}"
    return "ChatGPT: non collegato. Se hai un abbonamento: ./vabs.sh --chatgpt login"


def cli(args: list[str], ask: Any = None, data: Path | None = None) -> int:
    """`--chatgpt [stato|login [altro]|logout|modello NOME|account EMAIL]`: solo dal terminale del PC."""
    from .provider_terms import _ask, _yes
    cmd = (args[0] if args else "stato").lower()
    if cmd in ("stato", "status"):
        print(status_line(data))
        d = load(data)
        if connected(data):
            print("modelli: " + ", ".join(d.get("models") or []) + " — si cambia con ./vabs.sh --chatgpt modello NOME")
            print("account: " + ", ".join([f"{d.get('email')} (attivo)", *(a.get("email", "") for a in d.get("others") or [] if _ready(a))])
                  + " — si cambia con ./vabs.sh --chatgpt account EMAIL")
        elif any(_ready(a) for a in d.get("others") or []):
            print("altri account collegati: " + ", ".join(a.get("email", "") for a in d["others"] if _ready(a)) + " — ./vabs.sh --chatgpt account EMAIL")
        return 0
    if cmd in ("modello", "model"):
        d = load(data)
        if not connected(data):
            print(status_line(data))
            return 1
        if len(args) < 2 or args[1] not in (d.get("models") or []):
            print("scegli uno di questi modelli: " + ", ".join(d.get("models") or []))
            return 1
        set_model(args[1], data)
        print(f"✓ modello di ChatGPT: {args[1]} (vale dal prossimo avvio di V.A.B.S)")
        return 0
    if cmd == "account":
        if len(args) < 2 or not switch(args[1], data):
            print("nessun altro account collegato con questa email: ./vabs.sh --chatgpt login altro")
            return 1
        print(status_line(data))
        return 0
    if cmd in ("logout", "togli", "esci"):
        ok = logout(data)
        print("✓ ChatGPT scollegato" if ok else "ChatGPT tolto da questo PC, ma OpenAI non ha confermato: togli V.A.B.S anche da ChatGPT → Impostazioni")
        return 0
    if cmd not in ("login", "collega", "entra"):
        print("uso: ./vabs.sh --chatgpt [stato|login|login altro|logout|modello NOME|account EMAIL]")
        return 2
    if ask is None and not sys.stdin.isatty():
        print("l'accesso si fa da un terminale del PC")
        return 2
    print(INFO)
    try:
        if not _yes((ask or _ask)("Vuoi collegare il tuo abbonamento ChatGPT? [s/N] ")):
            print("ChatGPT resta scollegato; gli altri modelli funzionano come prima")
            return 1
        d = login(data=data, other=len(args) > 1 and args[1].lower() in ("altro", "other"))
    except (EOFError, KeyboardInterrupt):
        print("\nannullato: ChatGPT resta scollegato")
        return 2
    except (ChatGPTError, httpx.HTTPError, ValueError) as e:
        print(f"✗ ChatGPT non collegato: {e}")
        return 1
    print(f"✓ Stai usando il tuo piano ChatGPT (modello {d['model']}). Consumi e tetto per questa app: {USAGE_URL}")
    print("Riavvia V.A.B.S (e il servizio dell'app: systemctl --user restart vabs-web.service) per usarlo.")
    return 0
