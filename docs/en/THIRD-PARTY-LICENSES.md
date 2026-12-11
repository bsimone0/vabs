# Third-party licenses

**Language:** English · [Italiano](../it/LICENZE-TERZE-PARTI.md)

This is a translation of [LICENZE-TERZE-PARTI.md](../it/LICENZE-TERZE-PARTI.md): if the two versions differ, the
Italian version prevails. The license texts themselves are those shipped with each package.

V.A.B.S is distributed under the **GPL-3.0-or-later** license. The Python dependencies are not included in the
repository: `pip` downloads them from PyPI. The portable USB stick, instead, **redistributes** the packages (wheels) and
the Claude Code program: every wheel contains its own license; the sources are on PyPI and in the projects'
repositories.

Licenses declared by the packages installed from `requirements.lock` + `requirements-voice.lock` (checked on
2026-12-10 from the packages' metadata). All of them are compatible with GPL-3.0.

| License | Packages |
|---|---|
| GPL-3.0-or-later | piper-tts (for this reason V.A.B.S, too, cannot be distributed under more permissive licenses) |
| MIT / MIT-0 | annotated-types, anyio, cffi, charset-normalizer, ctranslate2, faster-whisper, filelock, h11, jiter, linkify-it-py, markdown-it-py, mdit-py-plugins, mdurl, onnxruntime, pathvalidate, platformdirs, pydantic, pydantic-core, pyyaml, rich, srt, textual, truststore, typing-inspection, urllib3 |
| BSD-2/3-Clause | av, click, fsspec, httpcore, httpcore2, httpx, httpx2, idna, protobuf, psutil, pycparser, pygments, python-dotenv, websockets |
| Apache-2.0 | distro, flatbuffers, hf-xet, huggingface-hub, openai, requests, tokenizers, vosk |
| Apache-2.0 or BSD | cryptography, packaging |
| MPL-2.0 | certifi, pathspec, tqdm (MPL-2.0 and MIT) |
| PSF-2.0 | typing-extensions |
| BSD-3-Clause, 0BSD, MIT, Zlib, CC0-1.0 | numpy |
| MIT or Apache-2.0 | sniffio |

Only on some platforms or Python versions: colorama (BSD, Windows), coloredlogs and humanfriendly (MIT),
exceptiongroup (MIT), mpmath and sympy (BSD), pyreadline3 (BSD), tomli (MIT), httpx2-jsfetch (BSD-3-Clause, browser
only).

Other material:
- `vabs/claude_plugin/`: skills from the superpowers project, MIT, © 2025 Jesse Vincent
  (`vabs/claude_plugin/LICENSE-superpowers`).
- **Claude Code** (`claude`) is Anthropic software with its own terms: V.A.B.S does not include it in the repository;
  the USB stick copies its official, unmodified version for the personal use of whoever prepares the stick.
- **Models downloaded on first use** (Piper voices, Vosk model, faster-whisper models, Ollama models) have their own
  licenses, stated on their pages: they are not included in the repository or on the USB stick.

To regenerate the list after a change in the dependencies: install the locks in a clean environment and read the
metadata (`License-Expression` or the `License ::` classifiers) of each package.
