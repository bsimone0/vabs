# Piattaforme: requisiti e limiti

**Lingua / Language:** Italiano · [English](../en/PLATFORMS.md)

| | Linux x86_64 | Linux aarch64 | Windows x64 | macOS Apple Silicon | macOS Intel |
|---|---|---|---|---|---|
| Installazione | `setup.sh` (Debian/Ubuntu) | `setup.sh` | solo chiavetta | solo chiavetta | solo chiavetta |
| Provata su macchina vera | **sì** (Debian 13, Python 3.13) | no | no | no | no |
| Gabbia dei comandi | sì (bubblewrap + passt) | sì, ma seccomp scritto per x86_64 | no: Sì/No per ogni codice | no: Sì/No | no: Sì/No |
| Pacchetti Python dal lock | sì | sì | sì | sì | sì (versioni più vecchie, vedi sotto) |
| Claude Code sulla chiavetta | sì | no | sì | sì | sì |
| Voce (faster-whisper), Python 3.11+ | sì | sì | sì | sì | sì |
| Avvio vocale (Vosk), Python 3.11+ | sì | sì | sì | **no** (nessun pacchetto) | **no** |
| Servizi systemd, app web | sì | sì | no | no | no |

In questa tabella «sì» fuori dalla prima colonna vuol dire che i pacchetti si risolvono e il codice lo prevede, non che
sia stato provato su quella piattaforma (vedi la riga «Provata su macchina vera»).

**Python:** 3.10, 3.11, 3.12, 3.13 per il programma base. Consigliato **3.11 o successivo**. La **voce sul PC**
(faster-whisper, Vosk) richiede **Python 3.11+**: con 3.10 non è disponibile e lo spiega (vedi sotto). Python 3.14 e
successivi non sono ancora nel lock: `setup.sh` e la chiavetta si fermano con una spiegazione (nessun ripiego senza
hash).

**Lingua:** l'interfaccia del programma è in italiano o in inglese su ogni piattaforma (inglese di base, `/lingua` o `/language`, `VABS_LANG`); la voce sul PC segue la stessa lingua. La documentazione è in italiano e in inglese.

## Come è stato verificato (2026-12-10)

- `portable/build_usb.py --verifica-lock`: risoluzione con pip, hash compresi, di `requirements.lock` per le 5
  piattaforme × 4 versioni di Python (20/20); `requirements-voice.lock` solo per Python 3.11–3.13 (dal 2026-12-11).
- Installazione pulita vera da lock con hash su Linux x86_64 con Python 3.10, 3.12 e 3.13 (`pip check` pulito,
  import dei moduli principali); lock voce installato e importato su Python 3.13.
- `pip-audit` su ogni combinazione piattaforma/Python.
- Windows, macOS e Linux aarch64: solo risoluzione dei pacchetti, **nessuna prova su un computer vero**.

## Differenze per piattaforma

- **Python 3.10**: versioni più vecchie di numpy (2.2.6), onnxruntime (1.23.2), jiter e platformdirs nel programma
  base. **Niente voce sul PC**: il lock voce per 3.10 richiederebbe `filelock` 4.1.0, con avvisi di sicurezza noti
  corretti solo in versioni che richiedono Python 3.11; per questo `requirements-voice.lock` vale solo da 3.11 e
  `setup_voice.sh`, `/voice` e `--wake on` su 3.10 si fermano spiegando il motivo, senza installare niente.
- **Windows**: `colorama` in più; nessuna gabbia; percorsi e permessi dei file gestiti da Windows (i permessi 600/700
  non hanno lo stesso effetto).
- **macOS Intel**: dalle versioni `cryptography` 49 e `onnxruntime` 1.24 i progetti pubblicano solo pacchetti Apple
  Silicon, quindi il lock usa `cryptography` 48.0.1 e `onnxruntime` 1.23.2 (vincoli in `requirements-constraints.txt`).
  `cryptography` 48.0.1 ha avvisi noti su verifica di certificati X.509 e PKCS#7: V.A.B.S usa solo AES-GCM ed EC.
- **macOS in generale**: `avvia.command` cerca un Python 3.10+ (python.org o Homebrew) e salta quello di sistema;
  la chiavetta toglie la «quarantena» di Gatekeeper al programma `claude`.
- **Filesystem che non distinguono le maiuscole** (macOS, Windows, chiavette FAT/exFAT): le righe di `.agentignore`
  valgono senza distinzione di maiuscole.
- **Android (Termux)**: non supportato.
