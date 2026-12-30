# Third-party licenses

**Language:** English · [Italiano](../it/LICENZE-TERZE-PARTI.md)

This is a translation of [LICENZE-TERZE-PARTI.md](../it/LICENZE-TERZE-PARTI.md): if the two versions differ, the
Italian version prevails. The license texts themselves are those shipped with each package.

V.A.B.S is distributed under the **GPL-3.0-or-later** license (text in [LICENSE](../../LICENSE)). The repository does
not contain the Python dependencies: `pip` downloads them from PyPI with verified hashes (`requirements.lock`,
`requirements-voice.lock`). Since 2026-12-14 the portable USB stick no longer exists: V.A.B.S does not
redistribute any package, model or program, it only publishes its own source code. (Before that date a personal
stick carried the wheels of `requirements.lock`; the stick for other people, `--per-terzi`, was suspended and was
removed with the rest.)

This page is a technical review, not legal advice.

## How it was verified (2026-12-11)

- For every version pinned in the two locks, the metadata published on PyPI was read: `License-Expression`, the
  `License` field and the `License ::` classifiers. Where the metadata only give a family (for example "BSD"), the
  table reports that, without guessing the variant.
- The markers of the locks were evaluated for Linux x86_64/aarch64, Windows x64, macOS arm64/x86_64 with Python
  3.10–3.13 (base program) and 3.11–3.13 (voice), to know what is really installed and where.
- Models, voices, piper-tts and icon: in-depth review with official sources and degree of certainty in "Models,
  voices and icon: review of 2026-12-11"; the font is in "Other material".

All the package licenses are compatible with GPL-3.0.

## Base program (`requirements.lock`): installed with `setup.sh` (Linux) or `install.ps1` (Windows)

| License (metadata) | Packages and versions |
|---|---|
| GPL-3.0-or-later | piper-tts 1.9.0 (for this reason V.A.B.S, too, cannot be distributed under more permissive licenses) |
| MIT | annotated-types 0.8.0, anyio 4.16.0, coloredlogs 15.0.1, exceptiongroup 1.3.2, h11 0.16.0, humanfriendly 10.1, jiter 0.18.0 / 0.19.0, linkify-it-py 2.2.0, markdown-it-py 4.3.0, mdit-py-plugins 0.7.0, mdurl 0.1.2, onnxruntime 1.23.2 / 1.32.0, pathvalidate 3.3.1, platformdirs 4.12.4 / 4.14.9, pydantic 2.14.4, pydantic-core 2.50.5, pypinyin 0.56.0, rich 15.0.0, textual 8.2.8, typing-inspection 0.4.5 |
| MIT-0 | cffi 2.1.1 |
| BSD-3-Clause | httpcore 1.0.9, httpx 0.29.0, idna 3.20, protobuf 7.36.2, psutil 7.2.2, pycparser 3.11 / 3.12, pypdf 7.4.2, python-dotenv 1.2.4 |
| BSD-2-Clause | pygments 2.21.0 |
| BSD-3-Clause | pywebview 6.2.1 (native window of the desktop app, optional: `requirements-app.lock`) |
| LGPL-2.1-or-later | PyGObject 3.58.2 (Linux only, optional, installed from PyPI; pycairo 1.29.2: LGPL-2.1-only OR MPL-1.1) |
| MIT (app window, optional) | bottle 0.13.5, proxy-tools 0.1.0; on Windows pythonnet 3.1.0 / 3.2.1 and clr-loader 0.3.1; on macOS pyobjc-core and pyobjc-framework-* 12.2.2 / 13.1 |
| BSD (variant not stated) | colorama 0.4.6, mpmath 1.3.0, pyreadline3 3.5.6, sympy 1.14.0 |
| Apache-2.0 | distro 1.9.0, flatbuffers 25.12.19, openai 2.54.0 |
| Apache-2.0 OR BSD-3-Clause | cryptography 48.0.1 / 51.0.0 |
| Apache-2.0 OR BSD-2-Clause | packaging 26.4 |
| MIT OR Apache-2.0 | sniffio 1.3.1 |
| MPL-2.0 | certifi 2026.11.20, pathspec 1.1.1 |
| MPL-2.0 AND MIT | tqdm 4.70.1 |
| PSF-2.0 | typing-extensions 4.16.0 |
| BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | numpy 2.4.6 / 2.5.5 |
| BSD (classifier; license text of the NumPy Developers) | numpy 2.2.6 |

## Voice on the PC only (`requirements-voice.lock`, Python 3.11+, installed with `setup_voice.sh`)

Packages in addition to the base program (the common ones are in the table above):

| License (metadata) | Packages and versions |
|---|---|
| MIT | charset-normalizer 3.5.3, ctranslate2 4.9.1, faster-whisper 1.2.1, filelock 4.3.2, pyyaml 6.0.4, srt 3.5.3, truststore 0.10.5, urllib3 2.8.0 |
| BSD-3-Clause | av 18.1.1 / 19.0.2, click 8.5.1, fsspec 2026.9.0, httpcore2 2.17.0, httpx2 2.17.0, websockets 17.4 |
| Apache-2.0 | hf-xet 1.8.0, huggingface-hub 2.5.0, requests 2.34.2, tokenizers 0.23.3, vosk 0.3.45 |

## Packages only on some platforms or Python versions

- **Windows only**: colorama 0.4.6; pyreadline3 3.5.6 (only Windows with Python 3.10).
- **Python 3.10 only**: exceptiongroup 1.3.2, jiter 0.18.0, numpy 2.2.6, platformdirs 4.12.4, pycparser 3.11.
- **Python 3.10 and Intel macOS**: onnxruntime 1.23.2 with coloredlogs, humanfriendly, mpmath and sympy.
- **Intel macOS only**: cryptography 48.0.1 (51.0.0 elsewhere).
- **Voice on macOS**: vosk 0.3.44 instead of 0.3.45 (the last release with a macOS package).
- **Desktop app window (optional, `requirements-app.lock`)**: pywebview, bottle, proxy-tools everywhere; PyGObject and pycairo on Linux only (they use the system WebKitGTK); pythonnet and clr-loader on Windows only (WebView2); pyobjc on macOS only. V.A.B.S does not convey them: each user installs them from PyPI with verified hashes; LGPL-2.1 libraries are used as separate, replaceable packages (dynamic linking).
- The double versions (for example av 18.1.1 / 19.0.2, numpy 2.4.6 / 2.5.5) depend on the Python version.

