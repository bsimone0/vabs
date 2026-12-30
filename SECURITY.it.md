# Sicurezza e privacy

**Lingua / Language:** Italiano · [English](SECURITY.md) · [中文](SECURITY.zh.md) · [हिन्दी](SECURITY.hi.md) · [Español](SECURITY.es.md) · [العربية](SECURITY.ar.md)

## Segnalare una vulnerabilità

Usa la segnalazione privata di GitHub del repository («Security» → «Report a vulnerability»). Non aprire issue
pubbliche e non pubblicare dimostrazioni finché la correzione non è disponibile. Indica versione (commit), sistema,
passi per riprodurre e impatto. Il progetto è mantenuto nel tempo libero: nessuna garanzia sui tempi di risposta. Le
segnalazioni possono essere in italiano o in inglese.

Versioni supportate: solo l'ultima versione del ramo principale.

## Cosa protegge V.A.B.S

- **Gabbia dei comandi** (Linux con `bubblewrap` e `passt`): ogni comando degli agenti — modelli gratuiti e Claude
  Code — gira in namespace separati (mount, processi, IPC, utente, rete). Sistema in sola lettura; si scrive solo nella
  cartella di lavoro; `/tmp`, `/run` e `~/.cache` sono privati e temporanei; la home è vuota tranne il progetto e, in
  sola lettura, gli strumenti di sviluppo. Niente D-Bus, display, ssh-agent. Su x86_64 un filtro seccomp nega un elenco
  fisso di chiamate di sistema (mount, creazione di namespace, moduli del kernel, bpf, keyring, io_uring e simili): non
  è un elenco di sole chiamate permesse. Se `systemd-run --user --scope` funziona, un cgroup limita memoria (niente
  swap) e numero di processi; la CPU ha solo un peso relativo basso (`CPUWeight`), non un tetto. I comandi hanno anche
  un tempo massimo. Stato: `./vabs.sh --diagnostica` (riga «isolamento»): una protezione non attiva sul tuo PC compare
  come avviso.
- **Rete**: chiusa nella gabbia; quando un comando ne ha bisogno chiede Sì/No e poi raggiunge solo internet pubblica
  (reti private, LAN e Tailscale in blackhole nel namespace di `pasta`, IPv4 e IPv6). Senza `passt` i comandi di rete
  girano fuori dalla gabbia solo dopo il tuo Sì, e il dialogo lo dice; un comando isolato che chiede la rete senza
  `passt` (es. `VABS_SANDBOX_NET=on`) viene rifiutato, mai con la rete del PC.
  Le ricerche web dell'agente rifiutano URL e query che contengono segreti e indirizzi non pubblici.
- **File protetti**: `.env*`, chiavi, `~/.ssh`, `~/.gnupg`, credenziali di cloud, Claude e GitHub, storici della shell,
  dati di V.A.B.S e tutto ciò che elenchi in `.agentignore` sono illeggibili da qualunque strumento (con la gabbia
  attiva anche via link simbolici, glob o script; senza, valgono solo i controlli sul testo e le conferme Sì/No). Hook e configurazione di git, `.agentignore`, `.claude/` sono in sola lettura.
- **Conferme**: comandi distruttivi, pacchetti, `sudo`, `git push`, percorsi fuori dalla cartella e cancellazioni non
  recuperabili chiedono Sì/No; `rm -rf /`, formattazioni, push forzati sono bloccati. I comandi che devono agire sul
  sistema vero girano fuori dalla gabbia **solo dopo il tuo Sì**, e il dialogo lo dice.
- **Senza gabbia** (Linux senza `bubblewrap`): ogni comando che esegue codice chiede Sì/No con l'avviso «gira SENZA
  isolamento»; i comandi di Claude Code partono comunque senza le credenziali di Claude/Anthropic e le altre variabili
  dal nome «segreto».
