"""
test_fix124 — interfaccia in inglese (vabs/i18n.py + catalogo vabs/i18n_en.py): scelta della lingua, traduzione nel punto
in cui il testo si mostra (console, TUI, app web, aiuto della riga di comando), comandi e opzioni in inglese, frasi
senza modelli in inglese (conti, ora, annulla, ricorda), istruzione di lingua per Claude. In italiano non cambia niente.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import re
import string
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
__import__("tests.stubs")  # noqa: E402,F401  (openai/httpx finti)
from vabs import i18n  # noqa: E402
from vabs.i18n_en import EN, WEB  # noqa: E402
from tests import posix_mode   # noqa: E402
from tests import come_linux   # noqa: E402

IT_WORDS = re.compile(r"\b(della|delle|nella|sono|chiave|cartella|modelli|nessun[ao]?|perché|già|più|oppure|lavori)\b", re.I)


class Lang:
    """Lingua forzata per la durata di un blocco (VABS_LANG ha la precedenza su tutto)."""

    def __init__(self, code: str) -> None:
        self.code = code

    def __enter__(self) -> None:
        self.old = os.environ.get("VABS_LANG")
        os.environ["VABS_LANG"] = self.code

    def __exit__(self, *a: object) -> None:
        if self.old is None:
            os.environ.pop("VABS_LANG", None)
        else:
            os.environ["VABS_LANG"] = self.old


def test_choice_of_language() -> None:
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}, clear=False):
        os.environ.pop("VABS_LANG", None)
        i18n._override = None
        with mock.patch.dict(os.environ, {"LC_ALL": "", "LC_MESSAGES": "", "LANG": "it_IT.UTF-8"}):
            assert i18n.lang() == "it", "predefinita = lingua del SISTEMA (decisione utente 2026-12-18, fix169)"
        with mock.patch.dict(os.environ, {"LC_ALL": "", "LC_MESSAGES": "", "LANG": "en_US.UTF-8"}):
            assert i18n.lang() == "en"
            assert i18n.set_lang("it") == "it" and i18n.lang() == "it"   # scelta salvata > predefinita
            i18n._override = None
            assert i18n.lang() == "it", "la scelta deve restare per i prossimi avvii"
            saved = Path(d) / "vabs" / "lang"
            assert saved.read_text().strip() == "it" and posix_mode(saved, 0o600) == 0o600
            assert i18n.set_lang("xx") == i18n.set_lang("pl") == ""   # sconosciuta o non ancora aggiunta
            assert i18n.set_lang("fr") == "fr" and i18n.lang() == "en" and i18n.web_lang() == "fr" and saved.read_text().strip() == "fr"   # fix273: anche le aggiuntive, base inglese
            assert i18n.set_lang("it") == "it"
            os.environ["VABS_LANG"] = "en"
            assert i18n.lang() == "en", "VABS_LANG vince su tutto"
        i18n._override = None
    os.environ["VABS_LANG"] = "it"


def test_catalog_integrity() -> None:
    def fields(s: str) -> list[str] | None:
        try:
            return sorted(f for _, f, _, _ in string.Formatter().parse(s) if f is not None)
        except ValueError:   # testo con graffe che non è un formato (es. espressioni regolari): confronto esatto
            return None
    assert len(EN) > 900 and len(WEB) > 100, (len(EN), len(WEB))
    for it, en in EN.items():
        assert en.strip() and fields(it) == fields(en), it
        assert sorted(re.findall(r"\[/?[a-z ]*\]", it)) == sorted(re.findall(r"\[/?[a-z ]*\]", en)), it
    for it, en in WEB.items():
        assert sorted(re.findall(r"\{\d+\}", it)) == sorted(re.findall(r"\{\d+\}", en)), it
    secrets = re.compile(r"(sk-|gsk_|AIza|ghp_|xox[bp]-)[A-Za-z0-9]{8}")
    assert not any(secrets.search(x) for x in [*EN.values(), *WEB.values()]), "nessun segreto nel catalogo"


def test_translate_shown_text() -> None:
    with Lang("it"):
        assert i18n.tr("✓ Lingua dell'interfaccia: en") == "✓ Lingua dell'interfaccia: en"   # italiano: identico
    with Lang("en"):
        assert i18n.tr("Sì") == "Yes"
        assert i18n.tr("✓ Lingua: English") == "✓ Language: English"         # segnaposto
        assert i18n.tr("[bold yellow]Procedere? [y/N] [/]") == "[bold yellow]Proceed? [y/N] [/]"
        assert i18n.tr("  … ragiona  ") .strip() == "… thinking"                                  # spazi ai bordi
        assert i18n.tr("Sì\n\nPulisci") == "Yes\n\nClear"                                        # riga per riga
        assert i18n.tr("parola-che-non-esiste") == "parola-che-non-esiste"                       # mai un errore
        assert i18n.t("✓ Lingua: {0}").format("Italiano") == "✓ Language: Italiano"
        from rich.table import Table
        tb = Table(title="Router LLM")
        tb.add_column("chiave")
        tb.add_row("Sì")
        out = i18n.tr(tb)
        assert out.title == "LLM router" and out.columns[0].header == "key" and out.columns[0]._cells == ["Yes"]


def test_console_and_streams() -> None:
    with Lang("en"):
        buf = io.StringIO()
        con = i18n.console(file=buf, width=120, color_system=None)
        con.print("[bold yellow]Procedere? [y/N] [/]")
        assert "Proceed?" in buf.getvalue() and "Procedere" not in buf.getvalue()   # [y/N] è markup per rich
        raw = io.StringIO()
        s = i18n._TrStream(raw)
        s.write("Sì\nPulisci")
        s.flush()
        assert raw.getvalue() == "Yes\nClear"
        assert i18n.raw_stream(s) is raw
    with Lang("it"):
        before = sys.stdout
        i18n.install_streams()
        assert sys.stdout is before, "in italiano stdout non si tocca"


def test_commands_in_english() -> None:
    assert i18n.norm_command("/undo list") == "/annulla lista"
    assert i18n.norm_command("/key gemini remove") == "/chiave gemini remove"   # solo la prima parola dopo il comando
    assert i18n.norm_command("/diagnostics live") == "/diagnostica live"
    assert i18n.norm_command("/watch remove /tmp") == "/watch remove /tmp", "/watch ha già il suo «remove»"
    assert i18n.norm_command("/history closed") == "/history chiuse"
    assert i18n.norm_command("/annulla lista") == "/annulla lista" and i18n.norm_command("ciao") == "ciao"
    assert i18n.argv(["--selftest", "quick"]) == ["--selftest", "rapido"]
    assert i18n.argv(["--history=closed", "-p", "quick"]) == ["--history=chiuse", "-p", "quick"]
    with Lang("en"):
        assert i18n.cmd_label("/annulla [lista]") == "/undo [list]"
        from vabs.commands import HELP_ROWS, suggest
        rows = suggest("/un", HELP_ROWS)
        assert rows and rows[0][0].startswith("/undo") and not IT_WORDS.search(rows[0][1]), rows
        missing = [d for _, d in HELP_ROWS if i18n.tr(d) == d]
        assert not missing, f"aiuto dei comandi non tradotto: {missing}"
    with Lang("it"):
        from vabs.commands import HELP_ROWS, suggest
        assert suggest("/ann", HELP_ROWS)[0][0].startswith("/annulla")


def test_lingua_command() -> None:
    from vabs.commands import Commands
    c = Commands.__new__(Commands)
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
        os.environ.pop("VABS_LANG", None)
        sw = mock.patch("vabs.commands.switch_voice_language", return_value=[])
        sw.start()
        try:
            r = asyncio.run(c.run("/lingua", "english"))
            assert i18n.lang() == "en" and r.lines == ["✓ Language: English"], r.lines
            r = asyncio.run(c.run("/lingua", "xx"))
            assert r.lines[0].startswith("✗ Unknown language")
            r = asyncio.run(c.run("/lingua", "it"))
            assert i18n.lang() == "it" and r.lines == ["✓ Lingua: Italiano"]
        finally:
            sw.stop()
            i18n._override = None
            os.environ["VABS_LANG"] = "it"


def test_cli_help_in_english() -> None:
    env = {**os.environ, "VABS_LANG": "en", "PYTHONUTF8": "1"}
    out = subprocess.run([sys.executable, str(ROOT / "main.py"), "--help"], capture_output=True, text=True, env=env,
                         timeout=60, stdin=subprocess.DEVNULL).stdout
    assert "--diagnostics" in out and "--checks" in out and "AI agent for your PC, on free models" in out, out[:500]
    left = [ln for ln in out.splitlines() if IT_WORDS.search(ln) and "--" not in ln.strip()[:2]]
    assert len(left) <= 2, left
    env["VABS_LANG"] = "it"
    out = subprocess.run([sys.executable, str(ROOT / "main.py"), "--help"], capture_output=True, text=True, env=env,
                         timeout=60, stdin=subprocess.DEVNULL).stdout
    assert "Agente AI per il tuo PC, su modelli gratuiti" in out


def test_web_translation() -> None:
    from vabs import webui
    with Lang("en"):
        body = webui.WebServer._json({"error": "Sì", "ok": False})[2]
        assert json.loads(body) == {"error": "Yes", "ok": False}
        hub = webui.Hub()
        if hub is not None:
            hub.push("text", delta="Sì")          # testo del modello: mai tradotto
            hub.push("notice", text="Sì")
            assert hub.events[-2]["delta"] == "Sì" and hub.events[-1]["text"] == "Yes"
        cat = i18n.web_catalog_json()
        assert "<" not in cat and json.loads(cat) == WEB
        html = (ROOT / "vabs" / "web_static" / "index.html").read_bytes()
        assert b'lang="__VABS_LANG__"' in html and b'<script type="application/json" id="i18n">__VABS_I18N__</script>' in html
        served = html.replace(webui.LANG_MARK, b"en").replace(webui.CAT_MARK, cat.encode())
        assert webui.csp_for(served) == webui.csp_for(html), "il catalogo è un dato: la CSP degli script non cambia"
    with Lang("it"):
        assert i18n.web_catalog_json() == "{}"
        assert json.loads(webui.WebServer._json({"error": "Sì"})[2]) == {"error": "Sì"}


def test_phrases_without_models() -> None:
    from vabs import calc, memory, undo
    with Lang("en"):
        assert calc.answer("what is 7 times 8?") == "56" and calc.answer("how much is 2.5 plus 1") == "3.5"
        assert calc.answer("what time is it?").startswith("It's ")
        assert re.fullmatch(r"Today is \w+day, \w+ \d+, \d{4}\.", calc.answer("what day is it today?"))
    with Lang("it"):
        assert calc.answer("quanto fa 2,5 più 1") == "3,5" and calc.answer("quanto fa 17 per 23?") == "391"
    assert undo.is_undo_request("undo the last change") and undo.is_undo_request("annulla l'ultima modifica")
    assert not undo.is_undo_request("undo is a nice word")
    assert memory.remember_request("remember that the server uses port 8080") == "the server uses port 8080"
    assert memory.remember_request("remember to call") is None and memory.remember_request("ricorda che piove") == "piove"


def test_claude_reply_language() -> None:
    with Lang("en"):
        assert "reply to the user in English" in i18n.prompt_suffix()
    with Lang("it"):
        assert i18n.prompt_suffix() == ""
    from types import SimpleNamespace
    from vabs import core
    with Lang("en"), tempfile.TemporaryDirectory() as t:
        c = core.ClaudeCore(t, home=t, binary="/bin/true", data=t)
        for c.perms in (None, SimpleNamespace(kind="chat")):   # Code e Chat (fix264)
            a = c.argv()
            assert a[a.index("--append-system-prompt") + 1].endswith(i18n.prompt_suffix())


@come_linux
def test_voices_follow_language() -> None:
    """Voce che risponde, avvio vocale, dettatura e app web nella lingua dell'interfaccia; /lingua cambia anche la voce."""
    import hashlib
    from vabs import commands, tts, wakeword
    with Lang("en"):
        assert tts.voice_name() == "en_US-ljspeech-medium" and wakeword.model_name() == "vosk-model-small-en-us-0.15"
        assert wakeword.phrase_for({}) == "agent wake up" == wakeword.phrase_for({"phrase": "agente svegliati"})
        assert wakeword.phrase_for({"phrase": "ehi vabs"}) == "ehi vabs", "una frase scelta dall'utente resta"
        assert "code omitted" in tts.clean("a ```x``` b")
    with Lang("it"):
        assert tts.voice_name() == "it_IT-paola-medium" and wakeword.model_name() == "vosk-model-small-it-0.22"
        assert wakeword.phrase_for({"phrase": "agent wake up"}) == "agente svegliati"
    # solo voci con licenza libera verificata, ognuna con impronte SHA-256 e revisione fissa del repository
    assert set(tts.VOICES) == set(tts.FILES) == {v for vs in tts.LANG_VOICES.values() for v in vs}
    assert re.fullmatch(r"[0-9a-f]{40}", tts.REV) and tts.REV in tts.BASE
    for folder, a, b in tts.FILES.values():
        assert re.fullmatch(r"[0-9a-f]{64}", a) and re.fullmatch(r"[0-9a-f]{64}", b) and folder.endswith("/")
    for _, sha, _mb in wakeword.MODELS.values():
        assert re.fullmatch(r"[0-9a-f]{64}", sha)
    # un file scaricato con un'impronta diversa viene RIFIUTATO e non resta su disco
    with tempfile.TemporaryDirectory() as d, mock.patch.object(tts, "voices_dir", return_value=Path(d)):
        class Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        with mock.patch("urllib.request.urlopen", return_value=Resp(b"non sono una voce")):
            try:
                tts.download("en_US-norman-medium")
                raise AssertionError("file non verificato accettato")
            except ValueError as e:
                assert "impronta" in str(e)
        assert list(Path(d).iterdir()) == []
        good = b"voce finta"
        files = {"x": ("en/x/", hashlib.sha256(good).hexdigest(), hashlib.sha256(good).hexdigest())}
        with mock.patch.dict(tts.FILES, files), mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: Resp(good)):
            tts.download("x")
        assert (Path(d) / "x.onnx").read_bytes() == good and (Path(d) / "x.onnx.json").is_file()
    with tempfile.TemporaryDirectory() as d, Lang("en"):
        data = Path(d)
        with mock.patch("urllib.request.urlretrieve", side_effect=lambda u, f: Path(f).write_bytes(b"zip finto")):
            try:
                wakeword.ensure_model(data, out=lambda s: None)
                raise AssertionError("archivio non verificato accettato")
            except ValueError as e:
                assert "impronta" in str(e)
        assert not any((data / "vosk").iterdir())
    # /lingua: voci mancanti scaricate in sottofondo, avvio vocale riavviato con la frase della nuova lingua
    calls: list[list[str]] = []

    def run(cmd, **k):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "active\n", "")
    with tempfile.TemporaryDirectory() as d, Lang("it"), mock.patch.object(tts, "ensure_background", return_value=True):
        lines = commands.switch_voice_language("it", d, run)
        assert ["systemctl", "--user", "restart", wakeword.UNIT] in calls
        assert any("it_IT-paola-medium" in x for x in lines) and any("«agente svegliati»" in x for x in lines), lines
    calls.clear()
    with Lang("en"), mock.patch.object(tts, "ensure_background", return_value=False), \
            mock.patch.object(tts, "available", return_value=False):
        lines = commands.switch_voice_language("en", None, lambda cmd, **k: subprocess.CompletedProcess(cmd, 3, "inactive\n", ""))
        assert lines == [], "avvio vocale spento: niente riavvio"
    # app web e Claude: voci e riconoscimento vocale nella lingua dell'interfaccia; Claude riparte se la lingua cambia
    html = (ROOT / "vabs" / "web_static" / "index.html").read_text(encoding="utf-8")
    assert '"en_US-ljspeech-medium"' in html and "wrec.lang = LOC" in html and 'wrec.lang = "it-IT"' not in html
    core = (ROOT / "vabs" / "core.py").read_text(encoding="utf-8")
    assert "self._argv_lang = i18n.lang_key()" in core and '"_argv_lang", None) not in (None, i18n.lang_key())' in core
    assert "voice.listen(rest or languages.whisper(i18n.web_lang())" in (ROOT / "vabs" / "commands.py").read_text(encoding="utf-8")


