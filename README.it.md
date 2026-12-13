# V.A.B.S — agente AI da terminale, gratuito e leggero

**Lingua / Language:** Italiano · [English](README.md)

V.A.B.S è un assistente di programmazione e di gestione del PC che gira **sul tuo computer** e usa **modelli AI gratuiti**
(Gemini, Groq, OpenRouter, …), con **Claude Code facoltativo** come cervello a consumo ridotto. Legge e modifica file,
esegue comandi con il tuo permesso, cerca sul web e si controlla anche dal telefono o da un altro PC.

![V.A.B.S trova e corregge un bug con un modello gratuito (Gemini)](docs/demo.gif)

> Stato: funziona su **Linux** (Debian/Ubuntu e derivate). Windows e macOS solo in modalità chiavetta, **sperimentale e
> mai provata su macchine vere**. Dettagli in [docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md).

> **Lingua dell'interfaccia:** inglese di base, oppure italiano. Si cambia con `/lingua it` (si torna con `/language en`;
> nome inglese `/language it`) nella chat, oppure con `VABS_LANG=it`. Il cambio vale per tutto: testi, voce che parla,
> frase di avvio, dettatura e risposte di Claude. Comandi e opzioni hanno anche il nome inglese (`/undo`, `--diagnostics`…).

## Cosa fa

- **Chat da terminale** (interfaccia classica o a finestre `--tui`) che lavora nella cartella dove la apri.
- **Solo gratuito**: alterna più provider e modelli, passa al successivo se uno finisce la quota; un controllo blocca tutto
  ciò che è a pagamento.
- **Sicurezza**: comandi isolati in una gabbia (Linux), chiavi mai inviate ai modelli, conferme Sì/No per ciò che è
  rischioso, ogni modifica si annulla (`annulla`). Vedi [SECURITY.it.md](SECURITY.it.md).
- **Modelli locali facoltativi** (Ollama): V.A.B.S misura RAM, core e GPU e propone solo i modelli che ci stanno.
- **Controllo da telefono / altri PC** (app web via Tailscale), notifiche, comandi vocali offline.
- **Lavori programmati** (systemd), memoria del progetto, note in un vault Obsidian.

## Claude Code con molti meno token

Se hai già **Claude Code** con un tuo abbonamento, V.A.B.S lo usa come «cervello» ma gli fa consumare **molto meno**
della quota del piano:

- **Smistamento automatico**: domande, ricerche, lettura e riassunto di file vanno ai modelli gratuiti; a Claude arriva
  solo ciò che serve davvero, col modello più piccolo adatto (Haiku → Sonnet → Opus).
- **Deleghe**: Claude non legge file interi né log lunghi; chiede alla «squadra» gratuita e riceve solo il riassunto.
- **Quota sotto controllo**: vicino al limite del piano V.A.B.S passa da solo ai modelli gratuiti.

In una nostra prova su 5 compiti di programmazione (qualità uguale) V.A.B.S ha consumato circa **8 volte meno** di Claude
Code usato direttamente. È una prova piccola e indicativa: il risparmio reale dipende dai compiti. Senza Claude Code
V.A.B.S funziona lo stesso, solo con i modelli gratuiti.

V.A.B.S avvia il programma **ufficiale e non modificato** `claude` con il **tuo** accesso (login di Anthropic o un token
tuo creato con `claude setup-token`, che resta cifrato sui tuoi dispositivi) e non raccoglie né invia a nessuno le tue
credenziali. È pensato per **uso personale**: gli ospiti dell'app web usano solo i modelli gratuiti. Per offrire V.A.B.S
ad altre persone o come servizio usa una chiave API di Anthropic, non l'abbonamento.

## Avvio rapido

Requisiti: Linux, Python 3.10–3.13 (consigliato 3.11+; la voce sul PC richiede 3.11+), `git`, `bubblewrap` e `passt` per l'isolamento, almeno una chiave
gratuita (consigliata Gemini). Bastano 4 GB di RAM senza modelli locali.

```bash
git clone https://github.com/<utente>/vabs.git
cd vabs
./setup.sh                 # pacchetti di sistema + .venv + dipendenze con hash verificati (requirements.lock)
nano .env                  # incolla le TUE chiavi (il file è creato da setup.sh con permessi 600)
./vabs.sh --diagnostica    # controlla chiavi, provider, isolamento e hardware
./vabs.sh                  # avvio
```

Guida completa, voce, chiavetta e aggiornamenti: [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md).

## Chiavi gratuite

| Provider | Dove si prende | Variabile in `.env` |
|---|---|---|
| Google Gemini (consigliato) | https://aistudio.google.com/apikey | `GEMINI_API_KEY` |
| Groq | https://console.groq.com/keys | `GROQ_API_KEY` |
| OpenRouter (modelli `:free`) | https://openrouter.ai/settings/keys | `OPENROUTER_API_KEY` |
| NVIDIA (facoltativo) | https://build.nvidia.com/ | `NVIDIA_API_KEY` |

