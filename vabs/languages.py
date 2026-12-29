"""
vabs/languages.py — lingue che V.A.B.S aggiunge da solo quando glielo si chiede.

«Aggiungi il polacco» (strumento add_language) oppure /lingua aggiungi polacco:
  1. l'app: i testi della pagina (i18n_en.WEB) li traducono i modelli gratuiti, a blocchi, e ogni testo passa da check;
  2. la voce che risponde: Piper, se ne esiste una con licenza libera (languages_table.VOICES); altrimenti legge il browser;
  3. la frase di avvio: se c'è un modello di ascolto libero e una frase provata (languages_table.WAKE); altrimenti resta quella inglese.
Poi la lingua compare nella finestra Lingua dell'app, come quelle di serie. Comandi e messaggi del programma restano in inglese.

Dal modello che traduce arrivano SOLO testi: niente HTML né virgolette dritte, stessi segnaposto e stessi comandi dell'originale. Nomi,
codici, fonti e impronte vengono sempre dalla tabella del programma (il nome della lingua finisce nelle istruzioni ai modelli: nessuno
deve poterlo scrivere). I testi stanno in data_dir/lingue/<codice>.json e si ricontrollano a ogni lettura: un file toccato da altri
non porta codice nella pagina.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable

from .config import data_dir
from .languages_table import ALIASES, LANGUAGES, NO_WHISPER, RTL, VOICES, WAKE

BUILTIN = {"it": ("Italiano", "Italian", "italiano"), "en": ("English", "English", "inglese"), "es": ("Español", "Spanish", "spagnolo"),
           "fr": ("Français", "French", "francese"), "de": ("Deutsch", "German", "tedesco"), "pt": ("Português", "Portuguese", "portoghese")}
SHIPPED = ("zh", "hi", "ar")   # già tradotte nel programma (i18n_world.py); per il resto valgono come quelle aggiunte: voce e scrittura dalla tabella
BLOCK = 40        # testi per richiesta: sta anche nei modelli gratuiti con poco spazio
PARALLEL = 3      # richieste insieme (le quote gratuite sono al minuto)
ROUNDS = 4        # i testi scartati si richiedono, ogni volta a blocchi più piccoli
LABEL = 12        # lettere che stanno in un riquadro del pannello
ENOUGH = 0.9      # sotto il 90% dei testi la lingua non si mostra (quelli che mancano restano in inglese)
WRONG = 0.4       # un blocco con tanti testi rimasti in italiano o in inglese non è stato tradotto
PLACE = re.compile(r"\{\w*\}")
KEEP = re.compile(r"V\.A\.B\.S|Claude|\bChat\b|\bCode\b|(?<![\w/])/[a-z]+|--[a-z]+(?:-[a-z]+)*")   # nomi e comandi che restano uguali
JOINERS = "\u200c\u200d"   # servono a scrivere persiano e lingue indiane (e a certe emoji)
PROMPT = ("You translate the texts of an app called V.A.B.S (a coding assistant) from Italian into {name} ({own}).\n"
          "You get numbered lines: the Italian text, then the English version for context. Answer with ONLY one flat JSON object, number -> {name} text.\n"
          "Example. Lines: 0: \"Ferma\" (en: \"Stop\")  1: \"Salva\" (en: \"Save\"). Answer: {{\"0\": \"<{name} for Stop>\", \"1\": \"<{name} for Save>\"}}\n"
          "Rules: natural, short interface language; informal «you»; buttons and labels no longer than the English ones when possible.\n"
          "Keep exactly as they are: {{0}} {{1}}, V.A.B.S, Claude, Chat, Code, words that start with / or --, emoji and symbols.\n"
          "No HTML, no straight double quotes inside a text, no comments, no missing numbers, never repeat the Italian or the English.")


class LanguageError(ValueError):
    """Motivo da mostrare così com'è (italiano; lo traduce chi lo mostra)."""


# ---------------------------------------------------------------- tabella
SAME = {"nb": "no", "nn": "no", "fil": "tl", "iw": "he", "in": "id", "sh": "sr"}   # sigle dei browser diverse dalle nostre


def from_tag(tag: str) -> str:
    """«pl-PL» → pl, «nb-NO» → no, «fil-PH» → tl: la sigla usata qui (anche se la lingua non c'è)."""
    first = str(tag or "").strip().lower().replace("_", "-").split("-")[0]
    return SAME.get(first, first[:2])


def _key(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(c)).strip(" .,;:!?«»\"'")


def _names() -> dict[str, str]:
    out = {_key(n): c for c, v in {**BUILTIN, **LANGUAGES}.items() for n in v[:3]}
    return {**out, **{_key(k): c for k, c in ALIASES.items()}}


