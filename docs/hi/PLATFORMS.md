# प्लेटफ़ॉर्म: आवश्यकताएँ और सीमाएँ

**भाषा:** [English](../en/PLATFORMS.md) · [Italiano](../it/PIATTAFORME.md) · [中文](../zh/PLATFORMS.md) · हिन्दी · [Español](../es/PLATFORMS.md) · [العربية](../ar/PLATFORMS.md)

*AI से अनुवादित, किसी मातृभाषी ने जाँचा नहीं है। अंतर होने पर इतालवी संस्करण मान्य है।*

| | Linux x86_64 | Linux ARM (aarch64) | macOS | Windows 10/11 x64 | Android | iPhone |
|---|---|---|---|---|---|---|
| इंस्टॉल | `setup.sh` · `update.sh` · `uninstall.sh` | वही | Homebrew के साथ `setup.sh` (Apple Silicon; Intel पर लॉक किए गए कुछ पैकेजों के wheel नहीं हैं) | `install.ps1` · `-Update` · `uninstall.ps1` (ARM64 Windows को `install.ps1` मना करता है) | Chrome में वेब ऐप (PWA), या नेटिव ऐप जिसे **आप खुद बनाते हैं**, PC पर `./android/build.sh` से (JDK + SDK, Play Store नहीं) | सिर्फ़ वेब ऐप (PWA): Safari → शेयर → होम स्क्रीन में जोड़ें। **कोई नेटिव ऐप नहीं** |
| वास्तविक डिवाइस पर परीक्षण किया गया | **हाँ** (Debian 13, Python 3.13) | केवल स्वचालित परीक्षण, GitHub की मशीनों पर | केवल स्वचालित परीक्षण, GitHub के Mac पर | आंशिक रूप से (एक PC, Windows 11 Home) | लेखक के Samsung फ़ोन पर मूल ऐप का परीक्षण किया गया; PWA का भी परीक्षण किया गया | अभी तक परीक्षण नहीं किया गया |
| एजेंट और कमांड सैंडबॉक्स | bubblewrap + passt + seccomp | bubblewrap, लेकिन seccomp x86_64 के लिए लिखा गया है (घोषित सीमा); अभी तक परीक्षण नहीं किया गया | `sandbox-exec`, केवल तभी चालू होता है जब वास्तविक स्टार्टअप स्व-परीक्षण पास हो जाता है, अन्यथा प्रत्येक कमांड के लिए हाँ/ना; अभी तक परीक्षण नहीं किया गया | कोई पूर्ण सैंडबॉक्स नहीं: स्व-परीक्षण पास होने पर निम्न-अखंडता कमांड, और प्रत्येक कमांड के लिए हाँ/ना, ऑटो मोड में भी; वास्तविक PC पर परीक्षण किया गया | PC पर चलता है (फ़ोन केवल विंडो है), PC के सैंडबॉक्स के तहत | Android के समान |
| आवाज़ इनपुट | `./setup_voice.sh` (faster-whisper, Vosk, Piper; Python 3.11+) | अभी तक परीक्षण नहीं किया गया | `./setup_voice.sh` (Homebrew से ffmpeg); अभी तक परीक्षण नहीं किया गया | `install.ps1 -Voice` (winget से ffmpeg); माइक्रोफ़ोन का अभी तक परीक्षण नहीं किया गया, वाक् आउटपुट का परीक्षण किया गया | ऐप के अंदर सिस्टम स्पीच रिकॉग्निशन (यह सिस्टम की रिमोट सेवा का उपयोग कर सकता है); वास्तविक फ़ोन पर सुनने की शुरुआत का परीक्षण किया गया | PWA के अंदर ब्राउज़र स्पीच रिकॉग्निशन: **सत्यापित नहीं है** |
| वेक फ़्रेज़ (`--wake`) | हाँ (Vosk) | अभी तक परीक्षण नहीं किया गया | Vosk 0.3.44, `./setup_voice.sh` के साथ इंस्टॉल होता है; launchd सेवा; अभी तक परीक्षण नहीं किया गया (माइक्रोफ़ोन और फ़्रेज़ का वास्तविक Mac पर कभी प्रयास नहीं किया गया) | स्टार्टअप फ़ोल्डर; अभी तक परीक्षण नहीं किया गया | अपना कोई वेक फ़्रेज़ नहीं: सिस्टम असिस्टेंट जेस्चर/बटन, या "Ok Google, open V.A.B.S" | नहीं |
| डेस्कटॉप ऐप विंडो | नेटिव विंडो (pywebview), फ़ॉलबैक के रूप में Chromium ऐप मोड | अभी तक परीक्षण नहीं किया गया | फ़ॉलबैक के रूप में Chromium ऐप मोड के साथ नेटिव (WKWebView); अभी तक परीक्षण नहीं किया गया | फ़ॉलबैक के रूप में Chromium/Edge ऐप मोड के साथ नेटिव (WebView2); खोलना परखा गया, उसमें चैट नहीं | लागू नहीं | लागू नहीं |
| सेवाएँ, निर्धारित जॉब्स, ऑटोस्टार्ट | systemd (टाइमर, यूज़र सेवाएँ) | अभी तक परीक्षण नहीं किया गया | launchd एजेंट; अभी तक परीक्षण नहीं किया गया | टास्क शेड्यूलर (कोई एडमिन नहीं) और स्टार्टअप फ़ोल्डर; निर्धारित जॉब्स परखे गए | PC पर चलते हैं | PC पर चलते हैं |
| PC को बंद करना (Power off) | ऐप से (`/shutdown`, systemd 타이मर) | अभी तक परीक्षण नहीं किया गया | System Events; अभी तक परीक्षण नहीं किया गया | `shutdown /s`; अभी तक परीक्षण नहीं किया गया | PC पर कमांड भेजा गया | PC पर कमांड भेजा गया |
| स्क्रीन नियंत्रण (`/screen`, डिफ़ॉल्ट रूप से बंद) | X11 परखा गया; Wayland (grim + ydotool) अभी तक परीक्षण नहीं किया गया | अभी तक परीक्षण नहीं किया गया | `screencapture` + `cliclick`; अभी तक परीक्षण नहीं किया गया | PowerShell; अभी तक परीक्षण नहीं किया गया | लागू नहीं | लागू नहीं |
| सूचनाएँ (Notifications) | डेस्कटॉप सूचनाएँ | अभी तक परीक्षण नहीं किया गया | नोटिफिकेशन सेंटर; अभी तक परीक्षण नहीं किया गया | बैलून; अभी तक परीक्षण नहीं किया गया | केवल PWA से वेब पुश (नेटिव ऐप के WebView में वेब पुश नहीं है); परखा गया | होम स्क्रीन पर इंस्टॉल किए गए PWA के साथ ही वेब पुश (iOS 16.4+): **सत्यापित नहीं** |
| अटैचमेंट और डाउनलोड | वेब ऐप + टर्मिनल `/attach` | अभी तक परीक्षण नहीं किया गया | अभी तक परीक्षण नहीं किया गया | अभी तक परीक्षण नहीं किया गया | फ़ाइल पिकर और कैमरा, नेटिव ऐप में डाउनलोड्स में डाउनलोड (वास्तविक फ़ोन पर डाउनलोड परखा गया) | PWA फ़ाइल पिकर: **सत्यापित नहीं** |

