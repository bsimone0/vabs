# Piattaforme: requisiti e limiti

**Lingua / Language:** Italiano · [English](../en/PLATFORMS.md)

| | Linux x86_64 | Linux aarch64 | Windows 10/11 x64 |
|---|---|---|---|
| Installa / aggiorna / disinstalla | `setup.sh` · `update.sh` · `uninstall.sh` | uguale | `install.ps1` · `install.ps1 -Update` · `uninstall.ps1` |
| Avvio | `./vabs.sh` | `./vabs.sh` | `.\vabs.cmd` |
| Provato su un computer vero | **sì** (Debian 13, Python 3.13) | no | **no** (adattatori provati su Linux per simulazione, sintassi PowerShell controllata con `pwsh`) |
| Gabbia per i comandi | sì (bubblewrap + passt + seccomp) | sì, ma seccomp è scritto per x86_64 | **nessuna gabbia completa**: ogni comando della shell chiede Sì/No, anche in modalità auto; il Bash di Claude è spento. Ora i comandi girano a **integrità bassa** (non scrivono fuori dalla cartella del progetto) se una prova vera all'avvio riesce |
| Shell per i comandi | bash | bash | Git Bash (Git for Windows); mai il `bash.exe` di WSL |
| Chiavi a riposo | `.env` con permessi 600, o vault con password | uguale | `.env` ristretto al tuo utente (`icacls`), vault con password, o vault con **DPAPI** (`--vault-create FILE --dpapi`) |
| Cartella dei dati | `~/.local/share/vabs` (XDG) | uguale | `%LOCALAPPDATA%\vabs` |
| Pacchetti Python dal lock | sì | sì | sì |
| Voce (faster-whisper), Python 3.11+ | sì | sì | non provata |
| Servizi systemd (servizio dell'app web, lavori programmati, avvio vocale, avvio automatico) | sì | sì | **no**: queste opzioni si fermano spiegando il motivo |
| Avvio all'accesso | solo se lo chiedi (`--autostart on`) | uguale | solo se lo chiedi (`install.ps1 -Autostart`) |

Windows passo per passo: [WINDOWS.md](WINDOWS.md).

**macOS (non ancora provato su un Mac vero), passo per passo: [MACOS.md](MACOS.md).** `./setup.sh` installa con Homebrew (Apple Silicon; sui Mac Intel
alcuni pacchetti bloccati non hanno versioni pronte). Gabbia dei comandi con `sandbox-exec` incluso nel sistema (home
privata, scritture solo nel progetto, rete spenta salvo i comandi confermati), accesa **solo se una prova vera
all'avvio riesce**, altrimenti ogni comando chiede Sì/No. Niente limiti RAM/processi; le opzioni systemd (servizi,
lavori, parola di attivazione, avvio automatico) non ci sono. Android non è supportato.

**Python:** 3.10, 3.11, 3.12, 3.13 per il programma base; consigliato **3.11 o più recente**. La **voce sul PC**
(faster-whisper, Vosk) richiede **Python 3.11+**. Python 3.14 e successivi non sono ancora nel lock: gli installatori si
fermano spiegando il motivo (nessun ripiego senza hash). Su Windows usa il Python di python.org, non quello del
Microsoft Store.

**Lingua:** l'interfaccia è in inglese o in italiano su ogni piattaforma (inglese di base, `/language` o `/lingua`,
`VABS_LANG`). La documentazione è in inglese e in italiano.

## Perché Windows non ha la gabbia, e cosa fa V.A.B.S

L'isolamento dei comandi della shell si basa sui namespace di Linux (bubblewrap), che Windows non ha. V.A.B.S non
finge: su Windows **chiude** (fail-closed).

- Ogni comando dello strumento shell chiede Sì/No, anche in modalità `auto`, con l'avviso che gira senza isolamento.
- Lo strumento Bash di Claude è rifiutato; Claude continua a lavorare con Read/Edit/Write e con la squadra gratuita
  (MCP `delega`).
- Il ponte dei permessi tra Claude (server MCP) e V.A.B.S usa TCP solo su 127.0.0.1, con un segreto casuale per ogni
  sessione (su Linux: un socket Unix in una cartella 0700).
- Le opzioni che richiedono systemd o D-Bus (`--web-setup`, `--wake`, `--jobs`, `--autostart`, `--desktop`, …) si
  fermano con un messaggio chiaro invece di funzionare a metà.

## Come è stato verificato

- Linux x86_64: suite di test automatica completa (2026-12-14); installazione vera dal lock con hash su Python 3.10,
  3.12 e 3.13 (2026-12-10).
- Windows: **nessun computer Windows vero è stato usato**. Gli adattatori Windows (`vabs/oscompat.py`,
  `vabs/dpapi.py`) sono provati su Linux forzando il ramo Windows e con un DPAPI finto; `install.ps1`/`uninstall.ps1`
  sono controllati con il parser di PowerShell (`pwsh`), non eseguiti su Windows. Considera il supporto Windows
  **sperimentale** finché qualcuno non segnala un'installazione vera.
- `lockcheck.py`: risoluzione con pip, hash compresi, di `requirements.lock` per Linux x86_64, Linux aarch64 e
  Windows x64 × Python 3.10–3.13.

## Differenze per piattaforma

- **Python 3.10**: versioni più vecchie di numpy (2.2.6), onnxruntime (1.23.2), jiter e platformdirs. **Niente voce sul
  PC**: il lock della voce per 3.10 richiederebbe `filelock` 4.1.0, con avvisi di sicurezza corretti solo per Python
  3.11+.
- **Windows**: in più `colorama`; i permessi dei file sono ACL di Windows (600/700 lì non hanno effetto: l'installatore
  restringe `.env` con `icacls`); gli alberi di processi si fermano con `taskkill /T`.
- **Filesystem che non distinguono maiuscole e minuscole** (Windows, dischi FAT/exFAT/NTFS): le righe di
  `.agentignore` valgono senza distinguere maiuscole e minuscole.
