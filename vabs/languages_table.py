"""vabs/languages_table.py — dati delle lingue che V.A.B.S può aggiungere da solo (vedi languages.py). Solo dati, niente codice.

Voci: Hugging Face rhasspy/piper-voices, revisione tts.REV, SOLO quelle che nascono tutte da registrazioni libere, compresa la voce di partenza
(elenco ufficiale di Piper 1.9.0, docs/COMMERCIAL_USE.md). La riga «License» della scheda non basta: danese, gallese, lituano e albanese partono da
«lessac» (solo per ricerca), persiano, lettone, sloveno, telugu, armeno, urdu e uzbeco hanno un'origine non documentata. Lì, e dove le voci sono
«non commerciali» (giapponese, coreano, turco, serbo, hindi…), non c'è voce locale: legge quella del browser. Modelli di ascolto:
alphacephei.com, Apache 2.0 o MIT. Impronte SHA-256 registrate il 2026-12-28.
"""
from __future__ import annotations

# codice: (nome suo, nome inglese, nome italiano, locale, bandiera). Bandiera: h strisce, v bande, x croce nordica (fondo, croce, interno),
# d disco (fondo, disco), t due strisce e triangolo; vuota = si mostra la sigla (stemmi e disegni non si semplificano).
LANGUAGES: dict[str, tuple[str, str, str, str, str]] = {
    "af": ("Afrikaans", "Afrikaans", "afrikaans", "af-ZA", ""),
    "am": ("አማርኛ", "Amharic", "amarico", "am-ET", ""),
    "ar": ("العربية", "Arabic", "arabo", "ar-SA", ""),
    "az": ("Azərbaycanca", "Azerbaijani", "azero", "az-AZ", ""),
    "be": ("Беларуская", "Belarusian", "bielorusso", "be-BY", ""),
    "bg": ("Български", "Bulgarian", "bulgaro", "bg-BG", "h:#fff,#00966e,#d62612"),
    "bn": ("বাংলা", "Bengali", "bengalese", "bn-BD", "d:#006a4e,#f42a41"),
    "bs": ("Bosanski", "Bosnian", "bosniaco", "bs-BA", ""),
    "ca": ("Català", "Catalan", "catalano", "ca-ES", "h:#fcdd09,#da121a,#fcdd09,#da121a,#fcdd09,#da121a,#fcdd09,#da121a,#fcdd09"),
    "cs": ("Čeština", "Czech", "ceco", "cs-CZ", "t:#fff,#d7141a,#11457e"),
    "cy": ("Cymraeg", "Welsh", "gallese", "cy-GB", ""),
    "da": ("Dansk", "Danish", "danese", "da-DK", "x:#c8102e,#fff"),
    "el": ("Ελληνικά", "Greek", "greco", "el-GR", ""),
    "eo": ("Esperanto", "Esperanto", "esperanto", "eo", ""),
    "et": ("Eesti", "Estonian", "estone", "et-EE", "h:#0072ce,#000,#fff"),
    "eu": ("Euskara", "Basque", "basco", "eu-ES", ""),
    "fa": ("فارسی", "Persian", "persiano", "fa-IR", ""),
    "fi": ("Suomi", "Finnish", "finlandese", "fi-FI", "x:#fff,#002f6c"),
    "ga": ("Gaeilge", "Irish", "irlandese", "ga-IE", "v:#169b62,#fff,#ff883e"),
    "gl": ("Galego", "Galician", "galiziano", "gl-ES", ""),
    "gu": ("ગુજરાતી", "Gujarati", "gujarati", "gu-IN", ""),
    "he": ("עברית", "Hebrew", "ebraico", "he-IL", ""),
    "hi": ("हिन्दी", "Hindi", "hindi", "hi-IN", ""),
    "hr": ("Hrvatski", "Croatian", "croato", "hr-HR", ""),
    "hu": ("Magyar", "Hungarian", "ungherese", "hu-HU", "h:#ce2939,#fff,#477050"),
    "hy": ("Հայերեն", "Armenian", "armeno", "hy-AM", "h:#d90012,#0033a0,#f2a800"),
    "id": ("Bahasa Indonesia", "Indonesian", "indonesiano", "id-ID", "h:#ce1126,#fff"),
    "is": ("Íslenska", "Icelandic", "islandese", "is-IS", "x:#02529c,#fff,#dc1e35"),
    "ja": ("日本語", "Japanese", "giapponese", "ja-JP", "d:#fff,#bc002d"),
    "ka": ("ქართული", "Georgian", "georgiano", "ka-GE", ""),
    "kk": ("Қазақша", "Kazakh", "kazako", "kk-KZ", ""),
    "kn": ("ಕನ್ನಡ", "Kannada", "kannada", "kn-IN", ""),
    "ko": ("한국어", "Korean", "coreano", "ko-KR", ""),
    "ky": ("Кыргызча", "Kyrgyz", "kirghiso", "ky-KG", ""),
    "la": ("Latina", "Latin", "latino", "la", ""),
    "lb": ("Lëtzebuergesch", "Luxembourgish", "lussemburghese", "lb-LU", "h:#ed2939,#fff,#00a1de"),
    "lt": ("Lietuvių", "Lithuanian", "lituano", "lt-LT", "h:#fdb913,#006a44,#c1272d"),
    "lv": ("Latviešu", "Latvian", "lettone", "lv-LV", "h:#9e3039,#9e3039,#fff,#9e3039,#9e3039"),
    "mk": ("Македонски", "Macedonian", "macedone", "mk-MK", ""),
    "ml": ("മലയാളം", "Malayalam", "malayalam", "ml-IN", ""),
    "mn": ("Монгол", "Mongolian", "mongolo", "mn-MN", ""),
    "mr": ("मराठी", "Marathi", "marathi", "mr-IN", ""),
    "ms": ("Bahasa Melayu", "Malay", "malese", "ms-MY", ""),
    "mt": ("Malti", "Maltese", "maltese", "mt-MT", ""),
    "ne": ("नेपाली", "Nepali", "nepalese", "ne-NP", ""),
    "nl": ("Nederlands", "Dutch", "olandese", "nl-NL", "h:#ae1c28,#fff,#21468b"),
    "no": ("Norsk", "Norwegian", "norvegese", "nb-NO", "x:#ba0c2f,#fff,#00205b"),
    "pa": ("ਪੰਜਾਬੀ", "Punjabi", "punjabi", "pa-IN", ""),
    "pl": ("Polski", "Polish", "polacco", "pl-PL", "h:#fff,#dc143c"),
    "ro": ("Română", "Romanian", "rumeno", "ro-RO", "v:#002b7f,#fcd116,#ce1126"),
    "ru": ("Русский", "Russian", "russo", "ru-RU", "h:#fff,#0039a6,#d52b1e"),
    "si": ("සිංහල", "Sinhala", "singalese", "si-LK", ""),
    "sk": ("Slovenčina", "Slovak", "slovacco", "sk-SK", ""),
    "sl": ("Slovenščina", "Slovenian", "sloveno", "sl-SI", ""),
    "so": ("Soomaali", "Somali", "somalo", "so-SO", ""),
    "sq": ("Shqip", "Albanian", "albanese", "sq-AL", ""),
    "sr": ("Српски", "Serbian", "serbo", "sr-RS", ""),
    "sv": ("Svenska", "Swedish", "svedese", "sv-SE", "x:#006aa7,#fecc00"),
    "sw": ("Kiswahili", "Swahili", "swahili", "sw-KE", ""),
    "ta": ("தமிழ்", "Tamil", "tamil", "ta-IN", ""),
    "te": ("తెలుగు", "Telugu", "telugu", "te-IN", ""),
    "tg": ("Тоҷикӣ", "Tajik", "tagico", "tg-TJ", ""),
    "th": ("ไทย", "Thai", "thailandese", "th-TH", "h:#a51931,#f4f5f8,#2d2a4a,#2d2a4a,#f4f5f8,#a51931"),
    "tl": ("Filipino", "Filipino", "filippino", "fil-PH", ""),
    "tr": ("Türkçe", "Turkish", "turco", "tr-TR", ""),
    "uk": ("Українська", "Ukrainian", "ucraino", "uk-UA", "h:#0057b7,#ffd700"),
    "ur": ("اردو", "Urdu", "urdu", "ur-PK", ""),
    "uz": ("Oʻzbekcha", "Uzbek", "uzbeco", "uz-UZ", ""),
    "vi": ("Tiếng Việt", "Vietnamese", "vietnamita", "vi-VN", ""),
    "zh": ("中文", "Chinese", "cinese", "zh-CN", ""),
}
ALIASES = {"farsi": "fa", "fiammingo": "nl", "neerlandese": "nl", "flemish": "nl", "mandarino": "zh", "mandarin": "zh", "tagalog": "tl", "azerbaigiano": "az",
           "singhalese": "si", "sinhalese": "si", "cingalese": "si", "kirghizo": "ky", "bengali": "bn", "slovene": "sl", "panjabi": "pa",
           "romeno": "ro", "magiaro": "hu", "uzbeko": "uz", "kazaco": "kk", "nepali": "ne"}
