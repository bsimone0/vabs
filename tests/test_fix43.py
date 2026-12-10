"""
test_fix43 — G7 macOS sulla chiavetta: build_usb (claude darwin-arm64/x64 con SHA-256, pacchetti macosx, avvia/remoto.command,
--no-mac), start.py (riconosce Mac Apple Silicon/Intel, toglie la quarantena), avvia.command (salta il Python di sistema
3.9 e lo stub /usr/bin/python3, sceglie un 3.10+, messaggio chiaro se manca). Niente rete, niente Mac vero.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "portable"))

import build_usb  # noqa: E402
import start  # noqa: E402


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_build_usb_has_mac():
    assert set(build_usb.MAC_CLAUDE) <= set(build_usb.CLAUDE_PLATS) and set(build_usb.MAC_WHEELS) <= set(build_usb.PLATFORMS)
    assert "macosx_14_0_arm64" in build_usb.PLATFORMS["macos-arm64"]   # fix69: anche i pacchetti fino a macOS 14
    for f in ("avvia.command", "remoto.command"):
        assert f in build_usb.LAUNCHERS and (build_usb.HERE / f).is_file()
    leg = (build_usb.HERE / "LEGGIMI.txt").read_text()
    assert "MACOS" in leg and "avvia.command" in leg and "python.org" in leg


def test_fetch_claude_mac_sha256():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        local = d / "versions" / "9.9.9"
        local.parent.mkdir()
        local.write_bytes(b"ELF linux")
        bins = {"win32-x64": b"MZ", "darwin-arm64": b"MACHO arm", "darwin-x64": b"MACHO x64"}
        sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
        man = {"platforms": {"linux-x64": {"checksum": sha(b"ELF linux")}, **{k: {"checksum": sha(v)} for k, v in bins.items()}}}
        calls = []

        def fetch(url, timeout=0):
            calls.append(url)
            if url.endswith("manifest.json"):
                return _Resp(json.dumps(man).encode())
            plat = url.split("/")[-2]
            return _Resp(bins.get(plat, b"?"))
        old = build_usb.local_claude
        build_usb.local_claude = lambda: ("9.9.9", local)
        try:
            dest = d / "claude"
            assert build_usb.fetch_claude(dest, fetch) == []
            assert (dest / "darwin-arm64" / "claude").read_bytes() == b"MACHO arm"
            assert (dest / "darwin-x64" / "claude").read_bytes() == b"MACHO x64"
            assert any(u.endswith("/9.9.9/darwin-arm64/claude") for u in calls)
            nomac = {k: v for k, v in build_usb.CLAUDE_PLATS.items() if k not in build_usb.MAC_CLAUDE}
            calls.clear()
            d2 = d / "claude2"
            assert build_usb.fetch_claude(d2, fetch, targets=nomac) == [] and not (d2 / "darwin-arm64").exists()
            assert not any("darwin" in u for u in calls)
        finally:
            build_usb.local_claude = old


def test_main_no_mac_flag():
    seen = {}
    olds = (build_usb.export_app, build_usb.fetch_claude, build_usb.download_wheels)
    build_usb.export_app = lambda dest: "abc"
    build_usb.fetch_claude = lambda dest, targets=None: seen.setdefault("claude", targets) and []
    build_usb.download_wheels = lambda w, r, plats=None, lock=None: (seen.setdefault("lock", lock),
                                                                      seen.setdefault("wheels", plats))[1] and []
    try:
        with tempfile.TemporaryDirectory() as d:
            assert build_usb.main([d, "--no-mac"]) == 0
            assert "darwin-arm64" not in seen["claude"] and "macos-arm64" not in seen["wheels"]
            assert seen["lock"].name == "requirements.lock"   # fix107: la chiavetta scarica dal lock con hash
            assert os.access(Path(d) / "vabs-usb" / "avvia.command", os.X_OK)
            seen.clear()
            assert build_usb.main([d]) == 0
            assert "darwin-x64" in seen["claude"] and "macos-x86_64" in seen["wheels"]
    finally:
        build_usb.export_app, build_usb.fetch_claude, build_usb.download_wheels = olds


def test_start_recognizes_mac_and_unquarantines():
    olds = (start.sys.platform, start.platform.machine, start.subprocess.run)
    ran = []
    try:
        start.sys.platform = "darwin"
        for mach, want in (("arm64", ("darwin-arm64", "claude")), ("x86_64", ("darwin-x64", "claude")), ("ppc", None)):
            start.platform.machine = lambda m=mach: m
            assert start.claude_plat() == want, mach
        start.platform.machine = lambda: "arm64"
        start.subprocess.run = lambda cmd, **k: ran.append(cmd)
        with tempfile.TemporaryDirectory() as d:
            usb, base = Path(d) / "usb", Path(d) / "tmp"
            src = usb / "claude" / "darwin-arm64" / "claude"
            src.parent.mkdir(parents=True)
            src.write_bytes(b"MACHO")
            env = start.prepare_claude(usb, base)
            assert Path(env["VABS_CLAUDE_BIN"]).read_bytes() == b"MACHO" and str(base) in env["CLAUDE_CONFIG_DIR"]
            assert ran and ran[0][:3] == ["xattr", "-d", "com.apple.quarantine"]
    finally:
        start.sys.platform, start.platform.machine, start.subprocess.run = olds


def _fake_py(path: Path, minor: int) -> None:
    path.write_text(f"#!/bin/sh\nif [ \"$1\" = \"-c\" ]; then exec {sys.executable} -c \"import sys; sys.version_info=(3,{minor}); exec(sys.argv[1])\" \"$2\"; fi\n"
                    f"echo \"PY3{minor} $*\"\n")
    path.chmod(0o755)


def test_avvia_command_picks_python():
    src = build_usb.HERE / "avvia.command"
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        bin_ = d / "bin"
        bin_.mkdir()
        usb = d / "usb"
        usb.mkdir()
        for f in ("avvia.command", "remoto.command"):
            (usb / f).write_bytes((build_usb.HERE / f).read_bytes())
        _fake_py(bin_ / "python3", 9)                                 # troppo vecchio
        _fake_py(bin_ / "python3.12", 12)
        import shutil
        (bin_ / "dirname").symlink_to(shutil.which("dirname"))      # PATH isolato: solo i Python finti (niente quello vero)
        env = {"PATH": str(bin_), "HOME": str(d)}
        out = subprocess.run(["/bin/sh", str(usb / "avvia.command"), "--keep"], capture_output=True, text=True, env=env, timeout=30)
        assert out.stdout.strip() == f"PY312 {usb}/start.py --keep", out
        out = subprocess.run(["/bin/sh", str(usb / "remoto.command")], capture_output=True, text=True, env=env, timeout=30)
        assert out.stdout.strip().startswith("PY312") and out.stdout.strip().endswith("remoto.py"), out   # 3.8+ basta, prende il primo
        (bin_ / "python3.12").unlink()
        out = subprocess.run(["/bin/sh", str(usb / "avvia.command")], capture_output=True, text=True, env=env, timeout=30)
        assert out.returncode == 2 and "python.org" in out.stdout, out
        assert src.read_text().count("/usr/bin/python3") >= 1      # lo stub di sistema viene saltato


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
