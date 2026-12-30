# Privacy

**Lingua / Language:** Italiano · [English](PRIVACY.md) · [中文](PRIVACY.zh.md) · [हिन्दी](PRIVACY.hi.md) · [Español](PRIVACY.es.md) · [العربية](PRIVACY.ar.md)

V.A.B.S è un programma che **tu** installi e usi sul **tuo** computer. Gli autori non hanno server e non ricevono dati:
niente telemetria, niente account, niente statistiche. Questa pagina spiega chi decide sui dati e dove vanno. È
un'informazione, non una consulenza legale; V.A.B.S non dichiara la conformità al GDPR né ad altre leggi.

## Chi decide sui dati

- **Tu, il proprietario del PC**, decidi quali provider usare, quali cartelle l'agente può leggere e chi può usare
  l'app web. Per i dati che tratti con V.A.B.S sei tu a dover avere un motivo per trattarli (per esempio secondo il
  GDPR, se sono dati personali di altre persone).
- **I provider AI** che colleghi (OpenRouter, Groq, Gemini, NVIDIA e, solo se aggiungi la loro chiave, Cerebras, Mistral, OpenAI, xAI, DeepSeek o Anthropic) trattano ciò che V.A.B.S manda loro secondo le
  loro condizioni e informative, con la **tua** chiave API. Leggile prima di inviare dati personali o riservati.
- **Gli autori di V.A.B.S** non vedono mai i tuoi dati.

## Cosa esce dal PC

| Dati | Dove vanno | Quando |
|---|---|---|
| Messaggi della chat e pezzi di file letti dall'agente | il provider AI scelto per quella richiesta | a ogni richiesta a un modello cloud |
| Gli stessi messaggi e pezzi di file, se hai collegato il tuo abbonamento ChatGPT | OpenAI, con le condizioni e le impostazioni sui dati del tuo account ChatGPT | le richieste che V.A.B.S affida a ChatGPT |
| Immagini che gli chiedi di guardare (`view_image`) | un provider gratuito con visione | solo quando lo chiedi |
| Ricerche web e pagine pubbliche lette dall'agente | DuckDuckGo (o il SearXNG che imposti) e i siti aperti; vedono l'IP del PC e il testo della ricerca, che può contenere parti del tuo messaggio | solo per ricerche / letture di pagine (anche per gli ospiti); nell'app il pulsante «Web» le spegne per te («Mai») o cerca con le parole di ogni tuo messaggio scritto («Sempre») |
| I testi dei pulsanti dell'app, da tradurre (nessun dato tuo) | un provider gratuito di testo | solo quando aggiungi una lingua |
| La tua scheda (Impostazioni → Memoria), se la scrivi | il modello che ti risponde | a ogni chat nuova; mai ospiti o incognito |
| Domanda e risposta, per il secondo parere | un altro fornitore di testo gratuito | solo se lo accendi (Impostazioni → Modelli), quando Claude è spento |
| Tutto | da nessuna parte | con i modelli locali di Ollama (offline) |

Le chiavi e i dati sensibili che V.A.B.S riconosce vengono oscurati prima dell'invio; le immagini non si possono
oscurare. `.agentignore` tiene i file fuori portata. Groq, Gemini e NVIDIA si usano solo dopo che confermi le loro
condizioni (`./vabs.sh --groq-terms`, `--gemini-terms`, `--nvidia-terms`); la conferma è tua e si revoca.

## Cosa resta sul PC

