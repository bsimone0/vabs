# Installation

**Language:** English · [Italiano](../it/INSTALLAZIONE.md)

Platforms and limits: [PLATFORMS.md](PLATFORMS.md). The program's messages are in English (default) or Italian (
`/language en|it` in the chat, Italian name `/lingua it|en`, or `VABS_LANG=en|it`); commands and options have English and Italian names (for example
`--diagnostics` = `--diagnostica`, `--checks` = `--controlli`). Translation of terms: [GLOSSARY.md](../GLOSSARY.md).

## Linux (Debian, Ubuntu and derivatives) — recommended

```bash
git clone https://github.com/<utente>/vabs.git
cd vabs
./setup.sh
```

`<utente>` is the GitHub account that hosts the copy you are cloning.

`setup.sh`:
1. installs the system packages with `apt`: `python3`, `python3-venv`, `python3-pip`, `git`, `ripgrep`, `curl`,
   `ca-certificates`, `bubblewrap` and `passt` (command sandbox and its network);
2. creates `.venv`, brings pip to the pinned version (with its SHA-256) and installs the dependencies from
   `requirements.lock` with `pip --require-hashes` (tested versions, verified SHA-256 hashes). **No fallback without
   hashes**: if the lock cannot be installed (for example Python outside 3.10–3.13) it stops and says what to do: use
   Python 3.10–3.13 or regenerate the lock with `./aggiorna_lock.sh` (requires `uv`);
3. creates `.env` from `.env.example` with permissions 600.

