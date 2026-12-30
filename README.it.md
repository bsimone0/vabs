# V.A.B.S — agente AI per il tuo PC, da app, telefono, voce o terminale: risparmia i consumi di Claude, privato per progetto, modelli gratuiti o quelli che colleghi

![V.A.B.S: l'agente IA per il tuo PC, da un'app, dal telefono o con la voce](docs/banner.png)

**Lingua / Language:** Italiano · [English](README.md) · [中文](README.zh.md) · [हिन्दी](README.hi.md) · [Español](README.es.md) · [العربية](README.ar.md)

V.A.B.S è un assistente per programmare e gestire il PC, su Linux, macOS e Windows. Si usa da un'**app con Chat, Code e
Parla** (una finestra sul PC, o il telefono), a **voce** oppure nel **terminale**. Manda il lavoro di tutti i giorni a **modelli AI
gratuiti** (Gemini, Groq, OpenRouter, o modelli locali con Ollama) e, se usi **Claude Code**, può passargli i compiti di
programmazione più impegnativi (con la tua chiave API Anthropic, [vedi sotto](#claude-code-con-molti-meno-token)), così Claude si spende dove serve. Legge e modifica file, esegue comandi con il
tuo permesso (isolati in una gabbia su Linux).

![V.A.B.S corregge un errore dall'app con un modello locale, poi mostra le righe cambiate](docs/demo.gif)

*Esecuzione vera nell'app, in Code: un piccolo modello locale (`qwen3:4b-instruct` con Ollama), niente cloud, Claude
Code spento; le pause oltre 1,5 s sono accorciate. [La stessa ripresa in video](docs/demo.mp4), con pausa e schermo intero. Lo stesso lavoro si può fare nel terminale. Qui l'interfaccia è in
italiano (`/lingua it`); di base è in inglese.*

![Chat risponde a una domanda, Code corregge ed esegue un file, Parla ascolta](docs/app.png)

*Chat, Code e Parla in una finestra a misura di telefono (schermate dell'app vera in Chrome, stesso modello locale).*

> **Piattaforma:** provato a fondo su hardware vero solo su **Linux x86_64** (Debian 13, Python 3.13). **Windows 10/11 x64** è
> supportato in modo nativo (senza WSL) e anche **macOS** (Apple Silicon), il primo **provato in parte**, il secondo **mai provato a mano** (solo i test automatici, sui Mac di GitHub): stesse
> funzioni di Linux (tabella più sotto), ma su Windows niente gabbia completa (ogni comando chiede Sì/No). Dettagli:
> [docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md).

## Perché V.A.B.S

- **Risparmia i consumi di Claude**: misurato contro un Claude Code reale, V.A.B.S è costato il 58% in meno a parità di
  velocità (tabella [più sotto](#claude-code-con-molti-meno-token)).
- **Linux, macOS e Windows**: un'installazione per sistema, stesse funzioni ovunque, tranne la gabbia completa dei comandi, che è solo su Linux (macOS mai provato
  a mano, Windows solo in parte: vedi la nota sopra).
- **Privato per progetto**: chiavi e segreti vengono tolti prima che qualcosa arrivi a un modello, `.agentignore` gli
  nasconde i file, e chat, note e impostazioni restano sul tuo PC.
- **I tuoi modelli, il gratuito basta**: colleghi i modelli che vuoi (provider gratuiti, modelli locali con Ollama,
  Claude Code o la tua chiave Anthropic) e funziona molto bene anche solo con quelli gratuiti.

- **Prima i modelli gratuiti, tanti provider**: alterna più provider e modelli e passa al successivo quando una quota
  finisce. Una guardia accetta solo provider documentati come gratuiti e modelli che rispettano la regola di gratuità
  del provider (es. OpenRouter `:free`), ti chiede di confermare che ogni account non ha fatturazione e mette da parte
  un provider che risponde «pagamento richiesto» finché non decidi in Impostazioni → Collegamenti. Non può controllare come un provider addebita il tuo account: usa account
  senza metodo di pagamento.
- **Claude Code solo quando serve (facoltativo)**: domande, ricerche e lettura di file vanno ai modelli gratuiti; a
  Claude arriva ciò che serve davvero, col modello più piccolo adatto (dettagli sotto).
- **Comandi controllati, poi isolati**: i comandi rischiosi chiedono Sì/No, le chiavi non vanno mai ai modelli, ogni
  modifica si annulla e su Linux ogni comando gira in una gabbia `bubblewrap`. Limiti e dettagli:
  [SECURITY.it.md](SECURITY.it.md).
- **App, voce, terminale**: l'app ha Chat e Code separate, e Parla ascolta con un tocco; sta in una finestra sul PC
  (`./setup_desktop.sh` su Linux) e sul telefono o su altri PC (via Tailscale).
- **In locale e senza internet**: modelli locali facoltativi (Ollama; V.A.B.S propone solo quelli adatti a RAM/GPU), comandi vocali offline, lavori programmati, memoria del progetto e note.

## Per chi è

- Sviluppatori che vogliono un agente AI di programmazione nel terminale, in un'app o sul telefono.
- Chi usa Claude Code e vuole che il lavoro semplice vada ai modelli gratuiti.
- Chi è interessato ai modelli AI locali e all'automazione del PC.

Ha un'app, ma **non** è fatto per principianti: si installa dal terminale, le chiavi API vanno in un file (o in Impostazioni → Collegamenti) e le conferme che
chiede vanno lette.

> **Lingua dell'interfaccia:** inglese di base, oppure italiano: `/lingua it` (si torna con `/language en`)
> nella chat, oppure `VABS_LANG=it`. Il cambio vale per testi, voce che parla, frase di avvio,
> dettatura e risposte di Claude. Comandi e opzioni hanno anche il nome inglese (`/undo`, `--diagnostics`…).
> L'app e le risposte funzionano anche in cinese, hindi, spagnolo, arabo, francese, tedesco e portoghese, e V.A.B.S può aggiungere
> altre lingue: chiedi «aggiungi il polacco».

## Claude Code con molti meno token

Se usi **Claude Code**, V.A.B.S ne fa il «cervello» che pianifica il lavoro, passa i pezzi ai modelli gratuiti e ne
controlla le risposte, facendogli consumare **molto meno**:

- **Smistamento automatico**: domande, ricerche, lettura e riassunto di file vanno ai modelli gratuiti; a Claude arriva
  solo ciò che serve davvero, col modello più piccolo adatto (Haiku → Sonnet → Opus).
- **Deleghe**: Claude non legge file interi né log lunghi; chiede alla «squadra» gratuita e riceve solo il riassunto.
- **Spesa sotto controllo**: scegli un tetto al giorno in dollari (`VABS_BUDGET_CLAUDE_USD_DAY`, 5 $ se non lo cambi); quando è raggiunto V.A.B.S continua da solo con i modelli gratuiti.

Misurato su 8 compiti di programmazione (test nascosti, stessi prompt e stesso modello per ogni configurazione; Claude
Code «reale» = `claude -p` con plugin, skill, MCP e CLAUDE.md veri del proprietario; costi stimati ai prezzi API, non un
addebito del piano):

| Configurazione | Test nascosti | Tempo (8 compiti) | Costo stimato |
|---|---|---|---|
| Claude Code spoglio (senza plugin) | 8/8 compiti | 200 s | $0,79 |
| **V.A.B.S** | 8/8 compiti | 296 s | **$0,91** |
| Claude Code reale | 8/8 compiti | 287 s | $2,17 |

Contro il Claude Code reale, V.A.B.S è costato il **58% in meno** (2,4× più economico) a tempi quasi uguali: la sua
sessione isolata non trascina ~45k token di plugin, MCP e skill a ogni richiesta. Contro un Claude Code spoglio è
costato il 15% in più ed è stato più lento sul solo codice. Limiti: 8 compiti, una ripetizione per la configurazione
reale, non ripetuto da altri; il risparmio vero dipende dai tuoi compiti e dalla tua configurazione. Senza Claude Code
V.A.B.S funziona lo stesso, solo con i modelli gratuiti.

V.A.B.S avvia sempre il programma `claude` **ufficiale e non modificato** e non legge, non conserva e non copia mai
le credenziali di Claude. Come Claude ottiene l'accesso:

- **La tua chiave API Anthropic** (`ANTHROPIC_API_KEY` nel `.env`, o Impostazioni → Collegamenti): disponibile in questa versione. L'uso è **a
  pagamento** per chi possiede la chiave, secondo le condizioni commerciali di Anthropic.
- **Il tuo abbonamento Claude** (il login che fai dentro `claude`): **spento in questa versione pubblica**. La pagina
  [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) di Anthropic (letta il 2026-12-14) pone
  condizioni per eseguire Claude Code dentro prodotti di terzi che non sono ancora state risolte; riattivarlo è una
  decisione del proprietario del progetto (`vabs/claude_access.py`), non un'impostazione. I token di
  `claude setup-token` non si usano più: se un vecchio vault ne contiene uno,
  `./vabs.sh --vault-forget-token FILE` lo elimina.

Senza Claude, V.A.B.S lo dice nella chat e rispondono i modelli gratuiti. Gli ospiti dell'app web usano solo i modelli
gratuiti. Dettagli: [Condizioni dei provider AI](docs/it/LICENZE-TERZE-PARTI.md#condizioni-dei-provider-ai).

## Avvio rapido

Scegli il tuo sistema. Ovunque servono **Python 3.10–3.13** (consigliato 3.11+; la voce sul PC richiede 3.11+),
`git` e **almeno una chiave API gratuita** (OpenRouter; Groq e Gemini dopo aver confermato le loro condizioni, vedi
sotto). Bastano 4 GB di RAM senza modelli locali. Non servono permessi di amministratore, salvo `sudo` per `apt` su Linux.

**Il modo più semplice: un file solo.** Chiede prima di cominciare, scarica V.A.B.S nella cartella `vabs` della tua home, installa quello che manca e si può rilanciare per aggiornare.

**Windows:** salva [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (tasto destro, «Salva link con nome») e fai doppio clic. Windows può avvisare che il file è sconosciuto: non è firmato. Prima puoi aprirlo col Blocco note e leggerlo.

**Linux (Debian, Ubuntu) e macOS** (con Homebrew), nel terminale:

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

Oppure passo per passo:

### Linux (Debian, Ubuntu e derivate)

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
nano .env
./vabs.sh --diagnostics
./vabs.sh
```

Riga per riga: `setup.sh` installa con `apt` i pacchetti di sistema (anche `bubblewrap` e `passt` per la gabbia), crea
`.venv` e installa le dipendenze da `requirements.lock` con hash SHA-256 verificati (si ferma invece di installare
qualcosa di non verificato); in `.env` (creato da `setup.sh`, permessi 600) incolla le **tue** chiavi API gratuite, che
vengono inviate solo al loro provider; `--diagnostics` (in italiano `--diagnostica`) controlla chiavi,
provider, gabbia e hardware e dice cosa manca; l'ultima riga apre la finestra dell'app (o la chat nel terminale, se non c'è uno schermo).

### macOS (Apple Silicon, non ancora provato)

Serve [Homebrew](https://brew.sh). Nel **Terminale**:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

`setup.sh` installa Python 3.13, git e ripgrep con Homebrew, poi gli stessi pacchetti con hash di Linux.
Passo per passo: [docs/it/MACOS.md](docs/it/MACOS.md).

### Windows 10/11 x64 (provato in parte su un PC vero (Windows 11 Home, 4 GB))

Servono Python da python.org (non quello del Microsoft Store) e Git for Windows (porta Git Bash per lo strumento
shell). In **PowerShell**, non come amministratore:

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1
notepad .env
.\vabs.cmd --diagnostics
.\vabs.cmd
```

`-ExecutionPolicy Bypass` vale solo per quel processo di PowerShell. Aggiungi `-Voice` per installare anche la voce.
Passo per passo: [docs/it/WINDOWS.md](docs/it/WINDOWS.md).

Cosa cambia tra i tre sistemi: sezione [Linux, macOS e Windows](#linux-macos-e-windows).
Guida completa, voce, aggiornamenti, disinstallazione e impostazioni: **[docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md)**.

## Chiavi gratuite

| Provider | Dove si prende | Variabile in `.env` |
|---|---|---|
| Google Gemini (dopo `./vabs.sh --gemini-terms`) | https://aistudio.google.com/apikey | `GEMINI_API_KEY` |
| Groq (dopo `./vabs.sh --groq-terms`) | https://console.groq.com/keys | `GROQ_API_KEY` |
| OpenRouter (modelli `:free`) | https://openrouter.ai/settings/keys | `OPENROUTER_API_KEY` |
| NVIDIA (facoltativo, dopo `./vabs.sh --nvidia-terms`) | https://build.nvidia.com/ | `NVIDIA_API_KEY` |

Puoi aggiungere le chiavi anche dalla chat con `/chiave` o in Impostazioni → Collegamenti. I livelli gratuiti hanno limiti al minuto e al giorno e ogni
provider ha le sue condizioni (età, uso dei dati). **Gemini** si usa solo dopo `./vabs.sh --gemini-terms`: le condizioni
di Google dicono che l'API è per sviluppatori con finalità professionali o aziendali, non per uso consumer, e che nel
SEE, in Svizzera e nel Regno Unito le app offerte ad altri utenti devono usare i servizi a pagamento, quindi gli ospiti
dell'app web non usano mai Gemini. La conferma resta sul PC e si revoca (`--gemini-terms revoke`); è una tua
dichiarazione, non una prova di conformità. **NVIDIA** funziona allo
stesso modo con `./vabs.sh --nvidia-terms`: le sue condizioni permettono solo l'uso di prova, non la produzione, e
vietano di rendere l'API disponibile ad altri, quindi neanche NVIDIA serve gli ospiti dell'app web. **Groq** si usa
solo dopo `./vabs.sh --groq-terms`: il Groq Services Agreement dice che i suoi servizi cloud e di modelli AI non sono
per uso consumer (sono per sviluppatori e aziende) e richiede 18 anni. Senza queste conferme V.A.B.S funziona con i
modelli `:free` di OpenRouter o con i modelli locali di Ollama. Cosa esce dal PC e chi decide sui dati:
[PRIVACY.it.md](PRIVACY.it.md).

## Il tuo abbonamento ChatGPT (facoltativo)

Se il tuo piano ChatGPT è ammesso (lo decide OpenAI), V.A.B.S può usarlo insieme agli altri modelli, con la
[strada prevista da OpenAI](https://developers.openai.com/siwc/token-sharing-open-source) per i programmi open source che
girano sul PC di chi li usa (è un'anteprima: può cambiare):

```bash
./vabs.sh --chatgpt login
./vabs.sh --chatgpt status
./vabs.sh --chatgpt logout
```

L'accesso si fa sul sito di OpenAI e V.A.B.S non vede mai la password. ChatGPT è il primo per i lavori difficili e l'ultimo
per tutto il resto; quando arriva continuano gli altri modelli disponibili. **Non è gratuito**: consuma i limiti del tuo
piano, e anche i crediti se li hai attivati. Il tetto per questa app si mette nella
[pagina dei consumi](https://chatgpt.com/settings/usage). Gli ospiti dell'app web non lo usano mai. **Provato finora solo
con un finto server di OpenAI, non con un abbonamento vero.**

## Le tue chiavi: gratis o a pagamento

In **Impostazioni → Collegamenti** (dall'app aperta sul PC) o con `./vabs.sh --collegamenti aggiungi` incolli una chiave.
V.A.B.S capisce di chi è, la prova e dice **Gratis**, **A pagamento** o **Non si sa** (allora lo dici tu). Conosce Gemini, Groq,
OpenRouter, NVIDIA, Cerebras, Mistral, OpenAI, xAI, DeepSeek e Claude.

- Le chiavi gratuite si accendono subito. Gemini, Groq e NVIDIA chiedono anche di confermare le loro condizioni.
- Ciò che costa **resta spento finché non permetti la spesa**. Poi si usa solo quando i modelli gratuiti online non possono
  rispondere, o per primo nei lavori difficili se lo dici tu, fino a 30 richieste al giorno (si cambia). La chat ti avvisa quando comincia a rispondere un modello a pagamento.
- V.A.B.S conta le richieste, **non il denaro**: il tetto in denaro si mette sul sito del fornitore. Per una chiave di Claude il
  tetto è in dollari (5 $ al giorno, si cambia), secondo la cifra che riporta Claude Code: il lavoro in corso finisce e può superarla.
- Le chiavi si aggiungono solo dal PC. Dal telefono vedi i collegamenti e li accendi o li spegni. Gli ospiti non usano mai una
  chiave a pagamento.

**Provato solo con fornitori finti, non con chiavi a pagamento vere.** Senza chiavi a pagamento V.A.B.S funziona come prima, gratis.

## Altri abbonamenti

Abbonamenti che oggi V.A.B.S **non supporta** (pagine ufficiali lette il 2026-12-28):

- **Google**: AI Pro non si può usare in altri programmi; AI Ultra solo nelle
  [app che elenca](https://aistudio.google.com/docs/google-ai-plan-in-other-apps) (una prova fino al 2027-01-09) e V.A.B.S
  non c'è. La chiave API qui sopra è un'altra cosa, con le sue condizioni.
- **Mistral**: i piani a pagamento [comprendono un po' di uso API](https://docs.mistral.ai/admin/billing-usage/subscriptions),
  anche da altri programmi: la sua chiave si aggiunge come sopra.
- **GitHub Copilot**: possibile con [il suo SDK](https://github.com/github/copilot-sdk), non fatto.
- **Grok**: alcuni programmi offrono l'accesso, ma non abbiamo trovato una regola ufficiale aperta a ogni programma.
- **Claude**: vedi [sopra](#claude-code-con-molti-meno-token).

## Uso

```bash
./vabs.sh
./vabs.sh --tui
./vabs.sh --mode strict
./vabs.sh -p "explain main.py"
./vabs.sh --resume
./vabs.sh --checks
```

Nell'ordine: la finestra dell'app (o la chat nel terminale, se non c'è uno schermo o un browser; con `VABS_UI=cli` sempre il terminale); interfaccia a pannelli nel terminale; chiede conferma per ogni azione che non sia
lettura; una domanda sola e poi esce; riprende l'ultima chat; i controlli d'integrità fatti a ogni avvio.

Nella chat: `/help` elenca i comandi, `/annulla` torna indietro dall'ultima modifica, `/clear` apre una chat nuova,
`/cartella` o `/folder` seguito da un percorso passa a un'altra cartella di progetto senza riavviare. Per mostrare a V.A.B.S uno screenshot o una
foto basta il nome del file: lo guarda un modello gratuito che vede le immagini (`VABS_VISION_MODELS` sceglie quale).

**Impostazioni** (in fondo al pannello delle chat) sostituisce quasi tutti i comandi con pulsanti: modelli, collegamenti, skill, lavori programmati, memoria, chat salvate,
privacy e manutenzione. `/help` dice dove si trova ogni comando.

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

**Chat e Code.** In alto scegli sempre fra Chat, Code e Parla. **Chat** è per domande, testi, ricerche sul web, foto e file: non lancia comandi, non vede i tuoi progetti e usa solo la
sua cartella (`~/progetti/Chat`). **Code** lavora nella cartella che scegli, come nel terminale. L'elenco delle chat è uno solo e dice dove hai parlato; se a una Chat serve
di più, «Continua in Code» apre Code con la richiesta già scritta. **Parla** ascolta con un tocco e lavora dov'eri, in Chat o in Code.

**Pensiero.** Il pulsante sopra la casella sceglie quanto il modello pensa prima di rispondere: Automatico, Basso, Medio, Alto o Massimo. Più pensiero vuol dire più lento e più quota. Vale per ciò
che scrivi, non a voce, e per Claude, Gemini, Groq e OpenRouter; gli altri modelli rispondono come sempre.

**Web.** Il pulsante accanto sceglie se cercare sul web: Automatico cerca quando serve; Sempre cerca prima di ogni risposta
scritta; Mai non fa ricerche e non apre pagine, nemmeno a voce. In Code i comandi come `git` e `npm` usano ancora la rete.

**Memoria.** V.A.B.S riassume le chat finite con i modelli gratuiti e, quando parli di una chat precedente, cerca in quelle salvate sul tuo PC. Le Chat vedono solo le Chat; Code vede solo le chat della
stessa cartella. Si spegne, si guarda che cosa ricorda e si cancellano i riassunti in Impostazioni → Memoria. In Impostazioni → Chat salvate si eliminano tutte le chat, solo le Chat o solo quelle di Code. Con una chat eliminata va via anche il suo riassunto.

**Chiavi di altre IA.** In Impostazioni → Collegamenti incolli una chiave e V.A.B.S dice di chi è e se è gratis o a pagamento. Ciò che costa resta spento finché non permetti la spesa, con un tetto al giorno.

**Android e iPhone.** Il lavoro lo fa il PC; il telefono è la finestra, via Tailscale.
- **Android**: apri il link in Chrome e installa l'app web (PWA, anche l'unico posto con le notifiche Web Push), oppure
  usa l'app nativa, che **compili tu** sul PC con `./android/build.sh` (servono un JDK e l'SDK Android; niente Play Store,
  niente scaricato). L'app nativa è stata provata sul telefono Samsung dell'autore; voce, fotocamera e scaricamento dei
  file usano i selettori e il riconoscitore del telefono.
- **iPhone**: solo l'app web: Safari → Condividi → **Aggiungi alla schermata Home**. Le notifiche funzionano solo con
  l'app installata nella schermata Home (iOS 16.4 o successivo). **Non c'è un'app nativa**, e il riconoscimento vocale
  nell'app web su iPhone è **non verificato**. iPhone: non ancora provato.

### Lavori programmati

```bash
./vabs.sh --job-add spazio --schedule "daily 09:00" --job-prompt "controlla lo spazio su disco e avvisami se è sotto il 10%"
./vabs.sh --jobs
```

### Video e immagini (programmi facoltativi)

Chiedi «che errore compare in demo.mp4?» o dai un link: V.A.B.S trasforma un **file video** della tua cartella in testo
(durata, parlato da sottotitoli o trascrizione locale e alcuni fotogrammi descritti con il tempo) con un modello gratuito
che sa guardare le immagini. Per un **link web** legge solo titolo e sottotitoli e non scarica il video (molti siti lo
vietano nelle condizioni d'uso). Servono `ffmpeg` (`sudo apt install ffmpeg` / `brew install ffmpeg` / `winget install
Gyan.FFmpeg`) e, per i link, `yt-dlp`; V.A.B.S li suggerisce e non li installa mai. I fotogrammi vanno al provider
gratuito configurato, come ogni immagine. L'idea viene da [claude-video](https://github.com/bradautomates/claude-video) (MIT).

### Analisi di binari (programmi facoltativi)

Chiedi «analizza il binario prog.exe»: V.A.B.S lo legge senza eseguirlo né modificarlo (formato, SHA-256, stringhe,
simboli, sezioni, disassemblato) e solo per studio lecito o interoperabilità; crack, keygen e aggiramento di licenze o
DRM vengono rifiutati. Funziona in Python puro e diventa più completo con questi programmi gratuiti, che V.A.B.S
consiglia ma non installa mai:

| Programma | Aggiunge | Linux (Debian/Ubuntu) | macOS | Windows |
|---|---|---|---|---|
| binutils | simboli, sezioni, disassemblato | `sudo apt install binutils` | `brew install binutils` | MSYS2, poi `pacman -S mingw-w64-ucrt-x86_64-binutils` |
| rizin | funzioni e import di PE e Mach-O | `sudo apt install rizin` | `brew install rizin` | installer da github.com/rizinorg/rizin/releases |
| jadx | classi Java in APK, JAR, DEX | zip da github.com/skylot/jadx/releases | `brew install jadx` | zip da github.com/skylot/jadx/releases |
| binwalk | file incorporati (solo scansione) | `sudo apt install binwalk` | `brew install binwalk` | `cargo install binwalk` |
| Ghidra | decompilatore in pseudo-C, lo usi tu | zip da ghidra-sre.org + OpenJDK 21 | `brew install --cask ghidra` | zip da ghidra-sre.org + OpenJDK 21 |

## Dove stanno i dati

Configurazione, chiavi, chat, log e note sono salvati sul tuo PC: chiavi in `.env`, chat e impostazioni in
`~/.local/share/vabs/`, log in `logs/`, note in `~/vabs-vault`, memoria del progetto in `VABS.md` nella cartella di
lavoro (escludilo dal tuo git se non vuoi condividerlo). Ciò che serve a una richiesta (i tuoi messaggi e i pezzi di
file o di output dei comandi che l'agente usa, dopo l'oscuramento dei segreti che V.A.B.S riconosce) **viene inviato al
provider AI che usi**, e a Claude Code se lo attivi; le ricerche web passano da DuckDuckGo. Solo i modelli locali
(Ollama) tengono tutto sul PC. Dettagli: [SECURITY.it.md](SECURITY.it.md#privacy).

## Configurazione

Chiavi in `.env` (sezione sopra, `/chiave` in chat o Impostazioni → Collegamenti). Altre impostazioni (limiti della gabbia, fiducia dei dispositivi,
memoria dei modelli locali): tabella «Impostazioni utili» in [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md).
Le regole che dai a Claude in `CLAUDE.md` (globale e del progetto) valgono anche per V.A.B.S.

## Linux, macOS e Windows

Le stesse funzioni sui tre sistemi; cambiano solo i meccanismi. Linux è provato su un computer vero (Debian 13);
macOS: **mai provato a mano**, solo i test automatici sui Mac di GitHub. Windows: **provato in parte** (vedi la guida Windows).

| Cosa puoi fare | Linux | macOS | Windows |
|---|---|---|---|
| Agente, chat, interfaccia a finestre, app sul telefono | sì | sì | sì |
| Gabbia per i comandi | bubblewrap + passt + seccomp | `sandbox-exec`, solo se la prova all'avvio riesce | integrità bassa + Sì/No per ogni comando |
| Lavori programmati (`--job-add`) | timer systemd | agenti launchd | Utilità di pianificazione, senza admin |
| Avvio all'accesso, collegamento sul desktop | sì | sì (Terminale) | sì (Esecuzione automatica) |
| Finestra dell'app desktop | finestra nativa pywebview (Chromium in modalità app come ripiego) | nativa (WKWebView), non ancora provata | nativa (WebView2); provata solo l'apertura |
| Voce e avvio vocale (`--wake`) | `./setup_voice.sh` | `./setup_voice.sh` (ffmpeg da Homebrew); parola di sveglia con Vosk 0.3.44, non ancora provata su un Mac vero | `install.ps1 -Voice` (ffmpeg da winget) |
| Servizio dell'app web (`--web-setup`) | porta in attesa, 0% CPU finché non ti colleghi | acceso dall'accesso, bassa priorità | acceso dall'accesso |
| Link pubblico per qualche ora, spegnimento dal telefono, notifiche | sì | sì | sì |
| I modelli gratuiti guardano le immagini, `/cartella` per cambiare cartella | sì | sì | sì |
| Programmi per l'analisi dei binari (consigliati, mai installati) | `apt` | `brew` | MSYS2, release GitHub, `cargo` |

Solo su Linux: orari `cal:<…>`, `--ollama-permission` (altrove non servono).

## Limitazioni note

- Provato a fondo su un computer vero solo su **Linux x86_64** (Debian 13, Python 3.13). Windows: in parte, su un PC.
  macOS e Linux ARM: solo i test automatici, sulle macchine di GitHub ([docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md)).
- **La voce segue la lingua dell'interfaccia**: in inglese le voci Piper `en_US-ljspeech-medium` e
  `en_US-norman-medium` (pubblico dominio), il modello inglese di Vosk e la frase «agent wake up»; con `/lingua it`
  quelle italiane (Paola, Riccardo, «agente svegliati»). Voci e modelli si scaricano al primo uso, con impronte SHA-256
  controllate. Le frasi di avvio delle altre lingue sono state provate solo con voci sintetiche; l'arabo usa quella inglese. In hindi, e in cinese quando un testo contiene parole in lettere latine, legge la voce del browser (nell'app Android quella installata sul telefono). Le lingue aggiunte sono
  tradotte dai modelli gratuiti, non da un madrelingua. A Claude e ai modelli gratuiti si chiede di rispondere nella lingua dell'interfaccia: è un'istruzione al
  modello, che un modello può ogni tanto non rispettare.
- Gabbia completa per i comandi solo su Linux (vedi la tabella sopra); la voce sul PC richiede Python 3.11+.
- Limiti di sicurezza e privacy: [SECURITY.it.md](SECURITY.it.md#limiti-noti).

## Documentazione

| Documento | Italiano | English |
|---|---|---|
| Panoramica | questo file | [README.md](README.md) |
| Guida completa (pagina HTML) | [docs/guida.html](docs/guida.html) | [docs/guide.html](docs/guide.html) |
| Installazione (Linux, Windows), impostazioni | [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md) | [docs/en/INSTALL.md](docs/en/INSTALL.md) |
| Piattaforme e limiti | [docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md) | [docs/en/PLATFORMS.md](docs/en/PLATFORMS.md) |
| Windows passo per passo (provato in parte su un PC vero (Windows 11 Home, 4 GB)) | [docs/it/WINDOWS.md](docs/it/WINDOWS.md) | [docs/en/WINDOWS.md](docs/en/WINDOWS.md) |
| macOS passo per passo (non ancora provato su un Mac vero) | [docs/it/MACOS.md](docs/it/MACOS.md) | [docs/en/MACOS.md](docs/en/MACOS.md) |
| Sicurezza e privacy | [SECURITY.it.md](SECURITY.it.md) | [SECURITY.md](SECURITY.md) |
| Contribuire | [CONTRIBUTING.it.md](CONTRIBUTING.it.md) | [CONTRIBUTING.md](CONTRIBUTING.md) |
| Novità | [CHANGELOG.it.md](CHANGELOG.it.md) | [CHANGELOG.md](CHANGELOG.md) |
| Licenze di terze parti | [docs/it/LICENZE-TERZE-PARTI.md](docs/it/LICENZE-TERZE-PARTI.md) | [docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md) |
| Glossario IT/EN | [docs/GLOSSARY.md](docs/GLOSSARY.md) | [docs/GLOSSARY.md](docs/GLOSSARY.md) |

I documenti sono scritti in italiano e tradotti: in caso di differenze fa fede la versione italiana. Questa pagina, la guida, installazione, piattaforme, Windows, macOS, sicurezza, privacy, contributi, glossario e ultime modifiche ci sono anche in
[cinese](README.zh.md), [hindi](README.hi.md), [spagnolo](README.es.md) e [arabo](README.ar.md), tradotti da un'IA e non riletti da madrelingua. La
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
decidono di fare. Nei limiti consentiti dalla legge, gli autori non rispondono di danni, perdita di dati, costi, violazioni dei termini dei provider o usi
illeciti. Usalo solo su computer e account tuoi o per cui hai il permesso, rivedi sempre le richieste di conferma e tieni
copie di sicurezza dei tuoi dati. Il progetto non è affiliato né approvato da Google, Groq, OpenRouter, Anthropic,
OpenAI, NVIDIA, Mistral, Cerebras, xAI, DeepSeek, Ollama o Tailscale; i loro servizi sono soggetti ai rispettivi termini e limiti gratuiti. Nulla qui limita le responsabilità che la legge non
permette di escludere (per esempio per dolo o colpa grave, art. 1229 c.c.) né i diritti dei consumatori.

Usando V.A.B.S accetti i termini d'uso di ogni provider che configuri (anche su età minima e usi consentiti). Con i livelli
gratuiti alcuni provider possono usare i testi inviati per migliorare i loro servizi: **non inviare dati personali di
altre persone** né informazioni riservate. I livelli gratuiti hanno limiti al minuto e al giorno: non sono illimitati.
Età minima, uso dei dati e regole per regione di ogni provider, come letti il 2026-12-14:
[Condizioni dei provider AI](docs/it/LICENZE-TERZE-PARTI.md#condizioni-dei-provider-ai).

## Gratuito e non commerciale

V.A.B.S è e resta un progetto amatoriale gratuito e non commerciale: nessuna versione a pagamento, nessun servizio a
pagamento, nessuna raccolta di sponsorizzazioni o donazioni. È rilasciato con GPL-3.0 «così com'è» (articoli 15-16). Le
segnalazioni di sicurezza sono benvenute tramite la segnalazione privata di GitHub (vedi `SECURITY.it.md`) e vengono
gestite appena possibile.

## Licenza

Copyright © 2026 bsimone0 (autore originale) e i contributori di V.A.B.S.

Distribuito con licenza [GNU GPL v3.0 o successiva](LICENSE): puoi usarlo, modificarlo e ridistribuirlo gratuitamente,
ma ogni versione modificata che condividi deve restare **open source con la stessa licenza**, **mantenere questo avviso
di copyright** e indicare che è stata modificata. Il programma è fornito «così com'è», senza alcuna garanzia (GPL-3.0,
sezioni 15-16). Chi lo usa è responsabile di rispettare le condizioni d'uso dei servizi di IA a cui si collega e le
licenze dei modelli che scarica.
Le skill in `vabs/claude_plugin/` sono adattate dal progetto caveman (Apache-2.0, © 2026 Julius Brussee, vedi
`vabs/claude_plugin/NOTICE-caveman` e `vabs/claude_plugin/LICENSE-caveman-Apache-2.0`). Licenze delle dipendenze: [docs/it/LICENZE-TERZE-PARTI.md](docs/it/LICENZE-TERZE-PARTI.md).
I nomi Google, Gemini, Groq, OpenRouter, Anthropic, Claude, OpenAI, ChatGPT, NVIDIA, Mistral, Cerebras, xAI, DeepSeek, Ollama e Tailscale sono marchi dei rispettivi proprietari e
sono citati solo per indicare con quali servizi funziona.
