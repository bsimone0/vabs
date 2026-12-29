# Contributing to V.A.B.S

**Language:** English · [Italiano](CONTRIBUTING.it.md) · [中文](CONTRIBUTING.zh.md) · [हिन्दी](CONTRIBUTING.hi.md) · [Español](CONTRIBUTING.es.md) · [العربية](CONTRIBUTING.ar.md)

Thank you! Every contribution is distributed under the project's license (GPL-3.0-or-later): by submitting a change you
agree that it is published under that license.

## Project rules

1. **It must always work for free.** No paid API, library or service may be required. A provider in `vabs/providers.py` must have a documented
   free tier (`free_evidence`); `vabs/freeguard.py` sets the rest aside. Paid keys and subscriptions are used only if the user connects them and
   allows spending (`vabs/collegamenti.py`, `vabs/chatgpt.py`): off by default, with a cap, never used by guests, never decided by a model.
2. **Security first.** No secrets sent to the models (always go through the sanitizer), no new command that bypasses
   `vabs/safety.py` or the sandbox in `vabs/sandbox.py`, keys only in `.env`. If a change touches these files, explain
   in the request what changes for security.
3. **Complete code.** No TODOs or half-finished functions.
4. **Every change has a test** in `tests/` (`tests/test_<nome>.py`, runnable with `python -m tests.test_<nome>`; `<nome>` = name).
   Tests do not use the network: `tests/stubs.py` simulates openai/httpx. A test must fail without your change.
5. **Languages**: the program's interface is in Italian and English (the app also in Spanish, French, German and Portuguese: `vabs/i18n_web.py`, and in Chinese, Hindi and Arabic: `vabs/i18n_world.py`), with short and clear messages. A new message is
   written in Italian in the code and its English goes in `vabs/i18n_en.py` (same placeholders `{0}`; `vabs/i18n.py`
   translates it where it is shown; `tests/test_fix124.py` checks the catalog). The public documentation exists in
   English and Italian: a change to a document must also be made in the other language (glossary in
   [docs/GLOSSARY.md](docs/GLOSSARY.md)). Issues and pull requests can be written in English or Italian.
6. **Where to talk**: questions and ideas in [Discussions](https://github.com/bsimone0/vabs/discussions); bugs and
   requests with the issue forms.

## Development environment

```bash
./setup.sh
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
./vabs.sh --checks      # controlli d'integrità (gli stessi di ogni avvio)
./vabs.sh --diagnostica    # salute generale, senza modelli
```

`--checks` runs the integrity checks (the same as at every start); `--diagnostica` checks the overall health,
without models.

On a PC with little memory, limit each test: `(ulimit -v 2000000; timeout -s KILL 120 python -m tests.test_x)`.

## Dependencies

- Add the package with a version range in `requirements.txt` (or `requirements-voice.txt`), with an upper bound and a
  comment on why it is needed. Check that the license is compatible with GPL-3.0
  ([docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md)).
- Regenerate the locks with `./aggiorna_lock.sh` (requires [uv](https://github.com/astral-sh/uv), only for this step):
  versions already present do not change unless needed. To upgrade one: `./aggiorna_lock.sh --upgrade-package NOME`.
- Check: `python lockcheck.py` (Linux x86_64/aarch64 and Windows x64, Python 3.10–3.13) and
  `pip-audit -r requirements-voice.lock --no-deps --disable-pip`.

## Pull requests

- One change per request, with a description of what changes and how you tested it (commands and result).
- Update `CHANGELOG.md` and `CHANGELOG.it.md` ("Unreleased" / «Non rilasciato» section) and the documentation in both
  languages if the usage changes.
- Never include `.env` files, logs, chats, sessions, databases, tokens or personal data. Before submitting:
  `git diff --check` and a secret scan, for example `gitleaks git`.

## Reporting a security problem

Do not open a public issue: follow [SECURITY.md](SECURITY.md).
