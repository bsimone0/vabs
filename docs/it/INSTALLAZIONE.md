# Installazione

**Lingua / Language:** Italiano · [English](../en/INSTALL.md) · [中文](../zh/INSTALL.md) · [हिन्दी](../hi/INSTALL.md) · [Español](../es/INSTALL.md) · [العربية](../ar/INSTALL.md)

Piattaforme e limiti: [PIATTAFORME.md](PIATTAFORME.md). Lingua dei messaggi: inglese (di base) o italiano, nell'app anche altre (
`/lingua it|en` nella chat, oppure `VABS_LANG=it|en`); comandi e opzioni hanno anche il nome inglese (`--diagnostics`…).

**Il modo più semplice: un file solo.** Chiede prima di cominciare, scarica V.A.B.S nella cartella `vabs` della tua home, installa quello che manca e si può rilanciare per aggiornare.

**Windows:** salva [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (tasto destro, «Salva link con nome») e fai doppio clic. Windows può avvisare che il file è sconosciuto: non è firmato. Prima puoi aprirlo col Blocco note e leggerlo.

**Linux (Debian, Ubuntu) e macOS** (con Homebrew), nel terminale:

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

Oppure passo per passo:

## Linux (Debian, Ubuntu e derivate) — consigliato

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

`setup.sh`:
1. installa con `apt` i pacchetti di sistema: `python3`, `python3-venv`, `python3-pip`, `git`, `ripgrep`, `curl`,
   `ca-certificates`, `bubblewrap` e `passt` (gabbia dei comandi e sua rete);
   in più, per la finestra nativa facoltativa dell'app desktop, `gir1.2-webkit2-4.1`, `gir1.2-gtk-3.0` e (per compilare PyGObject) `gcc`, `pkg-config`, `python3-dev`, `libcairo2-dev`, `libgirepository-2.0-dev`; se qualcosa non si installa l'app usa semplicemente Chrome/Chromium in modalità app. La parte Python è un passo a parte con hash (`requirements-app.lock`); su Windows serve WebView2 (già in Windows 10/11), su macOS niente;
2. crea `.venv`, porta pip alla versione fissata (con il suo SHA-256) e installa le dipendenze da `requirements.lock`
   con `pip --require-hashes` (versioni provate, hash SHA-256 verificati). **Nessun ripiego senza hash**: se il lock
   non si installa (per esempio Python fuori 3.10–3.13) si ferma e dice cosa fare: usare Python 3.10–3.13 oppure
   rigenerare il lock con `./aggiorna_lock.sh` (serve `uv`);
3. crea `.env` da `.env.example` con permessi 600.

Altre distribuzioni: installa a mano gli stessi pacchetti (nomi simili), poi

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
cp .env.example .env && chmod 600 .env
```

Poi incolla almeno una chiave gratuita in `.env` (vedi README, sezione «Chiavi gratuite») e controlla:

```bash
./vabs.sh --diagnostica          # chiavi, provider, isolamento, hardware (--live: prova anche i provider)
./vabs.sh --controlli            # gli stessi controlli d'integrità di ogni avvio
```

### Voce (facoltativo, tutto offline) — richiede Python 3.11 o più recente

```bash
./setup_voice.sh                 # faster-whisper + Vosk da requirements-voice.lock, modello scaricato una volta
```

Con Python 3.10 il programma base funziona normalmente, ma la voce sul PC non è disponibile: `setup_voice.sh` si ferma
prima di installare qualsiasi cosa, `/voice` e `--wake on` spiegano il motivo e la diagnostica lo segnala. Il lock voce
esiste solo per 3.11+ perché su 3.10 servirebbe `filelock` 4.1.0, con vulnerabilità note corrette solo per 3.11+. Per
usare la voce ricrea `.venv` con Python 3.11+ (`rm -rf .venv && ./setup.sh`). Anche qui nessun ripiego senza hash.
La voce dell'app sul telefono (riconoscimento nel browser, sintesi Piper) fa parte del programma base.

L'avvio vocale («agente svegliati» in italiano, «agent wake up» in inglese) usa Vosk e un modello piccolo della lingua
dell'interfaccia, scaricato al primo uso con impronta SHA-256 controllata. Anche le voci parlate (Piper) seguono la lingua.

### Icona sul desktop e servizi

- `./setup_desktop.sh` crea il lanciatore del desktop.
- `./vabs.sh --web-setup` installa il servizio utente systemd dell'app web (lavora su `~/progetti`) e configura
  Tailscale. Nessun servizio parte all'accensione se non lo chiedi.

## macOS (Apple Silicon, non ancora provato)

Passo per passo, con i limiti di sicurezza: [MACOS.md](MACOS.md). In breve, con [Homebrew](https://brew.sh) installato:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

Voce: `./setup_voice.sh` (installa ffmpeg con Homebrew). Lavori programmati, avvio all'accesso, avvio vocale e app web
usano agenti launchd in `~/Library/LaunchAgents`. Gabbia dei comandi con `sandbox-exec`, solo se una prova vera
all'avvio riesce; altrimenti ogni comando chiede Sì/No. Mac Intel: alcuni pacchetti bloccati non hanno versioni pronte.

## Windows 10/11 x64 (provato in parte)

Passo per passo, con limiti di sicurezza e problemi: [WINDOWS.md](WINDOWS.md). In breve:

Requisiti: Python 3.10–3.13 x64 da python.org (non quello del Microsoft Store) e, per lo strumento shell, Git for
Windows (porta Git Bash). Niente WSL, niente privilegi di amministratore.

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1      # -Autostart = open V.A.B.S at login (only if you want it)
notepad .env                                                # your free keys
.\vabs.cmd                                                  # or .\vabs.cmd --tui
```

`-ExecutionPolicy Bypass` vale solo per quel processo di PowerShell; la politica del sistema non cambia.
L'installatore usa solo pacchetti con hash SHA-256 verificati, restringe `.env` al tuo utente (`icacls`) ed esegue
`--diagnostica`.

Voce: aggiungi `-Voice` a `install.ps1`. Su Windows **non c'è una gabbia completa**: i comandi girano a integrità
bassa, ogni comando della shell chiede Sì/No (anche in modalità auto) e lo strumento Bash di Claude è spento. Per non tenere le chiavi in un file in chiaro usa un vault protetto dal tuo account Windows (DPAPI,
senza password): `.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi`, poi avvia con
`.\vabs.cmd --vault "$env:LOCALAPPDATA\vabs\keys.vault"` e togli le chiavi da `.env`. Differenze tra i sistemi:
[PIATTAFORME.md](PIATTAFORME.md).

## Android e iPhone

Usano entrambi il PC su cui gira V.A.B.S. **Android**: l'app web (PWA) da Chrome, oppure l'app nativa che compili tu con
`./android/build.sh` (JDK + SDK Android, niente Play Store). **iPhone**: solo l'app web, da Safari con Condividi →
Aggiungi alla schermata Home (notifiche solo con l'app installata, iOS 16.4+); nessuna app nativa; il riconoscimento
vocale nell'app web su iPhone non è verificato; non ancora provato. Vedi «Installare su ogni sistema» nella [guida](../guide.html).

## Aggiornare

```bash
./update.sh                                                   # Linux: git pull --ff-only + packages with hashes
```

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update   # Windows
```

Entrambi si fermano senza cambiare niente se hai modifiche locali o se l'aggiornamento non è un semplice avanzamento.

Su Linux il servizio dell'app si riavvia poi da solo, entro un paio di minuti, quando non sta lavorando; prima prova il codice nuovo, e se non parte resta acceso quello di prima. La finestra dell'app sul
PC e l'avvio vocale (`vabs-wake`) vanno chiusi e riaperti a mano.

## Impostazioni utili (in `.env`)

| Variabile | Effetto |
|---|---|
| `VABS_SANDBOX_MEM` / `VABS_SANDBOX_TASKS` | memoria (di serie `3G`) e processi (`512`) massimi per comando nella gabbia |
| `VABS_SANDBOX_LIMITS=off` | toglie i limiti di risorse |
| `VABS_SANDBOX_HOME_ALLOW="a:b"` | rende visibili in sola lettura altri percorsi della home |
| `VABS_SANDBOX_ENV_ALLOW="NOME:ALTRO"` | lascia entrare altre variabili d'ambiente (mai quelle con nomi da segreto) |
| `VABS_TRUST_DAYS` | giorni di validità della fiducia admin di un dispositivo (di serie 7) |
| `VABS_LOCAL_MAX_GB` | memoria massima per un modello locale (di serie: calcolata dall'hardware) |
| `VABS_BUDGET_CLAUDE_USD_DAY` | tetto giornaliero (ultime 24 ore, 5 $ se non lo cambi) sul costo che Claude Code riporta; raggiunto = Claude si ferma, rispondono i modelli gratuiti |
| `VABS_MEMORY=off` | niente riassunti delle chat e niente ricerca in quelle precedenti (come Impostazioni → Memoria, ma vince lei) |
| `VABS_BUDGET_FREE_TOKENS_DAY` / `VABS_BUDGET_TOKENS_DAY_GROQ` | tetto giornaliero sui token dei modelli gratuiti, tutti insieme o di un solo provider; raggiunto = nessuna nuova richiesta |

## Disinstallare

```bash
./uninstall.sh                # Linux: user services, autostart entries, desktop launcher, .venv, logs
./uninstall.sh --purge-data   # also ~/.local/share/vabs (chats, memory, vault), after a confirmation
```

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1              # Windows: .venv, logs, start at login
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData   # also %LOCALAPPDATA%\vabs, after a confirmation
```

I disinstallatori non cancellano mai `.env` (le tue chiavi), la cartella del codice né `~/vabs-vault` (note):
cancellali tu se non ti servono più.
