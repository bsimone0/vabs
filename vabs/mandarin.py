"""Pronuncia del cinese per la voce locale: caratteri -> pinyin per il modello «pinyin» di Piper.

Il motore vorrebbe un modello di altri 84 MB e librerie pesanti; qui basta pypinyin (MIT, 0,9 MB, solo tabelle). Un testo con parole latine
che non si sanno leggere torna None: lo legge la voce del browser, che mischia le due lingue. Mai saltare parole in silenzio."""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

INITIALS = ("zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h", "j", "q", "x", "r", "z", "c", "s", "y", "w")
STOPS = "。.？?！!—…、，,：:；; "
END = re.compile(r"(?<=[。！？!?…])|\n+")
DIGITS = "零一二三四五六七八九"
# lettere e nomi che capitano nelle risposte, scritti coi caratteri che suonano così
LETTERS = {"A": "诶", "B": "必", "C": "西", "D": "迪", "E": "伊", "F": "艾弗", "G": "吉", "H": "艾尺", "I": "艾", "J": "杰", "K": "开", "L": "艾勒", "M": "艾姆",
           "N": "恩", "O": "欧", "P": "屁", "Q": "丘", "R": "阿尔", "S": "艾丝", "T": "提", "U": "优", "V": "维", "W": "大不留", "X": "艾克斯", "Y": "歪", "Z": "贼德"}
NAMES = {"claude": "克劳德", "windows": "温豆斯", "linux": "里纳克斯", "ok": "欧开"}

LONG = {"很": "hěn", "太": "tài", "更": "gèng", "最": "zuì", "多": "duō", "不": "bù", "较": "jiào"}   # «很长» = lungo (cháng), non crescere (zhǎng)


def available() -> bool:
    try:
        import pypinyin  # noqa: F401
        return True
    except ImportError:
        return False


def _whole(n: int) -> str:
    """Un numero intero in caratteri, fino a 9999 9999 9999."""
    if n < 10:
        return DIGITS[n]
    for size, unit in ((10**8, "亿"), (10**4, "万"), (1000, "千"), (100, "百"), (10, "十")):
        if n >= size:
            high, low = divmod(n, size)
            head = ("" if size == 10 and high == 1 else _whole(high)) + unit
            return head + (("零" if low * 10 < size else "") + (_whole(low) if low >= 20 or low < 10 or size == 10 else "一" + _whole(low)) if low else "")
    return DIGITS[0]


def number(text: str) -> str:
    """«-3.05» -> «负三点零五»; anni, codici e numeri lunghi cifra per cifra."""
    sign, text = ("负", text[1:]) if text.startswith("-") else ("", text)
    whole, _, tail = text.partition(".")
    spelled = len(whole) > 12 or len(whole) > 1 and whole.startswith("0")
    out = "".join(DIGITS[int(c)] for c in whole) if spelled else _whole(int(whole))
    return sign + out + ("点" + "".join(DIGITS[int(c)] for c in tail) if tail else "")


def words(text: str) -> str:
    """Numeri, percentuali e sigle in caratteri cinesi. Ciò che resta in lettere latine non si sa leggere."""
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = re.sub(r"(?<![\d-])(\d{4})-(\d{1,2})-(\d{1,2})(?![\d-])", lambda m: f"{m[1]}年{int(m[2])}月{int(m[3])}日", text)
    text = re.sub(r"(?<!\d)(\d{4})(?=年)", lambda m: "".join(DIGITS[int(c)] for c in m[1]), text)
    text = re.sub(r"(?<![\d.])(\d{1,2}):(\d{2})(?!\d)", lambda m: f"{_whole(int(m[1]))}点" + (f"{number(m[2]) if m[2][0] != '0' else '零' + number(m[2][1])}分" if m[2] != "00" else ""), text)
    text = re.sub(r"(-?\d+(?:\.\d+)?)\s*[%％]", lambda m: "百分之" + number(m[1]), text)
    text = re.sub(r"(?<![\dA-Za-z])-?\d+(?:\.\d+)?|\d+", lambda m: number(m[0]), text)
    text = re.sub(r"[A-Za-z]+", lambda m: NAMES.get(m[0].lower(), m[0]), text)
    text = re.sub(r"(?<![A-Za-z])(?:[A-Z]\.){2,}[A-Z]?|(?<![A-Za-z])[A-Z]{1,5}(?![A-Za-z])", lambda m: "".join(LETTERS[c] for c in m[0] if c != "."), text)
    text = re.sub(r"[“”\"'‘’«»《》()（）\[\]【】·]", " ", text)
    return re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)   # gli spazi attorno a numeri e sigle non sono pause


def _split(syllable: str) -> list[str]:
    m = re.fullmatch(r"([a-zü]+?)([1-5])", syllable)
    if not m:
        return []
    base = m[1].replace("ü", "v")
    first = next((i for i in INITIALS if base.startswith(i) and base != i), "")
    return [first or "Ø", base[len(first):], m[2]]


@lru_cache(maxsize=1)
def _phrases() -> None:
    """Le nostre letture, una volta sola: pypinyin ogni volta rifà tutto il dizionario (secondi, su un PC lento)."""
    from pypinyin import load_phrases_dict
    load_phrases_dict({k + "长": [[v], ["cháng"]] for k, v in LONG.items()})


def sounds(text: str) -> list[list[str]] | None:
    """Fonemi frase per frase; None = c'è qualcosa che questa voce non sa leggere."""
    from pypinyin import Style, lazy_pinyin
    _phrases()
    text = words(text)
    if re.search(r"[A-Za-zÀ-ɏ]", text):
        return None
    out = []
    for sentence in filter(str.strip, END.split(text)):
        got: list[str] = []
        for syllable in lazy_pinyin(sentence.strip(), style=Style.TONE3, neutral_tone_with_five=True, tone_sandhi=True, errors=list):
            got += _split(syllable) or [c for c in syllable if c in STOPS]
        if any(c.isalpha() for c in got):
            out.append(got)
    return out or None


class Speaker:
    """Ciò che Piper chiama per i fonemi: prende il posto del suo, che scaricherebbe il modello da 84 MB."""

    def phonemize(self, text: str) -> list[list[str]]:
        return sounds(text) or []


def prepare(engine: Any) -> Any:
    engine._chinese_phonemizer = Speaker()
    return engine
