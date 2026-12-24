"""
test_fix40 — G4 modalità offline (netcheck.py + router + agente + diagnostica): senza internet solo i modelli locali
(Ollama) con avviso al cambio di stato; nessun modello locale = errore chiaro; Claude non viene chiamato offline;
la diagnostica lo segnala senza bloccare l'avvio. Rete simulata con VABS_OFFLINE: niente rete vera.
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import ST, env, run  # noqa: E402

from vabs import core, diagnostics, netcheck  # noqa: E402
from vabs.llm_router import OFFLINE_NONE, OFFLINE_OFF, OFFLINE_ON, AllProvidersFailed  # noqa: E402

OLLAMA = {"name": "ollama", "base_url": "http://127.0.0.1:11434/v1", "key_env": "OLLAMA_API_KEY",
          "models": ["qwen-local"], "max_input_tokens": 6000, "supports_tools": True}


class offline:
    def __init__(self, on: bool = True):
        self.on = on

    def __enter__(self):
        os.environ["VABS_OFFLINE"] = "1" if self.on else "0"

    def __exit__(self, *a):
        os.environ["VABS_OFFLINE"] = "0"


def with_local(e):
    e.free.attest("groq")
    (e.home / "providers.json").write_text(json.dumps({"providers": [OLLAMA]}))
    e.router.reload()
    assert any(s.local for s in e.router.slots) and any(not s.local for s in e.router.slots)


async def collect(router):
    return [ev async for ev in router.stream([{"role": "user", "content": "ciao"}])]


def test_netcheck_forced_and_cache():
    with offline(True):
        assert not netcheck.online() and not netcheck.last_known()
    with offline(False):
        assert netcheck.online()
    os.environ["VABS_OFFLINE"] = ""
    try:
        calls = []
        real = netcheck.socket.create_connection

        def fake(addr, timeout):
            calls.append(addr)
            raise OSError("no")
        netcheck.socket.create_connection = fake
        netcheck._cache.update(at=0.0, ok=True)
        assert not netcheck.online() and len(calls) == len(netcheck.PROBES)
        assert not netcheck.online() and len(calls) == len(netcheck.PROBES)      # in cache: niente nuove prove
    finally:
        netcheck.socket.create_connection = real
        netcheck._cache.update(at=0.0, ok=True)
        os.environ["VABS_OFFLINE"] = "0"


def test_router_offline_uses_only_local():
    with env() as e:
        with_local(e)
        ST.calls.clear()
        with offline():
            evs = run(collect(e.router))
        assert ST.calls == ["qwen-local"], ST.calls
        assert [ev for ev in evs if ev["type"] == "notice"][0]["message"] == OFFLINE_ON
        ST.calls.clear()
        evs = run(collect(e.router))                                         # rete tornata
        assert ST.calls and ST.calls[0] != "qwen-local"
        assert any(ev.get("message") == OFFLINE_OFF for ev in evs)
        evs = run(collect(e.router))
        assert not any(ev["type"] == "notice" for ev in evs)                  # avviso solo al cambio di stato


def test_router_offline_without_local_and_failing_local():
    with env() as e:
        e.free.attest("groq")
        e.router.reload()
        with offline():
            try:
                run(collect(e.router))
                raise AssertionError("doveva fallire")
            except AllProvidersFailed as x:
                assert str(x) == OFFLINE_NONE
        with_local(e)
        ST.script["qwen-local"] = ST.openai.APIConnectionError("connection refused") if hasattr(ST.openai, "APIConnectionError") \
            else ST.openai.APIStatusError("down", status=503)
        with offline():
            try:
                run(collect(e.router))
                raise AssertionError("doveva fallire")
            except AllProvidersFailed as x:
                assert "--ollama-permesso" in str(x)
        ST.script.pop("qwen-local", None)


def test_agent_skips_claude_offline():
    with env() as e:
        with_local(e)
        fc = FakeCore(core.Outcome(True, "risposta di Claude"))
        ag, fr, tb = _agent(e, fc, [{"text": "risposta locale"}])
        ag.auto = False
        with offline():
            run(ag.run_turn("spiegami il progetto"))
        assert fc.prompts == [] and ag.last_reply == "risposta locale"
        assert any("Claude non è raggiungibile" in n for n in ag.ui.notices)
        fr.scripts = [{"text": "x"}]
        run(ag.run_turn("ciao"))                                              # in linea: torna Claude
        assert len(fc.prompts) == 1 and fc.prompts[0].endswith("ciao") and "Nel frattempo" in fc.prompts[0]   # Claude sa cosa è successo offline


def test_diagnostics_network_never_blocks():
    from unittest import mock
    with env() as e, mock.patch.object(diagnostics, "_ollama_here", lambda slots: True):   # fix258: anche dove Ollama non c'è
        with offline():
            c = diagnostics.check_network(e.router)[0]
            assert c.level == diagnostics.WARN and "nessun modello locale" in c.msg
            with_local(e)
            c = diagnostics.check_network(e.router)[0]
            assert c.level == diagnostics.WARN and "1 modello" in c.msg
        c = diagnostics.check_network(e.router)[0]
        assert c.level == diagnostics.OK and "in linea" in c.msg


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f) and f.__module__ == __name__]
    fails = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
        except Exception:  # noqa: BLE001
            fails += 1
            print(f"  FAIL  {name}\n" + "".join("      " + l for l in traceback.format_exc().splitlines(True)))
    print(f"\n{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
