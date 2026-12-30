# Licenze di terze parti

**Lingua / Language:** Italiano · [English](../en/THIRD-PARTY-LICENSES.md)

V.A.B.S è distribuito con licenza **GPL-3.0-or-later** (testo in [LICENSE](../../LICENSE)). Il repository non contiene
le dipendenze Python: `pip` le scarica da PyPI con hash verificati (`requirements.lock`, `requirements-voice.lock`).
Dal 2026-12-14 la chiavetta USB portatile non esiste più: V.A.B.S non ridistribuisce alcun pacchetto, modello o
programma, pubblica solo il proprio codice sorgente. (Prima di quella data una chiavetta personale portava i wheel di
`requirements.lock`; la chiavetta per altri, `--per-terzi`, era sospesa ed è stata tolta con il resto.)

Questa pagina è una ricognizione tecnica, non una consulenza legale.

## Come è stato verificato (2026-12-11)

- Per ogni versione fissata nei due lock sono stati letti i metadati pubblicati su PyPI: `License-Expression`, campo
  `License` e classificatori `License ::`. Dove i metadati danno solo una famiglia (per esempio «BSD») la tabella
  riporta quella, senza indovinare la variante.
- I marcatori dei lock sono stati valutati per Linux x86_64/aarch64, Windows x64, macOS arm64/x86_64 con Python
  3.10–3.13 (programma base) e 3.11–3.13 (voce), per sapere chi viene davvero installato e dove.
- Modelli, voci, piper-tts e icona: verifica approfondita con fonti ufficiali e grado di certezza in «Modelli, voci e
  icona: verifica del 2026-12-11»; il font è in «Altro materiale».

Tutte le licenze dei pacchetti sono compatibili con la GPL-3.0.

## Programma base (`requirements.lock`): installato con `setup.sh` (Linux) o `install.ps1` (Windows)