def test_everything_has_english() -> None:
    """Messaggi prima rimasti in italiano (servizio di avvio vocale, dispositivi, chiavi, aiuto) ora hanno l'inglese."""
    with Lang("en"):
        for it, en in [("  sentito: «agent»", '  heard: "agent"'), ("✓ soglia: 450", "✓ threshold: 450"),
                       ("avvio vocale: ACCESO · frase «agent wake up» · modello presente",
                        'voice startup: ON · phrase "agent wake up" · model present'),
                       ("   (qui si aprirebbe V.A.B.S)", "   (V.A.B.S would open here)")]:
            assert i18n.tr(it) == en, (it, i18n.tr(it))
        assert i18n.cmd_label("/voice [lingua]") == "/voice [language]"
        assert i18n.cmd_label("/spegni [MINUTI|annulla|stato]") == "/shutdown [MINUTES|cancel|status]"
        assert i18n.norm_command("/pair") == "/collega"
        assert "No valid API key" in i18n.tr("Nessuna API key valida.\nCompila [bold]/x/.env[/] (vedi README, sezione API key) e riprova.")
    src = (ROOT / "vabs" / "wakeword.py").read_text(encoding="utf-8")
    assert "i18n.install_streams()" in src.split('if __name__ == "__main__":')[1], "anche il servizio traduce"
    assert "di' «{phrase_for(conf)}» e si apre" in src, "frase mostrata = quella della lingua attiva"
    html = (ROOT / "vabs" / "web_static" / "index.html").read_text(encoding="utf-8")
    assert 'replace(/^\\/shutdown\\b/i, "/spegni")' in html and "await ask(T(`Spegnere il PC" in html
    assert "cosa" not in EN and "nel" not in EN, "niente parole singole o pezzi interni nel catalogo"


def main() -> int:
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print("OK  ", t.__name__)
        except Exception:  # noqa: BLE001
            print("FAIL", t.__name__, flush=True)
            traceback.print_exc(file=sys.stdout)
    print(f"\n{ok}/{len(tests)} test superati")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
