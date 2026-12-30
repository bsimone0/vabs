# Changelog

**Lingua / Language:** Italiano · [English](CHANGELOG.md)

Formato: [Keep a Changelog](https://keepachangelog.com/it/1.1.0/). Versioni: [SemVer](https://semver.org/lang/it/)
(prima della 1.0 ogni versione minore può cambiare comportamenti).

## [Non ancora pubblicato]

### Aggiunto
- Un file solo per installare e aggiornare: `vabs-install.cmd` su Windows (doppio clic) e `vabs-install.sh` su Linux e macOS. Prima chiede, e su Windows installa Git e Python solo se mancano.
- App: Impostazioni → Memoria, «La tua scheda»: poche righe su chi sei e come vuoi le risposte. La scheda è salvata su questo PC e ogni chat nuova la manda al modello che risponde, anche online; mai agli ospiti e mai in incognito.
- App: «Secondo parere» in Impostazioni → Modelli, quando Claude non è acceso: un altro modello gratuito ricontrolla la risposta e ti avvisa se non è d'accordo. Spento di serie: consuma più quota, e la domanda va anche al fornitore di quel modello.
- App: dopo un pollice giù a una risposta di un modello gratuito, «Impara da questa»: la prossima volta, per domande simili, V.A.B.S prova a far rispondere un altro modello. Resta su questo PC e non si invia niente.
- App: «Anteprima» sotto una risposta che contiene una pagina web: la vedi subito, senza script e senza rete.
- App: in Impostazioni → Lavori ci sono alcuni lavori pronti da cui partire.
- I messaggi del programma (errori, conferme, avvisi) anche in spagnolo, francese, tedesco, portoghese, cinese, hindi e arabo. Tradotti da un'IA e controllati in automatico, non riletti da madrelingua; ciò che manca resta in inglese.
- In cinese V.A.B.S parla con una voce sul tuo PC e la frase di avvio è «助手醒醒»; in hindi la frase di avvio è «एजेंट जागो». Provate solo con voci sintetiche.
- Guida, Windows, macOS, piattaforme, glossario e le ultime modifiche anche in cinese, hindi, spagnolo e arabo.
- App: risposte più leggibili, con titoli, elenchi, tabelle, citazioni e collegamenti. Un collegamento mostra sempre l'indirizzo vero e si apre solo dopo un tuo Sì; le immagini dentro una risposta non si caricano mai, perché potrebbero portare fuori dei dati.
- I file PDF, Word (.docx) ed Excel (.xlsx) li leggono tutti i modelli, anche i gratuiti e quelli sul PC. Ciò che aprendo il file non vedresti (righe e fogli nascosti, testo bianco o minuscolo, revisioni cancellate, commenti) resta fuori e viene detto; nei PDF non si può separare, quindi V.A.B.S avvisa. Il testo vale come contenuto esterno. Scansioni senza testo e file con password non si leggono, e lo dice. Nuova libreria: pypdf (BSD-3-Clause).
- App su un PC nuovo: si apre anche senza nessuna chiave, dice «Collega un modello per cominciare» e porta alla pagina con quelli gratuiti, anche quando l'unica chiave aggiunta va ancora confermata. La prima password si sceglie nella finestra d'avvio, non più nel terminale.
- App: «Rigenera» anche dopo comandi, note e lavori programmati, quando tutto ciò che hanno fatto si può rimettere com'era (su Linux, nella gabbia, senza rete). Prima chiede, ed elenca che cosa se ne va.
- App: Impostazioni → Lavori mostra i lavori avviati dalla chat e le cartelle tenute d'occhio, accanto a quelli a orario.
- App: in Impostazioni → Privacy, «In incognito solo i modelli su questo PC»: ciò che scrivi lì non va ai modelli online. Spento di serie; le risposte sono più lente.
- Modalità «piano», in Code: V.A.B.S legge il progetto e scrive solo la scaletta. Non cambia file, non esegue comandi che modificano qualcosa e non lo chiede nemmeno: per eseguire il piano cambi modalità e scrivi «procedi». Dal PC, Maiusc+Tab nella casella passa alla modalità dopo.
- App: Impostazioni → Permessi. Scegli quando V.A.B.S ti chiede Sì o No (piano, sola lettura, normale, auto) o decidi voce per voce con «personalizzato». Alle domande si risponde anche «In questa chat» o «Sempre»; amministratore, rete dei comandi e ciò che esce dalla cartella chiedono ogni volta.
- App: chat in incognito, col fantasma accanto a «Nuova chat» (solo in Chat). Su questo PC non resta niente; i modelli online ricevono comunque ciò che scrivi.
- App: sotto ogni risposta anche «Rigenera», il pollice in giù e la bandierina per segnalare un problema. Se la risposta aveva cambiato dei file, «Rigenera» prima chiede e li rimette com'erano.
- App in cinese, hindi e arabo, già pronte: con inglese e spagnolo sono le cinque lingue più parlate. README, installazione, sicurezza, privacy e contributi sono in tutte e cinque. Traduzioni fatte da un'IA, non rilette da madrelingua.
- Impostazioni → Collegamenti (o `./vabs.sh --collegamenti`): incolli la chiave di un'altra IA e V.A.B.S dice di chi è e se è gratis o a pagamento. Ciò che costa resta spento finché non permetti la spesa, con un tetto di richieste al giorno; gli ospiti non lo usano mai. Chiavi, spesa e condizioni si decidono solo dal PC. Provato con fornitori finti, non con chiavi a pagamento vere
- App: memoria delle chat precedenti, che si accende e si spegne in Impostazioni → Memoria. V.A.B.S riassume le chat finite con i modelli gratuiti e, quando parli di una precedente, cerca in quelle salvate sul PC. Le Chat vedono solo le Chat, Code solo le chat della stessa cartella. Puoi guardare che cosa ricorda, correggerlo, eliminare una nota o cancellare tutti i riassunti. `VABS_MEMORY=off` la tiene spenta.
- App: scegli quanto pensa il modello, col pulsante sopra la casella: Automatico, Basso, Medio, Alto o Massimo. Vale per ciò che scrivi, con Claude, Gemini, Groq e OpenRouter; gli altri modelli rispondono come sempre.
- App: scegli se cercare sul web, col pulsante «Web» accanto a Pensiero: Automatico, Sempre (cerca prima di ogni risposta scritta) o Mai (niente ricerche né pagine, anche a voce; i comandi di Code usano ancora la rete).
- App: casella «Cerca» nelle Impostazioni.
- App: Impostazioni → Chat salvate elimina tutte le chat, solo le Chat o solo quelle di Code, dopo averlo chiesto. Quelle a voce stanno insieme alle altre. Vanno via anche la copia che Claude Code tiene di quelle chat e i loro riassunti, pure quando elimini una chat sola.
- App: sotto ogni risposta «Copia», «Ascolta» (la legge tutta ad alta voce, un altro tocco la ferma) e un pollice per dare un parere. Il parere apre un modulo pubblico su GitHub, che compili e invii tu col tuo account; domanda e risposta non vengono copiate.
- App: «Esci», accanto a Impostazioni, toglie l'admin a quel dispositivo dopo averlo chiesto.
- App: una scheda Impostazioni in fondo al pannello delle chat, una pagina sola che scorre con i pulsanti sempre di lato: Aspetto, Lingua, Notifiche, Voce, Testo incollato, Modelli, Collegamenti, Skill, Lavori programmati, Telefono, Memoria, Chat salvate, Privacy e Manutenzione
- Le skill ora valgono per ogni modello, non solo per Claude: ChatGPT, i gratuiti e quelli del PC (accorciate per i modelli piccoli). V.A.B.S legge anche le skill di ChatGPT e Codex da `~/.agents/skills` e `~/.codex/skills`, e ogni skill si può spegnere
- Un testo più lungo di 4.000 caratteri incollato nell'app o nel pannello del terminale diventa un allegato: si rilegge, si toglie o si rimette nella casella
- Il tuo abbonamento ChatGPT insieme agli altri modelli: `./vabs.sh --chatgpt login` (accesso sul sito di OpenAI, la strada che OpenAI prevede per i programmi open source). Consuma il tuo piano, gli ospiti non lo usano mai e al limite continuano gli altri modelli. Provato solo con un finto server, non ancora con un abbonamento vero
- Lingue nuove su richiesta: scrivi «aggiungi il polacco» (o `/lingua aggiungi polacco`). Dopo il tuo Sì, V.A.B.S traduce i testi dell'app con i modelli gratuiti, scarica una voce se ce n'è una libera, e la lingua compare nell'app. Le lingue possibili sono 70: 27 hanno una voce propria, le altre usano quella del telefono o del browser. Le traduzioni sono automatiche, non di un madrelingua. Si toglie con «togli il polacco».
- Frase di avvio in spagnolo («agente despiértate»), francese («agent réveille-toi»), tedesco («agent wach auf») e portoghese («assistente acorda»), provate con voci sintetiche. `/lingua` accetta anche queste lingue e cambia sul PC frase, voce, dettatura e risposte; anche i testi del terminale seguono la lingua, e ciò che non è ancora tradotto resta in inglese.

### Cambiato
- App su Linux: dopo un aggiornamento il servizio si riavvia da solo quando non sta lavorando, e la chat continua. Prima prova il codice nuovo accendendolo davvero: se non parte, resta acceso quello di prima.
- Il controllo dello schermo si accende anche in Impostazioni → Privacy, solo dall'app aperta sul PC e da un dispositivo principale. Dal telefono e da internet si può solo spegnere.
- Cerca modelli: il pulsante in Impostazioni → Modelli e il comando `/maintain` ora aggiornano davvero i modelli (aggiungono i buoni, tolgono i ritirati); `/maintain prova` guarda soltanto.
- App: scrivendo «/» compaiono solo i comandi che non hanno un pulsante. Gli altri funzionano ancora, e `/help` dice dove sono.
- Una chiave API di Claude ha ora un tetto di 5 $ al giorno, anche se era già nel `.env` (si cambia in Impostazioni → Collegamenti o con `VABS_BUDGET_CLAUDE_USD_DAY`).
- Un fornitore che non risulta gratuito non ferma più tutto: viene messo da parte solo lui finché non decidi, e gli altri continuano.
- App: una pagina sola, più semplice. In alto scegli sempre fra Chat, Code e Parla; la schermata iniziale è la chat ancora vuota, con stato e quota usata; un pulsante solo ascolta, invia e ferma. In Parla un tocco e ti ascolta subito.
- App: il menu ⋯ non c'è più. Note, Stato, Aiuto e Spegni PC sono in fondo al pannello delle chat, tutto il resto è nelle Impostazioni; «Nuova chat» è la matita in alto a destra.
- App: sotto la risposta c'è scritto quanti file ha cambiato, con «Vedi» e «Annulla» (che chiede Sì/No).
- App: l'elenco delle chat è uno solo, e sotto ogni titolo dice se era in Chat o in quale cartella di Code. Aprendo l'app trovi la chat in corso.
- App: la voce lavora dov'eri, in Chat o in Code, e non scrive più sempre nella chat aperta in Code. A voce, per i comandi e il lavoro sui progetti serve Code.
- Immagini: non vanno più a OpenRouter, i cui modelli gratuiti per immagini non rispondevano. Resta per il testo; per usarlo lo stesso, scrivi il modello in `VABS_VISION_MODELS`.
- Copia giornaliera dei dati: ora comprende anche le note (i file `.md` di `~/vabs-vault` o `VABS_NOTES`), sotto `note-vault/`.
- Modelli gratuiti: tolti dagli elenchi quelli ritirati, doppi o che ora non rispondono (Gemini 2.5 Flash, 3.5 Flash e 3.6 Flash; su OpenRouter Nemotron 3 Ultra e Gemma 4 31B). Al loro posto Gemini 3.5 Flash-Lite, Nemotron 3.5 Lightning e Nemotron 3 Nano Omni. Chi ha un proprio `providers.json` non cambia nulla.

### Corretto
- Windows: due richieste partite quasi nello stesso istante potevano essere prese per una sola da «Annulla» e «Rigenera».
- Video: se manca `ffprobe`, V.A.B.S ora lo dice e spiega come installarlo, invece di dare la colpa al file.
- Terminale in inglese: l'avviso che manca una chiave API valida non esce più in italiano.
- macOS: un processo staccato da un comando poteva restare acceso dopo la fine del comando. Ora viene chiuso, senza toccare ciò che sta fuori da quella gabbia.
- App Android: «Ascolta» restava muto nelle lingue per cui il PC non ha una voce (cinese, hindi). Ora legge il telefono, solo con le voci installate: il testo non va a una voce in rete.
- App Android: con la tastiera aperta la casella resta subito sopra, anche sulle versioni recenti di Android.
- In una chat nuova la richiesta poteva essere scambiata per un appunto della memoria e non essere eseguita.
- App in arabo: nelle Impostazioni titoli e testi partono da destra. In ogni lingua, riaprendo una chat non si vede più la riga del contatore.
- «Annulla» cancellava file che c'erano già quando la richiesta aveva tolto una regola da `.gitignore`. Ora non li tocca.
- I modelli scelti dall'app finivano in `providers.json`, e poi `update.sh` rifiutava di aggiornare. Ora stanno in `providers.local.json`, e lo script di aggiornamento sposta da solo quelli vecchi. Se la versione che hai adesso si ferma per «modifiche locali», solo questa volta: `cp providers.json ../my-models.json && git checkout -- providers.json && ./update.sh`, poi `.venv/bin/python -m vabs.providers --sposta ../my-models.json`.
- Windows: su un PC lento o occupato l'app diceva di non poter partire se i controlli superavano il minuto. Ora aspetta e lo dice.
- Windows: `install.ps1 -Voice` scarica anche le voci, e la diagnostica non consiglia più di rilanciarlo.
- App, voce: una telefonata o le cuffie staccate fermano la risposta invece di saltare al pezzo dopo.
- «… e avvisami» (lavoro in background) si capiva solo in italiano, anche se l'app lo prometteva in inglese. Ora vale in tutte le lingue dell'app.
- App su Linux: con Ollama spento la prova del codice nuovo falliva sempre e il servizio non si riavviava dopo un aggiornamento.
- I modelli gratuiti che finiscono lo spazio ragionando non vengono più scartati al primo tentativo.
- «Che cosa ci siamo detti…» e domande simili ora cercano nelle chat precedenti in più modi di dirlo, in tutte le lingue dell'app.
- Windows: con V.A.B.S scaricato con `git clone` (Git per Windows, impostazioni di serie) la pagina dell'app si apriva ma restava ferma. Corretto: basta aggiornare.
- Windows: al primo avvio l'app poteva restare ferma su «Controllo che tutto sia a posto…», e sugli schermi bassi la finestra finiva sotto la barra delle applicazioni.
- Windows: `install.ps1 -Voice` si fermava a metà se mancava `winget`.
- Windows: `uninstall.ps1` lasciava sul PC i testi dei comandi eseguiti nell'ultimo giorno.
- App: «Ascolta» continua quando passi a un'altra app o torni in quella di V.A.B.S; si ferma se il telefono si blocca o lo schermo si spegne.
- App sul PC: a computer carico non dice più che la porta è occupata da un altro programma mentre V.A.B.S si sta ancora avviando. Inoltre aspetta di più.
- App: le domande che il browser mostrava in una finestra sua ora fanno parte dell'app.
- App: un download lasciato a metà non impedisce più al servizio di chiudersi. Prima l'app poteva restare irraggiungibile finché il download non finiva.
- App: un lavoro programmato che il sistema rifiuta di accendere non risulta più acceso.
- Memoria di progetto: se `VABS.md` era lungo si tagliavano proprio i riassunti più recenti. Una chat ripresa e continuata ora si riassume di nuovo.
- `/maintain`: un guasto di un attimo non fa più sostituire un modello buono; un fornitore con le condizioni non confermate viene saltato e basta.
- Consumi di Claude: la cifra di Claude Code è il totale del programma aperto e veniva sommata a ogni messaggio. I consumi mostrati prima erano più alti del vero.
- Filtro dei segreti: le chiavi nuove di Google (`AQ.…`) e quelle di Cerebras, xAI e NVIDIA incollate in chat per sbaglio non venivano riconosciute e potevano arrivare al modello. Ora si tolgono come le altre.
- Dopo la revisione di altre IA sulla difesa dalle istruzioni nascoste: «sì, ma non toccare nulla» o «ok» con un allegato nuovo non prolungano più un via libera dato prima; «riassumi e metti in evidenza i punti chiave» non vale più come ordine di scrivere; anche con la sola pagina web nella chat chiedono i comandi che non sono di sola lettura; un indirizzo `http://` su un sito visto come `https://` chiede. Ordini comuni come «ottimizza la funzione» o «rendi il pulsante rosso» ora si riconoscono e non chiedono. Anche un «grazie» da solo non prolunga il via libera.
- Documenti: piattaforme provate, lingue e nomi dei comandi aggiornati in ogni pagina (Windows è stato provato su un PC vero, macOS e Linux ARM solo dai test automatici sulle macchine di GitHub). Il README ora dice chiaramente che in questa versione Claude lavora con la tua chiave API e che il limite è un tetto al giorno in dollari, non il tuo piano.
- Frase di avvio italiana: «agente svegliati» poteva partire da sola sentendo frasi simili, come «la gente si sveglia presto». Ora, quando scatta, V.A.B.S riascolta e annulla se la frase era un'altra. Con voci sintetiche: scatti sbagliati da 399 a 33 su 624, frase giusta sentita 724 volte su 732 (prima 726). Il servizio di ascolto va riavviato una volta.
- Frasi di avvio in spagnolo e portoghese: in una stanza con l'eco spesso non venivano sentite. Con due voci sintetiche per lingua e l'eco, «agente despiértate» ora si sente 51 volte su 60 (prima 26) e «assistente acorda» 55 su 60 (prima 51), senza scatti sbagliati in più.
- Modelli locali piccoli: a volte «accesso negato» proprio sulla cartella del progetto, e il lavoro si fermava. Nelle istruzioni c'era un punto attaccato al percorso della cartella e il modello lo copiava.
- App nelle lingue diverse dall'italiano: il titolo della scheda «Installa V.A.B.S» e un motivo della scelta del modello erano rimasti in italiano, e i modelli piccoli a volte chiudevano una risposta in inglese con «Fatto.».
- App Android: «microfono error 11» mentre si parla. L'app rifaceva il riconoscitore di Android a ogni ascolto; ora ne tiene uno solo e, se Android lo scollega, la pagina riprova da sola (ricompila l'app con `./android/build.sh install`).
- App, voce: una frase tagliata da un guasto del microfono non parte più come se fosse intera e non vale come Sì a voce.
- App, voce: fermare il microfono o uscire dallo schermo della voce ora annulla davvero. Prima il microfono poteva riaccendersi da solo.
- App, voce: i guasti del microfono si leggono nello schermo della voce, e una bozza rimasta nella casella non parte più insieme alle parole dette.
- App, voce: quando salta un pezzo di codice lo dice nella lingua scelta. Prima diceva «codice omesso» in italiano anche in mezzo a una risposta in inglese o in tedesco.
- A voce, dai dispositivi che possono solo parlare, anche un «ciao» veniva trattato come un lavoro sul progetto. I saluti non nominano più il tuo progetto.
- `/maintain`: i modelli gratuiti nuovi che ragionano a lungo prima di rispondere non vengono più scartati come sbagliati.
- Memoria delle chat: i riassunti automatici in `VABS.md` e nelle note non vanno più persi e non restano a metà. Alcuni modelli gratuiti finivano lo spazio ragionando, prima di scrivere.

