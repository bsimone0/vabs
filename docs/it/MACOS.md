# V.A.B.S su macOS: guida passo per passo

**Lingua / Language:** Italiano · [English](../en/MACOS.md)

> **Stato: mai provato a mano su un Mac vero.** I test automatici girano sui Mac di GitHub.

## 1. Cosa serve

| Cosa | Obbligatorio? | Note |
|---|---|---|
| macOS 14 o successivo su **Apple Silicon** (M1 o più recente) | sì | sui Mac Intel alcuni pacchetti bloccati non hanno una versione pronta |
| [Homebrew](https://brew.sh) | sì | `setup.sh` lo usa per installare Python 3.13, git e ripgrep |
| Almeno una chiave API gratuita | sì, salvo se usi solo Ollama | Groq, OpenRouter, Gemini o NVIDIA |
| Claude Code | facoltativo | Claude come cervello |
| Ollama per macOS | facoltativo | modelli locali |
| Diritti di amministratore | **no** | tutto si installa nella cartella del progetto e nella tua home |

## 2. Installazione

Il modo più semplice, nel **Terminale**: un file solo che prima chiede, scarica V.A.B.S nella cartella `vabs` della tua home e lancia `setup.sh`. Si rilancia per aggiornare.

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

Oppure a mano. Apri il **Terminale** nella cartella dove vuoi V.A.B.S:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

`setup.sh` su macOS:
1. installa `python@3.13`, `git` e `ripgrep` con Homebrew (`--no-apt` salta questo passo);
2. crea `.venv` e installa le dipendenze da `requirements.lock` **solo con hash SHA-256 verificati**;
3. crea `.env` da `.env.example` con permessi 600.

## 3. Chiavi e controllo

Incolla almeno una chiave gratuita in `.env` (README, sezione «Chiavi API gratuite»), poi:

```bash
./vabs.sh --diagnostica
./vabs.sh --controlli
./vabs.sh
```

## 4. Sicurezza su macOS: cosa cambia rispetto a Linux

- **Gabbia dei comandi con `sandbox-exec`** (incluso in macOS): la tua home è nascosta tranne il progetto e gli
  strumenti di sviluppo, si scrive solo nella cartella del progetto e nelle cartelle temporanee, `.git` lo cambia solo
  `git`, i file di `.agentignore` sono coperti, niente rete se non confermi il comando.
- Si accende **solo se una prova vera all'avvio riesce** (deve poter scrivere nel progetto e NON deve leggere un file di
  prova nella tua home né scrivere fuori). Se la prova fallisce non c'è gabbia e **ogni** comando della shell chiede
  Sì/No. `./vabs.sh --diagnostica` ti dice in quale caso sei.
- Mancano rispetto a Linux: i limiti di RAM/processi e, quando un comando confermato ha la rete, la separazione tra
  internet e rete di casa.

## 5. Stesse funzioni di Linux, con launchd

Lavori programmati, servizio dell'app web e avvio all'accesso sono agenti launchd in
`~/Library/LaunchAgents` (`com.vabs.*`, senza sudo); il collegamento sul desktop è `~/Desktop/V.A.B.S.command`. Un lavoro
saltato col Mac in stop parte al risveglio. Voce: `./setup_voice.sh` (installa ffmpeg con Homebrew; la prima volta macOS
chiede il permesso al microfono). La parola di sveglia vocale (`./vabs.sh --wake on`, dopo `./setup_voice.sh`) usa Vosk 0.3.44, l'ultima versione con il pacchetto macOS, e ffmpeg per il microfono: non ancora provata su un Mac vero. Se non funziona, usa il pulsante PARLA nell'app o il gesto/tasto di sistema. L'app web resta accesa dall'accesso a bassa priorità (su Linux è una porta in attesa).
Gli orari `cal:<…>` e `--ollama-permission` esistono solo su Linux. **Non ancora provato.**

App desktop: `python main.py --app-installa` crea `~/Applications/V.A.B.S.app` in locale (niente scaricato, quindi nessun avviso di Gatekeeper); la finestra è, di serie, una finestra nativa pywebview/WKWebView (installazione opzionale con hash, `requirements-app.lock`); senza, Chrome/Chromium/Edge in modalità app; poi il browser predefinito (`VABS_APP_ENGINE` ne forza uno). **Non ancora provata su un vero Mac.**

## 6. Aggiornare

```bash
git pull --ff-only
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
```

Per disinstallare, cancella la cartella del progetto e la cartella dei dati `~/.local/share/vabs`.
