"""fix289 — Le cinque lingue più parlate (inglese, cinese, hindi, spagnolo, arabo): di serie nell'app e nel README pubblico."""
from __future__ import annotations

import json
import os
import re
import shutil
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
    """Arabo e (fix309) cinese hanno una voce libera; per l'hindi non ce n'è una con una licenza adatta: legge il browser."""
    assert tts.voices_for("ar") and tts.voices_for("zh") and not tts.voices_for("hi")


def test_di_serie_non_si_toglie():
    src = (ROOT / "vabs/tools_ext.py").read_text(encoding="utf-8")
    assert "code in languages.BUILTIN or code in languages.SHIPPED" in src


def _readme() -> dict[str, Path]:
    for d in (ROOT / "pubblico", ROOT):
        if (d / "README.zh.md").is_file():
            return {c: d / ("README.md" if c == "en" else f"README.{c}.md") for c in (*FIVE, "it")}
    return {}


def test_pagina_scaricata_con_git_su_windows():
    """Git su Windows scrive \\r\\n: il browser li toglie prima di controllare l'impronta degli script, quindi la pagina va servita e firmata senza."""
    from tests.test_fix264 import Web, env, run
    from vabs import webui
    async def go():
        with env() as e:
            w = Web(e); d = e.root / "statici"; shutil.copytree(webui.STATIC, d)
            f = d / "index.html"; f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            with mock.patch.object(webui, "STATIC", d):
                _, h, body = await w.srv.handle(webui.Request("GET", "/", {}, b""))
            assert b"\r" not in body and h["Content-Security-Policy"] == webui.csp_for(body) and b"<script>" in body
    run(go())


def _shape(p: Path) -> dict:
    t = p.read_text(encoding="utf-8").replace("\u200e", "").replace("\u200f", "")
    blocks = re.findall(r"^```.*?^```", t, flags=re.S | re.M)
    body = re.sub(r"^```.*?^```", "", t, flags=re.S | re.M)
    cmds = sorted(re.sub(r"\s*#.*", "", x).strip() for b in blocks for x in b.splitlines()[1:-1] if re.sub(r"\s*#.*", "", x).strip())
    return {"titoli": [m.count("#") for m in re.findall(r"^#+(?= )", body, flags=re.M)], "blocchi": len(blocks), "comandi": cmds,
            "punti": len(re.findall(r"^\s*(?:-|\d+\.) ", body, flags=re.M)),
            "righe di tabella": len(re.findall(r"^\|", body, flags=re.M)), "web": sorted(set(re.findall(r"https?://[^\s)>\]\"`]+", t))),
            "codice": sorted({re.sub(r"\s+", " ", x) for x in re.findall(r"`([^`\n]+)`", body)})}


def _same(name: str, en: Path, other: Path, skip: tuple = ()) -> None:
    a, b = _shape(en), _shape(other)
    for k in a:
        if k in skip:
            continue
        less, more = ([x for x in a[k] if x not in b[k]], [x for x in b[k] if x not in a[k]]) if isinstance(a[k], list) else (a[k], b[k])
        assert a[k] == b[k], (name, k, "manca", less, "in più", more)