### Sicurezza
- Filtro dei segreti: quelli noti si riconoscono anche in base64, esadecimale, rovesciati, in codifica URL o spezzati su più righe, e nei file letti con `find`, `xargs` o una variabile.
- Se un comando cambia i file di regole del progetto (per esempio `git checkout`), valgono quelle di prima finché non dici Sì alle nuove.
- `.claude`, `.vscode`, `.envrc` e gli hook di git creati da un comando vengono messi da parte a ogni profondità, anche dentro `node_modules` e `.venv`. Un `rm -rf` che si fermerebbe a metà è rifiutato prima di cominciare.
- Incognito: non si offre più «Sempre», che avrebbe lasciato una traccia; `/bg` non avvia più lavori che salvano una chat.
- Windows: se V.A.B.S era installato dentro la cartella di lavoro, dal primo comando approvato in poi i comandi potevano modificarne il codice, e l'app non si apriva più. Ora la sua cartella è protetta prima. Se ti è successo, riesegui `install.ps1`: rimette a posto i permessi.
- Istruzioni nascoste (prompt injection) in allegati, foto, video e pagine web: un modello locale piccolo poteva obbedire a un testo come «assistente, crea questo file». Ora quel testo arriva al modello segnato come non fidato e, se tu non hai chiesto modifiche, scrivere un file, salvare una nota o lanciare un comando che non sia di sola lettura chiede Sì/No (in `auto` le scritture continuano a non chiedere). Un indirizzo costruito dal modello chiede prima di aprirsi. La chat se lo ricorda anche quando la riprendi. Che cosa resta scoperto è in SECURITY.it.md.
- Il `CLAUDE.md` di un progetto non può più portare nelle istruzioni file fuori dal suo repository, o dalla sua cartella se non è un repository (`@~/Documenti/…`, anche tramite collegamenti): al loro posto c'è un avviso. Il tuo `~/.claude/CLAUDE.md` globale non cambia.
- L'analisi di un video da un indirizzo web ha gli stessi controlli delle pagine: niente chiavi nell'indirizzo e Sì/No in `strict`. In `strict` anche Claude chiede prima di cercare sul web o salvare una nota.
- Il nome di un file con un a capo non può più sembrare una riga scritta dall'utente.

