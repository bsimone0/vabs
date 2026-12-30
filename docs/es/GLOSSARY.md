# Glosario

**Idioma:** [English / Italiano](../GLOSSARY.md) · [中文](../zh/GLOSSARY.md) · [हिन्दी](../hi/GLOSSARY.md) · Español · [العربية](../ar/GLOSSARY.md)

*Traducido por una IA y no revisado por hablantes nativos: si hay diferencias, vale la versión italiana.*

La interfaz del programa y la documentación fueron escritas en italiano e inglés. Este glosario mantiene los términos consistentes y asigna los nombres italianos de los comandos y opciones a los ingleses.

Los nombres de archivo, rutas, variables e identificadores **nunca se traducen** (por ejemplo, `MANIFESTO.sha256`, `chiavi.vault`). Los comandos y opciones tienen un nombre en inglés junto al italiano, y ambos funcionan:

`/undo` = `/annulla`, `/key` = `/chiave`, `/notes` = `/note`, `/diagnostics` = `/diagnostica`, `/repair` = `/ripara`, `/brain` = `/cervello`, `/selftest` = `/autocollaudo`, `/language` = `/lingua`; `--diagnostics` = `--diagnostica`, `--checks` = `--controlli`, `--selftest` = `--autocollaudo`, `--devices` = `--dispositivi`, `--web-public` = `--web-pubblico`, `--web-new-token` = `--web-token-nuovo`, `--ollama-permission` = `--ollama-permesso`

| Italiano | Inglés | Español | Nota |
|---|---|---|---|
| agente | agent | agent |  |
| annulla, istantanea | undo, snapshot | undo, snapshot | `annulla` / `/annulla` es el comando; «annulla l'ultima modifica» = "deshacer el último cambio" |
| app web | web app | web app |  |
| autocollaudo | full self-test | full self-test | solo entorno de desarrollo |
| avvio vocale («agente svegliati») | voice wake-up ("agent wake up") | voice wake-up ("agent wake up") | Vosk; la frase sigue el idioma de la interfaz |
| cervello | brain | brain | Claude Code, opcional |
| chiave (API) | (API) key | (API) key | `/chiave` |
| conferma Sì/No | Yes/No confirmation | Yes/No confirmation | el diálogo muestra «Sì/No» |
| controlli d'integrità | integrity checks | integrity checks | `--controlli` |
| controllo di salute, diagnostica | health check, diagnostics | health check, diagnostics | `--diagnostica` |
| dispositivo principale, ospite | main device, guest | main device, guest | web app |
| fiducia (a tempo) | (time-limited) trust | (time-limited) trust | `VABS_TRUST_DAYS` |
| gabbia (dei comandi), isolamento | (command) sandbox, isolation | (command) sandbox, isolation | bubblewrap |
| impronta, hash | hash | hash | SHA-256 |
| lavori programmati | scheduled jobs | scheduled jobs | `--jobs`, `/jobs` |
| lock (file di) | lock file | lock file | `requirements.lock` |
| manifesto | manifest | manifest | `MANIFESTO.sha256` |
| memoria del progetto | project memory | project memory | `VABS.md`, `STATO.md` |
| modalità strict / normal / auto | strict / normal / auto mode | strict / normal / auto mode |  |
| modelli gratuiti, squadra gratuita | free models, free team | free models, free team |  |
| modello locale | local model | local model | Ollama |
| ripiego | fallback | fallback |  |
| smistamento | routing | routing |  |
| sorveglianza, autoriparazione | watchdog, self-repair | watchdog, self-repair | `/ripara` |
| telecomando | remote control | remote control | `remoto.sh` / `.bat` / `.command` |
| vault (chiavi cifrate) | vault (encrypted keys) | vault (encrypted keys) | `--vault-create` |
| vault Obsidian, note | Obsidian vault, notes | Obsidian vault, notes | `~/vabs-vault` |
