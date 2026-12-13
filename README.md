# V.A.B.S — a free, lightweight AI agent for the terminal

**Language:** English · [Italiano](README.it.md)

V.A.B.S is a coding and PC-management assistant that runs **on your computer** and uses **free AI models**
(Gemini, Groq, OpenRouter, …), with **optional Claude Code** as a low-usage "brain". It reads and edits files,
runs commands with your permission, searches the web, and can also be controlled from your phone or another PC.

![V.A.B.S finds and fixes a bug with a free model (Gemini); recorded with the Italian interface](docs/demo.gif)

> Status: works on **Linux** (Debian/Ubuntu and derivatives). Windows and macOS only in USB-stick mode, **experimental
> and never tested on real machines**. Details in [docs/en/PLATFORMS.md](docs/en/PLATFORMS.md).

> **Interface language:** English by default, or Italian. Switch with `/language it` (back with `/language en`; Italian
> name `/lingua it`) in the chat, or with `VABS_LANG=it`. The switch changes everything: texts, spoken voice, wake phrase,
> dictation and Claude's replies. Commands and options have English names (`/undo`, `/key`, `--diagnostics`…);
> the Italian ones keep working.

## What it does

- **Terminal chat** (classic interface or windowed `--tui`) that works in the folder where you open it.
- **Free only**: rotates between several providers and models and moves to the next one when a quota runs out; a check
  blocks anything that costs money.
- **Security**: commands isolated in a sandbox (Linux), keys never sent to the models, Yes/No confirmations for anything
  risky, every change can be undone (`annulla`). See [SECURITY.md](SECURITY.md).
- **Optional local models** (Ollama): V.A.B.S measures RAM, cores and GPU and only suggests models that fit.
- **Control from your phone / other PCs** (web app via Tailscale), notifications, offline voice commands.
- **Scheduled jobs** (systemd), project memory, notes in an Obsidian vault.

## Claude Code with far fewer tokens

If you already have **Claude Code** with your own subscription, V.A.B.S uses it as the "brain" but makes it consume
**much less** of your plan's quota:

- **Automatic routing**: questions, searches, reading and summarizing files go to the free models; Claude only gets what
  really needs it, with the smallest suitable model (Haiku → Sonnet → Opus).
- **Delegation**: Claude does not read whole files or long logs; it asks the free "team" and only receives the summary.
- **Quota under control**: close to the plan's limit, V.A.B.S switches to the free models by itself.

In our own test on 5 programming tasks (same quality), V.A.B.S used about **8 times less** than Claude Code used
directly. It is a small, indicative test: real savings depend on the tasks. Without Claude Code, V.A.B.S still works,
only with the free models.

V.A.B.S starts the **official, unmodified** `claude` program with **your** access (Anthropic login or your own token
created with `claude setup-token`, which stays encrypted on your devices) and does not collect your credentials or send
them to anyone. It is meant for **personal use**: guests of the web app only use the free models. To offer V.A.B.S to
other people or as a service, use an Anthropic API key, not the subscription.

## Quick start

Requirements: Linux, Python 3.10–3.13 (3.11+ recommended; voice on the PC requires 3.11+), `git`, `bubblewrap` and
`passt` for isolation, at least one free key (Gemini recommended). 4 GB of RAM is enough without local models.

```bash
git clone https://github.com/<utente>/vabs.git
cd vabs
./setup.sh                 # pacchetti di sistema + .venv + dipendenze con hash verificati (requirements.lock)
nano .env                  # incolla le TUE chiavi (il file è creato da setup.sh con permessi 600)
./vabs.sh --diagnostica    # controlla chiavi, provider, isolamento e hardware
./vabs.sh                  # avvio
```

Line by line: `<utente>` is the GitHub account that hosts the copy you are cloning; `setup.sh` installs the system
packages, creates `.venv` and installs the dependencies with verified hashes (`requirements.lock`); paste **your** keys
into `.env` (created by `setup.sh` with permissions 600); `--diagnostica` checks keys, providers, isolation and hardware;
the last line starts V.A.B.S. Every command and option also works with its Italian name (`--diagnostics` = `--diagnostica`).

