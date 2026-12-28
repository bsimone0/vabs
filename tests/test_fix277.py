"""fix277 — l'abbonamento ChatGPT dell'utente come modello in più. Tutto contro un finto OpenAI su 127.0.0.1: niente rete."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from vabs import backup, chatgpt, netcheck, provider_terms, providers
from vabs.freeguard import FreeGuard
from vabs import llm_router
from vabs.llm_router import EXCLUDE, LLMRouter

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ALTRA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
VERI = {k: getattr(chatgpt, k) for k in ("API", "AUTHORIZE", "TOKEN", "REVOKE", "JWKS", "ISSUER")}


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def jwt(claims: dict, key=KEY, alg="RS256") -> str:
    h = b64(json.dumps({"alg": alg, "kid": "k1"}).encode()) + "." + b64(json.dumps(claims).encode())
    return h + "." + b64(key.sign(h.encode(), padding.PKCS1v15(), hashes.SHA256()))


class Finto:
    """Il finto OpenAI: accesso, rinnovo, modelli, risposte. `st` si cambia nelle prove."""

    def __init__(self):
        st = self.st = {"scope": chatgpt.SCOPES, "sub": "utente-1", "key": KEY, "nonce": None, "refresh": 200, "refresh_code": "", "risposte": [], "revoca": 200, "aud": None, "alg": "RS256"}
        self.log: list[tuple[str, dict, str]] = []
        self.valid, self.n, self.auth = "", 0, {}
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): return

            def out(self, code, obj, ctype="application/json"):
                b = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
                self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_GET(self):
                me.log.append((self.path, {}, self.headers.get("Authorization", "")))
                if self.path == "/jwks":
                    p = KEY.public_key().public_numbers()
                    return self.out(200, {"keys": [{"kid": "k1", "kty": "RSA", "n": b64(p.n.to_bytes(256, "big")), "e": b64(p.e.to_bytes(3, "big"))}]})
                self.out(200, {"models": [{"slug": "gpt-a", "visibility": "list"}, {"slug": "nascosto", "visibility": "hide"}, {"slug": "gpt-b", "visibility": "list"}]})

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                body = json.loads(raw) if raw.startswith("{") else {k: v[0] for k, v in parse_qs(raw).items()}
                me.log.append((self.path, body, self.headers.get("Authorization", "")))
                if self.path == "/token":
                    if body["grant_type"] == "authorization_code":
                        a = me.auth
                        if b64(hashlib.sha256(body["code_verifier"].encode()).digest()) != a["code_challenge"] or body["redirect_uri"] != a["redirect_uri"] or "client_secret" in body:
                            return self.out(400, {"error": "invalid_grant"})
                    elif st["refresh"] != 200:
                        return self.out(st["refresh"], {"error": {"code": st["refresh_code"]}})
                    elif body["refresh_token"] != f"rinnovo-{me.n}":
                        return self.out(400, {"error": "refresh_token_reused"})
                    me.n += 1; me.valid = f"permesso-segreto-{me.n}"
                    t = {"access_token": me.valid, "refresh_token": f"rinnovo-{me.n}", "expires_in": 3600, "scope": st["scope"]}
                    if body["grant_type"] == "authorization_code":
                        t["id_token"] = jwt({"iss": chatgpt.ISSUER, "aud": st["aud"] or body["client_id"], "exp": time.time() + 600, "sub": st["sub"], "email": st.get("email") or "u" + "@" + "esempio.it", "nonce": st["nonce"] or me.auth["nonce"]}, st["key"], st["alg"])
                    return self.out(200, t)
                if self.path == "/revoke":
                    return self.out(st["revoca"], b"")
                if self.path == "/v1/chat/completions":   # il modello «locale» di riserva
                    return self.out(200, b'data: {"id":"x","object":"chat.completion.chunk","created":1,"model":"m","choices":[{"index":0,"delta":{"content":"dal locale"}}]}\n\ndata: [DONE]\n\n', "text/event-stream")
                if self.headers.get("Authorization") != "Bearer " + me.valid:
                    return self.out(401, {"error": {"message": "no", "code": "subscription_sharing_invalid_user"}})
                r = st["risposte"].pop(0) if st["risposte"] else testo("ciao")
                if isinstance(r, tuple):
                    return self.out(r[0], {"error": {"message": "limite", "code": r[1]}})
                self.out(200, "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in r).encode(), "text/event-stream")

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def browser(self, extra=None, prima=None):
        """L'utente che accede: segue l'indirizzo e torna alla pagina locale."""
        def go(url):
            q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
            self.auth = q
            for bad in prima or []:
                with contextlib.suppress(Exception): urllib.request.urlopen(q["redirect_uri"] + "?" + urlencode(bad), timeout=5).read()
            ans = {"code": "c1", "state": q["state"], "client_id": "oaiapp_1", **(extra or {})}
            urllib.request.urlopen(q["redirect_uri"] + "?" + urlencode({k: v for k, v in ans.items() if v}), timeout=5).read()
        return go


def finale(tipo="response.completed", **r):
    return {"type": tipo, "sequence_number": 9, "response": {"id": "r", "object": "response", "created_at": 1, "model": "gpt-a", "output": [], "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
            "usage": {"input_tokens": 11, "output_tokens": 4, "total_tokens": 15, "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}, **r}}


def testo(*pezzi):
    return [{"type": "response.output_text.delta", "delta": p, "item_id": "i", "output_index": 0, "content_index": 0, "sequence_number": i, "logprobs": []} for i, p in enumerate(pezzi)] + [finale()]


def chiamata(nome, args):
    return [{"type": "response.output_item.done", "output_index": 0, "sequence_number": 1, "item": {"type": "function_call", "id": "f", "call_id": "call_9", "name": nome, "namespace": "vabs", "arguments": json.dumps(args), "status": "completed"}}, finale()]


@contextlib.contextmanager
def casa(collega=True, locale=False):
    old, on = dict(os.environ), netcheck.online
    with tempfile.TemporaryDirectory() as td:
        f, home = Finto(), Path(td) / "home"
        home.mkdir()
        for k in [k for k in os.environ if k.endswith(("_API_KEY", "_API_KEYS", "_MODELS")) or k.startswith(("VABS_PROVIDER", "VABS_BUDGET", "OPENAI"))]:
            del os.environ[k]
        os.environ.update(XDG_DATA_HOME=str(Path(td) / "dati"), LOCALAPPDATA=str(Path(td) / "dati"), HOME=td, USERPROFILE=td, VABS_HOME=str(home), NO_PROXY="127.0.0.1")
        (home / ".env").write_text("")
        if locale:
            providers.save_config(home, {"providers": [{"name": "ollama", "base_url": f.url + "/v1", "key_env": "OLLAMA_API_KEY", "models": ["m"], "max_input_tokens": 30000}]})
        chatgpt.API, chatgpt.TOKEN, chatgpt.REVOKE, chatgpt.JWKS = f.url + "/api/v1", f.url + "/token", f.url + "/revoke", f.url + "/jwks"
        netcheck.online = lambda *a, **k: True
        d = chatgpt.data_dir(); d.mkdir(parents=True, exist_ok=True)
        assert str(d).startswith(td), d
        try:
            if collega:
                chatgpt.login(f.browser(), lambda *_: None, wait=20)
                f.log.clear()
            yield f, d, home
        finally:
            for k, v in VERI.items(): setattr(chatgpt, k, v)
            netcheck.online = on
            f.srv.shutdown(); f.srv.server_close()
            os.environ.clear(); os.environ.update(old)


def router(home, d, guard=False):
    return LLMRouter(env_path=home / ".env", log_path=d / "r.jsonl", home=home, guard=FreeGuard(home, d) if guard else None)


def test_indirizzi_fissi_e_ufficiali():
    assert VERI["API"] == "https://api.openai.com/v1" and all(urlparse(v)[:2] == ("https", "auth.openai.com") for k, v in VERI.items() if k != "API")
    os.environ["CHATGPT_BASE_URL"] = "https://cattivo.example"
    try: assert chatgpt.spec().base_url == VERI["API"]
    finally: del os.environ["CHATGPT_BASE_URL"]


def test_accesso():
    with casa(collega=False) as (f, d, _):
        detto = []
        r = chatgpt.login(f.browser(prima=[{"code": "rubato", "state": "falso", "client_id": "x"}, {"error": "access_denied"}]), detto.append, wait=20)
        q = f.auth
        assert q["client_id"] == "dynamic_agent_client" and q["agent_name_hint"] == "V.A.B.S" and q["code_challenge_method"] == "S256" and q["redirect_uri"].startswith("http://127.0.0.1:") and q["ext_agent_host_id"].startswith("urn:uuid:")
        assert next(b for p, b, _ in f.log if p == "/token")["code"] == "c1"   # la risposta con lo stato sbagliato è stata ignorata
        assert r["model"] == "gpt-a" and r["models"] == ["gpt-a", "gpt-b"] and chatgpt.connected()
        p = d / "chatgpt.json"
        assert os.name == "nt" or p.stat().st_mode & 0o777 == 0o600
        assert "permesso-segreto" not in "\n".join(detto)
        idt = chatgpt.load()["id_token"]
        chatgpt.login(f.browser({"client_id": ""}), detto.append, wait=20)   # la seconda volta: stessa registrazione, stesso PC
        assert f.auth["client_id"] == "oaiapp_1" and "agent_name_hint" not in f.auth and f.auth["ext_agent_host_id"] == q["ext_agent_host_id"]
        assert f.auth["id_token_hint"] == idt and f.auth["login_hint"] == "u" + "@" + "esempio.it"
        assert "id_token_hint" not in "\n".join(detto) and idt not in "\n".join(detto)   # l'indirizzo a schermo è senza identità
        f.st.update(sub="utente-2", email="due" + "@" + "esempio.it")
        chatgpt.login(f.browser({"client_id": "oaiapp_2"}), detto.append, wait=20, other=True)
        d2 = chatgpt.load()
        assert f.auth["client_id"] == "dynamic_agent_client" and "id_token_hint" not in f.auth and d2["sub"] == "utente-2"
        assert [a["client_id"] for a in d2["others"]] == ["oaiapp_1"] and d2["others"][0]["refresh_token"] and "host_id" not in d2["others"][0]
        with contextlib.redirect_stdout(io.StringIO()) as s:   # si torna al primo senza rifare l'accesso, e niente si mescola
            assert chatgpt.cli(["account", "U" + "@" + "esempio.it"]) == 0 and chatgpt.cli(["account", "boh"]) == 1 and chatgpt.cli([]) == 0
        d3 = chatgpt.load()
        assert d3["client_id"] == "oaiapp_1" and d3["sub"] == "utente-1" and d3["others"][0]["client_id"] == "oaiapp_2" and "due" + "@" in s.getvalue() and chatgpt.connected()
        f.st.update(sub="utente-3", email="tre" + "@" + "esempio.it")
        chatgpt.login(f.browser({"client_id": "oaiapp_3"}), detto.append, wait=20, other=True)
        assert sorted(a["client_id"] for a in chatgpt.load()["others"]) == ["oaiapp_1", "oaiapp_2"]


def test_connessione_muta_non_blocca():
    """Chrome apre connessioni in anticipo e a volte non le usa: il ritorno dal sito deve arrivare lo stesso."""
    import socket
    with casa(collega=False) as (f, d, _):
        muti, vero = [], f.browser()
        def go(url):
            muti.append(socket.create_connection(("127.0.0.1", urlparse(parse_qs(urlparse(url).query)["redirect_uri"][0]).port))); time.sleep(0.3); vero(url)
        t = time.monotonic(); chatgpt.login(go, lambda *_: None, wait=20)
        assert chatgpt.connected() and time.monotonic() - t < 12
        muti[0].close()


def test_scritture_insieme():
    """Cambiare modello mentre un altro processo rinnova non deve riportare indietro il permesso, che vale una volta sola."""
    with casa() as (f, d, _):
        scaduto(d); vero = chatgpt._http
        def lento(*a, **k):
            r = vero(*a, **k); time.sleep(0.6); return r
        chatgpt._http = lento
        try:
            t = threading.Thread(target=chatgpt.access_token); t.start(); time.sleep(0.2)
            with contextlib.redirect_stdout(io.StringIO()): assert chatgpt.cli(["modello", "gpt-b"]) == 0
            t.join()
        finally: chatgpt._http = vero
        j = chatgpt.load(); assert j["refresh_token"] == "rinnovo-2" and j["model"] == "gpt-b", j


def test_cambio_account_e_uscita():
    with casa() as (f, d, _):
        due = "due" + "@" + "esempio.it"; f.st.update(sub="utente-2", email=due)
        chatgpt.login(f.browser({"client_id": "oaiapp_2"}), lambda *_: None, wait=20, other=True)
        letto, vero = [], chatgpt.load   # la scelta dell'account si legge a file bloccato
        from vabs import oscompat
        def spia(*a):
            with (d / "chatgpt.lock").open("a+") as g:
                try: oscompat.lock_file(g, blocking=False); letto.append("libero")
                except OSError: letto.append("bloccato")
            return vero(*a)
        chatgpt.load = spia
        try: assert chatgpt.switch("u" + "@" + "esempio.it")
        finally: chatgpt.load = vero
        assert letto and set(letto) == {"bloccato"}, letto
        chatgpt.logout()
        with contextlib.redirect_stdout(io.StringIO()) as s: chatgpt.cli([])
        assert due in s.getvalue()   # chi esce da un account vede ancora l'altro


def test_non_in_flusso_e_non_troppo_presto():
    with casa() as (f, d, _):
        f.st["risposte"] = [chiamata("read_file", {"path": "a"})]
        r = asyncio.run(chatgpt.Client()._create(model="gpt-a", messages=[{"role": "user", "content": "x"}], tools=TOOLS)).choices[0]
        assert r.finish_reason == "tool_calls" and r.message.tool_calls[0].function.name == "read_file"
        j = chatgpt.load(); j.update(expires_at=time.time() + 60, not_before=time.time() + 50); (d / "chatgpt.json").write_text(json.dumps(j))
        assert chatgpt.access_token() == "permesso-segreto-1"   # OpenAI dice «non prima di»: finché vale si usa questo
        j["not_before"] = 0; (d / "chatgpt.json").write_text(json.dumps(j)); assert chatgpt.access_token() == "permesso-segreto-2"


def test_accessi_rifiutati_non_salvano_niente():
    casi = [({}, {"error": "access_denied", "code": ""}), ({"scope": "openid email offline_access"}, {}), ({"nonce": "altro"}, {}), ({"key": ALTRA}, {}), ({"aud": "altra-app"}, {}), ({"alg": "none"}, {}),
            ({}, {"client_id": ""}), ({}, {"client_id": "dynamic_agent_client"})]
    for st, extra in casi:
        with casa(collega=False) as (f, d, _):
            f.st.update(st)
            try: chatgpt.login(f.browser(extra), lambda *_: None, wait=20)
            except chatgpt.ChatGPTError: pass
            else: raise AssertionError((st, extra))
            assert not chatgpt.connected() and "token" not in str(chatgpt.load().keys() - {"id_token"}), (st, extra)
            assert (d / "chatgpt.json").exists() is ("scope" in st), (st, extra)   # senza il permesso resta solo la registrazione, come chiede OpenAI
    with casa() as (f, d, _):   # un secondo account senza permesso sul piano non spegne il primo
        f.st.update(sub="utente-2", scope="openid email offline_access")
        try: chatgpt.login(f.browser({"client_id": "oaiapp_2"}), lambda *_: None, wait=20, other=True)
        except chatgpt.ChatGPTError: pass
        assert chatgpt.connected() and chatgpt.load()["client_id"] == "oaiapp_1"
    with casa() as (f, d, _):   # un altro account non prende il posto di quello collegato
        prima = (d / "chatgpt.json").read_text(); f.st["sub"] = "utente-2"
        try: chatgpt.login(f.browser(), lambda *_: None, wait=20)
        except chatgpt.ChatGPTError: pass
        else: raise AssertionError("account diverso accettato")
        assert (d / "chatgpt.json").read_text() == prima


def scaduto(d):
    j = chatgpt.load(); j["expires_at"] = 0; (d / "chatgpt.json").write_text(json.dumps(j))


def test_rinnovo():
    with casa() as (f, d, _):
        scaduto(d); fuori = []
        ts = [threading.Thread(target=lambda: fuori.append(chatgpt.access_token())) for _ in range(6)]
        [t.start() for t in ts]; [t.join() for t in ts]
        assert set(fuori) == {"permesso-segreto-2"} and len([1 for p, *_ in f.log if p == "/token"]) == 1   # uno solo: il permesso di rinnovo vale una volta
        scaduto(d); f.st.update(refresh=503)
        try: chatgpt.access_token()
        except chatgpt.httpx.TransportError: pass
        assert chatgpt.connected()   # guasto di rete: niente si cancella
        f.st.update(refresh=400, refresh_code="refresh_token_invalidated")
        try: chatgpt.access_token()
        except chatgpt.ChatGPTError as e: assert "login" in str(e)
        assert not chatgpt.connected() and chatgpt.load()["client_id"] == "oaiapp_1"


TOOLS = [{"type": "function", "function": {"name": "read_file", "description": "legge", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}}}}]
STORIA = [{"role": "system", "content": "Regole"}, {"role": "user", "content": "leggi"}, {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}]},
          {"role": "tool", "tool_call_id": "c1", "content": "testo"}, {"role": "system", "content": "nota"}, {"role": "assistant", "content": "fatto"}, {"role": "user", "content": [{"type": "text", "text": "ecco"}, {"type": "image_url", "image_url": {"url": "data:x"}}]}]


def test_traduzione():
    r = chatgpt.to_request("gpt-a", STORIA, TOOLS)
    assert set(r) == {"model", "input", "store", "stream", "instructions", "tools"} and r["store"] is False and r["stream"] is True and r["instructions"] == "Regole"
    assert not [i for i in r["input"] if i.get("role") == "system"] and r["input"][3] == {"role": "developer", "content": "nota"}
    assert r["input"][1]["type"] == "function_call" and r["input"][2] == {"type": "function_call_output", "call_id": "c1", "output": "testo"}
    assert r["input"][-1]["content"][1] == {"type": "input_image", "image_url": "data:x"} and r["tools"][0]["type"] == "namespace" and r["tools"][0]["tools"][0]["name"] == "read_file" and r["input"][1]["namespace"] == "vabs"
    r = chatgpt.to_request("gpt-a", STORIA)   # senza strumenti dichiarati la cronologia va come testo
    assert "tools" not in r and all("role" in i and "namespace" not in i for i in r["input"]) and "testo" in r["input"][2]["content"] and r["input"][2]["role"] == "user"


def test_nel_router():
    with casa(locale=True) as (f, d, home):
        r = router(home, d, guard=True)
        assert not r.guard.locked and "Non è gratuito" in r.guard.report() and "Tutto gratuito" not in r.guard.report()
        assert r._order("smart")[0] == "chatgpt" and r._order("fast")[-1] == "chatgpt"
        f.st["risposte"] = [chiamata("read_file", {"path": "a.py"}), testo("Tut", "to a posto")]
        out = asyncio.run(r.chat([{"role": "user", "content": "la chiave è permesso-segreto-1 fine"}], TOOLS))
        assert out["provider"] == "chatgpt" and out["tool_calls"][0]["name"] == "read_file" and out["tool_calls"][0]["arguments"] == {"path": "a.py"}
        out = asyncio.run(r.chat([{"role": "user", "content": "e poi?"}]))
        assert out["text"] == "Tutto a posto" and out["usage"] == {"prompt": 11, "completion": 4} and out["finish"] == "stop"
        corpi = [b for p, b, _ in f.log if p.endswith("/responses")]
        assert not {"temperature", "max_output_tokens", "max_tokens", "user", "metadata"} & set(corpi[0])
        f.valid = "revocato"   # il permesso non vale più prima della scadenza: si rinnova e si ripete, una volta
        assert asyncio.run(r.chat([{"role": "user", "content": "ancora"}]))["text"] == "ciao"
        asyncio.run(r.chat([{"role": "user", "content": "il permesso è " + f.valid + " fine"}]))
        assert f.valid not in json.dumps([b for p, b, _ in f.log if p.endswith("/responses")][-1]) and "permesso-segreto" not in (d / "r.jsonl").read_text()   # il filtro conosce anche quello rinnovato
        assert asyncio.run(r.ping(provider="chatgpt"))[0][1]


def test_limite_e_guasti_passano_agli_altri():
    llm_router.LOCAL_AVOID_WAIT = 0   # senza l'attesa di cortesia: qui interessa solo il passaggio
    for r0 in ((429, "subscription_sharing_usage_limit_exceeded"), (402, "x"), (403, "subscription_sharing_user_not_eligible"), (503, "subscription_sharing_usage_unavailable"),
               [finale("response.failed", error={"code": "subscription_sharing_usage_limit_exceeded", "message": "m"})], testo("a metà")[:1]):
        with casa(locale=True) as (f, d, home):
            r = router(home, d, guard=True); f.st["risposte"] = [r0]
            r.wait_budget = 0
            out = asyncio.run(r.chat([{"role": "user", "content": "ciao"}]))
            assert out["text"] == "dal locale" and out["provider"] == "ollama", (r0, out)
            assert not r.guard.refresh(), r0   # un limite o un pagamento del piano non blocca i gratuiti
            s = r._by_provider["chatgpt"][0]
            if "usage_limit" in json.dumps(r0) or r0[0] == 402: assert s.cooldown_until - time.monotonic() > 1500, r0


def test_ospiti_mai_e_nessun_altro_modo():
    with casa(locale=True) as (f, d, home):
        r = router(home, d); tok = EXCLUDE.set(provider_terms.guest_exclusions(r._by_provider))
        try: assert not r._allowed(r._by_provider["chatgpt"][0])
        finally: EXCLUDE.reset(tok)
        assert "chatgpt" in provider_terms.guest_exclusions([])
        for nome in ("chatgpt", "oai"):   # una chiave API di OpenAI resta vietata, e il nome è riservato
            providers.save_config(home, {"providers": [{"name": nome, "base_url": "https://api.openai.com/v1", "key_env": "OAI_API_KEY", "models": ["g"], "max_input_tokens": 9000, "free_evidence": "https://x.example"}]})
            os.environ["OAI_API_KEY"] = "chiave-finta-lunga-123"
            r2 = router(home, d, guard=True)   # fix278: non ferma tutto, ma da providers.json non parte lo stesso
            assert not any(r2._allowed(s) for s in r2._by_provider.get("oai", [])) and r2.guard.violations, nome
    g = FreeGuard(home, d)   # la guardia lascia passare solo quel provider, a quell'indirizzo e senza chiave
    for spec, buono in ((providers.ProviderSpec("chatgpt", VERI["API"], "", ("g",), 9), True), (providers.ProviderSpec("chatgpt", VERI["API"], "OPENAI_API_KEY", ("g",), 9), False),
                        (providers.ProviderSpec("altro", VERI["API"], "", ("g",), 9), False)):
        assert (not g._check_provider(spec, ["g"])) is buono, spec
    with casa(collega=False, locale=True) as (f, d, home):
        assert "chatgpt" not in router(home, d)._by_provider and not [p for p, *_ in f.log]


def test_logout_copie_e_comando():
    with casa() as (f, d, _):
        s = io.StringIO()
        with contextlib.redirect_stdout(s):
            assert chatgpt.cli([]) == 0 and chatgpt.cli(["modello", "gpt-b"]) == 0 and chatgpt.cli(["modello", "nascosto"]) == 1 and chatgpt.cli(["boh"]) == 2
            assert chatgpt.cli(["login"], ask=lambda _: "n") == 1 and chatgpt.connected()
        assert chatgpt.load()["model"] == "gpt-b" and "permesso-segreto" not in s.getvalue() and "rinnovo-" not in s.getvalue()
        import tarfile
        assert backup._filter(tarfile.TarInfo("dati/chatgpt.json")) is None
        assert chatgpt.logout() and f.log[-1][0] == "/revoke" and f.log[-1][1]["token"] == "rinnovo-1"
        assert not chatgpt.connected() and "rinnovo" not in (d / "chatgpt.json").read_text() and "esempio.it" not in (d / "chatgpt.json").read_text()
    with casa() as (f, d, _):
        f.st["revoca"] = 400
        assert chatgpt.logout() is False and not chatgpt.connected()   # tolto dal PC, e l'utente viene avvisato


def test_domande_tradotte():
    """Le domande di --chatgpt, --gemini-terms, --groq-terms e --nvidia-terms restavano in italiano con l'interfaccia inglese."""
    import builtins
    import re
    from vabs import i18n
    viste, vero = [], builtins.input
    with casa(collega=False):
      os.environ["VABS_LANG"] = "en"
      try:
        assert i18n.lang() == "en"
        builtins.input = lambda p="": viste.append(p) or "n"
        with contextlib.redirect_stdout(io.StringIO()):
            for f in (provider_terms.cli, provider_terms.cli_groq, provider_terms.cli_nvidia): f("")
            chatgpt.cli(["login"], ask=provider_terms._ask)
        assert len(viste) == 4 and all("[y/N]" in v for v in viste), viste
        for m in set(re.findall(r'ChatGPTError\("([^"]+)"\)', Path(chatgpt.__file__).read_text(encoding="utf-8"))) - {"firma dell'identità non riconosciuta", "identità non verificata (dati non corrispondenti)"}:
            assert i18n.tr(m) != m, m
      finally:
        builtins.input = vero


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in tests:
        try: t(); ok += 1; print("PASS", t.__name__)
        except Exception: print("FAIL", t.__name__); traceback.print_exc(file=sys.stdout)
    print(f"test_fix277: {ok}/{len(tests)}")
    sys.exit(ok != len(tests))
