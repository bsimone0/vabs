# V.A.B.S on macOS: step-by-step guide

**Language:** English · [Italiano](../it/MACOS.md) · [中文](../zh/MACOS.md) · [हिन्दी](../hi/MACOS.md) · [Español](../es/MACOS.md) · [العربية](../ar/MACOS.md)

> **Status: never tried by hand on a real Mac.** The automatic tests run on GitHub's Macs.

## 1. What you need

| Item | Required? | Notes |
|---|---|---|
| macOS 14 or later on **Apple Silicon** (M1 or newer) | yes | on Intel Macs some pinned packages have no ready-made build |
| [Homebrew](https://brew.sh) | yes | `setup.sh` uses it to install Python 3.13, git and ripgrep |
| At least one free API key | yes, unless you use only Ollama | Groq, OpenRouter, Gemini or NVIDIA |
| Claude Code | optional | Claude as the brain |
| Ollama for macOS | optional | local models |
| Administrator rights | **no** | everything installs in the project folder and in your home |

## 2. Install

The simplest way, in **Terminal**: one file that asks first, downloads V.A.B.S into the `vabs` folder of your home and runs `setup.sh`. Run it again to update.

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

Or by hand. Open **Terminal** in the folder where you want V.A.B.S:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

`setup.sh` on macOS:
1. installs `python@3.13`, `git` and `ripgrep` with Homebrew (`--no-apt` skips this step);
2. creates `.venv` and installs the dependencies from `requirements.lock` **only with verified SHA-256 hashes**;
3. creates `.env` from `.env.example` with permissions 600.

## 3. Configure the keys and check

Paste at least one free key into `.env` (README, section "Free API keys"), then:

```bash
./vabs.sh --diagnostica
./vabs.sh --checks
./vabs.sh
```

## 4. Security on macOS: what is different from Linux

- **Command sandbox with `sandbox-exec`** (built into macOS): your home is hidden except the project and development
  tools, writes only in the project folder and temporary folders, `.git` writable only by `git`, files listed in
  `.agentignore` covered, no network unless you confirm the command.
- It switches on **only if a real self-test at startup passes** (it must be able to write in the project and must NOT
  read a test file in your home or write outside). If the test fails, there is no sandbox and **every** shell command
  asks Yes/No. `./vabs.sh --diagnostica` tells you which case you are in.
- Missing compared to Linux: RAM/process limits, and when a confirmed command has network it can also reach your
  local network (not only the internet).

## 5. Same features as Linux, with launchd

Scheduled jobs, web app service and autostart are launchd agents in `~/Library/LaunchAgents`
(`com.vabs.*`, no sudo); the desktop launcher is `~/Desktop/V.A.B.S.command`. A job missed while the Mac sleeps runs
at wake-up. Voice: `./setup_voice.sh` (installs ffmpeg with Homebrew; macOS asks for microphone access the first time).
The voice wake phrase (`./vabs.sh --wake on`, after `./setup_voice.sh`) uses Vosk 0.3.44, the last release with a macOS package, and ffmpeg for the microphone: not yet tested on a real Mac. If it does not work, use the TALK button in the app or the system gesture/key. The web app stays on at login with low priority (on Linux it is a dormant port). `cal:<…>` schedules and
`--ollama-permission` are Linux-only. **Not yet tested.**

Desktop app: `python main.py --app-installa` creates `~/Applications/V.A.B.S.app` locally (nothing downloaded, so no Gatekeeper warning); the window is, by default, a native pywebview/WKWebView window (optional install with hashes, `requirements-app.lock`); without it, Chrome/Chromium/Edge in app mode; then the default browser (`VABS_APP_ENGINE` forces one). **Not yet tested on a real Mac.**

## 6. Update

```bash
git pull --ff-only
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
```

To uninstall, delete the project folder and the data folder `~/.local/share/vabs`.
