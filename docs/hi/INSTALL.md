# इंस्टॉलेशन

**भाषा:** [English](../en/INSTALL.md) · [Italiano](../it/INSTALLAZIONE.md) · [中文](../zh/INSTALL.md) · हिन्दी · [Español](../es/INSTALL.md) · [العربية](../ar/INSTALL.md)

*AI से अनुवादित, किसी मातृभाषी ने जाँचा नहीं है। अंतर होने पर इतालवी संस्करण मान्य है।*

प्लेटफ़ॉर्म और सीमाएँ: [PLATFORMS.md](../en/PLATFORMS.md)। प्रोग्राम के संदेश अंग्रेज़ी (डिफ़ॉल्ट) या इतालवी में हैं, ऐप और भाषाओं में भी (
चैट में `/language en|it`, इतालवी नाम `/lingua it|en`, या `VABS_LANG=en|it`); कमांड और विकल्पों के अंग्रेज़ी और इतालवी नाम हैं (जैसे
`--diagnostics` = `--diagnostica`, `--checks` = `--controlli`)। शब्दों का अनुवाद: [GLOSSARY.md](../GLOSSARY.md)।

**सबसे आसान तरीका: एक ही फ़ाइल।** यह शुरू करने से पहले पूछती है, V.A.B.S को आपके होम के `vabs` फ़ोल्डर में डाउनलोड करती है, जो नहीं है उसे इंस्टॉल करती है, और अपडेट के लिए इसे दोबारा चलाया जा सकता है।

**Windows:** [vabs-install.cmd](https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.cmd) सहेजें (राइट क्लिक, “लिंक को इस रूप में सहेजें”) और उस पर डबल क्लिक करें। Windows बता सकता है कि फ़ाइल अज्ञात है: उस पर हस्ताक्षर नहीं हैं। पहले इसे Notepad में खोलकर पढ़ सकते हैं।

**Linux (Debian, Ubuntu) और macOS** (Homebrew के साथ), टर्मिनल में:

```bash
curl -fsSLO https://raw.githubusercontent.com/bsimone0/vabs/main/vabs-install.sh
bash vabs-install.sh
```

या कदम दर कदम:

## Linux (Debian, Ubuntu और उनसे बने सिस्टम) — सुझाया गया

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
```

`setup.sh`:
1. `apt` से सिस्टम पैकेज इंस्टॉल करता है: `python3`, `python3-venv`, `python3-pip`, `git`, `ripgrep`, `curl`,
   `ca-certificates`, `bubblewrap` और `passt` (कमांड का सैंडबॉक्स और उसका नेटवर्क);
   साथ ही, डेस्कटॉप ऐप की वैकल्पिक नेटिव विंडो के लिए `gir1.2-webkit2-4.1`, `gir1.2-gtk-3.0` और (PyGObject बनाने के लिए) `gcc`, `pkg-config`, `python3-dev`, `libcairo2-dev`, `libgirepository-2.0-dev`; इनमें से कुछ विफल हो तो ऐप Chrome/Chromium को ऐप मोड में इस्तेमाल करता है। Python वाला हिस्सा हैश के साथ अलग क़दम है (`requirements-app.lock`); Windows को WebView2 चाहिए (Windows 10/11 में पहले से है), macOS को कुछ नहीं;
2. `.venv` बनाता है, pip को तय संस्करण पर लाता है (उसके SHA-256 के साथ) और निर्भरताएँ
   `requirements.lock` से `pip --require-hashes` के साथ इंस्टॉल करता है (जाँचे हुए संस्करण, सत्यापित SHA-256 हैश)। **बिना हैश का कोई
   विकल्प नहीं**: lock इंस्टॉल न हो सके (जैसे Python 3.10–3.13 से बाहर) तो यह रुककर बताता है कि क्या करें:
   Python 3.10–3.13 इस्तेमाल करें या `./aggiorna_lock.sh` से lock फिर बनाएँ (`uv` चाहिए);
3. `.env.example` से `.env` बनाता है, अनुमति 600 के साथ।

दूसरे वितरण: यही पैकेज हाथ से इंस्टॉल करें (मिलते-जुलते नाम), फिर

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes --no-deps -r requirements.lock
cp .env.example .env && chmod 600 .env
```

फिर `.env` में कम से कम एक मुफ़्त कुंजी चिपकाएँ ([README](../../README.hi.md) का मुफ़्त API कुंजियों वाला भाग देखें) और जाँचें:

```bash
./vabs.sh --diagnostics          # कुंजियाँ, प्रदाता, सैंडबॉक्स, हार्डवेयर (--live: प्रदाताओं को भी जाँचता है)
./vabs.sh --checks               # हर शुरुआत वाली वही अखंडता जाँचें
```

`.env.example` की टिप्पणियाँ इतालवी में हैं।

### आवाज़ (वैकल्पिक, पूरी तरह ऑफ़लाइन) — Python 3.11 या नया चाहिए

