# Installation

**Language:** English · [Italiano](../it/INSTALLAZIONE.md) · [中文](../zh/INSTALL.md) · [हिन्दी](../hi/INSTALL.md) · [Español](../es/INSTALL.md) · [العربية](../ar/INSTALL.md)

Platforms and limits: [PLATFORMS.md](PLATFORMS.md). The program's messages are in English (default) or Italian, the app also in other languages (
`/language en|it` in the chat, Italian name `/lingua it|en`, or `VABS_LANG=en|it`); commands and options have English and Italian names (for example
`--diagnostics` = `--diagnostica`, `--checks` = `--controlli`). Translation of terms: [GLOSSARY.md](../GLOSSARY.md).

**The simplest way: one file.** It asks before starting, downloads V.A.B.S into the `vabs` folder of your home, installs what is missing and can be run again to update.

**Windows:** save [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (right click, "Save link as") and double-click it. Windows may warn that the file is unknown: it is not signed. You can open it with Notepad and read it first.

**Linux (Debian, Ubuntu) and macOS** (with Homebrew), in the terminal:

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

Or step by step:

## Linux (Debian, Ubuntu and derivatives) — recommended

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

`setup.sh`:
1. installs the system packages with `apt`: `python3`, `python3-venv`, `python3-pip`, `git`, `ripgrep`, `curl`,
   `ca-certificates`, `bubblewrap` and `passt` (command sandbox and its network);
   plus, for the optional native window of the desktop app, `gir1.2-webkit2-4.1`, `gir1.2-gtk-3.0` and (to build PyGObject) `gcc`, `pkg-config`, `python3-dev`, `libcairo2-dev`, `libgirepository-2.0-dev`; if any of this fails the app simply uses Chrome/Chromium in app mode. The Python part is a separate step with hashes (`requirements-app.lock`); Windows needs WebView2 (already in Windows 10/11), macOS nothing;
2. creates `.venv`, brings pip to the pinned version (with its SHA-256) and installs the dependencies from
   `requirements.lock` with `pip --require-hashes` (tested versions, verified SHA-256 hashes). **No fallback without
   hashes**: if the lock cannot be installed (for example Python outside 3.10–3.13) it stops and says what to do: use
   Python 3.10–3.13 or regenerate the lock with `./aggiorna_lock.sh` (requires `uv`);
3. creates `.env` from `.env.example` with permissions 600.

Other distributions: install the same packages by hand (similar names), then

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
cp .env.example .env && chmod 600 .env
```

Then paste at least one free key into `.env` (see the README, section "Free API keys") and check:

```bash
./vabs.sh --diagnostics          # keys, providers, isolation, hardware (--live: also tests the providers)
./vabs.sh --checks               # the same integrity checks as at every start
```

The comments in `.env.example` are in Italian.

### Voice (optional, fully offline) — requires Python 3.11 or newer

```bash
./setup_voice.sh                 # faster-whisper + Vosk from requirements-voice.lock, model downloaded once
```

It installs faster-whisper + Vosk from `requirements-voice.lock`; the model is downloaded once.

With Python 3.10 the base program works normally, but voice on the PC is not available: `setup_voice.sh` stops before
installing anything, `/voice` and `--wake on` explain the reason and the diagnostics report it. The voice lock exists
only for 3.11+ because on 3.10 it would need `filelock` 4.1.0, with known vulnerabilities fixed only for 3.11+. To use
voice, recreate `.venv` with Python 3.11+ (`rm -rf .venv && ./setup.sh`). Here too, no fallback without hashes.
The voice of the phone app (speech recognition in the browser, Piper synthesis) is part of the base program.

The voice wake-up ("agent wake up"; «agente svegliati» in Italian) uses Vosk and a small model of the interface language,
downloaded on first use with its SHA-256 fingerprint checked. The spoken voices (Piper) follow the interface language too.

### Desktop icon and services

- `./setup_desktop.sh` creates the desktop launcher.
- `./vabs.sh --web-setup` installs the systemd user service of the web app (it works in `~/progetti`) and configures
  Tailscale. No service starts at boot unless you ask for it.

## macOS (Apple Silicon, not yet tested)

Step by step, with security limits: [MACOS.md](MACOS.md). In short, with [Homebrew](https://brew.sh) installed:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

Voice: `./setup_voice.sh` (installs ffmpeg with Homebrew). Scheduled jobs, autostart, voice wake-up and the web app
use launchd agents in `~/Library/LaunchAgents`. Command sandbox with `sandbox-exec`, only if a real self-test at
startup passes; otherwise every command asks Yes/No. Intel Macs: some pinned packages have no ready-made build.

## Windows 10/11 x64 (partly tested)

Step by step, with security limits and troubleshooting: [WINDOWS.md](WINDOWS.md). In short:

Requirements: Python 3.10–3.13 x64 from python.org (not the Microsoft Store one) and, for the shell tool, Git for
Windows (it brings Git Bash). No WSL, no administrator rights.

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1      # -Autostart = open V.A.B.S at login (only if you want it)
notepad .env                                                # your free keys
.\vabs.cmd                                                  # or .\vabs.cmd --tui
```

`-ExecutionPolicy Bypass` applies only to that PowerShell process; the system policy does not change. The installer
uses only packages with verified SHA-256 hashes, restricts `.env` to your user (`icacls`) and runs `--diagnostics`.

Voice: add `-Voice` to `install.ps1`. On Windows there is **no full sandbox**: commands run at low integrity, every
shell command asks Yes/No (also in auto mode) and Claude's Bash tool is off.
To keep the keys out of a plain file use a vault protected by your Windows account (DPAPI, no password):
`.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi`, then start with
`.\vabs.cmd --vault "$env:LOCALAPPDATA\vabs\keys.vault"` and remove the keys from `.env`. Differences between the systems: [PLATFORMS.md](PLATFORMS.md).

## Android and iPhone

Both use the PC that runs V.A.B.S. **Android**: the web app (PWA) from Chrome, or the native app that you build yourself
with `./android/build.sh` (JDK + Android SDK, no Play Store). **iPhone**: only the web app, from Safari with Share → Add
to Home Screen (notifications only with it installed, iOS 16.4+); no native app; speech recognition in the iPhone web app
is not verified; not yet tested. See "Install on every system" in [guide.html](../guide.html).

## Updating

```bash
./update.sh                                                   # Linux: git pull --ff-only + packages with hashes
```

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update   # Windows
```

Both stop without changing anything if you have local changes or the update is not a plain fast-forward.

On Linux the app's service then restarts by itself, within a couple of minutes, when it is not working; first it tries the new code, and if it does not start the previous one keeps running. The PC app
window and the voice startup (`vabs-wake`) must be closed and reopened by hand.

## Useful settings (in `.env`)

| Variable | Effect |
|---|---|
| `VABS_SANDBOX_MEM` / `VABS_SANDBOX_TASKS` | maximum memory (default `3G`) and processes (`512`) per command in the sandbox |
| `VABS_SANDBOX_LIMITS=off` | removes the resource limits |
| `VABS_SANDBOX_HOME_ALLOW="a:b"` | makes other paths of the home visible, read-only |
| `VABS_SANDBOX_ENV_ALLOW="NOME:ALTRO"` | lets other environment variables in (never those with secret-like names) |
| `VABS_TRUST_DAYS` | days of validity of a device's admin trust (default 7) |
| `VABS_LOCAL_MAX_GB` | maximum memory for a local model (default: computed from the hardware) |
| `VABS_BUDGET_CLAUDE_USD_DAY` | daily cap (last 24 hours, $5 unless you change it) on what Claude Code reports as cost; reached = Claude stops, the free models answer |
| `VABS_MEMORY=off` | no summaries of the chats and no search in earlier ones (same as Settings → Memory, but it wins) |
| `VABS_BUDGET_FREE_TOKENS_DAY` / `VABS_BUDGET_TOKENS_DAY_GROQ` | daily cap on the tokens of the free models, all together or for one provider; reached = no new requests |

## Uninstalling

```bash
./uninstall.sh                # Linux: user services, autostart entries, desktop launcher, .venv, logs
./uninstall.sh --purge-data   # also ~/.local/share/vabs (chats, memory, vault), after a confirmation
```

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1              # Windows: .venv, logs, start at login
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData   # also %LOCALAPPDATA%\vabs, after a confirmation
```

The uninstallers never delete `.env` (your keys), the code folder or `~/vabs-vault` (notes): delete them yourself if
you no longer need them.