- **Windows** non ha gabbia e chiude (fail-closed): ogni comando della shell chiede Sì/No (anche in modalità auto), lo
  strumento Bash di Claude è rifiutato, il ponte dei permessi tra Claude e V.A.B.S ascolta solo su 127.0.0.1 con un
  segreto casuale per sessione, e le chiavi possono stare in un vault protetto da DPAPI (il tuo account Windows).
  Provato sulle macchine di GitHub e in parte su un PC Windows 11 vero.
- **Claude Code** è avviato solo con i permessi attivi (ogni strumento passa dalle regole di V.A.B.S), senza leggere le
  impostazioni `.claude/` del progetto e mai con `--dangerously-skip-permissions`. V.A.B.S non legge, non conserva e non
  passa mai token di accesso di Claude: Claude usa la tua `ANTHROPIC_API_KEY` o, dove attivo, il login tenuto da
  `claude` stesso.
- **App web**: ascolta solo su 127.0.0.1 (da fuori via Tailscale), sessioni lato server legate al dispositivo e
  revocabili, cookie HttpOnly/SameSite=Strict, protezione CSRF, Content-Security-Policy, password admin con tentativi
  limitati per dispositivo, fiducia a tempo, ospiti in una chat separata senza accesso al PC.
- **Dipendenze**: installate con hash SHA-256 verificati (`requirements.lock`).

## Impostazioni sicure di serie (controllate a ogni avvio)

L'app web ascolta solo su `127.0.0.1`; da fuori si raggiunge con Tailscale (`serve`) e, per il link pubblico, con
Funnel a tempo (di serie 3 ore, al massimo 24) che si spegne da solo. Gli ospiti (dispositivi non fidati) non possono usare
le funzioni di amministrazione (spegnimento, collegamento, token, dispositivi, note) e usano solo un elenco fisso di
modelli. `vabs/invarianti.py` controlla queste impostazioni all'avvio; se una viene allentata, V.A.B.S non parte. È una guardia contro le regressioni, non una garanzia: controlla alcune impostazioni di serie e cerca il testo «0.0.0.0» in quattro file; non dimostra che l'app sia sicura. Nel terminale (TUI/CLI) le risposte IA hanno solo l'etichetta visibile «IA»: nessun marcatore strutturato leggibile da macchina (nell'app web ci sono l'intestazione `X-AI-Generated` e il campo `ai_generated`), ma la trascrizione salvata di ogni chat, terminale compreso, marca ogni messaggio del modello con `ai_generated: true`; è una mitigazione, non una prova di conformità all'art. 50(2) AI Act: il marcatore in un file salvato non segue il testo mostrato, copiato o condiviso dal terminale, e l'affidamento sulla marcatura dei modelli a monte richiede di verificare che sia davvero conforme. V.A.B.S non produce contenuti da sé: inoltra l'output di modelli di terzi scelti dall'utente (i loro fornitori hanno i propri obblighi di marcatura); chi offre V.A.B.S ad altri deve valutare il proprio ruolo.
**Non esporre l'app a internet in modo permanente e non indebolire queste impostazioni**: la clausola «così com'è»
dell'autore non copre la colpa grave.

**App desktop.** Sul PC che ospita V.A.B.S l'app avvia il server su `127.0.0.1` e entra con un codice di collegamento usa-e-getta di 5 minuti (mai il token principale nell'indirizzo). Entra senza la password admin solo perché la lancia lo stesso utente del sistema che può già leggere `data/web_token`: stessa fiducia, nessun endpoint web nuovo. Su un altro PC l'app si collega solo a un indirizzo https (niente credenziali, niente IP numerici) e conta come un canale di dispositivi separato («App PC») con il suo principale. Il codice di collegamento non compare mai nella riga di comando del browser (paginetta locale 0600, cancellata dopo 25 s). La finestra nativa di ripiego concede il microfono solo all'origine di V.A.B.S (schema, host e porta esatti) e mai la fotocamera — su Linux/WebKitGTK; su macOS e Windows vale la richiesta di permesso del motore.

## Limiti noti

