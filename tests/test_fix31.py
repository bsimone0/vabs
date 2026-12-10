"""
test_fix31 — F4 chiavetta con Claude Code: token Claude e conferme /free dentro il vault (vabs/vault.py), FreeGuard che le
legge da VABS_FREE_ATTESTATIONS, build_usb.fetch_claude (SHA-256 del manifest ufficiale) e start.prepare_claude
(copia eseguibile + CLAUDE_CONFIG_DIR temporanea). Niente rete: manifest e download finti.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "portable"))

import build_usb  # noqa: E402
import start  # noqa: E402

from vabs import vault  # noqa: E402
from vabs.freeguard import FreeGuard  # noqa: E402


def _envsave(*keys):
    return {k: os.environ.get(k) for k in keys}


def _envrestore(old):
    for k, v in old.items():
        os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def test_vault_extra_token_e_conferme():
    old = _envsave(vault.TOKEN_ENV, vault.ATTEST_ENV, "GEMINI_API_KEY")
    try:
        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / ".env"
            env.write_text("GEMINI_API_KEY=abc\nCLAUDE_CODE_OAUTH_TOKEN=vecchio\n", encoding="utf-8")
            att = json.dumps({"groq": {"ts": 1.0, "iso": "2026-12-01"}}, separators=(",", ":"))
            n = vault.create(env, Path(d) / "v", "password1", {vault.TOKEN_ENV: "sk-ant-oat01-XYZ", vault.ATTEST_ENV: att})
            assert n == 3, n
            names = vault.load_into_environ(Path(d) / "v", "password1")
            assert names == sorted(["GEMINI_API_KEY", vault.TOKEN_ENV, vault.ATTEST_ENV]), names
            assert os.environ[vault.TOKEN_ENV] == "sk-ant-oat01-XYZ"          # il nuovo sostituisce quello del .env
            assert json.loads(os.environ[vault.ATTEST_ENV])["groq"]["iso"] == "2026-12-01"
    finally:
        _envrestore(old)


def test_freeguard_conferme_dalla_chiavetta():
    old = _envsave(vault.ATTEST_ENV)
    try:
        with tempfile.TemporaryDirectory() as d:
            fg = FreeGuard(home=ROOT, data=Path(d), clock=lambda: 86400.0 * 3)
            assert fg.attestation_age("groq") is None
            os.environ[vault.ATTEST_ENV] = json.dumps({"groq": {"ts": 86400.0, "iso": "x"}, "rotto": 5})
            assert fg.attestation_age("groq") == 2.0
            assert fg.attestation_age("rotto") is None
            fg.attest("groq")                                     # conferma data sulla chiavetta: prevale
            assert fg.attestation_age("groq") == 0.0
            os.environ[vault.ATTEST_ENV] = "{non json"
            assert fg.attestation_age("groq") == 0.0
    finally:
        _envrestore(old)


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


LW = {"linux-x64": "claude", "win32-x64": "claude.exe"}   # manifest finto: solo Linux e Windows (macOS in test_fix43)


def test_fetch_claude_verifica_sha256():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        local = d / "versions" / "9.9.9"
        local.parent.mkdir()
        local.write_bytes(b"ELF linux")
        win = b"MZ windows"
        sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
        manifest = {"platforms": {"linux-x64": {"checksum": sha(b"ELF linux")}, "win32-x64": {"checksum": sha(win), "size": 10}}}
        calls = []

        def fetch(url, timeout=0):
            calls.append(url)
            if url.endswith("manifest.json"):
                return _Resp(json.dumps(manifest).encode())
            return _Resp(win if url.endswith("claude.exe") else b"altro")

        old = build_usb.local_claude
        build_usb.local_claude = lambda: ("9.9.9", local)
        try:
            dest = d / "usb" / "claude"
            assert build_usb.fetch_claude(dest, fetch, targets=LW) == []
            assert (dest / "linux-x64" / "claude").read_bytes() == b"ELF linux"       # copiato da questo PC, non scaricato
            assert (dest / "win32-x64" / "claude.exe").read_bytes() == win
            assert (dest / "VERSION").read_text().strip() == "9.9.9"
            assert sum(u.endswith("/9.9.9/win32-x64/claude.exe") for u in calls) == 1
            calls.clear()
            assert build_usb.fetch_claude(dest, fetch, targets=LW) == [] and len(calls) == 1      # già presente: solo il manifest
            manifest["platforms"]["win32-x64"]["checksum"] = sha(b"diverso")
            errs = build_usb.fetch_claude(dest, fetch, targets=LW)
            assert errs and "SHA-256" in errs[0], errs
            assert not (dest / "win32-x64" / "claude.exe.part").exists()
        finally:
            build_usb.local_claude = old


def test_prepare_claude_isolato():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        usb, base = d / "usb", d / "tmp"
        assert start.prepare_claude(usb, base) == {}                 # chiavetta senza claude: niente cervello
        old = start.claude_plat
        start.claude_plat = lambda: ("linux-x64", "claude")
        try:
            src = usb / "claude" / "linux-x64" / "claude"
            src.parent.mkdir(parents=True)
            src.write_bytes(b"#!/bin/sh\necho 1.0\n")
            env = start.prepare_claude(usb, base)
            exe = Path(env["VABS_CLAUDE_BIN"])
            assert exe.parent == base / "claude-bin" and exe.read_bytes() == src.read_bytes()
            assert os.access(exe, os.X_OK)
            assert Path(env["CLAUDE_CONFIG_DIR"]).is_dir() and str(base) in env["CLAUDE_CONFIG_DIR"]
            assert env["DISABLE_AUTOUPDATER"] == "1"
            ce = start.child_env(d / "data", env)
            assert ce["VABS_CLAUDE_BIN"] == str(exe) and ce["VABS_PORTABLE"] == "1"
        finally:
            start.claude_plat = old


def test_token_passa_a_claude_ma_non_agli_strumenti():
    from vabs.escalate import child_env
    old = _envsave(vault.TOKEN_ENV, "GROQ_API_KEY")
    try:
        os.environ[vault.TOKEN_ENV], os.environ["GROQ_API_KEY"] = "sk-ant-oat01-T", "gsk"
        e = child_env()
        assert e[vault.TOKEN_ENV] == "sk-ant-oat01-T" and "GROQ_API_KEY" not in e
    finally:
        _envrestore(old)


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
