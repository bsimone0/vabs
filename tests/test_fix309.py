"""fix309: messaggi del programma nelle altre lingue, voce cinese sul PC, frase di avvio in cinese e hindi. Nessuna rete."""
import contextvars
import json
import re
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vabs import i18n, languages, mandarin, tts, wakeword  # noqa: E402
from vabs import languages_table as table  # noqa: E402

LANGS = ("es", "fr", "de", "pt", "zh", "hi", "ar")
SCRIPT = {"zh": r"[\u4e00-\u9fff]", "hi": r"[\u0900-\u097f]", "ar": r"[\u0600-\u06ff]"}


def in_lang(code, fn):
    def go():
        i18n.use(code)
        return fn()
    with mock.patch.dict("os.environ"):
        __import__("os").environ.pop("VABS_LANG", None)
        return contextvars.copy_context().run(go)


def _tables():
    return {c: json.loads((i18n.MESSAGES / f"{c}.json").read_text(encoding="utf-8")) for c in LANGS}


def test_cataloghi_dei_messaggi():
    """Ogni voce esiste ancora nel programma e conserva segnaposto, stili, comandi e codice: una traduzione storta non deve rompere una riga."""
    from vabs.i18n_en import EN
    for c, t in _tables().items():
        assert len(t) > 1000 and not set(t) - set(EN), (c, len(t), list(set(t) - set(EN))[:3])
        for k, v in t.items():
            for rx in (r"\{[^}]*\}", r"\[/?[a-z ]+\]", r"`[^`]*`" if c == "x" else r"`", r"[<>\\]", r"(?<![\w-])--[a-z][\w-]*"):
                a, b = sorted(re.findall(rx, k)), sorted(re.findall(rx, v))
                assert a == b or rx.endswith("*") and b == sorted(re.findall(rx, EN[k])), (c, k, v)
            assert v.strip() and v.count("\n") == k.count("\n") and (i18n._fields(v) is None) == (i18n._fields(k) is None), (c, k)
        if c in SCRIPT:
            assert sum(bool(re.search(SCRIPT[c], v)) for v in t.values()) > .9 * len(t), c


def test_messaggi_nella_lingua_e_ripiego_in_inglese():
    plain = "bash assente"
    t = _tables()
    for c in LANGS:
        assert in_lang(c, lambda: i18n.tr(plain)) == t[c].get(plain, i18n_en(plain)), c
    assert in_lang("it", lambda: i18n.tr(plain)) == plain and in_lang("en", lambda: i18n.tr(plain)) == i18n_en(plain)
    with mock.patch.object(i18n, "MESSAGES", ROOT / "non-esiste"):
        i18n._other.cache_clear()
        try:
            assert in_lang("es", lambda: i18n.tr(plain)) == i18n_en(plain)   # file assente o rotto: inglese, mai un errore
        finally:
            i18n._other.cache_clear()
    es = _tables()["es"]
    k = next(k for k in es if k.count("{0}") == 1 and "{1}" not in k and len(k) > 30 and es[k] != k)
    assert in_lang("es", lambda: i18n.tr(k.replace("{0}", "ZX9"))) == es[k].replace("{0}", "ZX9")
    assert in_lang("es", lambda: str(i18n.tr(i18n.raw(plain)))) == plain   # ciò che si deve vedere esatto resta esatto


def i18n_en(k):
    from vabs.i18n_en import EN
    return EN[k]


def test_cataloghi_della_pagina_senza_html():
    """T() finisce anche dentro innerHTML: un testo tradotto non deve mai poter aprire un tag (avvisi CodeQL 22-34)."""
    from vabs import i18n_en, i18n_web, languages
    for c, cat in {"en": i18n_en.WEB, **{c: i18n_web.catalog(c) for c in ("es", "fr", "de", "pt", "zh", "hi", "ar")}}.items():
        assert len(cat) > 500, (c, len(cat))
        assert not [v for v in cat.values() if any(x in v for x in "<>`")], c
    for bad in ("Zapisz<img src=x onerror=alert(1)>", "Zapisz&lt;b", "Zapisz`"):
        assert languages.check("Salva", bad) == "", bad


