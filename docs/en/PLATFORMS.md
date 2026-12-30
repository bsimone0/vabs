# Platforms: requirements and limits

**Language:** English · [Italiano](../it/PIATTAFORME.md) · [中文](../zh/PLATFORMS.md) · [हिन्दी](../hi/PLATFORMS.md) · [Español](../es/PLATFORMS.md) · [العربية](../ar/PLATFORMS.md)

| | Linux x86_64 | Linux ARM (aarch64) | macOS | Windows 10/11 x64 | Android | iPhone |
|---|---|---|---|---|---|---|
| Install | `setup.sh` · `update.sh` · `uninstall.sh` | same | `setup.sh` with Homebrew (Apple Silicon; on Intel some locked packages have no wheels) | `install.ps1` · `-Update` · `uninstall.ps1` (ARM64 Windows is refused by `install.ps1`) | web app in Chrome (PWA), or the native app that **you build** on a PC with `./android/build.sh` (JDK + SDK, no Play Store) | web app only (PWA): Safari → Share → Add to Home Screen. **No native app** |
| Tested on a real device | **yes** (Debian 13, Python 3.13) | only the automatic tests, on GitHub's machines | only the automatic tests, on GitHub's Macs | partly (one PC, Windows 11 Home) | native app tested on the author's Samsung phone; PWA tested too | not yet tested |
| Agent and command sandbox | bubblewrap + passt + seccomp | bubblewrap, but seccomp is written for x86_64 (declared limit); not yet tested | `sandbox-exec`, switched on only if a real startup self-test passes, otherwise Yes/No for every command; not yet tested | no full sandbox: low-integrity commands if a self-test passes, and Yes/No for every command, also in auto mode; tested on a real PC | runs on the PC (the phone is only the window), under the PC's sandbox | same as Android |
| Voice input | `./setup_voice.sh` (faster-whisper, Vosk, Piper; Python 3.11+) | not yet tested | `./setup_voice.sh` (ffmpeg from Homebrew); not yet tested | `install.ps1 -Voice` (ffmpeg from winget); microphone not yet tested, speech output tested | system speech recognizer inside the app (it may use a remote service of the system); start of listening tested on a real phone | browser speech recognition inside the PWA: **not verified** |
| Wake phrase (`--wake`) | yes (Vosk) | not yet tested | Vosk 0.3.44 installs with `./setup_voice.sh`; launchd service; not yet tested (microphone and phrase never tried on a real Mac) | Startup folder; not yet tested | no own wake phrase: system assistant gesture/button, or "Ok Google, open V.A.B.S" | no |
| Desktop app window | native window (pywebview), Chromium app mode as fallback | not yet tested | native (WKWebView) with Chromium app mode as fallback; not yet tested | native (WebView2) with Chromium/Edge app mode as fallback; opening tested, chat in it not yet | not applicable | not applicable |
| Services, scheduled jobs, autostart | systemd (timers, user services) | not yet tested | launchd agents; not yet tested | Task Scheduler (no admin) and Startup folder; scheduled jobs tested | run on the PC | run on the PC |
| Power off the PC | from the app (`/shutdown`, systemd timer) | not yet tested | System Events; not yet tested | `shutdown /s`; not yet tested | command sent to the PC | command sent to the PC |
| Screen control (`/screen`, off by default) | X11 tested; Wayland (grim + ydotool) not yet tested | not yet tested | `screencapture` + `cliclick`; not yet tested | PowerShell; not yet tested | not applicable | not applicable |
| Notifications | desktop notifications | not yet tested | Notification Center; not yet tested | balloon; not yet tested | Web Push only from the PWA (the native app's WebView has no Web Push); tested | Web Push only with the PWA installed on the Home Screen (iOS 16.4+): **not verified** |
| Attachments and downloads | web app + terminal `/attach` | not yet tested | not yet tested | not yet tested | file picker and camera, download to Downloads in the native app (download tested on a real phone) | PWA file picker: **not verified** |

Other details: launcher `./vabs.sh` (Linux, macOS) or `.\vabs.cmd` (Windows); commands run in bash (on Windows Git Bash from
Git for Windows, never the WSL `bash.exe`); data folder `~/.local/share/vabs` (Linux, macOS) or `%LOCALAPPDATA%\vabs`
(Windows); keys in `.env` with permissions 600 (Windows: restricted with `icacls`), or an encrypted vault with a password
(Windows also **DPAPI**: `--vault-create FILE --dpapi`); start at login only if you ask (`--autostart on`, or `--web-setup` for the web app); only on Linux,
`cal:<…>` schedules and `--ollama-permission`.

«Not yet tested» means that nobody has tried it by hand on a real device. On macOS, Windows and Linux ARM the automatic
tests also run on GitHub's machines (see [How it was verified](#how-it-was-verified)). iPhone: never tried.

Windows step by step: [WINDOWS.md](WINDOWS.md).

**macOS (not yet tested on a real Mac), step by step: [MACOS.md](MACOS.md).** `./setup.sh` installs with Homebrew (Apple Silicon; on Intel
Macs some locked packages have no wheels). Command sandbox with the built-in `sandbox-exec` (private home, writes only
in the project, no network unless confirmed), switched on **only if a real self-test at startup passes**, otherwise
every command asks Yes/No. No RAM/process limits. Services, jobs and autostart use launchd; the voice wake phrase installs on macOS too (Vosk 0.3.44) but is not yet tested on a real Mac. Android and iPhone: see the table (the PC does the work; the phone is the window).

**Python:** 3.10, 3.11, 3.12, 3.13 for the base program; **3.11 or later** recommended. **Voice on the PC**
(faster-whisper, Vosk) requires **Python 3.11+**. Python 3.14 and later are not in the lock yet: the installers stop
with an explanation (no fallback without hashes). On Windows use Python from python.org, not the Microsoft Store one.

**Language:** the interface is in English or Italian on every platform; the app also in Chinese, Hindi, Arabic, Spanish, French, German, Portuguese and the languages you add (English by default, `/language` or `/lingua`,
`VABS_LANG`). The documentation is in English and Italian, and the main pages also in Chinese, Hindi, Spanish and Arabic.

## Why Windows has no sandbox, and what V.A.B.S does about it

The isolation of shell commands is built on Linux namespaces (bubblewrap), which Windows does not have. V.A.B.S does
not pretend: on Windows it **fails closed**.

- Every command of the shell tool asks Yes/No, even in `auto` mode, with the warning that it runs without isolation.
- Claude's own Bash tool is refused; Claude keeps working with Read/Edit/Write and the free team (MCP `delega`).
- The permission bridge between Claude (MCP server) and V.A.B.S uses TCP on 127.0.0.1 only, with a random secret for
  each session (on Linux: a Unix socket in a 0700 folder).
- Services, scheduled jobs, wake word, autostart and the desktop launcher use the Task Scheduler and the Startup
  folder instead of systemd. Only `cal:<…>` schedules and `--ollama-permission` (not needed elsewhere) are Linux-only.

## How it was verified

- GitHub CI: at every change the whole test suite runs on Linux x86_64, Linux ARM, Windows and macOS on Intel; on macOS with
  Apple Silicon once a week, when GitHub has a machine free (last complete run: 2026-12-23). Tests made for another system are skipped, many of them on Windows. They use fake models on virtual machines: this is not a test on
  a real computer.
- Linux x86_64: full automatic test suite (2026-12-28); real installation from the lock with hashes on Python 3.10,
  3.12 and 3.13 (2026-12-10).
- Windows: one real computer (2026-12-24, Windows 11 Home, 4 GB): installation, diagnostics, commands at low integrity,
  scheduled jobs, speech output, opening the app window, uninstalling. **Not yet tested** there: chatting in the app, the
  microphone, `uninstall.ps1 -PurgeData`, and the versions after that day.
- macOS: **never tried by hand** on a real Mac.
- `lockcheck.py`: resolution with pip, hashes included, of `requirements.lock` for Linux x86_64, Linux aarch64 and
  Windows x64 × Python 3.10–3.13.

## Differences by platform

- **Python 3.10**: older numpy (2.2.6), onnxruntime (1.23.2), jiter and platformdirs. **No voice on the PC**: the voice
  lock for 3.10 would need `filelock` 4.1.0, with known advisories fixed only for Python 3.11+.
- **Windows**: `colorama` in addition; file permissions are Windows ACLs (600/700 have no effect there: the installer
  restricts `.env` with `icacls`); process trees are stopped with `taskkill /T`.
- **Case-insensitive filesystems** (Windows, FAT/exFAT/NTFS disks): `.agentignore` lines apply without distinguishing
  upper and lower case.