- **Chiavi a pagamento** (Impostazioni → Collegamenti): spente finché non permetti la spesa, mai usate dagli ospiti, al massimo 30
  richieste al giorno di serie, contate prima di mandarle; una chiave di Claude ha invece un tetto di 5 $ al giorno, secondo la cifra che
  riporta Claude Code (il lavoro in corso finisce, e uno fermato a metà si stima dai token). Vale anche per una chiave messa a mano nel `.env`, se non hai scelto
  `VABS_BUDGET_CLAUDE_USD_DAY`. V.A.B.S conta le richieste, non il denaro: una sola richiesta lunga può costare più di tante corte, quindi
  metti un tetto anche sul sito del fornitore. Le usano anche le deleghe, le traduzioni e i lavori programmati. Aggiungere chiavi, permettere la spesa e confermare
  le condizioni si fa solo dal browser del PC (indirizzo `127.0.0.1`, senza proxy) o da un terminale vero; chi può usare la tua sessione
  sul PC, o un tunnel SSH verso il PC, conta come te.
- Il permesso di ChatGPT (`chatgpt.json`, solo se colleghi il tuo abbonamento) è protetto dai permessi del file, non cifrato: chi può
  leggere i file del tuo utente può usare il tuo piano finché non lanci `./vabs.sh --chatgpt logout`. L'agente e i comandi nella gabbia non possono leggerlo.
- La gabbia non è una macchina virtuale: condivide il kernel del PC. Il filtro seccomp è scritto per x86_64: su altre
  architetture (ARM/aarch64) la gabbia gira **senza** filtro (solo namespace e regole sui file); su ARM la suite gira
  solo sulle macchine di GitHub. Windows non ha una gabbia completa: i comandi girano a integrità bassa e ognuno chiede Sì/No (vedi sopra). macOS usa
  `sandbox-exec` solo se una prova vera all'avvio riesce. macOS non è ancora provato su un Mac dell'utente (solo macchine di GitHub), Windows in parte. I processi lasciati in sottofondo vengono chiusi, ma su macOS uno che si stacca con `setsid` può sopravvivere. Su Windows i file delle regole (`.agentignore`, hook di git, `.claude/`) non sono in sola lettura: un comando che approvi può modificarli.
- `view_image` manda l'immagine intera a un provider gratuito: un'immagine non si può oscurare come il testo, quindi
  non mostrargli screenshot con chiavi o dati personali. Vale `.agentignore`; senza internet usa solo i modelli locali.
- `screen_control` (spento di serie; si accende da un terminale del PC con `./vabs.sh --schermo on`, oppure in Impostazioni → Privacy dall'app aperta su quello stesso PC, solo se è un dispositivo principale e con due tocchi, mai dal telefono né da internet: chi può usare il tuo PC sbloccato con l'app aperta può accenderlo; lo usano i modelli gratuiti e Claude) può cliccare e scrivere ovunque sul tuo schermo, quindi è lo strumento più rischioso: una pagina web o
  una finestra può contenere testo che cerca di guidare il modello (prompt injection). Ogni azione chiede Sì/No (anche in auto) e l'ingresso
  voce e gli ospiti sono negati, ma il Sì/No è la tua protezione: leggi cosa viene scritto. Su X11 non scrive né clicca nella finestra di V.A.B.S (non può rispondersi da solo) né clicca su finestre di password anche se non sono quella attiva. Lo screenshot è un'immagine dell'intero schermo, non
  oscurabile, e va a un modello con visione. Tienilo spento se sono visibili password, home banking o chat private. macOS/Windows/Wayland: non ancora provati.
  V.A.B.S riconosce i comandi che provano ad accenderlo, non gli script già scritti che lo fanno: quelli li ferma la gabbia, da dove i dati di V.A.B.S non si possono cambiare. Dove la gabbia non c'è, ogni comando chiede Sì/No: leggi cosa approvi.