## Entries removed or never installed

- **Removed from the voice lock** when voice became installable only from Python 3.11: av 17.1.0, filelock 4.1.0,
  httpcore2 2.14.0, httpx2 2.14.0, websockets 16.1.1, tomli 2.5.0 and the 3.10 versions of exceptiongroup, jiter,
  numpy, platformdirs, pycparser and pyreadline3. **tomli** is no longer in any lock and leaves the list.
- **httpx2-jsfetch 1.0** (BSD-3-Clause) appears in `requirements-voice.lock` but its marker only applies in the browser
  (Pyodide): it is not installed on any supported platform.

## Attribution and redistribution obligations

- With `setup.sh`, `setup_voice.sh` and `install.ps1` the packages come from PyPI to the user's computer: V.A.B.S
  does not redistribute them.
- **piper-tts** is GPL-3.0-or-later: whoever redistributes its wheel (for example a folder or disk with all the
  installed packages given to someone) must provide the complete Corresponding Source, espeak-ng included (it is not
  in the sdist), on the medium or with a written offer (GPL §6(a) or §6(b)). V.A.B.S no longer does this.
  Details in "Piper TTS (speech-synthesis engine)".

## Other material

- `vabs/claude_plugin/`: four skills adapted (modified) from the caveman project, Apache-2.0, © 2026 Julius Brussee
  (`vabs/claude_plugin/NOTICE-caveman`, `vabs/claude_plugin/LICENSE-caveman-Apache-2.0`). Apache-2.0 is compatible with GPL-3.0.
- **Claude Code** (`claude`) is Anthropic software with its own terms: V.A.B.S does not include or copy it; the user
  installs it. Personal USB sticks made before 2026-12-11 had a `claude/` folder: they must not be given to other
  people.
- **Downloaded on first use**, not included in the repository, with their own licenses (not
  re-verified in this review):
  - faster-whisper speech-recognition model `small` (Systran/faster-whisper-small on Hugging Face): MIT;
  - Vosk models `vosk-model-small-it-0.22` and `vosk-model-small-en-us-0.15` (voice wake-up, one per interface
    language): Apache 2.0 according to the Vosk models page (English model checked on 2026-12-13); downloaded with a
    pinned SHA-256 fingerprint; for the other languages, same page read on 2026-12-28:
    `vosk-model-small-es-0.42`, `vosk-model-small-fr-0.22`, `vosk-model-small-de-0.15`, `vosk-model-small-pt-0.3`,
    `vosk-model-small-ca-0.4`, `vosk-model-small-nl-0.22`, `vosk-model-small-pl-0.22`, `vosk-model-small-ru-0.22`
    (Apache 2.0) and `vosk-model-small-cs-0.4-rhasspy` (MIT); read on 2026-12-31: `vosk-model-small-cn-0.22` and
    `vosk-model-small-hi-0.22` (Apache 2.0);
  - Piper voices and Ollama models: see the following sections.
- **Font** Hanken Grotesk (SIL Open Font License, Google Fonts): loaded by the HTML guides from Google Fonts, not
  included in the repository.
- `assets/vabs.svg`: the project's icon, drawn in the repository on 2026-12-11 (see "Project icon" below).

## Models, voices and icon: review of 2026-12-11

Two review passes, both on 2026-12-11 (full list in "Sources"). **Verified** = license text read at the official
source; **partially verified** = metadata only, some clauses only or an archived copy only; **not verifiable** =
insufficient evidence. No model and no voice was downloaded; the piper-tts 1.9.0 sdist was downloaded to a temporary
folder only to list its contents (SHA-256 compared with PyPI), without installing it.

### Local models (Ollama)

- **Who distributes**: V.A.B.S neither contains nor copies any model.
  The models are downloaded by the Ollama program from its own registry, only after the user confirms. Ollama is a
  separate program licensed under MIT.
- **Weights, code and runtime are different things**: the licenses in the table apply to the weights. The V.A.B.S
  code that talks to Ollama is GPL-3.0-or-later; the Ollama runtime is MIT; the text of the weights' license travels
  inside the Ollama package ("license" layer).
- **Tag → model correspondence**: for every tag the Ollama library page shows a license file identical to the one in
  the official repository; the exact variant (Instruct) is inferred from name, parameters and license, because Ollama
  does not publish the fingerprint of the original weights. On the reference PC `qwen2.5:3b` has digest
  `357c53fb659c` (the same as on the library page) and its license layer (`b5c0e5cf74cf`, read read-only through the
  local API) is the Qwen Research License.
- **Variants of the same family**: the terms really do differ. In the Qwen2.5 family only the 3B models (and the 72B,
  not suggested) use the Qwen Research License; all the other suggested ones are Apache-2.0. The official Qwen2.5 and
  Qwen2.5-Coder blog posts confirm it. **Discrepancy**: the QwenLM/Qwen2.5 address now leads to the QwenLM/Qwen3
  repository, whose README says that all open-weight models are Apache 2.0; the LICENSE file of the specific model
  prevails.
