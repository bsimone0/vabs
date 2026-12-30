# 安装

**语言：** [English](../en/INSTALL.md) · [Italiano](../it/INSTALLAZIONE.md) · 中文 · [हिन्दी](../hi/INSTALL.md) · [Español](../es/INSTALL.md) · [العربية](../ar/INSTALL.md)

*由 AI 翻译，未经母语者审阅；如有出入，以意大利语版本为准。*

平台与限制：[PLATFORMS.md](../en/PLATFORMS.md)。程序的消息为英语（默认）或意大利语，应用还支持其他语言（
在聊天中用 `/language en|it`，意大利语名称为 `/lingua it|en`，或设置 `VABS_LANG=en|it`）；命令和选项都有英语和意大利语名称（例如
`--diagnostics` = `--diagnostica`，`--checks` = `--controlli`）。术语对照：[GLOSSARY.md](../GLOSSARY.md)。

**最简单的方法：只用一个文件。** 它会先询问再开始，把 V.A.B.S 下载到你主目录的 `vabs` 文件夹，安装缺少的程序；再次运行即可更新。

**Windows：** 保存 [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd)（右键，“链接另存为”），然后双击。Windows 可能提示文件未知：它没有签名。你可以先用记事本打开看看内容。

**Linux（Debian、Ubuntu）和 macOS**（需要 Homebrew），在终端中：

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

或者一步一步安装：

## Linux（Debian、Ubuntu 及其衍生版）— 推荐

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

`setup.sh` 会：
1. 用 `apt` 安装系统软件包：`python3`、`python3-venv`、`python3-pip`、`git`、`ripgrep`、`curl`、
   `ca-certificates`、`bubblewrap` 和 `passt`（命令沙箱及其网络）；
   另外，为桌面应用可选的原生窗口安装 `gir1.2-webkit2-4.1`、`gir1.2-gtk-3.0`，以及（用于编译 PyGObject）`gcc`、`pkg-config`、`python3-dev`、`libcairo2-dev`、`libgirepository-2.0-dev`；如果其中任何一项失败，应用会改用 Chrome/Chromium 的应用模式。Python 部分是单独的一步，带哈希校验（`requirements-app.lock`）；Windows 需要 WebView2（Windows 10/11 已自带），macOS 不需要任何东西；
2. 创建 `.venv`，把 pip 固定到指定版本（带 SHA-256），并用 `pip --require-hashes` 从
   `requirements.lock` 安装依赖（经过测试的版本，SHA-256 哈希已校验）。**没有不带哈希的
   退路**：如果 lock 无法安装（例如 Python 不在 3.10–3.13 范围内），它会停止并告诉你怎么做：使用
   Python 3.10–3.13，或用 `./aggiorna_lock.sh` 重新生成 lock（需要 `uv`）；
3. 从 `.env.example` 创建 `.env`，权限为 600。

其他发行版：手动安装相同的软件包（名称相近），然后

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
cp .env.example .env && chmod 600 .env
```

接着把至少一个免费密钥粘贴到 `.env` 中（见 [README](../../README.zh.md) 的免费 API 密钥一节），然后检查：

```bash
./vabs.sh --diagnostics          # 密钥、提供商、隔离、硬件（--live：同时测试提供商）
./vabs.sh --checks               # 与每次启动时相同的完整性检查
```

`.env.example` 中的注释是意大利语。

### 语音（可选，完全离线）— 需要 Python 3.11 或更高版本

```bash
./setup_voice.sh                 # 从 requirements-voice.lock 安装 faster-whisper + Vosk，模型只下载一次
```

它从 `requirements-voice.lock` 安装 faster-whisper + Vosk；模型只下载一次。

使用 Python 3.10 时，基础程序可正常运行，但电脑上的语音不可用：`setup_voice.sh` 会在安装任何东西之前
停止，`/voice` 和 `--wake on` 会说明原因，诊断也会报告。语音的 lock 只为 3.11+ 提供，
因为在 3.10 上需要 `filelock` 4.1.0，它的已知漏洞只在 3.11+ 上修复。要使用
语音，请用 Python 3.11+ 重建 `.venv`（`rm -rf .venv && ./setup.sh`）。这里同样没有不带哈希的退路。
手机应用的语音（浏览器中的识别、Piper 合成）属于基础程序。

语音唤醒（“agent wake up”；意大利语为 «agente svegliati»）使用 Vosk 和界面语言的小模型，
首次使用时下载并校验 SHA-256 指纹。朗读的声音（Piper）也跟随界面语言。

### 桌面图标与服务

- `./setup_desktop.sh` 创建桌面启动器。
- `./vabs.sh --web-setup` 安装网页应用的 systemd 用户服务（在 `~/progetti` 中工作）并配置
  Tailscale。除非你要求，否则没有任何服务会随开机启动。

## macOS（Apple Silicon，尚未测试）

逐步说明及安全限制：[MACOS.md](../en/MACOS.md)。简而言之，在已安装 [Homebrew](https://brew.sh) 的情况下：

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

语音：`./setup_voice.sh`（用 Homebrew 安装 ffmpeg）。定时任务、自动启动、语音唤醒和网页应用
使用 `~/Library/LaunchAgents` 中的 launchd 代理。命令沙箱使用 `sandbox-exec`，仅当启动时的真实自检
通过时才启用；否则每条命令都会询问是/否。Intel Mac：部分固定版本的软件包没有现成的构建。

## Windows 10/11 x64（部分测试）

逐步说明、安全限制与故障排除：[WINDOWS.md](../en/WINDOWS.md)。简而言之：

要求：来自 python.org 的 Python 3.10–3.13 x64（不是 Microsoft Store 版），以及用于 shell 工具的 Git for
Windows（自带 Git Bash）。不需要 WSL，也不需要管理员权限。

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1      # -Autostart = 登录时打开 V.A.B.S（仅在你需要时）
notepad .env                                                # 你的免费密钥
.\vabs.cmd                                                  # 或 .\vabs.cmd --tui
```

