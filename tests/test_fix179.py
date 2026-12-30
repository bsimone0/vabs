"""test_fix179 — modelli locali per QUALSIASI pc: ragionamento riconosciuto, piano installati/da installare, prova con strumenti,
decisione di V.A.B.S con «consiglio», ripiego del download diretto con sha256."""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests.stubs")  # noqa: F401,E402
from vabs import local_models as L  # noqa: E402

HW = {"ram_total": 7.6, "ram_free": 5.3, "vram": 6.0, "cores": 12, "load": 0.1}
BIG = {"ram_total": 64.0, "ram_free": 50.0, "vram": 0.0, "cores": 16, "load": 0.1}
TINY = {"ram_total": 4.0, "ram_free": 2.0, "vram": 0.0, "cores": 2, "load": 0.1}


def test_ragionamento_riconosciuto():
    for m in ("qwen3:4b", "qwen3:8b", "qwen3:4b-thinking", "deepseek-r1:7b", "qwq:32b", "utente/qwen3-custom:q4"):
        assert L.is_thinking(m), m
    for m in ("qwen3:4b-instruct", "qwen3:30b-a3b-instruct-2507-q4_K_M", "qwen2.5:3b", "llama3.2:3b", "gemma3:4b"):
        assert not L.is_thinking(m), m


def _http_with(models: dict[str, float]):
    def http(method, path, body=None, timeout=10):
        if path == "/api/tags":
            return {"models": [{"name": n, "size": g * 2**30} for n, g in models.items()]}
        return {}
    return http


def test_piano_per_pc_diversi():
    http = _http_with({"qwen2.5:1.5b": 0.9, "qwen3:4b": 2.3, "mio/strano:7b": 4.0})
    p = L.plan(["qwen2.5:1.5b"], http, lambda: HW)
    ins = {m["model"]: m for m in p["installed"]}
    assert ins["qwen2.5:1.5b"]["in_team"] and not ins["qwen3:4b"]["in_team"]
    assert ins["qwen3:4b"]["thinking"] and ins["mio/strano:7b"]["catalog"] is False and ins["mio/strano:7b"]["ram_gb"] > 4.0
    names = [c["model"] for c in p["to_install"]]
    assert "qwen3:4b-instruct" in names and "qwen3:4b" not in names and "qwen2.5:7b" not in names, names
    big = [c["model"] for c in L.plan(["qwen2.5:1.5b"], http, lambda: BIG)["to_install"]]
    assert big and big[0] in ("qwen2.5:14b", "qwen3:14b", "gemma3:27b") or "qwen2.5:14b" in big or "llama3.1:8b" in big, big
    assert all(not L.is_thinking(m) for m in big)
    tiny = L.plan([], _http_with({}), lambda: TINY)
    assert all(c["ram_gb"] <= tiny["budget"] for c in tiny["to_install"])


def test_piano_a_ollama_spento_legge_l_archivio():
    d = Path(tempfile.mkdtemp())
    (d / "manifests" / "registry.ollama.ai" / "library" / "qwen2.5" ).mkdir(parents=True)
    (d / "manifests" / "registry.ollama.ai" / "library" / "qwen2.5" / "1.5b").write_text("{}")
    import os
    old = os.environ.get("OLLAMA_MODELS"); os.environ["OLLAMA_MODELS"] = str(d)
    def down(*a, **k): raise OSError("spento")
    try:
        p = L.plan(["qwen2.5:1.5b"], down, lambda: HW)
    finally:
        os.environ.pop("OLLAMA_MODELS") if old is None else os.environ.__setitem__("OLLAMA_MODELS", old)
    assert p["server"] is False and [m["model"] for m in p["installed"]] == ["qwen2.5:1.5b"]


def _bench(chat_msg, gen_text="Una funzione tende a L se..."):
    def http(method, path, body=None, timeout=10):
        if path == "/api/generate":
            return {"response": gen_text, "eval_count": 100, "eval_duration": 2e9, "load_duration": 1e9}
        if path == "/api/ps":
            return {"models": [{"name": "m", "size": 2.5 * 2**30}]}
        if path == "/api/chat":
            return {"message": chat_msg}
        return {}
    return http


def test_prova_vede_ragionamento_strumenti_e_vuoto():
    run = lambda m, h: asyncio.run(L.benchmark(m, h, lambda: HW))
    ok = run("m", _bench({"content": "", "tool_calls": [{"function": {"name": "notify_me"}}]}))
    assert ok["verdict"] == "ok" and ok["tools_ok"] is True, ok
    th = run("m", _bench({"content": "Okay, the user wants a notification", "tool_calls": None}))
    assert "ragiona" in th["verdict"], th
    mute = run("m", _bench({"content": "", "tool_calls": None}, gen_text=""))
    assert "risposta vuota" in mute["verdict"] and "senza risposta" in mute["verdict"], mute
    txt = run("m", _bench({"content": "{\"name\":\"notify_me\"}", "tool_calls": None}))
    assert "non chiama gli strumenti" in txt["verdict"], txt
    nt = run("gemma3:4b", _bench({"content": "ciao", "tool_calls": None}))
    assert nt["verdict"] == "ok", nt   # un modello senza strumenti di catalogo non è bocciato per questo
    q3 = run("qwen3:4b", _bench({"content": "ciao", "tool_calls": [{"function": {"name": "notify_me"}}]}))
    assert "ragiona" in q3["verdict"], q3   # qwen3:4b = thinking: bocciato anche se la prova va


