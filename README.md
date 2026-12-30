# V.A.B.S — AI agent for your PC, from an app, your phone, your voice or the terminal: spares your Claude usage, private by design, free models or any you connect

![V.A.B.S: the AI agent for your PC, from an app, your phone or your voice](docs/banner-en.png)

**Language:** English · [Italiano](README.it.md) · [中文](README.zh.md) · [हिन्दी](README.hi.md) · [Español](README.es.md) · [العربية](README.ar.md)

V.A.B.S is an assistant for coding and managing your PC, on Linux, macOS and Windows. You use it from an **app with
Chat, Code and Talk** (a window on the PC, or your phone), by **voice**, or in the **terminal**. It sends everyday work to **free-tier AI
models** (Gemini, Groq, OpenRouter, or local models through Ollama) and, if you use **Claude Code**, it can hand it the
harder coding tasks (with your own Anthropic API key, [see below](#claude-code-with-far-fewer-tokens)), so Claude is spent where it matters. It reads and edits files, runs commands with your
permission (isolated in a sandbox on Linux).

![V.A.B.S fixes a bug from the app with a local model, then shows the changed lines](docs/demo-en.gif)

*A real run in the app, in Code: a small local model (`qwen3:4b-instruct` with Ollama), no cloud, Claude Code off;
pauses longer than 1.5 s are shortened. [The same run as a video](docs/demo-en.mp4), with pause and full screen. The same work can be done in the terminal. The interface is also available in
Italian (`/language it`).*

![Chat answers a question, Code fixes and runs a file, Talk listens](docs/app-en.png)

*Chat, Code and Talk in a phone-size window (screenshots of the real app in Chrome, same local model).*

> **Platform:** fully tested on real hardware only on **Linux x86_64** (Debian 13, Python 3.13). **Windows 10/11 x64** is
> supported natively (no WSL) and **macOS** (Apple Silicon) too; Windows is **partly tested**, macOS **never tried by hand** (only the automatic tests, on GitHub's Macs): same features as Linux (table
> below), but no full sandbox on Windows (every command asks Yes/No). Details:
> [docs/en/PLATFORMS.md](docs/en/PLATFORMS.md).

## Why V.A.B.S

- **Spares your Claude usage**: measured against a real Claude Code setup, V.A.B.S cost 58% less at the same speed
  (table [below](#claude-code-with-far-fewer-tokens)).
- **Linux, macOS and Windows**: one install per system, the same features everywhere, except the full command sandbox, which is only on Linux (macOS never tried
  by hand, Windows only partly: see the note above).
- **Private by design**: API keys and secrets are filtered out before anything reaches a model, `.agentignore` hides
  files from it, and chats, notes and settings stay on your PC.
- **Your models, free works fine**: connect the models you want (free-tier providers, local models with Ollama,
  Claude Code or your own Anthropic key), and it also works very well with free models alone.

- **Free-tier models first, many providers**: it rotates between several providers and models and moves to the next one
  when a quota runs out. A guard only accepts providers documented as having a free tier and models that pass each
  provider's free rule (e.g. OpenRouter `:free`), asks you to confirm that each account has no billing, and sets
  aside a provider that answers "payment required" until you decide in Settings → Connections. It cannot control how a provider bills your account: use accounts
  without a payment method.
- **Claude Code only when needed (optional)**: questions, searches and file reading go to the free models; Claude gets
  what really needs it, with the smallest suitable model (details below).
- **Commands checked, then isolated**: risky commands ask Yes/No, keys are never sent to the models, every change can be
  undone, and on Linux each command runs in a `bubblewrap` sandbox. Limits and details: [SECURITY.md](SECURITY.md).
- **App, voice, terminal**: the app has separate Chat and Code, and Talk listens with one tap; it runs in a window on the
  PC (`./setup_desktop.sh` on Linux) and on your phone or other PCs (via Tailscale).
- **Local and offline**: optional local models (Ollama; V.A.B.S suggests only those that fit your RAM/GPU), offline voice commands, scheduled jobs, project memory and notes.

## Who it is for

- Developers who want an AI coding agent in the terminal, in an app or on their phone.
- Claude Code users who want simple work to go to free models instead.
- People interested in local AI models and in automating their PC.

It has an app, but it is **not** made for beginners: you install it from the terminal, put your API keys in a file (or in Settings → Connections) and read
the confirmations it asks for.

> **Interface language:** English by default, or Italian: `/language it` (back with `/language en`; Italian name
> `/lingua it`) in the chat, or `VABS_LANG=it`. The switch changes texts, spoken voice, wake phrase, dictation and Claude's
> replies. Commands and options have English names (`/undo`, `/key`, `--diagnostics`…); the Italian ones keep working.
> The app and the replies also work in Chinese, Hindi, Spanish, Arabic, French, German and Portuguese, and V.A.B.S can add
> other languages: ask "add Polish".

## Claude Code with far fewer tokens

If you use **Claude Code**, V.A.B.S makes it the "brain" that plans the work, hands pieces to the free models and
checks their answers, while making it consume **much less**:

- **Automatic routing**: questions, searches, reading and summarizing files go to the free models; Claude only gets what
  really needs it, with the smallest suitable model (Haiku → Sonnet → Opus).
- **Delegation**: Claude does not read whole files or long logs; it asks the free "team" and only receives the summary.
- **Cost under control**: set a daily cap in dollars (`VABS_BUDGET_CLAUDE_USD_DAY`, $5 unless you change it); once it is reached, V.A.B.S goes on with the free models by itself.

Measured on 8 programming tasks (hidden tests, same prompts and model for every setup; Claude Code "real" = `claude -p`
with the owner's own plugins, skills, MCP and CLAUDE.md; costs are estimated at API prices, not a plan bill):

| Setup | Hidden tests | Time (8 tasks) | Estimated cost |
|---|---|---|---|
| Claude Code, bare (no plugins) | 8/8 tasks | 200 s | $0.79 |
| **V.A.B.S** | 8/8 tasks | 296 s | **$0.91** |
| Claude Code, real setup | 8/8 tasks | 287 s | $2.17 |

Against the real Claude Code, V.A.B.S cost **58% less** (2.4× cheaper) at about the same time: its isolated session
does not carry ~45k tokens of plugins, MCP and skills into every request. Against a bare Claude Code, V.A.B.S cost 15%
more and was slower on code-only work. Limits: 8 tasks, one repetition for the real setup, not independently
reproduced; real savings depend on your tasks and setup. Without Claude Code, V.A.B.S still works, only with the free
models.

V.A.B.S always starts the **official, unmodified** `claude` program and never reads, stores or copies Claude
credentials. How Claude gets access:

- **Your Anthropic API key** (`ANTHROPIC_API_KEY` in `.env`, or Settings → Connections): available in this version. Usage is **paid** by the key's
  owner under Anthropic's commercial terms.
- **Your Claude subscription** (the login you do inside `claude`): **off in this public version**. Anthropic's
  [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) page (read on 2026-12-14) sets
  conditions for running Claude Code inside third-party products that have not been resolved yet; re-enabling it is a
  decision of the project owner (`vabs/claude_access.py`), not a setting. Tokens from `claude setup-token` are no longer
  used: if an old vault holds one, `./vabs.sh --vault-forget-token FILE` deletes it.

Without Claude, V.A.B.S says so in the chat and the free models answer. Guests of the web app only use the free models.
Details: [AI provider terms](docs/en/THIRD-PARTY-LICENSES.md#ai-provider-terms).

## Quick start

Choose your system. Everywhere you need **Python 3.10–3.13** (3.11+ recommended; voice on the PC requires 3.11+),
`git` and **at least one free API key** (OpenRouter; Groq and Gemini after confirming their terms, see below).
4 GB of RAM is enough without local models. No administrator rights are needed except `sudo` for `apt` on Linux.

**The simplest way: one file.** It asks before starting, downloads V.A.B.S into the `vabs` folder of your home, installs what is missing and can be run again to update.

**Windows:** save [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (right click, "Save link as") and double-click it. Windows may warn that the file is unknown: it is not signed. You can open it with Notepad and read it first.

**Linux (Debian, Ubuntu) and macOS** (with Homebrew), in the terminal:

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

Or step by step:

### Linux (Debian, Ubuntu and derivatives)

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
nano .env
./vabs.sh --diagnostics
./vabs.sh
```

Line by line: `setup.sh` installs the system packages with `apt` (including `bubblewrap` and `passt` for the sandbox),
creates `.venv` and installs the dependencies from `requirements.lock` with verified SHA-256 hashes (it stops instead of
installing anything unverified); in `.env` (created by `setup.sh`, permissions 600) paste **your** free API keys, which
are sent only to their own provider; `--diagnostics` checks keys, providers, sandbox and hardware and
tells you what is missing; the last line opens the app window (or the chat in the terminal, if there is no screen). Every command and option also works
with its Italian name (`--diagnostica`).

### macOS (Apple Silicon, not yet tested)

Needs [Homebrew](https://brew.sh). In **Terminal**:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

`setup.sh` installs Python 3.13, git and ripgrep with Homebrew, then the same hashed packages as on Linux.
Step by step: [docs/en/MACOS.md](docs/en/MACOS.md).

### Windows 10/11 x64 (partly tested on a real PC (Windows 11 Home, 4 GB))

Needs Python from python.org (not the Microsoft Store one) and Git for Windows (it brings Git Bash for the shell
tool). In **PowerShell**, not as administrator:

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1
notepad .env
.\vabs.cmd --diagnostics
.\vabs.cmd
```

`-ExecutionPolicy Bypass` applies only to that PowerShell process. Add `-Voice` to install voice too.
Step by step: [docs/en/WINDOWS.md](docs/en/WINDOWS.md).

What changes between the three systems: section [Linux, macOS and Windows](#linux-macos-and-windows).
Full guide, voice, updates, uninstalling and settings: **[docs/en/INSTALL.md](docs/en/INSTALL.md)**.

## Free API keys

| Provider | Where to get it | Variable in `.env` |
|---|---|---|
| Google Gemini (after `./vabs.sh --gemini-terms`) | https://aistudio.google.com/apikey | `GEMINI_API_KEY` |
| Groq (after `./vabs.sh --groq-terms`) | https://console.groq.com/keys | `GROQ_API_KEY` |
| OpenRouter (`:free` models) | https://openrouter.ai/settings/keys | `OPENROUTER_API_KEY` |
| NVIDIA (optional, after `./vabs.sh --nvidia-terms`) | https://build.nvidia.com/ | `NVIDIA_API_KEY` |

You can also add keys from the chat with `/key`, or in Settings → Connections. Free tiers have per-minute and daily limits and each provider has
its own terms (age, data use). **Gemini** is used only after you run `./vabs.sh --gemini-terms`: Google's terms say the
API is for developers with professional or business purposes, not consumer use, and in the EEA, Switzerland and the UK
apps offered to other users must use paid services, so web app guests never use Gemini. Your confirmation is stored on
the PC and can be revoked (`--gemini-terms revoke`); it is your statement, not proof of compliance. **NVIDIA** works the
same way with `./vabs.sh --nvidia-terms`: its terms allow trial use only, not production, and forbid making the API
available to others, so web app guests never use NVIDIA either. **Groq** is used only after `./vabs.sh --groq-terms`:
the Groq Services Agreement says its cloud and AI model services are not for consumer use (they are for developers and
businesses) and require you to be 18. Without these confirmations V.A.B.S works with OpenRouter `:free` models or with
local Ollama models. What leaves your PC and who decides about the data: [PRIVACY.md](PRIVACY.md).

## Your ChatGPT subscription (optional)

If your ChatGPT plan is eligible (OpenAI decides), V.A.B.S can use it together with the other models, through the
[way OpenAI provides](https://developers.openai.com/siwc/token-sharing-open-source) for open-source programs that run on
the user's own PC (a preview: it may change):

```bash
./vabs.sh --chatgpt login
./vabs.sh --chatgpt status
./vabs.sh --chatgpt logout
```

You sign in on OpenAI's site and V.A.B.S never sees the password. ChatGPT goes first for hard work and last for
everything else; at its limit the other available models take over. It is **not free**: it uses up your plan's limits, and credits too if
you turned them on. You set a cap for this app on the [usage page](https://chatgpt.com/settings/usage). Web app guests
never use it. **Tested so far only against a simulated OpenAI server, not with a real subscription.**

## Your keys: free or paid

In **Settings → Connections** (open the app on the PC) or with `./vabs.sh --links add` you paste a key. V.A.B.S recognizes
whose it is, tests it and says **Free**, **Paid** or **Unknown** (then you say). It knows Gemini, Groq, OpenRouter, NVIDIA,
Cerebras, Mistral, OpenAI, xAI, DeepSeek and Claude.

- Free keys are turned on at once. Gemini, Groq and NVIDIA also ask you to confirm their terms.
- Whatever costs money **stays off until you allow spending**. It is then used only when the free online models can't answer,
  or first for hard work if you say so, up to 30 requests a day (you can change it). The chat tells you when a paid model starts answering.
- V.A.B.S counts requests, **not money**: set the money cap on the provider's site. For a Claude key the cap is in dollars
  ($5 a day, you can change it), using the figure Claude Code reports: the job in progress finishes and may go over it.
- Keys are added only from the PC. From the phone you see the connections and turn them on or off. Guests never use a paid key.

**Tested only against simulated providers, not with real paid keys.** Without any paid key V.A.B.S works as before, for free.

## Other subscriptions

Subscriptions V.A.B.S **does not support** today (official pages read on 2026-12-28):

- **Google**: AI Pro cannot be used in other programs; AI Ultra only in
  [the apps it lists](https://aistudio.google.com/docs/google-ai-plan-in-other-apps) (a pilot until 2027-01-09), and V.A.B.S
  is not one of them. The API key above is a separate thing, with its own terms.
- **Mistral**: paid plans [include some API usage](https://docs.mistral.ai/admin/billing-usage/subscriptions), also from
  other programs: you can add its key as above.
- **GitHub Copilot**: possible through [its SDK](https://github.com/github/copilot-sdk), not done.
- **Grok**: some programs offer the sign-in, but we found no official rule open to every program.
- **Claude**: see [above](#claude-code-with-far-fewer-tokens).

## Usage

```bash
./vabs.sh
./vabs.sh --tui
./vabs.sh --mode strict
./vabs.sh -p "explain main.py"
./vabs.sh --resume
./vabs.sh --checks
```

In order: the app window (or the chat in the terminal, if there is no screen or browser; `VABS_UI=cli` always chooses the terminal); panel interface in the terminal; ask before every action that is not a read; a single
question, then exit; resume the last chat; the integrity checks done at every start.

In the chat: `/help` lists the commands, `/undo` reverts the last change, `/clear` opens a new chat,
`/folder` followed by a path moves to another project folder without restarting. To show V.A.B.S a screenshot or a photo, give the
file name: a free model that can see images reads it (`VABS_VISION_MODELS` chooses which).

**Settings** (at the bottom of the chat sidebar) replaces most commands with buttons: models, connections, skills, scheduled jobs, memory, saved chats,
privacy and maintenance. `/help` says where each command is.

### Local models (optional)

1. Install Ollama: https://ollama.com/download
2. Ask in the chat «trova un modello locale adatto a questo PC» ("find a local model suitable for this PC"): V.A.B.S
   shows RAM, GPU and compatible models, tests them and asks for confirmation.
3. `VABS_LOCAL_MAX_GB=6` in `.env` sets the maximum memory for a model by hand.
4. The default local model is `qwen2.5:1.5b` (Apache-2.0): V.A.B.S does not download it by itself, so before using it
   without internet download it with `ollama pull qwen2.5:1.5b`. The Qwen 3B models stay selectable but have a
   research-or-evaluation-only license ([third-party licenses](docs/en/THIRD-PARTY-LICENSES.md)).
5. How V.A.B.S starts Ollama: at every start, if nothing answers at the `ollama` provider address
   (`http://127.0.0.1:11434`), V.A.B.S looks at your model store (`~/.ollama/models`, or `OLLAMA_MODELS` if it is a
   path). If it holds models, V.A.B.S starts its own `ollama serve` as your user with `OLLAMA_MODELS` set to that
   store (log: `~/.local/share/vabs/ollama-utente.log`) and stops it when V.A.B.S closes. If the store is empty it
   starts the system service `ollama.service` instead (password-less only after `./vabs.sh --ollama-permission`).
   If an Ollama server is already running, V.A.B.S uses it and never stops it. Requirements: the `ollama` command
   in `PATH`, the model already downloaded; nothing is changed in the Ollama installation or its service.
   `VABS_OLLAMA_AVVIO=utente|sistema` forces one of the two ways, `VABS_OLLAMA_AUTOSTART=off` disables the start.
6. Diagnosis: `./vabs.sh --checks` shows the `locali` line. «attivo ma senza il modello qwen2.5:1.5b» with the
   model in `~/.ollama/models` means the running server is the system service (which uses `/usr/share/ollama`):
   stop it (`sudo systemctl stop ollama`) and reopen V.A.B.S. «porta 11434 è occupata» means another program holds
   the port (`ss -ltnp | grep 11434`). Offline test: `VABS_OFFLINE=1 ./vabs.sh -p "..."` answers with
   `ollama/qwen2.5:1.5b`. Tested only on Linux with Ollama 0.40.21.

### Control from your phone or another PC (optional)

```bash
./vabs.sh --web-setup          # web service + Tailscale (your devices only), one-time pairing QR code
./vabs.sh --admin-password     # password for administrator commands
./vabs.sh --devices            # list of devices, trust, blocks
```

Open the link on your phone (with Tailscale installed and the same account). Every new device joins as a guest until you
approve it from the main device or from the PC.

**Chat and Code.** At the top you always choose between Chat, Code and Talk. **Chat** is for questions, writing, web search, photos and files: it runs no commands, does not see your projects
and only uses its own folder (`~/progetti/Chat`). **Code** works in the folder you choose, as in the terminal. There is a single list of chats, which says where you talked; when
a Chat needs more, “Continue in Code” opens Code with your request already written. **Talk** listens with one tap and works where you were, in Chat or in Code.

**Thinking.** The button above the box chooses how much the model thinks before answering: Automatic, Low, Medium, High or Maximum. More thinking is slower and uses more quota. It applies to what
you type, not to voice, and to Claude, Gemini, Groq and OpenRouter; the other models answer as usual.

**Web.** The button next to it chooses whether to search the web: Automatic searches when needed; Always searches before every
typed answer; Never does no searches and opens no pages, by voice too. In Code, commands such as `git` and `npm` still use the network.

**Memory.** V.A.B.S sums up finished chats with the free models and, when you mention an earlier chat, searches the saved ones on your PC. Chats only see Chats; Code only sees the chats of the same
folder. Turn it off, look at what it remembers or erase the summaries in Settings → Memory. Settings → Saved chats deletes all chats, only the Chats or only the Code ones. A deleted chat takes its summary with it.

**Other AIs' keys.** In Settings → Connections you paste a key and V.A.B.S says whose it is and whether it is free or paid. What costs money stays off until you allow spending, with a daily cap.

**Android and iPhone.** The PC does the work; the phone is the window, over Tailscale.
- **Android**: open the link in Chrome and install the web app (PWA, also the only place with Web Push notifications), or
  use the native app, which **you build yourself** on the PC with `./android/build.sh` (needs a JDK and the Android SDK; no
  Play Store, nothing downloaded). The native app was tested on the author's Samsung phone; voice, camera and file
  downloads work through the phone's own pickers and recognizer.
- **iPhone**: only the web app: Safari → Share → **Add to Home Screen**. Notifications work only with the app installed
  on the Home Screen (iOS 16.4 or later). There is **no native app**, and speech recognition inside the iPhone web app
  is **not verified**. iPhone: not yet tested.

### Scheduled jobs

```bash
./vabs.sh --job-add spazio --schedule "daily 09:00" --job-prompt "controlla lo spazio su disco e avvisami se è sotto il 10%"
./vabs.sh --jobs
```

The prompt can be written in English too ("check the disk space and warn me if it is below 10%"); `--jobs` lists the jobs.

### Videos and images (optional tools)

Ask "what error shows in demo.mp4?" or give a link: V.A.B.S turns a **video file** in your folder into text (length,
speech from subtitles or a local transcript, and a few frames described with their time) using a free model that can
see images. For a **web link** it reads only the title and subtitles and does not download the video (many sites forbid
it in their terms). It needs `ffmpeg` (`sudo apt install ffmpeg` / `brew install ffmpeg` / `winget install Gyan.FFmpeg`)
and, for links, `yt-dlp`; V.A.B.S suggests them and never installs them. Frames are sent to the free provider you
configured, like any image. The idea comes from [claude-video](https://github.com/bradautomates/claude-video) (MIT).

### Binary analysis (optional tools)

Ask "analyze the binary prog.exe": V.A.B.S reads it without running or changing it (format, SHA-256, strings, symbols,
sections, disassembly) and only for lawful study or interoperability; cracks, keygens and licence or DRM bypasses are
refused. It works in pure Python and gets more complete with these free programs, which V.A.B.S suggests but never
installs:

| Program | Adds | Linux (Debian/Ubuntu) | macOS | Windows |
|---|---|---|---|---|
| binutils | symbols, sections, disassembly | `sudo apt install binutils` | `brew install binutils` | MSYS2, then `pacman -S mingw-w64-ucrt-x86_64-binutils` |
| rizin | functions and imports of PE and Mach-O | `sudo apt install rizin` | `brew install rizin` | installer from github.com/rizinorg/rizin/releases |
| jadx | Java classes in APK, JAR, DEX | zip from github.com/skylot/jadx/releases | `brew install jadx` | zip from github.com/skylot/jadx/releases |
| binwalk | embedded files (scan only) | `sudo apt install binwalk` | `brew install binwalk` | `cargo install binwalk` |
| Ghidra | pseudo-C decompiler, used by you | zip from ghidra-sre.org + OpenJDK 21 | `brew install --cask ghidra` | zip from ghidra-sre.org + OpenJDK 21 |

## Where the data lives

Your configuration, keys, chats, logs and notes are stored on your PC: keys in `.env`, chats and settings in
`~/.local/share/vabs/`, logs in `logs/`, notes in `~/vabs-vault`, project memory in `VABS.md` in the working folder
(exclude it from your git if you do not want to share it). What a request needs (your messages and the pieces of files
or command output the agent uses, after masking of the secrets V.A.B.S recognizes) **is sent to the AI provider you
use**, and to Claude Code if you enable it; web searches go to DuckDuckGo. Only local models (Ollama) keep everything on
the PC. Details: [SECURITY.md](SECURITY.md#privacy).

## Configuration

Keys go in `.env` (section above, `/key` in the chat, or Settings → Connections). Other settings (sandbox limits, device trust, local model
memory): "Useful settings" table in [docs/en/INSTALL.md](docs/en/INSTALL.md). The rules you give Claude in `CLAUDE.md`
(global and per project) also apply to V.A.B.S.

## Linux, macOS and Windows

The same features on all three systems; only the plumbing changes. Linux is tested on a real computer (Debian 13);
macOS: **never tried by hand**, only the automatic tests on GitHub's Macs. Windows: **partly tested** (see the Windows guide).

| What you can do | Linux | macOS | Windows |
|---|---|---|---|
| Agent, chat, windowed interface, phone app | yes | yes | yes |
| Command sandbox | bubblewrap + passt + seccomp | `sandbox-exec`, only if the startup self-test passes | low integrity + Yes/No for every command |
| Scheduled jobs (`--job-add`) | systemd timers | launchd agents | Task Scheduler, no admin |
| Start at login, desktop launcher | yes | yes (Terminal) | yes (Startup folder) |
| Desktop app window | native pywebview window (Chromium app mode as fallback) | native (WKWebView), not yet tested | native (WebView2); only opening it was tested |
| Voice and voice wake-up (`--wake`) | `./setup_voice.sh` | `./setup_voice.sh` (ffmpeg from Homebrew); wake phrase with Vosk 0.3.44, not yet tested on a real Mac | `install.ps1 -Voice` (ffmpeg from winget) |
| Web app service (`--web-setup`) | dormant port, 0% CPU until you connect | on at login, low priority | on at login |
| Public link for a few hours, power off from the phone, notifications | yes | yes | yes |
| Free models look at images, `/folder` to change folder | yes | yes | yes |
| Binary analysis helpers (suggested, never installed) | `apt` | `brew` | MSYS2, GitHub releases, `cargo` |

Only on Linux: `cal:<…>` schedules, `--ollama-permission` (they are not needed elsewhere).

## Known limitations

- Fully tested on a real computer only on **Linux x86_64** (Debian 13, Python 3.13). Windows: partly, on one PC.
  macOS and Linux ARM: only the automatic tests, on GitHub's machines ([docs/en/PLATFORMS.md](docs/en/PLATFORMS.md)).
- **Voice follows the interface language**: in English the Piper voices `en_US-ljspeech-medium` and
  `en_US-norman-medium` (public domain), the Vosk English model and the wake phrase "agent wake up"; with `/language it`
  the Italian ones (Paola, Riccardo, «agente svegliati»). Voices and models are downloaded on first use, with SHA-256
  fingerprints checked. The wake phrases of the other languages were tested only with synthetic voices; Arabic uses the English one. In Hindi, and in Chinese when a text contains words in Latin letters, the browser's voice reads (in the Android app, the phone's own installed voice). Added languages
  are translated by the free models, not by a native speaker. Claude and the free models are instructed to reply in the interface language: it is an
  instruction to the model, which a model can occasionally ignore.
- Full command sandbox only on Linux (see the table above); voice on the PC requires Python 3.11+.
- Security and privacy limits: [SECURITY.md](SECURITY.md#known-limitations).

## Documentation

| Document | English | Italiano |
|---|---|---|
| Overview | this file | [README.it.md](README.it.md) |
| Complete guide (HTML page) | [docs/guide.html](docs/guide.html) | [docs/guida.html](docs/guida.html) |
| Installation (Linux, Windows), settings | [docs/en/INSTALL.md](docs/en/INSTALL.md) | [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md) |
| Platforms and limits | [docs/en/PLATFORMS.md](docs/en/PLATFORMS.md) | [docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md) |
| Windows step by step (partly tested on a real PC (Windows 11 Home, 4 GB)) | [docs/en/WINDOWS.md](docs/en/WINDOWS.md) | [docs/it/WINDOWS.md](docs/it/WINDOWS.md) |
| macOS step by step (not yet tested on a real Mac) | [docs/en/MACOS.md](docs/en/MACOS.md) | [docs/it/MACOS.md](docs/it/MACOS.md) |
| Security and privacy | [SECURITY.md](SECURITY.md) | [SECURITY.it.md](SECURITY.it.md) |
| Contributing | [CONTRIBUTING.md](CONTRIBUTING.md) | [CONTRIBUTING.it.md](CONTRIBUTING.it.md) |
| Changes | [CHANGELOG.md](CHANGELOG.md) | [CHANGELOG.it.md](CHANGELOG.it.md) |
| Third-party licenses | [docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md) | [docs/it/LICENZE-TERZE-PARTI.md](docs/it/LICENZE-TERZE-PARTI.md) |
| IT/EN glossary | [docs/GLOSSARY.md](docs/GLOSSARY.md) | [docs/GLOSSARY.md](docs/GLOSSARY.md) |

The documents are written in Italian and translated: if two versions differ, the Italian version
prevails. This page, the guide, installation, platforms, Windows, macOS, security, privacy, contributing, the glossary and the latest changes are also in
[Chinese](README.zh.md), [Hindi](README.hi.md), [Spanish](README.es.md) and [Arabic](README.ar.md), translated by an AI and not reviewed by native speakers. The license is the official English text of the GNU GPL in [LICENSE](LICENSE), which is not translated.

## Contributing and tests

See [CONTRIBUTING.md](CONTRIBUTING.md). Tests (no network):

```bash
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
```

What changed in each version: [CHANGELOG.md](CHANGELOG.md).

## Disclaimer

V.A.B.S is experimental software provided **"as is", without any warranty** (sections 15-16 of the [LICENSE](LICENSE)).
It is an agent that **reads, writes and deletes files and runs commands** on the computer where you install it: anyone
who downloads, installs or uses it does so **at their own risk and under their sole responsibility**, including for what
the AI models decide to do. To the extent permitted by law, the authors are not liable for damage, data loss, costs, violations of the providers' terms
or unlawful use. Use it only on computers and accounts that are yours or that you have permission to use, always review
the confirmation requests and keep backups of your data. The project is not affiliated with or endorsed by Google, Groq,
OpenRouter, Anthropic, OpenAI, NVIDIA, Mistral, Cerebras, xAI, DeepSeek, Ollama or Tailscale; their services are subject to their own terms and free-tier limits. Nothing here limits liability that the law does not
allow to be excluded (for example for wilful misconduct or gross negligence) or the rights of consumers.

By using V.A.B.S you accept the terms of use of every provider you configure (including minimum age and permitted uses).
On the free tiers, some providers may use the texts you send to improve their services: **do not send other people's
personal data** or confidential information. Free tiers have rate and daily limits: they are not unlimited. Age limits,
data use and regional rules of each provider, as read on 2026-12-14:
[AI provider terms](docs/en/THIRD-PARTY-LICENSES.md#ai-provider-terms).

## Free and non-commercial

V.A.B.S is and stays a free, non-commercial hobby project: no paid version, no paid service, no sponsorship or
donation scheme. It is released under the GPL-3.0 «as is» (articles 15-16). Security reports are welcome through
GitHub private reporting (see `SECURITY.md`) and are handled as soon as possible.

## License

Copyright © 2026 bsimone0 (original author) and the V.A.B.S contributors.

Distributed under the [GNU GPL v3.0 or later](LICENSE): you may use, modify and redistribute it free of charge, but any
modified version you share must remain **open source under the same license**, **keep this copyright notice** and state
that it has been modified. The program is provided "as is", without any warranty (GPL-3.0 sections 15-16). Whoever
uses it is responsible for complying with the terms of use of the AI services it connects to and with the licenses of
the models they download. This summary is for convenience only: the
binding terms are those of [LICENSE](LICENSE).
The skills in `vabs/claude_plugin/` are adapted from the caveman project (Apache-2.0, © 2026 Julius Brussee, see
`vabs/claude_plugin/NOTICE-caveman` and `vabs/claude_plugin/LICENSE-caveman-Apache-2.0`). Dependency licenses:
[docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md).
Google, Gemini, Groq, OpenRouter, Anthropic, Claude, OpenAI, ChatGPT, NVIDIA, Mistral, Cerebras, xAI, DeepSeek, Ollama and Tailscale are trademarks of their respective owners and
are mentioned only to indicate which services V.A.B.S works with.