RTL = frozenset({"ar", "fa", "he", "ur"})            # si scrivono da destra a sinistra
NO_WHISPER = frozenset({"eo", "ga", "ky"})           # il trascrittore locale (Whisper) non le conosce

# codice: (voce Piper, SHA-256 del .onnx, SHA-256 del .onnx.json, MB)
VOICES: dict[str, tuple[str, str, str, int]] = {
    "af": ("af_ZA-google-medium", "ba17e4a57f2f4a9da5947bc0066c461d2684a36d4085faf63c434ae8ce8ff795", "afa86761f3c6738bea27e20fa8174df0ce1f021b5a8d3504d9358880b1f53155", 77),
    "ar": ("ar_JO-clartts-medium", "51b34b7b88800a6c76ec6e7ea9a6f968b7c8a76803ca7cf4410b0fc801bc8a09", "45a33261eefcb92547bda8a2dd3b3071dc3be1b55a9bdaed266a0dd2deb189bd", 63),
    "bg": ("bg_BG-dimitar-medium", "2305bc55def71c799fbfc866d15415f57a3465097b7bf9be41a14a26574ad6f3", "5e604812cfc68864643ae2b76bdfaea24142afb21f1830f099f2362a3280d514", 63),
    "bn": ("bn_BD-google-medium", "825dd8c2315957e0287a14b9744eca1852a688bc369ae33cf8d005b28d9e4ab1", "d33f871f293f8351498884ee61b23eba39daf92e760e997d7532d819258788fb", 77),
    "ca": ("ca_ES-upc_ona-medium", "d210b23fe4752d116136c34c47fe4777ddb78d79dd5076a50a483034d5df0e1d", "b3c310d1a0dacf092ffdf3f2fd7b797ce18d33ebe70e34cf9033a91c9053741d", 63),
    "cs": ("cs_CZ-jirka-medium", "9bc0b76bb8f26e1d542bf7ed2ce8a6c764605a5f6edcc7663bd637d0b684c5d9", "0f3e02a631b1c17b4d6bb2fda7f113d5d52788c6494884f4e376b4b6f50cea1e", 63),
    "el": ("el_GR-rapunzelina-medium", "3ca9fb3092215ee92edfc019b43feb0115ff4dfe638eb34474833ab1de840952", "3a6182ec7c7550e14ef15e5d9badbb18f973a434086ac9658a1b10991fd192f8", 63),
    "et": ("et_EE-news-medium", "e4a55ec42364c5a2d060bf51ef7525b141b24cd56426f61a3702b44f68f5f21f", "281235a43df750a5ca3edc0c752a74c3487e63609c53468a7fce1d4b93d161af", 77),
    "eu": ("eu_ES-maider-medium", "29afdb42cad95c8785384fb5bdc666f5c5915da9a7a80ec5a314835893745dec", "4bb997fc02562fad9e7c573d54d0616c180ae8e6f69ce13795bc9c2e932f2d24", 63),
    "fi": ("fi_FI-harri-medium", "315cd970fc5e3dbae98998cbe9926527196c0a3ebdc7e02e21bd9e7325fd085b", "716ad6fd8cadcdf2f926e76d6f5ce757a93a3fe55e78077319006ea27e60777f", 63),
    "gu": ("gu_IN-google-medium", "3286099de6e8850145f4a0fc8e4b294b7f3120af77e756e4fa71b4329bbb04d7", "056138f67848530afde5aa781c5a8df655574a1d86710b380cfe62f81ebd3de2", 77),
    "hu": ("hu_HU-anna-medium", "134086669d0c0565672a4d9db812d8a8578d8dfc8f675a3f730456cf535bd1f2", "29471452aad97f5d6143c2fe346bf205cb0e42acdb7b6595413695d792efe5e5", 63),
    "kk": ("kk_KZ-iseke-x_low", "dcf526e1c089823c9f896f8f7fddd9b05d538752e139c8a2b4cf4fba41c9715c", "7af909edcbec3d595cb8cfb810dbf19ea3d6bed5edc18ed9e5ed80631fd5e3a9", 28),
    "kn": ("kn_IN-google-medium", "f64afb21c0545537f03606f86ea9870235184da53947b4f7c3d4286fb5a9a7b3", "f9f94a32811703e658f19fa0d7cfa3a11301be6d145922fcecc0427b38bfc7b4", 77),
    "mr": ("mr_IN-google-medium", "c6a6e32a2e0791e0651a2df6758c46d06f1edf7c7041a0c2671657836343ccf0", "69f67397abae6715d0f44366437817d7cbf8b3d72fe293be07d712f5979b05cc", 77),
    "ne": ("ne_NP-chitwan-medium", "093c497b0cbe9385bb3af2f2cf3fbc400fe1e07803b2ab43e369c49991ba7e82", "809d4d4b8656e85d9cb3aa48c716f3459e2c585609a22918558f2367e627e7b3", 63),
    "nl": ("nl_NL-pim-medium", "1e1ed370c3b60ca734e525bdcd1f05f71b42bfb0a15693f1e89c012d72052d2a", "eaf09475a6b62191e2f3045202d63b9eb77d5f9769cf2de2f12d4d3c046bf3ac", 63),
    "no": ("no_NO-talesyntese-medium", "f5f33d4e2a67cbef7cc5bab6d4b773a815e6a5cb02438509ea9b7493696f539f", "373bcab7364e99f8ab9d4ffc79dfb7599171000e62c010d4354a3268bd2d404c", 63),
    "pl": ("pl_PL-gosia-medium", "d322ded1f1daffeab41bbacd43d6f62ac83a4a5d4d63a297aa39f345f506b358", "f0cc2f4f53d60274a79bf6ec9d8d17c02e188ae3c7cc170f6d308a97526c351b", 63),
    "ro": ("ro_RO-mihai-medium", "ac9e1be65c059279c53500f11e8c276657c7e48a2d33b733add35dbe75748e29", "676076b40563fd494fca394265b0a90f9a984f2949b89ed3c83447917b3e8f3a", 63),
    "ru": ("ru_RU-denis-medium", "879bc365cb14d1380e3f5ed6044162ccf54c99f6161871569b7f830aec3ce841", "5891b94580ae739a8cdc5d17591db6800333f85164d13599aca893883d99b9eb", 63),
    "si": ("si_LK-google-medium", "dc957b3851683c0f036490bf4cd5e951faa7bc6cf207a539dd9f54427abdd530", "6f058dca09261ad6619b2724c322c5a5f3aa8f9182e8f7ce0e436baabbfdc33c", 77),
    "sk": ("sk_SK-lili-medium", "5e157712483b66d99289e663ca5728bceb4b4e48d84d837c58796b2f9690de16", "3dd2ed090b681d8ddd9117c8413d9c8a5b56e6845b7bdcae8e2269447917e464", 63),
    "sv": ("sv_SE-nst-medium", "df011f56825a59dd1efc080c38a65a1ef70407e60f63050e9246f43a3d7e471e", "d45dd74cbb4eca58694bf04a97e243044092476f28a55ae26424f0653086980a", 63),
    "ta": ("ta_IN-google-medium", "1a2c7e0e2aa79dc5992dd4c09a49e780d6604faa71b9e2219d0ea863c760f523", "f6eea46edf7d9b055b4630baa0f6b1ad86c09d858a981815780c61f906404846", 77),
    "uk": ("uk_UA-lada-medium", "12a880820fa1088643a46c8d483624ca7df7bdca945c3496f5f9fa4386c75317", "75fd595669f0777880f9a0d9d6548151ffe827e799fb67a069ce50af90a1993a", 63),
    "vi": ("vi_VN-vais1000-medium", "0567643f67b8329a46b3f0b549befc58e1e7e21ef558677768068d23a41d8471", "19240ab1eb13e5eb9c7dd00f9d1de5db08ff88d591c5008cbd24f1a25f51e13a", 63),
    "zh": ("zh_CN-chaowen-medium", "83a5268616ad0aa2d3e2b67158824b5e23b24e0973473ce28859c059457b824e", "48477042ba5f07dc1f10ac535a25f21bb6a0f9c40581d2f6d0ce5f51a1d347a6", 63),   # pronuncia in vabs/mandarin.py
}