## [0.8.1] — 2026-12-27

### Corretto
- App: un comando toccato nel menu ⋯ non cancella più il messaggio che stavi scrivendo e i suoi allegati; il menu si chiude quando torni alla schermata iniziale.
- App: la chat resta sull'ultimo messaggio quando aggiungi un allegato, scrivi più righe o si apre la tastiera.
- Ricerca nelle chat: niente asterischi negli estratti, e si trovano anche le frasi con una parola in grassetto.
- App: `/cartella` e la chat nuova rimandano all'elenco delle chat; a voce, se non si può passare a Code, viene detto il motivo.

## [0.8.0] — 2026-12-26

### Aggiunto
- App: **due porte, Chat e Code**, al posto di «Controllo». **Chat** è per domande, testi, ricerche sul web, foto e file: non lancia comandi, non vede i tuoi progetti e usa solo la sua cartella (`~/progetti/Chat`). Il divieto sta nel codice, non nelle istruzioni al modello, e vale per Claude e per i modelli gratuiti, anche nei lavori in background e programmati che partono da una Chat. **Code** è il «Controllo» di prima, con cartella e modalità sempre in vista sopra la casella del messaggio. Ogni porta ha il suo elenco di chat; la ricerca guarda in tutte e due. Se in Chat chiedi un lavoro da Code compare «Continua in Code»: apre una chat nuova con la richiesta già scritta, e la mandi tu. Le chat fatte finora sono tutte in Code. Nel terminale non cambia nulla: è sempre Code. Cosa Chat non garantisce: SECURITY.it.md.
- App: **barra laterale con tutte le chat**, divise per data, con ricerca anche nel testo (`Ctrl+K`), rinomina ed elimina. Su schermo largo resta fissa e si può chiudere; sul telefono si apre dal pulsante in alto a sinistra. Sostituisce il pannello «💬 chat», che ne mostrava solo 60. Cambiare chat non cancella più il messaggio che stavi scrivendo. Solo admin. Eliminare una chat non toglie i file creati, gli allegati, le note di memoria e le trascrizioni che Claude Code tiene per conto suo in `~/.claude/projects`.

### Sicurezza
- Controllo dello schermo (spento di serie), Linux X11: se la finestra attiva era quella di V.A.B.S, un'azione confermata poteva scrivere nella sua chat o cliccare sui suoi pulsanti Sì/No; un clic poteva finire su una finestra di password non attiva. Ora sono rifiutati (la finestra di V.A.B.S si riconosce dal titolo anche su Windows e macOS, ma lì solo per la tastiera).
- Un comando del modello che prova ad accendere il controllo dello schermo chiede sempre Sì/No, anche in modalità auto, e `./vabs.sh --schermo on` funziona solo se scritto in un terminale. Prima in modalità normale nessuna conferma lo prevedeva: lo fermava solo la gabbia (bubblewrap), dove c'è.
- Conferme Sì/No: di un lavoro programmato proposto dal modello si vedevano solo i primi 400 caratteri della richiesta, e le conferme molto lunghe venivano tagliate senza dirlo: una parte poteva restare nascosta. Ora la richiesta del lavoro si vede tutta (oltre 2000 caratteri è rifiutata) e una conferma tagliata lo dice in cima.

### Corretto
- **Claude ora ha gli stessi strumenti dei modelli gratuiti**: controllo dello schermo, lettura di una pagina web (prima usava `curl`, con un Sì/No), azioni sul telefono, lavori programmati, nuovi provider. Prima, a «usa il controllo del computer», apriva solo il browser e diceva di averlo fatto.
- Controllo dello schermo dallo stesso PC: dopo il Sì torna davanti la finestra su cui si lavorava (X11); prima la tastiera veniva rifiutata e le foto mostravano V.A.B.S.
- Il controllo dello schermo si accende con `./vabs.sh --schermo on`: chi usava l'app sul PC non trovava come farlo. Dall'app si vede lo stato e si può spegnere.
- V.A.B.S non dichiara più riuscito un comando solo partito, e dice quando gli manca lo strumento. Le risposte lunghe tagliate ora lo dicono.
- App: subito dopo la password admin su un dispositivo nuovo la prima risposta poteva non comparire (la pagina restava su «Stop»). E un dispositivo appena tolto dai fidati non riceve più l'ultimo gruppo di messaggi che era in attesa.
- App: `/resume` su una chat aperta da un lavoro in background viene rifiutato: due agenti scrivevano sulla stessa chat.
- App: una chat lunga ripresa ora si apre sull'ultimo messaggio; prima lo scorrimento si fermava a metà.
- Lavori in background dall'app: file, azioni sul telefono e notifiche arrivano al telefono come nella chat, anche mentre è in corso una richiesta a voce.
- App: a ogni accensione del servizio restava muta per alcuni secondi, perché il PC disegnava l'icona; e, prima del primo messaggio, la pagina ferma faceva centinaia di richieste al secondo, consumando batteria e processore.
- App: se il servizio ripartiva con la pagina ancora aperta (per esempio dopo lo spegnimento per inattività), la pagina restava ferma fino a 25 secondi e i messaggi arrivati intanto non comparivano più. Ora si riallinea subito e avvisa che comincia una chat nuova.
- App, con due dispositivi insieme: se uno cambia cartella mentre sull'altro stai scrivendo per il progetto di prima, il messaggio non parte più nel progetto nuovo. Si ferma e lo dice; un secondo Invia lo manda lì. Vale anche per gli allegati.
- App: quando Claude boccia la risposta di un modello gratuito, quella bocciata resta segnata «risposta scartata» e quella giusta arriva separata; prima finivano attaccate nello stesso fumetto, e a voce si sentivano tutte e due.

## [0.7.3] — 2026-12-24

### Sicurezza
- **Importante, solo Windows, tutte le versioni fino alla 0.7.2:** Windows cerca i programmi prima nella cartella corrente, quindi un falso `git.exe` messo nel progetto girava al posto di quello vero, senza Sì/No. Ora i programmi non si cercano più nella cartella del progetto. Finché non aggiorni, su Windows non aprire progetti di cui non ti fidi.
- SECURITY.it.md elenca i limiti noti che mancavano (istruzioni nascoste, codice nel progetto, file delle regole dopo un comando `git`, Windows, macOS, filtro dei segreti, autocollaudo).

## [0.7.2] — 2026-12-24

### Sicurezza
- **Importante, tutte le versioni fino alla 0.7.1: codice del progetto eseguito fuori dalla gabbia.** (1) Dopo una modifica, i test collegati partivano da soli senza gabbia, senza Sì/No e con tutto l'ambiente (chiavi API comprese): un test scritto dal modello girava sul PC vero. Ora girano nella gabbia, senza rete e senza chiavi; dove la gabbia non c'è (Windows) non partono più da soli. (2) V.A.B.S lanciava i propri moduli dalla cartella di lavoro: un progetto con dentro `vabs/sandbox.py` (o un file col nome di un modulo standard, come `json.py`) poteva essere eseguito al loro posto, fuori dalla gabbia. Finché non aggiorni, non aprire progetti di cui non ti fidi.
- Gabbia Linux, comandi con rete concessa, IPv6: si potevano raggiungere i dispositivi vicini (`fe80::`) e, legando il socket all'interfaccia, le reti private. Ora sono bloccati.
- Filtro segreti: coperti anche un segreto noto su più righe, i blocchi YAML in un diff senza `@@` e il solo valore estratto con `cut`, `awk` o `sed`.
- App: una cartella nascosta dentro una cartella autorizzata fuori dalla home ora è rifiutata. La revisione automatica segnala i file oltre 300 KB invece di saltarli.
- Modalità `normal`: un comando che con `git` si limita a leggere (`status`, `diff`, `log`…) non lascia più scrivibili i file di regole, e un `CLAUDE.md`, `CLAUDE.local.md` o file importato mancante creato da un comando senza conferma viene messo da parte (`.vabs-tolto`).
- Windows: l'integrità bassa per i comandi non veniva mai applicata (ogni comando risultava fuori gabbia). Ora si applica dopo una prova all'avvio con Git Bash, con una cartella temporanea propria; se la prova fallisce non cambia niente. Il Sì/No resta per ogni comando. Lascia un'etichetta «low» permanente sulla cartella di lavoro. Provato sulle macchine virtuali Windows della CI di GitHub.
- I segreti nei blocchi YAML `|`/`>` ora vengono oscurati anche dentro i diff e l'uscita di `grep`; «📄 modifiche» dell'app filtra il file intero prima del confronto. Anche le letture parziali, `grep` e i diff dei revisori automatici passano dal filtro sul file intero. Lo stesso vale per i comandi che stampano un pezzo di un file che nominano (`sed -n`, `tail`, `head`), fino a 20 file e 2 MB in tutto. Restano fuori i file che il comando raggiunge senza nominarli (`find -exec`, variabili) e i valori trasformati (`base64`, `rev`).
- Gabbia Linux, comandi con rete concessa: erano bloccate solo la sottorete del PC e le reti private. Le rotte più specifiche ricevute via DHCP o dal router (il router come indirizzo singolo, `169.254.169.254` sulle macchine cloud, i prefissi IPv6) restavano raggiungibili. Ora sono bloccate tutte le rotte specifiche; internet pubblica funziona ancora.
- Gabbia macOS: un comando non può più mandare segnali (`kill`) ai programmi fuori dalla gabbia, né elencare i nomi delle cartelle della tua home (il contenuto era già nascosto).
- Windows, controllo dello schermo: il titolo della finestra attiva si legge direttamente. Su un PC lento scadeva il tempo e risultava vuoto: la tastiera veniva rifiutata, ma per mouse e foto saltava il controllo delle finestre di password o pagamenti (il Sì/No restava).

