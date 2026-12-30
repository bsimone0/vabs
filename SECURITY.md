# Security and privacy

**Language:** English · [Italiano](SECURITY.it.md) · [中文](SECURITY.zh.md) · [हिन्दी](SECURITY.hi.md) · [Español](SECURITY.es.md) · [العربية](SECURITY.ar.md)

This is a translation of [SECURITY.it.md](SECURITY.it.md): if the two versions differ, the Italian version prevails.

## Reporting a vulnerability

Use GitHub's private reporting for the repository ("Security" → "Report a vulnerability"). Do not open public issues
and do not publish demonstrations until the fix is available. Include the version (commit), system, steps to reproduce
and impact. The project is maintained in spare time: no guarantee on response times. Reports in English or Italian are
welcome.

Supported versions: only the latest version of the main branch.

## What V.A.B.S protects

- **Command sandbox** (Linux with `bubblewrap` and `passt`): every command run by the agents — free models and Claude
  Code — runs in separate namespaces (mount, processes, IPC, user, network). The system is read-only; writes are allowed
  only in the working folder; `/tmp`, `/run` and `~/.cache` are private and temporary; the home is empty except for the
  project and, read-only, the development tools. No D-Bus, display or ssh-agent. On x86_64, a seccomp filter denies a
  fixed list of system calls (mount, namespace creation, kernel modules, bpf, keyrings, io_uring and similar); it is
  not a general syscall allow-list. When `systemd-run --user --scope` works, a cgroup caps memory (swap off) and the
  number of processes; CPU gets only a low relative weight (`CPUWeight`), not a hard cap. Commands also have a timeout.
  Status: `./vabs.sh --diagnostica` (line «isolamento», isolation): a protection that is not active on your PC is
  shown as a warning.
