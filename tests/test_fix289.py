"""fix289 — Le cinque lingue più parlate (inglese, cinese, hindi, spagnolo, arabo): di serie nell'app e nel README pubblico."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests import stubs  # noqa: F401
from vabs import i18n, i18n_en, i18n_web, i18n_world, languages, memory, tts  # noqa: F401

FIVE = ("en", "zh", "hi", "es", "ar")
NEW = ("zh", "hi", "ar")
LETTERS = {"zh": r"[\u4e00-\u9fff]", "hi": r"[\u0900-\u097f]", "ar": r"[\u0600-\u06ff]"}


def _vuota():
    """Cartella dati vuota: conta solo ciò che è di serie."""
    d = tempfile.mkdtemp()
    return mock.patch.dict(os.environ, {"XDG_DATA_HOME": d, "VABS_LANG": ""})


def test_le_cinque_ci_sono_sempre():
    with _vuota(), mock.patch.object(i18n, "_override", None):
        assert set(FIVE) <= {*i18n.LANGS, *i18n.extras()} and set(languages.SHIPPED) == set(NEW) == set(i18n_world.CATALOGS)
        rows = {x["c"]: x for x in languages.page_list()}
        assert {c: rows[c]["n"] for c in NEW} == {"zh": "中文", "hi": "हिन्दी", "ar": "العربية"} and [c for c in NEW if rows[c]["r"]] == ["ar"]
        assert not {"arabo", "cinese", "hindi"} & set(languages.addable())
        for header, code in (("zh-CN,zh;q=0.9", "zh"), ("zh-TW", "zh"), ("hi-IN,en;q=0.5", "hi"), ("ar-EG,ar;q=0.8", "ar"), ("ja,en", "en")):
            assert i18n.from_accept(header) == code, header
        for c in NEW:
            assert languages.catalog(c) is i18n_world.CATALOGS[c] or languages.catalog(c) == i18n_world.CATALOGS[c]
            assert i18n.english_name(c) in ("Chinese", "Hindi", "Arabic") and languages.whisper(c) == c


def test_cataloghi():
    """Passano dallo stesso filtro delle lingue aggiunte: niente HTML, segnaposto, comandi e nomi intatti; e sono davvero in quella lingua."""
    for c, cat in i18n_world.CATALOGS.items():
        assert set(cat) == set(i18n_en.WEB) == set(i18n_web.ES), (c, set(i18n_en.WEB) ^ set(cat))
        assert not [k for k, v in cat.items() if not languages.check(k, v)], c
        assert not [v for v in cat.values() if v in cat and cat[v] != v], c                       # tradurre due volte non cambia niente
        assert all(v.count("\n") == k.count("\n") for k, v in cat.items()), c
        assert all((k[0] == " ") == (v[0] == " ") for k, v in cat.items()), c
        assert sum(bool(re.search(LETTERS[c], v)) for v in cat.values()) > 0.98 * len(cat), c
        assert not [v for v in cat.values() if re.search(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069<>`]", v)], c   # niente caratteri che capovolgono il testo


def test_scelta_dall_app():
    with _vuota(), mock.patch.object(i18n, "_override", None):
        import contextvars

        def go(c):
            i18n.use(c)
            assert i18n.web_lang() == c and i18n.lang() == "en" and i18n.english_name(c) in i18n.reply_rule()
            assert json.loads(i18n.web_catalog_json())["Salva"] == i18n_world.CATALOGS[c]["Salva"] == i18n.web_t("Salva")
        for c in NEW:
            contextvars.copy_context().run(go, c)


def test_voce():
    """L'arabo ha una voce libera; per cinese e hindi non ce n'è una con una licenza adatta: legge il browser."""
    assert tts.voices_for("ar") and not tts.voices_for("zh") and not tts.voices_for("hi")


def test_di_serie_non_si_toglie():
    src = (ROOT / "vabs/tools_ext.py").read_text(encoding="utf-8")
    assert "code in languages.BUILTIN or code in languages.SHIPPED" in src


def _readme() -> dict[str, Path]:
    for d in (ROOT / "pubblico", ROOT):
        if (d / "README.zh.md").is_file():
            return {c: d / ("README.md" if c == "en" else f"README.{c}.md") for c in (*FIVE, "it")}
    return {}


def test_readme_nelle_cinque_lingue():
    """Stessa struttura, stessi comandi e stessi collegamenti dell'inglese: una traduzione non può restare indietro senza che si veda."""
    files = _readme()
    assert files and all(p.is_file() for p in files.values()), files
    def shape(p):
        t = p.read_text(encoding="utf-8")
        blocks = re.findall(r"^```.*?^```", t, flags=re.S | re.M)
        body = re.sub(r"^```.*?^```", "", t, flags=re.S | re.M)
        cmds = sorted(re.sub(r"\s*#.*", "", x).strip() for b in blocks for x in b.splitlines()[1:-1] if re.sub(r"\s*#.*", "", x).strip())
        return {"titoli": [m.count("#") for m in re.findall(r"^#+(?= )", body, flags=re.M)], "blocchi": len(blocks), "comandi": cmds,
                "righe di tabella": len(re.findall(r"^\|", body, flags=re.M)), "web": sorted(set(re.findall(r"https?://[^\s)>\]\"`]+", t)))}
    en = shape(files["en"])
    for c in ("zh", "hi", "es", "ar"):
        got = shape(files[c])
        for k in en:
            assert got[k] == en[k], (c, k, [x for x in got[k] if x not in en[k]][:4] if isinstance(got[k], list) else got[k], [x for x in en[k] if x not in got[k]][:4] if isinstance(en[k], list) else en[k])
    for c, p in files.items():
        t = p.read_text(encoding="utf-8")
        assert all(f"README.{x}.md" in t for x in ("zh", "hi", "es", "ar", "it") if x != c) and (c == "en" or "(README.md)" in t), c
        for anchor in re.findall(r"\]\(#([^)]+)\)", t):
            assert f'id="{anchor}"' in t or anchor in [re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", t, flags=re.M)], (c, anchor)


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    good = 0
    for t in tests:
        try:
            t(); good += 1; print("ok  ", t.__name__)
        except Exception as e:  # noqa: BLE001
            print("FAIL", t.__name__, type(e).__name__, str(e)[:600])
    print(f"test_fix289: {good}/{len(tests)}")
    sys.exit(0 if good == len(tests) else 1)
