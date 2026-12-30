# مسرد المصطلحات

**اللغة:** [English / Italiano](../GLOSSARY.md) · [中文](../zh/GLOSSARY.md) · [हिन्दी](../hi/GLOSSARY.md) · [Español](../es/GLOSSARY.md) · العربية

*ترجمة بالذكاء الاصطناعي لم يراجعها متحدث أصلي؛ عند الاختلاف تُعتمد النسخة الإيطالية.*

واجهة البرنامج والوثائق كُتبتا باللغتين الإيطالية والإنجليزية. يحافظ هذا المسرد على اتساق المصطلحات ويربط الأسماء الإيطالية للأوامر والخيارات بتلك الإنجليزية.

أسماء الملفات، والمسارات، والمتغيرات، والمعرّفات **لا تُترجم أبداً** (على سبيل المثال `MANIFESTO.sha256`، `chiavi.vault`). الأوامر والخيارات لها اسم إنجليزي بجانب الاسم الإيطالي، وكلاهما يعملان:

`/undo` = `/annulla`, `/key` = `/chiave`, `/notes` = `/note`, `/diagnostics` = `/diagnostica`, `/repair` = `/ripara`, `/brain` = `/cervello`, `/selftest` = `/autocollaudo`, `/language` = `/lingua`; `--diagnostics` = `--diagnostica`, `--checks` = `--controlli`, `--selftest` = `--autocollaudo`, `--devices` = `--dispositivi`, `--web-public` = `--web-pubblico`, `--web-new-token` = `--web-token-nuovo`, `--ollama-permission` = `--ollama-permesso`

| الإيطالية | الإنجليزية | العربية | ملاحظة |
|---|---|---|---|
| agente | agent | agent |  |
| annulla, istantanea | undo, snapshot | undo, snapshot | `annulla` / `/annulla` هو الأمر؛ «annulla l'ultima modifica» = "undo the last change" |
| app web | web app | web app |  |
| autocollaudo | full self-test | full self-test | بيئة التطوير فقط |
| avvio vocale («agente svegliati») | voice wake-up ("agent wake up") | voice wake-up ("agent wake up") | Vosk؛ العبارة تتبع لغة الواجهة |
| cervello | brain | brain | Claude Code، اختياري |
| chiave (API) | (API) key | (API) key | `/chiave` |
| conferma Sì/No | Yes/No confirmation | Yes/No confirmation | يعرض مربع الحوار «Sì/No» |
| controlli d'integrità | integrity checks | integrity checks | `--controlli` |
| controllo di salute, diagnostica | health check, diagnostics | health check, diagnostics | `--diagnostica` |
| dispositivo principale, ospite | main device, guest | main device, guest | تطبيق الويب (web app) |
| fiducia (a tempo) | (time-limited) trust | (time-limited) trust | `VABS_TRUST_DAYS` |
| gabbia (dei comandi), isolamento | (command) sandbox, isolation | (command) sandbox, isolation | bubblewrap |
| impronta, hash | hash | hash | SHA-256 |
| lavori programmati | scheduled jobs | scheduled jobs | `--jobs`، `/jobs` |
| lock (file di) | lock file | lock file | `requirements.lock` |
| manifesto | manifest | manifest | `MANIFESTO.sha256` |
| memoria del progetto | project memory | project memory | `VABS.md`، `STATO.md` |
| modalità strict / normal / auto | strict / normal / auto mode | strict / normal / auto mode |  |
| modelli gratuiti, squadra gratuita | free models, free team | free models, free team |  |
| modello locale | local model | local model | Ollama |
| ripiego | fallback | fallback |  |
| smistamento | routing | routing |  |
| sorveglianza, autoriparazione | watchdog, self-repair | watchdog, self-repair | `/ripara` |
| telecomando | remote control | remote control | `remoto.sh` / `.bat` / `.command` |
| vault (chiavi cifrate) | vault (encrypted keys) | vault (encrypted keys) | `--vault-create` |
| vault Obsidian, note | Obsidian vault, notes | Obsidian vault, notes | `~/vabs-vault` |
