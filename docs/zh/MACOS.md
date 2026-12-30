# macOS 上的 V.A.B.S：分步指南

**语言：** [English](../en/MACOS.md) · [Italiano](../it/MACOS.md) · 中文 · [हिन्दी](../hi/MACOS.md) · [Español](../es/MACOS.md) · [العربية](../ar/MACOS.md)

*由 AI 翻译，未经母语者审阅；如有出入，以意大利语版本为准。*

> **状态：未在真实的 Mac 上进行过人工测试。** 自动化测试在 GitHub 的 Mac 上运行。

## 1. 所需准备

| 项目 | 必需？ | 说明 |
|---|---|---|
| **Apple Silicon**（M1 或更新版本）上的 macOS 14 或更高版本 | 是 | 在 Intel Mac 上，某些锁定的软件包没有现成的构建版本 |
| [Homebrew](https://brew.sh) | 是 | `setup.sh` 使用它来安装 Python 3.13、git 和 ripgrep |
| 至少一个免费的 API 密钥 | 是，除非仅使用 Ollama | Groq、OpenRouter、Gemini 或 NVIDIA |
| Claude Code | 可选 | 将 Claude 作为大脑 |
| 适用于 macOS 的 Ollama | 可选 | 本地模型 |
| 管理员权限 | **否** | 所有内容都安装在项目文件夹和你的用户主目录下 |

## 2. 安装

最简单的方法，在 **Terminal** 中：一个会先询问的文件，将 V.A.B.S 下载到你家目录的 `vabs` 文件夹中并运行 `setup.sh`。再次运行以更新。

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

或者手动操作。在你要存放 V.A.B.S 的文件夹中打开 **Terminal**（终端）：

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

- **Command sandbox with `sandbox-exec`** (built into macOS): your home is hidden except the project and development tools, writes only in the project folder and temporary folders, `.git` writable only by `git`, files listed in `.agentignore` covered, no network unless you confirm the command.
- It switches on **only if a real self-test at startup passes** (it must be able to write in the project and must NOT read a test file in your home or write outside). If the test fails, there is no sandbox and **every** shell command asks Yes/No. `./vabs.sh --diagnostica` tells you which case you are in.
- Missing compared to Linux: RAM/process limits, and when a confirmed command has network it can also reach your local network (not only the internet).

## 5. Same features as Linux, with launchd

Scheduled jobs, web app service and autostart are launchd agents in `~/Library/LaunchAgents` (`com.vabs.*`, no sudo); the desktop launcher is `~/Desktop/V.A.B.S.command`. A job missed while the Mac sleeps runs at wake-up. Voice: `./setup_voice.sh` (installs ffmpeg with Homebrew; macOS asks for microphone access the first time). The voice wake phrase (`./vabs.sh --wake on`, after `./setup_voice.sh`) uses Vosk 0.3.44, the last release with a macOS package, and ffmpeg for the microphone: not yet tested on a real Mac. If it does not work, use the TALK button in the app or the system gesture/key. The web app stays on at login with low priority (on Linux it is a dormant port). `cal:<…>` schedules and `--ollama-permission` are Linux-only. **Not yet tested.**

Desktop app: `python main.py --app-installa` creates `~/Applications/V.A.B.S.app` locally (nothing downloaded, so no Gatekeeper warning); the window is, by default, a native pywebview/WKWebView window (optional install with hashes, `requirements-app.lock`); without it, Chrome/Chromium/Edge in app mode; then the default browser (`VABS_APP_ENGINE` forces one). **Not yet tested on a real Mac.**

## 6. Update

```bash
git pull --ff-only
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
```

To uninstall, delete the project folder and the data folder `~/.local/share/vabs`.
