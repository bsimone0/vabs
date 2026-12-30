# Privacy

**Language:** English · [Italiano](PRIVACY.it.md) · [中文](PRIVACY.zh.md) · [हिन्दी](PRIVACY.hi.md) · [Español](PRIVACY.es.md) · [العربية](PRIVACY.ar.md)

V.A.B.S is a program that **you** install and run on **your** computer. The authors run no server and receive no data:
no telemetry, no accounts, no analytics. This page explains who decides about the data and where it goes. It is
information, not legal advice; V.A.B.S does not claim compliance with the GDPR or any other law.

## Who decides about the data

- **You, the owner of the PC**, decide which providers to use, which folders the agent can read and who can use the web
  app. For the data you process with V.A.B.S you are the one who must have a reason to process it (for example under
  the GDPR, if it is other people's personal data).
- **The AI providers** you connect (OpenRouter, Groq, Gemini, NVIDIA and, only if you add their key, Cerebras, Mistral, OpenAI, xAI, DeepSeek or Anthropic) process what V.A.B.S sends them under their own
  terms and privacy policies, with **your** API key. Read them before sending personal or confidential data.
- **The authors of V.A.B.S** never see your data.

## What leaves the PC

| Data | Where it goes | When |
|---|---|---|
| Chat messages and the pieces of files the agent reads | the AI provider chosen for that request | every request to a cloud model |
| The same messages and pieces of files, if you connected your ChatGPT subscription | OpenAI, under your ChatGPT account's terms and data settings | the requests V.A.B.S gives to ChatGPT |
| Images you ask it to look at (`view_image`) | one free provider with vision | only when you ask |
| Web searches and public pages the agent reads | DuckDuckGo (or the SearXNG you set) and the sites opened; they see the PC's IP address and the search text, which may contain parts of your message | only for web searches / page reads (also for guests); in the app the “Web” button turns them off for you (“Never”) or searches with the words of each message you type (“Always”) |
| The texts of the app's buttons, to translate (none of your data) | one free text provider | only when you add a language |
| Your card (Settings → Memory), if you write one | the model that answers you | at every new chat; never guests or incognito |
| Question and answer, for the second opinion | one more free text provider | only if you turn it on (Settings → Models), when Claude is off |
| Everything | nowhere | with local Ollama models (offline) |

Keys and sensitive data that V.A.B.S recognizes are masked before sending; images cannot be masked. `.agentignore`
keeps files out of reach. Groq, Gemini and NVIDIA are used only after you confirm their terms (`./vabs.sh --groq-terms`,
`--gemini-terms`, `--nvidia-terms`); the confirmation is yours and can be revoked.

## What stays on the PC

- Keys: `.env` (permissions 600) or the encrypted vault. When you add a key, V.A.B.S tests it only with the provider it belongs to; if it is not sure, it asks you first. What you chose (free or paid, on or off, cap) is in `collegamenti.json` in the data folder, without keys. The ChatGPT permission, if you connected it: `chatgpt.json` in V.A.B.S's data folder (permissions 600, not encrypted, left out of the daily backups); `./vabs.sh --chatgpt logout` revokes and deletes it.
- Chats, settings, devices of the web app: `~/.local/share/vabs/` (Windows: `%LOCALAPPDATA%\vabs`).
- Logs: `logs/` in the project folder. Notes: `~/vabs-vault`. Project memory: `VABS.md` in the working folder.
- Chat memory (on by default, Settings → Memory): the free models receive the text of a finished chat to sum it up, and the model that answers you may receive those summaries and excerpts of earlier chats of the same kind and folder. Keys and passwords that are recognized are removed first. Off = none of this. Deleting a chat also deletes its summary, not the notes you asked for; summaries of chats deleted before this version stay until you erase them in Settings → Memory. The last 7 daily backups in the data folder still contain chats and summaries.

To delete everything, remove these folders and files.

## Guests of the web app

If you let other people use the web app from their phone, you are the one offering them the service:

- tell them that their messages go to the AI providers you chose and that guest chats stay only in the program's memory (lost on restart or when closed: not saved to disk), while only device data (name, type, user-agent, first/last access dates in `devices.json`) is kept on disk;
- guests never use Gemini, NVIDIA, Gemma or local Ollama models (the providers' terms and the models' licences), never see the PC's files and stay in a separate chat;
- the app tells them they are talking to an AI assistant (not a person) and shows a short privacy note when they enter;
- OpenRouter and Groq are for adults and require whoever integrates the APIs to make users comply with the service and per-model terms: before writing, a guest must declare to be at least 18 and accept the terms (mandatory checkbox, enforced by the server, stored only as a date; no date of birth and no document check: it is a self-declaration) and can read `/privacy.html`;
- guests use ONLY models from a list of exact IDs (built in: `openai/gpt-oss-120b` and `openai/gpt-oss-20b` on Groq). OpenRouter has no built-in guest models: to enable it put `VABS_GUEST_MODELS=id1,id2` in `.env` with models whose terms you checked;
- to delete a guest's data, remove the device from the app: it stops any running work and immediately erases its chat and events from memory and removes its empty folder.

## Responsibility

Offering the web app to other people is the choice of whoever runs the PC. The notice guests see is the app's `/privacy.html` page, ready to use as a generic base. If you offer the app to third parties, copy `vabs/web_static/privacy.html` to `~/.local/share/vabs/privacy.html` (Windows: `%LOCALAPPDATA%\vabs`) and complete it with your controller details, legal basis, retention and transfers: that file takes precedence and never ends up in the repository. V.A.B.S is provided "as is" (GPL-3.0, §15-16) and this text is neither legal advice nor a guarantee of GDPR or AI Act compliance: if you do not want this responsibility, do not share the app's link with others. Guests must accept again whenever the notice text or the allowed-model list changes (detected automatically); a change in the provider terms themselves is NOT detected: bump `GUEST_TERMS_VERSION` in `vabs/devices.py` by hand.

## Questions

Open an issue on GitHub (never with personal data or keys) or see [SECURITY.md](SECURITY.md).
