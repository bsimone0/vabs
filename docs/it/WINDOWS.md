# V.A.B.S su Windows 10/11: guida passo per passo

**Lingua / Language:** Italiano · [English](../en/WINDOWS.md)

> **Stato: provato in parte su un computer vero** (24/12/2026, Windows 11 Home, Celeron, 4 GB): installazione, diagnostica, avvio dell'app web, comandi con integrità bassa, lavori programmati, sintesi vocale, apertura della finestra dell'app e disinstallazione. **Non ancora provati:** la chat nell'app, il microfono, `uninstall.ps1 -PurgeData` e le versioni successive a quel giorno (solo i test automatici, sulle macchine di GitHub).
>
> Se la voce non si carica, aggiorna Visual C++: https://aka.ms/vs/17/release/vc_redist.x64.exe. Non avviare V.A.B.S come amministratore: l'integrità bassa non si applica (V.A.B.S se ne accorge e il Sì/No resta su ogni comando).

## 1. Cosa serve

| Cosa | Obbligatorio? | Note |
|---|---|---|
| Windows 10 o 11, **x64** | sì | ARM64 non è supportato (non ci sono pacchetti con hash per quella piattaforma) |
| Python **3.10–3.13, 64 bit**, da python.org | sì | non quello del Microsoft Store; consigliato 3.11+ |
| Git for Windows | fortemente consigliato | dà `git` (per gli aggiornamenti) e **Git Bash** (per lo strumento shell) |
| Almeno una chiave API gratuita | sì, salvo usare solo Ollama | Groq, OpenRouter, Gemini o NVIDIA |
| Claude Code + `ANTHROPIC_API_KEY` | facoltativo | Claude come cervello; uso a pagamento sul tuo account Anthropic |
| Ollama per Windows | facoltativo | modelli locali: per quelle richieste niente esce dal PC |
| Diritti di amministratore | **no** | tutto si installa nella cartella del progetto e nel tuo profilo utente |

Installando Python spunta **«Add python.exe to PATH»** oppure lascia attivo il launcher `py` (è il predefinito).

## 2. Installare

Il modo più semplice: salva [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) (tasto destro, «Salva link con nome») e fai doppio clic. Prima chiede, poi installa Git e Python solo per il tuo utente se mancano (con winget), scarica V.A.B.S in `%USERPROFILE%\vabs` e lancia `install.ps1`. Si rilancia per aggiornare. Il file non è firmato, quindi Windows può avvisare: se vuoi leggerlo prima, aprilo col Blocco note.

Oppure a mano. Apri **PowerShell** (non come amministratore) nella cartella dove vuoi V.A.B.S:

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Cosa fa l'installatore, in ordine:

1. si ferma se Windows non è x64 o se non trova Python 3.10–3.13 a 64 bit;
2. crea `.venv` nella cartella del progetto;
3. installa pip e i pacchetti **solo con hash SHA-256 verificati** (`requirements-pip.lock`, `requirements.lock`);
4. crea `.env` da `.env.example` e lo limita al tuo utente Windows con `icacls`;
5. avvisa se manca Git Bash e ricorda che su Windows non c'è una gabbia completa per i comandi;
6. lancia `--diagnostics`.

`-ExecutionPolicy Bypass` vale solo per quel processo di PowerShell: la politica del sistema non cambia. Senza git,
scarica lo ZIP da GitHub, estrailo e lancia lo stesso `install.ps1` (per aggiornare servirà uno ZIP nuovo).

## 3. Configurare le chiavi

```powershell
notepad .env
```

Metti almeno una chiave, per esempio `GROQ_API_KEY=...`. Gemini e NVIDIA vogliono la tua conferma esplicita delle
loro condizioni prima della prima richiesta:

```powershell
.\vabs.cmd --gemini-terms
.\vabs.cmd --nvidia-terms
```

**Chiavi fuori dal file in chiaro (consigliato).** Un vault protetto dal tuo account Windows (DPAPI: niente password,
leggibile solo dal tuo utente su questo PC):

```powershell
.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi
.\vabs.cmd --vault-check "$env:LOCALAPPDATA\vabs\keys.vault"
```

Poi togli le chiavi da `.env` e avvia sempre con `--vault "$env:LOCALAPPDATA\vabs\keys.vault"`. Senza `--dpapi` il
vault chiede invece una password. DPAPI protegge dagli altri utenti e dalla copia del file su un altro PC; non protegge
dai programmi che girano con il tuo utente.

**Claude come cervello (facoltativo).** Installa Claude Code seguendo le istruzioni ufficiali di Anthropic, controlla
che `claude --version` funzioni in un PowerShell nuovo, poi metti la tua `ANTHROPIC_API_KEY` in `.env` o nel vault.
L'uso lo fattura Anthropic; imposta un tetto giornaliero come `VABS_BUDGET_CLAUDE_USD_DAY=2`. La versione pubblica non
usa il login di un abbonamento Claude.

## 4. Avviare e usare

```powershell
.\vabs.cmd                 # chat in the terminal
.\vabs.cmd --tui           # interface with tabs
.\vabs.cmd --diagnostics   # health check without models
```

