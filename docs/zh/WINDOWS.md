# Windows 10/11 上的 V.A.B.S：分步指南

**语言：** [English](../en/WINDOWS.md) · [Italiano](../it/WINDOWS.md) · 中文 · [हिन्दी](../hi/WINDOWS.md) · [Español](../es/WINDOWS.md) · [العربية](../ar/WINDOWS.md)

*由 AI 翻译，未经母语者审阅；如有出入，以意大利语版本为准。*

> **状态：在一台真实计算机上部分测试过**（2026-12-24，Windows 11 家庭版，赛扬，4 GB）：安装、诊断、启动 Web 应用、低完整性命令、定时任务、语音输出、打开应用窗口和卸载。**尚未测试：** 应用内聊天、麦克风、`uninstall.ps1 -PurgeData`，以及当天之后的版本（仅在 GitHub 服务器上进行自动测试）。
>
> 如果语音无法加载，请更新 Visual C++：https://aka.ms/vs/17/release/vc_redist.x64.exe. 请勿以管理员身份运行 V.A.B.S：低完整性机制将不适用（V.A.B.S 会检测到这一点，并且每个命令仍然会询问“是/否”）。

## 1. 所需准备

| 项目 | 必需？ | 说明 |
|---|---|---|
| Windows 10 或 11，**x64** | 是 | 不支持 ARM64（没有为其提供哈希值的软件包） |
| 来自 python.org 的 Python **3.10–3.13，64 位** | 是 | 不是微软商店版；推荐使用 3.11+ |
|适用于 Windows 的 Git | 强烈推荐 | 提供 `git`（用于更新）和 **Git Bash**（用于 shell 工具） |
| 至少一个免费的 API 密钥 | 是，除非仅使用 Ollama | Groq、OpenRouter、Gemini 或 NVIDIA |
| Claude Code + `ANTHROPIC_API_KEY` | 可选 | Claude 作为大脑；使用你的 Anthropic 账户付费 |
| 适用于 Windows 的 Ollama | 可选 | 本地模型，这些请求不会离开电脑 |
| 管理员权限 | **否** | 所有内容都安装在项目文件夹和你的用户配置文件中 |

安装 Python 时，勾选 **"Add python.exe to PATH"**（将 python.exe 添加到 PATH）或保持默认的 `py` 启动器开启。

## 2. 安装

最简单的方法：保存 [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd)（右键点击，“链接另存为”）并双击它。它会先询问，然后仅在缺失时为你的当前用户安装 Git 和 Python（使用 winget），将 V.A.B.S 下载到 `%USERPROFILE%\vabs` 并运行 `install.ps1`。再次运行即可更新。该文件未签名，因此 Windows 可能会发出警告：如果你想阅读它，请先用记事本打开。

或者手动安装。在你想放置 V.A.B.S 的文件夹中打开 **PowerShell**（不要以管理员身份）：

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

安装程序按顺序执行的操作：

1. 如果 Windows 不是 x64 或未找到 Python 3.10–3.13 64位，则停止；
2. 在项目文件夹中创建 `.venv`；
3. 仅使用**经过验证的 SHA-256 哈希值**安装 pip 和软件包（`requirements-pip.lock`，`requirements.lock`）；
4. 从 `.env` 创建 `.env.example`，并使用 `icacls` 将其限制为您的 Windows 用户；
5. 如果缺少 Git Bash，则发出警告并提醒你 Windows 没有完整的命令沙盒；
6. 运行 `--diagnostics`。

`-ExecutionPolicy Bypass` 仅适用于该 PowerShell 进程：你的系统策略不会改变。如果没有 git，请从 GitHub 下载 ZIP，解压并运行相同的 `install.ps1`（更新时需要新的 ZIP）。

## 3. 配置密钥

```powershell
notepad .env
```

至少填入一个密钥，例如 `GROQ_API_KEY=...`。Gemini 和 NVIDIA 需要你在第一次请求前明确同意其条款：

```powershell
.\vabs.cmd --gemini-terms
.\vabs.cmd --nvidia-terms
```

**将密钥移出纯文本文件（推荐）。** 由你的 Windows 账户保护的安全保险库（DPAPI：无密码，在此 PC 上仅可由你的用户读取）：

```powershell
.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi
.\vabs.cmd --vault-check "$env:LOCALAPPDATA\vabs\keys.vault"
```

然后从 `.env` 中移除密钥，并始终通过 `--vault "$env:LOCALAPPDATA\vabs\keys.vault"` 启动。如果没有 `--dpapi`，保险库会改为要求输入密码。DPAPI 可以防范其他用户以及将文件复制到另一台电脑；它无法防范以你的身份运行的程序。

**Claude 作为大脑（可选）。** 按照 Anthropic 的官方说明安装 Claude Code，检查 `claude --version` 是否能在新的 PowerShell 中正常工作，然后将你的 `ANTHROPIC_API_KEY` 放入 `.env` 或保险库中。费用由 Anthropic 计费；请设置每日上限，例如 `VABS_BUDGET_CLAUDE_USD_DAY=2`。公共版本不使用 Claude 订阅登录。

## 4. 启动与使用

```powershell
.\vabs.cmd                 # chat in the terminal
.\vabs.cmd --tui           # interface with tabs
.\vabs.cmd --diagnostics   # health check without models
```