- **Ollama registry**: Ollama's Terms of Service (updated August 2026) neither grant nor change the model licenses;
  they require lawful use, no infringement of others' rights, a minimum age of 18, and forbid automated access without
  permission. Whether downloading through the official Ollama program falls under that last prohibition is not
  clarified (interpretation: it is the program's intended use).

| Ollama tag | Official model (producer) | Weights license | Status |
|---|---|---|---|
| `qwen2.5:3b` | Qwen2.5-3B-Instruct (Alibaba Cloud, Qwen) | **Qwen Research License** of 2024-09-19 | verified |
| `qwen2.5-coder:3b` | Qwen2.5-Coder-3B-Instruct (Alibaba Cloud) | **Qwen Research License** of 2024-09-19 | verified |
| `qwen2.5:1.5b`, `qwen2.5:7b`, `qwen2.5:14b` | Qwen2.5 Instruct 1.5B, 7B, 14B (Alibaba Cloud) | Apache-2.0 | verified |
| `qwen2.5-coder:7b`, `qwen2.5-coder:14b`, `qwen2.5-coder:32b` | Qwen2.5-Coder Instruct (Alibaba Cloud) | Apache-2.0 | verified (official metadata, blog and license in the Ollama package) |
| `qwen3:4b`, `qwen3:8b`, `qwen3:14b` | Qwen3 4B, 8B, 14B (Alibaba Cloud) | Apache-2.0 | verified |
| `llama3.2:3b` | Llama-3.2-3B-Instruct (Meta) | Llama 3.2 Community License (2024-09-25) + Acceptable Use Policy | verified |
| `llama3.1:8b` | Llama-3.1-8B-Instruct (Meta) | Llama 3.1 Community License (2024-07-23) + Acceptable Use Policy | verified (same text as 3.2 apart from names, dates and addresses) |
| `gemma2:2b`, `gemma3:4b`, `gemma3:12b`, `gemma3:27b` | Gemma 2 and Gemma 3 (Google) | Gemma Terms of Use (modified 2026-04-01) + Prohibited Use Policy (2024-02-21) | verified |
| `phi3.5:3.8b` | Phi-3.5-mini-instruct (Microsoft) | MIT | verified |

**Qwen Research License** (`qwen2.5:3b`, which until 2026-12-11 was the default local model for use without
internet, and `qwen2.5-coder:3b`; the default is now `qwen2.5:1.5b`, Apache-2.0):

- it grants use, copying, modification and distribution **for non-commercial purposes only** and defines
  "Non-Commercial" as "for research or evaluation purposes only" (§1.i, §2.a); whoever uses the materials
  "commercially" must request a license from Alibaba Cloud (§2.b). The word "commercial" is not defined; the official
  sources found contain no exception for personal use;
- whoever redistributes the weights or makes them available in a product or service must provide a copy of the
  agreement, flag modified files and keep a "Notice" file with the sentence "Qwen is licensed under the Qwen RESEARCH
  LICENSE AGREEMENT, Copyright (c) Alibaba Cloud. All Rights Reserved." (§3); whoever uses the model or its outputs to
  train a distributed model must display "Built with Qwen" or "Improved using Qwen" (§4.b);
- Chinese law and the courts of Hangzhou (§8); the license terminates on breach (§7); there is an indemnity (§6.d);
  separate licenses are needed for any use not expressly provided for (§9.a).

| Case | What the text says | Classification | Question to put to Alibaba Cloud |
|---|---|---|---|
| everyday personal use as an assistant without internet | grant only for "research or evaluation" | not determined | does private, free use as a personal assistant fall under "Non-Commercial purposes"? |
| personal study and experimentation | "research or evaluation" | favourable interpretation plausible, not confirmed | is trying and studying the model without publishing results "research or evaluation"? |
| development and testing of V.A.B.S | evaluating the model inside a piece of software | not determined, favourable interpretation plausible | is testing the model inside non-commercial open-source software "evaluation"? |
| use for professional activities | commercial use only with a separate license (§2.b) | not covered without a separate license if the activity is commercial | is using the model as a tool in one's work, without selling it, "commercially using"? |
| distribution of V.A.B.S, which lets you download the model | §3 concerns whoever distributes the materials; V.A.B.S does not contain them | not determined (interpretation: obligations fall on whoever downloads and uses) | must software that asks Ollama to download the model carry the agreement or the Notice? |
| web app shared with other people | "make … available as part of a product or service that contains any of them" (§3) | not determined | is letting other people use the model through a private web app "making available"? |

**Llama 3.2 and 3.1** (texts read in full, identical apart from names, dates and addresses): whoever distributes the
Llama materials, or a product or service containing them, must provide the agreement, display "Built with Llama" and
keep the "Notice" file; above 700 million monthly active users a license from Meta is needed. The Acceptable Use Policy
forbids using **or allowing others to use** the model for illegal, dangerous or deceptive activities and requires
informing end users of the known dangers of one's AI system (item 4). The exclusion of people living in the European
Union only concerns the multimodal Llama 3.2 models, not the text-only 3B.

**Gemma**: the Terms of Use apply to Gemma 2 and Gemma 3 (listed in the appendix). "Distribution" also includes making
Gemma available as a service via web or API ("Hosted Service"): whoever distributes must impose the use restrictions
(§3.2) as an enforceable provision, provide the Terms, flag modifications and, outside hosted services, include the
"Notice" file. The Prohibited Use Policy forbids using **or allowing others to use** Gemma for content that infringes
rights, illegal or dangerous activities, misinformation, automated decisions in areas affecting people's rights,
unlicensed practice of professions and sexually explicit content. Google claims no rights in the outputs (§3.3).
Google archives the previous versions of the Terms: which version applies to a model downloaded before 2026-04-01 has
not been verified.

**Phi-3.5 (MIT) and Apache-2.0 models**: whoever redistributes the weights keeps the license and notices (for
Apache-2.0 also the NOTICE file, if present).

**Situations to tell apart** (web access is not the same as distributing the weights):

- **distribution of the weights** (copying them to someone, for example on a disk): obligations of §3 Qwen, §1.b
  Llama, §3.1 Gemma, license and notices for MIT and Apache-2.0. V.A.B.S does not do this;
- **download by the user** through Ollama: the user receives the weights together with the license file and, by using
  them, accepts the model's terms ("by using…" in Qwen, Llama and Gemma); Ollama's Terms do not change them;
- **local use by the owner**: the use restrictions apply (Qwen research or evaluation only, Llama Acceptable Use
  Policy, Gemma Prohibited Use Policy); no distribution obligation;
- **web service offered to others** through the V.A.B.S web app (guest role, public link): the weights do not leave
  the PC, but for Gemma it is explicitly a "Hosted Service" (hence "Distribution"); for Llama and Qwen the licenses
  speak of "make available … a product or service" without defining it; in all cases the use policies also cover what
  the other users do. Classification: not determined for Llama and Qwen, distribution obligations likely for Gemma;
- **commercial access**: excluded for Qwen Research without a separate license; allowed for Llama (700 million
  threshold), Gemma (within the Terms), MIT and Apache-2.0.

### Piper TTS (speech-synthesis engine)

- **Pinned version**: piper-tts 1.9.0 (`requirements.lock`, with hashes). PyPI metadata: `License: GPL-3.0-or-later`,
  authors "The Home Assistant Authors", project OHF-Voice/piper1-gpl (repository license GPL-3.0, file `COPYING`, tag
  `v1.9.0`). Verified.
- **Contents of the sdist** `piper_tts-1.9.0.tar.gz` (128 entries, SHA-256 equal to PyPI): piper's code, `COPYING`,
  `licenses/LICENSE.g2pW-Apache-2.0`, data with their own licenses (`hebrew/` MIT, `lithuanian/` derived from CC BY
  4.0 works, `rules/` GPL-3.0-or-later) and `CMakeLists.txt`, which contains the espeak-ng patch script inline. **It
  does not contain the espeak-ng source**: there is only the bridge `espeakbridge.c`. The build downloads espeak-ng
  from `https://github.com/espeak-ng/espeak-ng.git` at commit `724808c5a83f` (2026-04-03), modifies it with the patch
  and copies `espeak-ng-data` into the package.
- **espeak-ng at that commit**: GPL-3.0-or-later (`COPYING`, README), with parts under `COPYING.BSD2` (getopt for
  Windows), `COPYING.APACHE` and `COPYING.UCD`. The installed wheel contains `espeakbridge.so` (compiled espeak-ng)
  and `espeak-ng-data` (about 20 MB).
- **Personal installation** (PyPI with `setup.sh` or `setup_voice.sh`): V.A.B.S does not convey piper-tts; the
  GPL-3.0 lets you run and use works you do not convey "without conditions" (§2). No obligation.
- **Giving the installed packages to others** (a folder or disk with the wheels, as the USB stick used to do): this
  is conveying object code. GPL-3.0 §6(a) (Corresponding Source on the same medium) or §6(b) (written offer valid for
  at least 3 years) apply; §6(c) is not available (the wheel comes from PyPI without a written offer). The
  Corresponding Source comprises the sdist **plus** the espeak-ng source at commit `724808c5a83f` and the scripts to
  rebuild the wheel; a plain link to the upstream repository is not enough on its own.
- **What V.A.B.S does**: nothing of this since 2026-12-14. The USB stick and its `--per-terzi` mode (suspended since
  2026-12-12 pending legal review) were removed from the code; V.A.B.S publishes only its own source, and every user
  downloads piper-tts from PyPI.
- **Modifications**: V.A.B.S does not modify piper-tts (installed from PyPI, hashes verified). Whoever modified it
  would have to mark the modifications with a date (§5.a), keep the GPL (§5.c) and provide the source of the modified
  version.

### Piper voices

The Piper project grants no license of its own over voices: the rights come from the training data and from whoever
trained the voice; the `License` line of the `MODEL_CARD` only covers the voice's own dataset, not that of the voice it
was derived from; whether a trained model is a derivative work of its data is an open question on which Piper takes
no position. The voices come from the rhasspy/piper-voices repository (repository metadata: MIT) and piper-tts
downloads them on first use: V.A.B.S does not include them.

- **`it_IT-paola-medium`** (default voice), partially verified:
  - `paola` dataset by Nabu Casa (OHF-Voice/voice-datasets repository): the README declares it **CC0**; the
    repository has no separate license file;
  - retrained on 2026-11-13 starting from the base voice `en_US-hifi_tts_92-medium`, trained from scratch on reader 92
    (Cori Samuel) of **Hi-Fi TTS** (NVIDIA, OpenSLR 109, **CC BY 4.0**, from public-domain LibriVox audiobooks);
  - the copy on the reference PC, downloaded on 2026-12-06, has the same SHA-256 as the current file on Hugging Face
    (`f9b8658a…`): it is the retrained version. Copies downloaded **before 2026-11-13** are the previous version
    (other recordings and another chain) and according to Piper do not qualify for the commercial-use list: download
    them again;
  - **Hi-Fi TTS dataset** (certain obligation): CC BY 4.0 §3(a) requires attribution from whoever **shares** the
    licensed material, even modified: creator, copyright notice, reference to the license and to the disclaimer, link
    where practicable, indication of modifications; it can be done "in any reasonable manner" (§3(a)(2));
  - **base model and derived voice** (not determined): they are "Adapted Material" only if they derive from the
    protected material in a way that requires permission; Piper extends the requirement to every voice derived from
    hifi_tts_92, but this is the project's position. Moreover the source audio is public-domain LibriVox: CC BY covers
    what NVIDIA added (selection, segmentation, transcripts). The Creative Commons guidance on AI training suggests, for
    a cautious approach, a link to the dataset used and warns that this probably leads to doing more than required;
  - **generated audio** (not determined): no source found requires attribution for the synthesised voice, which is a
    different voice in a different language;
  - attribution given out of caution: "Voice it_IT-paola-medium: paola dataset by Nabu Casa (CC0); base voice trained
    on the Hi-Fi Multi-Speaker English TTS Dataset (Bakhturina, Lavrukhin, Ginsburg, Zhang, 2021; NVIDIA), reader Cori
    Samuel, CC BY 4.0 (https://www.openslr.org/109/)".
- **`it_IT-riccardo-x_low`**, partially verified:
  - trained from scratch, with no base voice, on the Italian **M-AILABS** dataset; the `MODEL_CARD` only says
    "License: See URL";
  - the dataset's website (caito.de) and the file server (data.solak.de) did not respond on 2026-12-11; the Internet
    Archive copy of the page (2024-04-21) shows a BSD-style license: "Copyright (c) 2017-2019 by the original creators
    @ M-AILABS", redistribution and use "in any form, including any commercial use", provided the copyright notice is
    kept when the data are redistributed and the names are not used to promote products; the page also declares
    removed any restriction found in the downloaded data; the Italian texts and audio come from Project Gutenberg and
    LibriVox (public domain);
  - the original `info.txt` files are inside `it_IT.tgz` (about 10 GB): Internet Archive keeps a copy of 2023-03-09,
    but on 2026-12-11 it answered with error 502. They were not read;
  - there is no specific license for the voice model: the general uncertainties above apply;
  - Piper's "Commercial use" list does not include this voice, without giving a reason: this is a discrepancy;
  - the local copy matches the file on Hugging Face (`1368de15…`, published on 2023-06-26).
- **`en_US-ljspeech-medium`** (default voice in English), verified on 2026-12-13:
  - trained from scratch, with no base voice, on the **LJ Speech** dataset (public-domain LibriVox recordings); the
    `MODEL_CARD` declares the dataset "public domain" and the author of the voice (Bryce Beattie, brycebeattie.com)
    publishes the model itself as "License: public domain", adding no restriction;
  - no attribution obligation; file fingerprint `6f52a751…`, downloaded from a pinned revision of the repository.
- **`en_US-norman-medium`** (male voice in English), verified on 2026-12-13:
  - trained from scratch, with no base voice, on about 15.5 hours of LibriVox recordings (public domain) collected by
    the same author, who publishes the model as "License: public domain";
  - no attribution obligation; file fingerprint `b9739443…`, downloaded from a pinned revision of the repository.
- Other English voices of the repository were excluded because of their data licenses (non-commercial CC BY-NC-SA,
  "all rights reserved" or attribution and share-alike obligations).
- **Voices for the web-only languages** (Spanish, French, German, Portuguese), dataset license as declared in the MODEL_CARD
  at the pinned revision, read on 2026-12-21; none is shipped with the project (downloaded on first use, hash-checked):
  - `es_ES-davefx-medium`: CC0 dataset (OHF-Voice/voice-datasets), rdh base CC0;
  - `fr_FR-siwis-medium`: SIWIS dataset **CC BY 4.0** (datashare.is.ed.ac.uk/handle/10283/2353), Hi-Fi TTS base CC BY 4.0: credit both if you redistribute;
  - `de_DE-thorsten-medium`: Thorsten-Voice, CC0, rdh base CC0;
  - `pt_PT-tugão-medium`: CC0 dataset (OHF-Voice/voice-datasets), Hi-Fi TTS base CC BY 4.0;
  - checked against the MODEL_CARDs only: terms for derived models and produced audio were not determined.
- **Voices of the languages added on request** (28), read on 2026-12-28; none is shipped with the project, only the one of
  the language you add is downloaded, hash-checked. They are all in Piper 1.9.0's `COMMERCIAL_USE.md` list, that is, with
  free recordings for the base voice too (dataset license in brackets):
  - from the rdh base voice (CC0): `ar_JO-clartts-medium` (CC BY 4.0), `bg_BG-dimitar-medium`, `fi_FI-harri-medium`, `ne_NP-chitwan-medium`,
    `nl_NL-pim-medium`, `no_NO-talesyntese-medium`, `ro_RO-mihai-medium`, `ru_RU-denis-medium` (CC0);
  - from the Hi-Fi TTS base voice (CC BY 4.0, to be credited if you redistribute): `cs_CZ-jirka-medium`, `hu_HU-anna-medium`, `pl_PL-gosia-medium`, `sk_SK-lili-medium` (CC0);
    `zh_CN-chaowen-medium` (CC0, read on 2026-12-31, with the app in Chinese);
    `et_EE-news-medium`, `eu_ES-maider-medium`, `vi_VN-vais1000-medium` (CC BY); `uk_UA-lada-medium` (Apache 2.0);
    `ca_ES-upc_ona-medium` (CC BY-SA 3.0 ES); `af_ZA-google-medium`, `bn_BD-google-medium`, `gu_IN-google-medium`,
    `kn_IN-google-medium`, `mr_IN-google-medium`, `si_LK-google-medium`, `ta_IN-google-medium` (CC BY-SA 4.0, Bengali also CMU license);
  - trained from scratch: `el_GR-rapunzelina-medium`, `sv_SE-nst-medium` (CC0), `kk_KZ-iseke-x_low` (CC BY 4.0);
  - left out, although the card shows a free license: Danish, Welsh, Lithuanian and Albanian, which descend from voices
    trained on research-only data (`en_US-lessac-medium`); Latvian, Slovenian, Telugu, Armenian, Urdu and Uzbek, whose base
    voice is not documented; Persian, where it is unclear whether the speaker agreed. Left out for non-commercial data:
    Japanese, Korean, Turkish, Serbian and Hindi. In these languages the phone's or the browser's voice reads;
  - same limited check: Piper's cards and documents, not the terms for derived models.

### Project icon

- **Current icon** (since 2026-12-11): `assets/vabs.svg` was drawn in the repository as SVG code, with geometric shapes
  only (rounded square, ring, "V"); no text, fonts, images, links or external resources. Provenance and license (the
  project's, GPL-3.0-or-later) are written in a comment in the file; `tests/test_fix118.py` checks that it stays so.
  The web app's PNG icons are drawn by the project's code (`vabs/webui.py`).
- **Previous icon** (2026-11-30 → 2026-12-11), described below: replaced, it remains only in the git history, which is
  not rewritten, and in copies made earlier (published commits). File created on disk on
  2026-11-30 at 16:59; it enters the first commit (2216124, 2026-12-03) as `assets/jarvis.svg` and is renamed without
  changes to `assets/vabs.svg` (ff5d39d, 2026-12-04). It was a 683-byte SVG with a gradient square, two circles and a
  "J", without author or license.
- **Claude Code sessions** (read read-only): no session on this PC precedes 2026-12-03 17:27, so the file was not
  created in Claude Code here; the session of 2026-12-04 only contains the rename.
- **Origin**: in the first message of the first session the user writes that the earlier work came "from a previous
  session with another assistant", delivered as zip files. `APPLICA.md` in the first commit says to copy the
  `jarvis-step11` folder over the project and the README of the same commit lists `assets/jarvis.svg` among the Step 11
  files ("Status (2026-11-30): Step 11 completed"). The Step 11 zip is no longer on the PC (in `~/Scaricati` the zips
  start on 2026-11-30 at 22:15) and the conversation with that assistant is not available.
- **Classification**: created independently by the user: no evidence; generated with an AI tool: **strongly
  indicated** (it is part of a package produced by an assistant), not proven, assistant not identified; derived from a
  pre-existing resource: no evidence found (search limited to the PC, no similarity search on the internet); modified
  or renamed: **yes, only renamed** (identical content).
- **Ownership and license: not determined.** They depend on the terms of service of the assistant used (not
  identified) and on the protection, uncertain and different from country to country, of AI-generated content. The
  project's GPL-3.0 is not assigned to it by default. Closing the question requires the identity of the assistant and
  the original conversation; for the current icon the question no longer arises.

## Summary matrix

| Component | License | Official source | Distributed by V.A.B.S | Main obligations | Status | Risk or open question |
|---|---|---|---|---|---|---|
| qwen2.5:3b, qwen2.5-coder:3b | Qwen Research License | Hugging Face Qwen (LICENSE), Qwen blog | no: Ollama, on confirmation; no longer the default | research or evaluation only; agreement and Notice if redistributed | verified | personal use, development, work and web app: not determined |
| qwen2.5:1.5b (default), other Qwen2.5, Qwen2.5-Coder 7B+, Qwen3 | Apache-2.0 | Hugging Face Qwen | no | license and NOTICE if redistributed | verified | none known |
| llama3.2:3b, llama3.1:8b | Llama Community License + AUP | meta-llama/llama-models, llama.com | no | agreement, "Built with Llama", Notice, AUP also for other users | verified | service to others through the web app |
| gemma2, gemma3 | Gemma Terms of Use + Prohibited Use Policy | gemma.ai | no | binding use restrictions, Notice, also for hosted services | verified | the shared web app is a "Hosted Service" |
| phi3.5:3.8b | MIT | Hugging Face Microsoft | no | copyright notice | verified | none known |
| Ollama (runtime and registry) | MIT; Terms of Service (August 2026) | GitHub ollama/ollama, ollama.com/terms | no | lawful use, age 18 | verified | automated access: not clarified |
| piper-tts 1.9.0 + espeak-ng | GPL-3.0-or-later (g2pW Apache-2.0, data MIT and CC BY 4.0) | PyPI, OHF-Voice/piper1-gpl, espeak-ng | no (removed with the USB stick, 2026-12-14) | §6(a) or §6(b) only for whoever redistributes the wheel | verified | wheel/source correspondence not definitively proven; rebuild not tried |
| paola voice | CC0 dataset + Hi-Fi TTS base voice CC BY 4.0 | MODEL_CARD, voice-datasets, OpenSLR 109, CC | no: downloaded on first use | Hi-Fi TTS attribution when sharing the dataset; precautionary for the voice | partially verified | derived model, voice and audio: not determined |
| riccardo voice | M-AILABS, BSD-style | archived copy of 2024-04-21 | no: downloaded on first use | copyright notice if the data are redistributed | partially verified | `info.txt` not retrievable; missing from Piper's commercial list |
| ljspeech voice (English) | public domain (data and model) | MODEL_CARD, author's page | no: downloaded on first use | none | verified | none known |
| norman voice (English) | public domain (data and model) | MODEL_CARD, author's page | no: downloaded on first use | none | verified | none known |
| icon assets/vabs.svg | GPL-3.0-or-later (the project's) | file and git history | yes (repository) | as the rest of the project | verified (drawn in the repository) | the previous version remains in the git history and in copies already made |

## Personal distribution and distribution to others

- **Personal use**: piper-tts imposes no obligations; the default model `qwen2.5:1.5b` is Apache-2.0; for
  `qwen2.5:3b` (no longer the default, chosen only by the user) everyday personal use remains not determined.
- **Public repository**: it contains no models, voices or third-party packages (except the MIT skills); the icon is
  the project's; the previous one remains in the commits already published.
- **USB stick given to others**: no longer exists (removed from the code on 2026-12-14, after being suspended since
  2026-12-12). Whoever copies an installation with its packages, models or voices to other people must follow their
  redistribution terms (GPL source for piper-tts and espeak-ng, Notice, copy of the license, attributions).
- **Web app shared with other people**: for Gemma it is a "Hosted Service"; for Llama and Qwen it is not determined;
  the use policies also apply to what the guests do.
- **Professional legal review** recommended before commercial distribution or distribution to others for: Qwen
  Research License, piper-tts and espeak-ng redistributed by others, Gemma and Llama in a service for others, paola voice
  (CC BY).

## Sources

All consulted on 2026-12-11.

| Source | Publisher | Date or version | What it confirms |
|---|---|---|---|
| https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE | Alibaba Cloud (Qwen) | 2024-09-19 | full text of the Qwen Research License |
| https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct/blob/main/LICENSE | Alibaba Cloud (Qwen) | 2024-09-19 | same license for Coder 3B |
| https://huggingface.co/Qwen | Alibaba Cloud (Qwen) | cards 2024-2025 | Apache-2.0 for the other suggested Qwen2.5, Qwen2.5-Coder and Qwen3 |
| https://qwenlm.github.io/blog/qwen2.5/ | Qwen | September 2024 | "all Apache 2.0 except 3B and 72B" |
| https://qwenlm.github.io/blog/qwen2.5-llm/ | Qwen | September 2024 | 3B under the Qwen Research License |
| https://qwenlm.github.io/blog/qwen2.5-coder-family/ | Qwen | current page | Coder 3B under the Qwen Research License, the others Apache 2.0 |
| https://github.com/QwenLM/Qwen3 | Qwen | current README | generic sentence "all Apache 2.0" (discrepancy) |
| https://ollama.com/library/qwen2.5 | Ollama | library page | license in each tag's package; digest `357c53fb659c` for 3b |
| https://ollama.com/terms | Ollama Inc. | updated August 2026 | Terms of Service of the registry |
| https://github.com/meta-llama/llama-models/blob/main/models/llama3_2/LICENSE | Meta | 2024-09-25 | Llama 3.2 Community License |
| https://github.com/meta-llama/llama-models/blob/main/models/llama3_1/LICENSE | Meta | 2024-07-23 | Llama 3.1 Community License, full text |
| https://www.llama.com/llama3_2/use-policy | Meta | current page | Acceptable Use Policy 3.2; EU exclusion only for multimodal models |
| https://www.llama.com/llama3_1/use-policy | Meta | current page | Acceptable Use Policy 3.1 |
| https://ai.google.dev/gemma/terms | Google | modified 2026-04-01 | Gemma Terms of Use (redirects to gemma.ai) |
| https://ai.google.dev/gemma/prohibited_use_policy | Google | 2024-02-21 | Gemma Prohibited Use Policy |
| https://huggingface.co/microsoft/Phi-3.5-mini-instruct | Microsoft | card of 2025-12-10 | MIT license |
| https://github.com/ollama/ollama | Ollama | current page | runtime licensed under MIT |
| https://pypi.org/project/piper-tts/1.9.0/ | The Home Assistant Authors | 1.9.0, files of 2026-12-03 | GPL-3.0-or-later; sdist examined |
| https://github.com/OHF-Voice/piper1-gpl/blob/v1.9.0/CMakeLists.txt | OHF-Voice (Home Assistant) | v1.9.0 | espeak-ng downloaded at the pinned commit and modified during the build |
| https://pypi.org/integrity/piper-tts/1.9.0/piper_tts-1.9.0-cp39-abi3-win_amd64.whl/provenance | PyPI | read on 2026-12-11 (also for the other 4 wheels) | Trusted Publishing from OHF-Voice/piper1-gpl, `publish.yml`, commit `6383ff2c30fc` = tag v1.9.0 |
| https://github.com/espeak-ng/espeak-ng/tree/724808c5a83f9ef95fdd0db886ba7ba537ff224a | eSpeak NG | commit of 2026-04-03 | GPL-3.0-or-later and additional license files |
| https://www.gnu.org/licenses/gpl-3.0.html | Free Software Foundation | GPL version 3 | §2, §5, §6 (same text as the LICENSE file) |
| https://github.com/OHF-Voice/piper1-gpl/blob/v1.9.0/docs/LICENSING.md | OHF-Voice (Home Assistant) | v1.9.0 | no license of its own over voices; training chains |
| https://github.com/OHF-Voice/piper1-gpl/blob/v1.9.0/docs/COMMERCIAL_USE.md | OHF-Voice (Home Assistant) | v1.9.0, read again on 2026-12-28 | paola retrained (CC0); hifi_tts_92 base CC BY 4.0; voices of the added languages |
| https://huggingface.co/rhasspy/piper-voices | Rhasspy / OHF-Voice | MODEL_CARD paola 2026-11-13, riccardo 2023-06-26 | datasets, training and file fingerprints |
| https://github.com/OHF-Voice/voice-datasets | Nabu Casa | current README | paola dataset CC0 |
| https://www.openslr.org/109/ | OpenSLR (NVIDIA dataset) | current page | Hi-Fi TTS CC BY 4.0 |
| https://creativecommons.org/licenses/by/4.0/legalcode | Creative Commons | CC BY 4.0 | §1 Adapted Material, §3(a) attribution |
| https://creativecommons.org/using-cc-licensed-works-for-ai-training-2/ | Creative Commons | current page | cautious guidance on attribution and AI training |
| https://web.archive.org/web/20240421010552/https://www.caito.de/2019/01/03/the-m-ailabs-speech-dataset/ | M-AILABS (Internet Archive copy) | 2024-04-21 | license of the M-AILABS dataset |
| https://web.archive.org/web/20230309145245/https://data.solak.de/data/Training/stt_tts/it_IT.tgz | M-AILABS (Internet Archive copy) | 2023-03-09 | archive with the `info.txt` files: error 502, not read |

If a secondary source contradicts these official sources, these prevail. Discrepancies found: riccardo is missing from
Piper's commercial list although the M-AILABS license allows commercial use; the generic sentence "all Apache 2.0" in
the QwenLM/Qwen3 README versus the LICENSE files of the 3B models.

## AI provider terms

Review of 2026-12-14 on the official pages (short quotes; terms change: read them again before use). These are
**service contracts**, separate from the V.A.B.S license (GPL) and from the model licenses. This is not legal advice.

| Provider | Page read | What it says (summary) | Status |
|---|---|---|---|
| Google Gemini API | https://ai.google.dev/gemini-api/terms (→ aistudio.google.com/docs/terms, effective 2026-03-23) | age 18; with the unpaid services Google uses inputs and responses to improve its products and human reviewers may read them; "Do not submit sensitive, confidential, or personal information to the Unpaid Services"; meant "for professional or business purposes, not for consumer use"; in the EEA, Switzerland and the UK the paid-services data rules apply to all services and "You may use only Paid Services when making API Clients available to users" there | verified |
| Groq | https://console.groq.com/docs/legal/services-agreement (2026-06-22), https://console.groq.com/docs/your-data | age 18; services for developers and businesses (not consumer use): V.A.B.S uses them only after your explicit confirmation (`--groq-terms`); by default no retention of inference data, logs up to 30 days only for reliability/abuse; no training on inputs; use "in a manner intended to avoid incurring Fees" is prohibited; you are responsible for your keys | verified (Acceptable Use Policy not read) |
| OpenRouter | https://openrouter.ai/terms (2026-08-31), https://openrouter.ai/privacy (2026-12-02), limits and privacy-and-logging docs | age 18; some models/providers may store or train on inputs under their own terms; OpenRouter does not store inputs unless you opt in; `:free` models are limited (20 requests/minute, 50/day under 10 purchased credits); multiple accounts to bypass limits are prohibited | verified (individual provider terms not read) |
| NVIDIA API (build.nvidia.com) | NVIDIA API Trial Terms of Service, v. September 19, 2025 (https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf, read on 2026-12-14) | legal age; access "for limited trial purposes only and without use of the API Service or Generated Content in production"; you may not "make available to others any portion of the API Service or Generated Content"; content not kept after the session, but usage logged for security and abuse and shared with third-party providers for that purpose | verified; **whether personal agent use is a "trial" not determined** |
| DuckDuckGo (web search, `html.duckduckgo.com`) | https://duckduckgo.com/terms (2025-01-07), https://duckduckgo.com/acceptable-use (no date shown, read on 2026-12-14) | neither page mentions automated queries or scraping; the policy forbids access "without authorization" and anything that would "interfere with or disrupt the integrity or performance of the services", and reserves suspension for users "in violation of the spirit of these conditions" | read; **no explicit rule, interpretation open** |
| Anthropic / Claude Code | https://code.claude.com/docs/en/legal-and-compliance, https://www.anthropic.com/legal/consumer-terms (effective 2025-10-08) | OAuth access is meant for "ordinary use of Claude Code and other native Anthropic applications"; developers of products must use API keys; prohibited: "route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users" and "collect, store, or intermediate Claude.ai credentials or session tokens"; the Consumer Terms prohibit access "through automated or non-human means" unless via an API key or explicitly permitted | verified; **V.A.B.S compatibility not determined** |
| OpenAI, "ChatGPT plan usage" (optional) | https://developers.openai.com/siwc/token-sharing-open-source (read on 2026-12-28) | preview; open-source programs that run on the user's own machine may use the user's ChatGPT plan with the sign-in and permission described there; paid or remotely hosted apps must ask OpenAI | implemented, not tried with a real subscription |
| Ollama | see "Local models (Ollama)" | — | verified on 2026-12-11 |

How V.A.B.S uses each provider (technical behavior, `vabs/providers.py` and `vabs/llm_router.py`):

| Provider | Authentication | Input window used by V.A.B.S | Limits and errors | Cost |
|---|---|---|---|---|
| Gemini | `GEMINI_API_KEY` (AI Studio), only after `--gemini-terms` | 200,000 tokens | 429: wait as reported by the provider (`Retry-After` or the message), otherwise 60 s; daily quota: 1 hour | 0 on the free tier |
| Groq | `GROQ_API_KEY` | 5,000 tokens (output 1,000) | same | 0 on the free tier |
| OpenRouter | `OPENROUTER_API_KEY` | 50,000 tokens | same; only `:free` models | 0 for `:free` models |
| NVIDIA | `NVIDIA_API_KEY`, only after `--nvidia-terms` | 60,000 tokens | same | 0 on the trial (evaluation only, no production) |
| ChatGPT | the user's sign-in on OpenAI's site (`--chatgpt login`), no API key | 100,000 tokens | plan limit: 30-minute pause, then the other models | the user's ChatGPT plan (and credits, if the user turned them on) |
| Ollama | none (runs on the PC) | depends on the model and the memory | no quota | 0 (your electricity) |

Common rules: one key per provider, sent only to that provider's address; the SDK makes no retries of its own
(`max_retries=0`); within a round every model is tried at most once, a new round starts only after a wait, and waiting
is capped (20 s per pause, 90 s per request), then V.A.B.S stops with an error instead of retrying forever; `/quota` shows requests and tokens per provider
(input/output, and whether the numbers come from the API or are estimates); optional daily caps
`VABS_BUDGET_FREE_TOKENS_DAY` and `VABS_BUDGET_TOKENS_DAY_<PROVIDER>`. V.A.B.S never uses several accounts or keys to
get around a provider's limits. A provider whose free tier cannot be confirmed is set aside until you decide in Settings → Connections. Keys of other AIs that you
connect yourself (for example OpenAI, Mistral, Cerebras, xAI, DeepSeek) are used under your account and their terms; what costs money stays off until you allow it.

What V.A.B.S does with respect to these rules (technical behavior verified in the code and tests, `tests/test_fix127.py`):
- **Claude**: always the official, unmodified `claude` program; V.A.B.S does not read, store or copy Claude
  credentials and never passes an OAuth token to `claude`. With `ANTHROPIC_API_KEY` (commercial terms, paid usage)
  Claude is available; the subscription login done inside `claude` is **off in the public version**
  (`vabs/claude_access.py`, a constant decided by the owner, no variable changes it). Old tokens in vaults are neither loaded nor copied and are deleted with
  `--vault-forget-token`. Without Claude the chat says so and the free models answer.
- **Gemini**: no request until the user confirms the terms (`--gemini-terms`, stored on the PC, revocable); never for
  web app guests. The confirmation is the user's statement: V.A.B.S cannot verify billing or purpose from the key.
- Each person uses **their own** keys; web app guests do not use Claude.

Open questions:
- **Claude with a subscription**: to re-enable it the project owner must clarify with Anthropic the conditions for
  running Claude Code inside a third-party product (Commercial Terms) and whether use through V.A.B.S is "ordinary use".
- **Gemini**: whether a developer's personal use counts as "professional or business purposes" remains to be assessed;
  the user's confirmation does not settle it.
- **NVIDIA**: whether everyday personal use of an agent counts as a "trial" is not clear; NVIDIA stays off until you run
  `--nvidia-terms`, and never serves web app guests.
- **DuckDuckGo**: no explicit rule on automated queries; V.A.B.S makes one search per request of the user. For no
  doubt at all, set `SEARXNG_URL` to your own SearXNG instance.

## Open questions

- **`qwen2.5:3b` and `qwen2.5-coder:3b`**: no longer the default (since 2026-12-11 the default is `qwen2.5:1.5b`,
  Apache-2.0); for whoever chooses them the questions in the table of cases remain, to be put to Alibaba Cloud.
- **`paola` voice**: attribution requirement for model, voice and generated audio (unresolved interpretation).
- **`riccardo` voice**: original `info.txt` files not retrievable (server down, archive with error 502); missing from
  Piper's commercial list.
- **Previous icon** (now replaced): the assistant that produced it and the original conversation are not available;
  ownership and license not determined; it remains in the git history and in copies already distributed.
- **Other**: version of the Gemma Terms applicable to models downloaded before 2026-04-01; automated access in the
  Ollama Terms; Claude Code must not be redistributed (old personal USB sticks with `claude/` must not be given away); the font from Google Fonts makes readers of the guides contact Google.

## Regenerating the list

After a change in the dependencies: for each `name==version` line of the two locks read the metadata on PyPI
(`https://pypi.org/pypi/NOME/VERSIONE/json`: `license_expression`, `license`, `classifiers`) or install the locks in a
clean environment and read the packages' metadata; then evaluate the markers for the supported platforms and Python
versions.
