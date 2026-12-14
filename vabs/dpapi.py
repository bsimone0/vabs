"""
dpapi.py — protezione delle chiavi su Windows con DPAPI (CryptProtectData / CryptUnprotectData di crypt32.dll).

Solo libreria standard (ctypes): nessuna dipendenza in più. Il dato cifrato si apre solo con lo stesso utente Windows
sullo stesso computer (chiave gestita da Windows, legata alla password dell'account). Un'entropia fissa di V.A.B.S
evita che un altro programma dello stesso utente lo apra «per caso» con una chiamata generica: NON protegge da un
programma malevolo che gira come te (nessuna protezione locale lo fa). Su Linux non esiste: si usa il vault con password.
"""
from __future__ import annotations

import ctypes
import os
from typing import Any

ENTROPY = b"V.A.B.S vault v1"
CRYPTPROTECT_UI_FORBIDDEN = 0x1

__all__ = ["available", "protect", "unprotect", "DpapiError"]


class DpapiError(RuntimeError):
    pass


def available() -> bool:
    return os.name == "nt"


def _blob_type() -> Any:
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):   # noqa: N801 — nome dell'API Windows
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    return DATA_BLOB


def _call(fn_name: str, data: bytes, crypt32: Any = None, kernel32: Any = None) -> bytes:
    if crypt32 is None:
        if not available():
            raise DpapiError("DPAPI esiste solo su Windows: qui usa il vault con password")
        crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32   # type: ignore[attr-defined]
    blob = _blob_type()
    buf_in = ctypes.create_string_buffer(data, len(data))
    ent = ctypes.create_string_buffer(ENTROPY, len(ENTROPY))
    b_in = blob(len(data), ctypes.cast(buf_in, ctypes.POINTER(ctypes.c_char)))
    b_ent = blob(len(ENTROPY), ctypes.cast(ent, ctypes.POINTER(ctypes.c_char)))
    b_out = blob()
    fn = getattr(crypt32, fn_name)
    if fn_name == "CryptProtectData":
        ok = fn(ctypes.byref(b_in), "V.A.B.S", ctypes.byref(b_ent), None, None, CRYPTPROTECT_UI_FORBIDDEN,
                ctypes.byref(b_out))
    else:
        ok = fn(ctypes.byref(b_in), None, ctypes.byref(b_ent), None, None, CRYPTPROTECT_UI_FORBIDDEN,
                ctypes.byref(b_out))
    if not ok:
        raise DpapiError(f"{fn_name} non riuscita (altro utente o altro computer?)")
    try:
        return ctypes.string_at(b_out.pbData, b_out.cbData)
    finally:
        kernel32.LocalFree(b_out.pbData)


def protect(data: bytes, **kw: Any) -> bytes:
    return _call("CryptProtectData", data, **kw)


def unprotect(blob: bytes, **kw: Any) -> bytes:
    return _call("CryptUnprotectData", blob, **kw)