def _anchors(p: Path) -> None:
    """Ogni collegamento a un file o a un punto di una pagina porta davvero lì."""
    def ids(q: Path) -> set:
        t = q.read_text(encoding="utf-8")
        return set(re.findall(r'id="([^"]+)"', t)) | {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", t, flags=re.M)}
    for target in re.findall(r"\]\(([^)\s]+)\)", p.read_text(encoding="utf-8")):
        if re.match(r"[a-z]+:", target):
            continue
        f, _, anchor = target.partition("#")
        q = (p.parent / f) if f else p
        if not q.exists() and q.name in ("LICENSE", "guida.html") or f.startswith("docs/demo") or f.startswith("docs/app"):
            continue   # nel progetto privato stanno altrove: li controlla l'esportazione
        assert q.exists(), (p.name, target)
        assert not anchor or q.suffix != ".md" or anchor in ids(q), (p.name, target)


def test_readme_nelle_cinque_lingue():
    """Stessa struttura, stessi comandi e stessi collegamenti dell'inglese: una traduzione non può restare indietro senza che si veda."""
    files = _readme()
    assert files and all(p.is_file() for p in files.values()), files
    for c in ("zh", "hi", "es", "ar"):
        _same(c, files["en"], files[c], skip=("codice", "punti"))
    for c, p in files.items():
        t = p.read_text(encoding="utf-8")
        assert all(f"README.{x}.md" in t for x in ("zh", "hi", "es", "ar", "it") if x != c) and (c == "en" or "(README.md)" in t), c
        _anchors(p)


def test_altri_documenti_nelle_cinque_lingue():
    """Installazione, sicurezza, privacy, contributi: niente punto, comando o nome di file perso nella traduzione."""
    base = _readme()["en"].parent
    for name in ("SECURITY", "PRIVACY", "CONTRIBUTING", "docs/en/INSTALL"):
        en = base / f"{name}.md"
        for c in ("zh", "hi", "es", "ar"):
            p = base / (f"docs/{c}/INSTALL.md" if name.startswith("docs") else f"{name}.{c}.md")
            _same(f"{name} {c}", en, p)
            _anchors(p)
            head = p.read_text(encoding="utf-8").split("\n")[:6]
            assert sum("](" in x and "·" in x for x in head) == 1 and any(x.startswith("*") and x.endswith("*") and not x.startswith("**") for x in head), p


def test_guida_e_pagine_tecniche_nelle_cinque_lingue():
    """Guida, Windows, macOS, piattaforme, glossario e ultime modifiche: stessi comandi, link, righe di tabella e numero di test dell'inglese."""
    base = _readme()["en"].parent
    en = (base / "docs/guide.html").read_text(encoding="utf-8")
    tag = lambda t: re.findall(r"<(?!link)[a-z][a-z0-9]*", t[t.index("<body>"):t.index("<script>")])   # noqa: E731
    code = lambda t: sorted(re.findall(r"<code>(.*?)</code>", t))   # noqa: E731
    n = re.search(r"(\d+) automated test files", en)[1]
    for c in ("zh", "hi", "es", "ar"):
        for name in ("WINDOWS", "MACOS", "PLATFORMS"):
            _same(f"{name} {c}", base / f"docs/en/{name}.md", base / f"docs/{c}/{name}.md"); _anchors(base / f"docs/{c}/{name}.md")
        t = (base / f"docs/guide.{c}.html").read_text(encoding="utf-8")
        assert f'<html lang="{c}"' in t and ('dir="rtl"' in t) == (c == "ar") and code(t) == code(en) and sorted(tag(t)) == sorted(tag(en)), c
        assert re.findall(r'\["((?:[^"\\]|\\.)*)", ', t) == re.findall(r'\["((?:[^"\\]|\\.)*)", ', en), c   # comandi e opzioni delle tabelle
        assert next(x for x in t.splitlines() if "<code>tests/</code>" in x).count(n) == 1 and all(f'href="{g}"' in t for g in ("guide.html", "guida.html")), c
        glo = (base / f"docs/{c}/GLOSSARY.md").read_text(encoding="utf-8")
        term = lambda s: re.findall(r"(?m)^\| (.*?) \| (.*?) \| .*\|$", s)[1:]   # noqa: E731 - la tabella dei termini (quella delle scritte del terminale è solo IT/EN)
        want = term((base / "docs/GLOSSARY.md").read_text(encoding="utf-8"))
        assert len(want) > 20 and term(glo) == want, c
        new, old = ((base / f).read_text(encoding="utf-8") for f in (f"CHANGELOG.{c}.md", "CHANGELOG.md"))
        old = old[:old.index("## [0.7.2]")]
        assert re.findall(r"(?m)^## \[.*$", new) == re.findall(r"(?m)^## \[.*$", old) and new.count("\n- ") == old.count("\n- "), c
        assert sorted(re.findall(r"`[^`\n]+`", new)) == sorted(re.findall(r"`[^`\n]+`", old)), c
        _anchors(base / f"CHANGELOG.{c}.md")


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
