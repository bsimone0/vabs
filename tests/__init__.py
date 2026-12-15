
import os as _os

_os.environ.setdefault("VABS_OFFLINE", "0")   # test: mai sondare la rete vera (G4 netcheck)
_os.environ.setdefault("VABS_OLLAMA_AUTOSTART", "off")   # test: mai avviare il servizio Ollama vero
_os.environ.setdefault("VABS_NOTES", "off")    # fix81: niente vault vero (~/vabs-vault) nei test
_os.environ.setdefault("VABS_MEMORY", "off")   # riassunti automatici (G6) solo in test_fix42
_os.environ.setdefault("VABS_CLAUDE_MODELS", "off")   # test: mai interrogare il CLI claude vero (fix52 claude_models)
_os.environ.setdefault("VABS_SKILL_HOME", "off")      # test: niente skill di ~/.claude/skills (fix52)
_os.environ.setdefault("VABS_DISCOVER", "off")         # fix56e: niente scoperta di modelli in sottofondo nei test
_os.environ.setdefault("VABS_VERIFY", "off")          # fix72: niente verifica automatica dopo i turni (solo test_fix72)
_os.environ.setdefault("VABS_BACKUP", "off")          # fix74: niente copie dei dati vere nei test
_os.environ.setdefault("VABS_LANG", "it")             # fix124: i test controllano i testi italiani (inglese solo in test_fix124)

# fix84: ogni giro di test usa una cartella temporanea PROPRIA, tolta alla fine (prima restavano ~125 cartelle in /tmp a giro)
if not _os.environ.get("VABS_TEST_TMP"):
    import atexit as _atexit
    import shutil as _shutil
    import tempfile as _tempfile
    _tmp = _tempfile.mkdtemp(prefix="vabs-test-")
    _os.environ["VABS_TEST_TMP"] = _os.environ["TMPDIR"] = _tempfile.tempdir = _tmp
    _atexit.register(_shutil.rmtree, _tmp, True)
# fix100: archivi di annullamento SOLO nella cartella temporanea del giro (prima finivano in ~/.local/share/vabs/undo)
_os.environ["VABS_UNDO_DIR"] = _os.path.join(_os.environ["VABS_TEST_TMP"], "undo")

# fix140: Groq si usa solo dopo la conferma dell'utente (--groq-terms). I test simulano la conferma in memoria, MAI
# scrivendola nei dati veri; test_fix140 prova la funzione vera (provider_terms.real_groq_ok).
from vabs import provider_terms as _pt   # noqa: E402

if not hasattr(_pt, "real_groq_ok"):
    _pt.real_groq_ok = _pt.groq_ok
    _pt.groq_ok = lambda data=None: True