def test_aggiunta_decisa_dal_parere():
    assert L.is_better("qwen3:4b-instruct", ["qwen2.5:1.5b"]) and not L.is_better("qwen2.5:1.5b", ["qwen2.5:1.5b", "llama3.2:3b"])
    assert L.is_better("qwen2.5:3b", [])
    import vabs.mcp_server as M
    src = Path(M.__file__).read_text()
    assert "AGGIUNGI con aggiungi_modello_locale" in src and "NON aggiungere" in src
    core = (Path(M.__file__).parent / "core.py").read_text()
    assert "se `consiglio` della prova dice AGGIUNGI" in core and "mai «:4b»" in core


def test_apply_mette_davanti_il_piu_capace():
    d = Path(tempfile.mkdtemp())
    (d / "providers.json").write_text(json.dumps({"providers": [{"name": "ollama", "base_url": "http://127.0.0.1:11434/v1", "key_env": "OLLAMA_API_KEY",
                                                                "models": ["qwen2.5:1.5b"], "max_input_tokens": 6000, "supports_tools": True}]}))
    try:
        r = L.apply(d, "qwen3:4b-instruct")
    except Exception as e:  # noqa: BLE001
        raise AssertionError(f"apply fallita: {e}")
    from vabs.providers import load_config   # fix290: le scelte dell'utente stanno in providers.local.json
    cfg = load_config(d)
    models = next(p for p in cfg["providers"] if p["name"] == "ollama")["models"]
    assert models == ["qwen3:4b-instruct", "qwen2.5:1.5b"], (models, r)


class _Resp:
    def __init__(self, data: bytes, start: int = 0):
        self.data = data[start:]; self.i = 0
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self, n=-1):
        if n < 0 or n is None:
            n = len(self.data)
        c = self.data[self.i:self.i + n]; self.i += n; return c


def _opener(model_bytes: bytes, bad: bool = False):
    cfg = b'{"x":1}'
    def d(b): return "sha256:" + hashlib.sha256(b).hexdigest()
    man = json.dumps({"schemaVersion": 2, "config": {"digest": d(cfg), "size": len(cfg)},
                      "layers": [{"digest": d(model_bytes), "size": len(model_bytes)}]}).encode()
    def op(req, timeout=0):
        url = req.full_url
        if "/manifests/" in url:
            return _Resp(man)
        if d(cfg).split(":")[1] in url:
            return _Resp(cfg)
        rng = req.headers.get("Range", "bytes=0-")
        start = int(rng.split("=")[1].split("-")[0])
        return _Resp((b"X" * len(model_bytes)) if bad else model_bytes, start)
    return op


def test_download_diretto_con_sha256():
    blob = b"modello" * 1000
    d = Path(tempfile.mkdtemp())
    assert L.pull_direct("qwen3:4b-instruct", d, _opener(blob)) == ""
    assert (d / "manifests" / "registry.ollama.ai" / "library" / "qwen3" / "4b-instruct").is_file()
    assert (d / "blobs" / ("sha256-" + hashlib.sha256(blob).hexdigest())).read_bytes() == blob
    d2 = Path(tempfile.mkdtemp())
    err = L.pull_direct("qwen3:4b-instruct", d2, _opener(blob, bad=True))
    assert "non corrisponde" in err and not (d2 / "manifests").exists(), err   # file sbagliato: niente manifest, niente blob
    assert "non valido" in L.pull_direct("../x:1", d2, _opener(blob))
    part = Path(tempfile.mkdtemp())
    (part / "blobs").mkdir()
    (part / "blobs" / ("sha256-" + hashlib.sha256(blob).hexdigest() + ".direct")).write_bytes(blob[:500])
    assert L.pull_direct("qwen3:4b-instruct", part, _opener(blob)) == "", "riprende dal parziale"


def test_pull_usa_il_ripiego_quando_ollama_da_eof():
    calls = {"direct": 0}
    old = L.pull_direct
    L.pull_direct = lambda m, *a, **k: calls.__setitem__("direct", calls["direct"] + 1) or ""
    def http(method, path, body=None, timeout=10):
        if path == "/api/pull":
            return {"error": "EOF"}
        return {"models": []}
    try:
        r = L.pull("qwen3:4b-instruct", http, lambda: HW)
        assert calls["direct"] == 1 and not r.startswith("ERRORE"), r
        L.pull_direct = lambda m, *a, **k: "rete assente"
        r2 = L.pull("qwen3:4b-instruct", http, lambda: HW)
        assert r2.startswith("ERRORE") and "EOF" in r2 and "rete assente" in r2, r2
    finally:
        L.pull_direct = old


if __name__ == "__main__":
    fails = tot = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            tot += 1
            try:
                fn(); print("OK", name)
            except Exception as e:  # noqa: BLE001
                import traceback
                fails += 1; print("KO", name, repr(e)); traceback.print_exc(limit=4)
    print(f"test_fix179: {tot - fails}/{tot}")
    sys.exit(1 if fails else 0)