Other distributions: install the same packages by hand (similar names), then

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
cp .env.example .env && chmod 600 .env
```

Then paste at least one free key into `.env` (see the README, section "Free API keys") and check:

```bash
./vabs.sh --diagnostica          # chiavi, provider, isolamento, hardware (--live: prova anche i provider)
./vabs.sh --controlli            # gli stessi controlli d'integrità di ogni avvio
```

`--diagnostica` checks keys, providers, isolation and hardware (`--live` also tests the providers); `--controlli` runs
the same integrity checks as at every start. The comments in `.env.example` are in Italian.

### Voice (optional, fully offline) — requires Python 3.11 or newer

```bash
./setup_voice.sh                 # faster-whisper + Vosk da requirements-voice.lock, modello scaricato una volta
```

It installs faster-whisper + Vosk from `requirements-voice.lock`; the model is downloaded once.

With Python 3.10 the base program works normally, but voice on the PC is not available: `setup_voice.sh` stops before
installing anything, `/voice` and `--wake on` explain the reason and the diagnostics report it. The voice lock exists
only for 3.11+ because on 3.10 it would need `filelock` 4.1.0, with known vulnerabilities fixed only for 3.11+. To use
voice, recreate `.venv` with Python 3.11+ (`rm -rf .venv && ./setup.sh`). Here too, no fallback without hashes.
The voice of the phone app (speech recognition in the browser, Piper synthesis) is part of the base program.

The voice wake-up ("agent wake up"; «agente svegliati» in Italian) uses Vosk and a small model of the interface language,
downloaded on first use with its SHA-256 fingerprint checked. The spoken voices (Piper) follow the interface language too.

### Desktop icon and services

- `./setup_desktop.sh` creates the desktop launcher.
- `./vabs.sh --web-setup` installs the systemd user service of the web app (it works in `~/progetti`) and configures
  Tailscale. No service starts at boot unless you ask for it.

## Portable USB stick (experimental)

Prepare, on a Linux PC, a USB stick that installs V.A.B.S into a temporary folder of the computer you plug it into:

```bash
.venv/bin/python portable/build_usb.py /percorso/della/chiavetta          # chiavetta personale (--no-mac per risparmiare spazio)
./vabs.sh --vault-create /percorso/della/chiavetta/vabs-usb/chiavi.vault   # chiavi cifrate con una password
```

`/percorso/della/chiavetta` is the path of the stick (`--no-mac` saves space); the last command stores
the keys encrypted with a password.

The stick receives: the app (only the files tracked by git, never `.env` or personal data), the Python packages for
Linux x86_64/aarch64, Windows x64, macOS arm64/x86_64 and Python 3.10–3.13 (downloaded from the lock with verified
hashes). Claude Code never goes on the stick (it is not redistributable): on the host computer it is used only if it
is already installed. Without options the stick is **personal** (`SOLO-USO-PERSONALE.txt`: it may hold the vault,
encrypted keys and your PC's fingerprint, and it carries piper-tts without its source): do not give it to other
people. The stick for other people (`--per-terzi`) is **suspended** pending legal review (definitive correspondence
between the piper-tts wheels and the sources, the stick as a physical product, overall assessment): `--per-terzi` and
`--sorgenti` exit with code 5 without writing anything. The code that prepares `sorgenti-gpl/` stays for a future
reactivation. Start: `avvia.sh`
(Linux), `avvia.bat` (Windows), `avvia.command` (macOS). Before building you can check that the lock works for all
platforms: `.venv/bin/python portable/build_usb.py --verifica-lock`. The stick does not carry voice on the PC.
Instructions on the stick: `LEGGIMI.txt` (Italian) and `README-EN.txt` (English).

#### Integrity checks of the USB stick

- **The stick's pip** (needed on PCs without `python3-venv`): version and SHA-256 pinned in `portable/start.py`.
  The build downloads it with `--require-hashes`; at start the file is copied to the temporary folder and the copy is
  checked again before running it. Different hash or pip of another version: the installation stops with an error and
  the file is not run. Remedy: rebuild the stick.
- **Only packages with hashes**: only `requirements.lock` is installed with `--require-hashes` (first from the stick's
  packages, with `--online` also from the internet). If the lock is missing or cannot be installed on that computer,
  the start stops and explains what to do (Python 3.10–3.13, `--online`, or rebuild the stick with an updated lock).
  There is no fallback without hashes, neither automatic nor manual. The build also stops if `requirements.lock` is
  missing.
- **Manifest** `vabs-usb/MANIFESTO.sha256` (`sha256sum` format), written at the end of the build: it lists all the
  distributed files. Before installing, `start.py` reports **missing**, **modified** or **unexpected** files and does
  not start anything. Outside the manifest, because they change during use or are already verified in another way:
  `vault/` (long-term memory), `chiavi.vault`, `wheels/` (protected by the lock's hashes), `__pycache__`, the
  `._*`/`.DS_Store` files added by macOS. On old personal sticks that still have `claude/`, the program is checked
  against the manifest again when it is started.
- **Limits of the manifest**: it detects incomplete copies, damaged files and changes to the application's files. It
  does not protect against someone who can modify both the program (`start.py`) and the manifest, because the check
  runs on the same stick: it is not a signature. A stick created with an earlier version (without a manifest) must be
  rebuilt for use on other PCs; on the main PC it still starts the installed V.A.B.S.

## Updating

```bash
git pull
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
./vabs.sh --controlli
```

## Useful settings (in `.env`)

| Variable | Effect |
|---|---|
| `VABS_SANDBOX_MEM` / `VABS_SANDBOX_TASKS` | maximum memory (default `3G`) and processes (`512`) per command in the sandbox |
| `VABS_SANDBOX_LIMITS=off` | removes the resource limits |
| `VABS_SANDBOX_HOME_ALLOW="a:b"` | makes other paths of the home visible, read-only |
| `VABS_SANDBOX_ENV_ALLOW="NOME:ALTRO"` | lets other environment variables in (never those with secret-like names) |
| `VABS_TRUST_DAYS` | days of validity of a device's admin trust (default 7) |
| `VABS_LOCAL_MAX_GB` | maximum memory for a local model (default: computed from the hardware) |

## Uninstalling

Delete the project folder, `~/.local/share/vabs/`, any user services
(`systemctl --user disable --now vabs-web` and the `vabs-*` files in `~/.config/systemd/user/`) and, if you no longer
need it, `~/vabs-vault`.