Full guide, voice, USB stick and updates: [docs/en/INSTALL.md](docs/en/INSTALL.md).

## Free API keys

| Provider | Where to get it | Variable in `.env` |
|---|---|---|
| Google Gemini (recommended) | https://aistudio.google.com/apikey | `GEMINI_API_KEY` |
| Groq | https://console.groq.com/keys | `GROQ_API_KEY` |
| OpenRouter (`:free` models) | https://openrouter.ai/settings/keys | `OPENROUTER_API_KEY` |
| NVIDIA (optional) | https://build.nvidia.com/ | `NVIDIA_API_KEY` |

You can also add keys from the chat with `/chiave`.

## Usage

```bash
./vabs.sh                       # chat nella cartella corrente
./vabs.sh --tui                 # interfaccia a finestre
./vabs.sh --mode strict         # chiede conferma per ogni azione che non sia lettura
./vabs.sh -p "spiegami main.py" # una domanda sola e poi esce
./vabs.sh --resume              # riprende l'ultima chat
./vabs.sh --controlli           # controlli d'integrità fatti a ogni avvio
```

In order: chat in the current folder; windowed interface; ask for confirmation for every action that is not a read;
a single question, then exit; resume the
last chat; the integrity checks done at every start.

In the chat: `/help` lists the commands, `annulla` ("undo") reverts the last change, `/clear` opens a new chat.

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
   starts the system service `ollama.service` instead (password-less only after `./vabs.sh --ollama-permesso`).
   If an Ollama server is already running, V.A.B.S uses it and never stops it. Requirements: the `ollama` command
   in `PATH`, the model already downloaded; nothing is changed in the Ollama installation or its service.
   `VABS_OLLAMA_AVVIO=utente|sistema` forces one of the two ways, `VABS_OLLAMA_AUTOSTART=off` disables the start.
6. Diagnosis: `./vabs.sh --controlli` shows the `locali` line. «attivo ma senza il modello qwen2.5:1.5b» with the
   model in `~/.ollama/models` means the running server is the system service (which uses `/usr/share/ollama`):
   stop it (`sudo systemctl stop ollama`) and reopen V.A.B.S. «porta 11434 è occupata» means another program holds
   the port (`ss -ltnp | grep 11434`). Offline test: `VABS_OFFLINE=1 ./vabs.sh -p "..."` answers with
   `ollama/qwen2.5:1.5b`. Tested only on Linux with Ollama 0.40.21.

### Control from your phone or another PC (optional)

```bash
./vabs.sh --web-setup          # servizio web + Tailscale (solo i tuoi dispositivi), QR di collegamento usa-e-getta
./vabs.sh --admin-password     # password per i comandi da amministratore
./vabs.sh --dispositivi        # elenco dei dispositivi, fiducia, blocchi
```

In order: web service + Tailscale (your devices only) and a one-time pairing QR code; password for administrator
commands; list of devices, trust and blocks.

Open the link on your phone (with Tailscale installed and the same account). Every new device joins as a guest until you
approve it from the main device or from the PC.

### Scheduled jobs

```bash
./vabs.sh --job-add spazio --schedule "daily 09:00" --job-prompt "controlla lo spazio su disco e avvisami se è sotto il 10%"
./vabs.sh --jobs
```

The prompt can be written in English too ("check the disk space and warn me if it is below 10%"); `--jobs` lists the jobs.

## Where the data lives

