# Licenze di terze parti

**Lingua / Language:** Italiano · [English](../en/THIRD-PARTY-LICENSES.md)

V.A.B.S è distribuito con licenza **GPL-3.0-or-later**. Le dipendenze Python non sono incluse nel repository: `pip` le
scarica da PyPI. La chiavetta portatile invece **ridistribuisce** i pacchetti (wheel) e il programma Claude Code: ogni
wheel contiene la propria licenza; i sorgenti sono su PyPI e nei repository dei progetti.

Licenze dichiarate dai pacchetti installati da `requirements.lock` + `requirements-voice.lock` (verificate il
2026-12-10 dai metadati dei pacchetti). Tutte sono compatibili con la GPL-3.0.

| Licenza | Pacchetti |
|---|---|
| GPL-3.0-or-later | piper-tts (per questo anche V.A.B.S non può essere distribuito con licenze più permissive) |
| MIT / MIT-0 | annotated-types, anyio, cffi, charset-normalizer, ctranslate2, faster-whisper, filelock, h11, jiter, linkify-it-py, markdown-it-py, mdit-py-plugins, mdurl, onnxruntime, pathvalidate, platformdirs, pydantic, pydantic-core, pyyaml, rich, srt, textual, truststore, typing-inspection, urllib3 |
| BSD-2/3-Clause | av, click, fsspec, httpcore, httpcore2, httpx, httpx2, idna, protobuf, psutil, pycparser, pygments, python-dotenv, websockets |
| Apache-2.0 | distro, flatbuffers, hf-xet, huggingface-hub, openai, requests, tokenizers, vosk |
| Apache-2.0 o BSD | cryptography, packaging |
| MPL-2.0 | certifi, pathspec, tqdm (MPL-2.0 e MIT) |
| PSF-2.0 | typing-extensions |
| BSD-3-Clause, 0BSD, MIT, Zlib, CC0-1.0 | numpy |
| MIT o Apache-2.0 | sniffio |

Solo su alcune piattaforme o versioni di Python: colorama (BSD, Windows), coloredlogs e humanfriendly (MIT),
exceptiongroup (MIT), mpmath e sympy (BSD), pyreadline3 (BSD), tomli (MIT), httpx2-jsfetch (BSD-3-Clause, solo browser).

Altro materiale:
- `vabs/claude_plugin/`: skill del progetto superpowers, MIT, © 2025 Jesse Vincent (`vabs/claude_plugin/LICENSE-superpowers`).
- **Claude Code** (`claude`) è software di Anthropic con i suoi termini: V.A.B.S non lo include nel repository; la
  chiavetta ne copia la versione ufficiale non modificata per uso personale di chi la prepara.
- **Modelli scaricati al primo uso** (voci Piper, modello Vosk, modelli faster-whisper, modelli Ollama) hanno licenze
  proprie indicate nelle loro pagine: non sono inclusi nel repository né nella chiavetta.

Per rigenerare l'elenco dopo un cambio delle dipendenze: installa i lock in un ambiente pulito e leggi i metadati
(`License-Expression` o i classificatori `License ::`) di ogni pacchetto.
