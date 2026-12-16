# Privacy

**Language:** English · [Italiano](PRIVACY.it.md)

V.A.B.S is a program that **you** install and run on **your** computer. The authors run no server and receive no data:
no telemetry, no accounts, no analytics. This page explains who decides about the data and where it goes. It is
information, not legal advice; V.A.B.S does not claim compliance with the GDPR or any other law.

## Who decides about the data

- **You, the owner of the PC**, decide which providers to use, which folders the agent can read and who can use the web
  app. For the data you process with V.A.B.S you are the one who must have a reason to process it (for example under
  the GDPR, if it is other people's personal data).
- **The AI providers** you connect (OpenRouter, Groq, Gemini, NVIDIA) process what V.A.B.S sends them under their own
  terms and privacy policies, with **your** API key. Read them before sending personal or confidential data.
- **The authors of V.A.B.S** never see your data.

## What leaves the PC

| Data | Where it goes | When |
|---|---|---|
| Chat messages and the pieces of files the agent reads | the AI provider chosen for that request | every request to a cloud model |
| Images you ask it to look at (`view_image`) | one free provider with vision | only when you ask |
| Web searches | the search service | only for web searches |
| Everything | nowhere | with local Ollama models (offline) |

Keys and sensitive data that V.A.B.S recognizes are masked before sending; images cannot be masked. `.agentignore`
keeps files out of reach. Groq, Gemini and NVIDIA are used only after you confirm their terms (`./vabs.sh --groq-terms`,
`--gemini-terms`, `--nvidia-terms`); the confirmation is yours and can be revoked.

## What stays on the PC

- Keys: `.env` (permissions 600) or the encrypted vault.
- Chats, settings, devices of the web app: `~/.local/share/vabs/` (Windows: `%LOCALAPPDATA%\vabs`).
- Logs: `logs/` in the project folder. Notes: `~/vabs-vault`. Project memory: `VABS.md` in the working folder.

To delete everything, remove these folders and files.

## Guests of the web app

If you let other people use the web app from their phone, you are the one offering them the service:

- tell them that their messages go to the AI providers you chose and that guest chats stay only in the program's memory (lost on restart or when closed: not saved to disk), while only device data (name, type, user-agent, first/last access dates in `devices.json`) is kept on disk;
- guests never use Gemini, NVIDIA, Gemma or local Ollama models (the providers' terms and the models' licences), never see the PC's files and stay in a separate chat;
- the app tells them they are talking to an AI assistant (not a person) and shows a short privacy note when they enter;
- OpenRouter and Groq are for adults and require whoever integrates the APIs to make users comply with the service and per-model terms: the app warns guests (adults only, provider and model terms) but does NOT verify age or collect an acceptance: add that yourself if you need it;
- to delete a guest's data, remove the device from the app: it stops any running work and immediately erases its chat and events from memory.

## Notice template (GDPR art. 13) — only if you offer the app to others

If you use V.A.B.S only for yourself you do not need this. If you offer it to customers, staff or in a professional/commercial setting you (or your organisation) are usually the controller; purely personal/household use by family may fall under the GDPR Art. 2 household exemption (recital 18). If you are not exempt, fill in and show them this text. It is not legal advice.

- **Controller:** [name and contact]
- **What we process:** the messages you type in the chat; device name, type and user-agent; first and last access dates.
- **Why and legal basis:** to answer your requests ([consent / legitimate interest / contract]). If the basis is legitimate interest, state which; if it is consent, mention the right to withdraw it at any time. As built, the app takes no automated decisions with legal effects (Art. 22): the AI only answers what you write; check this holds for your use.
- **Who receives it:** for guests ONLY OpenRouter and Groq (fixed list in the program: every other provider, including custom ones, is excluded for guests; per model, NVIDIA/Nemotron, Gemini and Gemma models reachable through OpenRouter are also excluded, but OpenRouter still forwards data to the chosen model's vendor, which may apply its own retention: check the active models); they may be outside the EU.
- **How long:** guest chats only in memory, until the session ends or the program restarts; device data until the device is removed; at the providers their own retention policies apply ([links to the providers' policies]).
- **Transfers outside the EEA:** the listed providers are generally US-based; check their data processing agreement for the safeguard they rely on (Data Privacy Framework or standard contractual clauses) and write it here: [safeguard].
- **Obligation to provide data:** optional; without messages the assistant cannot answer. **DPO:** [if appointed, otherwise "not appointed"].
- **Your rights:** access, rectification, erasure, restriction, objection, portability; complaint to your data protection authority.
- **Marking (AI Act Art. 50):** chat updates that contain generated text carry the HTTP header `X-AI-Generated: true`; the app tells guests they are talking to an AI. Generated source code is exempt from the marking duty; whoever offers the service to third parties should assess their own role.
- **AI assistant:** you are talking to an AI system, not a person; answers may be wrong.

## Questions

Open an issue on GitHub (never with personal data or keys) or see [SECURITY.md](SECURITY.md).