अन्य विवरण: लॉन्चर `./vabs.sh` (Linux, macOS) या `.\vabs.cmd` (Windows); कमांड bash में चलते हैं (Windows पर Git for Windows का Git Bash, कभी भी WSL `bash.exe` नहीं); डेटा फ़ोल्डर `~/.local/share/vabs` (Linux, macOS) या `%LOCALAPPDATA%\vabs` (Windows); `.env` में अनुमतियाँ 600 वाली कुंजियाँ (Windows: `icacls` के साथ प्रतिबंधित), या पासवर्ड के साथ एक एन्क्रिप्टेड वॉल्ट (Windows में **DPAPI**: `--vault-create FILE --dpapi` भी); केवल पूछने पर लॉगिन पर शुरू करें (`--autostart on`, या वेब ऐप के लिए `--web-setup`); केवल Linux पर, `cal:<…>` शेड्यूलिंग करता है और `--ollama-permission`।

«अभी तक परीक्षण नहीं किया गया» («Not yet tested») का मतलब है कि किसी ने भी वास्तविक डिवाइस पर इसे हाथ से आज़माया नहीं है। macOS, Windows और Linux ARM पर स्वचालित परीक्षण GitHub की मशीनों पर भी चलते हैं ([How it was verified](#how-it-was-verified) देखें)। iPhone: कभी प्रयास नहीं किया गया।

Windows चरण दर चरण: [WINDOWS.md](WINDOWS.md)।

**macOS (वास्तविक Mac पर अभी तक परीक्षण नहीं किया गया), चरण दर चरण: [MACOS.md](MACOS.md)।** `./setup.sh` Homebrew के साथ इंस्टॉल होता है (Apple Silicon; Intel Mac पर कुछ लॉक किए गए पैकेज में व्हील नहीं होते हैं)। बिल्ट-इन `sandbox-exec` के साथ कमांड सैंडबॉक्स (प्राइवेट होम, केवल प्रोजेक्ट में लिखता है, पुष्टि होने तक कोई नेटवर्क नहीं), **स्टार्टअप पर वास्तविक सेल्फ-टेस्ट पास होने पर ही** चालू होता है, अन्यथा हर कमांड हाँ/नहीं पूछता है। कोई रैम/प्रोसेस सीमा नहीं। सेवाएँ, जॉब्स और ऑटोस्टार्ट launchd का उपयोग करते हैं; वॉइस वेक फ़्रेज़ macOS पर भी इंस्टॉल होता है (Vosk 0.3.44) लेकिन वास्तविक Mac पर अभी तक परखा नहीं गया है। Android और iPhone: तालिका देखें (PC काम करता है; फ़ोन विंडो है)।

**Python:** बेस प्रोग्राम के लिए 3.10, 3.11, 3.12, 3.13; **3.11 या बाद का संस्करण** अनुशंसित। **PC पर आवाज़** (faster-whisper, Vosk) के लिए **Python 3.11+** आवश्यक है। Python 3.14 और इसके बाद के संस्करण अभी लॉक में नहीं हैं: इंस्टॉलर स्पष्टीकरण के साथ रुक जाते हैं (हैश के बिना कोई फ़ॉलबैक नहीं)। Windows पर python.org से Python का उपयोग करें, Microsoft Store वाले का नहीं।

**Language:** the interface is in English or Italian on every platform; the app also in Chinese, Hindi, Arabic, Spanish, French, German, Portuguese and the languages you add (English by default, `/language` or `/lingua`,
`VABS_LANG`)। दस्तावेज़ीकरण अंग्रेज़ी और इतालवी में है, और मुख्य पृष्ठ चीनी, हिंदी, स्पेनिश और अरबी में भी हैं।

## Windows में सैंडबॉक्स क्यों नहीं है, और V.A.B.S इसके बारे में क्या करता है

शेल कमांड का आइसोलेशन Linux नेमस्पेस (bubblewrap) पर आधारित है, जो Windows में नहीं होता है। V.A.B.S दिखावा नहीं करता है: Windows पर यह **फ़ेल्ड क्लोज़्ड (fails closed)** होता है।

- शेल टूल का हर कमांड आइसोलेशन के बिना चलने की चेतावनी के साथ, `auto` मोड में भी हाँ/नहीं पूछता है।
- Claude का अपना Bash टूल अस्वीकार कर दिया जाता है; Claude Read/Edit/Write और मुफ़्त टीम (MCP `delega`) के साथ काम करना जारी रखता है।
- Claude (MCP सर्वर) और V.A.B.S के बीच अनुमति ब्रिज केवल 127.0.0.1 पर TCP का उपयोग करता है, प्रत्येक सत्र के लिए एक यादृच्छिक गुप्त (random secret) के साथ (Linux पर: 0700 फ़ोल्डर में एक Unix सॉकेट)।
- Services, scheduled jobs, wake word, autostart और desktop launcher systemd की जगह Task Scheduler और Startup folder का उपयोग करते हैं। केवल `cal:<…>` schedules और `--ollama-permission` (जिन्हें कहीं और जरूरत नहीं है) Linux-only हैं।

<a id="how-it-was-verified"></a>

## इसकी जाँच कैसे हुई

- GitHub CI: हर बदलाव पर पूरी test suite Linux x86_64, Linux ARM, Windows और macOS on Intel पर चलती है; macOS पर Apple Silicon के लिए हफ्ते में एक बार, जब GitHub पर कोई machine खाली होती है (अंतिम पूर्ण रन: 2026-12-23)। किसी अन्य system के लिए बनाए गए tests छोड़ दिए जाते हैं, Windows पर उनमें से कई। वे virtual machines पर fake models का उपयोग करते हैं: यह किसी असली computer पर test नहीं है।
- Linux x86_64: पूर्ण automatic test suite (2026-12-28); Python 3.10, 3.12 और 3.13 पर hashes के साथ lock से वास्तविक installation (2026-12-10)।
- Windows: एक असली computer (2026-12-24, Windows 11 Home, 4 GB): installation, diagnostics, low integrity पर commands, scheduled jobs, speech output, app window खोलना, uninstalling। वहाँ **अभी तक test नहीं किया गया**: app में chatting, microphone, `uninstall.ps1 -PurgeData`, और उस दिन के बाद के versions।
- macOS: किसी असली Mac पर **कभी हाथ से कोशिश नहीं की गई**।
- `lockcheck.py`: pip के साथ resolution, hashes शामिल हैं, `requirements.lock` का Linux x86_64, Linux aarch64 और Windows x64 × Python 3.10–3.13 के लिए।

## प्लेटफ़ॉर्म के अनुसार अंतर

- **Python 3.10**: पुराने numpy (2.2.6), onnxruntime (1.23.2), jiter और platformdirs। **PC पर कोई voice नहीं**: 3.10 के लिए voice lock को `filelock` 4.1.0 की आवश्यकता होगी, जिसमें known advisories केवल Python 3.11+ के लिए ठीक किए गए हैं।
- **Windows**: इसके अलावा `colorama`; file permissions Windows ACLs हैं (वहाँ 600/700 का कोई प्रभाव नहीं है: installer `.env` को `icacls` के साथ प्रतिबंधित करता है); process trees को `taskkill /T` के साथ रोका जाता है।
- **Case-insensitive filesystems** (Windows, FAT/exFAT/NTFS disks): `.agentignore` lines upper और lower case में भेद किए बिना लागू होती हैं।