| Licenza (metadati) | Pacchetti e versioni |
|---|---|
| GPL-3.0-or-later | piper-tts 1.9.0 (per questo anche V.A.B.S non può essere distribuito con licenze più permissive) |
| MIT | annotated-types 0.8.0, anyio 4.16.0, coloredlogs 15.0.1, exceptiongroup 1.3.2, h11 0.16.0, humanfriendly 10.1, jiter 0.18.0 / 0.19.0, linkify-it-py 2.2.0, markdown-it-py 4.3.0, mdit-py-plugins 0.7.0, mdurl 0.1.2, onnxruntime 1.23.2 / 1.32.0, pathvalidate 3.3.1, platformdirs 4.12.4 / 4.14.9, pydantic 2.14.4, pydantic-core 2.50.5, pypinyin 0.56.0, rich 15.0.0, textual 8.2.8, typing-inspection 0.4.5 |
| MIT-0 | cffi 2.1.1 |
| BSD-3-Clause | httpcore 1.0.9, httpx 0.29.0, idna 3.20, protobuf 7.36.2, psutil 7.2.2, pycparser 3.11 / 3.12, pypdf 7.4.2, python-dotenv 1.2.4 |
| BSD-2-Clause | pygments 2.21.0 |
| BSD-3-Clause | pywebview 6.2.1 (finestra nativa dell'app desktop, opzionale: `requirements-app.lock`) |
| LGPL-2.1-or-later | PyGObject 3.58.2 (solo Linux, opzionale, installato da PyPI; pycairo 1.29.2: LGPL-2.1-only OR MPL-1.1) |
| MIT (finestra dell'app, opzionale) | bottle 0.13.5, proxy-tools 0.1.0; su Windows pythonnet 3.1.0 / 3.2.1 e clr-loader 0.3.1; su macOS pyobjc-core e pyobjc-framework-* 12.2.2 / 13.1 |
| BSD (variante non indicata) | colorama 0.4.6, mpmath 1.3.0, pyreadline3 3.5.6, sympy 1.14.0 |
| Apache-2.0 | distro 1.9.0, flatbuffers 25.12.19, openai 2.54.0 |
| Apache-2.0 OR BSD-3-Clause | cryptography 48.0.1 / 51.0.0 |
| Apache-2.0 OR BSD-2-Clause | packaging 26.4 |
| MIT OR Apache-2.0 | sniffio 1.3.1 |
| MPL-2.0 | certifi 2026.11.20, pathspec 1.1.1 |
| MPL-2.0 AND MIT | tqdm 4.70.1 |
| PSF-2.0 | typing-extensions 4.16.0 |
| BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | numpy 2.4.6 / 2.5.5 |
| BSD (classificatore; testo di licenza dei NumPy Developers) | numpy 2.2.6 |

## Solo voce sul PC (`requirements-voice.lock`, Python 3.11+, installato con `setup_voice.sh`)

Pacchetti in più rispetto al programma base (quelli comuni sono nella tabella sopra):

| Licenza (metadati) | Pacchetti e versioni |
|---|---|
| MIT | charset-normalizer 3.5.3, ctranslate2 4.9.1, faster-whisper 1.2.1, filelock 4.3.2, pyyaml 6.0.4, srt 3.5.3, truststore 0.10.5, urllib3 2.8.0 |
| BSD-3-Clause | av 18.1.1 / 19.0.2, click 8.5.1, fsspec 2026.9.0, httpcore2 2.17.0, httpx2 2.17.0, websockets 17.4 |
| Apache-2.0 | hf-xet 1.8.0, huggingface-hub 2.5.0, requests 2.34.2, tokenizers 0.23.3, vosk 0.3.45 |

## Pacchetti solo su alcune piattaforme o versioni di Python

- **Solo Windows**: colorama 0.4.6; pyreadline3 3.5.6 (solo Windows con Python 3.10).
- **Solo Python 3.10**: exceptiongroup 1.3.2, jiter 0.18.0, numpy 2.2.6, platformdirs 4.12.4, pycparser 3.11.
- **Python 3.10 e macOS Intel**: onnxruntime 1.23.2 con coloredlogs, humanfriendly, mpmath e sympy.
- **Solo macOS Intel**: cryptography 48.0.1 (altrove 51.0.0).
- **Voce su macOS**: vosk 0.3.44 invece di 0.3.45 (l'ultima versione con il pacchetto macOS).
- **Finestra dell'app desktop (opzionale, `requirements-app.lock`)**: pywebview, bottle, proxy-tools ovunque; PyGObject e pycairo solo su Linux (usano WebKitGTK di sistema); pythonnet e clr-loader solo su Windows (WebView2); pyobjc solo su macOS. V.A.B.S non li ridistribuisce: ogni utente li installa da PyPI con hash verificati; le librerie LGPL-2.1 restano pacchetti separati e sostituibili (collegamento dinamico).
- Le versioni doppie (per esempio av 18.1.1 / 19.0.2, numpy 2.4.6 / 2.5.5) dipendono dalla versione di Python.

## Voci tolte o mai installate

- **Tolti dal lock della voce** quando la voce è diventata installabile solo da Python 3.11: av 17.1.0, filelock 4.1.0,
  httpcore2 2.14.0, httpx2 2.14.0, websockets 16.1.1, tomli 2.5.0 e le versioni per 3.10 di exceptiongroup, jiter,
  numpy, platformdirs, pycparser e pyreadline3. **tomli** non è più in nessun lock ed esce dall'elenco.
- **httpx2-jsfetch 1.0** (BSD-3-Clause) compare in `requirements-voice.lock` ma il suo marcatore vale solo nel browser
  (Pyodide): non viene installato su nessuna piattaforma supportata.

## Obblighi di attribuzione e ridistribuzione

- Con `setup.sh`, `setup_voice.sh` e `install.ps1` i pacchetti arrivano da PyPI al computer dell'utente: V.A.B.S non
  li ridistribuisce.
- **piper-tts** è GPL-3.0-or-later: chi ridistribuisce il suo wheel (per esempio una cartella o un disco con tutti i
  pacchetti installati dato a qualcuno) deve fornire il sorgente corrispondente completo, espeak-ng compreso (non è
  nell'sdist), sul supporto o con un'offerta scritta (GPL §6(a) o §6(b)). V.A.B.S non lo fa più.
  Dettagli in «Piper TTS (motore di sintesi vocale)».

## Altro materiale

- `vabs/claude_plugin/`: quattro skill adattate (modificate) dal progetto caveman, Apache-2.0, © 2026 Julius Brussee
  (`vabs/claude_plugin/NOTICE-caveman`, `vabs/claude_plugin/LICENSE-caveman-Apache-2.0`). Apache-2.0 è compatibile con GPL-3.0.
- **Claude Code** (`claude`) è software di Anthropic con i suoi termini: V.A.B.S non lo include né lo copia; lo
  installa l'utente. Le chiavette personali fatte prima del 2026-12-11 avevano la cartella `claude/`: non vanno date ad
  altri.
- **Scaricati al primo uso**, non inclusi nel repository, con licenze proprie (non riverificati in
  questa revisione):
  - modello di riconoscimento vocale faster-whisper `small` (Systran/faster-whisper-small su Hugging Face): MIT;
  - modelli Vosk `vosk-model-small-it-0.22` e `vosk-model-small-en-us-0.15` (avvio vocale, uno per lingua
    dell'interfaccia): Apache 2.0 secondo la pagina dei modelli Vosk (modello inglese controllato il 2026-12-13);
    scaricati con impronta SHA-256 fissata; per le altre lingue, stessa pagina letta il 2026-12-28:
    `vosk-model-small-es-0.42`, `vosk-model-small-fr-0.22`, `vosk-model-small-de-0.15`, `vosk-model-small-pt-0.3`,
    `vosk-model-small-ca-0.4`, `vosk-model-small-nl-0.22`, `vosk-model-small-pl-0.22`, `vosk-model-small-ru-0.22`
    (Apache 2.0) e `vosk-model-small-cs-0.4-rhasspy` (MIT); lette il 2026-12-31: `vosk-model-small-cn-0.22` e
    `vosk-model-small-hi-0.22` (Apache 2.0);
  - voci Piper e modelli Ollama: vedi le sezioni seguenti.
- **Font** Hanken Grotesk (SIL Open Font License, Google Fonts): caricato dalle guide HTML da Google Fonts, non
  incluso nel repository.
- `assets/vabs.svg`: icona del progetto, disegnata nel repository il 2026-12-11 (vedi «Icona del progetto» più sotto).

## Modelli, voci e icona: verifica del 2026-12-11

Due passaggi di verifica, entrambi il 2026-12-11 (elenco completo in «Fonti»). **Verificata** = testo della licenza
letto alla fonte ufficiale; **parzialmente verificata** = solo metadati, solo alcune clausole o solo una copia
d'archivio; **non verificabile** = prove insufficienti. Nessun modello e nessuna voce sono stati scaricati; l'sdist di
piper-tts 1.9.0 è stato scaricato in una cartella temporanea solo per elencarne il contenuto (SHA-256 confrontato con
PyPI), senza installarlo.

### Modelli locali (Ollama)

- **Chi distribuisce**: V.A.B.S non contiene né copia alcun modello. I modelli
  li scarica il programma Ollama dal proprio registro, solo dopo la conferma dell'utente. Ollama è un programma
  separato con licenza MIT.
- **Pesi, codice e runtime sono cose diverse**: le licenze della tabella valgono per i pesi. Il codice di V.A.B.S che
  parla con Ollama è GPL-3.0-or-later; il runtime Ollama è MIT; il testo della licenza dei pesi viaggia dentro il
  pacchetto Ollama (strato «license»).
- **Corrispondenza tag → modello**: per ogni tag la pagina della libreria Ollama mostra un file di licenza uguale a
  quello del repository ufficiale; la variante esatta (Instruct) è dedotta da nome, parametri e licenza, perché Ollama
  non pubblica l'impronta dei pesi originali. Sul PC di riferimento `qwen2.5:3b` ha digest `357c53fb659c` (lo stesso
  della pagina della libreria) e il suo strato di licenza (`b5c0e5cf74cf`, letto in sola lettura dall'API locale) è la
  Qwen Research License.
- **Varianti della stessa famiglia**: le condizioni cambiano davvero. Nella famiglia Qwen2.5 solo i modelli 3B (e il
  72B, non proposto) usano la Qwen Research License; tutti gli altri proposti sono Apache-2.0. I blog ufficiali Qwen2.5
  e Qwen2.5-Coder lo confermano. **Discrepanza**: l'indirizzo QwenLM/Qwen2.5 oggi porta al repository QwenLM/Qwen3, il
  cui README dice che tutti i modelli a pesi aperti sono Apache 2.0; prevale il file LICENSE del modello specifico.
- **Registro Ollama**: i Termini del servizio di Ollama (aggiornati ad agosto 2026) non concedono né modificano le
  licenze dei modelli; chiedono uso lecito, nessuna violazione di diritti altrui, età minima di 18 anni, e vietano
  l'accesso automatizzato senza permesso. Se il download tramite il programma Ollama ufficiale rientri in
  quest'ultimo divieto non è chiarito (interpretazione: è l'uso previsto del programma).

| Tag Ollama | Modello ufficiale (produttore) | Licenza dei pesi | Stato |
|---|---|---|---|
| `qwen2.5:3b` | Qwen2.5-3B-Instruct (Alibaba Cloud, Qwen) | **Qwen Research License** del 19/09/2024 | verificata |
| `qwen2.5-coder:3b` | Qwen2.5-Coder-3B-Instruct (Alibaba Cloud) | **Qwen Research License** del 19/09/2024 | verificata |
| `qwen2.5:1.5b`, `qwen2.5:7b`, `qwen2.5:14b` | Qwen2.5 Instruct 1.5B, 7B, 14B (Alibaba Cloud) | Apache-2.0 | verificata |
| `qwen2.5-coder:7b`, `qwen2.5-coder:14b`, `qwen2.5-coder:32b` | Qwen2.5-Coder Instruct (Alibaba Cloud) | Apache-2.0 | verificata (metadati ufficiali, blog e licenza nel pacchetto Ollama) |
| `qwen3:4b`, `qwen3:8b`, `qwen3:14b` | Qwen3 4B, 8B, 14B (Alibaba Cloud) | Apache-2.0 | verificata |
| `llama3.2:3b` | Llama-3.2-3B-Instruct (Meta) | Llama 3.2 Community License (25/09/2024) + Acceptable Use Policy | verificata |
| `llama3.1:8b` | Llama-3.1-8B-Instruct (Meta) | Llama 3.1 Community License (23/07/2024) + Acceptable Use Policy | verificata (testo uguale a 3.2 salvo nomi, date e indirizzi) |
| `gemma2:2b`, `gemma3:4b`, `gemma3:12b`, `gemma3:27b` | Gemma 2 e Gemma 3 (Google) | Gemma Terms of Use (modificati il 01/04/2026) + Prohibited Use Policy (21/02/2024) | verificata |
| `phi3.5:3.8b` | Phi-3.5-mini-instruct (Microsoft) | MIT | verificata |

**Qwen Research License** (`qwen2.5:3b`, che fino al 2026-12-11 era il modello locale predefinito per l'uso senza
internet, e `qwen2.5-coder:3b`; il predefinito ora è `qwen2.5:1.5b`, Apache-2.0):

- concede uso, copia, modifica e distribuzione **solo per scopi non commerciali** e definisce «Non-Commercial» come
  «solo per ricerca o valutazione» (§1.i, §2.a); chi usa i materiali «commercially» deve chiedere una licenza ad
  Alibaba Cloud (§2.b). La parola «commercial» non è definita; non esistono, nelle fonti ufficiali trovate, eccezioni
  per l'uso personale;
- chi ridistribuisce i pesi o li rende disponibili in un prodotto o servizio deve consegnare copia dell'accordo,
  segnalare i file modificati e conservare un file «Notice» con la frase «Qwen is licensed under the Qwen RESEARCH
  LICENSE AGREEMENT, Copyright (c) Alibaba Cloud. All Rights Reserved.» (§3); chi usa il modello o i suoi output per
  addestrare un modello distribuito deve indicare «Built with Qwen» o «Improved using Qwen» (§4.b);
- legge cinese e foro di Hangzhou (§8); la licenza cessa in caso di violazione (§7); è prevista una manleva (§6.d);
  servono licenze separate per ogni uso non espressamente previsto (§9.a).

| Caso | Cosa dice il testo | Classificazione | Domanda da porre ad Alibaba Cloud |
|---|---|---|---|
| uso personale quotidiano come assistente senza internet | concessione solo per «research or evaluation» | non determinato | l'uso privato e gratuito come assistente personale rientra nei «Non-Commercial purposes»? |
| studio e sperimentazione personale | «research or evaluation» | interpretazione favorevole plausibile, non confermata | provare e studiare il modello senza pubblicare risultati è «research or evaluation»? |
| sviluppo e test di V.A.B.S | valutare il modello dentro un software | non determinato, interpretazione favorevole plausibile | provare il modello dentro un software open source non commerciale è «evaluation»? |
| uso per attività professionali | uso commerciale solo con licenza separata (§2.b) | non coperto senza licenza separata se l'attività è commerciale | usare il modello come strumento nel proprio lavoro, senza venderlo, è «commercially using»? |
| distribuzione di V.A.B.S, che permette di scaricare il modello | la §3 riguarda chi distribuisce i materiali; V.A.B.S non li contiene | non determinato (interpretazione: obblighi a carico di chi scarica e usa) | un software che chiede a Ollama di scaricare il modello deve riportare l'accordo o il Notice? |
| app web condivisa con altre persone | «make … available as part of a product or service that contains any of them» (§3) | non determinato | far usare il modello ad altre persone tramite un'app web privata è «making available»? |

**Llama 3.2 e 3.1** (testi letti per intero, uguali salvo nomi, date e indirizzi): chi distribuisce i materiali Llama,
o un prodotto o servizio che li contiene, deve consegnare l'accordo, mostrare «Built with Llama» e conservare il file
«Notice»; sopra i 700 milioni di utenti attivi mensili serve una licenza di Meta. L'Acceptable Use Policy vieta di
usare **o permettere ad altri di usare** il modello per attività illecite, pericolose o ingannevoli e chiede di
informare gli utenti finali dei rischi noti del proprio sistema di IA (punto 4). L'esclusione di chi risiede
nell'Unione europea riguarda solo i modelli multimodali di Llama 3.2, non il 3B solo testo.

**Gemma**: i Terms of Use si applicano a Gemma 2 e Gemma 3 (elencati nell'appendice). «Distribution» comprende anche
rendere Gemma disponibile come servizio via web o API («Hosted Service»): chi distribuisce deve imporre le restrizioni
d'uso (§3.2) come clausola vincolante, consegnare i Termini, segnalare le modifiche e, fuori dai servizi ospitati,
allegare il file «Notice». La Prohibited Use Policy vieta di usare **o permettere ad altri di usare** Gemma per
contenuti che violano diritti, attività illegali o pericolose, disinformazione, decisioni automatiche in ambiti che
toccano diritti delle persone, esercizio abusivo di professioni e contenuti sessuali espliciti. Google non rivendica
diritti sugli output (§3.3). Le versioni precedenti dei Termini sono archiviate da Google: quale versione valga per un
modello scaricato prima del 01/04/2026 non è stato verificato.

**Phi-3.5 (MIT) e modelli Apache-2.0**: chi ridistribuisce i pesi conserva licenza e avvisi (per Apache-2.0 anche il
file NOTICE, se presente).

**Situazioni da distinguere** (l'accesso via web non equivale alla distribuzione dei pesi):

- **distribuzione dei pesi** (copiarli a qualcuno, per esempio su un disco): obblighi di §3 Qwen, §1.b Llama, §3.1
  Gemma, licenza e avvisi per MIT e Apache-2.0. V.A.B.S non lo fa;
- **download da parte dell'utente** tramite Ollama: l'utente riceve i pesi insieme al file di licenza e, usandoli,
  accetta le condizioni del modello («by using…» in Qwen, Llama e Gemma); i Termini di Ollama non le modificano;
- **uso locale da parte del proprietario**: valgono le restrizioni d'uso (Qwen solo ricerca o valutazione, Llama
  Acceptable Use Policy, Gemma Prohibited Use Policy); nessun obbligo di distribuzione;
- **servizio web offerto ad altri** tramite l'app web di V.A.B.S (ruolo ospite, link pubblico): i pesi non lasciano il
  PC, ma per Gemma è esplicitamente un «Hosted Service» (quindi «Distribution»); per Llama e Qwen le licenze parlano di
  «make available … a product or service» senza definirlo; in tutti i casi le politiche d'uso coprono anche ciò che
  fanno gli altri utenti. Classificazione: non determinato per Llama e Qwen, obblighi di distribuzione probabili per
  Gemma;
- **accesso commerciale**: escluso per Qwen Research senza licenza separata; ammesso per Llama (soglia dei 700
  milioni), Gemma (nel rispetto dei Termini), MIT e Apache-2.0.

### Piper TTS (motore di sintesi vocale)

- **Versione fissata**: piper-tts 1.9.0 (`requirements.lock`, con hash). Metadati PyPI: `License: GPL-3.0-or-later`,
  autori «The Home Assistant Authors», progetto OHF-Voice/piper1-gpl (licenza del repository GPL-3.0, file `COPYING`,
  tag `v1.9.0`). Verificata.
- **Contenuto dell'sdist** `piper_tts-1.9.0.tar.gz` (128 voci, SHA-256 uguale a PyPI): codice di piper, `COPYING`,
  `licenses/LICENSE.g2pW-Apache-2.0`, dati con licenza propria (`hebrew/` MIT, `lithuanian/` derivato da opere CC BY
  4.0, `rules/` GPL-3.0-or-later) e `CMakeLists.txt`, che contiene in linea lo script di patch di espeak-ng. **Non
  contiene il sorgente di espeak-ng**: c'è solo il ponte `espeakbridge.c`. La build scarica espeak-ng da
  `https://github.com/espeak-ng/espeak-ng.git` al commit `724808c5a83f` (2026-04-03), lo modifica con la patch e copia
  nel pacchetto `espeak-ng-data`.
- **espeak-ng a quel commit**: GPL-3.0-or-later (`COPYING`, README), con parti sotto `COPYING.BSD2` (getopt per
  Windows), `COPYING.APACHE` e `COPYING.UCD`. Il wheel installato contiene `espeakbridge.so` (espeak-ng compilato) e
  `espeak-ng-data` (circa 20 MB).
- **Installazione personale** (PyPI con `setup.sh` o `setup_voice.sh`): V.A.B.S non trasmette piper-tts; la GPL-3.0
  permette di eseguire e usare le opere che non si trasmettono «senza condizioni» (§2). Nessun obbligo.
- **Dare ad altri i pacchetti installati** (una cartella o un disco con i wheel, come faceva la chiavetta): è
  trasmissione di codice oggetto. Valgono la GPL-3.0 §6(a) (sorgente corrispondente sullo stesso supporto) o la §6(b)
  (offerta scritta valida almeno 3 anni); la §6(c) non è disponibile (il wheel arriva da PyPI senza offerta scritta).
  Il sorgente corrispondente comprende l'sdist **più** il sorgente di espeak-ng al commit `724808c5a83f` e gli script
  per ricostruire il wheel; un semplice link al repository upstream da solo non basta.
- **Cosa fa V.A.B.S**: niente di questo dal 2026-12-14. La chiavetta e la sua modalità `--per-terzi` (sospesa dal
  2026-12-12 in attesa di verifica legale) sono state tolte dal codice; V.A.B.S pubblica solo il proprio sorgente, e
  ogni utente scarica piper-tts da PyPI.
- **Modifiche**: V.A.B.S non modifica piper-tts (installato da PyPI, hash verificati). Chi lo modificasse dovrebbe
  indicare le modifiche con la data (§5.a), mantenere la GPL (§5.c) e fornire il sorgente della versione modificata.

### Voci Piper

Il progetto Piper non concede licenze proprie sulle voci: i diritti vengono dai dati di addestramento e da chi ha
addestrato la voce; la riga `License` del `MODEL_CARD` vale solo per il dataset della voce, non per quello della voce
da cui è derivata; se un modello addestrato sia opera derivata dei suoi dati è una questione aperta su cui Piper non
prende posizione. Le voci arrivano dal repository rhasspy/piper-voices (metadati del repository: MIT) e le scarica
piper-tts al primo uso: V.A.B.S non le include.

- **`it_IT-paola-medium`** (voce predefinita), parzialmente verificata:
  - dataset `paola` di Nabu Casa (repository OHF-Voice/voice-datasets): il README lo dichiara **CC0**; il repository
    non ha un file di licenza separato;
  - riaddestrata il 2026-11-13 partendo dalla voce base `en_US-hifi_tts_92-medium`, addestrata da zero sulla lettrice
    92 (Cori Samuel) di **Hi-Fi TTS** (NVIDIA, OpenSLR 109, **CC BY 4.0**, da audiolibri LibriVox di pubblico dominio);
  - la copia sul PC di riferimento, scaricata il 2026-12-06, ha lo stesso SHA-256 del file attuale su Hugging Face
    (`f9b8658a…`): è la versione riaddestrata. Le copie scaricate **prima del 2026-11-13** sono la versione precedente
    (altre registrazioni e altra catena) e secondo Piper non rientrano nell'elenco per uso commerciale: vanno
    riscaricate;
  - **dataset Hi-Fi TTS** (obbligo certo): la CC BY 4.0 §3(a) impone l'attribuzione a chi **condivide** il materiale
    licenziato, anche modificato: autore, avviso di copyright, rinvio alla licenza e all'esclusione di garanzia, link
    ove possibile, indicazione delle modifiche; si può fare «in any reasonable manner» (§3(a)(2));
  - **modello base e voce derivata** (non determinato): sono «Adapted Material» solo se derivano dal materiale protetto
    in un modo che richiede permesso; Piper estende l'obbligo a ogni voce derivata da hifi_tts_92, ma è la posizione
    del progetto. Inoltre l'audio di partenza è LibriVox di pubblico dominio: la CC BY copre ciò che NVIDIA ha aggiunto
    (selezione, segmentazione, trascrizioni). La guida di Creative Commons sull'addestramento dell'IA suggerisce, per
    un approccio prudente, un link al dataset usato e avverte che questo porta probabilmente a fare più del dovuto;
  - **audio generato** (non determinato): nessuna fonte trovata impone l'attribuzione per la voce sintetizzata, che è
    un'altra voce in un'altra lingua;
  - attribuzione riportata per prudenza: «Voce it_IT-paola-medium: dataset paola di Nabu Casa (CC0); voce base
    addestrata su Hi-Fi Multi-Speaker English TTS Dataset (Bakhturina, Lavrukhin, Ginsburg, Zhang, 2021; NVIDIA),
    lettrice Cori Samuel, CC BY 4.0 (https://www.openslr.org/109/)».
- **`it_IT-riccardo-x_low`**, parzialmente verificata:
  - addestrata da zero, senza voce base, sul dataset **M-AILABS** italiano; il `MODEL_CARD` dice solo «License: See
    URL»;
  - il sito del dataset (caito.de) e il server dei file (data.solak.de) non rispondevano il 2026-12-11; la copia di
    Internet Archive della pagina (2024-04-21) riporta una licenza di tipo BSD: «Copyright (c) 2017-2019 by the
    original creators @ M-AILABS», ridistribuzione e uso «in any form, including any commercial use», a condizione di
    conservare l'avviso di copyright quando si ridistribuiscono i dati e di non usare i nomi per promuovere prodotti;
    la pagina dichiara anche rimossa ogni restrizione presente nei dati scaricati; testi e audio italiani vengono da
    Project Gutenberg e LibriVox (pubblico dominio);
  - i file `info.txt` originali sono dentro `it_IT.tgz` (circa 10 GB): Internet Archive ne conserva una copia del
    2023-03-09, ma il 2026-12-11 rispondeva con errore 502. Non sono stati letti;
  - non esiste una licenza specifica per il modello vocale: valgono le stesse incertezze generali sopra;
  - l'elenco «Commercial use» di Piper non include questa voce, senza indicarne il motivo: è una discrepanza;
  - la copia locale coincide con il file su Hugging Face (`1368de15…`, pubblicato il 2023-06-26).
- **`en_US-ljspeech-medium`** (voce predefinita in inglese), verificata il 2026-12-13:
  - addestrata da zero, senza voce base, sul dataset **LJ Speech** (registrazioni LibriVox di pubblico dominio); il
    `MODEL_CARD` dichiara il dataset «public domain» e l'autore della voce (Bryce Beattie, brycebeattie.com) pubblica
    il modello stesso come «License: public domain», senza aggiungere restrizioni;
  - nessun obbligo di attribuzione; impronta del file `6f52a751…`, scaricato da una revisione fissa del repository.
- **`en_US-norman-medium`** (voce maschile in inglese), verificata il 2026-12-13:
  - addestrata da zero, senza voce base, su circa 15,5 ore di registrazioni LibriVox (pubblico dominio) raccolte dallo
    stesso autore, che pubblica il modello come «License: public domain»;
  - nessun obbligo di attribuzione; impronta del file `b9739443…`, scaricato da una revisione fissa del repository.
- Le altre voci inglesi del repository sono state escluse per le licenze dei dati (CC BY-NC-SA non commerciale,
  «all rights reserved» oppure obblighi di attribuzione e condivisione allo stesso modo).
- **Voci delle lingue solo-web** (spagnolo, francese, tedesco, portoghese), licenza del dataset dichiarata nel MODEL_CARD
  alla revisione fissata, letta il 2026-12-21; nessuna è distribuita con il progetto (si scaricano al primo uso, con impronta):
  - `es_ES-davefx-medium`: dataset CC0 (OHF-Voice/voice-datasets), base rdh CC0;
  - `fr_FR-siwis-medium`: dataset SIWIS **CC BY 4.0** (datashare.is.ed.ac.uk/handle/10283/2353), base Hi-Fi TTS CC BY 4.0: citare entrambi se si ridistribuisce;
  - `de_DE-thorsten-medium`: Thorsten-Voice, CC0, base rdh CC0;
  - `pt_PT-tugão-medium`: dataset CC0 (OHF-Voice/voice-datasets), base Hi-Fi TTS CC BY 4.0;
  - verifica limitata ai MODEL_CARD: i termini sui modelli derivati e sull'audio prodotto non sono stati accertati.
- **Voci delle lingue aggiunte su richiesta** (28), lette il 2026-12-28; nessuna è distribuita con il progetto, si scarica
  solo quella della lingua che aggiungi, con impronta. Sono solo voci dell'elenco `COMMERCIAL_USE.md` di Piper 1.9.0, cioè
  con registrazioni libere anche per la voce di partenza (tra parentesi la licenza del dataset):
  - dalla voce base rdh (CC0): `ar_JO-clartts-medium` (CC BY 4.0), `bg_BG-dimitar-medium`, `fi_FI-harri-medium`, `ne_NP-chitwan-medium`,
    `nl_NL-pim-medium`, `no_NO-talesyntese-medium`, `ro_RO-mihai-medium`, `ru_RU-denis-medium` (CC0);
  - dalla voce base Hi-Fi TTS (CC BY 4.0, da citare se si ridistribuisce): `cs_CZ-jirka-medium`, `hu_HU-anna-medium`, `pl_PL-gosia-medium`, `sk_SK-lili-medium` (CC0);
    `zh_CN-chaowen-medium` (CC0, letta il 2026-12-31, con l'app in cinese);
    `et_EE-news-medium`, `eu_ES-maider-medium`, `vi_VN-vais1000-medium` (CC BY); `uk_UA-lada-medium` (Apache 2.0);
    `ca_ES-upc_ona-medium` (CC BY-SA 3.0 ES); `af_ZA-google-medium`, `bn_BD-google-medium`, `gu_IN-google-medium`,
    `kn_IN-google-medium`, `mr_IN-google-medium`, `si_LK-google-medium`, `ta_IN-google-medium` (CC BY-SA 4.0, bengalese anche licenza CMU);
  - addestrate da zero: `el_GR-rapunzelina-medium`, `sv_SE-nst-medium` (CC0), `kk_KZ-iseke-x_low` (CC BY 4.0);
  - escluse, benché la scheda riporti una licenza libera: danese, gallese, lituano e albanese, che discendono da voci
    addestrate su dati solo per ricerca (`en_US-lessac-medium`); lettone, sloveno, telugu, armeno, urdu e uzbeco, di cui
    non è documentata la voce di partenza; persiano, dove non è chiaro se chi parla era d'accordo. Escluse per i dati non
    commerciali: giapponese, coreano, turco, serbo e hindi. In queste lingue legge la voce del telefono o del browser;
  - stessa verifica limitata: schede e documenti di Piper, non i termini sui modelli derivati.

### Icona del progetto

- **Icona attuale** (dal 2026-12-11): `assets/vabs.svg` è stata disegnata nel repository come codice SVG, con sole
  forme geometriche (quadrato arrotondato, anello, «V»); niente testo, font, immagini, collegamenti o risorse esterne.
  Provenienza e licenza (quella del progetto, GPL-3.0-or-later) sono scritte in un commento nel file;
  `tests/test_fix118.py` controlla che resti così. Le icone PNG dell'app web sono disegnate dal codice
  del progetto (`vabs/webui.py`).
- **Icona precedente** (2026-11-30 → 2026-12-11), descritta qui sotto: sostituita, resta solo nella cronologia git, che
  non viene riscritta, e nelle copie fatte prima (commit pubblicati). File creato sul disco il
  2026-11-30 alle 16:59; entra nel primo commit (2216124, 2026-12-03) come `assets/jarvis.svg` ed è rinominato senza
  modifiche in `assets/vabs.svg` (ff5d39d, 2026-12-04). Era un SVG di 683 byte con quadrato sfumato, due cerchi e una
  «J», senza autore né licenza.
- **Sessioni Claude Code** (lette in sola lettura): nessuna sessione su questo PC precede il 2026-12-03 17:27, quindi
  il file non è stato creato in Claude Code qui; la sessione del 2026-12-04 contiene solo il rinomino.
- **Origine**: nel primo messaggio della prima sessione l'utente scrive che il lavoro precedente veniva «da una
  sessione precedente con un altro assistente», consegnato in zip. `APPLICA.md` del primo commit spiega di copiare la
  cartella `jarvis-step11` sopra il progetto e il README dello stesso commit elenca `assets/jarvis.svg` tra i file
  dello Step 11 («Stato (2026-11-30): Step 11 completato»). Lo zip dello Step 11 non è più sul PC (in `~/Scaricati` gli
  zip partono dal 2026-11-30 alle 22:15) e la conversazione con quell'assistente non è disponibile.
- **Classificazione**: file creato autonomamente dall'utente: nessuna prova; generato con uno strumento di IA:
  **fortemente indiziato** (fa parte di un pacchetto prodotto da un assistente), non dimostrato e assistente non
  identificato; derivato da una risorsa preesistente: nessuna prova trovata (ricerca limitata al PC, nessuna ricerca
  per somiglianza su internet); modificato o rinominato: **sì, solo rinominato** (contenuto identico).
- **Titolarità e licenza: non determinate.** Dipendono dai termini del servizio dell'assistente usato (non
  identificato) e dalla tutela, incerta e diversa da Paese a Paese, dei contenuti generati con IA. La GPL-3.0 del
  progetto non viene attribuita d'ufficio. Per chiudere servono l'identità dell'assistente e la conversazione
  originale; per l'icona attuale la questione non si pone più.

## Matrice riassuntiva

| Componente | Licenza | Fonte ufficiale | Distribuito da V.A.B.S | Obblighi principali | Stato | Rischio o questione aperta |
|---|---|---|---|---|---|---|
| qwen2.5:3b, qwen2.5-coder:3b | Qwen Research License | Hugging Face Qwen (LICENSE), blog Qwen | no: Ollama, su conferma; non più predefinito | solo ricerca o valutazione; accordo e Notice se ridistribuito | verificata | uso personale, sviluppo, lavoro e app web: non determinati |
| qwen2.5:1.5b (predefinito), altri Qwen2.5, Qwen2.5-Coder 7B+, Qwen3 | Apache-2.0 | Hugging Face Qwen | no | licenza e NOTICE se ridistribuiti | verificata | nessuno noto |
| llama3.2:3b, llama3.1:8b | Llama Community License + AUP | meta-llama/llama-models, llama.com | no | accordo, «Built with Llama», Notice, AUP anche per gli altri utenti | verificata | servizio ad altri tramite l'app web |
| gemma2, gemma3 | Gemma Terms of Use + Prohibited Use Policy | gemma.ai | no | restrizioni d'uso vincolanti, Notice, anche per servizi ospitati | verificata | l'app web condivisa è un «Hosted Service» |
| phi3.5:3.8b | MIT | Hugging Face Microsoft | no | avviso di copyright | verificata | nessuno noto |
| Ollama (runtime e registro) | MIT; Termini del servizio (agosto 2026) | GitHub ollama/ollama, ollama.com/terms | no | uso lecito, 18 anni | verificata | accesso automatizzato: non chiarito |
| piper-tts 1.9.0 + espeak-ng | GPL-3.0-or-later (g2pW Apache-2.0, dati MIT e CC BY 4.0) | PyPI, OHF-Voice/piper1-gpl, espeak-ng | no (tolta con la chiavetta, 2026-12-14) | §6(a) o §6(b) solo per chi ridistribuisce il wheel | verificata | corrispondenza wheel/sorgenti non dimostrata in modo definitivo; ricostruzione non provata |
| voce paola | dataset CC0 + voce base Hi-Fi TTS CC BY 4.0 | MODEL_CARD, voice-datasets, OpenSLR 109, CC | no: scaricata al primo uso | attribuzione Hi-Fi TTS se si condivide il dataset; prudenziale per la voce | parzialmente verificata | modello, voce e audio derivati: non determinati |
| voce riccardo | M-AILABS, tipo BSD | copia d'archivio del 2024-04-21 | no: scaricata al primo uso | avviso di copyright se si ridistribuiscono i dati | parzialmente verificata | `info.txt` non recuperabili; assente dall'elenco commerciale di Piper |
| voce ljspeech (inglese) | pubblico dominio (dati e modello) | MODEL_CARD, pagina dell'autore | no: scaricata al primo uso | nessuno | verificata | nessuno noto |
| voce norman (inglese) | pubblico dominio (dati e modello) | MODEL_CARD, pagina dell'autore | no: scaricata al primo uso | nessuno | verificata | nessuno noto |
| icona assets/vabs.svg | GPL-3.0-or-later (del progetto) | file e cronologia git | sì (repository) | come il resto del progetto | verificata (disegnata nel repository) | la versione precedente resta nella cronologia git e nelle copie già fatte |

## Distribuzione personale e a terzi

- **Uso personale**: piper-tts non impone obblighi; il modello predefinito `qwen2.5:1.5b` è Apache-2.0; per
  `qwen2.5:3b` (non più predefinito, scelto solo dall'utente) l'uso personale quotidiano resta non determinato.
- **Repository pubblico**: non contiene modelli, voci né pacchetti di terzi (salvo le skill MIT); l'icona è del
  progetto; la precedente resta nei commit già pubblicati.
- **Chiavetta data ad altri**: non esiste più (tolta dal codice il 2026-12-14, dopo essere stata sospesa dal
  2026-12-12). Chi copia un'installazione con pacchetti, modelli o voci ad altre persone deve rispettare le loro
  condizioni di ridistribuzione (sorgente GPL di piper-tts ed espeak-ng, Notice, copia della licenza, attribuzioni).
- **App web condivisa con altre persone**: per Gemma è un «Hosted Service»; per Llama e Qwen non è determinato; le
  politiche d'uso valgono anche per quello che fanno gli ospiti.
- **Revisione legale professionale** consigliata prima di una distribuzione commerciale o a terzi per: Qwen Research
  License, piper-tts ed espeak-ng ridistribuiti da altri, Gemma e Llama in un servizio per altri, voce paola (CC BY).

## Fonti

Tutte consultate il 2026-12-11.

| Fonte | Editore | Data o versione | Cosa conferma |
|---|---|---|---|
| https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE | Alibaba Cloud (Qwen) | 19/09/2024 | testo completo della Qwen Research License |
| https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct/blob/main/LICENSE | Alibaba Cloud (Qwen) | 19/09/2024 | stessa licenza per Coder 3B |
| https://huggingface.co/Qwen | Alibaba Cloud (Qwen) | schede 2024-2025 | Apache-2.0 per gli altri Qwen2.5, Qwen2.5-Coder e Qwen3 proposti |
| https://qwenlm.github.io/blog/qwen2.5/ | Qwen | settembre 2024 | «tutti Apache 2.0 tranne 3B e 72B» |
| https://qwenlm.github.io/blog/qwen2.5-llm/ | Qwen | settembre 2024 | 3B con Qwen Research License |
| https://qwenlm.github.io/blog/qwen2.5-coder-family/ | Qwen | pagina attuale | Coder 3B con Qwen Research License, gli altri Apache 2.0 |
| https://github.com/QwenLM/Qwen3 | Qwen | README attuale | frase generica «tutti Apache 2.0» (discrepanza) |
| https://ollama.com/library/qwen2.5 | Ollama | pagina della libreria | licenza nel pacchetto di ogni tag; digest `357c53fb659c` per 3b |
| https://ollama.com/terms | Ollama Inc. | aggiornati ad agosto 2026 | Termini del servizio del registro |
| https://github.com/meta-llama/llama-models/blob/main/models/llama3_2/LICENSE | Meta | 25/09/2024 | Llama 3.2 Community License |
| https://github.com/meta-llama/llama-models/blob/main/models/llama3_1/LICENSE | Meta | 23/07/2024 | Llama 3.1 Community License, testo completo |
| https://www.llama.com/llama3_2/use-policy | Meta | pagina attuale | Acceptable Use Policy 3.2; esclusione UE solo per i multimodali |
| https://www.llama.com/llama3_1/use-policy | Meta | pagina attuale | Acceptable Use Policy 3.1 |
| https://ai.google.dev/gemma/terms | Google | modificati il 01/04/2026 | Gemma Terms of Use (reindirizza a gemma.ai) |
| https://ai.google.dev/gemma/prohibited_use_policy | Google | 21/02/2024 | Gemma Prohibited Use Policy |
| https://huggingface.co/microsoft/Phi-3.5-mini-instruct | Microsoft | scheda del 2025-12-10 | licenza MIT |
| https://github.com/ollama/ollama | Ollama | pagina attuale | runtime con licenza MIT |
| https://pypi.org/project/piper-tts/1.9.0/ | The Home Assistant Authors | 1.9.0, file del 2026-12-03 | GPL-3.0-or-later; sdist esaminato |
| https://github.com/OHF-Voice/piper1-gpl/blob/v1.9.0/CMakeLists.txt | OHF-Voice (Home Assistant) | v1.9.0 | espeak-ng scaricato al commit fissato e modificato in build |
| https://pypi.org/integrity/piper-tts/1.9.0/piper_tts-1.9.0-cp39-abi3-win_amd64.whl/provenance | PyPI | letta il 2026-12-11 (anche per gli altri 4 wheel) | Trusted Publishing di OHF-Voice/piper1-gpl, `publish.yml`, commit `6383ff2c30fc` = tag v1.9.0 |
| https://github.com/espeak-ng/espeak-ng/tree/724808c5a83f9ef95fdd0db886ba7ba537ff224a | eSpeak NG | commit del 2026-04-03 | GPL-3.0-or-later e file di licenza aggiuntivi |
| https://www.gnu.org/licenses/gpl-3.0.html | Free Software Foundation | GPL versione 3 | §2, §5, §6 (stesso testo del file LICENSE) |
| https://github.com/OHF-Voice/piper1-gpl/blob/v1.9.0/docs/LICENSING.md | OHF-Voice (Home Assistant) | v1.9.0 | nessuna licenza propria sulle voci; catene di addestramento |
| https://github.com/OHF-Voice/piper1-gpl/blob/v1.9.0/docs/COMMERCIAL_USE.md | OHF-Voice (Home Assistant) | v1.9.0, riletto il 2026-12-28 | paola riaddestrata (CC0); base hifi_tts_92 CC BY 4.0; voci delle lingue aggiunte |
| https://huggingface.co/rhasspy/piper-voices | Rhasspy / OHF-Voice | MODEL_CARD paola 2026-11-13, riccardo 2023-06-26 | dataset, addestramento e impronte dei file |
| https://github.com/OHF-Voice/voice-datasets | Nabu Casa | README attuale | dataset paola CC0 |
| https://www.openslr.org/109/ | OpenSLR (dataset NVIDIA) | pagina attuale | Hi-Fi TTS CC BY 4.0 |
| https://creativecommons.org/licenses/by/4.0/legalcode | Creative Commons | CC BY 4.0 | §1 Adapted Material, §3(a) attribuzione |
| https://creativecommons.org/using-cc-licensed-works-for-ai-training-2/ | Creative Commons | pagina attuale | guida prudenziale su attribuzione e addestramento IA |
| https://web.archive.org/web/20240421010552/https://www.caito.de/2019/01/03/the-m-ailabs-speech-dataset/ | M-AILABS (copia di Internet Archive) | 21/04/2024 | licenza del dataset M-AILABS |
| https://web.archive.org/web/20230309145245/https://data.solak.de/data/Training/stt_tts/it_IT.tgz | M-AILABS (copia di Internet Archive) | 09/03/2023 | archivio con gli `info.txt`: errore 502, non letto |

Se una fonte secondaria contraddice queste fonti ufficiali, prevalgono queste. Discrepanze trovate: l'assenza di
riccardo dall'elenco commerciale di Piper rispetto alla licenza M-AILABS che permette l'uso commerciale; la frase
generica «tutti Apache 2.0» del README QwenLM/Qwen3 rispetto ai file LICENSE dei modelli 3B.

## Condizioni dei provider AI

Verifica del 2026-12-14 sulle pagine ufficiali (citazioni brevi; le condizioni cambiano: rileggile prima dell'uso).
Sono **contratti di servizio**, distinti dalla licenza di V.A.B.S (GPL) e da quelle dei modelli. Non è un parere legale.

| Provider | Pagina letta | Cosa dice (in sintesi) | Stato |
|---|---|---|---|
| Google Gemini API | https://ai.google.dev/gemini-api/terms (→ aistudio.google.com/docs/terms, in vigore dal 2026-03-23) | 18 anni; con i servizi non a pagamento Google usa input e risposte per migliorare i suoi prodotti e revisori umani possono leggerli; «Do not submit sensitive, confidential, or personal information to the Unpaid Services»; pensato «for professional or business purposes, not for consumer use»; in SEE, Svizzera e Regno Unito valgono per tutti i servizi le regole sui dati dei servizi a pagamento e «You may use only Paid Services when making API Clients available to users» lì | verificato |
| Groq | https://console.groq.com/docs/legal/services-agreement (2026-06-22), https://console.groq.com/docs/your-data | 18 anni; servizi per sviluppatori e aziende (non per uso consumer): V.A.B.S li usa solo dopo la tua conferma esplicita (`--groq-terms`); di norma nessuna conservazione dei dati di inferenza, log fino a 30 giorni solo per affidabilità/abusi; niente addestramento sugli input; vietato l'uso «in a manner intended to avoid incurring Fees»; la persona è responsabile delle sue chiavi | verificato (Acceptable Use Policy non letta) |
| OpenRouter | https://openrouter.ai/terms (2026-08-31), https://openrouter.ai/privacy (2026-12-02), docs limits e privacy-and-logging | 18 anni; alcuni modelli/provider possono conservare o addestrarsi sugli input secondo i loro termini; OpenRouter non conserva gli input salvo opt-in; modelli `:free` limitati (20 richieste/minuto, 50/giorno sotto 10 crediti acquistati); vietati account multipli per aggirare i limiti | verificato (termini dei singoli provider non letti) |
| NVIDIA API (build.nvidia.com) | NVIDIA API Trial Terms of Service, v. 19 settembre 2025 (https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf, letti il 2026-12-14) | maggiore età; accesso «for limited trial purposes only and without use of the API Service or Generated Content in production»; vietato «make available to others any portion of the API Service or Generated Content»; contenuti non conservati a fine sessione, ma uso registrato per sicurezza e abusi e condiviso a quello scopo con fornitori terzi | verificato; **se l'uso personale come agente sia una «prova» non è determinato** |
| DuckDuckGo (ricerca web, `html.duckduckgo.com`) | https://duckduckgo.com/terms (2025-01-07), https://duckduckgo.com/acceptable-use (senza data, letta il 2026-12-14) | nessuna delle due pagine parla di query automatiche o scraping; la policy vieta l'accesso «without authorization» e ciò che possa «interfere with or disrupt the integrity or performance of the services», e si riserva la sospensione per chi viola «the spirit of these conditions» | letto; **nessuna regola esplicita, interpretazione aperta** |
| Anthropic / Claude Code | https://code.claude.com/docs/en/legal-and-compliance, https://www.anthropic.com/legal/consumer-terms (in vigore dal 2025-10-08) | l'accesso OAuth è pensato per «ordinary use of Claude Code and other native Anthropic applications»; chi sviluppa prodotti deve usare chiavi API; vietato «route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users» e «collect, store, or intermediate Claude.ai credentials or session tokens»; i Consumer Terms vietano l'accesso «through automated or non-human means» salvo chiave API o permesso esplicito | verificato; **compatibilità di V.A.B.S non determinata** |
| OpenAI, «ChatGPT plan usage» (facoltativo) | https://developers.openai.com/siwc/token-sharing-open-source (letto il 2026-12-28) | anteprima; i programmi open source che girano sul PC dell'utente possono usare il suo piano ChatGPT con l'accesso e il permesso descritti lì; le app a pagamento o ospitate altrove devono chiedere a OpenAI | realizzato, non provato con un abbonamento vero |
| Ollama | vedi «Modelli locali (Ollama)» | — | verificato il 2026-12-11 |

Come V.A.B.S usa ogni provider (comportamento tecnico, `vabs/providers.py` e `vabs/llm_router.py`):

| Provider | Autenticazione | Finestra d'ingresso usata da V.A.B.S | Limiti ed errori | Costo |
|---|---|---|---|---|
| Gemini | `GEMINI_API_KEY` (AI Studio), solo dopo `--gemini-terms` | 200.000 token | 429: attesa comunicata dal provider (`Retry-After` o il messaggio), altrimenti 60 s; quota giornaliera: 1 ora | 0 sul livello gratuito |
| Groq | `GROQ_API_KEY` | 5.000 token (uscita 1.000) | come sopra | 0 sul livello gratuito |
| OpenRouter | `OPENROUTER_API_KEY` | 50.000 token | come sopra; solo modelli `:free` | 0 per i modelli `:free` |
| NVIDIA | `NVIDIA_API_KEY`, solo dopo `--nvidia-terms` | 60.000 token | come sopra | 0 nella prova (solo valutazione, niente produzione) |
| ChatGPT | accesso dell'utente sul sito di OpenAI (`--chatgpt login`), nessuna chiave API | 100.000 token | limite del piano: pausa di 30 minuti, poi gli altri modelli | il piano ChatGPT dell'utente (e i crediti, se li ha attivati) |
| Ollama | nessuna (gira sul PC) | dipende dal modello e dalla memoria | nessuna quota | 0 (la tua corrente) |

Regole comuni: una chiave per provider, mandata solo all'indirizzo di quel provider; l'SDK non ripete da solo
(`max_retries=0`); in un giro ogni modello si prova al massimo una volta, un nuovo giro parte solo dopo un'attesa e
l'attesa ha un tetto (20 s per pausa, 90 s per richiesta), poi V.A.B.S si ferma con un errore invece di riprovare all'infinito; `/quota` mostra richieste e token
per provider (entrata/uscita, e se i numeri vengono dall'API o sono stime); tetti giornalieri facoltativi
`VABS_BUDGET_FREE_TOKENS_DAY` e `VABS_BUDGET_TOKENS_DAY_<PROVIDER>`. V.A.B.S non usa mai più account o chiavi per
aggirare i limiti di un provider. Un provider di cui non si può confermare la gratuità è messo da parte finché non decidi in Impostazioni → Collegamenti. Le chiavi di altre
IA che colleghi tu (per esempio OpenAI, Mistral, Cerebras, xAI, DeepSeek) si usano col tuo account e le loro condizioni; ciò che costa resta spento finché non lo permetti.

Cosa fa V.A.B.S rispetto a queste regole (comportamento tecnico verificato nel codice e nei test, `tests/test_fix127.py`):
- **Claude**: sempre il programma `claude` ufficiale e non modificato; V.A.B.S non legge, non conserva e non copia
  credenziali di Claude e non passa mai a `claude` un token OAuth. Con `ANTHROPIC_API_KEY` (condizioni commerciali,
  uso a pagamento) Claude è disponibile; il login dell'abbonamento fatto dentro `claude` è **spento nella versione
  pubblica** (`vabs/claude_access.py`, costante decisa dal proprietario, nessuna variabile la cambia). I vecchi token nei vault non vengono caricati né copiati e si
  eliminano con `--vault-forget-token`. Senza Claude la chat lo dice e rispondono i modelli gratuiti.
- **Gemini**: nessuna richiesta finché l'utente non conferma le condizioni (`--gemini-terms`, salvata sul PC,
  revocabile); mai per gli ospiti dell'app web. La conferma è una dichiarazione dell'utente: V.A.B.S non può verificare
  dalla chiave né la fatturazione né la finalità.
- Ogni persona usa le **proprie** chiavi; gli ospiti dell'app web non usano Claude.

Questioni aperte:
- **Claude con abbonamento**: per riattivarlo il proprietario del progetto deve chiarire con Anthropic le condizioni per
  eseguire Claude Code dentro un prodotto di terzi (Commercial Terms) e se l'uso tramite V.A.B.S è «ordinary use».
- **Gemini**: se l'uso personale di uno sviluppatore rientri in «professional or business purposes» resta da valutare;
  la conferma dell'utente non lo risolve.
- **NVIDIA**: non è chiaro se l'uso personale quotidiano di un agente sia una «prova»; NVIDIA resta spento finché non
  lanci `--nvidia-terms`, e non serve mai gli ospiti dell'app web.
- **DuckDuckGo**: nessuna regola esplicita sulle query automatiche; V.A.B.S fa una ricerca per ogni richiesta
  dell'utente. Per non avere dubbi imposta `SEARXNG_URL` sulla tua istanza SearXNG.

## Questioni aperte

- **`qwen2.5:3b` e `qwen2.5-coder:3b`**: non più predefiniti (dal 2026-12-11 il predefinito è `qwen2.5:1.5b`,
  Apache-2.0); per chi li sceglie restano le domande della tabella dei casi, da porre ad Alibaba Cloud.
- **Voce `paola`**: obbligo di attribuzione per modello, voce e audio generato (interpretazione non risolta).
- **Voce `riccardo`**: `info.txt` originali non recuperabili (server spento, archivio con errore 502); assente
  dall'elenco commerciale di Piper.
- **Icona precedente** (ora sostituita): assistente che l'ha prodotta e conversazione originale non disponibili;
  titolarità e licenza non determinate; resta nella cronologia git e nelle copie già distribuite.
- **Altro**: versione dei Termini Gemma applicabile ai modelli scaricati prima del 01/04/2026; accesso automatizzato
  nei Termini Ollama; Claude Code non va ridistribuito (le vecchie chiavette personali con `claude/` non vanno date via); il font da Google Fonts fa contattare Google ai lettori delle guide.

## Rigenerare l'elenco

Dopo un cambio delle dipendenze: per ogni riga `nome==versione` dei due lock leggi i metadati su PyPI
(`https://pypi.org/pypi/NOME/VERSIONE/json`: `license_expression`, `license`, `classifiers`) oppure installa i lock in
un ambiente pulito e leggi i metadati dei pacchetti; poi valuta i marcatori per le piattaforme e le versioni di Python
supportate.