- **Istruzioni nascoste (prompt injection)**: un file, una pagina web o l'output di un comando può contenere testo che
  inganna il modello. Gabbia, filtro e Sì/No limitano i danni, non lo impediscono: con i progetti altrui non usare `auto`.
  Quando nella chat c'è un allegato, una foto, un video o una pagina web e tu non hai chiesto di fare modifiche, in `normal` scrivere un file o salvare una nota chiede Sì/No, con scritto da dove può venire (anche un comando che non sia di sola lettura). Un indirizzo web che non hai scritto tu e che V.A.B.S non ha trovato alla lettera in una ricerca o in una pagina può portare fuori un pezzo della chat: prima di aprirlo chiede (in `auto`
  con le opzioni di sempre). Restano questi limiti:
  - se chiedi tu «crea» o «correggi», in quel turno V.A.B.S non distingue la tua richiesta da un ordine nascosto nell'allegato; che cosa è un ordine lo decide un elenco di parole, che può sbagliare;
  - con la sola pagina web (senza allegati) un percorso corto su un sito già visto si apre senza domanda; una pagina può preparare più collegamenti e far uscire qualcosa dalla scelta di quale aprire; il testo di una ricerca va al motore di ricerca;
  - i file del progetto non sono trattati come allegati: un'istruzione in un sorgente altrui può far scrivere in quella cartella (si torna indietro con `/annulla`); un comando che compone a pezzi, con variabili, il percorso di un allegato non viene riconosciuto come lettura di un allegato;
  - in `auto` le scritture non chiedono; i lavori programmati e la squadra gratuita lavorano senza queste domande; una notifica può partire senza domanda;
  - la risposta può sempre contenere frasi suggerite dall'allegato, come un consiglio o un sito.
