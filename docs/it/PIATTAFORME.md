# Piattaforme: requisiti e limiti

**Lingua / Language:** Italiano · [English](../en/PLATFORMS.md)

| | Linux x86_64 | Linux ARM (aarch64) | macOS | Windows 10/11 x64 | Android | iPhone |
|---|---|---|---|---|---|---|
| Installazione | `setup.sh` · `update.sh` · `uninstall.sh` | uguale | `setup.sh` con Homebrew (Apple Silicon; su Intel alcuni pacchetti bloccati non hanno versioni pronte) | `install.ps1` · `-Update` · `uninstall.ps1` (Windows ARM64 rifiutato da `install.ps1`) | app web in Chrome (PWA), oppure l'app nativa che **compili tu** su un PC con `./android/build.sh` (JDK + SDK, niente Play Store) | solo app web (PWA): Safari → Condividi → Aggiungi alla schermata Home. **Nessuna app nativa** |
| Provato su un dispositivo vero | **sì** (Debian 13, Python 3.13) | solo i test automatici, sulle macchine di GitHub | solo i test automatici, sui Mac di GitHub | in parte (un PC, Windows 11 Home) | app nativa provata sul telefono Samsung dell'autore; provata anche la PWA | non ancora provato |
| Agente e gabbia dei comandi | bubblewrap + passt + seccomp | bubblewrap, ma seccomp è scritto per x86_64 (limite dichiarato); non ancora provato | `sandbox-exec`, acceso solo se una prova vera all'avvio riesce, altrimenti Sì/No a ogni comando; non ancora provato | nessuna gabbia completa: comandi a integrità bassa se una prova riesce, e Sì/No a ogni comando, anche in auto; provato su un PC vero | gira sul PC (il telefono è solo la finestra), nella gabbia del PC | come Android |
| Ingresso vocale | `./setup_voice.sh` (faster-whisper, Vosk, Piper; Python 3.11+) | non ancora provato | `./setup_voice.sh` (ffmpeg da Homebrew); non ancora provato | `install.ps1 -Voice` (ffmpeg da winget); microfono non ancora provato, sintesi vocale provata | riconoscitore vocale di sistema dentro l'app (può usare un servizio remoto del sistema); avvio dell'ascolto provato su un telefono vero | riconoscimento vocale del browser nella PWA: **non verificato** |
| Parola di sveglia (`--wake`) | sì (Vosk) | non ancora provato | Vosk 0.3.44 si installa con `./setup_voice.sh`; servizio launchd; non ancora provato (microfono e frase mai provati su un Mac vero) | Esecuzione automatica; non ancora provato | nessuna parola propria: gesto/tasto dell'assistente di sistema, o «Ok Google, apri V.A.B.S» | no |
| Finestra dell'app desktop | finestra nativa (pywebview), Chromium in modalità app come ripiego | non ancora provato | nativa (WKWebView) con Chromium in modalità app come ripiego; non ancora provato | nativa (WebView2) con Chromium/Edge in modalità app come ripiego; provata l'apertura, non ancora la chat | non applicabile | non applicabile |
| Servizi, lavori programmati, avvio automatico | systemd (timer, servizi utente) | non ancora provato | agenti launchd; non ancora provato | Utilità di pianificazione (senza admin) e cartella Esecuzione automatica; lavori programmati provati | girano sul PC | girano sul PC |
| Spegni il PC | dall'app (`/spegni`, timer systemd) | non ancora provato | System Events; non ancora provato | `shutdown /s`; non ancora provato | comando inviato al PC | comando inviato al PC |
| Controllo dello schermo (`/schermo`, spento di serie) | X11 provato; Wayland (grim + ydotool) non ancora provato | non ancora provato | `screencapture` + `cliclick`; non ancora provato | PowerShell; non ancora provato | non applicabile | non applicabile |
| Notifiche | notifiche del desktop | non ancora provato | Centro notifiche; non ancora provato | fumetto; non ancora provato | Web Push solo dalla PWA (la WebView dell'app nativa non ha Web Push); provato | Web Push solo con la PWA installata nella schermata Home (iOS 16.4+): **non verificato** |
| Allegati e scaricamenti | app web + `/allega` nel terminale | non ancora provato | non ancora provato | non ancora provato | selettore file e fotocamera, scaricamento in Download nell'app nativa (scaricamento provato su un telefono vero) | selettore file della PWA: **non verificato** |

Altri dettagli: avvio `./vabs.sh` (Linux, macOS) o `.\vabs.cmd` (Windows); i comandi girano in bash (su Windows Git Bash di
Git for Windows, mai il `bash.exe` di WSL); cartella dei dati `~/.local/share/vabs` (Linux, macOS) o `%LOCALAPPDATA%\vabs`
(Windows); chiavi in `.env` con permessi 600 (Windows: ristretto con `icacls`), o vault cifrato con password (su Windows
anche **DPAPI**: `--vault-create FILE --dpapi`); avvio all'accesso solo se lo chiedi (`--autostart on`, o `--web-setup` per l'app web); solo su Linux le
pianificazioni `cal:<…>` e `--ollama-permission`.

