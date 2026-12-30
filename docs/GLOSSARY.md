# Glossary / Glossario — IT ⇄ EN

**Language / Lingua:** English · Italiano · [中文](zh/GLOSSARY.md) · [हिन्दी](hi/GLOSSARY.md) · [Español](es/GLOSSARY.md) · [العربية](ar/GLOSSARY.md)

The program's interface and the documentation are in English and Italian. This glossary keeps the terms consistent
across both languages and maps the Italian names of commands and options to the English ones.
L'interfaccia del programma e la documentazione sono in inglese e in italiano. Questo glossario tiene coerenti i termini
nelle due lingue e collega i nomi italiani di comandi e opzioni a quelli inglesi.

File names, paths, variables and identifiers are **never translated** (for example `MANIFESTO.sha256`, `chiavi.vault`).
Commands and options have an English name next to the Italian one, and both work: `/undo` = `/annulla`, `/key` =
`/chiave`, `/notes` = `/note`, `/diagnostics` = `/diagnostica`, `/repair` = `/ripara`, `/brain` = `/cervello`,
`/selftest` = `/autocollaudo`, `/language` = `/lingua`; `--diagnostics` = `--diagnostica`, `--checks` = `--controlli`,
`--selftest` = `--autocollaudo`, `--devices` = `--dispositivi`, `--web-public` =
`--web-pubblico`, `--web-new-token` = `--web-token-nuovo`, `--ollama-permission` = `--ollama-permesso`.
/ Nomi di file, percorsi, variabili e identificatori **non si traducono mai**; comandi e opzioni hanno anche il nome
inglese (tutti e due funzionano).

| Italiano | English | Note |
|---|---|---|
| agente | agent | |
| annulla, istantanea | undo, snapshot | `annulla` / `/annulla` is the command; «annulla l'ultima modifica» = "undo the last change" |
| app web | web app | |
| autocollaudo | full self-test | development environment only |
| avvio vocale («agente svegliati») | voice wake-up ("agent wake up") | Vosk; the phrase follows the interface language |
| cervello | brain | Claude Code, optional |
| chiave (API) | (API) key | `/chiave` |
| conferma Sì/No | Yes/No confirmation | the dialog shows «Sì/No» |
| controlli d'integrità | integrity checks | `--controlli` |
| controllo di salute, diagnostica | health check, diagnostics | `--diagnostica` |
| dispositivo principale, ospite | main device, guest | web app |
| fiducia (a tempo) | (time-limited) trust | `VABS_TRUST_DAYS` |
| gabbia (dei comandi), isolamento | (command) sandbox, isolation | bubblewrap |
| impronta, hash | hash | SHA-256 |
| lavori programmati | scheduled jobs | `--jobs`, `/jobs` |
| lock (file di) | lock file | `requirements.lock` |
| manifesto | manifest | `MANIFESTO.sha256` |
| memoria del progetto | project memory | `VABS.md`, `STATO.md` |
| modalità strict / normal / auto | strict / normal / auto mode | |
| modelli gratuiti, squadra gratuita | free models, free team | |
| modello locale | local model | Ollama |
| ripiego | fallback | |
| smistamento | routing | |
| sorveglianza, autoriparazione | watchdog, self-repair | `/ripara` |
| telecomando | remote control | `remoto.sh` / `.bat` / `.command` |
| vault (chiavi cifrate) | vault (encrypted keys) | `--vault-create` |
| vault Obsidian, note | Obsidian vault, notes | `~/vabs-vault` |

## Common Italian messages / Messaggi italiani frequenti

| Italiano | English |
|---|---|
| ATTENZIONE | WARNING |
| ERRORE | ERROR |
| gira SENZA isolamento | runs WITHOUT isolation |
| isolamento | isolation (diagnostics line of the sandbox) |
| manca … | … is missing |
| modificato … / non previsto … | modified … / unexpected … |
| Non installo versioni senza hash | I do not install versions without hashes |
| Turno N/10 | Turn N/10 (one chat lasts 10 replies) |