- Chiavi: `.env` (permessi 600) o il vault cifrato. Quando aggiungi una chiave, V.A.B.S la prova solo presso il suo fornitore; se non è sicuro di chi sia, prima te lo chiede. Le tue scelte (gratis o a pagamento, acceso o spento, tetto) stanno in `collegamenti.json` nella cartella dati, senza chiavi. Il permesso di ChatGPT, se l'hai collegato: `chatgpt.json` nella cartella dati di V.A.B.S (permessi 600, non cifrato, escluso dalle copie giornaliere); `./vabs.sh --chatgpt logout` lo revoca e lo cancella.
- Chat, impostazioni, dispositivi dell'app web: `~/.local/share/vabs/` (Windows: `%LOCALAPPDATA%\vabs`).
- Log: `logs/` nella cartella del progetto. Note: `~/vabs-vault`. Memoria del progetto: `VABS.md` nella cartella di lavoro.
- Memoria delle chat (accesa di serie, Impostazioni → Memoria): i modelli gratuiti ricevono il testo di una chat finita per riassumerla, e il modello che ti risponde può ricevere quei riassunti e pezzi di chat precedenti dello stesso tipo e della stessa cartella. Prima si tolgono chiavi e password riconosciute. Spenta = niente di tutto questo. Eliminare una chat elimina anche il suo riassunto, non le note che hai chiesto tu; i riassunti delle chat eliminate prima di questa versione restano finché non li cancelli in Impostazioni → Memoria. Le ultime 7 copie giornaliere nella cartella dei dati contengono ancora chat e riassunti.

Per cancellare tutto basta togliere queste cartelle e questi file.

## Ospiti dell'app web

Se fai usare l'app web ad altre persone dal loro telefono, sei tu a offrire loro il servizio:

- dì loro che i messaggi vanno ai provider AI che hai scelto e che la chat degli ospiti resta solo nella memoria del programma (si perde al riavvio o quando la chiudi: non è salvata su disco), mentre su disco restano solo i dati del dispositivo (nome, tipo, user-agent, date di primo e ultimo accesso in `devices.json`);
- gli ospiti non usano mai Gemini, NVIDIA né modelli Gemma, né modelli locali Ollama (condizioni d'uso e licenze dei rispettivi modelli/servizi), non vedono i file del PC e restano in una chat separata;
- l'app dice loro che parlano con un assistente IA (non con una persona) e mostra un breve avviso sulla privacy quando entrano;
- OpenRouter e Groq sono per utenti maggiorenni e chiedono a chi integra le API di far rispettare le condizioni del servizio e dei singoli modelli: prima di scrivere, l'ospite deve dichiarare di avere almeno 18 anni e accettare le condizioni (casella obbligatoria, controllata dal server, salvata solo come data; nessuna data di nascita né verifica documentale: è un'autodichiarazione) e può leggere `/privacy.html`;
- gli ospiti usano SOLO modelli di un elenco per ID esatto (di serie: `openai/gpt-oss-120b` e `openai/gpt-oss-20b` su Groq). OpenRouter non ha modelli di serie per gli ospiti: per attivarlo scrivi in `.env` `VABS_GUEST_MODELS=id1,id2` con modelli di cui hai verificato le condizioni;
- per cancellare i dati di un ospite togli il dispositivo dall'app: ferma il lavoro in corso, cancella subito dalla memoria la sua chat e i suoi eventi e toglie la sua cartella vuota.

## Responsabilità

Offrire l'app web ad altre persone è una scelta di chi gestisce il PC. L'informativa che gli ospiti vedono è la pagina `/privacy.html` dell'app, già pronta come base generica. Se offri l'app a terzi, copia `vabs/web_static/privacy.html` in `~/.local/share/vabs/privacy.html` (Windows: `%LOCALAPPDATA%\vabs`) e completala con i tuoi dati di titolare, base giuridica, conservazione e trasferimenti: quel file ha la precedenza e non finisce mai nel repository. V.A.B.S è fornito «così com'è» (GPL-3.0, art. 15-16) e questo testo non è consulenza legale né una garanzia di conformità a GDPR o AI Act: se non vuoi questa responsabilità, non condividere con altri il link dell'app. Gli ospiti devono riaccettare quando cambia il testo dell'informativa o l'elenco dei modelli (rilevato da solo); una modifica delle condizioni dei provider NON è rilevata: aggiorna a mano `GUEST_TERMS_VERSION` in `vabs/devices.py`.

## Domande

Apri una issue su GitHub (mai con dati personali o chiavi) oppure vedi [SECURITY.it.md](SECURITY.it.md).