Puoi aggiungere le chiavi anche dalla chat con `/chiave`.

## Uso

```bash
./vabs.sh                       # chat nella cartella corrente
./vabs.sh --tui                 # interfaccia a finestre
./vabs.sh --mode strict         # chiede conferma per ogni azione che non sia lettura
./vabs.sh -p "spiegami main.py" # una domanda sola e poi esce
./vabs.sh --resume              # riprende l'ultima chat
./vabs.sh --controlli           # controlli d'integrità fatti a ogni avvio
```

Nella chat: `/help` elenca i comandi, `annulla` torna indietro dall'ultima modifica, `/clear` apre una chat nuova.

### Modelli locali (facoltativo)

1. Installa Ollama: https://ollama.com/download
2. Chiedi in chat «trova un modello locale adatto a questo PC»: V.A.B.S mostra RAM, GPU e modelli compatibili, li prova e
   chiede conferma.
3. `VABS_LOCAL_MAX_GB=6` in `.env` fissa a mano la memoria massima per un modello.
4. Il modello locale predefinito è `qwen2.5:1.5b` (Apache-2.0): V.A.B.S non lo scarica da solo, quindi prima dell'uso
   senza internet scaricalo con `ollama pull qwen2.5:1.5b`. I modelli 3B di Qwen restano selezionabili ma hanno una
   licenza solo per ricerca o valutazione ([licenze di terze parti](docs/it/LICENZE-TERZE-PARTI.md)).
5. Come V.A.B.S avvia Ollama: a ogni avvio, se all'indirizzo del provider `ollama` (`http://127.0.0.1:11434`) non
   risponde nessuno, V.A.B.S guarda l'archivio dei tuoi modelli (`~/.ollama/models`, o `OLLAMA_MODELS` se è un
   percorso). Se contiene modelli, avvia un suo `ollama serve` come tuo utente con `OLLAMA_MODELS` impostato su
   quell'archivio (log: `~/.local/share/vabs/ollama-utente.log`) e lo ferma quando V.A.B.S si chiude. Se l'archivio
   è vuoto avvia invece il servizio di sistema `ollama.service` (senza password solo dopo `./vabs.sh --ollama-permesso`).
   Se un server Ollama è già acceso, V.A.B.S lo usa e non lo ferma mai. Requisiti: il comando `ollama` nel `PATH`, il
   modello già scaricato; l'installazione di Ollama e il suo servizio non vengono modificati.
   `VABS_OLLAMA_AVVIO=utente|sistema` forza uno dei due modi, `VABS_OLLAMA_AUTOSTART=off` spegne l'avvio.
6. Diagnosi: `./vabs.sh --controlli` mostra la riga `locali`. «attivo ma senza il modello qwen2.5:1.5b» con il
   modello in `~/.ollama/models` vuol dire che il server acceso è il servizio di sistema (che usa `/usr/share/ollama`):
   fermalo (`sudo systemctl stop ollama`) e riapri V.A.B.S. «porta 11434 è occupata» vuol dire che un altro programma
   tiene la porta (`ss -ltnp | grep 11434`). Prova offline: `VABS_OFFLINE=1 ./vabs.sh -p "..."` risponde con
   `ollama/qwen2.5:1.5b`. Provato solo su Linux con Ollama 0.40.21.

### Controllo da telefono o da un altro PC (facoltativo)

```bash
./vabs.sh --web-setup          # servizio web + Tailscale (solo i tuoi dispositivi), QR di collegamento usa-e-getta
./vabs.sh --admin-password     # password per i comandi da amministratore
./vabs.sh --dispositivi        # elenco dei dispositivi, fiducia, blocchi
```

Apri il link sul telefono (con Tailscale installato e lo stesso account). Ogni dispositivo nuovo entra come ospite finché
non lo approvi dal dispositivo principale o dal PC.

### Lavori programmati

```bash
./vabs.sh --job-add spazio --schedule "daily 09:00" --job-prompt "controlla lo spazio su disco e avvisami se è sotto il 10%"
./vabs.sh --jobs
```

## Dove stanno i dati

