# Privacy

**Lingua / Language:** Italiano · [English](PRIVACY.md)

V.A.B.S è un programma che **tu** installi e usi sul **tuo** computer. Gli autori non hanno server e non ricevono dati:
niente telemetria, niente account, niente statistiche. Questa pagina spiega chi decide sui dati e dove vanno. È
un'informazione, non una consulenza legale; V.A.B.S non dichiara la conformità al GDPR né ad altre leggi.

## Chi decide sui dati

- **Tu, il proprietario del PC**, decidi quali provider usare, quali cartelle l'agente può leggere e chi può usare
  l'app web. Per i dati che tratti con V.A.B.S sei tu a dover avere un motivo per trattarli (per esempio secondo il
  GDPR, se sono dati personali di altre persone).
- **I provider AI** che colleghi (OpenRouter, Groq, Gemini, NVIDIA) trattano ciò che V.A.B.S manda loro secondo le
  loro condizioni e informative, con la **tua** chiave API. Leggile prima di inviare dati personali o riservati.
- **Gli autori di V.A.B.S** non vedono mai i tuoi dati.

## Cosa esce dal PC

| Dati | Dove vanno | Quando |
|---|---|---|
| Messaggi della chat e pezzi di file letti dall'agente | il provider AI scelto per quella richiesta | a ogni richiesta a un modello cloud |
| Immagini che gli chiedi di guardare (`view_image`) | un provider gratuito con visione | solo quando lo chiedi |
| Ricerche web | il servizio di ricerca | solo per le ricerche web |
| Tutto | da nessuna parte | con i modelli locali di Ollama (offline) |

Le chiavi e i dati sensibili che V.A.B.S riconosce vengono oscurati prima dell'invio; le immagini non si possono
oscurare. `.agentignore` tiene i file fuori portata. Groq, Gemini e NVIDIA si usano solo dopo che confermi le loro
condizioni (`./vabs.sh --groq-terms`, `--gemini-terms`, `--nvidia-terms`); la conferma è tua e si revoca.

## Cosa resta sul PC

- Chiavi: `.env` (permessi 600) o il vault cifrato.
- Chat, impostazioni, dispositivi dell'app web: `~/.local/share/vabs/` (Windows: `%LOCALAPPDATA%\vabs`).
- Log: `logs/` nella cartella del progetto. Note: `~/vabs-vault`. Memoria del progetto: `VABS.md` nella cartella di lavoro.

Per cancellare tutto basta togliere queste cartelle e questi file.

## Ospiti dell'app web

Se fai usare l'app web ad altre persone dal loro telefono, sei tu a offrire loro il servizio:

- dì loro che i messaggi vanno ai provider AI che hai scelto e che la chat degli ospiti resta solo nella memoria del programma (si perde al riavvio o quando la chiudi: non è salvata su disco), mentre su disco restano solo i dati del dispositivo (nome, tipo, user-agent, date di primo e ultimo accesso in `devices.json`);
- gli ospiti non usano mai Gemini, NVIDIA né modelli Gemma, né modelli locali Ollama (condizioni d'uso e licenze dei rispettivi modelli/servizi), non vedono i file del PC e restano in una chat separata;
- l'app dice loro che parlano con un assistente IA (non con una persona) e mostra un breve avviso sulla privacy quando entrano;
- OpenRouter e Groq sono per utenti maggiorenni e chiedono a chi integra le API di far rispettare le condizioni del servizio e dei singoli modelli: l'app avvisa gli ospiti (solo maggiorenni, condizioni di provider e modelli) ma NON verifica l'età né raccoglie un'accettazione: se ti serve, aggiungila tu;
- per cancellare i dati di un ospite togli il dispositivo dall'app: ferma il lavoro in corso e cancella subito dalla memoria la sua chat e i suoi eventi.

## Modello di informativa (art. 13 GDPR) — solo se offri l'app a terzi

Se usi V.A.B.S solo per te stesso non serve. Se lo offri a clienti, dipendenti o in un contesto professionale/commerciale di solito sei (o è la tua organizzazione) il titolare del trattamento; l'uso familiare puramente personale/domestico può rientrare nell'esenzione dell'art. 2 GDPR (considerando 18). Se non rientri nell'esenzione, compila e mostra loro questo testo. Non è consulenza legale.

- **Titolare:** [nome e contatto]
- **Cosa trattiamo:** i messaggi che scrivi nella chat; nome, tipo e user-agent del dispositivo; date di primo e ultimo accesso.
- **Perché e base giuridica:** per rispondere alle tue richieste ([consenso / legittimo interesse / contratto]). Se la base è il legittimo interesse, indica quale; se è il consenso, ricorda il diritto di revocarlo in ogni momento. Per come è fatta l'app non prende decisioni automatizzate con effetti giuridici (art. 22): l'IA risponde solo a ciò che scrivi; verifica che valga per il tuo uso.
- **A chi vanno:** per gli ospiti SOLO a OpenRouter e Groq (elenco fisso nel programma: ogni altro provider, anche personalizzato, è escluso per gli ospiti; per modello sono esclusi anche i modelli NVIDIA/Nemotron, Gemini e Gemma raggiungibili tramite OpenRouter, ma OpenRouter inoltra comunque i dati al fornitore del modello scelto e questo può avere una propria conservazione: verifica i modelli attivi); possono trovarsi fuori dall'UE.
- **Quanto restano:** la chat degli ospiti solo in memoria, fino alla chiusura della sessione o al riavvio; i dati del dispositivo finché non lo rimuovi; presso i provider valgono le loro politiche di conservazione ([link alle politiche dei provider usati]).
- **Trasferimenti fuori SEE:** i provider indicati hanno in genere sede negli USA; verifica sul loro accordo sul trattamento dei dati quale garanzia usano (Data Privacy Framework o clausole contrattuali standard) e scrivila qui: [garanzia].
- **Obbligo di conferire i dati:** facoltativo; senza i messaggi l'assistente non può rispondere. **DPO:** [se designato, altrimenti «non designato»].
- **I tuoi diritti:** accesso, rettifica, cancellazione, limitazione, opposizione, portabilità; reclamo al Garante (garanteprivacy.it).
- **Marcatura (AI Act art. 50):** gli aggiornamenti della chat che contengono testo generato portano l'intestazione HTTP `X-AI-Generated: true`; l'app dice agli ospiti che parlano con un'IA. Il codice sorgente generato è escluso dall'obbligo di marcatura; chi offre il servizio a terzi valuti il proprio ruolo.
- **Assistente IA:** stai parlando con un sistema di intelligenza artificiale, non con una persona; le risposte possono essere sbagliate.

## Domande

Apri una issue su GitHub (mai con dati personali o chiavi) oppure vedi [SECURITY.it.md](SECURITY.it.md).
