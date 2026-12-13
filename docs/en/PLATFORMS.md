# Platforms: requirements and limits

**Language:** English · [Italiano](../it/PIATTAFORME.md)

| | Linux x86_64 | Linux aarch64 | Windows x64 | macOS Apple Silicon | macOS Intel |
|---|---|---|---|---|---|
| Installation | `setup.sh` (Debian/Ubuntu) | `setup.sh` | USB stick only | USB stick only | USB stick only |
| Tested on a real machine | **yes** (Debian 13, Python 3.13) | no | no | no | no |
| Command sandbox | yes (bubblewrap + passt) | yes, but seccomp written for x86_64 | no: Yes/No for every code | no: Yes/No | no: Yes/No |
| Python packages from the lock | yes | yes | yes | yes | yes (older versions, see below) |
| Claude Code on the USB stick | yes | no | yes | yes | yes |
| Voice (faster-whisper), Python 3.11+ | yes | yes | yes | yes | yes |
| Voice wake-up (Vosk), Python 3.11+ | yes | yes | yes | **no** (no package) | **no** |
| systemd services, web app | yes | yes | no | no | no |

In this table "yes" outside the first column means that the packages resolve and the code supports it, not that it
was tested on that platform (see the "Tested on a real machine" row).

**Python:** 3.10, 3.11, 3.12, 3.13 for the base program. **3.11 or later** is recommended. **Voice on the PC**
(faster-whisper, Vosk) requires **Python 3.11+**: with 3.10 it is not available and the reason is explained (see
below). Python 3.14 and later are not in the lock yet: `setup.sh` and the USB stick stop with an explanation (no
fallback without hashes).

**Language:** the program's interface is in English or Italian on every platform (English by default, `/language` or `/lingua`, `VABS_LANG`); voice on the PC follows the same language. The documentation is in English and Italian.

## How it was verified (2026-12-10)

- `portable/build_usb.py --verifica-lock`: resolution with pip, hashes included, of `requirements.lock` for the 5
  platforms × 4 Python versions (20/20); `requirements-voice.lock` only for Python 3.11–3.13 (since 2026-12-11).
- Real clean installation from the lock with hashes on Linux x86_64 with Python 3.10, 3.12 and 3.13 (clean
  `pip check`, import of the main modules); voice lock installed and imported on Python 3.13.
- `pip-audit` on every platform/Python combination.
- Windows, macOS and Linux aarch64: package resolution only, **no test on a real computer**.

## Differences by platform

- **Python 3.10**: older versions of numpy (2.2.6), onnxruntime (1.23.2), jiter and platformdirs in the base program.
  **No voice on the PC**: the voice lock for 3.10 would require `filelock` 4.1.0, with known security advisories fixed
  only in versions that require Python 3.11; for this reason `requirements-voice.lock` only applies from 3.11, and
  `setup_voice.sh`, `/voice` and `--wake on` on 3.10 stop explaining the reason, without installing anything.
- **Windows**: `colorama` in addition; no sandbox; file paths and permissions managed by Windows (permissions 600/700
  do not have the same effect).
- **Intel macOS**: from `cryptography` 49 and `onnxruntime` 1.24 the projects publish only Apple Silicon packages, so
  the lock uses `cryptography` 48.0.1 and `onnxruntime` 1.23.2 (constraints in `requirements-constraints.txt`).
  `cryptography` 48.0.1 has known advisories on X.509 certificate and PKCS#7 verification: V.A.B.S only uses AES-GCM
  and EC.
- **macOS in general**: `avvia.command` looks for a Python 3.10+ (python.org or Homebrew) and skips the system one;
  the USB stick removes Gatekeeper's "quarantine" from the `claude` program.
- **Case-insensitive filesystems** (macOS, Windows, FAT/exFAT USB sticks): the lines of `.agentignore` apply without
  distinguishing upper and lower case.
- **Android (Termux)**: not supported.