在聊天内部：`/quota` 显示每个提供商的请求数和 Token 数（来自 API 或估计值），`/brain` 显示 Claude 的状态，`/undo` 撤销对文件的最后更改，`/language` 切换中英文 / 意大语。

**Shell 命令。** Shell 工具仅使用 Git Bash（`C:\Program Files\Git\bin\bash.exe` 或其他不是 WSL 的 `bash.exe`）。如果没有 Git Bash，它将保持关闭状态，V.A.B.S 会对此进行提示。

## 5. Windows 上的安全性：与 Linux 的区别

- **没有完整的沙盒。** 在 Linux 上，命令在隔离环境中运行 (bubblewrap)。在 Windows 上，**每个** shell 命令都会询问“是/否”，在 `auto` 模式下也是如此。如果启动时的真实自检通过，命令会以**低完整性**运行（它们无法写入项目文件夹之外的文件）；它们仍然可以读取你的文件并使用网络。在你说“是”之前，请阅读每个命令。
- Claude 自己的 Bash 工具在 Windows 上是**关闭**的；Claude 负责读取和编辑文件，并将任务委托给免费模型。
- 在 `normal` 模式下，使用 `/undo` 时会自动写入项目内的文件；`strict` 模式下也会询问是否写入。
- Claude 和 V.A.B.S 之间用于权限的链接使用的是 `127.0.0.1`，每个会话都有一个随机密钥。
- 安装程序将 `.env` 限制在你的用户权限内；Windows 上不存在诸如 `600` 之类的工作文件权限。

## 6. 相同的功能，不同的底层实现

- 定时任务（`--job-add`、`--jobs`）：任务计划程序，文件夹 `VABS`，针对你的用户，无需管理员权限。错过的任务会在电脑重新开机时运行。`boot` 任务放在“启动”文件夹中。`cal:<…>` 计划仅存在于 Linux 上。
- `--autostart on`、`--desktop`、`--wake on`、`--web-setup`：“启动”文件夹中的一个 `vabs-*.cmd` 文件（登录时运行）。网络应用在登录时保持低负载运行（在 Linux 上，它是一个休眠端口，仅在你连接时才启动 V.A.B.S）。
- 语音：`install.ps1 -Voice`（与 Linux 相同的哈希包，来自 winget 的 ffmpeg）。其他麦克风：`VABS_MIC_DEVICE`。
- 从手机关机：`shutdown /s`；通知：通知区域中的气泡提示。
- `--ollama-permission` 仅限 Linux：它解释了为什么不需要此功能。
- `uninstall.ps1` 会删除“启动”文件和 `VABS` 任务。

- 桌面应用：`install.ps1` 将 «V.A.B.S» 放入“开始”菜单；窗口是以应用模式运行的 Edge/Chrome（原生 pywebview + WebView2 窗口作为可选的备用方案，带有哈希值）。它会在启动时检查完整性和诊断信息，并将其显示在窗口中。**在一台真正的 Windows 电脑上，仅对打开应用进行了测试。**

## 7. 文件位置

| 内容 | 位置 |
|---|---|
| 代码、`.venv`、`.env`、`logs\` | 你克隆的文件夹 |
| 聊天记录、内存、设置、保险库（如果你放在那里） | `%LOCALAPPDATA%\vabs` |
| 笔记（Obsidian 保险库） | `%USERPROFILE%\vabs-vault` |
| 登录时启动（仅限 `V.A.B.S.cmd`） | 位于你的“启动”文件夹中的 `-Autostart` |

## 8. 更新

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update
```

如果你有本地更改，或者更新不是快进（fast-forward）更新，它将停止而不做任何更改。

## 9. 卸载

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData
```

第一个命令会移除 `.venv`、`logs` 以及登录时启动项；第二个命令在确认后还会移除 `%LOCALAPPDATA%\vabs`。请先关闭 V.A.B.S。`.env`、代码文件夹和 `%USERPROFILE%\vabs-vault` 永远不会被删除：请自行删除它们。

## 10. 常见问题

安装程序自己的消息是意大利语的；V.A.B.S 本身遵循你的界面语言。

| 消息 | 解决方法 |
|---|---|
| `serve Python 3.10-3.13 x64` | 从 python.org 安装 64 位 Python 3.10–3.13，然后打开一个新的 PowerShell |
| pip 报 hash 或 "requirements.lock" 错误 | 你可能使用的是 Python 3.14 或 32 位 Python：请使用 64 位的 3.10–3.13 版本 |
| `Git Bash non trovato` | 安装适用于 Windows 的 Git；绝不使用 WSL 的 `bash.exe` |
| `not needed on Windows` | `--ollama-permission` 仅存在于 Linux 上（见第 6 节） |
| 卸载程序无法移除 `.venv` | V.A.B.S 仍在运行：请将其关闭并再次运行卸载程序 |
| PowerShell 拒绝运行脚本 | 请使用上面显示的准确的 `powershell -ExecutionPolicy Bypass -File ...` 命令 |

## 11. 离开你电脑的数据

发送给 Groq、Gemini、OpenRouter、NVIDIA 或 Anthropic 的每个请求都会根据其条款将对话（以及所需的片段文件）发送给该公司；请参阅 [THIRD-PARTY-LICENSES.md](../en/THIRD-PARTY-LICENSES.md)，"AI provider terms" 章节。密钥和 `.env` 值会从发送的内容中移除。只有 Ollama 模型在回答时不会发送任何数据。
