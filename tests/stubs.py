"""Stub minimi di openai/httpx per testare il router senza rete né dipendenze installate."""
from __future__ import annotations

import sys
import types


def install() -> types.SimpleNamespace:
    state = types.SimpleNamespace(calls=[], script={})   # script: model -> eccezione o testo

    class _Err(Exception):
        status_code = 0

        def __init__(self, msg="err", status=None):
            super().__init__(msg)
            if status:
                self.status_code = status
            self.response = None

    names = ["APIConnectionError", "APIStatusError", "APITimeoutError", "AuthenticationError", "BadRequestError",
             "NotFoundError", "PermissionDeniedError", "RateLimitError"]
    openai = types.ModuleType("openai")
    for n in names:
        setattr(openai, n, type(n, (_Err,), {}))
    openai.APIStatusError = type("APIStatusError", (_Err,), {})

    class _Delta:
        def __init__(self, c):
            self.content, self.tool_calls = c, None

    class _Chunk:
        def __init__(self, c):
            self.usage = None
            self.choices = [types.SimpleNamespace(delta=_Delta(c))]

    class _Completions:
        async def create(self, **kw):
            state.calls.append(kw["model"])
            out = state.script.get(kw["model"], "ciao")
            if isinstance(out, Exception):
                raise out

            async def gen():
                yield _Chunk(out)
            return gen()

    class AsyncOpenAI:
        def __init__(self, **kw):
            self.kw = kw
            self.chat = types.SimpleNamespace(completions=_Completions())
            self.models = types.SimpleNamespace(list=self._list)

        def with_options(self, **kw):   # come l'SDK vero: stesso client con altre opzioni (fix56e)
            return self

        async def _list(self):
            return types.SimpleNamespace(data=[types.SimpleNamespace(id=i) for i in getattr(state, "catalog", [])])

    openai.AsyncOpenAI = AsyncOpenAI
    httpx = types.ModuleType("httpx")
    httpx.Timeout = lambda *a, **k: None
    sys.modules["openai"], sys.modules["httpx"] = openai, httpx
    state.openai = openai
    return state


def trusted_device(data, token: str, did: str = "a1a1a1a1a1a1a1a1") -> str:
    """G9 (fix44): cookie di un dispositivo già fidato, per i test web scritti prima dei dispositivi."""
    from vabs import devices
    devices.touch(data, did)
    devices.set_trust(data, did, True)
    return f"{devices.COOKIE}={devices.cookie_value(data, did)}"
