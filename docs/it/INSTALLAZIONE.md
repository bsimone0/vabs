# Installazione

**Lingua / Language:** Italiano · [English](../en/INSTALL.md)

Piattaforme e limiti: [PIATTAFORME.md](PIATTAFORME.md). Lingua dei messaggi: inglese (di base) o italiano (
`/lingua it|en` nella chat, oppure `VABS_LANG=it|en`); comandi e opzioni hanno anche il nome inglese (`--diagnostics`…).

## Linux (Debian, Ubuntu e derivate) — consigliato

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

`setup.sh`:
1. installa con `apt` i pacchetti di sistema: `python3`, `python3-venv`, `python3-pip`, `git`, `ripgrep`, `curl`,
   `ca-certificates`, `bubblewrap` e `passt` (gabbia dei comandi e sua rete);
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

## Chiavetta portatile (sperimentale)

Prepara su un PC Linux una chiavetta che installa V.A.B.S in una cartella temporanea del computer dove la inserisci:

```bash
.venv/bin/python portable/build_usb.py /percorso/della/chiavetta          # chiavetta personale (--no-mac per risparmiare spazio)
./vabs.sh --vault-create /percorso/della/chiavetta/vabs-usb/chiavi.vault   # chiavi cifrate con una password
```

Sulla chiavetta finiscono: l'app (solo i file tracciati da git, mai `.env` o dati personali), i pacchetti Python per
Linux x86_64/aarch64, Windows x64, macOS arm64/x86_64 e Python 3.10–3.13 (scaricati dal lock con hash verificati).
Claude Code non va mai sulla chiavetta (non è ridistribuibile): sul computer ospite si usa solo se è già installato.
Senza opzioni la chiavetta è **personale** (`SOLO-USO-PERSONALE.txt`: può avere vault, chiavi cifrate e l'impronta del
tuo PC, e porta piper-tts senza il suo sorgente): non darla ad altri. La chiavetta per altri (`--per-terzi`) è
**sospesa** in attesa di verifica legale (corrispondenza definitiva tra i wheel di piper-tts e i sorgenti, chiavetta
come prodotto fisico, valutazione complessiva): `--per-terzi` e `--sorgenti` escono con codice 5 senza scrivere nulla.
Il codice che prepara `sorgenti-gpl/` resta per una futura riattivazione. Avvio: `avvia.sh` (Linux),
`avvia.bat` (Windows), `avvia.command` (macOS). Prima di costruire puoi controllare che il lock vada bene per tutte le
piattaforme: `.venv/bin/python portable/build_usb.py --verifica-lock`. La chiavetta non porta la voce sul PC.
Istruzioni sulla chiavetta: `LEGGIMI.txt` (italiano) e `README-EN.txt` (inglese).

#### Verifiche di integrità della chiavetta

- **pip della chiavetta** (serve sui PC senza `python3-venv`): versione e SHA-256 fissati in `portable/start.py`.
  La build lo scarica con `--require-hashes`; all'avvio il file viene copiato nella cartella temporanea e la copia viene
  ricontrollata prima di eseguirla. Hash diverso o pip di un'altra versione: l'installazione si ferma con un errore e
  il file non viene eseguito. Rimedio: ricostruire la chiavetta.
- **Solo pacchetti con hash**: si installa solo `requirements.lock` con `--require-hashes` (prima dai pacchetti della
  chiavetta, con `--online` anche da internet). Se il lock manca o non è installabile su quel computer, l'avvio si ferma
  e spiega cosa fare (Python 3.10–3.13, `--online`, oppure ricostruire la chiavetta con un lock aggiornato). Non c'è
  nessun ripiego senza hash, né automatico né manuale. Anche la build si ferma se manca `requirements.lock`.
- **Manifesto** `vabs-usb/MANIFESTO.sha256` (formato di `sha256sum`), scritto alla fine della build: elenca tutti i file
  distribuiti. Prima di installare, `start.py` segnala file **mancanti**, **modificati** o **non previsti** e non avvia
  niente. Fuori dal manifesto, perché cambiano durante l'uso o sono già verificati in altro modo: `vault/` (memoria
  lunga), `chiavi.vault`, `wheels/` (protetti dagli hash del lock), `__pycache__`, i file `._*`/`.DS_Store` aggiunti
  da macOS. Sulle vecchie chiavette personali che hanno ancora `claude/`, il programma viene ricontrollato con il
  manifesto al momento di avviarlo.
- **Limiti del manifesto**: rileva copie incomplete, file rovinati e modifiche ai file dell'applicazione. Non protegge
  da chi può modificare insieme il programma (`start.py`) e il manifesto, perché il controllo gira sulla stessa
  chiavetta: non è una firma. Una chiavetta creata con una versione precedente (senza manifesto) va ricostruita per
  l'uso sugli altri PC; sul PC principale continua ad avviare il V.A.B.S installato.

## Aggiornare

```bash
git pull
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
./vabs.sh --controlli
```

## Impostazioni utili (in `.env`)

| Variabile | Effetto |
|---|---|
| `VABS_SANDBOX_MEM` / `VABS_SANDBOX_TASKS` | memoria (di serie `3G`) e processi (`512`) massimi per comando nella gabbia |
| `VABS_SANDBOX_LIMITS=off` | toglie i limiti di risorse |
| `VABS_SANDBOX_HOME_ALLOW="a:b"` | rende visibili in sola lettura altri percorsi della home |
| `VABS_SANDBOX_ENV_ALLOW="NOME:ALTRO"` | lascia entrare altre variabili d'ambiente (mai quelle con nomi da segreto) |
| `VABS_TRUST_DAYS` | giorni di validità della fiducia admin di un dispositivo (di serie 7) |
| `VABS_LOCAL_MAX_GB` | memoria massima per un modello locale (di serie: calcolata dall'hardware) |

## Disinstallare

Cancella la cartella del progetto, `~/.local/share/vabs/`, gli eventuali servizi utente
(`systemctl --user disable --now vabs-web` e i file `vabs-*` in `~/.config/systemd/user/`) e, se non ti serve più,
`~/vabs-vault`.