- **Chat non è una seconda gabbia**: toglie strumenti, non rende affidabile il modello. In una Chat non ci sono comandi né accesso ai tuoi progetti (lo controlla il codice, per Claude e per i modelli gratuiti), ma il modello può
  ancora cercare sul web e aprire pagine senza Sì/No (in `normal` e `auto`), leggere e scrivere in `~/progetti/Chat`, leggere le note di memoria (degli altri progetti solo ciò che hai chiesto di ricordare, non i riassunti del lavoro; le note si dividono per nome della cartella, quindi un progetto che si chiama «Chat» le ha in comune con le Chat), leggere le tue Chat precedenti finché Impostazioni → Memoria è accesa (mai quelle di Code; se c'erano pagine web o allegati valgono le stesse cautele di una pagina). Chi parla senza password non ha né ricerca, né riassunti, né `VABS.md`, ma continua la chat aperta e può chiedere ciò che contiene, compreso quello che il modello vi ha già letto; in Code i comandi di sola lettura vedono comunque i file del progetto e chiederti conferma per un lavoro programmato, un'azione sullo
  schermo o la copia di un file in Documenti (in `auto` la copia non chiede). Un'istruzione nascosta in una pagina può quindi fargli dare una risposta sbagliata, o mettere un pezzo della conversazione nell'indirizzo che
  apre: le chiavi sono filtrate, il testo personale no. Un lavoro programmato da una Chat resta nei limiti di Chat.
  Due cose restano possibili: i comandi «/» li scrivi tu e valgono anche in Chat (per esempio `/watch` e `/jobs run`), e col controllo dello schermo acceso il modello può, dopo il tuo Sì, scrivere in qualsiasi finestra, anche in un terminale aperto.
- **Chat e Code hanno lo stesso amministratore**: chi ha in mano il tuo telefono sbloccato passa dall'una all'altra e cerca in tutti e due gli elenchi.
- **Dentro il progetto non c'è protezione dal codice**: in `normal` e `auto` i comandi che eseguono codice della cartella
  (`python3 -c`, `PYTHONPATH=.`, `PATH=$PATH:./bin`) partono senza Sì/No, perché girano nella gabbia. Possono leggere e
  modificare tutto il progetto, tranne i file protetti.
- **File delle regole**: un comando `git` che scrive (`checkout`, `merge`, `stash`) può riscrivere `CLAUDE.md` e i file
  importati senza Sì/No: dopo aver cambiato ramo in un progetto altrui, ricontrollali.
- **Windows**: l'integrità bassa limita le scritture, non le letture né la rete. Un comando che approvi può leggere i
  tuoi file e mandarli fuori: il Sì/No è la protezione vera. Sulla cartella di lavoro resta un'etichetta «low»
  (un programma .NET lì dentro può non partire; si toglie con `icacls . /setintegritylevel "(OI)(CI)M"` da quella cartella). Se avvii
  V.A.B.S come amministratore, un comando può anche eliminare file fuori dalla cartella: non farlo.
- **Permessi ricordati** («In questa chat», «Sempre»): valgono per tipo di azione o per quel comando in quella cartella. Con
  «Eseguire comandi» spento, un comando può anche scrivere file. Amministratore, rete dei comandi e ciò che esce dalla
  cartella non si ricordano mai. «In questa chat» vale fino a quando elimini quella chat o cambi modalità, anche se il servizio si riavvia (non in incognito).
- **Incognito**: niente resta sul PC, ma i modelli online ricevono il testo (a meno che accendi «In incognito solo i modelli su questo PC» in Impostazioni → Privacy), i file che chiedi di creare restano, e la chat
  si vede dagli altri dispositivi admin aperti in quel momento. Se il servizio si riavvia, va persa.
- **macOS**: il divieto su `open` e `osascript` si aggira con una copia del programma.
- **Filtro dei segreti**: riconosce i segreti noti anche in `base64`, `base32`, esadecimale, rovesciati, in codifica URL o spezzati su più
  righe. Non riconosce un segreto trasformato due volte, camuffato (`rot13`, segni fra i caratteri), diviso in pezzi lontani o più corto di 8 caratteri. Non tenere chiavi vere nel progetto: usa `.agentignore`.
- **Autocollaudo** (`--autocollaudo`): lancia fuori dalla gabbia i test di V.A.B.S stesso. Usalo solo su una copia di
  cui ti fidi.
- Il blocco delle reti private in IPv6 è provato in una rete simulata, non con un router vero.
- Senza `systemd-run --user --scope` funzionante non ci sono limiti di memoria/processi, solo il tempo massimo.
- Provato su un solo PC Linux x86_64 (Debian, kernel 6.12) con bubblewrap, passt e systemd veri; altre distribuzioni,
  politiche AppArmor/SELinux e kernel possono comportarsi diversamente. Non è un audit indipendente.
- Se la cartella di lavoro è la home (`--dir ~`), la home È il progetto: restano coperti solo i segreti noti e
  `.agentignore`. Lavora in una sottocartella.
- Gli strumenti rimontati in sola lettura (es. `~/.local/lib`, `~/.cargo`) sono leggibili per intero.
- **Configurazione di git**: perché git funzioni nella gabbia, `~/.gitconfig` e, di `~/.config/git/`, solo `config`,
  `ignore` e `attributes` sono montati in sola lettura: i comandi possono leggerli (e l'output può arrivare al
  modello). Possono contenere nome, email, alias e altre impostazioni di git.
- **Credenziali di git**: la gabbia nasconde gli archivi di credenziali che riconosce: `~/.git-credentials*` e
  `~/.config/git/credentials*` (con qualunque suffisso, anche sotto `$XDG_CONFIG_HOME`), i file indicati da
  `credential.helper store --file` e `cache --socket` nella configurazione globale, `~/.git-credential-cache/` e
  l'archivio di Git Credential Manager `~/.gcm/`, oltre a `~/.netrc`, `~/.config/gh/`, `~/.ssh/` e al portachiavi.
  La copertura vale anche con `--dir ~` e per i percorsi aggiunti a mano con `VABS_SANDBOX_HOME_ALLOW`. Un
  collegamento simbolico non la aggira: si copre il file vero a cui punta, e un file di configurazione che è un
  collegamento simbolico non viene montato. **Limiti**: non sono protetti i segreti scritti dentro la configurazione
  (per esempio un token in un URL o in `http.extraHeader`), gli helper diversi da `store`/`cache` che salvano in
  percorsi propri, né un hard link alle credenziali creato in precedenza dentro la cartella di lavoro. Non tutti i
  modi possibili di salvare credenziali di git sono coperti: se usi un sistema diverso, ricontrolla cosa è leggibile.
- L'oscuramento dei dati sensibili verso i modelli è a espressioni regolari: non riconosce segreti scritti in prosa.
- In modalità `auto` i comandi con effetti solo nella cartella, recuperabili con `/annulla`, non chiedono conferma.
- Le chat sono salvate in chiaro in `~/.local/share/vabs/` (permessi 700/600).
- La voce sul PC richiede Python 3.11+: su 3.10 non si installa, così `filelock` 4.1.0 (vulnerabile) non entra mai.
- Installazione: solo pacchetti con hash verificati (`--require-hashes`), senza ripieghi; se il lock non va bene
  l'installazione si ferma. Anche pip è fissato con il suo SHA-256 (`requirements-pip.lock`, usato da `setup.sh` e
  `install.ps1`). Dettagli in [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md).