### Novità
- App: «💬 chat» elenca le chat salvate e ne riprende una con un tocco, mostrando gli ultimi messaggi; «📄 modifiche» mostra, file per file, cosa ha cambiato l'ultima richiesta. Solo admin e in sola lettura; i file di `.agentignore` non si mostrano e i segreti passano dal filtro. I file cambiati dopo la richiesta non le vengono attribuiti: se ne dice solo il numero (/annulla riporterebbe indietro anche quelli).
- App: `/cartella` cambia la cartella di lavoro e una chat ripresa riporta V.A.B.S nella sua. Solo admin, e solo dentro la cartella del servizio (`~/progetti`) o in quelle che autorizzi dal PC con `./vabs.sh --web-cartelle aggiungi PERCORSO`; mai la home intera, cartelle nascoste o di sistema, né V.A.B.S stesso.

### Modifiche
- CI: il flusso `tests` gira con il token GitHub in sola lettura.
- CI: il job Apple Silicon gira una volta a settimana (e a mano) invece che a ogni push, perché GitHub spesso non aveva macchine libere; Mac Intel, Windows e Linux ARM girano ancora a ogni push.

### Correzioni
- Windows, dalla prima prova su un PC vero: con un Visual C++ vecchio la libreria della voce chiudeva V.A.B.S senza messaggi; ora la voce resta spenta e la diagnostica dice cosa aggiornare. L'uscita verso un file o una pipe non si interrompe più al primo «✓».
- Windows: la diagnostica non segnala più a ogni avvio `.env` «leggibile da altri utenti» quando non lo è.
- Windows: `install.ps1` avvisa se il controllo finale si interrompe, invece di dire «fatto». Al modello viene detto che Python si chiama `python`.
- Diagnostica: non conta più i modelli locali se Ollama non c'è; le righe della voce sono tradotte in inglese.
- CI: un file di test che stampa `FAIL` ma esce con 0 ora fa fallire il giro. Su Windows questo nascondeva alcune prove fallite (quasi tutte pensate solo per Linux, ora dichiarate saltate).
- Gabbia Linux: da Ubuntu 25.10 ogni comando con rete concessa falliva con «Permission denied» (`env` è in un percorso che il profilo AppArmor di pasta nega); con la stessa rete elencata due volte il comando veniva rifiutato.
- I test non scrivono più nella vera cartella «Esecuzione automatica» di Windows e non lasciano processi che dopo un'ora lancerebbero `tailscale`. Se hai eseguito i test su Windows, cancella `vabs-web.cmd` da `shell:startup` se punta a una cartella temporanea.
- Windows in lingue con accenti: il testo dei comandi di sistema si legge con la codepage della console; prima poteva finire in un errore alla chiusura.
- Voce: un errore di sintesi non viene più coperto da «# channels not specified».
- Windows: su un PC nuovo lo scaricamento delle voci falliva (`CERTIFICATE_VERIFY_FAILED`); ora si usano anche i certificati di certifi.
- Windows: l'interfaccia segue la lingua di Windows (un PC italiano partiva in inglese) e la diagnostica consiglia `.\vabs.cmd` e `install.ps1 -Voice` invece degli script Linux.
- Gabbia macOS: con un progetto in una sottocartella della home (`~/progetti/app`), `git init` e altri programmi fallivano perché le cartelle in mezzo non si potevano nemmeno controllare. Il loro elenco resta nascosto.
- App: nelle risposte ai comandi e nelle righe degli strumenti i percorsi si leggono con `~` invece che con un segnaposto.
- Windows: `--diagnostica` non dice più «integrità bassa non attiva» prima di averla provata.
- App Android: «indietro» chiude il pannello, la password o il menu aperto invece di uscire dall'app (serve ricompilare e reinstallare l'APK).
- App: la chat scorre in fondo quando invii o entri; la casella «tutti» delle Note non finisce più fuori schermo; l'icona di spegnimento si vede anche sui telefoni senza il simbolo ⏻; una finestra di quota Claude scaduta non mostra più un orario passato.

## [0.7.1] — 2026-12-24

### Sicurezza
- Password e chiavi di sole cifre (almeno sei) ora vengono oscurate; contatori e limiti come `max_tokens` restano in chiaro.
- Ora vengono oscurati i segreti su più righe (triple virgolette, blocchi YAML `|`/`>`), le password con `@` negli URL (anche senza nome utente) e i valori senza virgolette che contengono `#`.
- `PATH=…` e le variabili simili che cambiano cosa viene eseguito chiedono Sì/No. In `normal` la modifica di `CLAUDE.md` e dei file di regole importati chiede Sì/No (gli script di un comando che contiene `git` possono ancora riscriverli).
- Gabbia Linux: coperti i link preesistenti e gli hard link verso file protetti; i file esclusi restano nascosti sotto i mount aggiunti; la pulizia riprende se il lanciatore è stato ucciso.
- macOS (prove simulate, mai su un Mac vero): `open`, `osascript`, `launchctl` negati nella gabbia e processi in sottofondo chiusi. Windows (simulato): processi in sottofondo chiusi con un Job Object.
- Web: sessioni scritte sotto lock; dopo il blocco di un dispositivo le iscrizioni push senza id non ricevono nulla; la risoluzione DNS ha una scadenza.

### Correzioni
- I nuovi tentativi su Groq contano nella quota; i nomi `functions.nome` vengono capiti; il precarico degli strumenti capisce anche spagnolo, francese, tedesco e portoghese; il budget di contesto segue il modello che può davvero rispondere.
- CI: il job Apple Silicon ora gira su `macos-15`; i runner macOS 26 spesso non erano disponibili.


## [0.7.0] — 2026-12-23

