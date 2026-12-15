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

- dì loro che i messaggi vanno ai provider AI che hai scelto e che la chat viene salvata sul tuo PC;
- gli ospiti non usano mai Gemini né NVIDIA, non vedono i file del PC e restano in una chat separata;
- l'app mostra loro un breve avviso sulla privacy quando entrano;
- per cancellare le chat di un ospite togli il dispositivo dall'app e le sue chat da `~/.local/share/vabs/`.

## Domande

Apri una issue su GitHub (mai con dati personali o chiavi) oppure vedi [SECURITY.it.md](SECURITY.it.md).
