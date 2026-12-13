# Sicurezza e privacy

**Lingua / Language:** Italiano · [English](SECURITY.md)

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
- **Senza gabbia** (Windows, macOS, `bubblewrap` assente): ogni comando che esegue codice chiede Sì/No con l'avviso
  «gira SENZA isolamento». Su Linux/macOS i comandi di Claude Code partono comunque senza le credenziali di
  Claude/Anthropic e le altre variabili dal nome «segreto».
- **Claude Code** è avviato solo con i permessi attivi (ogni strumento passa dalle regole di V.A.B.S), senza leggere le
  impostazioni `.claude/` del progetto e mai con `--dangerously-skip-permissions`.
- **App web**: ascolta solo su 127.0.0.1 (da fuori via Tailscale), sessioni lato server legate al dispositivo e
  revocabili, cookie HttpOnly/SameSite=Strict, protezione CSRF, Content-Security-Policy, password admin con tentativi
  limitati per dispositivo, fiducia a tempo, ospiti in una chat separata senza accesso al PC.
- **Dipendenze**: installate con hash SHA-256 verificati (`requirements.lock`).

## Limiti noti

- La gabbia non è una macchina virtuale: condivide il kernel del PC. Il filtro seccomp è scritto per x86_64: su altre
  architetture (ARM/aarch64) la gabbia gira **senza** filtro (solo namespace e regole sui file), e non è stato provato
  su ARM vero. Windows e macOS non hanno gabbia.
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
- In modalità `auto` i comandi con effetti solo nella cartella, recuperabili con «annulla», non chiedono conferma.
- Le chat sono salvate in chiaro in `~/.local/share/vabs/` (permessi 700/600).
- Dipendenze su piattaforme secondarie (vedi [docs/it/PIATTAFORME.md](docs/it/PIATTAFORME.md)): su macOS Intel
  `cryptography` 48.0.1 (avvisi noti su verifica X.509 e PKCS#7, funzioni che V.A.B.S non usa: usa solo AES-GCM ed
  EC). La voce sul PC richiede Python 3.11+: su 3.10 non si installa, così `filelock` 4.1.0 (vulnerabile) non entra mai.
- Installazione: solo pacchetti con hash verificati (`--require-hashes`), senza ripieghi; se il lock non va bene
  l'installazione si ferma. La chiavetta controlla il pip che porta (versione e SHA-256 fissati) e un manifesto SHA-256
  dei suoi file; il manifesto rileva file mancanti, modificati o aggiunti ma **non** chi modifica insieme programma e
  manifesto (non è una firma). Dettagli in [docs/it/INSTALLAZIONE.md](docs/it/INSTALLAZIONE.md).

Nessun software è sicuro al 100%: leggi cosa confermi.

## Privacy

- **Nessuna telemetria.** V.A.B.S non invia dati agli autori.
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
