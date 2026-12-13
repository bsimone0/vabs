"""
vabs/calc.py — Conti semplici senza modelli (collaudo C7/F4/J2).

«quanto fa 17 per 23?» → «391»: zero token, sempre giusto, anche offline o con le quote gratuite finite (il 3B locale
rispondeva «36.15»). Solo se TUTTO il messaggio è un conto (numeri, + − × ÷ ^, parentesi, parole italiane): altrimenti None
e decide il solito instradamento. Valutazione con `ast` (nessun eval), esponenti e risultati limitati.

  answer("quanto fa 7 per 8? solo il numero")  -> "56"
  answer("12 diviso 5")                         -> "2,4"
  answer("scrivi una funzione che moltiplica")  -> None
"""
from __future__ import annotations

import ast
import operator
import re
from typing import Any, Callable

__all__ = ["answer", "clock"]

_PREFIX = re.compile(r"^\s*(?:(?:dimmi\s+)?quanto\s+(?:fa|fanno|è|e'|vale|viene)|calcola(?:mi)?|risultato\s+di|"
                     r"(?:what(?:'s|\s+is)|how\s+much\s+is|calculate|compute))\s*:?\s*", re.I)   # anche in inglese
_SUFFIX = re.compile(r"[\s?!.,;]*(?:\(?\s*(?:rispondi\s+)?(?:solo|soltanto)\s+(?:col|con\s+il|il)\s+(?:numero|risultato)\s*\)?|"
                     r"\(?\s*(?:just|only)\s+the\s+(?:number|result)\s*\)?)?[\s?!.]*$", re.I)
_WORDS = [
    (r"\bmoltiplicato\s+per\b|\bper\b|\bmultiplied\s+by\b|\btimes\b|(?<=\d)\s*[x×]\s*(?=[\d(])|\*", "*"),
    (r"\bdiviso\s+per\b|\bdiviso\b|\bdivided\s+by\b|÷|/|(?<=\d)\s*:\s*(?=[\d(])", "/"),
    (r"\bpiù\b|\bpiu\b|\bplus\b|\+", "+"),
    (r"\bmeno\b|\bminus\b|−|–", "-"),
    (r"\belevato\s+(?:alla|al)\b|\bto\s+the\s+power\s+of\b|\^", "**"),
]
_ONLY = re.compile(r"^[\d\s.+\-*/()]+$")
_OPS: dict[type, Callable[..., Any]] = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
_MAX = 10 ** 30


def _eval(node: ast.AST) -> Any:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 100 or abs(a) > 10 ** 6):
            raise ValueError("esponente troppo grande")
        r = _OPS[type(node.op)](a, b)
        if isinstance(r, complex) or abs(r) > _MAX:
            raise ValueError("fuori scala")
        return r
    raise ValueError("non è un conto")


def _fmt(v: float) -> str:
    if isinstance(v, int) or float(v).is_integer():
        return str(int(v))
    from . import i18n
    return f"{v:.10g}" if i18n.is_en() else f"{v:.10g}".replace(".", ",")   # decimali all'italiana (in inglese col punto)


_GIORNI = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
_MESI = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
         "novembre", "dicembre")
_PLEASE = r"(?:(?:ehi|ciao|scusa|senti)[\s,]+)?(?:(?:v\.?a\.?b\.?s|vabs|agente)[\s,]+)?(?:mi\s+)?(?:(?:sai|puoi)\s+)?(?:dir(?:e|mi)\s+|dimmi\s+|dici\s+)?"
_TIME_Q = re.compile(_PLEASE + r"(?:che\s+ore\s+sono|che\s+ora\s+(?:è|e'|e)|l'ora(?:\s+esatta)?|l'orario|ora\s+esatta)"
                     r"(?:\s+(?:adesso|ora|in\s+questo\s+momento))?[\s?!.]*$", re.I)
_DATE_Q = re.compile(_PLEASE + r"(?:che\s+giorno\s+(?:è|e'|e|siamo)|che\s+data\s+(?:è|e'|e|abbiamo)|quanti\s+ne\s+abbiamo|"
                     r"la\s+data(?:\s+di\s+oggi)?|che\s+giorno\s+della\s+settimana\s+(?:è|e'|e|siamo))"
                     r"(?:\s+(?:oggi|adesso|ora))?(?:\s+oggi)?[\s?!.]*$", re.I)

_DAYS_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
              "December")
_PLEASE_EN = r"(?:(?:hey|hi)[\s,]+)?(?:(?:v\.?a\.?b\.?s|vabs|agent)[\s,]+)?(?:(?:can|could)\s+you\s+tell\s+me\s+|tell\s+me\s+)?"
_TIME_EN = re.compile(_PLEASE_EN + r"(?:what\s+time\s+is\s+it|what(?:'s|\s+is)\s+the\s+time|the\s+time)(?:\s+now)?[\s?!.]*$", re.I)
_DATE_EN = re.compile(_PLEASE_EN + r"(?:what\s+day\s+is\s+(?:it|today)|what(?:'s|\s+is)\s+(?:the\s+date|today'?s\s+date)|"
                      r"the\s+date|what\s+is\s+today)(?:\s+today)?[\s?!.]*$", re.I)


def clock(text: str, now: Any = None) -> str | None:
    """«che ore sono?», «che giorno è oggi?» → orologio del PC, senza modelli (la voce diceva un'ora SBAGLIATA in 29 s)."""
    import datetime as _dt
    t = (text or "").strip()
    if not t or len(t) > 80:
        return None
    now = now or _dt.datetime.now()
    data = f"{_GIORNI[now.weekday()]} {now.day} {_MESI[now.month - 1]} {now.year}"
    if _TIME_Q.match(t):
        return f"Sono le {now:%H:%M}."
    if _DATE_Q.match(t):
        return f"Oggi è {data}."
    if _TIME_EN.match(t):
        return f"It's {now:%H:%M}."
    if _DATE_EN.match(t):
        return f"Today is {_DAYS_EN[now.weekday()]}, {_MONTHS_EN[now.month - 1]} {now.day}, {now.year}."
    return None


def answer(text: str) -> str | None:
    """Il risultato se il messaggio è SOLO un conto (o una domanda su ora/data), altrimenti None."""
    t = (text or "").strip()
    if not t or len(t) > 160:
        return None
    if (c := clock(t)) is not None:
        return c
    asked = bool(_PREFIX.match(t))
    t = _SUFFIX.sub("", _PREFIX.sub("", re.sub(r"\s*=\s*\??\s*$", "", t)))
    if not asked and not re.search(r"[+*×÷^]|\d\s*x\s*\d|\b(?:per|più|piu|diviso|meno|elevato|times|plus|minus|divided)\b", t, re.I):
        return None   # «1-2», «3-4», «10:30», «12/05» da soli sono scelte, intervalli, orari e date: non conti
    t = re.sub(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+)(?![\d.])", lambda m: m.group(1).replace(".", ""), t)   # 1.000 = mille
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)          # 2,5 → 2.5
    for pat, sym in _WORDS:
        t = re.sub(pat, f" {sym} ", t, flags=re.I)
    t = t.replace("* *", "**")
    if not _ONLY.match(t) or not re.search(r"\d", t) or not re.search(r"\d\s*(?:\*\*|[+\-*/])\s*[\d(\-]", t):
        return None
    try:
        return _fmt(_eval(ast.parse(t.strip(), mode="eval").body))
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError, RecursionError):
        return None
