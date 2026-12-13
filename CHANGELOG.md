# Changelog

**Language:** English · [Italiano](CHANGELOG.it.md)

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions: [SemVer](https://semver.org/)
(before 1.0, every minor version may change behavior).

## [Unreleased]

### Added
- **English interface.** Messages, menus, command help, confirmations, the TUI and the web app are in English or
  Italian. English is the default; switch with `/language en|it` (Italian name `/lingua it|en`; remembered for the next starts) or
  `VABS_LANG=en|it`. The switch changes everything, voice included. Commands and options have English names next to the Italian ones, which keep working (`/undo`,
  `/key`, `/notes`, `/diagnostics`, `/repair`, `/brain`, `/selftest`; `--diagnostics`, `--checks`, `--selftest`…).
  Phrases recognized without models also in English: "undo the last change", "remember that…", "what is 7 times 8?",
  "what time is it?", "what day is it today?". With English, Claude replies in English.
- **Contributing on GitHub**: issue forms for bugs and requests (with a reminder never to paste keys), a pull request
  checklist, Discussions for questions and ideas.
- **English voices**: Piper `en_US-ljspeech-medium` (female) and `en_US-norman-medium` (male), both public domain,
  the Vosk English model and the wake phrase "agent wake up". Voices and models are downloaded from a pinned revision
  with SHA-256 fingerprints checked; a different file is rejected.

### Security
- **Sandbox (security review).** A network-enabled sandboxed command no longer survives when its launcher is killed (for
  example by Claude Code's timeout): `pasta` and the outer `bubblewrap` lose the parent-death signal when they enter a
  user namespace, so a small watcher now kills them. A sandboxed command that asks for the network when `passt` is
  missing is refused instead of getting the host network. On non-x86_64 CPUs the sandbox runs without the x86_64-only
  seccomp filter (before: every command failed) and says so. Without `bubblewrap`, Claude Code's commands no longer
  inherit the Claude/Anthropic credentials. Diagnostics warn when seccomp, cgroup limits or network isolation are not
  active; CPU is described as a relative weight, not a cap.

### Fixed
- **Reply language of the free models.** With the English interface only Claude was told to reply in English; the free
  models' instructions preferred Italian, so they could answer in Italian. Now every model that replies to you gets the
  interface language (`VABS_LANG`, `/language` or `/lingua`, default English) at the end of its instructions. Two status lines that
  stayed in Italian in the English interface (a tool summary and the new-free-models notice) are now translated.

### Documentation
- Clearer README opening, "Why V.A.B.S" and "Who it is for" sections, copy-paste quick start with the real clone URL
  (`https://github.com/bsimone0/vabs.git`), precise description of the free-tier checks, and an English demo recorded
  from a real run (`docs/demo-en.gif`).

### Notes
- The web catalog is sent as data, not as a script: the page's Content-Security-Policy is unchanged.

## [0.3.0] — 2026-12-12

### Added
- **Third-party skills, installed with checks** (`/skill`): a skill in the open Agent Skills format (a folder with
  `SKILL.md`) from a local folder or an `https` repository on github.com, gitlab.com or codeberg.org
  (`/skill installa github:OWNER/REPO/path@REF`). Git runs without the user's configuration (no credentials sent), no
  hooks, submodules or LFS, and fetches only the chosen folder. Only text files within size limits; no symlinks,
  hidden or binary files. Rejected outright for hidden/bidi characters, prompt-injection phrases, reading SSH keys or
  credentials, `curl | sh`, remote shells, destructive deletes; warnings (sudo, sending data, `.env`, scripts,
  `allowed-tools`) are shown before the yes/no. Stored with a SHA-256 manifest: if any file changes, the skill is no
  longer used. Claude receives it wrapped and marked as third-party; any command touching `skills/terzi` asks yes/no;
  a user's own skill with the same name always wins. `/skill togli NAME` removes it.
- **Skills learn from outcomes**: a passed or failed automatic check, or an «annulla» (undo), after a turn that used
  skills counts as good or bad; a bad outcome unlearns the words of that message and a skill that often fails weighs
  half when choosing.
- **Adaptive provider order**: the router remembers the outcomes of the last 2 hours (timings and results only); a
  provider that often fails (rate limits excluded) goes last, and short requests start from the fastest. It never
  adds a provider outside the configured order. `VABS_ROUTER_ADAPT=off` keeps the fixed order. The 📊 panel shows the
  latency of each provider.

### Fixed
- **Ollama did not see the models of the user**: V.A.B.S started the system service `ollama.service`, which runs as
  the `ollama` user with the store in `/usr/share/ollama`, so a model downloaded with `ollama pull` into
  `~/.ollama/models` (e.g. `qwen2.5:1.5b`) was missing. Now, if the user store holds models, V.A.B.S starts its own
  `ollama serve` as the user with `OLLAMA_MODELS` set to that store, reuses a server that is already running, never
  starts a second one on a busy port, and stops only the process it started (also if V.A.B.S is killed). The
  integrity check says when the running server lacks the configured model and what to do.

### Changed
- **Default local model `qwen2.5:1.5b`** (Apache-2.0, ~1.4 GB of RAM) instead of `qwen2.5:3b`. The 3B models stay
  selectable, but `qwen2.5:3b` and `qwen2.5-coder:3b` are under the Qwen Research License (research or evaluation
  only): the local model report and the download say so. Before using it offline, download the default model:
  `ollama pull qwen2.5:1.5b`.
- **USB stick without Claude Code**: `portable/build_usb.py` no longer copies or downloads it (it is not
  redistributable); `--no-claude` is no longer needed. A stick built without options is personal and says so in
  `SOLO-USO-PERSONALE.txt`.
- **Stick for other people suspended** (`--per-terzi`, `--sorgenti`): pending legal review it exits with code 5
  without writing anything; there is no option or variable to bypass it. The code that prepares the GPL
  Corresponding Source in `sorgenti-gpl/` (piper-tts 1.9.0 sdist and tag, espeak-ng at the commit pinned by piper,
  licenses, `MAPPA-SORGENTI.txt`, `SHA256SUMS`) stays, tested, for a future reactivation.
- **New icon** `assets/vabs.svg`, drawn in the repository with geometric shapes only (the previous one had
  undocumented provenance).

### Documentation
- **English documentation**: `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `docs/en/` and the HTML
  guide `docs/guide.html` are in English; the Italian versions are `README.it.md`, `SECURITY.it.md`,
  `CONTRIBUTING.it.md`, `CHANGELOG.it.md`, `docs/it/` and `docs/guida.html`, with a language switch at the top of every
  page and an IT/EN glossary (`docs/GLOSSARY.md`). The program's interface remains in Italian.

### Security
- **Tighter command sandbox** (Linux, bubblewrap): processes, network, `/tmp`, `/run` and `~/.cache` separated from the
  PC; no access to D-Bus, X11/Wayland, ssh-agent (closed the sandbox escape through `systemd-run --user`).
- **Private home** in the sandbox: commands only see the project and, read-only, the development tools
  (`~/.local/bin`, `~/.cargo`, `~/.nvm`, …); documents, vault, credentials and configurations do not exist for them.
- **Network only on request**: closed by default; a command that needs it asks Yes/No and then reaches only the public
  internet (LAN, tailnet and the PC itself remain unreachable).
- **Resource and syscall limits**: seccomp filter (keyctl, bpf, mount, new namespaces, io_uring…), 3 GB of memory,
  512 processes, low-priority CPU per command (adjustable, see `docs/en/INSTALL.md`).
- **Cleaned environment**: only an allowlist of variables enters the sandbox; tokens and keys stay out.
- **Protected files**: git hooks and configuration, `.agentignore`, `.claude/`, `.vscode/`, `.envrc` read-only;
  secret rules apply with any capitalization (`.ENV`, `KEY.PEM`), also on case-insensitive filesystems.
- **Claude Code**: the "read-only" commands it used to approve by itself now also go through V.A.B.S's rules.
- **Git credentials hidden in the sandbox**: `~/.git-credentials*`, `~/.config/git/credentials*` (also under
  `$XDG_CONFIG_HOME`), the files of `credential.helper store --file` / `cache --socket`, `~/.git-credential-cache/` and
  `~/.gcm/`; of `~/.config/git/` only `config`, `ignore` and `attributes` get in. Limits in [SECURITY.md](SECURITY.md).
- **Web app**: server-side sessions bound to the device and truly revocable (logout, block, password or token change);
  time-limited trust (7 days) for admin commands; new devices "pending" with the public link; only the main device or
  the PC manage the others; Content-Security-Policy with hashes, `X-Frame-Options: DENY`, `Permissions-Policy`,
  `Referrer-Policy`; one-time pairing QR codes and links (without tokens); limited admin password attempts per device;
  old device cookies are valid only once and for 14 days, with a warning.
- **Undo and confirmations**: deletions that «annulla» ("undo") cannot recover (`.git`, ignored files) always ask Yes/No.
- **No packages without hashes**: `setup.sh`, `setup_voice.sh` and the USB stick install only from the locks with
  `--require-hashes`; the automatic fallback to version ranges without hashes has been removed (if the lock does not
  work they stop and explain what to do). `setup.sh` brings pip to a pinned version with SHA-256.
- **USB stick**: pip carried on the stick with pinned version and SHA-256, verified on the copy before running it;
  `MANIFESTO.sha256` manifest of the distributed files, checked before installing (missing, modified or unexpected
  files); the `claude` program is checked again when it is started. Limits in [SECURITY.md](SECURITY.md).
- **Voice only with Python 3.11+**: on 3.10 the voice lock required `filelock` 4.1.0 (vulnerable); now
  `requirements-voice.lock` only applies from 3.11, and on 3.10 voice is not installed and the reason is explained. The
  base program still supports Python 3.10.

### Changed
- **Reproducible dependencies**: `requirements.lock` and `requirements-voice.lock` pin every package with SHA-256 hashes
  for Linux, Windows and macOS, Python 3.10–3.13; `setup.sh`, `setup_voice.sh` and the USB stick install with
  `pip --require-hashes`. The USB stick downloads the packages for each platform by evaluating the markers of the
  target computer. `./aggiorna_lock.sh` regenerates the locks; `portable/build_usb.py --verifica-lock` tests them
  everywhere.
- `vosk` (voice wake-up) is in `requirements-voice.txt` (not on macOS: no package available).
- The web service works in `~/progetti` instead of the home.
- The public distribution is generated with an atomic export: copy, customizations, personal-data check and final
  verification happen in a work folder, and the copy appears only if everything succeeded.
- Maximum memory of local models computed automatically from the hardware.

## [0.2.0] — 2026-12-09

### Security
- Command isolation with bubblewrap for the free models and for Claude Code; without bubblewrap, every command that
  runs code asks Yes/No.
- Claude Code never started without permissions (`--dangerously-skip-permissions` removed) and without reading the
  project's `.claude/` settings.
- Admin password attempts limited even in parallel; dependencies with version bounds and lock.

## [0.1.0] — 2026-12-08

- First release: terminal chat and TUI, free-provider router, FreeGuard, Claude Code as optional brain, web app via
  Tailscale, offline voice, portable USB stick, scheduled jobs, Obsidian vault.