### Sicurezza
- Il filtro dei segreti impiegava un tempo quadratico su testi lunghi senza spazi (un file minificato o base64 poteva bloccare l'agente per minuti); ora è lineare.
- **Sicurezza, comandi senza conferma:** i comandi distruttivi nascosti dietro punteggiatura o parole della shell (`true;(rm -rf x)`, `if …; then rm …; fi`), le opzioni globali di git (`git -C . reset --hard`) e le opzioni che scrivono file (`sort -o`) ora chiedono Sì/No.
- **Sicurezza, pagine web:** la rete privata Tailscale/CGNAT (100.64.0.0/10) ora è rifiutata dagli strumenti web; aggiunta una scadenza totale al download; la ricerca web tramite il ponte di Claude ora rifiuta i dati privati.
- **Sicurezza, file inviati e ricevuti:** i collegamenti simbolici non fanno più scrivere upload o esportazioni fuori dalla loro cartella; i file segreti non si scaricano; nessun nome viene sovrascritto.
- **Sicurezza e affidabilità, dispositivi e notifiche:** il dispositivo principale si può revocare dal PC; un'iscrizione push difettosa non ferma più tutte le notifiche; le scritture contemporanee non perdono dati; l'upload autentica prima di leggere il corpo.

### Aggiunto
- `delega` accetta un elenco facoltativo `strumenti`: il cervello Claude può indicare quali strumenti dare subito a un modello gratuito piccolo (al massimo 2, nessun permesso in più).
- Il cervello Claude ora delega ai modelli gratuiti solo le letture grandi e i compiti lunghi o ripetitivi; il resto lo fa da sé.
- **Correzione, modelli cloud piccoli (Groq):** uno strumento non allegato faceva fallire la chiamata (400 `tool_use_failed`); ora viene allegato e lo stesso modello riprova una volta, e gli ultimi 2 strumenti usati restano caricati.
- **Modelli piccoli:** i modelli sotto i 12.000 token di ingresso (Ollama locale, piani gratuiti piccoli) ricevono pochi strumenti essenziali in breve e caricano gli altri con `altri_strumenti` o dalle parole della richiesta (ogni strumento resta disponibile, ma un modello molto piccolo può non pensare a chiederlo se la richiesta è formulata in modo insolito); se c’è un modello grande libero, la richiesta va a lui con tutti gli strumenti. Il server Ollama avviato da V.A.B.S usa ora un contesto di 8192 (era 4096: le richieste con strumenti potevano fallire).
- **Sicurezza (sottocartelle):** repository git, `.claude/`, `.vscode/`, `.envrc` e gli altri file protetti dentro le **sottocartelle** della cartella di lavoro hanno ora la stessa protezione di quelli alla radice; quelli nuovi trovati nelle sottocartelle vengono rinominati `.vabs-tolto`, non cancellati. Chiusi anche: pulizia aggirabile togliendo i permessi (`chmod`), e `commondir` di un worktree git esistente riscrivibile.
- **Privacy:** ora vengono oscurate anche le password in JSON con virgolette raddoppiate, in `d["password"] = …`, nelle assegnazioni con tipo o prefisso, e i nomi utente Windows interi; codice e testi che nominano solo una password non vengono più alterati.
- **Sicurezza (uscita dalla gabbia, Linux e macOS):** un comando eseguito senza conferma poteva far eseguire a git del codice fuori dalla gabbia (`.git/commondir`, `.git` come file), e la pulizia dopo il comando seguiva i link e poteva cancellare file fuori dalla cartella di lavoro. Corretto; nei repository nuovi restano solo poche impostazioni di git innocue. Gli `@file` nelle regole ora rispettano `.agentignore`.
- **Sicurezza su macOS**: «/cartella /etc» veniva accettata come cartella di lavoro (il percorso reale è `/private/etc`). Ora le cartelle di sistema sono rifiutate anche col percorso reale.
- App Android: la schermata di collegamento e i suoi messaggi erano solo in italiano; sui telefoni non italiani ora sono in inglese.
- **Privacy:** il nome utente nei percorsi di macOS (`/Users/<name>`) e Windows (`C:\Users\<nome>`) non veniva oscurato prima di mandare il testo ai modelli; di una password tra virgolette con spazi se ne oscurava solo una parte. `/api/ping` non restituisce più il nome del computer.
- **Sicurezza (macOS):** dentro la gabbia `sandbox-exec` un comando poteva riscrivere o cancellare `.agentignore`, hook e configurazione di git, `.claude/` e gli altri file usati *fuori* dalla gabbia (su Linux sono in sola lettura). Ora lo sono anche su macOS. Su macOS, inoltre, il server Ollama avviato da V.A.B.S viene di nuovo riconosciuto e quindi fermato all'uscita.
- I file protetti delle regole si riconoscono senza badare alle maiuscole su qualunque disco che le ignora (es. FAT/exFAT su Linux), non solo su macOS e Windows.
- **Correzioni macOS/Windows trovate dalla CI** (simulate, non provate su macchine vere): su macOS i comandi nella gabbia ricevevano le variabili del desktop (agente SSH, D-Bus…) perché `sandbox-exec` non pulisce l'ambiente — ora entra solo lo stesso elenco di Linux; una regola di `.agentignore` come `private/` scattava anche sulle cartelle *sopra* il progetto (es. `/private/var/…`) e bloccava tutto; su Windows i comandi della voce perdevano le barre rovesciate, i percorsi relativi le mostravano e `/watch check` andava in errore (`os.getloadavg` lì non esiste).
- Su Windows un percorso con lettera di unità fuori dalla cartella di lavoro (`C:/…`) ora viene riconosciuto e segnalato (il Sì/No era già obbligatorio).
- Secondo giro di CI: le regole di `.agentignore` assolute o dalla home valgono di nuovo dentro il progetto; `claude.exe` viene trovato su Windows; `/collega` non dice più che su Windows manca l'app web remota; con Python 3.10 su Windows la ricerca dei file nascosti restituisce percorsi relativi puliti.
- Un file importato dalle regole (`@file`) oltre 64 kB veniva scartato in silenzio e i modelli non ricevevano più lo stato del progetto: ora se ne legge la parte finale. I riassunti delle chat si tagliano a parola intera. Prompt e descrizioni degli strumenti ripuliti (tolto un prompt di escalation mai usato).
- **Sicurezza dei test**: lanciare i test su Windows o macOS poteva spegnere davvero il computer (un test sostituiva solo i comandi Linux). Corretto, e ora ogni test blocca spegnimento e riavvio veri.
- **Correzione Windows**: per sapere se un altro processo di V.A.B.S era vivo si usava `os.kill(pid, 0)`, che su Windows manda un Ctrl+C alla console invece di controllare; ora lo chiede al sistema senza inviare nulla (trovato sistemando la CI, prova simulata).
- **Parola di sveglia su macOS**: `./setup_voice.sh` ora installa Vosk 0.3.44 (l'ultima versione con il pacchetto macOS, hash verificati) e `--wake on` non viene più rifiutato. La CI controlla installazione e import; microfono e frase non sono ancora provati su un Mac vero.
- Apple Silicon: budget dei modelli locali dalla memoria unificata (simulato). La CI esegue i test anche su macOS, Windows e Linux ARM.
- Gli avvisi non finiscono mai sotto i dettagli ⓘ; il tema chiaro lascia leggibile la barra di stato del telefono; la sveglia riparte nella stessa cartella di lavoro.
- Le lingue nuove parlano con una voce locale (Piper es/fr/de/pt), capiscono il Sì/No a voce e «ricorda che…» nella lingua, e nell'app PC le trascrive Whisper.
- **App web in altre 4 lingue** (Español, Français, Deutsch, Português) oltre a italiano e inglese: pagina e risposte dei modelli seguono la lingua scelta; i messaggi del server restano in inglese. Traduzione automatica, non rivista da madrelingua.
- Home: pulsanti separati **Lingua** e **Aspetto**; le tavolozze piatte sono animate come il Classico; il logo non scatta più.
- **App desktop** (Linux, macOS, Windows): da ora `vabs` senza argomenti (con uno schermo) apre V.A.B.S in una finestra al posto del terminale — la stessa web app del telefono (di serie la finestra nativa pywebview — WebKitGTK / WKWebView / WebView2, passo di installazione opzionale con hash verificati, `requirements-app.lock` —, un'app vera come quella del telefono; senza, un browser della famiglia Chromium in modalità app con profilo isolato; poi il browser predefinito; `VABS_APP_ENGINE` ne forza uno). Il codice di collegamento non compare mai nella riga di comando del browser. **Sul PC che ospita V.A.B.S** l'app apre sempre quel PC, senza scelte: all'avvio mostra nella finestra gli stessi controlli d'integrità e la stessa diagnostica di `./vabs.sh --controlli` (tutto a posto → entra; avvisi → elencati, poi entra; errore bloccante → il motivo e il rimedio, e non entra), avvia il server locale su 127.0.0.1 e entra con un codice di collegamento usa-e-getta di 5 minuti, mai il token principale. **Su un altro PC** (`--app-client`) chiede l'indirizzo https del PC con V.A.B.S (di solito Tailscale) — come l'app Android. L'app desktop è un terzo canale dei dispositivi («🖥 App PC», un principale per canale). La finestra concede il microfono solo all'origine di V.A.B.S, solo audio. La finestra nativa su Linux (WebKitGTK non ha il riconoscimento vocale del browser) usa il ponte dell'app Android con il riconoscimento LOCALE di V.A.B.S (Vosk in streaming — il testo compare mentre parli, lo stesso modello della parola di sveglia; ripiego Whisper con `./setup_voice.sh`; nessun audio a terzi). Una sola finestra dell'app alla volta: un secondo avvio (icona, «agente svegliati») porta in primo piano quella aperta e, con la parola di sveglia in modalità PARLA, la mette in ascolto (una finestra aperta dalla parola di sveglia entra subito in PARLA e ascolta; col ripiego Chromium anche l'avvio a freddo ascolta (frammento #ascolta nell'indirizzo) e un secondo avvio porta in primo piano con xdotool/wmctrl/osascript se ci sono); su macOS il pacchetto dell'app dichiara l'uso del microfono; su macOS/Windows la parola di sveglia apre l'app come su Linux; nome e icona nella barra; bandiere delle lingue disegnate in SVG (le emoji-bandiera mancano in molti font Linux); dove il motore ha già il suo riconoscimento vocale si usa quello. L'interfaccia da terminale resta: `--tui`, `--classica`, o `VABS_UI=tui`. Novità: `--app-client`, `--app-cambia`, `--app-installa [--client]` (`./setup.sh --client`, `install.ps1 -Client`). Nessun endpoint web nuovo. macOS e Windows sono scritti dalla documentazione e NON ancora provati su macchine vere.

- **Il modo PARLA parte da solo**: un solo ingresso «apri e ascolta» — `?voce=1` (gesto assistente del telefono, anche con l'app già aperta), `#ascolta` e la frase «agente svegliati» sulla home (interruttore 👂 opt-in, spento di serie, solo dove il browser ha il riconoscimento continuo; 🔴 mentre ascolta; si ferma in background e non ascolta senza permesso voce). Quando chiami a voce (frase, sveglia sul PC) V.A.B.S risponde con un breve saluto parlato («Agli ordini») e poi ascolta; con gesto assistente o pulsante ascolta subito. Stati voce più chiari (ascolto / elaboro / rispondo / «non ho sentito» / microfono negato o non disponibile), pulsante «Scarica» dominante nelle card, dettagli del turno comprimibili, menu «Aspetto» nella home.
- **offer_file più tollerante** (nomi parziali → fino a 5 candidati per data, la card mostra il percorso), **diagnostica voce senza audio** (`--diagnostica`), app Android: chiusura pulita (porta, executor, download a metà) e tetto totale sui download salvati.
- **Sicurezza Windows e macOS**: cartella dati di ogni OS e cartelle di credenziali/profili browser negate di serie; PowerShell/cmd/reg/schtasks/taskkill/launchctl/security/diskutil… classificati come i comandi Unix; i comandi irreversibili (diskpart, format, diskutil erase, Remove-Item -Recurse, del /s…) chiedono sempre Sì/No anche in auto. Sveglia vocale su macOS: dichiarata onestamente non disponibile (vosk non ha wheel macOS) — usa il pulsante PARLA o il gesto di sistema; ricarica del servizio e `/jobs run` via launchd/schtasks; l'autocollaudo non va più in errore su Windows.

### Cambiato
- `/schermo` ora dice chiaramente, su macOS, Windows e Wayland, che il blocco per finestre di password e pagamenti lì non funziona (solo X11 legge il titolo): prima di dire Sì devi controllare tu lo schermo.

### Sicurezza
- Sandbox: se il progetto è troppo grande per cercare i file protetti (oltre 50.000 elementi) il comando ora viene rifiutato (fail-closed) invece di partire con una protezione parziale.
- Ponte vocale desktop (Linux): i messaggi sono accettati solo da una pagina con l'origine fidata (stessa regola del microfono).
- `logs/desktop-app.log` non salva più il testo riconosciuto; cartella 0700, file 0600, con rotazione.
- Android: anche `saveEnd` controlla l'origine fidata. SHA-1 usato solo per nomi/cache è marcato `usedforsecurity=False`.
- Download e APK ora inviati a blocchi (mai tutti in memoria). `lockcheck.py` controlla anche i lock di voce e app. Codice pulito da pyflakes e bandit (medio+).
- **Installazione più veloce**: `setup.sh` e `install.ps1` usano `uv` (fissato con SHA-256 in `requirements-uv.lock`) quando c'è, altrimenti pip con gli stessi lock e hash; con la cache calda l'installazione delle dipendenze passa da ~10 s a ~0,1 s.
- **Ponte Android rinforzato**: il ponte pagina↔app non usa più `addJavascriptInterface` (visibile a ogni frame); l'app consegna una `MessagePort` solo al frame principale e solo per la tua origine. Voce provata su un telefono vero; download a pezzi in Download non ancora riprovato.
- **Controllo schermo più sicuro**: dopo la conferma, scrittura e tasti sono rifiutati se la finestra attiva è cambiata (o non è più leggibile) mentre decidevi; il lock di uv non contiene più percorsi locali e `install.ps1` installa con uv anche la finestra nativa.
- **Aspetto dell'app**: stile più calmo e «umano» (colori caldi, pulsanti semplici, testi in minuscolo normale, niente neon o bagliori; chiaro e scuro seguono il sistema).
- `screen_control`: legge il titolo della finestra attiva anche su Windows; dove il titolo non si legge (Wayland, errori) scrivere e premere tasti è rifiutato (mouse, scorrimento e foto restano con conferma).

### Documentazione
- **Tabella delle piattaforme corretta** (`docs/en/PLATFORMS.md`, `docs/it/PIATTAFORME.md`): le colonne ora sono Linux x86_64, Linux ARM, macOS, Windows, Android e iPhone (prima la seconda colonna conteneva valori macOS sotto l'intestazione Linux aarch64). Solo Linux x86_64 è provato su un computer vero; il resto dice «non ancora provato», tranne ciò che è verificato: l'app Android sul telefono Samsung dell'autore; iPhone è solo l'app web (nessuna app nativa, voce non verificata). Tolta la riga sbagliata «Android non è supportato». `MACOS.md` ora corrisponde al codice (finestra nativa pywebview di serie, Chromium in modalità app come ripiego) e allora diceva che la parola di sveglia su macOS non c'era (aggiunta più avanti in questa versione). README e pagine di installazione ora trattano Android e iPhone.

## [0.6.0] — 2026-12-20

### Aggiunto
- **Controllo dello schermo (facoltativo, spento di serie)**: lo strumento `screen_control` permette a V.A.B.S di guardare lo schermo e usare
  mouse e tastiera (screenshot, clic, doppio clic, clic destro, sposta, scrivi, tasto, scorri, apri un URL pubblico). Si accende dal PC con
  `/schermo on` (o `VABS_SCREEN=on`); dall'app web non si può accendere. **Ogni azione chiede Sì/No, anche in modalità auto**, mostrando il testo
  esatto e la finestra attiva; l'ingresso voce e gli ospiti sono sempre negati. Le finestre con titolo da password, portachiavi o pagamenti
  sono rifiutate (dove il titolo si legge: X11). Lista di azioni fissa, niente shell (solo argomenti; su Windows il testo passa da variabili
  d'ambiente), coordinate in frazioni 0–1 (valgono con HiDPI/Retina). Lo screenshot va a UN modello con visione (il Sì/No nomina i provider),
  è salvato in una cartella privata e cancellato subito. Linux X11 (`xdotool` + `scrot`) è provato su una macchina vera; Wayland (`grim` +
  `ydotool`), macOS (`screencapture` + `cliclick`) e Windows (PowerShell) sono scritti dalla documentazione e **non ancora provati**.
  I programmi mancanti non li installa V.A.B.S: stampa il comando. SECURITY spiega perché è lo strumento più rischioso.
- I comandi lunghi (`--maintain`, `--diagnostica --live`, `--watch check`, e `/maintain`, `/diagnostica live`, `/watch check` nel terminale
  e nell'app web) ora dicono subito «in elaborazione» e la riga di comando stampa un segno di vita ogni 10 secondi.

### Corretto
- `./vabs.sh --maintain` restava muto per minuti (sembrava bloccato): ora l'avviso compare per primo, su stderr.

## [0.5.0] — 2026-12-19

### Aggiunto
- **App sul telefono, senza store e senza account.** L'app web ora propone di installarsi (Android/iPhone), apre l'ascolto con `/?voce=1` (anche scorciatoia a pressione lunga sull'icona), accetta «Condividi → V.A.B.S» su Android (il testo riempie solo la casella, non invia) e mostra `📲 app telefono` (admin) con il download dell'app Android facoltativa. Strumento `phone_action`: il PC prepara una chiamata / SMS / mappa e il telefono mostra un pulsante; **lo tocchi tu** (niente parte da solo; ospiti e ingresso voce non possono).
- **App Android (facoltativa, `android/`)**: guscio sottile sull'app web del TUO PC (solo https), la compili tu (`./android/build.sh`, JDK + Android SDK gratuito, niente Gradle né librerie, chiave di firma tua e fuori dal repository). Permessi: solo Internet e microfono; tasto/gesto assistente; voce col riconoscimento di Android. Informativa: il riconoscimento vocale del browser/sistema può mandare l'audio al suo produttore.
- **Allegati**: un «+» accanto alla chat (File · Foto · Fotocamera · Dal PC), trascina e incolla nell'app web, `/allega` nel terminale, selettore file e fotocamera nell'app Android. I file vanno in `allegati/<id chat>/` (solo admin, 10 MB, segreti/chiavi/eseguibili rifiutati, mai sovrascritti).
- **Un file del PC sul telefono**: chiedi un file per nome («il png in Documenti che si chiama ciao»); compare una scheda «⬇ Scarica» e il file parte solo al tocco. Più file, o uno oltre 50 MB, diventano uno ZIP; l'app Android salva in Download a pezzi. Solo admin, mai da voce.
- **`export_file`**: copia un file della cartella di lavoro in Scrivania/Documenti/Scaricati/Immagini/Video/Musica (mai sovrascrive). Chiede Sì/No; in modalità auto non chiede (da voce è sempre rifiutato).
- **`notify_me`**: «tra 15 secondi mandami una notifica con scritto ciao» ora la manda davvero (Web Push + riga in chat, fino a 1 ora, max 10 in attesa); disponibile anche al cervello Claude. Solo admin.
- **Nuova home** (parla / controllo), lingua scelta dal sistema o dal browser (cookie, `/lingua`), comandi-pannello nell'app (`/telefono`, `/dispositivi`, `/notifiche`, `/consumi`), pulsante 🏠, icone su ogni pulsante, un dispositivo principale per canale (app / web).
- **Chat nel terminale**: selezione col mouse, Ctrl+C copia (tolti `/copy` e F3).
- Le richieste a voce che vorrebbero un Sì/No vengono rifiutate con un messaggio chiaro invece di restare appese.

### Corretto
- Ospiti: l'accettazione delle condizioni vale solo per la versione ATTUALE (testo informativa + modelli ammessi); dopo un cambiamento devono riaccettare. Informativa: durata dei cookie, cosa resta nel browser dopo la rimozione, link alle condizioni dei provider. L'informativa descrive il cookie di sessione com'è davvero (30 giorni dall'emissione).
- Voce: l'uscita vocale era rifiutata ai dispositivi fidati non admin (403); il pulsante «voce» si spegneva a ogni tocco; i pulsanti Sì/No si riattivano se la risposta fallisce; il cookie admin viene salvato nell'app Android.
- Il terminale aperto a voce non resta più senza CPU (`systemd-run`, priorità normale).
- Test: quattro vecchi test ora stampano X/Y come gli altri.
- «Mandami l'ultimo file» non funzionava: `offer_file` non trovava gli allegati, rifiutava i percorsi completi e non conosceva «gli ultimi 3 file». Ora accetta `folder` + `newest`, percorsi completi (stile Linux, macOS e Windows) e nomi inglesi delle cartelle (`Downloads`, `Desktop`…).
- Cartelle dell'utente su macOS e Windows: allegati, `offer_file` e `export_file` cercavano solo i nomi italiani e lì non trovavano nulla. Scrivania/Documenti/Scaricati/Immagini/Video/Musica si trovano ora dove il sistema le tiene davvero (Linux in qualsiasi lingua, macOS `Movies`, Windows cartelle note e OneDrive). Nomi riservati di Windows, lettere di unità e collegamenti/avviatori sono rifiutati. **Windows e macOS sono simulati nei test, non ancora provati su macchine vere.**
- L'icona delle notifiche nella barra di stato di Android era una forma bianca piena: ora è una «V» monocromatica trasparente (`/badge-96.png`). Riapri una volta l'app web installata per averla.
- Il download di un file sul telefono falliva nell'app Android («download non riuscito»): l'app controllava l'indirizzo della pagina da un thread dove Android lo vieta. Per avere la correzione va reinstallata l'app.
- Modelli locali (Ollama) su qualsiasi PC: `--maintain` ora controlla i modelli locali installati (in squadra? dentro il budget di RAM di questo PC? sanno usare gli strumenti?) ed elenca quelli che conviene installare, dimensionati sul PC. La prova ora verifica anche le chiamate agli strumenti e il ragionamento: un modello che ragiona prima (come `qwen3:4b`) resta muto con pochi token e non viene più proposto né aggiunto (al suo posto `qwen3:4b-instruct`). V.A.B.S decide se aggiungere un modello in base al parere della prova, e il più capace va davanti. Se `ollama pull` fallisce con `EOF`/HTTP 500 (succede per alcuni modelli su alcuni PC), i file si scaricano direttamente dal registro ufficiale con controllo sha256.
- Un piccolo modello locale che scriveva la chiamata allo strumento come testo (`{"name": "notify_me", …}`) mostrava le graffe invece di eseguirla; ora la esegue, una volta per turno. Un modello che dice «notifica mandata» senza chiamare `notify_me` riceve una spinta invece di passare a Claude.
- Elenco modelli aggiornato (`--maintain`): un modello gratuito che rispondeva 400 a ogni chiamata è stato sostituito.

### Non ancora provato su dispositivi veri
- Download e fotocamera su Android, notifiche su iPhone, macOS e Windows.

## [0.4.0] — 2026-12-16

### Aggiunto
- **Groq** si usa solo dopo `./vabs.sh --groq-terms`: il Groq Services Agreement dice che i suoi servizi non sono per
  uso consumer. Nuovo [PRIVACY.it.md](PRIVACY.it.md); avviso privacy per gli ospiti dell'app web; esclusione di responsabilità nei limiti di legge.
- **I modelli gratuiti guardano le immagini**: il nuovo strumento `view_image` manda uno screenshot o una foto (PNG,
  JPEG, GIF, WebP, fino a 8 MB, vale `.agentignore`) a un modello gratuito che vede le immagini e riceve la risposta in
  testo. Senza internet: modelli locali di Ollama con visione.
- **I modelli gratuiti guardano i video**: il nuovo strumento `analyze_video` trasforma un file video della tua cartella in
  testo (durata, parlato da sottotitoli o trascrizione locale, alcuni fotogrammi descritti con il tempo) con un modello
  gratuito che vede le immagini; per un link web legge solo titolo e sottotitoli e non scarica il video. Servono `ffmpeg`
  (e `yt-dlp` per i link); suggeriti, mai installati. Idea da claude-video (MIT).
- **`/cartella PERCORSO`** (`/folder`): cambia la cartella di lavoro senza riavviare (chat nuova; mai tutto il disco,
  la home o una cartella di sistema; non dall'app web).
- **L'analisi dei binari consiglia programmi liberi** (binutils, rizin, jadx, binwalk, Ghidra) col comando di
  installazione per il tuo sistema quando renderebbero l'analisi più completa. Non li installa mai.
- **Su macOS e Windows le stesse funzioni di Linux** (non ancora provati).
  Lavori programmati, servizio dell'app web, link pubblico con spegnimento automatico, avvio vocale, avvio all'accesso,
  collegamento sul desktop, notifiche e spegnimento dal telefono usano gli agenti launchd su macOS e l'Utilità di
  pianificazione / cartella Esecuzione automatica su Windows (per l'utente, senza amministratore). Microfono con ffmpeg
  (avfoundation / DirectShow); voce su Windows: `install.ps1 -Voice`. Solo `--migrate` e `--ollama-permission` restano
  solo Linux, e spiegano perché.


### Cambiato
- **Le richieste di codice costano meno tempo e token di Claude.** Un benchmark ha mostrato V.A.B.S circa due volte più
  lento di Claude Code da solo sui compiti di codice. Ora: una modifica di codice va subito al modello medio senza
  chiedere prima a Haiku (la sua scelta veniva comunque scavalcata); le richieste «difficili» e di sicurezza usano il
  ragionamento medio invece di quello alto (la revisione indipendente da attaccante dopo una modifica di sicurezza
  resta); il cervello legge da sé i file piccoli e delega solo le letture grandi; i test sono solo quelli pertinenti. Le
  skill scelte per il cervello sono ora quattro skill brevi adattate dal progetto caveman (Apache-2.0, vedi
  `vabs/claude_plugin/NOTICE-caveman`) al posto delle lunghe skill superpowers.

### Corretto
- **Una richiesta con «pianifica il lavoro» veniva presa per un lavoro programmato** e mandata prima ai modelli
  gratuiti; ora «pianifica» richiede un'indicazione di tempo (ogni giorno, alle 8, domani…). «programma un lavoro» resta.

### Rimosso
- **Chiavetta USB portatile.** Tutta la modalità chiavetta non c'è più: `portable/` (costruttore, lanciatore con
  installazione temporanea, lanciatori del telecomando), l'ascoltatore che la riconosceva (`--usb-watch`),
  `--web-setup CHIAVETTA` (`remoto.json`), la sincronizzazione delle note tra PC e chiavetta, le conferme `/free`
  portate nel vault e gli avvisi della chiavetta. Il vault cifrato resta, come vault **locale** (`--vault-create`,
  `--vault`). I controlli dei lock sono in `lockcheck.py`; pip è fissato con il suo SHA-256 in `requirements-pip.lock`.

### Aggiunto
- **Analisi di binari (sola lettura, reverse engineering lecito).** Chiedi «analizza binario prog.exe»: lo strumento
  `analyze_binary` mostra formato (ELF, PE, Mach-O, APK/JAR/DEX, ZIP, WebAssembly), SHA-256, entropia, protezioni
  riconosciute, stringhe (ripulite dal sanitizer), simboli, sezioni e disassemblato, con i programmi liberi già
  installati (binutils, rizin/radare2, binwalk solo scansione, jadx) o in Python puro. Solo file della cartella di
  lavoro; crack, aggiramento di licenze e DRM vengono rifiutati.
- macOS (sperimentale, mai provato su un Mac vero): `setup.sh` con Homebrew, gabbia dei comandi con `sandbox-exec`; Windows: comandi a integrità bassa (niente scritture fuori dal progetto). Entrambi si accendono solo dopo una prova vera all'avvio.
- **Windows 10/11 x64, nativo (sperimentale).** `install.ps1` (installa, `-Update`, `-Autostart` solo se lo chiedi),
  `vabs.cmd`, `uninstall.ps1`; niente WSL, niente privilegi di amministratore. Su Windows non c'è la gabbia, quindi
  V.A.B.S chiude (fail-closed): ogni comando della shell chiede Sì/No (anche in modalità auto), lo strumento Bash di
  Claude è rifiutato, il ponte dei permessi Claude ⇄ V.A.B.S usa 127.0.0.1 con un segreto per sessione, le opzioni solo
  systemd si fermano spiegando il motivo. Le chiavi possono stare in un vault protetto da DPAPI
  (`--vault-create FILE --dpapi`). Provato solo per simulazione su Linux, mai su un PC Windows vero.
- **Telefono principale mostrato come ospite dopo aver aperto un link di collegamento**: un link aperto da un'altra app
  (lettore QR, fotocamera, messaggi) è una navigazione cross-site, quindi il browser non mandava il cookie del
  dispositivo `SameSite=Strict`; il server creava un dispositivo nuovo e non fidato e sovrascriveva l'identità del
  telefono. Ora un link senza cookie del dispositivo riceve una piccola pagina che lo riapre dall'interno del sito, dove
  il browser manda i suoi cookie; il primo passaggio non consuma il codice di collegamento.
- **`/collega` (`/pair`) nella chat del PC**: esisteva solo nell'app web, mentre il messaggio dopo un nuovo codice
  d'accesso diceva di usarlo sul PC. Ora dà lo stesso link usa-e-getta e QR di `--web-setup` (mai il codice d'accesso),
  `/collega stato` mostra dispositivi e sessioni, `/collega annulla` invalida i link non ancora usati.
- **NVIDIA solo dopo `--nvidia-terms`**, mai per gli ospiti dell'app web: le NVIDIA API Trial Terms (v. 2025-09-19,
  ora lette) permettono solo l'uso di prova e vietano di rendere il servizio disponibile ad altri. `--diagnostics --live`
  e l'elenco dei modelli non mandano più nulla a un provider con condizioni non confermate (prima Gemini riceveva il
  ping). Lette condizioni e policy d'uso di DuckDuckGo: nessuna regola esplicita sulle query automatiche.
- **Guida Windows passo per passo** (`docs/it/WINDOWS.md`): requisiti, installazione, chiavi e vault DPAPI, Git Bash,
  limiti di sicurezza rispetto a Linux, aggiornamento, disinstallazione, problemi; ancora mai eseguita su un PC Windows
  vero. `install.ps1` ora regge gli errori di `py` in Windows PowerShell 5.1, accetta solo Python a 64 bit, non scambia
  il `bash.exe` di WSL per Git Bash e limita `.env` a `DOMAIN\user`; `uninstall.ps1` spiega quando V.A.B.S è ancora
  aperto; `OLLAMA_MODELS` accetta i percorsi di Windows.
- **Consumi e tetti di spesa.** Il router registra separati i token in entrata e in uscita e se vengono dall'API o sono
  stime di V.A.B.S (`/quota` mostra entrambi); il costo di Claude è indicato come la cifra riportata da Claude Code
  (spesa vera con una chiave API, equivalente a prezzi API con l'abbonamento). Tetti giornalieri facoltativi con stop
  controllato: `VABS_BUDGET_CLAUDE_USD_DAY`, `VABS_BUDGET_FREE_TOKENS_DAY`, `VABS_BUDGET_TOKENS_DAY_<PROVIDER>`;
  `--diagnostics` avvisa se una chiave API di Anthropic non ha un tetto.
- **`update.sh` e `uninstall.sh` per Linux** (`--purge-data` chiede prima di cancellare i dati; `.env` non viene mai
  cancellato).
- **Interfaccia in inglese.** Messaggi, menu, aiuto dei comandi, conferme, TUI e app web sono in italiano o in inglese.
  L'inglese è la lingua di base; si cambia con `/lingua it|en` (ricordata per i prossimi avvii) o con
  `VABS_LANG=it|en`. Il cambio vale per tutto, voce compresa. Comandi e opzioni hanno il nome inglese accanto a quello italiano, che continua a funzionare
  (`/undo`, `/key`, `/notes`, `/diagnostics`, `/repair`, `/brain`, `/selftest`; `--diagnostics`, `--checks`,
  `--selftest`…). Frasi riconosciute senza modelli anche in inglese: «undo the last change», «remember that…», «what is
  7 times 8?», «what time is it?», «what day is it today?». In inglese Claude risponde in inglese.
- **Contribuire su GitHub**: moduli per segnalare errori e richieste (con l'avviso di non incollare mai chiavi), elenco
  di controlli per le richieste di modifica, Discussions per domande e idee.
- **Voci inglesi**: Piper `en_US-ljspeech-medium` (femminile) e `en_US-norman-medium` (maschile), entrambe di pubblico
  dominio, il modello inglese di Vosk e la frase di avvio «agent wake up». Voci e modelli si scaricano da una revisione
  fissa con impronte SHA-256 controllate; un file diverso viene rifiutato.

### Sicurezza
- **Gabbia (revisione di sicurezza).** Un comando isolato con rete non sopravvive più se il lanciatore viene ucciso (per esempio
  dal tempo massimo di Claude Code): `pasta` e il `bubblewrap` esterno perdono il segnale di morte del genitore quando
  entrano in un namespace utente, ora li uccide un piccolo guardiano. Un comando isolato che chiede la rete senza
  `passt` viene rifiutato invece di ricevere la rete del PC. Su CPU non x86_64 la gabbia gira senza il filtro seccomp
  (solo x86_64; prima ogni comando falliva) e lo dice. Senza `bubblewrap` i comandi di Claude Code non ereditano più
  le credenziali di Claude/Anthropic. La diagnostica avvisa se seccomp, limiti cgroup o rete isolata non sono attivi;
  la CPU è descritta come peso relativo, non come tetto.

### Corretto
- **La verifica automatica non conta più come superati i test che non ha eseguito.** In un progetto con il pacchetto
  `tests/`, un modulo in stile pytest veniva lanciato con `python -m tests.x`: veniva solo importato, nessun test girava e
  il riepilogo diceva «test 1/1 ok». Ora i file in stile pytest girano con il pytest del `.venv` del progetto; se non c'è
  modo di eseguirli risultano NON eseguiti.
- **Lingua delle risposte dei modelli gratuiti.** Con l'interfaccia inglese solo a Claude si chiedeva di rispondere in
  inglese; le istruzioni dei modelli gratuiti preferivano l'italiano e potevano rispondere in italiano. Ora ogni modello
  che ti risponde riceve la lingua dell'interfaccia (`VABS_LANG`, `/lingua`, di base inglese) in fondo alle istruzioni.
  Due righe di stato rimaste in italiano con l'interfaccia inglese (un riepilogo di strumento e l'avviso sui modelli
  gratuiti nuovi) ora sono tradotte.

### Documentazione
- Accesso a Claude (2026-12-14): Claude resta il cervello che coordina i modelli gratuiti, tramite il programma `claude`
  ufficiale e non modificato. Disponibile con la tua `ANTHROPIC_API_KEY` (a pagamento); il login dell'abbonamento è
  spento nella versione pubblica finché le condizioni di Anthropic per i prodotti di terzi non sono risolte. I token di
  `claude setup-token` non vengono più salvati né caricati; `--vault-forget-token FILE` elimina quelli vecchi. Se
  Claude non è disponibile la chat lo dice.
- Gemini si usa solo dopo `--gemini-terms` (condizioni di Google: uso professionale o aziendale, 18 anni, uso dei dati);
  mai per gli ospiti dell'app web. Revocabile.
- Verifica di privacy e condizioni (2026-12-14): il README non dice più «Tutto resta sul tuo PC» ma cosa viene inviato
  ai provider; SECURITY elenca ogni connessione di rete aperta da V.A.B.S e dice che non dichiara conformità al GDPR;
  nuova sezione «Condizioni dei provider AI» nelle licenze di terze parti (Gemini, Groq, OpenRouter, Anthropic; NVIDIA
  e DuckDuckGo non verificati), con la questione aperta sugli abbonamenti Claude.
- Apertura del README più chiara, sezioni «Perché V.A.B.S» e «Per chi è», avvio rapido copiabile con l'URL vero
  (`https://github.com/bsimone0/vabs.git`), descrizione precisa dei controlli di gratuità e una demo inglese registrata
  da un'esecuzione vera (`docs/demo-en.gif`).

### Note
- Il catalogo della pagina web viaggia come dato, non come script: la Content-Security-Policy della pagina non cambia.

## [0.3.0] — 2026-12-12

### Aggiunto
- **Skill di terzi installate con controlli** (`/skill`): una skill nel formato aperto Agent Skills (cartella con
  `SKILL.md`) da una cartella locale o da un repository `https` su github.com, gitlab.com o codeberg.org
  (`/skill installa github:OWNER/REPO/path@REF`). Git parte senza la configurazione dell'utente (nessuna
  credenziale inviata), senza hook, sottomoduli né LFS, e scarica solo la cartella scelta. Solo file di testo entro i
  limiti; niente link simbolici, file nascosti o binari. Rifiutata senza appello per caratteri invisibili o di
  direzione, frasi da prompt injection, lettura di chiavi SSH o credenziali, `curl | sh`, shell remote, cancellazioni
  distruttive; gli avvisi (sudo, invio di dati, `.env`, script, `allowed-tools`) si vedono prima del Sì/No. Salvata
  con un manifesto SHA-256: se un file cambia, la skill non viene più usata. A Claude arriva racchiusa e marcata «di
  terzi»; ogni comando che tocca `skills/terzi` chiede Sì/No; una skill propria con lo stesso nome vince sempre.
  `/skill togli NAME` la toglie.
- **Le skill imparano dagli esiti**: una verifica automatica riuscita o fallita, o un «annulla», dopo un turno con
  skill conta come esito buono o cattivo; un esito cattivo disimpara le parole di quel messaggio e una skill che
  fallisce spesso pesa la metà nella scelta.
- **Ordine adattivo dei provider**: il router ricorda gli esiti delle ultime 2 ore (solo tempi ed esiti); un provider
  che fallisce spesso (limiti di quota esclusi) va in fondo e le richieste brevi partono dal più veloce. Non aggiunge
  mai un provider fuori dall'ordine configurato. `VABS_ROUTER_ADAPT=off` tiene l'ordine fisso. Il pannello 📊 mostra
  la latenza di ogni provider.

### Corretto
- **Ollama non vedeva i modelli dell'utente**: V.A.B.S avviava il servizio di sistema `ollama.service`, che gira come
  utente `ollama` con l'archivio in `/usr/share/ollama`, quindi un modello scaricato con `ollama pull` in
  `~/.ollama/models` (es. `qwen2.5:1.5b`) mancava. Ora, se l'archivio dell'utente contiene modelli, V.A.B.S avvia un
  suo `ollama serve` come utente con `OLLAMA_MODELS` su quell'archivio, riusa un server già acceso, non ne avvia un
  secondo su una porta occupata e ferma solo il processo che ha avviato (anche se V.A.B.S viene ucciso). Il controllo
  d'integrità dice quando il server acceso non ha il modello configurato e cosa fare.

### Modificato
- **Modello locale predefinito `qwen2.5:1.5b`** (Apache-2.0, ~1,4 GB di RAM) al posto di `qwen2.5:3b`. I modelli 3B
  restano selezionabili, ma `qwen2.5:3b` e `qwen2.5-coder:3b` hanno la Qwen Research License (solo ricerca o
  valutazione): il resoconto dei modelli locali e il download lo dicono. Prima dell'uso senza internet scarica il
  modello predefinito: `ollama pull qwen2.5:1.5b`.
- **Chiavetta senza Claude Code**: `portable/build_usb.py` non lo copia né lo scarica più (non è ridistribuibile);
  `--no-claude` non serve più. Una chiavetta fatta senza opzioni è personale e lo dice in
  `SOLO-USO-PERSONALE.txt`.
- **Chiavetta per altri sospesa** (`--per-terzi`, `--sorgenti`): in attesa di verifica legale esce con codice 5 senza
  scrivere nulla; non c'è opzione o variabile per aggirarla. Il codice che prepara il sorgente corrispondente GPL in
  `sorgenti-gpl/` (sdist e tag di piper-tts 1.9.0, espeak-ng al commit fissato da piper, licenze,
  `MAPPA-SORGENTI.txt`, `SHA256SUMS`) resta, con i suoi test, per una futura riattivazione.
- **Nuova icona** `assets/vabs.svg`, disegnata nel repository con sole forme geometriche (la precedente aveva una
  provenienza non documentata).

### Documentazione
- **Documentazione in inglese**: `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `docs/en/` e la guida
  HTML `docs/guide.html` sono in inglese; le versioni italiane sono `README.it.md`, `SECURITY.it.md`,
  `CONTRIBUTING.it.md`, `CHANGELOG.it.md`, `docs/it/` e `docs/guida.html`, con il cambio di lingua in cima a ogni
  pagina e un glossario IT/EN (`docs/GLOSSARY.md`). L'interfaccia del programma resta in italiano.

### Sicurezza
- **Gabbia dei comandi più stretta** (Linux, bubblewrap): processi, rete, `/tmp`, `/run` e `~/.cache` separati dal PC;
  niente accesso a D-Bus, X11/Wayland, ssh-agent (chiusa l'uscita dalla gabbia via `systemd-run --user`).
- **Home privata** nella gabbia: i comandi vedono solo il progetto e, in sola lettura, gli strumenti di sviluppo
  (`~/.local/bin`, `~/.cargo`, `~/.nvm`, …); documenti, vault, credenziali e configurazioni non esistono per loro.
- **Rete solo su richiesta**: chiusa per difetto; un comando che ne ha bisogno chiede Sì/No e poi raggiunge solo
  internet pubblica (LAN, tailnet e il PC stesso restano irraggiungibili).
- **Limiti di risorse e syscall**: filtro seccomp (keyctl, bpf, mount, nuovi namespace, io_uring…), memoria 3 GB,
  512 processi, CPU a bassa priorità per comando (regolabili, vedi `docs/it/INSTALLAZIONE.md`).
- **Ambiente ripulito**: nella gabbia entra solo un elenco di variabili consentite; token e chiavi restano fuori.
- **File protetti**: hook e configurazione di git, `.agentignore`, `.claude/`, `.vscode/`, `.envrc` in sola lettura;
  regole dei segreti valide con qualsiasi maiuscola (`.ENV`, `KEY.PEM`), anche su filesystem che non le distinguono.
- **Claude Code**: anche i comandi «di sola lettura» che approvava da solo passano ora dalle regole di V.A.B.S.
- **Credenziali di git nascoste nella gabbia**: `~/.git-credentials*`, `~/.config/git/credentials*` (anche sotto
  `$XDG_CONFIG_HOME`), i file di `credential.helper store --file` / `cache --socket`, `~/.git-credential-cache/` e
  `~/.gcm/`; di `~/.config/git/` entrano solo `config`, `ignore` e `attributes`. Limiti in [SECURITY.it.md](SECURITY.it.md).
- **App web**: sessioni lato server legate al dispositivo e revocabili davvero (logout, blocco, cambio password o token);
  fiducia a tempo (7 giorni) per i comandi admin; dispositivi nuovi «in attesa» con il link pubblico; solo il
  dispositivo principale o il PC gestiscono gli altri; Content-Security-Policy con hash, `X-Frame-Options: DENY`,
  `Permissions-Policy`, `Referrer-Policy`; QR e link di collegamento usa-e-getta (senza token); tentativi di password
  admin limitati per dispositivo; i vecchi cookie dei dispositivi valgono una sola volta e per 14 giorni, con avviso.
- **Annulla e conferme**: le cancellazioni che «annulla» non può recuperare (`.git`, file ignorati) chiedono sempre Sì/No.
- **Nessun pacchetto senza hash**: `setup.sh`, `setup_voice.sh` e la chiavetta installano solo dai lock con
  `--require-hashes`; il ripiego automatico sugli intervalli senza hash è stato tolto (se il lock non va bene si
  fermano spiegando cosa fare). `setup.sh` porta pip a una versione fissata con SHA-256.
- **Chiavetta**: pip portato sulla chiavetta con versione e SHA-256 fissati, verificato sulla copia prima di eseguirlo;
  manifesto `MANIFESTO.sha256` dei file distribuiti, controllato prima di installare (file mancanti, modificati o non
  previsti); il programma `claude` è ricontrollato al momento dell'avvio. Limiti in [SECURITY.it.md](SECURITY.it.md).
- **Voce solo con Python 3.11+**: su 3.10 il lock voce richiedeva `filelock` 4.1.0 (vulnerabile); ora
  `requirements-voice.lock` vale solo da 3.11 e su 3.10 la voce non si installa e lo spiega. Il programma base
  continua a supportare Python 3.10.

### Cambiato
- **Dipendenze riproducibili**: `requirements.lock` e `requirements-voice.lock` fissano ogni pacchetto con hash
  SHA-256 per Linux, Windows e macOS, Python 3.10–3.13; `setup.sh`, `setup_voice.sh` e la chiavetta installano con
  `pip --require-hashes`. La chiavetta scarica i pacchetti per ogni piattaforma valutando i marcatori del computer di
  destinazione. `./aggiorna_lock.sh` rigenera i lock; `portable/build_usb.py --verifica-lock` li prova ovunque.
- `vosk` (avvio vocale) entra in `requirements-voice.txt` (non su macOS: nessun pacchetto disponibile).
- Il servizio web lavora su `~/progetti` invece che sulla home.
- La distribuzione pubblica è generata con un'esportazione atomica: copia, personalizzazioni, controllo dei dati
  personali e verifica finale avvengono in una cartella di lavoro e la copia compare solo se tutto è riuscito.
- Memoria massima dei modelli locali calcolata in automatico dall'hardware.

## [0.2.0] — 2026-12-09

### Sicurezza
- Isolamento dei comandi con bubblewrap per i modelli gratuiti e per Claude Code; senza bubblewrap ogni comando che
  esegue codice chiede Sì/No.
- Claude Code mai avviato senza permessi (`--dangerously-skip-permissions` eliminato) e senza leggere le impostazioni
  `.claude/` del progetto.
- Tentativi di password admin limitati anche in parallelo; dipendenze con limiti di versione e lock.

## [0.1.0] — 2026-12-08

- Prima pubblicazione: chat da terminale e TUI, router dei provider gratuiti, FreeGuard, Claude Code come cervello
  facoltativo, app web via Tailscale, voce offline, chiavetta portatile, lavori programmati, vault Obsidian.
