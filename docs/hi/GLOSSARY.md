# Glossary

**भाषा:** [English / Italiano](../GLOSSARY.md) · [中文](../zh/GLOSSARY.md) · हिन्दी · [Español](../es/GLOSSARY.md) · [العربية](../ar/GLOSSARY.md)

*AI से अनुवादित, किसी मातृभाषी ने जाँचा नहीं है। अंतर होने पर इतालवी संस्करण मान्य है।*

Program का interface और documentation Italian और English में लिखे गए थे। यह glossary terms को एक समान रखती है और commands तथा options के Italian names को English names से मिलाती है।

File names, paths, variables और identifiers का **कभी अनुवाद नहीं किया जाता** (उदाहरण के लिए `MANIFESTO.sha256`, `chiavi.vault`)। Commands और options का Italian name के बगल में एक English name होता है, और दोनों काम करते हैं:

`/undo` = `/annulla`, `/key` = `/chiave`, `/notes` = `/note`, `/diagnostics` = `/diagnostica`, `/repair` = `/ripara`, `/brain` = `/cervello`, `/selftest` = `/autocollaudo`, `/language` = `/lingua`; `--diagnostics` = `--diagnostica`, `--checks` = `--controlli`, `--selftest` = `--autocollaudo`, `--devices` = `--dispositivi`, `--web-public` = `--web-pubblico`, `--web-new-token` = `--web-token-nuovo`, `--ollama-permission` = `--ollama-permesso`

| इतालवी | अंग्रेज़ी | हिन्दी | टिप्पणी |
|---|---|---|---|
| agente | agent | agent |  |
| annulla, istantanea | undo, snapshot | undo, snapshot | `annulla` / `/annulla` command है; «annulla l'ultima modifica» = "undo the last change" |
| app web | web app | web app |  |
| autocollaudo | full self-test | full self-test | केवल development environment |
| avvio vocale («agente svegliati») | voice wake-up ("agent wake up") | voice wake-up ("agent wake up") | Vosk; phrase interface language का पालन करती है |
| cervello | brain | brain | Claude Code, वैकल्पिक |
| chiave (API) | (API) key | (API) key | `/chiave` |
| conferma Sì/No | Yes/No confirmation | Yes/No confirmation | dialog «Sì/No» दिखाता है |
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
