# 术语表

**语言：** [English / Italiano](../GLOSSARY.md) · 中文 · [हिन्दी](../hi/GLOSSARY.md) · [Español](../es/GLOSSARY.md) · [العربية](../ar/GLOSSARY.md)

*由 AI 翻译，未经母语者审阅；如有出入，以意大利语版本为准。*

程序的界面和文档是用意大利语和英语编写的。本术语表保持术语一致，并将命令和选项的意大利语名称映射到英语名称。

文件名、路径、变量和标识符**永不翻译**（例如 `MANIFESTO.sha256`、`chiavi.vault`）。命令和选项除了意大利语名称外还有一个英文名称，且两者皆可使用：

`/undo` = `/annulla`, `/key` = `/chiave`, `/notes` = `/note`, `/diagnostics` = `/diagnostica`, `/repair` = `/ripara`, `/brain` = `/cervello`, `/selftest` = `/autocollaudo`, `/language` = `/lingua`; `--diagnostics` = `--diagnostica`, `--checks` = `--controlli`, `--selftest` = `--autocollaudo`, `--devices` = `--dispositivi`, `--web-public` = `--web-pubblico`, `--web-new-token` = `--web-token-nuovo`, `--ollama-permission` = `--ollama-permesso`

| 意大利语 | 英语 | 中文 | 说明 |
|---|---|---|---|
| agente | agent | agent |  |
| annulla, istantanea | undo, snapshot | undo, snapshot | `annulla` / `/annulla` 是命令；«annulla l'ultima modifica» = "撤销上一次更改" |
| app web | web app | web app |  |
| autocollaudo | full self-test | full self-test | 仅限开发环境 |
| avvio vocale («agente svegliati») | voice wake-up ("agent wake up") | voice wake-up ("agent wake up") | Vosk；该短语随界面语言而定 |
| cervello | brain | brain | Claude Code，可选 |
| chiave (API) | (API) key | (API) key | `/chiave` |
| conferma Sì/No | Yes/No confirmation | Yes/No confirmation | 对话框显示 «Sì/No» |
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
