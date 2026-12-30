# Platforms: requirements and limits

**语言：** [English](../en/PLATFORMS.md) · [Italiano](../it/PIATTAFORME.md) · 中文 · [हिन्दी](../hi/PLATFORMS.md) · [Español](../es/PLATFORMS.md) · [العربية](../ar/PLATFORMS.md)

*由 AI 翻译，未经母语者审阅；如有出入，以意大利语版本为准。*

| | Linux x86_64 | Linux ARM (aarch64) | macOS | Windows 10/11 x64 | Android | iPhone |
|---|---|---|---|---|---|---|
| Install | `setup.sh` · `update.sh` · `uninstall.sh` | same | `setup.sh` with Homebrew (Apple Silicon; on Intel some locked packages have no wheels) | `install.ps1` · `-Update` · `uninstall.ps1` (ARM64 Windows is refused by `install.ps1`) | web app in Chrome (PWA), or the native app that **you build** on a PC with `./android/build.sh` (JDK + SDK, no Play Store) | web app only (PWA): Safari → Share → Add to Home Screen. **No native app** |
| Tested on a real device | **yes** (Debian 13, Python 3.13) | only the automatic tests, on GitHub's machines | only the automatic tests, on GitHub's Macs | partly (one PC, Windows 11 Home) | native app tested on the author's Samsung phone; PWA tested too | not yet tested |
| Agent and command sandbox | bubblewrap + passt + seccomp | bubblewrap, but seccomp is written for x86_64 (declared limit); not yet tested | `sandbox-exec`, switched on only if a real startup self-test passes, otherwise Yes/No for every command; not yet tested | no full sandbox: low-integrity commands if a self-test passes, and Yes/No for every command, also in auto mode; tested on a real PC | runs on the PC (the phone is only the window), under the PC's sandbox | same as Android |
| Voice input | `./setup_voice.sh` (faster-whisper, Vosk, Piper; Python 3.11+) | not yet tested | `./setup_voice.sh` (ffmpeg from Homebrew); not yet tested | `install.ps1 -Voice` (ffmpeg from winget); microphone not yet tested, speech output tested | system speech recognizer inside the app (it may use a remote service of the system); start of listening tested on a real phone | browser speech recognition inside the PWA: **not verified** |
| 唤醒词 (`--wake`) | 是 (Vosk) | 尚未测试 | Vosk 0.3.44 随 `./setup_voice.sh` 一同安装；launchd 服务；尚未测试（从未在真正的 Mac 上尝试过麦克风和唤醒词） | 启动文件夹；尚未测试 | 无自有唤醒词：系统助手手势/按钮，或“Ok Google, open V.A.B.S” | 否 |
| 桌面应用窗口 | 原生窗口 (pywebview)，Chromium 应用模式作为备选 | 尚未测试 | 原生 (WKWebView) 搭配 Chromium 应用模式作为备选；尚未测试 | 原生 (WebView2) 搭配 Chromium/Edge 应用模式作为备选；已测试打开，其中聊天功能尚未测试 | 不适用 | 不适用 |
| 服务、定时任务与自启动 | systemd (timers, user services) | 尚未测试 | launchd agents；尚未测试 | 任务计划程序（无管理员权限）和启动文件夹；已测试定时任务 | 在 PC 上运行 | 在 PC 上运行 |
| 关闭 PC 电源 | 从应用中 (`/shutdown`, systemd timer) | 尚未测试 | System Events；尚未测试 | `shutdown /s`；尚未测试 | 发送至 PC 的命令 | 发送至 PC 的命令 |
| 屏幕控制 (`/screen`，默认关闭) | 已测试 X11；Wayland (grim + ydotool) 尚未测试 | 尚未测试 | `screencapture` + `cliclick`；尚未测试 | PowerShell；尚未测试 | 不适用 | 不适用 |
| 通知 | 桌面通知 | 尚未测试 | 通知中心 (Notification Center)；尚未测试 | 气泡通知；尚未测试 | 仅支持通过 PWA 发送 Web 推送（原生应用的 WebView 不支持 Web 推送）；已测试 | 仅支持在主屏幕上安装了 PWA 的设备 (iOS 16.4+)：**未经验证** |
| 附件与下载 | Web 应用 + 终端 `/attach` | 尚未测试 | 尚未测试 | 尚未测试 | 原生应用中的文件选择器和相机，下载至“下载”文件夹（已在真正的手机上测试过下载） | PWA 文件选择器：**未经验证** |

其他细节：启动器 `./vabs.sh`（Linux、macOS）或 `.\vabs.cmd`（Windows）；命令在 bash 中运行（在 Windows 上使用来自 Git for Windows 的 Git Bash，绝不使用 WSL `bash.exe`）；数据文件夹 `~/.local/share/vabs`（Linux、macOS）或 `%LOCALAPPDATA%\vabs`（Windows）；密钥存放在 `.env` 中，权限为 600（Windows：使用 `icacls` 进行限制），或使用带密码的加密保险库（Windows 还支持 **DPAPI**：`--vault-create FILE --dpapi`）；仅在你要求时才随登录启动（`--autostart on`，或网页应用的 `--web-setup`）；仅在 Linux 上，`cal:<…>` 负责调度和 `--ollama-permission`。

