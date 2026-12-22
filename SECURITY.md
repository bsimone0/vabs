# Security and privacy

**Language:** English · [Italiano](SECURITY.it.md)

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
  secret, and keys can be kept in a vault protected by DPAPI (your Windows account). Tested only by simulation.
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

- The sandbox is not a virtual machine: it shares the PC's kernel. The seccomp filter is written for x86_64: on other
  architectures (ARM/aarch64) the sandbox runs **without** it (namespaces and filesystem rules only), and this has not
  been tested on real ARM hardware. Windows has no full sandbox: commands run at low integrity and each one asks Yes/No (see above). macOS uses
  `sandbox-exec` only if a real self-test at startup passes. Neither is tested on a real machine yet. On macOS and Windows a process that a command leaves running in the background survives the command (on Linux it is killed). On Windows the rule files (`.agentignore`, git hooks, `.claude/`) are not read-only: a command you approve can change them.
- `view_image` sends the whole image to a free provider: an image cannot be redacted like text, so do not show it
  screenshots with keys or personal data. `.agentignore` applies, and offline only local Ollama models are used.
- `screen_control` (off by default, `/schermo on` from the PC only) can click and type anywhere on your screen, so it is the riskiest tool: a web page or
  window can contain text that tries to steer the model (prompt injection). Every action asks Yes/No (even in auto mode) and the
  voice entrance and guests are denied, but the Yes/No is your protection: read what is typed. A screenshot is a whole-screen image that cannot be
  redacted and goes to a vision model. Keep it off when passwords, banking or private chats are visible. macOS/Windows/Wayland: not yet tested.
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
- In `auto` mode, commands whose effects stay in the folder and can be recovered with «annulla» ("undo") do not ask for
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
