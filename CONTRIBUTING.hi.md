# V.A.B.S में योगदान

**भाषा:** [English](CONTRIBUTING.md) · [Italiano](CONTRIBUTING.it.md) · [中文](CONTRIBUTING.zh.md) · हिन्दी · [Español](CONTRIBUTING.es.md) · [العربية](CONTRIBUTING.ar.md)

*AI से अनुवादित, किसी मातृभाषी ने जाँचा नहीं है। अंतर होने पर इतालवी संस्करण मान्य है।*

धन्यवाद! हर योगदान प्रोजेक्ट के लाइसेंस (GPL-3.0-or-later) के तहत बाँटा जाता है: बदलाव भेजकर आप
सहमत होते हैं कि वह उसी लाइसेंस के तहत प्रकाशित हो।

## प्रोजेक्ट के नियम

1. **इसे हमेशा मुफ़्त चलना चाहिए।** कोई सशुल्क API, लाइब्रेरी या सेवा अनिवार्य नहीं हो सकती। `vabs/providers.py` के प्रदाता का
   दर्ज मुफ़्त प्लान होना चाहिए (`free_evidence`); `vabs/freeguard.py` बाकी को अलग रखता है। सशुल्क कुंजियाँ और सदस्यताएँ सिर्फ़ तब इस्तेमाल होती हैं जब उपयोगकर्ता उन्हें जोड़े और
   खर्च की अनुमति दे (`vabs/collegamenti.py`, `vabs/chatgpt.py`): शुरू से बंद, सीमा के साथ, मेहमानों के लिए कभी नहीं, और फ़ैसला कभी मॉडल का नहीं।
2. **सुरक्षा पहले।** मॉडलों को कोई गोपनीय जानकारी नहीं (हमेशा फ़िल्टर से गुज़रें), कोई नया कमांड नहीं जो
   `vabs/safety.py` या `vabs/sandbox.py` के सैंडबॉक्स को टाले, कुंजियाँ सिर्फ़ `.env` में। बदलाव इन फ़ाइलों को छुए तो
   अनुरोध में बताएँ कि सुरक्षा के लिए क्या बदलता है।
3. **पूरा कोड।** न TODO, न आधे-अधूरे फ़ंक्शन।
4. **हर बदलाव की जाँच** `tests/` में (`tests/test_<nome>.py`, `python -m tests.test_<nome>` से चलती है; `<nome>` = नाम)।
   जाँचें नेटवर्क इस्तेमाल नहीं करतीं: `tests/stubs.py` openai/httpx की नक़ल करता है। आपके बदलाव के बिना जाँच विफल होनी चाहिए।
5. **भाषाएँ**: नया संदेश कोड में इतालवी में, छोटा और साफ़ लिखा जाता है और उसकी अंग्रेज़ी `vabs/i18n_en.py` में जाती है (वही `{0}`; `vabs/i18n.py`
   उसे दिखाते समय अनुवाद करता है; `tests/test_fix124.py` सूची जाँचता है)। ऐप के टेक्स्ट `vabs/i18n_web.py` और `vabs/i18n_world.py` में भी जाते हैं। पूरे दस्तावेज़
   अंग्रेज़ी और इतालवी में हैं: एक दस्तावेज़ का बदलाव दूसरी भाषा में भी करना होता है (शब्दावली
   [docs/GLOSSARY.md](docs/GLOSSARY.md) में)। issue और pull request अंग्रेज़ी या इतालवी में लिख सकते हैं।
6. **कहाँ बात करें**: सवाल और विचार [Discussions](https://github.com/bsimone0/vabs/discussions) में; गड़बड़ियाँ और
   अनुरोध issue के फ़ॉर्म से।

## डेवलपमेंट का माहौल

```bash
./setup.sh
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
./vabs.sh --checks      # अखंडता जाँचें (हर शुरुआत वाली वही)
./vabs.sh --diagnostica    # सामान्य स्थिति, बिना मॉडल
```

`--checks` अखंडता जाँचें चलाता है (हर शुरुआत वाली वही); `--diagnostica` सामान्य स्थिति जाँचता है,
बिना मॉडल।

कम मेमोरी वाले PC पर हर जाँच सीमित करें: `(ulimit -v 2000000; timeout -s KILL 120 python -m tests.test_x)`।

## निर्भरताएँ

- पैकेज को संस्करण की सीमा के साथ `requirements.txt` (या `requirements-voice.txt`) में जोड़ें, ऊपरी सीमा और इस
  टिप्पणी के साथ कि वह क्यों चाहिए। देखें कि लाइसेंस GPL-3.0 के साथ संगत है
  ([docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md))।
- lock को `./aggiorna_lock.sh` से फिर बनाएँ ([uv](https://github.com/astral-sh/uv) चाहिए, सिर्फ़ इस क़दम के लिए):
  मौजूद संस्करण ज़रूरत के बिना नहीं बदलते। किसी एक को अपडेट करने के लिए: `./aggiorna_lock.sh --upgrade-package NOME`।
- जाँचें: `python lockcheck.py` (Linux x86_64/aarch64 और Windows x64, Python 3.10–3.13) और
  `pip-audit -r requirements-voice.lock --no-deps --disable-pip`।

## Pull request

- हर अनुरोध में एक बदलाव, इस विवरण के साथ कि क्या बदलता है और आपने कैसे जाँचा (कमांड और नतीजा)।
- इस्तेमाल बदले तो `CHANGELOG.md` और `CHANGELOG.it.md` (“Unreleased” / «Non rilasciato» भाग) और अंग्रेज़ी व
  इतालवी दस्तावेज़ अपडेट करें।
- `.env` फ़ाइलें, लॉग, चैट, सत्र, डेटाबेस, टोकन या निजी डेटा कभी शामिल न करें। भेजने से पहले:
  `git diff --check` और गोपनीय जानकारी की खोज, जैसे `gitleaks git`।

## सुरक्षा समस्या की रिपोर्ट

सार्वजनिक issue न खोलें: [SECURITY.md](SECURITY.hi.md) देखें।
