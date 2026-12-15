# Platforms: requirements and limits

**Language:** English · [Italiano](../it/PIATTAFORME.md)

| | Linux x86_64 | Linux aarch64 | Windows 10/11 x64 |
|---|---|---|---|
| Install / update / uninstall | `setup.sh` · `update.sh` · `uninstall.sh` | same | `install.ps1` · `install.ps1 -Update` · `uninstall.ps1` |
| Launcher | `./vabs.sh` | `./vabs.sh` | `.\vabs.cmd` |
| Tested on a real machine | **yes** (Debian 13, Python 3.13) | no | **no** (adapters tested on Linux by simulation, PowerShell syntax checked with `pwsh`) |
| Command sandbox | yes (bubblewrap + passt + seccomp) | yes, but seccomp is written for x86_64 | **no full sandbox**: every shell command asks Yes/No, also in auto mode; Claude's Bash is off. Commands now run at **low integrity** (they cannot write outside the project folder) if a real self-test at startup passes |
| Shell for commands | bash | bash | Git Bash (Git for Windows); never the WSL `bash.exe` |
| Keys at rest | `.env` with permissions 600, or vault with password | same | `.env` restricted to your user (`icacls`), vault with password, or vault with **DPAPI** (`--vault-create FILE --dpapi`) |
| Data folder | `~/.local/share/vabs` (XDG) | same | `%LOCALAPPDATA%\vabs` |
| Python packages from the lock | yes | yes | yes |
| Voice (faster-whisper, Vosk, Piper), Python 3.11+ | yes | `./setup_voice.sh` (ffmpeg from Homebrew) | `install.ps1 -Voice` (ffmpeg from winget) |
| Scheduled jobs (`--job-add`) | systemd timers | launchd agents | Task Scheduler (per user, no admin); `boot` jobs in the Startup folder |
| Web app service (`--web-setup`), public link (`--web-public`) | on demand: a dormant port, 0% CPU | launchd agent at login, low priority | Startup folder, at login |
| Voice wake-up (`--wake`), autostart, desktop launcher | yes | yes (launchd, Terminal) | yes (Startup folder, cmd window) |
| Desktop notifications, power off from the phone | yes | yes (Notification Center, System Events) | yes (balloon, `shutdown /s`) |
| Start at login | only if you ask (`--autostart on`) | same | only if you ask (`--autostart on` or `install.ps1 -Autostart`) |
| Linux-only, not needed elsewhere | — | `--migrate`, `--ollama-permission` explain why | same |

macOS and Windows are **not yet tested** on real machines: these parts are covered by simulated tests only.

Windows step by step: [WINDOWS.md](WINDOWS.md).

**macOS (not yet tested on a real Mac), step by step: [MACOS.md](MACOS.md).** `./setup.sh` installs with Homebrew (Apple Silicon; on Intel
Macs some locked packages have no wheels). Command sandbox with the built-in `sandbox-exec` (private home, writes only
in the project, no network unless confirmed), switched on **only if a real self-test at startup passes**, otherwise
every command asks Yes/No. No RAM/process limits. Services, jobs, wake word and autostart use launchd. Android is not supported.

**Python:** 3.10, 3.11, 3.12, 3.13 for the base program; **3.11 or later** recommended. **Voice on the PC**
(faster-whisper, Vosk) requires **Python 3.11+**. Python 3.14 and later are not in the lock yet: the installers stop
with an explanation (no fallback without hashes). On Windows use Python from python.org, not the Microsoft Store one.

**Language:** the interface is in English or Italian on every platform (English by default, `/language` or `/lingua`,
`VABS_LANG`). The documentation is in English and Italian.

## Why Windows has no sandbox, and what V.A.B.S does about it

The isolation of shell commands is built on Linux namespaces (bubblewrap), which Windows does not have. V.A.B.S does
not pretend: on Windows it **fails closed**.

- Every command of the shell tool asks Yes/No, even in `auto` mode, with the warning that it runs without isolation.
- Claude's own Bash tool is refused; Claude keeps working with Read/Edit/Write and the free team (MCP `delega`).
- The permission bridge between Claude (MCP server) and V.A.B.S uses TCP on 127.0.0.1 only, with a random secret for
  each session (on Linux: a Unix socket in a 0700 folder).
- Services, scheduled jobs, wake word, autostart and the desktop launcher use the Task Scheduler and the Startup
  folder instead of systemd. Only `--migrate` and `--ollama-permission` are Linux-only (they are not needed elsewhere).

## How it was verified

- Linux x86_64: full automatic test suite (2026-12-14); real installation from the lock with hashes on Python 3.10,
  3.12 and 3.13 (2026-12-10).
- Windows: **no real Windows computer was used**. The Windows adapters (`vabs/oscompat.py`, `vabs/dpapi.py`) are
  tested on Linux with the Windows branch forced and DPAPI replaced by a fake; `install.ps1`/`uninstall.ps1` are
  checked with the PowerShell parser (`pwsh`), not run on Windows. Treat Windows support as **experimental** until
  someone reports a real installation.
- `lockcheck.py`: resolution with pip, hashes included, of `requirements.lock` for Linux x86_64, Linux aarch64 and
  Windows x64 × Python 3.10–3.13.

## Differences by platform

- **Python 3.10**: older numpy (2.2.6), onnxruntime (1.23.2), jiter and platformdirs. **No voice on the PC**: the voice
  lock for 3.10 would need `filelock` 4.1.0, with known advisories fixed only for Python 3.11+.
- **Windows**: `colorama` in addition; file permissions are Windows ACLs (600/700 have no effect there: the installer
  restricts `.env` with `icacls`); process trees are stopped with `taskkill /T`.
- **Case-insensitive filesystems** (Windows, FAT/exFAT/NTFS disks): `.agentignore` lines apply without distinguishing
  upper and lower case.