Nella chat: `/quota` mostra richieste e token per provider (dall'API o stimati), `/brain` lo stato di Claude, `/undo`
annulla le ultime modifiche ai file, `/language` passa da inglese a italiano.

**Comandi della shell.** Lo strumento shell usa solo Git Bash (`C:\Program Files\Git\bin\bash.exe` o un altro
`bash.exe` che non sia WSL). Senza Git Bash resta spento e V.A.B.S lo dice.

## 5. Sicurezza su Windows: cosa cambia rispetto a Linux

- **Nessuna gabbia completa.** Su Linux i comandi girano isolati (bubblewrap). Su Windows **ogni** comando della shell
  chiede Sì/No, anche in modalità `auto`. I comandi girano a **integrità bassa** (non possono scrivere i tuoi file fuori
  dalla cartella del progetto) se una prova vera all'avvio riesce; possono comunque leggere i tuoi file e usare la rete.
  Leggi ogni comando prima di dire Sì.
- Il Bash di Claude è **spento** su Windows; Claude legge e modifica i file e delega ai modelli gratuiti.
- Le scritture di file dentro il progetto sono automatiche in modalità `normal`, con `/undo`; la modalità `strict`
  chiede anche quelle.
- Il collegamento tra Claude e V.A.B.S per i permessi usa `127.0.0.1` con un segreto casuale per ogni sessione.
- `.env` è limitato al tuo utente dall'installatore; i permessi tipo `600` su Windows non esistono.

## 6. Stesse funzioni di Linux, altri meccanismi

- Lavori programmati (`--job-add`, `--jobs`): Utilità di pianificazione, cartella `VABS`, per il tuo utente, senza
  amministratore. Un orario saltato parte quando il PC si riaccende. I lavori `boot` vanno in Esecuzione automatica.
  Gli orari `cal:<…>` esistono solo su Linux.
- `--autostart on`, `--desktop`, `--wake on`, `--web-setup`: un file `vabs-*.cmd` nella cartella Esecuzione automatica.
  L'app web resta accesa dall'accesso con pochi consumi (su Linux è una porta in attesa che avvia V.A.B.S solo quando ti colleghi).
- Voce: `install.ps1 -Voice` (stessi pacchetti con hash di Linux, ffmpeg da winget). Altro microfono: `VABS_MIC_DEVICE`.
- Spegnimento dal telefono: `shutdown /s`; notifiche: fumetto nell'area di notifica.
- `--ollama-permission` esiste solo su Linux: spiega perché qui non serve.
- `uninstall.ps1` toglie i file di Esecuzione automatica e i lavori `VABS`.

- App desktop: `install.ps1` mette «V.A.B.S» nel menu Start; la finestra è Edge/Chrome in modalità app (finestra nativa pywebview + WebView2 come ripiego opzionale, con hash). All'avvio controlla integrità e diagnostica e li mostra nella finestra. **Su un vero PC Windows è stata provata solo l'apertura.**

## 7. Dove stanno le cose

| Cosa | Dove |
|---|---|
| Codice, `.venv`, `.env`, `logs\` | la cartella che hai clonato |
| Chat, memoria, impostazioni, vault (se lo metti lì) | `%LOCALAPPDATA%\vabs` |
| Note (vault Obsidian) | `%USERPROFILE%\vabs-vault` |
| Avvio all'accesso (solo con `-Autostart`) | `V.A.B.S.cmd` nella cartella Esecuzione automatica |

## 8. Aggiornare

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update
```

Si ferma senza cambiare niente se hai modifiche locali o se l'aggiornamento non è un fast-forward.

## 9. Disinstallare

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData
```

Il primo toglie `.venv`, `logs` e l'avvio all'accesso; il secondo anche `%LOCALAPPDATA%\vabs`, dopo una conferma.
Chiudi prima V.A.B.S. `.env`, la cartella del codice e `%USERPROFILE%\vabs-vault` non vengono mai cancellati:
toglili tu.

## 10. Problemi

I messaggi dell'installatore sono in italiano; V.A.B.S segue la lingua dell'interfaccia.

| Messaggio | Cosa fare |
|---|---|
| `serve Python 3.10-3.13 x64` | installa Python 3.10–3.13 a 64 bit da python.org, apri un PowerShell nuovo |
| errori di hash o di «requirements.lock» da pip | probabilmente sei su Python 3.14 o a 32 bit: usa 3.10–3.13 a 64 bit |
| `Git Bash non trovato` | installa Git for Windows; il `bash.exe` di WSL non viene mai usato |
| `non serve su Windows` | `--ollama-permission` esiste solo su Linux (sezione 6) |
| la disinstallazione non toglie `.venv` | V.A.B.S è ancora aperto: chiudilo e rilancia la disinstallazione |
| PowerShell rifiuta lo script | usa esattamente il comando `powershell -ExecutionPolicy Bypass -File ...` qui sopra |

## 11. Dati che escono dal PC

Ogni richiesta a Groq, Gemini, OpenRouter, NVIDIA o Anthropic manda la conversazione (e i pezzi di file che servono) a
quell'azienda, secondo le sue condizioni; vedi [LICENZE-TERZE-PARTI.md](LICENZE-TERZE-PARTI.md), sezione «Condizioni dei
provider AI». Le chiavi e i valori di `.env` vengono tolti da ciò che si invia. Solo i modelli Ollama rispondono
senza mandare niente.
