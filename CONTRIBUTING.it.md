# Contribuire a V.A.B.S

**Lingua / Language:** Italiano · [English](CONTRIBUTING.md) · [中文](CONTRIBUTING.zh.md) · [हिन्दी](CONTRIBUTING.hi.md) · [Español](CONTRIBUTING.es.md) · [العربية](CONTRIBUTING.ar.md)

Grazie! Ogni contributo è distribuito con la licenza del progetto (GPL-3.0-or-later): inviando una modifica accetti che
venga pubblicata con quella licenza.

## Regole del progetto

1. **Deve funzionare sempre gratis.** Nessuna API, libreria o servizio a pagamento può essere obbligatorio. Un provider in `vabs/providers.py` deve
   avere un livello gratuito documentato (`free_evidence`); `vabs/freeguard.py` mette da parte il resto. Chiavi e abbonamenti a pagamento si usano solo
   se l'utente li collega e permette la spesa (`vabs/collegamenti.py`, `vabs/chatgpt.py`): spenti di serie, con un tetto, mai per gli ospiti, mai
   decisi da un modello.
2. **Sicurezza prima di tutto.** Nessun segreto verso i modelli (passa sempre dal sanitizer), nessun comando nuovo che
   scavalchi `vabs/safety.py` o la gabbia di `vabs/sandbox.py`, chiavi solo in `.env`. Se una modifica tocca questi file,
   spiega nella richiesta cosa cambia per la sicurezza.
3. **Codice completo.** Niente TODO o funzioni a metà.
4. **Ogni modifica ha un test** in `tests/` (`tests/test_<nome>.py`, eseguibile con `python -m tests.test_<nome>`).
   I test non usano la rete: `tests/stubs.py` simula openai/httpx. Un test deve fallire senza la tua modifica.
5. **Lingue**: l'interfaccia del programma è in italiano e in inglese (l'app anche in spagnolo, francese, tedesco e portoghese: `vabs/i18n_web.py`, e in cinese, hindi e arabo: `vabs/i18n_world.py`), con messaggi brevi e chiari. Un messaggio nuovo si
   scrive in italiano nel codice e la sua traduzione inglese va in `vabs/i18n_en.py` (stessi segnaposto `{0}`;
   `vabs/i18n.py` la usa dove il testo si mostra; `tests/test_fix124.py` controlla il catalogo). La documentazione
   pubblica esiste in italiano e in inglese: una modifica a un documento va riportata anche nell'altra lingua (glossario
   in [docs/GLOSSARY.md](docs/GLOSSARY.md)). Issue e richieste di modifica possono essere in italiano o in inglese.
6. **Dove parlarne**: domande e idee nelle [Discussions](https://github.com/bsimone0/vabs/discussions); errori e
   richieste con i moduli delle issue.

## Ambiente di sviluppo

```bash
./setup.sh
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
./vabs.sh --controlli      # controlli d'integrità (gli stessi di ogni avvio)
./vabs.sh --diagnostica    # salute generale, senza modelli
```

Su un PC con poca memoria limita ogni test: `(ulimit -v 2000000; timeout -s KILL 120 python -m tests.test_x)`.

## Dipendenze

- Aggiungi il pacchetto con un intervallo di versioni in `requirements.txt` (o `requirements-voice.txt`), con limite
  superiore e un commento sul perché serve. Controlla che la licenza sia compatibile con la GPL-3.0
  ([docs/it/LICENZE-TERZE-PARTI.md](docs/it/LICENZE-TERZE-PARTI.md)).
- Rigenera i lock con `./aggiorna_lock.sh` (serve [uv](https://github.com/astral-sh/uv), solo per questo passo): le
  versioni già presenti non cambiano se non serve. Per aggiornarne una: `./aggiorna_lock.sh --upgrade-package NOME`.
- Verifica: `python lockcheck.py` (Linux x86_64/aarch64 e Windows x64, Python 3.10–3.13) e
  `pip-audit -r requirements-voice.lock --no-deps --disable-pip`.

## Richieste di modifica

- Una modifica per richiesta, con descrizione di cosa cambia e come l'hai provata (comandi e risultato).
- Aggiorna `CHANGELOG.md` e `CHANGELOG.it.md` (sezione «Unreleased» / «Non rilasciato») e la documentazione in entrambe le lingue se cambia l'uso.
- Non includere mai file `.env`, log, chat, sessioni, database, token o dati personali. Prima di inviare:
  `git diff --check` e una scansione dei segreti, per esempio `gitleaks git`.

## Segnalare un problema di sicurezza

Non aprire una issue pubblica: segui [SECURITY.it.md](SECURITY.it.md).