def test_numeri_cinesi():
    want = {"0": "零", "10": "十", "15": "十五", "110": "一百一十", "1005": "一千零五", "1050": "一千零五十", "10010": "一万零一十", "2026": "二千零二十六",
            "123456789": "一亿二千三百四十五万六千七百八十九", "-3.05": "负三点零五", "007": "零零七"}
    assert {k: mandarin.number(k) for k in want} == want
    assert mandarin.words("2026年 有 25% 在 14:05 和 1,250 个") == "二零二六年有百分之二十五在十四点零五分和一千二百五十个"
    assert [mandarin.words(t) for t in ("08:05", "00:00", "00:05", "2026-01-05")] == ["八点零五分", "零点", "零点零五分", "二零二六年一月五日"]   # non «零八点»
    assert mandarin.words("9:00 开始") == "九点开始" and "维诶必艾丝" in mandarin.words("V.A.B.S 你好")


def test_pronuncia_cinese():
    if not mandarin.available():
        print("     (pypinyin non installato: salto)")
        return
    got = mandarin.sounds("你好。头发很长,他长得很高!")
    assert got[0] == ["n", "i", "2", "h", "ao", "3", "。"] and len(got) == 2
    assert " ".join(got[1]).startswith("t ou 2 f a") and "ch ang 2" in " ".join(got[1]) and "zh ang 3" in " ".join(got[1])
    assert mandarin.sounds("绿色的女孩")[0][:3] == ["l", "v", "4"]
    assert mandarin.sounds("请打开 index.html") is None and mandarin.sounds("...") is None   # mai saltare parole in silenzio
    import pypinyin
    with mock.patch.object(pypinyin, "load_phrases_dict", side_effect=AssertionError("dizionario ricaricato")):
        assert mandarin.sounds("很长")   # si carica una volta sola: a ogni frase costava secondi su un PC lento
    known = set("Ø b p m f d t n l g k h j q x zh ch sh r z c s y w a o e ai ei ao ou an en ang eng ong i ia ie iao iu ian in iang ing iong u ua uo uai ui uan un uang ueng "
                "v ve van vn er ue 1 2 3 4 5".split()) | set(mandarin.STOPS)
    for cp in range(0x4E00, 0x9FA6, 7):
        for s in mandarin.sounds(chr(cp)) or []:
            assert set(s) <= known, (chr(cp), s)


def test_voce_cinese_agganciata():
    """Con pypinyin parla la voce del PC senza il modello da 84 MB del motore; senza, o con parole latine, parla il browser."""
    class Engine:
        said = []

        def synthesize_wav(self, text, w, syn_config=None):
            self.said.append(self._chinese_phonemizer.phonemize(text)); w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(b"\0\0")
    engine = Engine()
    fake = mock.Mock(PiperVoice=mock.Mock(load=lambda p: engine), SynthesisConfig=lambda **k: None)
    with mock.patch.object(tts, "_piper", lambda: fake), mock.patch.object(tts, "available", lambda v=None: True), mock.patch.object(tts, "_CACHE", {}):
        with mock.patch.object(mandarin, "available", lambda: False):
            assert tts.voices_for("zh") == () and in_lang("zh", lambda: tts.synth("你好")) is None
        if mandarin.available():
            assert tts.voices_for("zh") == (table.VOICES["zh"][0],) and in_lang("zh", lambda: tts.synth("你好"))[:4] == b"RIFF" and engine.said[0][0][:3] == ["n", "i", "2"]
            assert in_lang("zh", lambda: tts.synth("请打开 index.html")) is None and len(engine.said) == 1


def test_frase_di_avvio_cinese_e_hindi():
    for c, phrase in (("zh", "助手 醒醒"), ("hi", "एजेंट जागो")):
        assert in_lang(c, lambda: (wakeword.phrase_for({}), wakeword.model_name())) == (phrase, table.WAKE[c][0]), c
        assert wakeword.matches(f"x {phrase} y", phrase) and not wakeword.matches(phrase.split()[0], phrase)
    assert in_lang("ar", lambda: wakeword.phrase_for({})) == "agent wake up"
    seen = []
    with mock.patch.object(wakeword, "recognize", lambda m, p, ch, decoy=None: seen.append(decoy) or "एजेंट देर जागा"):
        assert in_lang("hi", lambda: wakeword.confirmed(None, "एजेंट जागो", [b""])) is False and "देर" in seen[0]
    assert languages.wake("hi")[2] == ()   # le esche stanno solo nel secondo ascolto


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    good = 0
    for t in tests:
        try:
            t(); good += 1; print("ok  ", t.__name__)
        except Exception as e:  # noqa: BLE001
            print("FAIL", t.__name__, type(e).__name__, str(e)[:600])
    print(f"test_fix309: {good}/{len(tests)}")
    sys.exit(0 if good == len(tests) else 1)