Nessun software è sicuro al 100%: leggi cosa confermi.

## Privacy

- **Nessuna telemetria di V.A.B.S.** Non invia dati agli autori. Le connessioni di rete che apre da sé sono: i provider
  AI che configuri; DuckDuckGo e le pagine richieste, quando l'agente cerca o legge sul web; un controllo di
  connessione che apre e chiude una connessione TCP verso 1.1.1.1, 8.8.8.8 o 9.9.9.9 senza inviare dati; i download
  all'installazione o al primo uso (PyPI, Hugging Face per le voci e il modello di dettatura, alphacephei.com per i
  modelli Vosk, l'archivio di Ollama dopo la tua conferma). Claude Code, Ollama e Tailscale sono programmi separati con
  le loro pratiche sui dati (compresa un'eventuale telemetria propria), che V.A.B.S non controlla.
- **Ai provider AI** (Gemini, Groq, OpenRouter, …) arrivano i messaggi della chat e i pezzi di file o di output che
  l'agente usa, dopo l'oscuramento di chiavi e dati sensibili riconosciuti. Con i livelli gratuiti alcuni provider
  possono usare questi testi per migliorare i loro servizi: leggi i loro termini e non inviare dati di altre persone.
- **A Claude Code** (se lo usi) arriva ciò che V.A.B.S gli inoltra, con il tuo account Anthropic.
- **Modelli locali** (Ollama) e **voce** (faster-whisper, Vosk, Piper) girano sul PC: l'audio non esce.
- **Notifiche al telefono**: passano dal servizio push del browser (Google, Mozilla, Apple) cifrate end-to-end.
- **App web**: il traffico passa dalla tua rete Tailscale; il link pubblico (Tailscale Funnel) è facoltativo, a tempo,
  e i dispositivi nuovi restano in attesa finché non li approvi.
- **Dati locali**: chiavi in `.env` (600), chat e impostazioni in `~/.local/share/vabs/`, log in `logs/`, note in
  `~/vabs-vault`, istantanee private per «annulla». `.env` e `logs/` sono esclusi da git. `VABS.md` (memoria del
  progetto, con i riassunti delle chat) nasce nella cartella di lavoro: aggiungilo al `.gitignore` del tuo progetto se
  non vuoi condividerlo. Per cancellare tutto basta eliminare queste cartelle e file.
- **GDPR e leggi simili**: V.A.B.S non dichiara la conformità ad alcuna legge o norma. Questa sezione descrive cosa fa
  tecnicamente il software; se e come si applicano gli obblighi sulla protezione dei dati (per esempio se tratti dati
  personali di altre persone o fai usare l'app web a ospiti) dipende dal tuo caso e può richiedere un parere
  professionale.
