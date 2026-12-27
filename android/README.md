# V.A.B.S for Android / V.A.B.S per Android (optional / facoltativa)

**EN.** A thin shell around the web app of *your own PC* (https only, e.g. Tailscale). The PC does everything; the app adds:
voice input through Android's own speech recognition, the assistant button/gesture (Settings → Apps → Default apps → Digital assistant app),
and `tel:` / `sms:` / `geo:` links opened in the system apps (you tap to call or send). Permissions: Internet and microphone only
(no SMS, calls, contacts, location, screen reading). Free, GPL-3.0, no Play Store, no account, no analytics, no data to the authors.
You build it yourself, so **you** hold the signing key (`~/.local/share/vabs/android/vabs.keystore`, never committed).
Android's speech recognition service may send audio to its maker (Google/Samsung), like Chrome does for the web app.

**IT.** Guscio sottile sull'app web del *tuo* PC (solo https, es. Tailscale). Il PC fa tutto; l'app aggiunge: voce col riconoscimento
di Android, tasto/gesto assistente (Impostazioni → App → App predefinite → Assistente digitale) e link `tel:`/`sms:`/`geo:` aperti con
le app di sistema (chiami o invii solo con un tuo tocco). Permessi: solo Internet e microfono. Gratis, GPL-3.0, niente Play Store,
niente account né statistiche. La compili tu: la chiave di firma è tua e resta sul tuo PC.

**Limiti noti / Known limits.** IT: `VabsRecognitionService` NON è un riconoscitore vocale: è un segnaposto che risponde sempre con un errore (serve solo perché Android accetti l'app come assistente su alcune versioni; da Android 12 l'attributo è ignorato). La voce vera la fa `MainActivity` col riconoscimento di sistema (Google). Il ponte pagina↔app NON è più un oggetto globale (`addJavascriptInterface`, visibile a ogni frame): a pagina caricata l'app consegna una `MessagePort` con `postWebMessage` solo al frame principale e solo se l'origine è la tua (schema+host+porta); gli iframe non la ricevono (e comunque la CSP vieta i frame). Messaggi: `listen`, `stop`, `sb/sc/se` (salvataggio a pezzi in Download), con risposta `{id, ok}` sulla stessa porta. API di piattaforma, nessuna libreria androidx.
EN: `VabsRecognitionService` is NOT a speech recognizer: it is a placeholder that always returns an error (some Android versions only accept an assistant that declares one; since Android 12 the attribute is ignored). Real speech uses the system recognizer (Google) from `MainActivity`. The page↔app bridge is no longer a global object (`addJavascriptInterface`, visible to every frame): once the page has loaded the app hands a `MessagePort` (via `postWebMessage`) to the main frame only, and only if its origin is yours (scheme+host+port); iframes never receive it (and the CSP forbids frames anyway). Messages: `listen`, `stop`, `sb/sc/se` (chunked save into Downloads), answered as `{id, ok}` on the same port. Platform API, no androidx library.

## Build / Compilazione
Needs a JDK and the free Android SDK (build-tools + a platform); no Gradle, no libraries. / Servono JDK e Android SDK gratuito.

    ./android/build.sh            # → ~/.local/share/vabs/android/vabs.apk
    ./android/build.sh install    # + install by USB cable (adb, USB debugging on; turn it off afterwards)

The web app (admin) then offers the download in the chat sidebar, Phone → Phone app. / L'app web (admin) offre poi il download nel pannello delle chat, Telefono → App telefono.

## Installing outside the Play Store / Installare fuori dal Play Store
Android asks you to allow installs from the browser or file manager. Android's developer verification is enforced since 2026-09-30 only in
Brazil, Indonesia, Singapore and Thailand, with global rollout announced for 2027; unverified apps remain installable through Android's free
«advanced flow» (one time) — developer.android.com/developer-verification. `adb install` is the other free route.