«Non ancora provato» vuol dire che nessuno l'ha provato a mano su un dispositivo vero. Su macOS, Windows e Linux ARM i test
automatici girano anche sulle macchine di GitHub (vedi [Come è stato verificato](#come-è-stato-verificato)). iPhone: mai provato.

Windows passo per passo: [WINDOWS.md](WINDOWS.md).

**macOS (non ancora provato su un Mac vero), passo per passo: [MACOS.md](MACOS.md).** `./setup.sh` installa con Homebrew (Apple Silicon; sui Mac Intel
alcuni pacchetti bloccati non hanno versioni pronte). Gabbia dei comandi con `sandbox-exec` incluso nel sistema (home
privata, scritture solo nel progetto, rete spenta salvo i comandi confermati), accesa **solo se una prova vera
all'avvio riesce**, altrimenti ogni comando chiede Sì/No. Niente limiti RAM/processi. Servizi, lavori, avvio vocale e
avvio automatico usano launchd; la parola di sveglia vocale si installa anche su macOS (Vosk 0.3.44) ma non è ancora provata su un Mac vero. Android e iPhone: vedi la tabella (il lavoro lo fa il PC; il telefono è la finestra).

**Python:** 3.10, 3.11, 3.12, 3.13 per il programma base; consigliato **3.11 o più recente**. La **voce sul PC**
(faster-whisper, Vosk) richiede **Python 3.11+**. Python 3.14 e successivi non sono ancora nel lock: gli installatori si
fermano spiegando il motivo (nessun ripiego senza hash). Su Windows usa il Python di python.org, non quello del
Microsoft Store.

**Lingua:** [English](../en/PLATFORMS.md) · Italiano · [中文](../zh/PLATFORMS.md) · [हिन्दी](../hi/PLATFORMS.md) · [Español](../es/PLATFORMS.md) · [العربية](../ar/PLATFORMS.md)
`VABS_LANG`). La documentazione è in inglese e in italiano, le pagine principali anche in cinese, hindi, spagnolo e arabo.

## Perché Windows non ha la gabbia, e cosa fa V.A.B.S

L'isolamento dei comandi della shell si basa sui namespace di Linux (bubblewrap), che Windows non ha. V.A.B.S non
finge: su Windows **chiude** (fail-closed).

- Ogni comando dello strumento shell chiede Sì/No, anche in modalità `auto`, con l'avviso che gira senza isolamento.
- Lo strumento Bash di Claude è rifiutato; Claude continua a lavorare con Read/Edit/Write e con la squadra gratuita
  (MCP `delega`).
- Il ponte dei permessi tra Claude (server MCP) e V.A.B.S usa TCP solo su 127.0.0.1, con un segreto casuale per ogni
  sessione (su Linux: un socket Unix in una cartella 0700).
- Servizi, lavori programmati, avvio vocale, avvio automatico e collegamento sul desktop usano l'Utilità di
  pianificazione e la cartella Esecuzione automatica al posto di systemd. Solo gli orari `cal:<…>` e
  `--ollama-permission` (altrove non serve) esistono solo su Linux.

## Come è stato verificato

- GitHub CI: a ogni modifica la suite intera gira su Linux x86_64, Linux ARM, Windows e macOS su Intel; su macOS con Apple
  Silicon una volta alla settimana, quando GitHub ha una macchina libera (ultimo giro completo: 23/12/2026). Le prove fatte per un altro sistema si saltano, molte su Windows. Sono modelli finti su macchine virtuali: non è una
  prova su un computer vero.
- Linux x86_64: suite di test automatica completa (2026-12-28); installazione vera dal lock con hash su Python 3.10,
  3.12 e 3.13 (2026-12-10).
- Windows: un computer vero (24/12/2026, Windows 11 Home, 4 GB): installazione, diagnostica, comandi a integrità bassa,
  lavori programmati, sintesi vocale, apertura della finestra dell'app, disinstallazione. Lì **non ancora provati**: la chat
  nell'app, il microfono, `uninstall.ps1 -PurgeData` e le versioni successive a quel giorno.
- macOS: **mai provato a mano** su un Mac vero.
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