- **Network**: closed inside the sandbox; when a command needs it, it asks Yes/No and then reaches only the public
  internet (private, LAN and Tailscale ranges are blackholed inside `pasta`'s namespace, IPv4 and IPv6). Without
  `passt`, network commands run outside the sandbox only after your Yes, and the dialog says so; a sandboxed command
  that asks for the network without `passt` (e.g. `VABS_SANDBOX_NET=on`) is refused, never given the host network. The agent's web searches refuse URLs and queries that contain secrets and non-public addresses.
- **Protected files**: `.env*`, keys, `~/.ssh`, `~/.gnupg`, cloud, Claude and GitHub credentials, shell histories,
  V.A.B.S data and everything you list in `.agentignore` cannot be read by any tool (with the sandbox active, not even
  through symbolic links, globs or scripts; without it, only the text checks and the Yes/No confirmations apply). Git hooks and configuration, `.agentignore` and `.claude/` are read-only.
- **Confirmations**: destructive commands, packages, `sudo`, `git push`, paths outside the folder and deletions that
  cannot be recovered ask Yes/No; `rm -rf /`, formatting and forced pushes are blocked. Commands that must act on the
  real system run outside the sandbox **only after your Yes**, and the dialog says so.
- **Without the sandbox** (Linux without `bubblewrap`): every command that runs code asks Yes/No with the warning
  «gira SENZA isolamento» ("runs WITHOUT isolation"); Claude Code's commands are still started without the
  Claude/Anthropic credentials and other variables whose names look like secrets.
- **Windows** has no sandbox and fails closed: every shell command asks Yes/No (also in auto mode), Claude's Bash tool
  is refused, the permission bridge between Claude and V.A.B.S listens only on 127.0.0.1 with a random per-session
  secret, and keys can be kept in a vault protected by DPAPI (your Windows account). Tested on GitHub machines and partly on a real Windows 11 PC.
- **Claude Code** is started only with permissions enabled (every tool goes through V.A.B.S's rules), without reading
  the project's `.claude/` settings and never with `--dangerously-skip-permissions`. V.A.B.S never reads, stores or
  passes Claude login tokens: Claude uses your `ANTHROPIC_API_KEY` or, where enabled, the login kept by `claude` itself.
- **Web app**: listens only on 127.0.0.1 (from outside via Tailscale), server-side sessions bound to the device and
  revocable, HttpOnly/SameSite=Strict cookies, CSRF protection, Content-Security-Policy, admin password with limited
  attempts per device, time-limited trust, guests in a separate chat without access to the PC.
- **Dependencies**: installed with verified SHA-256 hashes (`requirements.lock`).

## Safe defaults (checked at every start)

The web app listens only on `127.0.0.1`; reaching it from outside needs Tailscale (`serve`) and, for the public link,
Funnel for a limited time (default 3 h, at most 24 h) that switches itself off. Guests (not trusted devices) cannot use
admin functions (power off, pairing, token, devices, notes) and only use a fixed list of models. `vabs/invarianti.py`
checks these settings when V.A.B.S starts; if one is loosened, V.A.B.S does not start. This is a regression guard, not a guarantee: it checks a few defaults and searches four files for a literal `0.0.0.0`; it does not prove the app is safe. In the terminal (TUI/CLI) AI output carries a visible «AI» label only; there is no structured machine-readable marker there (the web app adds the `X-AI-Generated` header and an `ai_generated` field), but the saved transcript of every chat, terminal included, marks each model message with `ai_generated: true`; this is a mitigation, not proof of conformity with art. 50(2): a marker in a saved file does not travel with text that is displayed, copied or shared from the terminal, and relying on the marking done by the upstream models requires checking that it is actually conformant. V.A.B.S does not itself produce content: it relays the output of third-party models chosen by the user (their providers carry their own marking duties); whoever offers V.A.B.S to third parties must assess their own role. **Do not expose the app to the
public internet permanently and do not weaken these settings**: the author's «as is» disclaimer does not cover gross
negligence.

**Desktop app.** On the computer that hosts V.A.B.S the app starts the server on `127.0.0.1` and enters with a 5-minute one-time pairing code (never the main token in the address). It enters without the admin password only because it is launched by the same operating-system user who can already read `data/web_token`: same trust, no new web endpoint. On another computer the app connects only to an https address (no credentials, no numeric IPs) and counts as a separate device channel («desktop app») with its own main device. The pairing code never appears in the browser's command line (a local 0600 page, deleted after 25 s). The native-window fallback grants the microphone only to V.A.B.S's own origin (exact scheme, host and port) and never the camera — on Linux/WebKitGTK; on macOS and Windows the engine's own permission prompt applies.

## Known limitations

- **Paid keys** (Settings → Connections): off until you allow spending, never used by guests, capped at 30 requests a day by default,
  counted before they are sent; a Claude key is capped at $5 a day instead, using the figure Claude Code reports (work in progress finishes, and
  a job you stop halfway is estimated from its tokens). The cap also applies to a key you put in `.env` by hand, unless you set `VABS_BUDGET_CLAUDE_USD_DAY`.
  V.A.B.S counts requests, not money: a single long request can cost more than many short ones, so also set a cap on the provider's site.
  Delegated work, translations and scheduled jobs use them too. Adding keys, allowing spending and confirming terms work only from the PC's own browser (address
  `127.0.0.1`, no proxy) or a real terminal; whoever can use your PC session, or an SSH tunnel to it, counts as you.
- The ChatGPT permission (`chatgpt.json`, only if you connect your subscription) is protected by file permissions, not encrypted: whoever
  can read your user's files can use your plan until you run `./vabs.sh --chatgpt logout`. The agent and sandboxed commands cannot read it.
- The sandbox is not a virtual machine: it shares the PC's kernel. The seccomp filter is written for x86_64: on other
  architectures (ARM/aarch64) the sandbox runs **without** it (namespaces and filesystem rules only), and on ARM
  the test suite runs on GitHub machines only. Windows has no full sandbox: commands run at low integrity and each one asks Yes/No (see above). macOS uses
  `sandbox-exec` only if a real self-test at startup passes. macOS has not been tried on a personal Mac yet (GitHub machines only), Windows only in part. Processes left in the background are closed, but on macOS one that detaches with `setsid` can survive. On Windows the rule files (`.agentignore`, git hooks, `.claude/`) are not read-only: a command you approve can change them.
- `view_image` sends the whole image to a free provider: an image cannot be redacted like text, so do not show it
  screenshots with keys or personal data. `.agentignore` applies, and offline only local Ollama models are used.
- `screen_control` (off by default; turned on from a terminal on the PC with `./vabs.sh --screen on`, or in Settings → Privacy from the app open on that same PC, only if it is a main device and with two taps, never from a phone or from the internet: whoever can use your unlocked PC with the app open can turn it on; used by the free models and by Claude) can click and type anywhere on your screen, so it is the riskiest tool: a web page or
  window can contain text that tries to steer the model (prompt injection). Every action asks Yes/No (even in auto mode) and the
  voice entrance and guests are denied, but the Yes/No is your protection: read what is typed. On X11 it never types or clicks in the V.A.B.S window (it cannot answer its own prompts) nor clicks on password windows, even inactive ones. A screenshot is a whole-screen image that cannot be
  redacted and goes to a vision model. Keep it off when passwords, banking or private chats are visible. macOS/Windows/Wayland: not yet tested.
  V.A.B.S recognises commands that try to turn it on, not scripts already written that do so: the sandbox stops those, because V.A.B.S's own data cannot be changed from inside it. Where there is no sandbox, every command asks Yes/No: read what you are approving.
- **Hidden instructions (prompt injection)**: a file, a web page or the output of a command can contain text that
  misleads the model. Sandbox, filter and Yes/No limit the damage, they do not prevent it: do not use `auto` on other people's projects.
  When the chat holds an attachment, a photo, a video or a web page and you did not ask for changes, in `normal` writing a file or saving a note asks Yes/No and says where it may come from (so does any command that is not read-only). A web address that you did not write, and that V.A.B.S did not find word for word in a search or a page, could carry out a piece of the chat: it asks before opening it (in `auto`
  with the usual options). These limits remain:
  - if you do ask to “create” or “fix”, in that turn V.A.B.S cannot tell your request from an order hidden in the attachment; what counts as an order is decided by a list of words, which can be wrong;
  - with only a web page (no attachments) a short path on a site already seen opens without a question; a page can prepare several links and let something out through the choice of which one is opened; the text of a search goes to the search engine;
  - project files are not treated as attachments: an instruction in someone else's source can make it write in that folder (go back with `/undo`); a command that builds the path of an attachment in pieces, with variables, is not recognised as reading one;
  - in `auto` writes do not ask; scheduled jobs and the free team work without these questions; a notification can be sent without a question;
  - the reply can always contain sentences suggested by the attachment, such as a recommendation or a website.
- **Chat is not a second sandbox**: it removes tools, it does not make the model trustworthy. A Chat has no commands and no access to your projects (checked in the code, for Claude and for the free models), but the model can
  still search the web and open pages without Yes/No (in `normal` and `auto`), read and write in `~/progetti/Chat`, read the memory notes (from other projects only what you asked it to remember, not the summaries of the work; notes are grouped by folder name, so a project called “Chat” shares them with your Chats), read your earlier Chats while Settings → Memory is on (never the Code ones; if web pages or attachments were in them, the same checks as for a page apply). Whoever speaks without the password gets no search, no summaries and no `VABS.md`, but continues the chat that is open and can ask about what is in it, including what the model has already read there; in Code the commands that only read can still see the project's files, and ask you to confirm a scheduled job, a screen action or the copy of a file to
  Documents (in `auto` the copy does not ask). A hidden instruction in a page can therefore make it answer wrongly, or put a piece of the conversation in the address it opens: keys are filtered, personal text is not.
  A scheduled job created from a Chat stays within the limits of Chat. Two things remain possible: “/” commands are typed by you and also work in a Chat (for example `/watch` and `/jobs run`), and with screen control on the model can, after your Yes, type in any window, including an open terminal.
- **Chat and Code have the same administrator**: whoever holds your unlocked phone can switch from one to the other and search both lists.
- **Inside the project there is no protection from code**: in `normal` and `auto`, commands that run code from the folder
  (`python3 -c`, `PYTHONPATH=.`, `PATH=$PATH:./bin`) start without Yes/No, because they run in the sandbox. They can read
  and change the whole project, except the protected files.
- **Rule files**: a `git` command that writes (`checkout`, `merge`, `stash`) can rewrite `CLAUDE.md` and imported files
  without Yes/No: after switching branch in someone else's project, check them again.
- **Windows**: low integrity limits writes, not reads or the network. A command you approve can read your files and send
  them out: the Yes/No is the real protection. A "low" label stays on the working folder. (a .NET
  program in there may not start; remove it with `icacls . /setintegritylevel "(OI)(CI)M"` from that folder). If you run V.A.B.S as
  administrator, a command can also delete files outside the folder: don't.
- **Remembered permissions** ("In this chat", "Always"): they cover a kind of action or that command in that folder. With
  "Run commands" off, a command can also write files. Administrator rights, network access for commands and anything leaving
  the folder are never remembered. "In this chat" lasts until you delete that chat or change mode, even if the service restarts (not in incognito).
- **Incognito**: nothing stays on the PC, but online models receive the text (unless you turn on “In incognito, only the models on this PC” in Settings → Privacy), files you ask for stay, and the chat is visible
  on other admin devices open at that moment. If the service restarts, it is lost.
- **macOS**: the ban on `open` and `osascript` can be bypassed with a copy of the program.
- **Secret filter**: known secrets are also recognised in `base64`, `base32`, hexadecimal, reversed, URL-encoded or broken over several
  lines. It does not recognise a secret transformed twice, disguised (`rot13`, separators between the characters), split into distant pieces, or shorter than 8 characters. Do not keep real keys in the project: use `.agentignore`.
- **Self-test** (`--autocollaudo`): it runs V.A.B.S's own tests outside the sandbox. Use it only on a copy you trust.
- The block on private networks over IPv6 was tried in a simulated network, not with a real router.
- Without a working `systemd-run --user --scope` there are no memory/process limits, only the timeout.
- Tested on one Linux x86_64 PC (Debian, kernel 6.12) with real bubblewrap, passt and systemd; other distributions,
  AppArmor/SELinux policies and kernels may behave differently. This is not an independent audit.
- If the working folder is the home (`--dir ~`), the home IS the project: only the known secrets and `.agentignore`
  remain covered. Work in a subfolder.
- Tools remounted read-only (e.g. `~/.local/lib`, `~/.cargo`) are fully readable.
- **Git configuration**: so that git works in the sandbox, `~/.gitconfig` and, of `~/.config/git/`, only `config`,
  `ignore` and `attributes` are mounted read-only: commands can read them (and the output can reach the model). They
  may contain name, email, aliases and other git settings.
- **Git credentials**: the sandbox hides the credential stores it recognizes: `~/.git-credentials*` and
  `~/.config/git/credentials*` (with any suffix, also under `$XDG_CONFIG_HOME`), the files named by
  `credential.helper store --file` and `cache --socket` in the global configuration, `~/.git-credential-cache/` and the
  Git Credential Manager store `~/.gcm/`, as well as `~/.netrc`, `~/.config/gh/`, `~/.ssh/` and the keyring. The
  coverage also applies with `--dir ~` and to paths added by hand with `VABS_SANDBOX_HOME_ALLOW`. A symbolic link does
  not bypass it: the real file it points to is covered, and a configuration file that is a symbolic link is not mounted.
  **Limits**: secrets written inside the configuration (for example a token in a URL or in `http.extraHeader`), helpers
  other than `store`/`cache` that save to their own paths, and a hard link to the credentials created earlier inside the
  working folder are not protected. Not every possible way of storing git credentials is covered: if you use a
  different system, check again what is readable.
- Masking of sensitive data sent to the models is based on regular expressions: it does not recognize secrets written
  in prose.
- In `auto` mode, commands whose effects stay in the folder and can be recovered with `/undo` do not ask for
  confirmation.
- Chats are saved in clear text in `~/.local/share/vabs/` (permissions 700/600).
- Voice on the PC requires Python 3.11+: on 3.10 it is not installed, so `filelock` 4.1.0 (vulnerable) never gets in.
- Installation: only packages with verified hashes (`--require-hashes`), without fallbacks; if the lock does not work
  the installation stops. pip itself is pinned with its SHA-256 (`requirements-pip.lock`, used by `setup.sh` and
  `install.ps1`). Details in [docs/en/INSTALL.md](docs/en/INSTALL.md).

No software is 100% secure: read what you confirm.

## Privacy

- **No telemetry from V.A.B.S.** It sends no data to the authors. The network connections it opens itself are: the AI
  providers you configure; DuckDuckGo and the pages requested, when the agent searches or reads the web; a connectivity
  check that opens and closes a TCP connection to 1.1.1.1, 8.8.8.8 or 9.9.9.9 without sending data; downloads at
  installation or first use (PyPI, Hugging Face for voices and the dictation model, alphacephei.com for the Vosk
  models, the Ollama registry after your confirmation). Claude Code, Ollama and Tailscale are separate programs with
  their own data practices (including any telemetry of their own), which V.A.B.S does not control.
- **To the AI providers** (Gemini, Groq, OpenRouter, …) go the chat messages and the pieces of files or output that the
  agent uses, after masking of the keys and sensitive data it recognizes. On the free tiers, some providers may use these
  texts to improve their services: read their terms and do not send other people's data.
- **To Claude Code** (if you use it) goes what V.A.B.S forwards to it, with your Anthropic account.
- **Local models** (Ollama) and **voice** (faster-whisper, Vosk, Piper) run on the PC: the audio does not leave it.
- **Phone notifications**: they go through the browser's push service (Google, Mozilla, Apple), end-to-end encrypted.
- **Web app**: traffic goes through your Tailscale network; the public link (Tailscale Funnel) is optional and
  time-limited, and new devices stay pending until you approve them.
- **Local data**: keys in `.env` (600), chats and settings in `~/.local/share/vabs/`, logs in `logs/`, notes in
  `~/vabs-vault`, private snapshots for «annulla» ("undo"). `.env` and `logs/` are excluded from git. `VABS.md` (project
  memory, with the chat summaries) is created in the working folder: add it to your project's `.gitignore` if you do
  not want to share it. To delete everything, just remove these folders and files.
- **GDPR and similar laws**: V.A.B.S does not claim compliance with any law or standard. This section describes what
  the software does technically; whether and how data-protection obligations apply (for example if you process other
  people's personal data, or let guests use the web app) depends on your situation and may need professional advice.
