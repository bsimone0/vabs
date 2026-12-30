# V.A.B.S — 电脑上的 AI 代理,可通过应用、手机、语音或终端使用:节省 Claude 用量,注重隐私,使用免费模型或你连接的任何模型

![V.A.B.S:电脑上的 AI 代理,可通过应用、手机或语音使用](docs/banner-en.png)

**语言:** [English](README.md) · 中文 · [हिन्दी](README.hi.md) · [Español](README.es.md) · [العربية](README.ar.md) · [Italiano](README.it.md)

*由 AI 翻译,未经母语者审校。如有不一致,以意大利语版本为准。安装、安全、隐私和贡献文档也有中文版；其他文档为英语和意大利语。*

V.A.B.S 是一个用于编程和管理电脑的助手,支持 Linux、macOS 和 Windows。你可以通过**带有
Chat、Code 和“说话”的应用**(电脑上的窗口,或你的手机)、**语音**或**终端**来使用它。它把日常工作交给**有免费额度的 AI
模型**(Gemini、Groq、OpenRouter,或通过 Ollama 运行的本地模型);如果你使用 **Claude Code**,它可以把较难的
编程任务交给 Claude(使用你自己的 Anthropic API 密钥,[见下文](#claude-code-with-far-fewer-tokens)),让 Claude 用在刀刃上。它会读取和修改文件,并在你
允许后运行命令(在 Linux 上隔离在沙箱中)。

![V.A.B.S 在应用中用本地模型修复一个错误,然后显示更改的行](docs/demo-en.gif)

*应用中的真实运行,在 Code 中:小型本地模型(Ollama 的 `qwen3:4b-instruct`),不用云端,Claude Code 关闭;
超过 1.5 秒的停顿已缩短。[同一次运行的视频](docs/demo-en.mp4),可暂停和全屏。同样的工作也可以在终端中完成。*

![Chat 回答问题,Code 修复并运行文件,“说话”在聆听](docs/app-en.png)

*手机大小窗口中的 Chat、Code 和“说话”(真实应用在 Chrome 中的截图,同一本地模型)。*

> **平台:**仅在 **Linux x86_64**(Debian 13,Python 3.13)的真实硬件上做过完整测试。**Windows 10/11 x64**
> 为原生支持(无需 WSL),也支持 **macOS**(Apple Silicon);Windows **部分测试**,macOS **从未手动试用**(只有 GitHub 的 Mac 上的自动测试):功能与 Linux 相同(见下方
> 表格),但 Windows 上没有完整沙箱(每条命令都会询问“是/否”)。详情:
> [docs/zh/PLATFORMS.md](docs/zh/PLATFORMS.md)。

## 为什么用 V.A.B.S

- **节省 Claude 用量**:与真实的 Claude Code 配置相比,V.A.B.S 在速度相当的情况下成本低 58%
  ([见下方表格](#claude-code-with-far-fewer-tokens))。
- **Linux、macOS 和 Windows**:每个系统一种安装方式,功能处处相同,只有完整的命令沙箱仅限 Linux(macOS 从未手动
  试用,Windows 仅部分测试:见上方说明)。
- **注重隐私**:API 密钥和机密信息在到达任何模型之前就被过滤,`.agentignore` 可以对它隐藏
  文件,聊天、笔记和设置都留在你的电脑上。
- **你的模型,免费的也够用**:连接你想用的模型(有免费额度的提供商、Ollama 本地模型、
  Claude Code 或你自己的 Anthropic 密钥);只用免费模型也能很好地工作。

- **优先使用免费模型,提供商众多**:在多个提供商和模型之间轮换,某个额度用完就换到下一个。
  守护机制只接受有明确免费方案的提供商,以及符合各家免费规则的模型
  (例如 OpenRouter 的 `:free`),会请你确认每个账号都没有开通结算,并把回答“需要付款”的提供商
  搁置,直到你在“设置 → 连接”中决定。它无法控制提供商如何向你收费:请使用
  没有绑定付款方式的账号。
- **仅在需要时使用 Claude Code(可选)**:提问、搜索和读取文件交给免费模型;Claude 只处理
  真正需要它的工作,并使用合适的最小模型(详情见下文)。
- **命令先检查,再隔离**:有风险的命令会询问“是/否”,密钥绝不会发送给模型,每次更改都可以
  撤销,在 Linux 上每条命令都在 `bubblewrap` 沙箱中运行。限制和详情:[SECURITY.md](SECURITY.zh.md)。
- **应用、语音、终端**:应用中 Chat 和 Code 分开,“说话”点一下即可聆听;它在电脑的窗口中运行
  (Linux 上为 `./setup_desktop.sh`),也能在手机或其他电脑上使用(通过 Tailscale)。
- **本地和离线**:可选的本地模型(Ollama;V.A.B.S 只推荐适合你内存/显卡的模型)、离线语音命令、定时任务、项目记忆和笔记。

## 适合谁

- 想在终端、应用或手机上使用 AI 编程代理的开发者。
- 希望把简单工作交给免费模型的 Claude Code 用户。
- 对本地 AI 模型和电脑自动化感兴趣的人。

它有应用,但**并非**为初学者设计:需要从终端安装,把 API 密钥写入文件(或在“设置 → 连接”中添加),并阅读
它请求的确认内容。

> **界面语言:**默认英语,也可用意大利语:在聊天中输入 `/language it`(用 `/language en` 切换回来;意大利语名称为
> `/lingua it`),或设置 `VABS_LANG=it`。切换会改变文字、语音、唤醒语、听写和 Claude 的
> 回答。命令和选项有英文名称(`/undo`、`/key`、`--diagnostics`……);意大利语名称仍然有效。
> 应用和回答还支持中文、印地语、西班牙语、阿拉伯语、法语、德语和葡萄牙语,V.A.B.S 也可以添加
> 其他语言:只要说“添加波兰语”。

<a id="claude-code-with-far-fewer-tokens"></a>
## 用少得多的令牌使用 Claude Code

如果你使用 **Claude Code**,V.A.B.S 会让它成为“大脑”:规划工作、把部分工作交给免费模型并
检查它们的回答,同时让它消耗**少得多**:

- **自动分派**:提问、搜索、读取和总结文件交给免费模型;Claude 只处理
  真正需要它的工作,并使用合适的最小模型(Haiku → Sonnet → Opus)。
- **委派**:Claude 不读整个文件或很长的日志;它让免费“团队”去读,只接收摘要。
- **成本可控**:设置每日美元上限(`VABS_BUDGET_CLAUDE_USD_DAY`,不更改则为 5 美元);达到上限后,V.A.B.S 会自行改用免费模型继续。

在 8 个编程任务上测得(隐藏测试,每种配置使用相同的提示和模型;“真实”的 Claude Code = 带有作者自己的插件、技能、MCP 和 CLAUDE.md 的 `claude -p`;
成本按 API 价格估算,不是订阅账单):

| 配置 | 隐藏测试 | 时间(8 个任务) | 估算成本 |
|---|---|---|---|
| Claude Code,精简(无插件) | 8/8 个任务 | 200 秒 | $0.79 |
| **V.A.B.S** | 8/8 个任务 | 296 秒 | **$0.91** |
| Claude Code,真实配置 | 8/8 个任务 | 287 秒 | $2.17 |

与真实的 Claude Code 相比,V.A.B.S 在时间相近的情况下成本**低 58%**(便宜 2.4 倍):它的隔离会话
不会在每次请求中携带约 4.5 万个令牌的插件、MCP 和技能。与精简的 Claude Code 相比,V.A.B.S 在纯代码工作上成本高 15%,
速度也更慢。局限:只有 8 个任务,真实配置只重复一次,没有独立
复现;实际节省取决于你的任务和配置。没有 Claude Code,V.A.B.S 照样可用,只是只用免费
模型。

V.A.B.S 始终启动**官方、未经修改**的 `claude` 程序,从不读取、存储或复制 Claude 的
凭据。Claude 如何获得访问权限:

- **你的 Anthropic API 密钥**(`.env` 中的 `ANTHROPIC_API_KEY`,或“设置 → 连接”):此版本可用。使用费用由密钥
  所有者按 Anthropic 的商业条款**支付**。
- **你的 Claude 订阅**(你在 `claude` 中的登录):**在此公开版本中关闭**。Anthropic 的
  [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) 页面(阅读于 2026-12-14)对在第三方产品中
  运行 Claude Code 设定了条件,这些条件尚未解决;重新启用是
  项目负责人的决定(`vabs/claude_access.py`),不是一项设置。`claude setup-token` 的令牌已不再
  使用:如果旧的保险库中存有一个,`./vabs.sh --vault-forget-token FILE` 可将其删除。

没有 Claude 时,V.A.B.S 会在聊天中说明,并由免费模型回答。网页应用的访客只使用免费模型。
详情:[AI 提供商条款](docs/en/THIRD-PARTY-LICENSES.md#ai-provider-terms)。

## 快速开始

选择你的系统。所有系统都需要 **Python 3.10–3.13**(推荐 3.11+;电脑上的语音功能需要 3.11+)、
`git` 和**至少一个免费 API 密钥**(OpenRouter;Groq 和 Gemini 需先确认其条款,见下文)。
不用本地模型时 4 GB 内存就够了。除了 Linux 上 `apt` 需要的 `sudo`,不需要管理员权限。

**最简单的方法：只用一个文件。** 它会先询问再开始，把 V.A.B.S 下载到你主目录的 `vabs` 文件夹，安装缺少的程序；再次运行即可更新。

**Windows：** 保存 [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd)（右键，“链接另存为”），然后双击。Windows 可能提示文件未知：它没有签名。你可以先用记事本打开看看内容。

**Linux（Debian、Ubuntu）和 macOS**（需要 Homebrew），在终端中：

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

或者一步一步安装：

### Linux(Debian、Ubuntu 及其衍生版)

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
nano .env
./vabs.sh --diagnostics
./vabs.sh
```

逐行说明:`setup.sh` 用 `apt` 安装系统软件包(包括沙箱所需的 `bubblewrap` 和 `passt`),
创建 `.venv`,并从 `requirements.lock` 安装依赖,同时校验 SHA-256 哈希(遇到未通过校验的内容会停止,
不会安装);在 `.env`(由 `setup.sh` 创建,权限 600)中粘贴**你的**免费 API 密钥,它们
只会发送给各自的提供商;`--diagnostics` 检查密钥、提供商、沙箱和硬件,并
告诉你缺少什么;最后一行打开应用窗口(没有屏幕时则在终端中打开聊天)。每个命令和选项也可以
使用意大利语名称(`--diagnostica`)。

### macOS(Apple Silicon,尚未测试)

需要 [Homebrew](https://brew.sh)。在**终端**中:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

`setup.sh` 用 Homebrew 安装 Python 3.13、git 和 ripgrep,然后安装与 Linux 相同的经哈希校验的软件包。
分步说明:[docs/zh/MACOS.md](docs/zh/MACOS.md)。

### Windows 10/11 x64(在一台真实电脑(Windows 11 家庭版,4 GB)上部分测试)

需要 python.org 的 Python(不是 Microsoft Store 版)和 Git for Windows(它带有 shell 工具所需的
Git Bash)。在 **PowerShell** 中,不要以管理员身份运行:

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1
notepad .env
.\vabs.cmd --diagnostics
.\vabs.cmd
```

`-ExecutionPolicy Bypass` 只对该 PowerShell 进程有效。加上 `-Voice` 可同时安装语音。
分步说明:[docs/zh/WINDOWS.md](docs/zh/WINDOWS.md)。

三个系统之间的差别:见 [Linux、macOS 和 Windows](#linux-macos-and-windows) 一节。
完整指南、语音、更新、卸载和设置:**[docs/zh/INSTALL.md](docs/zh/INSTALL.md)**。

## 免费 API 密钥

| 提供商 | 获取地址 | `.env` 中的变量 |
|---|---|---|
| Google Gemini(需先运行 `./vabs.sh --gemini-terms`) | https://aistudio.google.com/apikey | `GEMINI_API_KEY` |
| Groq(需先运行 `./vabs.sh --groq-terms`) | https://console.groq.com/keys | `GROQ_API_KEY` |
| OpenRouter(`:free` 模型) | https://openrouter.ai/settings/keys | `OPENROUTER_API_KEY` |
| NVIDIA(可选,需先运行 `./vabs.sh --nvidia-terms`) | https://build.nvidia.com/ | `NVIDIA_API_KEY` |

也可以在聊天中用 `/key`,或在“设置 → 连接”中添加密钥。免费方案有每分钟和每天的限制,每个提供商都有
自己的条款(年龄、数据使用)。**Gemini** 只在你运行 `./vabs.sh --gemini-terms` 后使用:Google 的条款规定该
API 面向有专业或商业目的的开发者,不供消费者使用;在欧洲经济区、瑞士和英国,
提供给其他用户的应用必须使用付费服务,因此网页应用的访客从不使用 Gemini。你的确认保存在
电脑上,可以撤销(`--gemini-terms revoke`);这是你的声明,不是合规证明。**NVIDIA** 同理,
使用 `./vabs.sh --nvidia-terms`:其条款只允许试用,不允许用于生产,并禁止把 API
提供给他人,因此访客也从不使用 NVIDIA。**Groq** 只在运行 `./vabs.sh --groq-terms` 后使用:
Groq Services Agreement 规定其云和 AI 模型服务不供消费者使用(面向开发者和
企业),并要求年满 18 岁。没有这些确认,V.A.B.S 使用 OpenRouter 的 `:free` 模型或
Ollama 本地模型。哪些内容会离开你的电脑、由谁决定数据用途:[PRIVACY.md](PRIVACY.zh.md)。

## 你的 ChatGPT 订阅(可选)

如果你的 ChatGPT 方案符合条件(由 OpenAI 决定),V.A.B.S 可以把它与其他模型一起使用,通过
[OpenAI 提供的方式](https://developers.openai.com/siwc/token-sharing-open-source),该方式面向在用户自己电脑上运行的
开源程序(预览版:可能会变化):

```bash
./vabs.sh --chatgpt login
./vabs.sh --chatgpt status
./vabs.sh --chatgpt logout
```

你在 OpenAI 的网站上登录,V.A.B.S 从不会看到密码。难度高的工作优先使用 ChatGPT,其他工作
最后才用它;达到上限后由其他可用模型接替。它**不是免费的**:会消耗你方案的额度,如果你开启了点数,
也会消耗点数。可以在[用量页面](https://chatgpt.com/settings/usage)为此应用设置上限。网页应用的访客
从不使用它。**目前只用模拟的 OpenAI 服务器测试过,没有用真实订阅测试。**

## 你的密钥:免费还是付费

在**“设置 → 连接”**(在电脑上打开应用)中,或用 `./vabs.sh --links add`,粘贴一个密钥。V.A.B.S 会识别
它属于谁、进行测试,并显示**免费**、**付费**或**未知**(未知时由你说明)。它认识 Gemini、Groq、OpenRouter、NVIDIA、
Cerebras、Mistral、OpenAI、xAI、DeepSeek 和 Claude。

- 免费密钥会立即开启。Gemini、Groq 和 NVIDIA 还会请你确认其条款。
- 要花钱的**会保持关闭,直到你允许花费**。之后只在免费在线模型无法回答时使用,
  或按你的选择优先用于难度高的工作,每天最多 30 次请求(可以更改)。付费模型开始回答时聊天中会提示你。
- V.A.B.S 统计的是请求次数,**不是金额**:请在提供商网站上设置金额上限。Claude 密钥的上限以美元计
  (每天 5 美元,可以更改),依据 Claude Code 报告的数字:正在进行的工作会做完,可能略微超出。
- 密钥只能在电脑上添加。在手机上可以查看连接并开启或关闭。访客从不使用付费密钥。

**只用模拟的提供商测试过,没有用真实的付费密钥测试。**没有付费密钥时,V.A.B.S 与以前一样免费运行。

## 其他订阅

V.A.B.S 目前**不支持**的订阅(官方页面阅读于 2026-12-28):

- **Google**:AI Pro 不能在其他程序中使用;AI Ultra 只能在
  [它列出的应用](https://aistudio.google.com/docs/google-ai-plan-in-other-apps)中使用(试点到 2027-01-09),V.A.B.S
  不在其中。上面的 API 密钥是另一回事,有自己的条款。
- **Mistral**:付费方案[包含一部分 API 用量](https://docs.mistral.ai/admin/billing-usage/subscriptions),也可在
  其他程序中使用:可以按上述方式添加它的密钥。
- **GitHub Copilot**:可以通过[它的 SDK](https://github.com/github/copilot-sdk) 实现,尚未做。
- **Grok**:有些程序提供登录,但我们没有找到对所有程序开放的官方规则。
- **Claude**:见[上文](#claude-code-with-far-fewer-tokens)。

## 使用

```bash
./vabs.sh
./vabs.sh --tui
./vabs.sh --mode strict
./vabs.sh -p "explain main.py"
./vabs.sh --resume
./vabs.sh --checks
```

依次为:应用窗口(没有屏幕或浏览器时为终端中的聊天;`VABS_UI=cli` 始终选择终端);终端中的面板界面;除读取外的每个操作都先询问;提一个
问题后退出;恢复上一次聊天;每次启动时进行的完整性检查。

在聊天中:`/help` 列出命令,`/undo` 撤销上一次更改,`/clear` 打开新聊天,
`/folder` 加路径可以切换到另一个项目文件夹而无需重启。想让 V.A.B.S 看截图或照片,请给出
文件名:由能看图的免费模型读取(`VABS_VISION_MODELS` 可选择哪些模型)。

**设置**(在聊天侧栏底部)用按钮取代了大部分命令:模型、连接、技能、定时任务、记忆、已保存的聊天、
隐私和维护。`/help` 会说明每个命令在哪里。

### 本地模型(可选)

1. 安装 Ollama:https://ollama.com/download
2. 在聊天中输入 «trova un modello locale adatto a questo PC»(“找一个适合这台电脑的本地模型”):V.A.B.S
   会显示内存、显卡和兼容的模型,进行测试并请你确认。
3. `.env` 中的 `VABS_LOCAL_MAX_GB=6` 可手动设置模型的最大内存。
4. 默认本地模型是 `qwen2.5:1.5b`(Apache-2.0):V.A.B.S 不会自行下载,因此在离线使用
   之前请运行 `ollama pull qwen2.5:1.5b` 下载。Qwen 3B 模型仍可选择,但其许可证
   仅限研究或评估([第三方许可证](docs/en/THIRD-PARTY-LICENSES.md))。
5. V.A.B.S 如何启动 Ollama:每次启动时,如果 `ollama` 提供商地址
   (`http://127.0.0.1:11434`)没有响应,V.A.B.S 会查看你的模型库(`~/.ollama/models`,或作为路径的
   `OLLAMA_MODELS`)。如果其中有模型,V.A.B.S 会以你的用户身份启动自己的 `ollama serve`,并把 `OLLAMA_MODELS` 设为该
   目录(日志:`~/.local/share/vabs/ollama-utente.log`),关闭 V.A.B.S 时停止它。如果为空,
   则启动系统服务 `ollama.service`(只有运行 `./vabs.sh --ollama-permission` 后才免密码)。
   如果已有 Ollama 服务器在运行,V.A.B.S 会使用它且从不停止它。要求:`PATH` 中有 `ollama` 命令,
   模型已下载;不会改动 Ollama 的安装或服务。
   `VABS_OLLAMA_AVVIO=utente|sistema` 强制使用其中一种方式,`VABS_OLLAMA_AUTOSTART=off` 关闭自动启动。
6. 诊断:`./vabs.sh --checks` 会显示 `locali` 一行。如果显示 «attivo ma senza il modello qwen2.5:1.5b»,而
   模型在 `~/.ollama/models` 中,说明正在运行的是系统服务(它使用 `/usr/share/ollama`):
   请停止它(`sudo systemctl stop ollama`)并重新打开 V.A.B.S。«porta 11434 è occupata» 表示有其他程序占用
   该端口(`ss -ltnp | grep 11434`)。离线测试:`VABS_OFFLINE=1 ./vabs.sh -p "..."` 会由
   `ollama/qwen2.5:1.5b` 回答。仅在 Linux 上用 Ollama 0.40.21 测试过。

### 从手机或另一台电脑控制(可选)

```bash
./vabs.sh --web-setup          # 网页服务 + Tailscale(仅限你的设备),一次性配对二维码
./vabs.sh --admin-password     # 管理员命令的密码
./vabs.sh --devices            # 设备列表、信任、阻止
```

在手机上打开链接(需安装 Tailscale 并使用同一账号)。每个新设备都以访客身份加入,直到你
在主设备或电脑上批准它。

**Chat 和 Code。**在顶部随时可以选择 Chat、Code 或“说话”。**Chat** 用于提问、写作、网络搜索、照片和文件:它不运行命令,看不到你的项目,
只使用自己的文件夹(`~/progetti/Chat`)。**Code** 在你选择的文件夹中工作,与终端一样。聊天只有一个列表,会标明你在哪里聊的;当
Chat 需要更多能力时,“在 Code 中继续”会打开 Code,并已填好你的请求。**说话**点一下即可聆听,并在你原来所在的 Chat 或 Code 中工作。

**思考。**输入框上方的按钮选择模型回答前思考多少:自动、低、中、高或最高。思考越多越慢,消耗的额度也越多。它适用于
你输入的内容,不适用于语音,并对 Claude、Gemini、Groq 和 OpenRouter 有效;其他模型照常回答。

**网络。**旁边的按钮选择是否搜索网络:“自动”在需要时搜索;“始终”在每次回答
输入内容之前都搜索;“从不”不搜索也不打开网页,语音也一样。在 Code 中,`git` 和 `npm` 等命令仍会使用网络。

**记忆。**V.A.B.S 用免费模型为已结束的聊天写摘要;当你提到以前的聊天时,会在电脑上已保存的聊天中搜索。Chat 只能看到 Chat;Code 只能看到同一
文件夹的聊天。在“设置 → 记忆”中可以关闭它、查看它记住的内容或清除摘要。“设置 → 已保存的聊天”可以删除全部聊天、只删除 Chat 的或只删除 Code 的。删除聊天时,其摘要也会一并删除。

**其他 AI 的密钥。**在“设置 → 连接”中粘贴密钥,V.A.B.S 会说明它属于谁、是免费还是付费。要花钱的会保持关闭,直到你允许花费,并有每日上限。

**Android 和 iPhone。**工作由电脑完成;手机通过 Tailscale 充当窗口。
- **Android**:在 Chrome 中打开链接并安装网页应用(PWA,也是唯一支持 Web Push 通知的方式),或
  使用原生应用,它由**你自己**在电脑上用 `./android/build.sh` 构建(需要 JDK 和 Android SDK;不用
  Play 商店,不下载任何东西)。原生应用在作者的三星手机上测试过;语音、相机和文件
  下载通过手机自带的选择器和识别器工作。
- **iPhone**:只有网页应用:Safari → 共享 → **添加到主屏幕**。只有把应用安装到
  主屏幕后通知才有效(iOS 16.4 或更高版本)。**没有原生应用**,iPhone 网页应用中的语音识别
  **未经验证**。iPhone:尚未测试。

### 定时任务

```bash
./vabs.sh --job-add spazio --schedule "daily 09:00" --job-prompt "controlla lo spazio su disco e avvisami se è sotto il 10%"
./vabs.sh --jobs
```

提示内容也可以用你的语言写(“检查磁盘空间,低于 10% 时提醒我”);`--jobs` 列出任务。

### 视频和图片(可选工具)

问“demo.mp4 里显示了什么错误?”或给出链接:V.A.B.S 会把你文件夹中的**视频文件**转成文字(时长、
来自字幕或本地转写的语音,以及若干帧画面的描述和时间),使用能看图的免费
模型。对于**网页链接**,它只读取标题和字幕,不下载视频(许多网站的条款禁止
下载)。它需要 `ffmpeg`(`sudo apt install ffmpeg` / `brew install ffmpeg` / `winget install Gyan.FFmpeg`),
处理链接还需要 `yt-dlp`;V.A.B.S 会建议安装,但从不自行安装。画面会像其他图片一样发送给你配置的
免费提供商。这个想法来自 [claude-video](https://github.com/bradautomates/claude-video)(MIT)。

### 二进制分析(可选工具)

说“分析二进制文件 prog.exe”:V.A.B.S 只读取它,不运行也不修改(格式、SHA-256、字符串、符号、
节、反汇编),且仅用于合法研究或互操作;破解、注册机以及绕过许可证或 DRM 的请求会被
拒绝。它用纯 Python 就能工作,配合以下免费程序会更完整;V.A.B.S 会建议安装,但从不
自行安装:

| 程序 | 增加的功能 | Linux(Debian/Ubuntu) | macOS | Windows |
|---|---|---|---|---|
| binutils | 符号、节、反汇编 | `sudo apt install binutils` | `brew install binutils` | MSYS2,然后 `pacman -S mingw-w64-ucrt-x86_64-binutils` |
| rizin | PE 和 Mach-O 的函数与导入 | `sudo apt install rizin` | `brew install rizin` | 安装程序来自 github.com/rizinorg/rizin/releases |
| jadx | APK、JAR、DEX 中的 Java 类 | zip 来自 github.com/skylot/jadx/releases | `brew install jadx` | zip 来自 github.com/skylot/jadx/releases |
| binwalk | 内嵌文件(仅扫描) | `sudo apt install binwalk` | `brew install binwalk` | `cargo install binwalk` |
| Ghidra | 伪 C 反编译器,由你使用 | zip 来自 ghidra-sre.org + OpenJDK 21 | `brew install --cask ghidra` | zip 来自 ghidra-sre.org + OpenJDK 21 |

## 数据存放在哪里

你的配置、密钥、聊天、日志和笔记都存放在你的电脑上:密钥在 `.env`,聊天和设置在
`~/.local/share/vabs/`,日志在 `logs/`,笔记在 `~/vabs-vault`,项目记忆在工作文件夹的 `VABS.md` 中
(如果不想分享,请把它排除在你的 git 之外)。请求所需的内容(你的消息,以及代理使用的文件片段
或命令输出,已遮盖 V.A.B.S 能识别的机密)**会发送给你使用的 AI 提供商**,
如果你启用了 Claude Code,也会发送给它;网络搜索使用 DuckDuckGo。只有本地模型(Ollama)能让一切都留在
电脑上。详情:[SECURITY.md](SECURITY.zh.md#privacy)。

## 配置

密钥写在 `.env` 中(见上文,也可在聊天中用 `/key`,或在“设置 → 连接”中添加)。其他设置(沙箱限制、设备信任、本地模型
内存):见 [docs/zh/INSTALL.md](docs/zh/INSTALL.md) 中的 “Useful settings” 表。你在 `CLAUDE.md` 中给 Claude 的规则
(全局和每个项目的)对 V.A.B.S 同样有效。

<a id="linux-macos-and-windows"></a>
## Linux、macOS 和 Windows

三个系统的功能相同;只有底层实现不同。Linux 在真实电脑上测试过(Debian 13);
macOS:**从未手动试用**,只有 GitHub 的 Mac 上的自动测试。Windows:**部分测试**(见 Windows 指南)。

| 功能 | Linux | macOS | Windows |
|---|---|---|---|
| 代理、聊天、窗口界面、手机应用 | 有 | 有 | 有 |
| 命令沙箱 | bubblewrap + passt + seccomp | `sandbox-exec`,仅当启动自检通过时 | 低完整性级别 + 每条命令询问“是/否” |
| 定时任务(`--job-add`) | systemd 定时器 | launchd 代理 | 任务计划程序,无需管理员 |
| 登录时启动、桌面图标 | 有 | 有(终端) | 有(启动文件夹) |
| 桌面应用窗口 | 原生 pywebview 窗口(备用为 Chromium 应用模式) | 原生(WKWebView),尚未测试 | 原生(WebView2);只测试过打开 |
| 语音和语音唤醒(`--wake`) | `./setup_voice.sh` | `./setup_voice.sh`(ffmpeg 来自 Homebrew);唤醒语使用 Vosk 0.3.44,尚未在真实 Mac 上测试 | `install.ps1 -Voice`(ffmpeg 来自 winget) |
| 网页应用服务(`--web-setup`) | 休眠端口,连接前 CPU 占用为 0% | 登录时开启,低优先级 | 登录时开启 |
| 几小时有效的公开链接、从手机关机、通知 | 有 | 有 | 有 |
| 免费模型看图、`/folder` 切换文件夹 | 有 | 有 | 有 |
| 二进制分析辅助程序(建议,从不自行安装) | `apt` | `brew` | MSYS2、GitHub 发布页、`cargo` |

仅限 Linux:`cal:<…>` 时间表、`--ollama-permission`(其他系统不需要)。

## 已知限制

- 只在 **Linux x86_64**(Debian 13,Python 3.13)的真实电脑上做过完整测试。Windows:部分测试,只在一台电脑上。
  macOS 和 Linux ARM:只有 GitHub 机器上的自动测试([docs/zh/PLATFORMS.md](docs/zh/PLATFORMS.md))。
- **语音跟随界面语言**:英语使用 Piper 语音 `en_US-ljspeech-medium` 和
  `en_US-norman-medium`(公有领域)、Vosk 英语模型和唤醒语 “agent wake up”;使用 `/language it`
  时为意大利语语音(Paola、Riccardo、«agente svegliati»)。语音和模型在首次使用时下载,并校验 SHA-256
  指纹。其他语言的唤醒语只用合成语音测试过;阿拉伯语使用英语唤醒语。印地语以及含有拉丁字母单词的中文文本由浏览器的语音朗读(在 Android 应用中使用手机上已安装的语音)。添加的语言
  由免费模型翻译,而不是母语者。Claude 和免费模型被要求用界面语言回答:这是给模型的
  指令,模型偶尔可能不遵守。
- 完整的命令沙箱仅限 Linux(见上方表格);电脑上的语音需要 Python 3.11+。
- 安全和隐私方面的限制:[SECURITY.md](SECURITY.zh.md#known-limitations)。

## 文档

| 文档 | 中文 | Italiano |
|---|---|---|
| 概述 | [README.zh.md](README.zh.md) | [README.it.md](README.it.md) |
| 完整指南(HTML 页面) | [docs/guide.zh.html](docs/guide.zh.html) | [docs/guida.html](docs/guida.html) |
| 安装(Linux、Windows)、设置 | [docs/zh/INSTALL.md](docs/zh/INSTALL.md) | [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md) |
| 平台和限制 | [docs/zh/PLATFORMS.md](docs/zh/PLATFORMS.md) | [docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md) |
| Windows 分步说明(在一台真实电脑(Windows 11 家庭版,4 GB)上部分测试) | [docs/zh/WINDOWS.md](docs/zh/WINDOWS.md) | [docs/it/WINDOWS.md](docs/it/WINDOWS.md) |
| macOS 分步说明(尚未在真实 Mac 上测试) | [docs/zh/MACOS.md](docs/zh/MACOS.md) | [docs/it/MACOS.md](docs/it/MACOS.md) |
| 安全和隐私 | [SECURITY.zh.md](SECURITY.zh.md) | [SECURITY.it.md](SECURITY.it.md) |
| 参与贡献 | [CONTRIBUTING.zh.md](CONTRIBUTING.zh.md) | [CONTRIBUTING.it.md](CONTRIBUTING.it.md) |
| 更新记录 | [CHANGELOG.zh.md](CHANGELOG.zh.md) | [CHANGELOG.it.md](CHANGELOG.it.md) |
| 第三方许可证 | [docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md) | [docs/it/LICENZE-TERZE-PARTI.md](docs/it/LICENZE-TERZE-PARTI.md) |
| 意英术语表 | [docs/zh/GLOSSARY.md](docs/zh/GLOSSARY.md) | [docs/GLOSSARY.md](docs/GLOSSARY.md) |

文档以意大利语撰写后再翻译:如果两个版本不一致,以意大利语版本为准。
许可证为 [LICENSE](LICENSE) 中 GNU GPL 的官方英文文本,不作翻译。

## 贡献和测试

见 [CONTRIBUTING.md](CONTRIBUTING.zh.md)。测试(不联网):

```bash
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
```

每个版本的变化:[CHANGELOG.zh.md](CHANGELOG.zh.md)。
## 免责声明

V.A.B.S 是实验性软件,**按“原样”提供,不附带任何保证**([LICENSE](LICENSE) 第 15-16 条)。
它是一个会在你安装的电脑上**读取、写入和删除文件并运行命令**的代理:任何人
下载、安装或使用它,**风险自负,并承担全部责任**,包括 AI 模型
决定做的事情。在法律允许的范围内,作者不对损害、数据丢失、费用、违反提供商条款
或非法使用承担责任。请只在属于你或你获准使用的电脑和账号上使用,始终查看
确认请求,并备份你的数据。本项目与 Google、Groq、
OpenRouter、Anthropic、OpenAI、NVIDIA、Mistral、Cerebras、xAI、DeepSeek、Ollama 或 Tailscale 没有关联,也未获其认可;它们的服务适用各自的条款和免费额度限制。以上内容不限制法律
不允许排除的责任(例如故意或重大过失),也不限制消费者的权利。

使用 V.A.B.S 即表示你接受所配置的每个提供商的使用条款(包括最低年龄和允许的用途)。
在免费方案中,有些提供商可能会用你发送的文字来改进服务:**请不要发送他人的
个人数据**或机密信息。免费方案有速率和每日限制:并非无限。各提供商的年龄限制、
数据使用和地区规则(阅读于 2026-12-14):
[AI 提供商条款](docs/en/THIRD-PARTY-LICENSES.md#ai-provider-terms)。

## 免费且非商业

V.A.B.S 现在是、将来也是免费、非商业的个人业余项目:没有付费版本,没有付费服务,没有赞助或
捐赠计划。它按 GPL-3.0“原样”发布(第 15-16 条)。欢迎通过
GitHub 的私密报告渠道报告安全问题(见 `SECURITY.md`),我们会尽快处理。

## 许可证

Copyright © 2026 bsimone0(原作者)及 V.A.B.S 贡献者。

按 [GNU GPL v3.0 或更高版本](LICENSE)发布:你可以免费使用、修改和再分发,但你分享的任何
修改版本都必须**以相同许可证保持开源**、**保留此版权声明**,并说明
已作修改。程序按“原样”提供,不附带任何保证(GPL-3.0 第 15-16 条)。使用者
有责任遵守其连接的 AI 服务的使用条款,以及所下载
模型的许可证。此摘要仅供参考:具有约束力的
条款以 [LICENSE](LICENSE) 为准。
`vabs/claude_plugin/` 中的技能改编自 caveman 项目(Apache-2.0,© 2026 Julius Brussee,见
`vabs/claude_plugin/NOTICE-caveman` 和 `vabs/claude_plugin/LICENSE-caveman-Apache-2.0`)。依赖项许可证:
[docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md)。
Google、Gemini、Groq、OpenRouter、Anthropic、Claude、OpenAI、ChatGPT、NVIDIA、Mistral、Cerebras、xAI、DeepSeek、Ollama 和 Tailscale 是其各自所有者的商标,
提及它们仅为说明 V.A.B.S 可以配合哪些服务使用。
