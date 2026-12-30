# V.A.B.S on Windows 10/11: step-by-step guide

**Language:** English · [Italiano](../it/WINDOWS.md) · [中文](../zh/WINDOWS.md) · [हिन्दी](../hi/WINDOWS.md) · [Español](../es/WINDOWS.md) · [العربية](../ar/WINDOWS.md)

> **Status: partly tested on a real computer** (2026-12-24, Windows 11 Home, Celeron, 4 GB): installation, diagnostics, web app start, low-integrity commands, scheduled jobs, speech output, opening the app window and uninstalling. **Not yet tested:** chatting in the app, the microphone, `uninstall.ps1 -PurgeData`, and the versions after that day (only the automatic tests, on GitHub's machines).
>
> If voice does not load, update Visual C++: https://aka.ms/vs/17/release/vc_redist.x64.exe. Do not run V.A.B.S as administrator: low integrity does not apply (V.A.B.S detects it, and every command still asks Yes/No).

## 1. What you need

| Item | Required? | Notes |
|---|---|---|
| Windows 10 or 11, **x64** | yes | ARM64 is not supported (no packages with hashes for it) |
| Python **3.10–3.13, 64-bit**, from python.org | yes | not the Microsoft Store one; 3.11+ recommended |
| Git for Windows | strongly recommended | gives `git` (for updates) and **Git Bash** (for the shell tool) |
| At least one free API key | yes, unless you use only Ollama | Groq, OpenRouter, Gemini or NVIDIA |
| Claude Code + `ANTHROPIC_API_KEY` | optional | Claude as the brain; paid usage on your Anthropic account |
| Ollama for Windows | optional | local models, nothing leaves the PC for those requests |
| Administrator rights | **no** | everything installs in the project folder and in your user profile |

When you install Python, tick **"Add python.exe to PATH"** or leave the `py` launcher on (the default).

## 2. Install

The simplest way: save [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (right click, "Save link as") and double-click it. It asks first, then installs Git and Python for your user only if they are missing (with winget), downloads V.A.B.S into `%USERPROFILE%\vabs` and runs `install.ps1`. Run it again to update. The file is not signed, so Windows may warn you: open it with Notepad first if you want to read it.

Or by hand. Open **PowerShell** (not as administrator) in the folder where you want V.A.B.S:

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

What the installer does, in order:

1. stops if Windows is not x64 or Python 3.10–3.13 64-bit is not found;
2. creates `.venv` in the project folder;
3. installs pip and the packages **only with verified SHA-256 hashes** (`requirements-pip.lock`, `requirements.lock`);
4. creates `.env` from `.env.example` and restricts it to your Windows user with `icacls`;
5. warns if Git Bash is missing and reminds you that Windows has no full command sandbox;
6. runs `--diagnostics`.

`-ExecutionPolicy Bypass` applies only to that PowerShell process: your system policy does not change. Without git,
download the ZIP from GitHub, extract it and run the same `install.ps1` (updates then need a new ZIP).

## 3. Configure the keys

```powershell
notepad .env
```

Put at least one key, for example `GROQ_API_KEY=...`. Gemini and NVIDIA need your explicit confirmation of
their terms before the first request:

```powershell
.\vabs.cmd --gemini-terms
.\vabs.cmd --nvidia-terms
```

**Keys out of the plain file (recommended).** A vault protected by your Windows account (DPAPI: no password, readable
only by your user on this PC):

```powershell
.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi
.\vabs.cmd --vault-check "$env:LOCALAPPDATA\vabs\keys.vault"
```

Then remove the keys from `.env` and always start with `--vault "$env:LOCALAPPDATA\vabs\keys.vault"`. Without
`--dpapi` the vault asks for a password instead. DPAPI protects against other users and against copying the file to
another PC; it does not protect against programs running as you.

**Claude as the brain (optional).** Install Claude Code following Anthropic's official instructions, check that
`claude --version` works in a new PowerShell, then put your `ANTHROPIC_API_KEY` in `.env` or in the vault. Usage is
billed by Anthropic; set a daily cap such as `VABS_BUDGET_CLAUDE_USD_DAY=2`. The public version does not use a
Claude subscription login.

## 4. Start and use

```powershell
.\vabs.cmd                 # chat in the terminal
.\vabs.cmd --tui           # interface with tabs
.\vabs.cmd --diagnostics   # health check without models
```

Inside the chat: `/quota` shows requests and tokens per provider (from the API or estimated), `/brain` the state of
Claude, `/undo` reverts the last changes to files, `/language` switches English/Italian.

**Shell commands.** The shell tool uses Git Bash only (`C:\Program Files\Git\bin\bash.exe` or another `bash.exe` that
is not WSL). Without Git Bash it stays off and V.A.B.S says so.

## 5. Security on Windows: what is different from Linux

- **No full sandbox.** On Linux commands run isolated (bubblewrap). On Windows **every** shell command asks Yes/No,
  also in `auto` mode. Commands run at **low integrity** (they cannot write your files outside the project folder) if a
  real self-test at startup passes; they can still read your files and use the network. Read each command before you
  say Yes.
- Claude's own Bash tool is **off** on Windows; Claude reads and edits files and delegates to the free models.
- File writes inside the project are automatic in `normal` mode, with `/undo`; `strict` mode asks for those too.
- The link between Claude and V.A.B.S for permissions uses `127.0.0.1` with a random secret for each session.
- `.env` is limited to your user by the installer; file permissions like `600` do not exist on Windows.

## 6. Same features as Linux, different plumbing

- Scheduled jobs (`--job-add`, `--jobs`): Task Scheduler, folder `VABS`, for your user, no admin. A missed time runs
  when the PC is back on. `boot` jobs go in the Startup folder. `cal:<…>` schedules exist only on Linux.
- `--autostart on`, `--desktop`, `--wake on`, `--web-setup`: a `vabs-*.cmd` file in the Startup folder (at login).
  The web app stays on at login with low use (on Linux it is a dormant port that starts V.A.B.S only when you connect).
- Voice: `install.ps1 -Voice` (same hashed packages as Linux, ffmpeg from winget). Other microphone: `VABS_MIC_DEVICE`.
- Power off from the phone: `shutdown /s`; notifications: a balloon in the notification area.
- `--ollama-permission` is Linux-only: it explains why it is not needed.
- `uninstall.ps1` removes the Startup files and the `VABS` tasks.

- Desktop app: `install.ps1` puts «V.A.B.S» in the Start menu; the window is Edge/Chrome in app mode (native pywebview + WebView2 window as an optional fallback, with hashes). It checks integrity and diagnostics at launch and shows them in the window. **On a real Windows PC only opening it was tested.**

## 7. Where things are

| What | Where |
|---|---|
| Code, `.venv`, `.env`, `logs\` | the folder you cloned |
| Chats, memory, settings, vault (if you put it there) | `%LOCALAPPDATA%\vabs` |
| Notes (Obsidian vault) | `%USERPROFILE%\vabs-vault` |
| Start at login (only with `-Autostart`) | `V.A.B.S.cmd` in your Startup folder |

## 8. Update

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update
```

It stops without changing anything if you have local changes or the update is not a fast-forward.

## 9. Uninstall

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData
```

The first removes `.venv`, `logs` and the start at login; the second also `%LOCALAPPDATA%\vabs` after a confirmation.
Close V.A.B.S first. `.env`, the code folder and `%USERPROFILE%\vabs-vault` are never deleted: remove them yourself.

## 10. Problems

The installer's own messages are in Italian; V.A.B.S itself follows your interface language.

| Message | What to do |
|---|---|
| `serve Python 3.10-3.13 x64` | install 64-bit Python 3.10–3.13 from python.org, open a new PowerShell |
| hash or "requirements.lock" errors from pip | you are probably on Python 3.14 or 32-bit Python: use 3.10–3.13 64-bit |
| `Git Bash non trovato` | install Git for Windows; the WSL `bash.exe` is never used |
| `not needed on Windows` | `--ollama-permission` exists only on Linux (section 6) |
| uninstall cannot remove `.venv` | V.A.B.S is still open: close it and run the uninstaller again |
| PowerShell refuses to run the script | use the exact `powershell -ExecutionPolicy Bypass -File ...` command shown above |

## 11. Data that leaves your PC

Every request to Groq, Gemini, OpenRouter, NVIDIA or Anthropic sends the conversation (and the file excerpts needed
for it) to that company, under its terms; see [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md), section "AI provider
terms". Keys and `.env` values are removed from what is sent. Only Ollama models answer without sending anything.