```bash
./setup_voice.sh                 # requirements-voice.lock से faster-whisper + Vosk, मॉडल एक ही बार डाउनलोड
```

यह `requirements-voice.lock` से faster-whisper + Vosk इंस्टॉल करता है; मॉडल एक ही बार डाउनलोड होता है।

Python 3.10 पर मूल प्रोग्राम सामान्य चलता है, पर PC पर आवाज़ उपलब्ध नहीं: `setup_voice.sh` कुछ भी इंस्टॉल करने से पहले
रुक जाता है, `/voice` और `--wake on` कारण बताते हैं और डायग्नोस्टिक्स इसे दिखाता है। आवाज़ का lock
सिर्फ़ 3.11+ के लिए है क्योंकि 3.10 पर `filelock` 4.1.0 चाहिए होता, जिसकी ज्ञात कमज़ोरियाँ सिर्फ़ 3.11+ के लिए ठीक हुई हैं।
आवाज़ के लिए `.venv` को Python 3.11+ से फिर बनाएँ (`rm -rf .venv && ./setup.sh`)। यहाँ भी बिना हैश का कोई विकल्प नहीं।
फ़ोन ऐप की आवाज़ (ब्राउज़र में पहचान, Piper से बोलना) मूल प्रोग्राम का हिस्सा है।

आवाज़ से जगाना (“agent wake up”; इतालवी में «agente svegliati») Vosk और इंटरफ़ेस की भाषा का छोटा मॉडल इस्तेमाल करता है,
जो पहली बार में SHA-256 फ़िंगरप्रिंट जाँचकर डाउनलोड होता है। बोलने की आवाज़ें (Piper) भी इंटरफ़ेस की भाषा के साथ चलती हैं।

### डेस्कटॉप आइकन और सेवाएँ

- `./setup_desktop.sh` डेस्कटॉप लॉन्चर बनाता है।
- `./vabs.sh --web-setup` वेब ऐप की systemd उपयोगकर्ता सेवा इंस्टॉल करता है (यह `~/progetti` में काम करती है) और
  Tailscale सेट करता है। आपके कहे बिना कोई सेवा PC चालू होने पर शुरू नहीं होती।

## macOS (Apple Silicon, अभी जाँचा नहीं गया)

