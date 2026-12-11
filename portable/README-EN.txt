PORTABLE V.A.B.S — temporary installation from a USB stick
=========================================================
(English translation of LEGGIMI.txt; if the two differ, LEGGIMI.txt prevails. The program's messages are in Italian.)

What is here
  app/           V.A.B.S (copy of the project, without keys or history)
  wheels/        Python packages to install without internet (Linux x86_64/ARM64, Windows x64, macOS Apple Silicon/Intel, Python 3.10-3.13)
  sorgenti-gpl/  only on sticks for other people (--per-terzi): source of piper-tts 1.9.0 and espeak-ng, licenses, MAPPA-SORGENTI.txt
  SOLO-USO-PERSONALE.txt / PER-TERZI.txt   says who this stick was prepared for
  chiavi.vault   your API keys encrypted with a password (+ Claude token + the PC's /free confirmations)
  start.py       the actual start · avvia.sh (Linux/Android) · avvia.bat (Windows) · avvia.command (Mac)
  remoto.py      REMOTE CONTROL: use the V.A.B.S of your home PC via Tailscale · remoto.sh (Linux) · remoto.bat (Windows) · remoto.command (Mac)
  remoto.json    address of the PC + access token (written by --web-setup: keep it safe)

At start V.A.B.S is copied to a temporary folder of the computer, installed there and, when you exit, DELETED
(chat history included). With --keep it stays, so the next start is faster.
The keys' password is asked at every start; the keys stay only in memory, never on disk in clear text.
Right password → V.A.B.S starts immediately: the PC's /free confirmations are in the vault, no need to give them again.
Claude Code is NOT on the stick (it is not redistributable): V.A.B.S uses it only if it is already installed on the computer.
An old stick with a claude/ folder still works for you, but must not be given to other people.
On a computer that is not Linux/Windows x64 or Mac (e.g. Android) only the free models remain.
Using the models requires internet (the free APIs are online).

AUTOMATIC START (when plugging in the stick)
  Main PC: once only  ./vabs.sh --usb-watch on  → at every insertion «Chiavetta V.A.B.S inserita: Apri / Ignora» ("V.A.B.S stick inserted: Open / Ignore") appears.
  Other Linux PCs with GNOME: «Esegui il software della chiavetta?» / "Run the software on the stick?" appears → Run (autorun.sh). XFCE: only if in Thunar →
  Preferences → Advanced → "Removable media management" automatic start is enabled; otherwise double-click autorun.sh.
  Windows: since 2011 no program starts by itself from USB sticks; the stick is called V.A.B.S with its icon → double-click vabs-usb\avvia.bat.
  Mac: double-click vabs-usb/avvia.command.

LINUX (tested)
  Requires Python 3.10+ with venv (Debian/Ubuntu: sudo apt install python3 python3-venv).
    cd ~/il-tuo-progetto
    sh /media/$USER/<CHIAVETTA>/vabs-usb/avvia.sh
  (~/il-tuo-progetto = your project folder, <CHIAVETTA> = the name of the stick)
  Options: --dir FOLDER · --online (download the missing packages) · --keep · --classic (without panels)
  On the MAIN PC (the one you created the stick from) it directly starts the V.A.B.S already installed, with its
  keys and its memory: no temporary installation and no vault password (--temp to force it anyway).

WINDOWS (experimental, never tested)
  Requires Python 3.10+ from python.org (tick "Add python to PATH"). Double-click avvia.bat
  or, from the Command Prompt:  E:\vabs-usb\avvia.bat --dir C:\progetto
  Reading and editing files work; bash commands only with Git Bash or WSL installed.
  Scheduled jobs, autostart and voice are not available on Windows.

MACOS (experimental, never tested)
  Requires Python 3.10+ from https://www.python.org/downloads/macos/ (the one already on the Mac is too old).
  Double-click avvia.command on the stick (Terminal opens; it works in your Home folder).
  If macOS says "unidentified developer": right-click avvia.command → Open → Open.
  For another folder, from Terminal:  sh /Volumes/<CHIAVETTA>/vabs-usb/avvia.command --dir ~/progetto
  Reading/editing files and commands (bash is present) work; scheduled jobs, autostart and voice wake-up do not.
  Remote control: double-click remoto.command.

ANDROID (experimental, with Termux)
  1. Install Termux (from F-Droid), then:  pkg install python python-cryptography  and  termux-setup-storage
  2. Copy the vabs-usb folder from the stick to Download (with the Files app: Termux often cannot see USB directly)
  3. cd ~/storage/downloads/vabs-usb && python start.py --online --dir ~
  The packages in wheels/ do not work on Android: internet is required (--online).

REMOTE CONTROL — use the home PC instead of installing here (recommended on other people's computers)
  Linux:  sh /media/$USER/<CHIAVETTA>/vabs-usb/remoto.sh   ·   Mac: double-click remoto.command   ·   Windows: double-click remoto.bat
  A guided procedure opens in the browser: 1) switch on the PC's smart plug  2) Tailscale on this computer
  (download link, button to activate it)  3) wait for the PC  4) «Apri V.A.B.S» ("Open V.A.B.S"), already authenticated.
  When finished on a computer that is not yours: «Esci da Tailscale» ("Log out of Tailscale") removes it from your network. Nothing else stays installed.

PHONE / TABLET (Android and iPhone/iPad) — without the stick
  1. Install the Tailscale app (Play Store / App Store) and sign in with the same account as the PC.
  2. Open ONCE the «Telefono» ("Phone") link printed by  ./vabs.sh --web-setup  on the PC (it contains the token).
  3. Browser menu → "Add to Home screen" / "Install app": V.A.B.S becomes an icon.
  With the PC off, the app shows the guide (switch on the plug → Tailscale active → it reconnects by itself).
  Microphone 🎤: the browser's speech recognition (requires the HTTPS of tailscale serve); 🔊 reads the replies aloud.

Updating the stick (from the PC with the project):
  .venv/bin/python portable/build_usb.py /media/$USER/<CHIAVETTA>
  It is a PERSONAL stick (it writes SOLO-USO-PERSONALE.txt): it holds GPL packages without their source, and your data.
Stick to GIVE TO OTHER PEOPLE (empty stick: no vault, keys, casa.json, claude/):
  .venv/bin/python portable/build_usb.py /media/$USER/<CHIAVETTA> --per-terzi [--sorgenti CARTELLA]
  It puts the source of piper-tts and espeak-ng in sorgenti-gpl/ (pinned, checked SHA-256) and writes PER-TERZI.txt;
  if anything is missing it stops and does not mark the stick as ready. Automatic checks, not a legal certification.
Changing the keys (it also asks for the Claude token: first run  claude setup-token  and copy the sk-ant-… token):
  ./vabs.sh --vault-create /media/$USER/<CHIAVETTA>/vabs-usb/chiavi.vault
If you lose the stick: the keys are encrypted, but for safety regenerate them on the providers' websites
  and revoke the Claude token (claude.ai → Settings → Claude Code).