def find(word: str) -> str:
    """Codice dal nome (italiano, inglese o il suo) o dal codice: «polacco», «Polish», «polski», «pl», «lingua polacca». '' = non c'è."""
    w, names = _key(word or ""), _names()
    if w in names:
        return names[w]
    code = w.replace("_", "-").split("-")[0]
    if re.fullmatch(r"[a-z]{2}(-[a-z0-9]{2,8})*", w.replace("_", "-")) and (code in LANGUAGES or code in BUILTIN):
        return code   # solo se è TUTTO ciò che è stato scritto: «la lingua…» non è il latino
    for x in re.split(r"[\s.,;:!?()«»\"']+", w):
        for y in (x, x[:-1] + "o"):   # «polacca» → «polacco»
            if y in names:
                return names[y]
    return ""


def names(code: str) -> tuple[str, str, str]:
    """(nome suo, inglese, italiano)."""
    v = BUILTIN.get(code) or LANGUAGES[code]
    return v[0], v[1], v[2]


def english_name(code: str) -> str:
    return names(code)[1]


def voices(code: str) -> tuple[str, ...]:
    return (VOICES[code][0],) if code in VOICES else ()


def voice_files(name: str) -> tuple[str, str, str] | None:
    """(cartella nel repository delle voci, impronta della voce, impronta della sua configurazione) come tts.FILES."""
    for voice, onnx, conf, _mb in VOICES.values():
        if voice == name:
            loc, who, quality = name.split("-")
            return f"{loc.split('_')[0]}/{loc}/{who}/{quality}/", onnx, conf
    return None


def wake(code: str) -> tuple[tuple[str, str, int], str, tuple[str, ...]] | None:
    """(modello di ascolto, frase di avvio, parole-esca), come in wakeword; None = si usa la frase inglese."""
    if code not in WAKE:
        return None
    name, sha, mb, phrase, decoy = WAKE[code]
    return (name, sha, mb), phrase, decoy


def wake_phrases() -> frozenset[str]:
    return frozenset(v[3] for v in WAKE.values())


def whisper(code: str) -> str:
    """Lingua da dare al trascrittore locale: quella scelta se la conosce, altrimenti inglese."""
    return code if code in BUILTIN or (code in LANGUAGES and code not in NO_WHISPER) else "en"


# ---------------------------------------------------------------- testi
def check(source: str, text: Any) -> str:
    """Il testo tradotto, ripulito; '' se non è affidabile. È la barriera tra il modello che traduce e la pagina."""
    if not isinstance(text, str):
        return ""
    t = " ".join(unicodedata.normalize("NFC", text).split())
    if t.count('"') % 2:
        return ""
    while '"' in t:   # le virgolette dritte uscirebbero dagli attributi della pagina
        t = t.replace('"', "“", 1).replace('"', "”", 1)
    if any(c in "<>&`\\" or (unicodedata.category(c)[0] == "C" and c not in JOINERS) for c in t):
        return ""     # HTML, caratteri di controllo, caratteri che capovolgono la direzione del testo
    if sorted(PLACE.findall(t)) != sorted(PLACE.findall(source)) or re.search(r"[{}]", PLACE.sub("", t)):
        return ""
    if not any(all(t.count(k) >= x.count(k) for k in KEEP.findall(x)) for x in (source, catalog_keys().get(source, source))):
        return ""     # un comando tradotto non funzionerebbe: vale il nome italiano (/annulla) o quello inglese (/undo)
    if any(c.isalpha() for c in source) and not any(c.isalpha() for c in t) or len(t) > 3 * len(source) + 24:
        return ""
    lead = re.match(r"[^\w«(\[{/]*", source)
    mark = (lead.group(0) if lead else "").strip()
    if mark and not t.startswith(mark):   # l'emoji o il segno iniziale lo rimettiamo noi: in alcune scritte è l'unica icona
        t = f"{mark} {t.lstrip(mark + ' ')}"
    return t


def catalog_keys() -> dict[str, str]:
    from .i18n_en import WEB
    return WEB


def folder() -> Path:
    return data_dir() / "lingue"


def _read(code: str) -> dict[str, Any]:
    """Il file di una lingua coi soli testi validi e ancora usati dalla pagina; {} se non c'è o è rovinato."""
    try:
        d = json.loads((folder() / f"{code}.json").read_text(encoding="utf-8"))
        texts = d.get("texts")
    except (OSError, ValueError, AttributeError):
        return {}
    keys = catalog_keys()
    good = {k: t for k, v in (texts if isinstance(texts, dict) else {}).items() if k in keys and (t := check(k, v))}
    return {"ready": d.get("ready") is True, "texts": good}


