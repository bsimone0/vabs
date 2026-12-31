# Changelog

**Language:** English · [Italiano](CHANGELOG.it.md) · [中文](CHANGELOG.zh.md) · [हिन्दी](CHANGELOG.hi.md) · [Español](CHANGELOG.es.md) · [العربية](CHANGELOG.ar.md)

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions: [SemVer](https://semver.org/)
(before 1.0, every minor version may change behavior).

## [0.9.0] — 2026-12-31

### Added
- One file to install and to update: `vabs-install.cmd` on Windows (double click) and `vabs-install.sh` on Linux and macOS. It asks first, and installs Git and Python on Windows only if they are missing.
- App: Settings → Memory, “Your card”: a few lines about who you are and how you want answers. The card is saved on this PC and every new chat sends it to the model that answers, online ones too; never to guests and never in incognito.
- App: “Second opinion” in Settings → Models, when Claude is not on: another free model checks the answer and tells you if it disagrees. Off by default: it uses more quota, and the question goes to that model's provider too.
- App: after a thumbs down on an answer from a free model, “Learn from this”: next time, for similar questions, V.A.B.S tries to have another model answer. It stays on this PC and nothing is sent.
- App: “Preview” under an answer that contains a web page: you see it at once, without scripts and without network.
- App: Settings → Jobs has some ready-made jobs to start from.
- The program's messages (errors, confirmations, notices) also in Spanish, French, German, Portuguese, Chinese, Hindi and Arabic. Translated by an AI and checked automatically, not reviewed by native speakers; what is missing stays in English.
- In Chinese V.A.B.S speaks with a voice on your PC, and the wake phrase is “助手醒醒”; in Hindi the wake phrase is “एजेंट जागो”. Tried only with synthetic voices.
- Guide, Windows, macOS, platforms, glossary and the latest changes also in Chinese, Hindi, Spanish and Arabic.
- App: answers are easier to read, with headings, lists, tables, quotes and links. A link always shows its real address and opens only after you say yes; images inside an answer are never loaded, because they could carry data out.
- PDF, Word (.docx) and Excel (.xlsx) files can be read by every model, free and local ones included. What you would not see by opening the file (hidden rows and sheets, white or tiny text, tracked deletions, comments) is left out and reported; in PDFs it cannot be separated, so V.A.B.S warns you. The text counts as external content. Scans without text and password-protected files are not read, and it says so. New dependency: pypdf (BSD-3-Clause).
- App on a new PC: it opens even without any key, says "Connect a model to get started" and takes you to the page with the free ones, also when the only key you added still has to be confirmed. The first password is chosen in the start window, no longer in the terminal.
- App: "Regenerate" also after commands, notes and scheduled jobs, when everything they did can be put back (on Linux, inside the sandbox, without network). It asks first and lists what goes away.
- App: Settings → Jobs shows the work started from the chat and the folders being watched, next to the scheduled jobs.
- App: in Settings → Privacy, "In incognito, only the models on this PC": what you write there does not go to online models. Off by default; answers are slower.
- "Plan" mode, in Code: V.A.B.S reads the project and only writes the outline. It changes no file, runs no command that modifies anything and does not even ask: to carry the plan out you switch mode and write "go ahead". On a PC, Shift+Tab in the box moves to the next mode.
- App: Settings → Permissions. Choose when V.A.B.S asks you Yes or No (plan, read only, normal, auto) or decide item by item with "custom". You can also answer "In this chat" or "Always"; administrator rights, network access for commands and anything leaving the folder ask every time.
- App: incognito chats, with the ghost next to "New chat" (Chat only). Nothing stays on this PC; online models still receive what you write.
- App: under every answer also "Regenerate", thumbs down and a flag to report a problem. If the answer had changed files, "Regenerate" asks first and puts them back as they were.
- App in Chinese, Hindi and Arabic, ready to use: with English and Spanish they are the five most spoken languages. README, installation, security, privacy and contributing are in all five. Translated by an AI, not reviewed by native speakers.
- Settings → Connections (or `./vabs.sh --links`): paste another AI's key and V.A.B.S says whose it is and whether it is free or paid. What costs money stays off until you allow spending, with a daily cap on requests; guests never use it. Keys, spending and terms are decided only from the PC. Tested against simulated providers, not with real paid keys
- App: memory of earlier chats, which you can turn on and off in Settings → Memory. V.A.B.S sums up finished chats with the free models and, when you mention an earlier one, searches those saved on your PC. Chats only see Chats, Code only the chats of the same folder. You can look at what it remembers, correct it, delete one note or erase all the summaries. `VABS_MEMORY=off` keeps it off.
- App: choose how much the model thinks, with the button above the box: Automatic, Low, Medium, High or Maximum. It applies to what you type, with Claude, Gemini, Groq and OpenRouter; the other models answer as usual.
- App: choose whether to search the web, with the “Web” button next to Thinking: Automatic, Always (searches before every typed answer) or Never (no searches and no pages, by voice too; commands in Code still use the network).
- App: a Search box in Settings.
- App: Settings → Saved chats deletes all chats, only the Chats or only the Code ones, after asking. Voice chats are kept with the others. The copy that Claude Code keeps of those chats goes too, and so do their summaries, also when you delete a single chat.
- App: under every answer, “Copy”, “Listen” (reads all of it aloud, tap again to stop) and a thumb to give feedback. Feedback opens a public form on GitHub that you fill in and send with your own account; the question and the answer are not copied.
- App: “Leave”, next to Settings, signs that device out of admin after asking.
- App: a Settings page at the bottom of the chat sidebar, one page that scrolls with the buttons always at the side: Look, Language, Alerts, Voice, Pasted text, Models, Connections, Skills, Scheduled jobs, Phone, Memory, Saved chats, Privacy and Maintenance
- Skills now work with every model, not only Claude: ChatGPT, the free models and the local ones (shortened for small models). V.A.B.S also reads ChatGPT's and Codex's skills from `~/.agents/skills` and `~/.codex/skills`, and each skill can be turned off
- Text longer than 4,000 characters pasted in the app or in the terminal panel becomes an attachment: you can reread it, remove it or put it back in the box
- Your ChatGPT subscription together with the other models: `./vabs.sh --chatgpt login` (sign-in on OpenAI's site, the way OpenAI provides for open-source programs). It uses up your plan, it is never used by guests, and at the limit the other models take over. Tested only against a simulated server, not yet with a real subscription
- New languages on request: write “add Polish” (or `/lingua aggiungi polacco`, in English /language add Polish). After your Yes, V.A.B.S translates the app's texts with the free models, downloads a voice if there is a free one, and the language appears in the app. There are 70 possible languages: 27 have a voice of their own, the others use the phone's or the browser's. Translations are automatic, not by a native speaker. To remove it: “remove Polish”.
- Wake phrase in Spanish (“agente despiértate”), French (“agent réveille-toi”), German (“agent wach auf”) and Portuguese (“assistente acorda”), tested with synthetic voices. `/lingua` (/language) accepts these languages too and changes phrase, voice, dictation and answers on the PC; the terminal's own texts follow the language too, and what is not translated yet stays in English.

### Changed
- App on Linux: after an update the service restarts by itself when it is not working, and the chat continues. First it tries the new code by really starting it: if it does not start, the previous one keeps running.
- Screen control can also be turned on in Settings → Privacy, only from the app open on the PC and from a main device. From a phone or the internet it can only be turned off.
- Model search: the button in Settings → Models and the `/maintain` command now really update the models (they add the good ones and remove the retired ones); `/maintain prova` only looks.
- App: typing “/” lists only the commands that have no button. The others still work, and `/help` says where they are.
- A Claude API key now has a cap of $5 a day, even if it was already in `.env` (change it in Settings → Connections or with `VABS_BUDGET_CLAUDE_USD_DAY`).
- A provider that turns out not to be free no longer stops everything: only that one is set aside until you decide, and the others go on.
- App: a single, simpler page. At the top you always choose between Chat, Code and Talk; the home screen is the chat while it is still empty, with the status and the quota used; one button listens, sends and stops. In Talk, one tap and it listens at once.
- App: the ⋯ menu is gone. Notes, Status, Help and PC off are at the bottom of the chat sidebar, everything else is in Settings; “New chat” is the pencil at the top right.
- App: under the answer it says how many files it changed, with “View” and “Undo” (which asks Yes/No).
- App: there is a single list of chats, and under each title it says whether it was in Chat or in which Code folder. Opening the app, you find the chat in progress.
- App: voice now works where you were, in Chat or in Code, instead of always writing into the chat open in Code. By voice, commands and work on your projects need Code.
- Images: no longer sent to OpenRouter, whose free image models did not answer. It stays for text; to use it for images anyway, write the model in `VABS_VISION_MODELS`.
- Daily data backup: it now includes the notes too (the `.md` files in `~/vabs-vault` or `VABS_NOTES`), under `note-vault/`.
- Free models: removed from the lists the ones that are retired, duplicated or currently not answering (Gemini 2.5 Flash, 3.5 Flash and 3.6 Flash; on OpenRouter Nemotron 3 Ultra and Gemma 4 31B). In their place Gemini 3.5 Flash-Lite, Nemotron 3.5 Lightning and Nemotron 3 Nano Omni. If you have your own `providers.json`, nothing changes.

### Fixed
- Windows: two requests started at almost the same instant could be taken for one by "Undo" and "Regenerate".
- Videos: when `ffprobe` is missing, V.A.B.S now says so and how to install it, instead of blaming the file.
- Terminal in English: the notice that no valid API key is set no longer appears in Italian.
- macOS: a process that a command had detached from itself could stay alive after the command ended. It is now closed, without touching anything outside that sandbox.
- Android app: "Listen" stayed silent in the languages the PC has no voice for (Chinese, Hindi). The phone now reads, only with voices installed on it: the text does not leave for an online voice.
- Android app: with the keyboard open, the box stays right above it on recent Android versions too.
- In a new chat, a request could be mistaken for one of the notes in memory and not be carried out.
- App in Arabic: titles and text in Settings start from the right. In every language, reopening a chat no longer shows the turn counter line.
- "Undo" deleted files that were already there when the request had removed a rule from `.gitignore`. Now it leaves them alone.
- Models chosen from the app were written in `providers.json`, and `update.sh` then refused to update. Now they go in `providers.local.json`, and the update script moves the old ones by itself. If the version you have now stops at "local changes", only this once: `cp providers.json ../my-models.json && git checkout -- providers.json && ./update.sh`, then `.venv/bin/python -m vabs.providers --sposta ../my-models.json`.
- Windows: on a slow or busy PC the app said it could not start when the checks took more than a minute. Now it waits and says so.
- Windows: `install.ps1 -Voice` also downloads the voices, and the diagnostics no longer suggests running it again.
- App, voice: a phone call or unplugged headphones stop the answer instead of skipping to the next piece.
- "... and notify me" (work in the background) was promised in every language but understood only in Italian. Now it works in all the app's languages.
- App on Linux: with Ollama off, the trial of the new code always failed and the service did not restart after an update.
- Free models that use up their space thinking are no longer rejected at the first try.
- "What did we say…" and similar questions now search the earlier chats in more of the ways people ask, in all the app's languages.
- Windows: with V.A.B.S downloaded through `git clone` (Git for Windows, default settings) the app's page opened but stayed still. Fixed: updating is enough.
- Windows: on first start the app could stay stuck on "Checking that everything is in order…", and on low screens the window ended up under the taskbar.
- Windows: `install.ps1 -Voice` stopped halfway if `winget` was missing.
- Windows: `uninstall.ps1` left the text of the commands run in the last day on the PC.
- App: "Listen" goes on when you switch to another app or come back to V.A.B.S; it stops if the phone locks or the screen turns off.
- PC app: on a busy computer it no longer says that the port is used by another program while V.A.B.S is still starting. It also waits longer.
- App: the questions that the browser showed in its own window are now part of the app.
- App: a download left halfway no longer keeps the service from closing. Before, the app could stay unreachable until the download ended.
- App: scheduled jobs that the system refuses to turn on are no longer shown as on.
- Project memory: when `VABS.md` was long, the most recent summaries were the ones cut. A chat resumed and continued is now summed up again.
- `/maintain`: a momentary fault no longer gets a good model replaced; a provider whose terms are not confirmed is simply skipped.
- Claude usage: the figure from Claude Code is the total for the open program and was added again at every message. Usage shown before was higher than the real one.
- Secrets filter: new Google keys (`AQ.…`) and Cerebras, xAI and NVIDIA keys pasted into the chat by mistake were not recognized and could reach the model. Now they are removed like the others.
- After the first review by other AIs of the defence against hidden instructions: “yes, but do not touch anything” or “ok” with a new attachment no longer extend an earlier go-ahead; “summarise and highlight the key points” no longer counts as an order to write; with only a web page in the chat, commands that are not read-only ask too; an `http://` address on a site seen as `https://` asks. Common orders such as “optimise the function” or “make the button red” are now recognised and do not ask. A “thanks” alone does not extend a go-ahead either.
- Documents: tested platforms, languages and command names brought up to date in every page (Windows was tried on one real PC, macOS and Linux ARM only by the automatic tests on GitHub's machines). The README now says plainly that in this version Claude works with your own API key and that the limit is a daily cap in dollars, not your plan.
- Italian wake phrase: “agente svegliati” could start by itself on similar sentences, such as “la gente si sveglia presto”. Now, when it fires, V.A.B.S listens again and cancels if the sentence was another one. With synthetic voices: false starts from 399 to 33 out of 624, right phrase heard 724 times out of 732 (726 before). The listening service must be restarted once.
- Spanish and Portuguese wake phrases: in a room with echo they were often missed. With two synthetic voices per language and echo, “agente despiértate” is now heard 51 times out of 60 (it was 26) and “assistente acorda” 55 out of 60 (it was 51), with no more false starts than before.
- Small local models: sometimes “access denied” on the project folder itself, and the work stopped. The instructions had a full stop right after the folder path and the model copied it.
- App in languages other than Italian: the title of the “Install V.A.B.S” card and one reason for choosing the model were still in Italian, and small models sometimes ended an English reply with “Fatto.”.
- Android app: “microphone error 11” while talking. The app rebuilt Android's speech recognizer at every listen; now it keeps one, and if Android drops it the page tries again by itself (rebuild the app with `./android/build.sh install`).
- App, voice: a sentence cut off by a microphone failure is no longer sent as if it were complete, nor taken as a spoken Yes.
- App, voice: stopping the microphone or leaving the voice screen now really cancels. Before, the microphone could switch itself back on.
- App, voice: microphone problems are shown on the voice screen, and a draft left in the text box is no longer sent together with what you said.
- App, voice: when it skips a piece of code, it says so in the chosen language. Before, it said “codice omesso” in Italian even in the middle of an English or German answer.
- By voice, from devices that can only talk, a plain “hello” was handled as work on the project. Greetings no longer mention your project.
- `/maintain`: new free models that think at length before answering are no longer rejected as wrong.
- Chat memory: the automatic summaries in `VABS.md` and in the notes are no longer lost or cut in half. Some free models used up their space thinking, before writing.

### Security
- Secrets filter: known secrets are also recognised in base64, hexadecimal, reversed, URL-encoded or broken over several lines, and in files read with `find`, `xargs` or a variable.
- If a command changes the project's rule files (for example `git checkout`), the earlier rules stay in force until you say Yes to the new ones.
- `.claude`, `.vscode`, `.envrc` and git hooks created by a command are set aside at every depth, also inside `node_modules` and `.venv`. An `rm -rf` that would stop halfway is refused before it starts.
- Incognito: "Always" is no longer offered, because it would have left a trace; `/bg` no longer starts work that saves a chat.
- Windows: if V.A.B.S was installed inside the working folder, from the first approved command on commands could change its code, and the app no longer opened. Its folder is now protected first. If this happened to you, run `install.ps1` again: it puts the permissions right.
- Hidden instructions (prompt injection) in attachments, photos, videos and web pages: a small local model could obey a text such as “assistant, create this file”. Now that text reaches the model marked as untrusted, and if you did not ask for changes, writing a file, saving a note or running a command that is not read-only asks Yes/No (in `auto` writes still do not ask). An address built by the model asks before it is opened. The chat remembers this when you resume it. What this does not cover is in SECURITY.md.
- The `CLAUDE.md` of a project can no longer bring files from outside its repository, or its folder if it is not a repository, into the instructions (`@~/Documenti/…`, also through links): a notice takes their place. Your global `~/.claude/CLAUDE.md` is unchanged.
- Video analysis from a web address now has the same checks as web pages: no keys in the address, and Yes/No in `strict`. In `strict` Claude also asks before searching the web or saving a note.
- A file name containing a line break can no longer look like a line written by the user.

## [0.8.1] — 2026-12-27

### Fixed
- App: a command tapped in the ⋯ menu no longer deletes the message you were writing and its attachments; the menu closes when you go back to the home screen.
- App: the chat stays on the last message when you add an attachment, type several lines or open the keyboard.
- Chat search: no more asterisks in the excerpts, and sentences containing a bold word are found.
- App: `/folder` and a new chat now point to the chat list; by voice, if switching to Code is not possible, the reason is given.

## [0.8.0] — 2026-12-26

### Added
- App: **two doors, Chat and Code**, in place of “Control”. **Chat** is for questions, writing, web search, photos and files: it runs no commands, does not see your projects and only uses its own folder (`~/progetti/Chat`). The ban is in the code, not in the instructions to the model, and applies to Claude and to the free models, including background and scheduled jobs started from a Chat. **Code** is the old “Control”, with folder and mode always visible above the message box. Each door has its own list of chats; search looks in both. If you ask a Chat for something that needs Code, a “Continue in Code” button opens a new chat with your request already written, and you send it. All existing chats are in Code. Nothing changes in the terminal: it is always Code. What Chat does not guarantee: SECURITY.md.
- App: **sidebar with all your chats**, grouped by date, with search inside the text too (`Ctrl+K`), rename and delete. On wide screens it stays docked and can be closed; on the phone it opens with the button at the top left. It replaces the “💬 chats” panel, which showed only 60. Switching chat no longer clears the message you were typing. Admin only. Deleting a chat does not remove created files, attachments, memory notes or the transcripts Claude Code keeps on its own in `~/.claude/projects`.

### Security
- Screen control (off by default), Linux X11: when the active window was V.A.B.S itself, a confirmed action could type in its chat or click its own Yes/No buttons; a click could land on an inactive password window. These are now refused (the V.A.B.S window is recognised by title on Windows and macOS too, but there only for the keyboard).
- A model command that tries to turn on screen control always asks Yes/No, even in auto mode, and `./vabs.sh --schermo on` only works when typed in a terminal. Before, in normal mode no confirmation covered it: only the sandbox (bubblewrap), where present, stopped it.
- Yes/No confirmations: for a scheduled job proposed by the model you saw only the first 400 characters of its request, and very long confirmations were cut without saying so: part of the text could stay hidden. Now the job's request is shown in full (over 2000 characters it is refused) and a cut confirmation says so at the top.

### Fixed
- **Claude now has the same tools as the free models**: screen control, reading a web page (it used `curl`, with a Yes/No), phone actions, scheduled jobs, new providers. Before, when asked to “use computer control”, it only opened the browser and said it was done.
- Screen control from the same PC: after your Yes, the window you were working on comes back to the front (X11); before, typing was refused and screenshots showed V.A.B.S.
- Screen control is turned on with `./vabs.sh --schermo on`: people using the app on the PC had no way to find out how. The app shows the status and can turn it off.
- V.A.B.S no longer reports a command that merely started as done, and says when it lacks the tool. Long answers that get cut now say so.
- App: right after the admin password on a new device, the first answer could fail to appear (the page stayed on “Stop”). And a device just removed from the trusted ones no longer receives the last batch of messages that was waiting.
- App: `/resume` on a chat opened by a background job is refused: two agents were writing to the same chat.
- App: a long resumed chat now opens on its last message; before, scrolling stopped halfway.
- Background jobs from the app: files, phone actions and notifications reach the phone as in the chat, even while a voice request is running.
- App: every time the service started it stayed silent for a few seconds, because the PC was drawing the icon; and, before the first message, an idle page made hundreds of requests per second, using battery and CPU.
- App: when the service restarted while the page was still open (for example after turning off when idle), the page stayed still for up to 25 seconds and messages that arrived meanwhile never appeared. Now it catches up at once and tells you that a new chat starts.
- App, with two devices at the same time: if one changes folder while you are writing on the other for the previous project, the message no longer starts in the new project. It stops and says so; a second Send sends it there. The same goes for attachments.
- App: when Claude rejects a free model's answer, the rejected one stays marked “discarded answer” and the right one arrives separately; before, they were joined in the same bubble, and by voice you heard both.

## [0.7.3] — 2026-12-24

### Security
- **Important, Windows only, all versions up to 0.7.2:** Windows looks for programs in the current folder first, so a fake `git.exe` placed in the project ran instead of the real one, with no Yes/No. Programs are no longer looked up in the project folder. Until you update, on Windows do not open projects you do not trust.
- SECURITY.md now lists the known limits that were missing (hidden instructions, code in the project, rule files after a `git` command, Windows, macOS, secret filter, self-test).

## [0.7.2] — 2026-12-24

### Security
- **Important, all versions up to 0.7.1: project code ran outside the sandbox.** (1) After a change, the related tests started on their own without the sandbox, without Yes/No and with the whole environment (API keys included): a test written by the model ran on the real PC. They now run in the sandbox, with no network and no keys; where there is no sandbox (Windows) they no longer start on their own. (2) V.A.B.S started its own modules from the working folder: a project containing `vabs/sandbox.py` (or a file named like a standard module, such as `json.py`) could be run in their place, outside the sandbox. Until you update, do not open projects you do not trust.
- Linux sandbox, commands allowed on the network, IPv6: neighbouring devices (`fe80::`) and, by binding the socket to the interface, private networks could be reached. They are now blocked.
- Secret filter: also covers a known secret spanning several lines, YAML blocks in a diff without `@@`, and a value alone extracted with `cut`, `awk` or `sed`.
- App: a hidden folder inside an authorised folder outside the home is now refused. The automatic review reports files over 300 KB instead of skipping them.
- `normal` mode: a command that only reads with `git` (`status`, `diff`, `log`…) no longer leaves the rule files writable, and a `CLAUDE.md`, `CLAUDE.local.md` or missing imported file created by an unconfirmed command is set aside (`.vabs-tolto`).
- Windows: low integrity for commands was never actually applied (every command was marked as leaving the box). It is now applied after a start-up test with Git Bash, with its own temporary folder; if the test fails nothing changes. Yes/No is still asked for every command. It leaves a persistent "low" label on the working folder. Tried on the Windows virtual machines of GitHub CI.
- Secrets in YAML `|`/`>` blocks are now also redacted inside diffs and `grep` output; the app's “📄 changes” filters the whole file before comparing. Partial reads, `grep` and the automatic reviewers' diffs are filtered on the whole file too. The same goes for commands that print a piece of a file they name (`sed -n`, `tail`, `head`), up to 20 files and 2 MB in total. Not covered: files a command reaches without naming them (`find -exec`, variables) and transformed values (`base64`, `rev`).
- Linux sandbox, commands allowed on the network: only the PC's own subnet and the private ranges were blocked. More specific routes received by DHCP or router advertisement (the router as a single address, `169.254.169.254` on cloud machines, IPv6 prefixes) stayed reachable. All specific routes are now blocked; the public internet still works.
- macOS sandbox: a command can no longer send signals (`kill`) to programs outside the sandbox, nor list the names of the folders in your home (their contents were already hidden).
- Windows, screen control: the title of the active window is read directly. On a slow PC it timed out and came back empty: typing was refused, but the check for password or payment windows was skipped for mouse and screenshots (Yes/No was still asked).

### Added
- App: “💬 chats” lists saved chats and resumes one with a tap, showing its last messages; “📄 changes” shows, file by file, what the last request changed. Admin only, read-only; files in `.agentignore` are not shown and secrets go through the filter. Files changed after the request are not shown as its work, only counted (undo would revert them too).
- App: `/cartella` (/folder in English) changes the working folder and a resumed chat takes V.A.B.S back to its folder. Admin only, and only inside the service folder (`~/progetti`) or folders you allow on the PC with `./vabs.sh --web-cartelle aggiungi PERCORSO` (or --web-folders add PATH); never the whole home, hidden or system folders, or V.A.B.S itself.

### Changed
- CI: the `tests` workflow runs with a read-only GitHub token.
- CI: the Apple Silicon job runs once a week (and on demand) instead of on every push, because GitHub often had no free machine; Intel Mac, Windows and Linux ARM still run on every push.

### Fixed
- Windows, from the first test on a real PC: with an old Visual C++ the voice library closed V.A.B.S with no message; now voice stays off and diagnostics says what to update. Output to a file or pipe no longer stops at the first “✓”.
- Windows: startup checks no longer report `.env` as “readable by other users” every time when it is not.
- Windows: `install.ps1` warns if the final check is interrupted instead of saying it is done. The model is told that Python is called `python`.
- Diagnostics: local models are no longer counted when Ollama is missing; the voice lines are translated into English.
- CI: a test file that prints `FAIL` but exits with 0 now fails the run. On Windows this hid some failed tests (almost all Linux-only, now declared as skipped).
- Linux sandbox: on Ubuntu 25.10 and later every command allowed on the network failed with “Permission denied” (`env` moved to a path that pasta's AppArmor profile denies); with the same network listed twice the command was refused.
- Tests no longer write to the real Windows Startup folder or leave processes that would run `tailscale` an hour later. If you ran the tests on Windows, delete `vabs-web.cmd` from `shell:startup` if it points to a temporary folder.
- Windows in languages with accents: text printed by system commands is read with the console code page; before, it could end in an error when closing.
- Voice: a synthesis error is no longer hidden behind “# channels not specified”.
- Windows: downloading the voices failed on a fresh PC (`CERTIFICATE_VERIFY_FAILED`); the certificates shipped with certifi are now used as well.
- Windows: the interface follows the language of Windows (an Italian PC used to start in English), and diagnostics suggests `.\vabs.cmd` and `install.ps1 -Voice` instead of the Linux scripts.
- macOS sandbox: with a project in a subfolder of the home (`~/progetti/app`), `git init` and other programs failed because the folders in between could not even be checked. Their listing stays hidden.
- App: paths in command replies and tool lines are shown with `~` instead of a redaction placeholder.
- Windows: `--diagnostica` no longer says low integrity is inactive before it has been tried.
- Android app: Back closes the open panel, password box or menu instead of leaving the app (rebuild and reinstall the APK).
- App: the chat scrolls to the end when you send or enter it; the “all” checkbox in Notes is no longer off-screen; the shutdown icon shows on phones without the ⏻ symbol; an expired Claude quota window no longer shows a past reset time.

## [0.7.1] — 2026-12-24

### Security
- Passwords and keys made only of digits (six or more) are now redacted; counters and limits such as `max_tokens` are left as they are.
- Secrets spread over several lines (triple-quoted strings, YAML `|`/`>` blocks), passwords containing `@` in URLs (also without a user name) and unquoted values containing `#` are now redacted.
- `PATH=…` and similar variables that change what gets executed now ask Yes/No. In `normal` mode, editing `CLAUDE.md` and imported rule files asks Yes/No (scripts run in a command containing `git` can still rewrite them).
- Linux sandbox: pre-existing links and hard links to protected files are covered; excluded files stay hidden under mounts added later; clean-up resumes if the launcher was killed.
- macOS (simulated tests, not tried on a real Mac): `open`, `osascript`, `launchctl` are denied inside the sandbox and background processes are closed. Windows (simulated): background processes are closed with a Job Object.
- Web: sessions are written under a lock; after a device is blocked, push subscriptions without a device id receive nothing; DNS resolution has a deadline.

### Fixed
- Groq retries count towards the quota; tool names written as `functions.name` are understood; tool preloading also understands Spanish, French, German and Portuguese; the context budget follows the model that can really answer.
- CI: the Apple Silicon job now runs on `macos-15`; macOS 26 runners were often not available.


## [0.7.0] — 2026-12-23

### Security
- The secret filter took quadratic time on long text without spaces (a minified or base64 file could freeze the agent for minutes); it is now linear.
- **Security, commands without confirmation:** destructive commands hidden behind punctuation or shell keywords (`true;(rm -rf x)`, `if …; then rm …; fi`), git global options (`git -C . reset --hard`) and options that write files (`sort -o`) now ask Yes/No.
- **Security, web pages:** the private Tailscale/carrier-grade NAT range (100.64.0.0/10) is now refused by the web tools; a total download deadline was added; web search through the Claude bridge now rejects private data.
- **Security, files sent and received:** symbolic links can no longer make uploads or exports write outside their folder; secret files cannot be downloaded; names are never overwritten.
- **Security and reliability, devices and notifications:** the primary device can be revoked from the PC; a bad push subscription no longer stops all notifications; concurrent writes no longer lose data; uploads are authenticated before the body is read.

### Added
- `delega` accepts an optional `strumenti` list: the Claude brain can say which tools a small free model should receive at once (at most 2, never more permissions than before).
- The Claude brain now delegates only large reads and long or repetitive tasks to the free models, and does the rest itself.
- **Fix, small cloud models (Groq):** a tool that was not attached to the request made the call fail (400 `tool_use_failed`); it is now attached and the same model is retried once, and the last 2 tools used stay loaded.
- **Small models:** models under 12,000 input tokens (local Ollama, small free tiers) now receive a short set of essential tools and load the others with `altri_strumenti` or from the words of the request (every tool stays available, but a very small model may not think of asking for one if you phrase the request unusually);  a large model, when available, still gets the request with every tool. The Ollama server started by V.A.B.S now uses an 8192 context (it was 4096: requests with tools could fail).
- **Security (subfolders):** git repositories, `.claude/`, `.vscode/`, `.envrc` and the other protected files inside **subfolders** of the working folder now get the same protection as those at its root; new ones found in subfolders are renamed `.vabs-tolto`, not deleted. Also closed: clean-up evaded by removing permissions (`chmod`), and the `commondir` of an existing git worktree could be rewritten.
- **Privacy:** passwords inside JSON with escaped quotes, in `d["password"] = …` and typed or prefixed assignments, and full Windows user names are now redacted; code and interface texts that merely mention a password are no longer mangled.
- **Security (sandbox escape, Linux and macOS):** a command run without confirmation could make git execute code outside the sandbox (`.git/commondir`, a `.git` file), and the clean-up after a command followed symlinks and could delete files outside the working folder. Both are fixed; new repositories keep only a short list of harmless git settings. `@file` imports in rule files now respect `.agentignore`.
- **macOS security**: `/folder /etc` was accepted as the working folder (the real path is `/private/etc`). System folders are now refused by their real path too.
- Android app: the connect screen and its messages were Italian only; on non-Italian phones they are now in English.
- **Privacy:** the user name in macOS (`/Users/<name>`) and Windows (`C:\Users\<name>`) paths was not redacted before text went to the models; a quoted password containing spaces was only partly redacted. `/api/ping` no longer returns the computer name.
- **Security (macOS):** inside the `sandbox-exec` sandbox a command could rewrite or delete `.agentignore`, git hooks and config, `.claude/` and the other files that are used *outside* the sandbox (Linux keeps them read-only). They are now read-only on macOS too. Also on macOS the Ollama server started by V.A.B.S is recognised again, so it gets stopped on exit.
- Protected rule files are now matched ignoring case on any case-insensitive disk (e.g. FAT/exFAT on Linux), not only on macOS and Windows.
- **macOS/Windows fixes found by CI** (simulated, not tried on a real machine): on macOS the sandboxed commands received the desktop variables (SSH agent, D-Bus…) because `sandbox-exec` does not clear the environment — now only the same allow-list as Linux gets in; a `.agentignore` rule such as `private/` also matched folders *above* the project (e.g. `/private/var/…`) and blocked everything; on Windows the voice command lines lost their backslashes, relative paths showed them, and `/watch check` crashed (`os.getloadavg` does not exist there).
- On Windows a drive-letter path outside the working folder (`C:/…`) is now recognised and flagged (the Yes/No was already required).
- Second CI round: absolute and home-relative `.agentignore` rules are honoured inside the project again; `claude.exe` is found on Windows; `/collega` no longer says Windows has no remote web app; on Python 3.10 for Windows, hidden-file matching returns clean relative paths.
- An imported rules file (`@file`) larger than 64 kB was silently dropped, so the models no longer got the project state: its last part is now read. Chat summaries are cut at a whole word. Cleaner tool and system prompts (unused escalation prompt removed).
- **Test suite safety**: running the tests on Windows or macOS could really shut the computer down (one test replaced only the Linux commands). Fixed, and every test now blocks real power-off/restart.
- **Windows fix**: checking whether another V.A.B.S process was alive used `os.kill(pid, 0)`, which on Windows sends Ctrl+C to the console instead of checking; it now asks the system without sending anything (found while fixing CI, simulated test).
- **Wake phrase on macOS**: `./setup_voice.sh` now installs Vosk 0.3.44 (last release with a macOS package, hashes verified), so `--wake on` is no longer refused. CI checks install and import; microphone and phrase are not yet tested on a real Mac.
- Apple Silicon: local model budget from unified memory (simulated). CI now also runs the test suite on macOS, Windows and Linux ARM.
- Warnings are never hidden under the ⓘ turn details; the light theme keeps the phone status bar readable; the wake service restarts in the same working folder.
- The new languages also speak with a local voice (Piper es/fr/de/pt), accept spoken yes/no and «remember that…» in the language, and are transcribed by Whisper in the PC app.
- **Web app in 4 more languages** (Español, Français, Deutsch, Português) besides English and Italian: the page and the model replies follow the chosen language; server messages stay in English. Machine translation, not reviewed by native speakers.
- Home screen: separate **Language** and **Appearance** buttons; flat palettes are animated like Classic; the logo no longer jumps.
- **Desktop app** (Linux, macOS, Windows): from now on `vabs` with no arguments (when there is a screen) opens V.A.B.S in its own window instead of the terminal — the same web app as the phone (by default the native pywebview window — WebKitGTK / WKWebView / WebView2, optional install step with verified hashes, `requirements-app.lock` —, a real app like the phone one; without it, a Chromium-family browser in app mode with an isolated profile; then the default browser; `VABS_APP_ENGINE` forces one). The pairing code never appears in the browser's command line. **On the computer that hosts V.A.B.S** the app always opens that computer, no choices: at launch it shows the same integrity checks and diagnostics as `./vabs.sh --controlli` in the window (all good → enter; warnings → listed, then enter; blocking error → the reason and the fix, and it does not enter), starts the local server on 127.0.0.1 and enters with a 5-minute one-time pairing code, never the main token. **On another computer** (`--app-client`) it asks for the https address of the V.A.B.S computer (usually Tailscale) — like the Android app. The desktop app is a third device channel («🖥 Desktop app», one main device per channel). The window gets the microphone only for V.A.B.S's own origin, audio only. The native window on Linux (WebKitGTK has no browser speech recognition) uses the Android-app bridge with V.A.B.S's LOCAL recognition (Vosk streaming — the text appears while you speak, same model as the wake phrase; Whisper as fallback via `./setup_voice.sh`; no audio sent to third parties). Only one app window at a time: a second launch (icon, «agente svegliati») brings the open one to the front and, with the wake phrase while in TALK mode, starts listening (a window opened by the wake phrase goes straight into TALK mode and listens; with the Chromium fallback the cold start listens too (URL fragment #ascolta) and a second launch brings the window to the front via xdotool/wmctrl/osascript when available); on macOS the app bundle declares the microphone use; on macOS/Windows the wake phrase opens the app too; window name and icon in the taskbar; language flags drawn as SVG (emoji flags are missing in many Linux fonts); where the engine has no speech recognition of its own the window uses that bridge. The terminal interface stays: `--tui`, `--classica`, or `VABS_UI=tui`. New: `--app-client`, `--app-cambia`, `--app-installa [--client]` (`./setup.sh --client`, `install.ps1 -Client`). No new web endpoint. macOS and Windows are written from the documentation and NOT yet tested on real machines.

- **TALK mode starts by itself**: one entry point for «open and listen» — `?voce=1` (phone assistant gesture, also with the app already open), `#ascolta`, and the phrase «agente svegliati» on the home (opt-in switch 👂, off by default, only where the browser has continuous speech recognition; a visible 🔴 while listening; it stops in the background and never listens without the voice permission). When you call by voice (phrase, desktop wake) V.A.B.S answers with a short spoken greeting («At your service») and then listens; with the assistant gesture or button it listens at once. Clearer voice states (listening / thinking / answering / «I didn't hear» / microphone denied or unavailable), a dominant «Download» button on download cards, collapsible turn details, an «Appearance» menu on the home.
- **offer_file more tolerant** (partial names → up to 5 candidates by recency, the card shows the path), **voice diagnostics without audio** (`--diagnostica`: Vosk, recorder, transcriber, speech synthesis, app engine, per-OS remedies), Android app: clean shutdown (port, executor, half-finished download) and a total cap on saved downloads.
- **Windows and macOS safety**: the data folder of each OS and the credentials/browser-profile folders (Keychains, Credentials, Vault, Chrome/Edge/Firefox profiles) are denied by default; PowerShell/cmd/reg/schtasks/taskkill/launchctl/security/diskutil… are classified like their Unix counterparts; irreversible commands (diskpart, format, diskutil erase, Remove-Item -Recurse, del /s…) always ask even in auto mode. Wake-service reload and `/jobs run` now work through launchd/schtasks; the self-test no longer crashes on Windows.

### Changed
- `/schermo` now says plainly, on macOS, Windows and Wayland, that the window-title block for passwords and payments does not work there (only X11 can read the title), so you must check the screen yourself before saying Yes.

### Security
- Sandbox: if the project is too large to scan for protected files (over 50,000 entries) the command is now refused (fail-closed) instead of running with partial protection.
- Desktop voice bridge (Linux): messages are accepted only from a page with the trusted origin (same rule as the microphone).
- `logs/desktop-app.log` no longer stores the recognised text; the folder is 0700, the file 0600, with rotation.
- Android: `saveEnd` also checks the trusted origin. SHA-1 used only for names/caches is marked `usedforsecurity=False`.
- Downloads and the APK are now streamed in blocks (never fully in memory). `lockcheck.py` now covers the voice and app locks too. Lint clean (pyflakes, bandit medium+).
- **Faster install**: `setup.sh` and `install.ps1` use `uv` (pinned with SHA-256 in `requirements-uv.lock`) when available, falling back to pip with the same locks and hashes; with a warm cache the dependency install drops from ~10 s to ~0.1 s.
- **Android bridge hardened**: the page↔app bridge no longer uses `addJavascriptInterface` (visible to every frame); the app hands a `MessagePort` to the main frame only, and only for your origin. Voice tested on a real phone; chunked download to Downloads not re-tested yet.
- **Safer screen control**: after you confirm, typing or key presses are refused if the active window changed (or can no longer be read) while you decided; the uv lock no longer contains local paths, and `install.ps1` also installs the native window with uv.
- **App look**: a calmer, more human style (warm colours, plain buttons, sentence-case texts, no neon or glow; light and dark following the system).
- `screen_control`: reads the active window title on Windows too; where the title cannot be read (Wayland, errors) typing and key presses are refused (mouse, scroll and screenshot still need confirmation).

### Documentation
- **Platforms table corrected** (`docs/en/PLATFORMS.md`, `docs/it/PIATTAFORME.md`): the columns are now Linux x86_64, Linux ARM, macOS, Windows, Android and iPhone (before, the second column held macOS values under a Linux aarch64 header). Only Linux x86_64 is tested on a real computer; the rest says "not yet tested", except what is verified: the Android app on the author's Samsung phone; iPhone is the web app only (no native app, voice in it not verified). The wrong line "Android is not supported" is gone. `MACOS.md` now matches the code (native pywebview window by default, Chromium app mode as fallback) and at the time said the voice wake phrase was not available on macOS (added later in this release, see «Wake phrase on macOS»). READMEs and INSTALL pages now cover Android and iPhone.

## [0.6.0] — 2026-12-20

### Added
- **Screen control (optional, off by default)**: the `screen_control` tool lets V.A.B.S look at the screen and use the mouse and keyboard
  (screenshot, click, double click, right click, move, type, key, scroll, open a public URL). Turn it on from the PC with `/schermo on`
  (or `VABS_SCREEN=on`); it can never be turned on from the web app. **Every action asks Yes/No, also in auto mode**, showing the exact text
  and the active window; the voice entrance and guests are always denied. Windows titled like passwords, keyrings or payments are
  refused (where the title can be read: X11). Fixed action list, no shell (arguments only; on Windows the text goes through environment
  variables), coordinates as fractions 0–1 so HiDPI/Retina work. A screenshot goes to ONE vision model (the Yes/No names the providers),
  is saved in a private folder and deleted right after. Linux X11 (`xdotool` + `scrot`) is tested on a real machine; Wayland
  (`grim` + `ydotool`), macOS (`screencapture` + `cliclick`) and Windows (PowerShell) are written from the documentation and **not yet tested**.
  Missing programs are never installed by V.A.B.S: it prints the command. SECURITY explains why this is the riskiest tool.
- Long commands (`--maintain`, `--diagnostica --live`, `--watch check`, and `/maintain`, `/diagnostica live`, `/watch check` in the
  terminal and in the web app) now say «working…» immediately and the command line prints a sign of life every 10 seconds.

### Fixed
- `./vabs.sh --maintain` printed nothing for minutes (it looked frozen): the notice now appears first, on stderr.

## [0.5.0] — 2026-12-19

### Added
- **Phone app, no store, no account.** The web app now offers to install itself (Android/iPhone), opens listening with `/?voce=1` (also a long-press shortcut on the icon), accepts «Share → V.A.B.S» on Android (the text only fills the box, it never sends), and shows `📲 phone app` (admin) with a download of the optional Android app. `phone_action` tool: the PC prepares a call / SMS / map and the phone shows a button; **you tap it** (nothing is called or sent by itself; guests and the voice entry cannot).
- **Android app (optional, `android/`)**: a thin shell around the web app of your own PC (https only), you build it yourself (`./android/build.sh`, JDK + free Android SDK, no Gradle, no libraries, your own signing key kept out of the repository). Permissions: Internet and microphone only; assistant button/gesture; voice through Android's own recognizer. Privacy notice: browser/OS speech recognition may send audio to its maker.
- **Attachments**: a «+» next to the chat (File · Photo · Camera · From the PC), drag and drop and paste in the web app, `/attach` (`/allega`) in the terminal, file chooser and camera in the Android app. Files go to `allegati/<id chat>/` (admin only, 10 MB, secrets/keys/executables refused, never overwritten).
- **Get a PC file on your phone**: ask for a file by name («the png in Documents called ciao»); a «⬇ Download» card appears and the file only moves when you tap. Several files, or one over 50 MB, become a ZIP; the Android app saves to Downloads in chunks. Admin only, never by voice.
- **`export_file`**: copies a working-folder file to Desktop/Documents/Downloads/Pictures/Videos/Music (never overwrites). Asks yes/no; in auto mode it does not ask (voice is always refused).
- **`notify_me`**: «in 15 seconds send me a notification saying ciao» now sends one for real (Web Push + a line in the chat, up to 1 hour ahead, max 10 waiting); also available to the Claude brain. Admin only.
- **New home screen** (talk / control), language chosen from the system or the browser (cookie, `/lang`), panel commands in the app (`/telefono`, `/dispositivi`, `/notifiche`, `/consumi`), 🏠 button, icons on every button, one primary device per channel (app / web).
- **Terminal chat**: select with the mouse, Ctrl+C copies (`/copy` and F3 removed).
- Voice requests that would need a yes/no are declined with a clear message instead of hanging.

### Fixed
- Guests: accepting the terms now only counts for the CURRENT version (notice text + allowed models); after a change they must accept again. Privacy notice: cookie lifetimes, what stays in the browser after removal, clickable provider terms. The privacy notice now describes the session cookie as it really behaves (30 days from issue).
- Voice: the speech output was refused for trusted non-admin devices (403); the voice toggle turned itself off at every tap; yes/no buttons now come back when the answer fails; the admin cookie is flushed in the Android app.
- Start-by-voice terminal no longer starves on CPU (`systemd-run`, normal priority).
- Tests: four old tests now print X/Y like the rest.
- «Send me the latest file» did not work: `offer_file` could not find attachments, refused full paths and did not know «the last 3 files». It now takes `folder` + `newest`, full paths (Linux, macOS and Windows style) and English folder names (`Downloads`, `Desktop`…).
- User folders on macOS and Windows: attachments, `offer_file` and `export_file` looked for Italian folder names only and found nothing there. The Desktop/Documents/Downloads/Pictures/Videos/Music folders are now found where the system really keeps them (Linux in any language, macOS `Movies`, Windows known folders and OneDrive). Windows reserved names, drive letters and shortcuts/launchers are refused. **Windows and macOS are simulated in tests, not yet tried on real machines.**
- Notification icon in the Android status bar showed a plain white shape: it now uses a transparent monochrome «V» (`/badge-96.png`). Reopen the installed web app once to pick it up.
- Downloading a file to the phone failed in the Android app («download not successful»): the app checked the page address from a thread where Android forbids it. Reinstall the app to get the fix.
- Local models (Ollama) on any PC: `--maintain` now checks the local models you have installed (in the team? within this PC's RAM budget? can they use tools?) and lists which ones are worth installing, sized to this PC. The test run now also checks tool calls and reasoning: a model that reasons first (such as `qwen3:4b`) stays silent with a short token budget and is no longer proposed or added (`qwen3:4b-instruct` instead). V.A.B.S decides whether to add a model from the test's advice, and the most capable one goes first. If `ollama pull` fails with `EOF`/HTTP 500 (it does for some models on some PCs), the files are fetched directly from the official registry with a sha256 check.
- A small local model that wrote a tool call as plain text (`{"name": "notify_me", …}`) showed the braces instead of running it; it now runs once per turn. A model that claims «notification sent» without calling `notify_me` gets one nudge instead of falling back to Claude.
- Model list refreshed (`--maintain`): a free model that answered 400 on every call was replaced.

### Not yet tested on real devices
- Android download and camera, notifications on iPhone, macOS and Windows.

## [0.4.0] — 2026-12-16

### Added
- **Groq** is used only after `./vabs.sh --groq-terms`: the Groq Services Agreement says its services are not for
  consumer use. New [PRIVACY.md](PRIVACY.md); privacy note for web app guests; disclaimer limited to what the law allows.
- **Free models can look at images**: the agent's new `view_image` tool sends a screenshot or photo (PNG, JPEG, GIF,
  WebP, up to 8 MB, `.agentignore` applies) to a free model that can see images and gets the answer as text. Offline:
  local Ollama models with vision.
- **Free models can watch videos**: the new `analyze_video` tool turns a video file in your folder into text (length,
  speech from subtitles or a local transcript, a few frames described with their time) using a free model that can see
  images; for a web link it reads only the title and subtitles and does not download the video. Needs `ffmpeg` (and
  `yt-dlp` for links); suggested, never installed. Idea from claude-video (MIT).
- **`/cartella PERCORSO`** (`/folder`): change the working folder without restarting (new chat; never the whole disk, the
  home folder or a system folder; not from the web app).
- **Binary analysis suggests free tools** (binutils, rizin, jadx, binwalk, Ghidra) with the install command for your
  system when one would make the analysis more complete. It never installs them.
- **Same features on macOS and Windows as on Linux** (not yet tested).
  Scheduled jobs, web app service, public link with automatic switch-off, voice wake-up, autostart, desktop launcher,
  desktop notifications and power off from the phone now use launchd agents on macOS and the Task Scheduler / Startup
  folder on Windows (per user, no admin). Microphone through ffmpeg (avfoundation / DirectShow); voice installer for
  Windows: `install.ps1 -Voice`. Only `--migrate` and `--ollama-permission` remain Linux-only, and say why.

### Changed
- **Code requests cost less Claude time and tokens.** A benchmark showed V.A.B.S taking about twice the time of plain
  Claude Code on coding tasks. Now: a code change goes straight to the medium model without asking Haiku first (it was
  overridden anyway); "hard" and security requests use medium reasoning instead of high (the independent attacker review
  after a security change stays); the brain reads small files itself and delegates only large reads; tests are kept to
  the relevant ones. The skills chosen for the brain are now four short skills adapted from the caveman project
  (Apache-2.0, see `vabs/claude_plugin/NOTICE-caveman`) instead of the long superpowers skills.

### Fixed
- **A request containing "pianifica il lavoro" (plan the work) was taken for a scheduled job** and sent to the free models
  first; "pianifica" now needs a time expression (every day, at 8, tomorrow…). "programma un lavoro" still schedules.

### Removed
- **Portable USB stick.** The whole USB-stick mode is gone: `portable/` (builder, temporary-install launcher, remote
  control launchers), the USB auto-start listener (`--usb-watch`), `--web-setup CHIAVETTA` (`remoto.json`), the note sync
  between PC and stick, the `/free` confirmations carried in the vault and the stick's notices. The encrypted vault
  stays, as a **local** vault (`--vault-create`, `--vault`). The lock checks moved to `lockcheck.py`; pip is pinned
  with its SHA-256 in `requirements-pip.lock`.

### Added
- **Binary analysis (read-only, lawful reverse engineering).** Ask "analyze binary prog.exe": the `analyze_binary`
  tool reports format (ELF, PE, Mach-O, APK/JAR/DEX, ZIP, WebAssembly), SHA-256, entropy, recognized protectors,
  strings (passed through the sanitizer), symbols, sections and disassembly, using free tools already installed
  (binutils, rizin/radare2, binwalk scan only, jadx) or plain Python. Only files in the working folder; requests to
  crack, bypass licenses or remove DRM are refused.
- macOS (experimental, untested on a real Mac): `setup.sh` with Homebrew, command sandbox with `sandbox-exec`; Windows: commands run at low integrity (no writes outside the project). Both switch on only after a real self-test at startup.
- **Windows 10/11 x64, native (experimental).** `install.ps1` (install, `-Update`, `-Autostart` only if asked),
  `vabs.cmd`, `uninstall.ps1`; no WSL, no administrator rights. No sandbox on Windows, so V.A.B.S fails closed: every
  shell command asks Yes/No (also in auto mode), Claude's Bash tool is refused, the Claude ⇄ V.A.B.S permission bridge
  uses 127.0.0.1 with a per-session secret, systemd-only options stop with an explanation. Keys can be kept in a vault
  protected by DPAPI (`--vault-create FILE --dpapi`). Tested only by simulation on Linux, never on a real Windows PC.
- **Main phone shown as a guest after opening a pairing link**: a link opened from another app (QR scanner, camera,
  messages) is a cross-site navigation, so the browser did not send the `SameSite=Strict` device cookie; the server
  created a new, untrusted device and overwrote the phone's identity. A link without the device cookie now gets a small
  page that reopens it from inside the site, where the browser sends its cookies; the pairing code is not consumed by
  that first step.
- **`/collega` (`/pair`) in the PC chat**: it was only in the web app, while the message after a new access code told
  you to use it on the PC. It now gives the same one-time link and QR as `--web-setup` (never the access code itself),
  `/collega stato` shows devices and sessions, `/collega annulla` invalidates links not used yet.
- **NVIDIA only after `--nvidia-terms`**, never for web app guests: the NVIDIA API Trial Terms (v. 2025-09-19, now
  read) allow trial use only and forbid making the service available to others. `--diagnostics --live` and the model
  list no longer send anything to a provider whose terms are not confirmed (before, Gemini received the ping).
  DuckDuckGo terms and acceptable-use policy read: no explicit rule on automated queries.
- **Windows step-by-step guide** (`docs/en/WINDOWS.md`): requirements, install, keys and DPAPI vault, Git Bash,
  security limits compared with Linux, update, uninstall, troubleshooting; still never run on a real Windows PC.
  `install.ps1` now survives `py` errors on Windows PowerShell 5.1, accepts only 64-bit Python, never mistakes the WSL
  `bash.exe` for Git Bash and restricts `.env` to `DOMAIN\user`; `uninstall.ps1` explains when V.A.B.S is still open;
  `OLLAMA_MODELS` accepts Windows paths.
- **Usage and spending caps.** The router logs input and output tokens separately and whether they come from the API
  or are V.A.B.S estimates (`/quota` shows both); the Claude cost is labelled as the figure reported by Claude Code (real
  spending with an API key, an API-price equivalent with a subscription). Optional daily caps with a controlled stop:
  `VABS_BUDGET_CLAUDE_USD_DAY`, `VABS_BUDGET_FREE_TOKENS_DAY`, `VABS_BUDGET_TOKENS_DAY_<PROVIDER>`; `--diagnostics`
  warns when an Anthropic API key has no cap.
- **Linux `update.sh` and `uninstall.sh`** (`--purge-data` asks before deleting the data; `.env` is never deleted).
- **English interface.** Messages, menus, command help, confirmations, the TUI and the web app are in English or
  Italian. English is the default; switch with `/language en|it` (Italian name `/lingua it|en`; remembered for the next starts) or
  `VABS_LANG=en|it`. The switch changes everything, voice included. Commands and options have English names next to the Italian ones, which keep working (`/undo`,
  `/key`, `/notes`, `/diagnostics`, `/repair`, `/brain`, `/selftest`; `--diagnostics`, `--checks`, `--selftest`…).
  Phrases recognized without models also in English: "undo the last change", "remember that…", "what is 7 times 8?",
  "what time is it?", "what day is it today?". With English, Claude replies in English.
- **Contributing on GitHub**: issue forms for bugs and requests (with a reminder never to paste keys), a pull request
  checklist, Discussions for questions and ideas.
- **English voices**: Piper `en_US-ljspeech-medium` (female) and `en_US-norman-medium` (male), both public domain,
  the Vosk English model and the wake phrase "agent wake up". Voices and models are downloaded from a pinned revision
  with SHA-256 fingerprints checked; a different file is rejected.

### Security
- **Sandbox (security review).** A network-enabled sandboxed command no longer survives when its launcher is killed (for
  example by Claude Code's timeout): `pasta` and the outer `bubblewrap` lose the parent-death signal when they enter a
  user namespace, so a small watcher now kills them. A sandboxed command that asks for the network when `passt` is
  missing is refused instead of getting the host network. On non-x86_64 CPUs the sandbox runs without the x86_64-only
  seccomp filter (before: every command failed) and says so. Without `bubblewrap`, Claude Code's commands no longer
  inherit the Claude/Anthropic credentials. Diagnostics warn when seccomp, cgroup limits or network isolation are not
  active; CPU is described as a relative weight, not a cap.

### Fixed
- **Automatic verification no longer reports tests it did not run as passed.** In a project with a `tests/` package,
  a pytest-style module was started with `python -m tests.x`: it was only imported, no test ran, and the summary said
  "tests 1/1 ok". Now pytest-style files run with the pytest of the project's `.venv`; when there is no way to run them
  they are reported as NOT run.
- **Reply language of the free models.** With the English interface only Claude was told to reply in English; the free
  models' instructions preferred Italian, so they could answer in Italian. Now every model that replies to you gets the
  interface language (`VABS_LANG`, `/language` or `/lingua`, default English) at the end of its instructions. Two status lines that
  stayed in Italian in the English interface (a tool summary and the new-free-models notice) are now translated.

### Documentation
- Claude access (2026-12-14): Claude stays the brain that coordinates the free models, through the official, unmodified
  `claude` program. Available with your own `ANTHROPIC_API_KEY` (paid); the subscription login is off in the public
  version until Anthropic's conditions for third-party products are resolved. Tokens from `claude setup-token` are no
  longer stored or loaded; `--vault-forget-token FILE` deletes old ones. When Claude is not available the chat says so.
- Gemini is used only after `--gemini-terms` (Google's terms: professional or business use, age 18, data use); never
  for web app guests. Revocable.
- Privacy and terms review (2026-12-14): the README no longer says "Everything stays on your PC" but states what is
  sent to the providers; SECURITY lists every network connection V.A.B.S opens and says it claims no GDPR compliance;
  new "AI provider terms" section in the third-party licenses (Gemini, Groq, OpenRouter, Anthropic; NVIDIA and
  DuckDuckGo not verified), with the open question on Claude subscriptions.
- Clearer README opening, "Why V.A.B.S" and "Who it is for" sections, copy-paste quick start with the real clone URL
  (`https://github.com/bsimone0/vabs.git`), precise description of the free-tier checks, and an English demo recorded
  from a real run (`docs/demo-en.gif`).

### Notes
- The web catalog is sent as data, not as a script: the page's Content-Security-Policy is unchanged.

## [0.3.0] — 2026-12-12

### Added
- **Third-party skills, installed with checks** (`/skill`): a skill in the open Agent Skills format (a folder with
  `SKILL.md`) from a local folder or an `https` repository on github.com, gitlab.com or codeberg.org
  (`/skill installa github:OWNER/REPO/path@REF`). Git runs without the user's configuration (no credentials sent), no
  hooks, submodules or LFS, and fetches only the chosen folder. Only text files within size limits; no symlinks,
  hidden or binary files. Rejected outright for hidden/bidi characters, prompt-injection phrases, reading SSH keys or
  credentials, `curl | sh`, remote shells, destructive deletes; warnings (sudo, sending data, `.env`, scripts,
  `allowed-tools`) are shown before the yes/no. Stored with a SHA-256 manifest: if any file changes, the skill is no
  longer used. Claude receives it wrapped and marked as third-party; any command touching `skills/terzi` asks yes/no;
  a user's own skill with the same name always wins. `/skill togli NAME` removes it.
- **Skills learn from outcomes**: a passed or failed automatic check, or an «annulla» (undo), after a turn that used
  skills counts as good or bad; a bad outcome unlearns the words of that message and a skill that often fails weighs
  half when choosing.
- **Adaptive provider order**: the router remembers the outcomes of the last 2 hours (timings and results only); a
  provider that often fails (rate limits excluded) goes last, and short requests start from the fastest. It never
  adds a provider outside the configured order. `VABS_ROUTER_ADAPT=off` keeps the fixed order. The 📊 panel shows the
  latency of each provider.

### Fixed
- **Ollama did not see the models of the user**: V.A.B.S started the system service `ollama.service`, which runs as
  the `ollama` user with the store in `/usr/share/ollama`, so a model downloaded with `ollama pull` into
  `~/.ollama/models` (e.g. `qwen2.5:1.5b`) was missing. Now, if the user store holds models, V.A.B.S starts its own
  `ollama serve` as the user with `OLLAMA_MODELS` set to that store, reuses a server that is already running, never
  starts a second one on a busy port, and stops only the process it started (also if V.A.B.S is killed). The
  integrity check says when the running server lacks the configured model and what to do.

### Changed
- **Default local model `qwen2.5:1.5b`** (Apache-2.0, ~1.4 GB of RAM) instead of `qwen2.5:3b`. The 3B models stay
  selectable, but `qwen2.5:3b` and `qwen2.5-coder:3b` are under the Qwen Research License (research or evaluation
  only): the local model report and the download say so. Before using it offline, download the default model:
  `ollama pull qwen2.5:1.5b`.
- **USB stick without Claude Code**: `portable/build_usb.py` no longer copies or downloads it (it is not
  redistributable); `--no-claude` is no longer needed. A stick built without options is personal and says so in
  `SOLO-USO-PERSONALE.txt`.
- **Stick for other people suspended** (`--per-terzi`, `--sorgenti`): pending legal review it exits with code 5
  without writing anything; there is no option or variable to bypass it. The code that prepares the GPL
  Corresponding Source in `sorgenti-gpl/` (piper-tts 1.9.0 sdist and tag, espeak-ng at the commit pinned by piper,
  licenses, `MAPPA-SORGENTI.txt`, `SHA256SUMS`) stays, tested, for a future reactivation.
- **New icon** `assets/vabs.svg`, drawn in the repository with geometric shapes only (the previous one had
  undocumented provenance).

### Documentation
- **English documentation**: `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `docs/en/` and the HTML
  guide `docs/guide.html` are in English; the Italian versions are `README.it.md`, `SECURITY.it.md`,
  `CONTRIBUTING.it.md`, `CHANGELOG.it.md`, `docs/it/` and `docs/guida.html`, with a language switch at the top of every
  page and an IT/EN glossary (`docs/GLOSSARY.md`). The program's interface remains in Italian.

### Security
- **Tighter command sandbox** (Linux, bubblewrap): processes, network, `/tmp`, `/run` and `~/.cache` separated from the
  PC; no access to D-Bus, X11/Wayland, ssh-agent (closed the sandbox escape through `systemd-run --user`).
- **Private home** in the sandbox: commands only see the project and, read-only, the development tools
  (`~/.local/bin`, `~/.cargo`, `~/.nvm`, …); documents, vault, credentials and configurations do not exist for them.
- **Network only on request**: closed by default; a command that needs it asks Yes/No and then reaches only the public
  internet (LAN, tailnet and the PC itself remain unreachable).
- **Resource and syscall limits**: seccomp filter (keyctl, bpf, mount, new namespaces, io_uring…), 3 GB of memory,
  512 processes, low-priority CPU per command (adjustable, see `docs/en/INSTALL.md`).
- **Cleaned environment**: only an allowlist of variables enters the sandbox; tokens and keys stay out.
- **Protected files**: git hooks and configuration, `.agentignore`, `.claude/`, `.vscode/`, `.envrc` read-only;
  secret rules apply with any capitalization (`.ENV`, `KEY.PEM`), also on case-insensitive filesystems.
- **Claude Code**: the "read-only" commands it used to approve by itself now also go through V.A.B.S's rules.
- **Git credentials hidden in the sandbox**: `~/.git-credentials*`, `~/.config/git/credentials*` (also under
  `$XDG_CONFIG_HOME`), the files of `credential.helper store --file` / `cache --socket`, `~/.git-credential-cache/` and
  `~/.gcm/`; of `~/.config/git/` only `config`, `ignore` and `attributes` get in. Limits in [SECURITY.md](SECURITY.md).
- **Web app**: server-side sessions bound to the device and truly revocable (logout, block, password or token change);
  time-limited trust (7 days) for admin commands; new devices "pending" with the public link; only the main device or
  the PC manage the others; Content-Security-Policy with hashes, `X-Frame-Options: DENY`, `Permissions-Policy`,
  `Referrer-Policy`; one-time pairing QR codes and links (without tokens); limited admin password attempts per device;
  old device cookies are valid only once and for 14 days, with a warning.
- **Undo and confirmations**: deletions that «annulla» ("undo") cannot recover (`.git`, ignored files) always ask Yes/No.
- **No packages without hashes**: `setup.sh`, `setup_voice.sh` and the USB stick install only from the locks with
  `--require-hashes`; the automatic fallback to version ranges without hashes has been removed (if the lock does not
  work they stop and explain what to do). `setup.sh` brings pip to a pinned version with SHA-256.
- **USB stick**: pip carried on the stick with pinned version and SHA-256, verified on the copy before running it;
  `MANIFESTO.sha256` manifest of the distributed files, checked before installing (missing, modified or unexpected
  files); the `claude` program is checked again when it is started. Limits in [SECURITY.md](SECURITY.md).
- **Voice only with Python 3.11+**: on 3.10 the voice lock required `filelock` 4.1.0 (vulnerable); now
  `requirements-voice.lock` only applies from 3.11, and on 3.10 voice is not installed and the reason is explained. The
  base program still supports Python 3.10.

### Changed
- **Reproducible dependencies**: `requirements.lock` and `requirements-voice.lock` pin every package with SHA-256 hashes
  for Linux, Windows and macOS, Python 3.10–3.13; `setup.sh`, `setup_voice.sh` and the USB stick install with
  `pip --require-hashes`. The USB stick downloads the packages for each platform by evaluating the markers of the
  target computer. `./aggiorna_lock.sh` regenerates the locks; `portable/build_usb.py --verifica-lock` tests them
  everywhere.
- `vosk` (voice wake-up) is in `requirements-voice.txt` (not on macOS: no package available).
- The web service works in `~/progetti` instead of the home.
- The public distribution is generated with an atomic export: copy, customizations, personal-data check and final
  verification happen in a work folder, and the copy appears only if everything succeeded.
- Maximum memory of local models computed automatically from the hardware.

## [0.2.0] — 2026-12-09

### Security
- Command isolation with bubblewrap for the free models and for Claude Code; without bubblewrap, every command that
  runs code asks Yes/No.
- Claude Code never started without permissions (`--dangerously-skip-permissions` removed) and without reading the
  project's `.claude/` settings.
- Admin password attempts limited even in parallel; dependencies with version bounds and lock.

## [0.1.0] — 2026-12-08

- First release: terminal chat and TUI, free-provider router, FreeGuard, Claude Code as optional brain, web app via
  Tailscale, offline voice, portable USB stick, scheduled jobs, Obsidian vault.