Tutto resta sul tuo PC: chiavi in `.env`, chat e impostazioni in `~/.local/share/vabs/`, log in `logs/`, note in
`~/vabs-vault`, memoria del progetto in `VABS.md` nella cartella di lavoro (escludilo dal tuo git se non vuoi condividerlo). Cosa viene inviato ai provider: [SECURITY.it.md](SECURITY.it.md#privacy).

## Configurazione

Chiavi in `.env` (sezione sopra o `/chiave` in chat). Altre impostazioni (limiti della gabbia, fiducia dei dispositivi,
memoria dei modelli locali): tabella «Impostazioni utili» in [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md).
Le regole che dai a Claude in `CLAUDE.md` (globale e del progetto) valgono anche per V.A.B.S.

## Limitazioni note

- Provato su un computer vero solo su **Linux x86_64** (Debian 13, Python 3.13). Windows, macOS e Linux aarch64: solo
  risoluzione dei pacchetti, nessuna prova su hardware reale ([docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md)).
- **La voce segue la lingua dell'interfaccia**: in inglese le voci Piper `en_US-ljspeech-medium` e
  `en_US-norman-medium` (pubblico dominio), il modello inglese di Vosk e la frase «agent wake up»; con `/lingua it`
  quelle italiane (Paola, Riccardo, «agente svegliati»). Voci e modelli si scaricano al primo uso, con impronte SHA-256
  controllate. I modelli gratuiti rispondono nella lingua in cui scrivi.
- La gabbia dei comandi esiste solo su Linux; la voce sul PC richiede Python 3.11+.
- Limiti di sicurezza e privacy: [SECURITY.it.md](SECURITY.it.md#limiti-noti).

## Documentazione

| Documento | Italiano | English |
|---|---|---|
| Panoramica | questo file | [README.md](README.md) |
| Guida completa (pagina HTML) | [docs/guida.html](docs/guida.html) | [docs/guide.html](docs/guide.html) |
| Installazione, chiavetta, impostazioni | [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md) | [docs/en/INSTALL.md](docs/en/INSTALL.md) |
| Piattaforme e limiti | [docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md) | [docs/en/PLATFORMS.md](docs/en/PLATFORMS.md) |
| Sicurezza e privacy | [SECURITY.it.md](SECURITY.it.md) | [SECURITY.md](SECURITY.md) |
| Contribuire | [CONTRIBUTING.it.md](CONTRIBUTING.it.md) | [CONTRIBUTING.md](CONTRIBUTING.md) |
| Novità | [CHANGELOG.it.md](CHANGELOG.it.md) | [CHANGELOG.md](CHANGELOG.md) |
| Licenze di terze parti | [docs/it/LICENZE-TERZE-PARTI.md](docs/it/LICENZE-TERZE-PARTI.md) | [docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md) |
| Glossario IT/EN | [docs/GLOSSARY.md](docs/GLOSSARY.md) | [docs/GLOSSARY.md](docs/GLOSSARY.md) |

I documenti sono scritti in italiano e tradotti in inglese: in caso di differenze fa fede la versione italiana. La
licenza è il testo ufficiale inglese della GNU GPL in [LICENSE](LICENSE), che non è tradotto.

## Contribuire e test

Vedi [CONTRIBUTING.it.md](CONTRIBUTING.it.md). Test (senza rete):

```bash
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
```

Novità di ogni versione: [CHANGELOG.it.md](CHANGELOG.it.md).

## Esclusione di responsabilità

V.A.B.S è un software sperimentale fornito **«così com'è», senza alcuna garanzia** (sezioni 15-16 della [LICENSE](LICENSE)).
È un agente che **legge, scrive e cancella file ed esegue comandi** sul computer dove lo installi: chi lo scarica, lo
installa o lo usa lo fa **a proprio rischio e sotto la propria esclusiva responsabilità**, anche per ciò che i modelli AI
decidono di fare. Gli autori non rispondono di danni, perdita di dati, costi, violazioni dei termini dei provider o usi
illeciti. Usalo solo su computer e account tuoi o per cui hai il permesso, rivedi sempre le richieste di conferma e tieni
copie di sicurezza dei tuoi dati. Il progetto non è affiliato né approvato da Google, Groq, OpenRouter, Anthropic,
Ollama o Tailscale; i loro servizi sono soggetti ai rispettivi termini e limiti gratuiti.

Usando V.A.B.S accetti i termini d'uso di ogni provider che configuri (anche su età minima e usi consentiti). Con i livelli
gratuiti alcuni provider possono usare i testi inviati per migliorare i loro servizi: **non inviare dati personali di
altre persone** né informazioni riservate.

## Licenza

Copyright © 2026 bsimone0 (autore originale) e i contributori di V.A.B.S.

Distribuito con licenza [GNU GPL v3.0 o successiva](LICENSE): puoi usarlo, modificarlo e ridistribuirlo gratuitamente,
ma ogni versione modificata che condividi deve restare **open source con la stessa licenza**, **mantenere questo avviso
di copyright** e indicare che è stata modificata. Il programma è fornito senza alcuna garanzia.
Le skill in `vabs/claude_plugin/` vengono dal progetto superpowers (MIT, © Jesse Vincent, vedi
`vabs/claude_plugin/LICENSE-superpowers`). Licenze delle dipendenze: [docs/it/LICENZE-TERZE-PARTI.md](docs/it/LICENZE-TERZE-PARTI.md).
I nomi Google, Gemini, Groq, OpenRouter, Anthropic, Claude, Ollama e Tailscale sono marchi dei rispettivi proprietari e
sono citati solo per indicare con quali servizi funziona.