def _write(code: str, texts: dict[str, str], ready: bool) -> None:
    d = folder()
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = d / f"{code}.json.tmp"
    tmp.write_text(json.dumps({"code": code, "made": time.strftime("%Y-%m-%d"), "ready": ready, "texts": texts}, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, d / f"{code}.json")


_CACHE: dict[str, Any] = {"key": None, "val": {}}


def added() -> dict[str, dict[str, str]]:
    """Lingue pronte oltre a BUILTIN: codice → testi. Quelle di serie (SHIPPED) e quelle aggiunte dall'utente, rilette solo se i file cambiano (l'app, la voce e il terminale sono processi diversi)."""
    d = folder()
    try:
        stamp = tuple(sorted((e.name, s.st_mtime_ns, s.st_size) for e in os.scandir(d) if e.name.endswith(".json") for s in [e.stat()]))
    except OSError:
        stamp = ()
    key = (str(d), stamp)
    if _CACHE["key"] != key:
        val = {}
        for name, *_ in stamp:
            code = name[:-5]
            if code in LANGUAGES and (r := _read(code)) and r["ready"]:
                val[code] = r["texts"]
        _CACHE.update(key=key, val=val)
    if not SHIPPED:
        return dict(_CACHE["val"])
    from .i18n_world import CATALOGS
    return {**_CACHE["val"], **{c: CATALOGS[c] for c in SHIPPED}}


def added_names() -> dict[str, str]:
    return {c: LANGUAGES[c][0] for c in added()}


def catalog(code: str) -> dict[str, str]:
    return added().get(code, {})


def exists(code: str) -> bool:
    """C'è un file di questa lingua, anche solo cominciato."""
    return code in LANGUAGES and (folder() / f"{code}.json").is_file()


def addable() -> list[str]:
    """Nomi (italiani; inglesi con l'interfaccia in inglese) delle lingue che si possono ancora aggiungere."""
    from . import i18n
    here = added()
    return sorted(names(c)[1 if i18n.is_en() else 2] for c in LANGUAGES if c not in here)


def page_list() -> list[dict[str, Any]]:
    """Per la pagina: sigla, nome, locale, bandiera, scrittura da destra."""
    return [{"c": c, "n": LANGUAGES[c][0], "l": LANGUAGES[c][3], "f": LANGUAGES[c][4], "r": c in RTL} for c in sorted(added(), key=lambda c: LANGUAGES[c][0].casefold())]


# ---------------------------------------------------------------- traduzione
def _pairs(raw: str) -> dict[str, str]:
    """Le coppie numero → testo della risposta; se il JSON è mozzato si tengono quelle intere."""
    def text(v: Any) -> Any:   # qualche modello risponde {"it": …, "en": …, "pl": …}: vale la voce in più
        more = [x for k, x in v.items() if k not in ("it", "en")] if isinstance(v, dict) else [v]
        return more[0] if len(more) == 1 else None
    a, b = raw.find("{"), raw.rfind("}")
    try:
        d = json.loads(raw[a:b + 1])
        return {str(k): t for k, v in d.items() if isinstance(t := text(v), str)} if isinstance(d, dict) else {}
    except ValueError:
        out = {}
        for k, v in re.findall(r'"(\d+)"\s*:\s*("(?:[^"\\]|\\.)*")', raw):
            try:
                out[k] = json.loads(v)
            except ValueError:
                continue
        return out


def _script(text: str) -> set[str]:
    return {unicodedata.name(c, "?").split()[0].split("-")[0] for c in text if c.isalpha()}


def _translated(code: str, got: dict[str, str]) -> bool:
    """Il blocco è davvero in quella lingua? Quasi niente uguale all'italiano o all'inglese, e nell'alfabeto giusto."""
    en, long = catalog_keys(), {k: v for k, v in got.items() if len(k) > 12}
    if not long:
        return True
    if sum(v in (k, en.get(k)) for k, v in long.items()) > WRONG * len(long):
        return False
    alphabet = _script(LANGUAGES[code][0])
    return "LATIN" in alphabet or sum(bool(_script(v) - {"LATIN"}) for v in long.values()) > (1 - WRONG) * len(long)


def _label(key: str, en: str) -> bool:
    """Nome di un pulsante o di un riquadro: deve restare corto."""
    return len(key) <= LABEL and len(en) <= LABEL and key[:1].isupper()


async def _block(router: Any, code: str, keys: list[str], strict: bool = True) -> dict[str, str]:
    en, (own, name, _) = catalog_keys(), names(code)
    ask = "\n".join(f"{i}: {json.dumps(k, ensure_ascii=False)} (en: {json.dumps(en[k], ensure_ascii=False)}{f', at most {LABEL} letters' if _label(k, en[k]) else ''})"
                    for i, k in enumerate(keys))
    res = await router.chat([{"role": "system", "content": PROMPT.format(name=name, own=own)}, {"role": "user", "content": ask}],
                            task="smart", max_tokens=6000)
    pairs = _pairs(str(res.get("text") or ""))
    got = {k: t for i, k in enumerate(keys) if (t := check(k, pairs.get(str(i)))) and not (strict and _label(k, en[k]) and len(t) > LABEL)}
    return got if _translated(code, got) else {}


async def translate(router: Any, code: str, note: Callable[[str], None] = lambda s: None) -> dict[str, str]:
    """Traduce i testi che mancano e salva dopo ogni blocco: se la quota finisce o si preme Ferma, la volta dopo si riparte da lì."""
    old = _read(code)
    texts, ready = dict(old.get("texts") or {}), bool(old.get("ready"))
    keys = list(catalog_keys())
    gate = asyncio.Semaphore(PARALLEL)
    errors: list[str] = []

    async def one(chunk: list[str], strict: bool) -> None:
        async with gate:
            try:
                got = await _block(router, code, chunk, strict)
            except Exception as e:  # noqa: BLE001 — provider esauriti o rete assente: gli altri blocchi possono riuscire
                errors.append(str(e)[:300])
                return
            if got:
                texts.update(got)
                _write(code, texts, ready)
                note(f"{len(texts)}/{len(keys)}")

    for turn in range(ROUNDS):
        todo = [k for k in keys if k not in texts]
        size = max(BLOCK >> turn, 6)
        if not todo:
            break
        before = len(texts)
        await asyncio.gather(*(one(todo[i:i + size], turn < 2) for i in range(0, len(todo), size)))   # alla fine meglio un nome lungo che uno in inglese
        if len(texts) == before and errors:
            break   # nessun modello risponde: insistere consuma e basta
    if len(texts) < ENOUGH * len(keys):
        from .i18n import tr
        raise LanguageError(tr("tradotti {0} testi su {1}: i modelli gratuiti non bastano adesso. Richiedila più tardi: riparte da qui, non da capo").format(len(texts), len(keys))
                            + (f" ({errors[-1]})" if errors else ""))
    _write(code, texts, True)
    return texts


# ---------------------------------------------------------------- aggiungere e togliere
_RUNNING: set[str] = set()   # una richiesta alla volta per lingua: due insieme pagherebbero due volte la quota


def plan(code: str) -> str:
    """Che cosa succede dicendo Sì (testo della conferma)."""
    from .i18n import tr
    v, w = VOICES.get(code), WAKE.get(code)
    return "\n".join([
        tr("Testi dell'app: {0}, tradotti dai modelli gratuiti e controllati dal programma (non da un madrelingua)").format(len(catalog_keys())),
        tr("Voce che risponde: {0}, gratuita, {1} MB da huggingface.co (impronta verificata)").format(v[0], v[3]) if v
        else tr("Voce che risponde: quella del browser (non ce n'è una libera da scaricare)"),
        tr("Frase di avvio: «{0}» (il modello, {1} MB, si scarica solo scegliendo la lingua sul PC con /lingua {2})").format(w[3], w[2], code) if w
        else tr("Frase di avvio: resta quella inglese, «agent wake up»"),
        tr("Dura 1-3 minuti.")])


async def add(router: Any, code: str, note: Callable[[str], None] = lambda s: None) -> dict[str, Any]:
    """Traduce e scarica. Restituisce {texts, total, voice, voice_error, wake}; LanguageError se la lingua non è utilizzabile."""
    from . import tts
    from .i18n import tr
    if code not in LANGUAGES:
        raise LanguageError(f"lingua fuori dalla tabella: {code}")
    if code in _RUNNING:
        raise LanguageError(tr("la sto già aggiungendo, manca poco"))
    _RUNNING.add(code)
    try:
        texts = await translate(router, code, note)
    finally:
        _RUNNING.discard(code)
    out: dict[str, Any] = {"texts": len(texts), "total": len(catalog_keys()), "voice": "", "voice_error": "", "wake": WAKE[code][3] if code in WAKE else ""}
    for v in voices(code):
        if not tts.installed():
            out["voice_error"] = tr("la voce locale (Piper) non è installata su questo PC")
            break
        try:
            await asyncio.to_thread(tts.download, v)
            out["voice"] = v
        except Exception as e:  # noqa: BLE001 — la lingua vale lo stesso: la voce si riscarica da sola quando serve
            out["voice_error"] = str(e)[:200]
    return out


def remove(code: str) -> bool:
    """Toglie i testi e ciò che era stato scaricato solo per quella lingua. False se non era stata aggiunta."""
    f = folder() / f"{code}.json"
    if code not in LANGUAGES or not f.is_file():
        return False
    f.unlink()
    if code in VOICES:
        for suffix in (".onnx", ".onnx.json"):
            (data_dir() / "voices" / (VOICES[code][0] + suffix)).unlink(missing_ok=True)
    if code in WAKE:
        shutil.rmtree(data_dir() / "vosk" / WAKE[code][0], ignore_errors=True)
    return True