क़दम दर क़दम, सुरक्षा की सीमाओं के साथ: [MACOS.md](../en/MACOS.md)। संक्षेप में, [Homebrew](https://brew.sh) इंस्टॉल होने पर:

```bash
git clone https://github.com/bsimone0/vabs.git
cd vabs
./setup.sh
open -e .env
./vabs.sh --diagnostics
./vabs.sh
```

आवाज़: `./setup_voice.sh` (Homebrew से ffmpeg इंस्टॉल करता है)। शेड्यूल काम, अपने आप शुरू होना, आवाज़ से जगाना और वेब ऐप
`~/Library/LaunchAgents` के launchd एजेंट इस्तेमाल करते हैं। कमांड का सैंडबॉक्स `sandbox-exec` से, सिर्फ़ जब शुरुआत की असली
जाँच पास हो; वरना हर कमांड हाँ/नहीं पूछता है। Intel Mac: कुछ तय पैकेजों का तैयार बिल्ड नहीं है।

## Windows 10/11 x64 (आंशिक जाँच)

क़दम दर क़दम, सुरक्षा की सीमाओं और समस्या-समाधान के साथ: [WINDOWS.md](../en/WINDOWS.md)। संक्षेप में:

ज़रूरतें: python.org का Python 3.10–3.13 x64 (Microsoft Store वाला नहीं) और शेल टूल के लिए Git for
Windows (Git Bash साथ आता है)। न WSL, न एडमिन अधिकार।

```powershell
git clone https://github.com/bsimone0/vabs.git
cd vabs
powershell -ExecutionPolicy Bypass -File .\install.ps1      # -Autostart = लॉगिन पर V.A.B.S खोलें (सिर्फ़ चाहें तो)
notepad .env                                                # आपकी मुफ़्त कुंजियाँ
.\vabs.cmd                                                  # या .\vabs.cmd --tui
```

`-ExecutionPolicy Bypass` सिर्फ़ उसी PowerShell प्रोसेस पर लागू है; सिस्टम की नीति नहीं बदलती। इंस्टॉलर
सिर्फ़ सत्यापित SHA-256 हैश वाले पैकेज इस्तेमाल करता है, `.env` को आपके उपयोगकर्ता तक सीमित करता है (`icacls`) और `--diagnostics` चलाता है।

आवाज़: `install.ps1` में `-Voice` जोड़ें। Windows पर **पूरा सैंडबॉक्स नहीं है**: कमांड कम अखंडता स्तर पर चलते हैं, हर
शेल कमांड हाँ/नहीं पूछता है (auto मोड में भी) और Claude का Bash टूल बंद है।
कुंजियाँ सादी फ़ाइल में न रखनी हों तो आपके Windows खाते से सुरक्षित तिजोरी इस्तेमाल करें (DPAPI, बिना पासवर्ड):
`.\vabs.cmd --vault-create "$env:LOCALAPPDATA\vabs\keys.vault" --dpapi`, फिर
`.\vabs.cmd --vault "$env:LOCALAPPDATA\vabs\keys.vault"` से शुरू करें और `.env` से कुंजियाँ हटा दें। सिस्टमों के अंतर: [PLATFORMS.md](../en/PLATFORMS.md)।

## Android और iPhone

दोनों वही PC इस्तेमाल करते हैं जिस पर V.A.B.S चलता है। **Android**: Chrome से वेब ऐप (PWA), या नेटिव ऐप जिसे आप ख़ुद
`./android/build.sh` से बनाते हैं (JDK + Android SDK, Play Store नहीं)। **iPhone**: सिर्फ़ वेब ऐप, Safari से शेयर → होम
स्क्रीन पर जोड़ें (सूचनाएँ सिर्फ़ इंस्टॉल होने पर, iOS 16.4+); कोई नेटिव ऐप नहीं; iPhone के वेब ऐप में आवाज़ पहचान
सत्यापित नहीं है; अभी जाँचा नहीं गया। [guide.html](../guide.html) में “Install on every system” देखें।

## अपडेट

```bash
./update.sh                                                   # Linux: git pull --ff-only + हैश वाले पैकेज
```

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update   # Windows
```

आपके स्थानीय बदलाव हों या अपडेट सीधा fast-forward न हो, तो दोनों बिना कुछ बदले रुक जाते हैं।

Linux पर ऐप की सेवा इसके बाद दो-एक मिनट में, जब वह काम न कर रही हो, अपने आप फिर शुरू होती है; पहले वह नया कोड आज़माती है और वह न चले तो पुराना ही चलता रहता है। PC ऐप की
विंडो और आवाज़ से जगाना (`vabs-wake`) हाथ से बंद करके फिर खोलने होते हैं।

## उपयोगी सेटिंग्स (`.env` में)

| वेरिएबल | असर |
|---|---|
| `VABS_SANDBOX_MEM` / `VABS_SANDBOX_TASKS` | सैंडबॉक्स में हर कमांड की अधिकतम मेमोरी (डिफ़ॉल्ट `3G`) और प्रोसेस (`512`) |
| `VABS_SANDBOX_LIMITS=off` | संसाधनों की सीमाएँ हटाता है |
| `VABS_SANDBOX_HOME_ALLOW="a:b"` | होम के दूसरे पथ दिखाता है, सिर्फ़ पढ़ने के लिए |
| `VABS_SANDBOX_ENV_ALLOW="NOME:ALTRO"` | दूसरे एनवायरनमेंट वेरिएबल आने देता है (गोपनीय लगने वाले नाम कभी नहीं) |
| `VABS_TRUST_DAYS` | किसी डिवाइस के एडमिन भरोसे के दिन (डिफ़ॉल्ट 7) |
| `VABS_LOCAL_MAX_GB` | स्थानीय मॉडल की अधिकतम मेमोरी (डिफ़ॉल्ट: हार्डवेयर से निकाली गई) |
| `VABS_BUDGET_CLAUDE_USD_DAY` | Claude Code के बताए खर्च पर रोज़ की सीमा (पिछले 24 घंटे, न बदलें तो 5 $); पूरी होने पर Claude रुकता है और मुफ़्त मॉडल जवाब देते हैं |
| `VABS_MEMORY=off` | न चैट के सारांश, न पिछली चैट में खोज (सेटिंग्स → मेमोरी जैसा, पर यही मान्य रहता है) |
| `VABS_BUDGET_FREE_TOKENS_DAY` / `VABS_BUDGET_TOKENS_DAY_GROQ` | मुफ़्त मॉडलों के टोकन की रोज़ की सीमा, सब मिलाकर या एक प्रदाता की; पूरी होने पर नए अनुरोध नहीं |

## हटाना

```bash
./uninstall.sh                # Linux: उपयोगकर्ता सेवाएँ, अपने आप शुरू होना, लॉन्चर, .venv, लॉग
./uninstall.sh --purge-data   # पुष्टि के बाद ~/.local/share/vabs भी (चैट, मेमोरी, तिजोरी)
```

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1              # Windows: .venv, लॉग, लॉगिन पर शुरू
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData   # पुष्टि के बाद %LOCALAPPDATA%\vabs भी
```

हटाने वाले प्रोग्राम कभी `.env` (आपकी कुंजियाँ), कोड का फ़ोल्डर या `~/vabs-vault` (नोट) नहीं मिटाते: ज़रूरत न हो तो
उन्हें ख़ुद मिटाएँ।