# codice: (modello Vosk, SHA-256 dello zip, MB, frase di avvio, parole-esca). Solo frasi provate il 2026-12-28 con voci sintetiche a tre velocità e
# tre altezze, con e senza rumore: sentite 18 volte su 18, senza scatti su dieci o più frasi simili (in olandese scatta solo «de assistent wordt
# wakker», che suona identica). Una lingua che non è qui tiene la frase inglese.
WAKE: dict[str, tuple[str, str, int, str, tuple[str, ...]]] = {
    "ca": ("vosk-model-small-ca-0.4", "99f90bfff5c2b187c705ddbc20aaa2600eddc359466f404404f1db6029fba5d4", 42, "agent desperta",
           ("la gent", "gent", "es", "desperto", "despertar", "la", "els")),
    "cs": ("vosk-model-small-cs-0.4-rhasspy", "287c3bbefc8ad67b4ab9636eecef3d62acc3719990777d03e226db5a7f19fbda", 44, "agent probuď se",
           ("agentura", "agenti", "probudila", "probudili", "vzbudil", "budí", "přijde", "zítra", "je", "bude")),
    "nl": ("vosk-model-small-nl-0.22", "039811c3b829de64e4f123a9f684a53784005b212a346ac0b899dc7efce2ed0a", 39, "assistent word wakker",
           ("mensen", "de", "assistenten", "worden", "wordt", "een", "agent", "agenten", "vent")),
    "pl": ("vosk-model-small-pl-0.22", "c4cd16498ea544f446f9e9a55cbd602b71cfe5a2b6f2b0834d81e1b6fce15f0d", 51, "agencie obudź się",
           ("agencja", "agencji", "agent", "obudził", "budzi", "budzą", "agenci")),
    "ru": ("vosk-model-small-ru-0.22", "961d5ff98a17f4aa6de69864d0aa71fa5bac682301d2b5d17a3f24c5c99a46d4", 45, "агент проснись",
           ("агентство", "агенты", "проснулся", "проснулись", "проснулось")),
    "zh": ("vosk-model-small-cn-0.22", "3af8b0e7e0f835ae9d414ce5df580237a3cfb08d586c9fbbb0f7ff29ad5b14ba", 42, "助手 醒醒",
           ("助理", "助手", "醒来", "醒", "起床", "叫醒", "帮手", "小", "了")),
    "hi": ("vosk-model-small-hi-0.22", "7c50a10866889f0ac21d912c20537a055a597ed09fc1d3e5bcd798f9f0017e48", 43, "एजेंट जागो", ()),   # le esche stanno in wakeword.RECHECK: nel primo ascolto coprivano la frase con l'eco
}