`-ExecutionPolicy Bypass` 只对该 PowerShell 进程有效；系统策略不会改变。安装程序
只使用经过 SHA-256 校验的软件包，把 `.env` 限制为仅你的用户可访问（`icacls`），并运行 `--diagnostics`。

语音：给 `install.ps1` 加上 `-Voice`。Windows 上**没有完整的沙箱**：命令以低完整性级别运行，每条
shell 命令都会询问是/否（自动模式下也一样），Claude 的 Bash 工具被关闭。
如果不想把密钥放在明文文件里，可使用由 Windows 账户保护的保险库（DPAPI，无需密码）：
`.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi`，然后用
`.\vabs.cmd --vault "$env:LOCALAPPDATA\vabs\keys.vault"` 启动，并从 `.env` 中删除密钥。各系统的差异：[PLATFORMS.md](../en/PLATFORMS.md)。

## Android 和 iPhone

两者都使用运行 V.A.B.S 的电脑。**Android**：通过 Chrome 使用网页应用（PWA），或用 `./android/build.sh`
自己构建原生应用（需要 JDK + Android SDK，不经过 Play Store）。**iPhone**：只有网页应用，在 Safari 中选择“共享 → 添加
到主屏幕”（只有安装后才有通知，iOS 16.4+）；没有原生应用；iPhone 网页应用中的语音识别
未经验证；尚未测试。参见 [guide.html](../guide.html) 中的“Install on every system”。

## 更新

```bash
./update.sh                                                   # Linux：git pull --ff-only + 带哈希的软件包
```

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update   # Windows
```

如果你有本地修改，或更新不是简单的快进，两者都会停止且不做任何更改。

在 Linux 上，应用的服务随后会在几分钟内、空闲时自动重启；它会先试运行新代码，如果无法启动，就继续使用之前的版本。电脑应用的
窗口和语音唤醒（`vabs-wake`）需要手动关闭并重新打开。

## 常用设置（在 `.env` 中）

| 变量 | 作用 |
|---|---|
| `VABS_SANDBOX_MEM` / `VABS_SANDBOX_TASKS` | 沙箱中每条命令的最大内存（默认 `3G`）和进程数（`512`） |
| `VABS_SANDBOX_LIMITS=off` | 取消资源限制 |
| `VABS_SANDBOX_HOME_ALLOW="a:b"` | 让主目录中的其他路径可见，只读 |
| `VABS_SANDBOX_ENV_ALLOW="NOME:ALTRO"` | 允许其他环境变量进入（名称像机密的永远不行） |
| `VABS_TRUST_DAYS` | 设备管理员信任的有效天数（默认 7） |
| `VABS_LOCAL_MAX_GB` | 本地模型的最大内存（默认根据硬件计算） |
| `VABS_BUDGET_CLAUDE_USD_DAY` | 对 Claude Code 报告的费用设置每日上限（最近 24 小时，默认 5 美元）；达到后 Claude 停止，由免费模型回答 |
| `VABS_MEMORY=off` | 不生成聊天摘要，也不搜索以前的聊天（与“设置 → 记忆”相同，但此项优先） |
| `VABS_BUDGET_FREE_TOKENS_DAY` / `VABS_BUDGET_TOKENS_DAY_GROQ` | 免费模型的每日 token 上限，全部合计或针对某个提供商；达到后不再发送新请求 |

## 卸载

```bash
./uninstall.sh                # Linux：用户服务、自动启动项、桌面启动器、.venv、日志
./uninstall.sh --purge-data   # 确认后还会删除 ~/.local/share/vabs（聊天、记忆、保险库）
```

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1              # Windows：.venv、日志、登录启动
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData   # 确认后还会删除 %LOCALAPPDATA%\vabs
```

卸载程序绝不会删除 `.env`（你的密钥）、代码文件夹或 `~/vabs-vault`（笔记）：如果
不再需要，请自行删除。