«Not yet tested»（尚未测试）意味着还没有人在真实设备上手动尝试过。在 macOS、Windows 和 Linux ARM 上，自动测试也会在 GitHub 的机器上运行（参见 [如何验证它](#how-it-was-verified)）。iPhone：从未尝试过。

Windows 分步指南：[WINDOWS.md](WINDOWS.md)。

**macOS（尚未在真正的 Mac 上测试），分步指南：[MACOS.md](MACOS.md)。** `./setup.sh` 通过 Homebrew 安装（Apple Silicon；在 Intel Mac 上，某些锁定包没有 wheels）。使用内置的 `sandbox-exec` 进行命令沙盒化（私有 home 目录，仅写入项目内，无网络连接除非确认），**仅在启动时的真实自检通过时**开启，否则每个命令都会询问是/否。无内存/进程限制。服务、任务和自启动使用 launchd；语音唤醒词也在 macOS 上安装 (Vosk 0.3.44)，但尚未在真正的 Mac 上测试。Android 和 iPhone：参见表格（由 PC 完成工作；手机作为窗口）。

**Python：** 基础程序支持 3.10、3.11、3.12、3.13；推荐 **3.11 或更高版本**。**PC 上的语音功能**（faster-whisper、Vosk）需要 **Python 3.11+**。Python 3.14 及更高版本尚未纳入锁文件：安装程序会停止并给出解释（没有哈希值则不提供备选）。在 Windows 上，请使用来自 python.org 的 Python，不要使用微软商店（Microsoft Store）的 Python。

**Language:** the interface is in English or Italian on every platform; the app also in Chinese, Hindi, Arabic, Spanish, French, German, Portuguese and the languages you add (English by default, `/language` or `/lingua`,
`VABS_LANG`）。本文档提供英语和意大利语版本，主要页面还提供中文、印地语、西班牙语和阿拉伯语版本。

## 为什么 Windows 没有沙盒，以及 V.A.B.S 对此的处理方式

Shell 命令的隔离是基于 Linux 命名空间 (bubblewrap) 构建的，而 Windows 没有这些。V.A.B.S 不会假装拥有：在 Windows 上它会**故障安全关闭 (fails closed)**。

- Shell 工具的每个命令都会询问是/否，即使在 `auto` 模式下也是如此，并会发出在无隔离状态下运行的警告。
- 拒绝 Claude 自身的 Bash 工具；Claude 继续使用“读取/编辑/写入”和免费团队功能 (MCP `delega`)。
- Claude（MCP 服务器）与 V.A.B.S 之间的权限桥接仅使用 127.0.0.1 上的 TCP，每个会话使用一个随机密钥（在 Linux 上：0700 文件夹中的 Unix 套接字）。
- 服务、定时任务、唤醒词、自动启动和桌面启动器使用的是任务计划程序（Task Scheduler）和启动文件夹（Startup folder），而不是 systemd。只有 `cal:<…>` 调度程序和 `--ollama-permission`（在其他地方不需要）是 Linux 专用的。

<a id="how-it-was-verified"></a>

## 验证方式

- GitHub CI：每次更改时，完整的测试套件都会在 Linux x86_64、Linux ARM、Windows 和 Intel 架构的 macOS 上运行；在 Apple Silicon 的 macOS 上，当 GitHub 有空闲机器时每周运行一次（最近一次完整运行：2026-12-23）。为其他系统编写的测试会被跳过，其中许多测试在 Windows 上会被跳过。它们使用的是虚拟机上的虚拟模型：这不是在真实计算机上进行的测试。
- Linux x86_64：完整的自动化测试套件（2026-12-28）；在 Python 3.10、3.12 和 3.13 上使用带哈希值的锁定文件进行真实安装（2026-12-10）。
- Windows：一台真实计算机（2026-12-24，Windows 11 Home，4 GB）：安装、诊断、低完整性命令、定时任务、语音输出、打开应用窗口、卸载。**尚未在该系统上测试**：应用内聊天、麦克风、`uninstall.ps1 -PurgeData` 以及该日之后的版本。
- macOS：**从未在真实的 Mac 上进行过手动尝试**。
- `lockcheck.py`：使用 pip 解析适用于 Linux x86_64、Linux aarch64 和 Windows x64 × Python 3.10–3.13 的 `requirements.lock`，包含哈希值。

## 平台差异

- **Python 3.10**：较旧的 numpy (2.2.6)、onnxruntime (1.23.2)、jiter 和 platformdirs。**PC 上无语音**：3.10 的语音锁定需要 `filelock` 4.1.0，而已知漏洞公告仅在 Python 3.11+ 中修复。
- **Windows**：此外还有 `colorama`；文件权限采用 Windows ACL（600/700 在该系统上无效：安装程序通过 `.env` 限制 `icacls`）；进程树通过 `taskkill /T` 停止。
- **不区分大小写的文件系统**（Windows、FAT/exFAT/NTFS 磁盘）：`.agentignore` 行在应用时不区分大小写。
