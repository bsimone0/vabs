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

- tell them that their messages go to the AI providers you chose and that the chat is saved on your PC;
- guests never use Gemini, NVIDIA or Gemma models (the providers' terms), never see the PC's files and stay in a separate chat;
- the app tells them they are talking to an AI assistant (not a person) and shows a short privacy note when they enter;
- to delete a guest's chats, remove the device from the app and its chats from `~/.local/share/vabs/`.

## Notice template (GDPR art. 13) — only if you offer the app to others

If you use V.A.B.S only for yourself you do not need this. If you offer it to other people (family, customers, staff) you are the controller: fill in and show them this text. It is not legal advice.

- **Controller:** [name and contact]
- **What we process:** the messages you type in the chat and the device name.
- **Why and legal basis:** to answer your requests ([consent / legitimate interest / contract]).
- **Who receives it:** the AI providers chosen by the controller ([list, e.g. OpenRouter]), which process it to answer; they may be outside the EU.
- **How long:** [e.g. 30 days] on the controller's PC, then deleted.
- **Your rights:** access, rectification, erasure, restriction, objection, portability; complaint to your data protection authority.
- **AI assistant:** you are talking to an AI system, not a person; answers may be wrong.

## Questions

Open an issue on GitHub (never with personal data or keys) or see [SECURITY.md](SECURITY.md).