Everything stays on your PC: keys in `.env`, chats and settings in `~/.local/share/vabs/`, logs in `logs/`, notes in
`~/vabs-vault`, project memory in `VABS.md` in the working folder (exclude it from your git if you do not want to share
it). What is sent to the providers: [SECURITY.md](SECURITY.md#privacy).

## Configuration

Keys go in `.env` (section above, or `/chiave` in the chat). Other settings (sandbox limits, device trust, local model
memory): "Useful settings" table in [docs/en/INSTALL.md](docs/en/INSTALL.md). The rules you give Claude in `CLAUDE.md`
(global and per project) also apply to V.A.B.S.

## Known limitations

- Tested on a real computer only on **Linux x86_64** (Debian 13, Python 3.13). Windows, macOS and Linux aarch64: package
  resolution only, no test on real hardware ([docs/en/PLATFORMS.md](docs/en/PLATFORMS.md)).
- **Voice follows the interface language**: in English the Piper voices `en_US-ljspeech-medium` and
  `en_US-norman-medium` (public domain), the Vosk English model and the wake phrase "agent wake up"; with `/lingua it`
  the Italian ones (Paola, Riccardo, «agente svegliati»). Voices and models are downloaded on first use, with SHA-256
  fingerprints checked. The free models reply in the language you write in.
- The command sandbox exists only on Linux; voice on the PC requires Python 3.11+.
- Security and privacy limits: [SECURITY.md](SECURITY.md#known-limitations).

## Documentation

| Document | English | Italiano |
|---|---|---|
| Overview | this file | [README.it.md](README.it.md) |
| Complete guide (HTML page) | [docs/guide.html](docs/guide.html) | [docs/guida.html](docs/guida.html) |
| Installation, USB stick, settings | [docs/en/INSTALL.md](docs/en/INSTALL.md) | [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md) |
| Platforms and limits | [docs/en/PLATFORMS.md](docs/en/PLATFORMS.md) | [docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md) |
| Security and privacy | [SECURITY.md](SECURITY.md) | [SECURITY.it.md](SECURITY.it.md) |
| Contributing | [CONTRIBUTING.md](CONTRIBUTING.md) | [CONTRIBUTING.it.md](CONTRIBUTING.it.md) |
| Changes | [CHANGELOG.md](CHANGELOG.md) | [CHANGELOG.it.md](CHANGELOG.it.md) |
| Third-party licenses | [docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md) | [docs/it/LICENZE-TERZE-PARTI.md](docs/it/LICENZE-TERZE-PARTI.md) |
| IT/EN glossary | [docs/GLOSSARY.md](docs/GLOSSARY.md) | [docs/GLOSSARY.md](docs/GLOSSARY.md) |

The documents are written in Italian and translated into English: if the two versions differ, the Italian version
prevails. The license is the official English text of the GNU GPL in [LICENSE](LICENSE), which is not translated.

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
the AI models decide to do. The authors are not liable for damage, data loss, costs, violations of the providers' terms
or unlawful use. Use it only on computers and accounts that are yours or that you have permission to use, always review
the confirmation requests and keep backups of your data. The project is not affiliated with or endorsed by Google, Groq,
OpenRouter, Anthropic, Ollama or Tailscale; their services are subject to their own terms and free-tier limits.

By using V.A.B.S you accept the terms of use of every provider you configure (including minimum age and permitted uses).
On the free tiers, some providers may use the texts you send to improve their services: **do not send other people's
personal data** or confidential information.

## License

Copyright © 2026 bsimone0 (original author) and the V.A.B.S contributors.

Distributed under the [GNU GPL v3.0 or later](LICENSE): you may use, modify and redistribute it free of charge, but any
modified version you share must remain **open source under the same license**, **keep this copyright notice** and state
that it has been modified. The program is provided without any warranty. This summary is for convenience only: the
binding terms are those of [LICENSE](LICENSE).
The skills in `vabs/claude_plugin/` come from the superpowers project (MIT, © Jesse Vincent, see
`vabs/claude_plugin/LICENSE-superpowers`). Dependency licenses:
[docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md).
Google, Gemini, Groq, OpenRouter, Anthropic, Claude, Ollama and Tailscale are trademarks of their respective owners and
are mentioned only to indicate which services V.A.B.S works with.
