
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
_os.environ["VABS_RULES_DIR"] = _os.path.join(_os.environ["VABS_TEST_TMP"], "regole")   # fix295: lo stesso per le regole in attesa
_os.makedirs(_os.environ["VABS_RULES_DIR"], exist_ok=True)

# fix259: mai scrivere nella cartella «Esecuzione automatica» vera (un test aveva lasciato vabs-web.cmd su Windows)
_os.environ["VABS_STARTUP_DIR"] = _os.path.join(_os.environ["VABS_TEST_TMP"], "Startup")

# fix140: Groq si usa solo dopo la conferma dell'utente (--groq-terms). I test simulano la conferma in memoria, MAI
# scrivendola nei dati veri; test_fix140 prova la funzione vera (provider_terms.real_groq_ok).
from vabs import provider_terms as _pt   # noqa: E402

if not hasattr(_pt, "real_groq_ok"):
    _pt.real_groq_ok = _pt.groq_ok
    _pt.groq_ok = lambda data=None: True

# fix222: NESSUN test può spegnere o riavviare la macchina. Su macOS/Windows lo spegnimento passa da un processo
# staccato (non da systemctl): un test che sostituiva solo i comandi Linux spegneva davvero il PC.
import json as _json   # noqa: E402

from vabs import osservice as _os_service   # noqa: E402

if not hasattr(_os_service, "real_detached"):
    _os_service.real_detached = _os_service.detached

    def _safe_detached(argv, *a, **k):
        text = _json.dumps([str(x) for x in argv]).lower()
        if any(word in text for word in ("shutdown", "shut down", "restart-computer", "stop-computer", "reboot")):
            raise RuntimeError("test: spegnimento/riavvio vero bloccato")
        if "tailscale" in text:   # fix259: sul PC Windows vero restavano processi che dopo 1 h avrebbero toccato Tailscale
            return 0              # pid 0 = niente da fermare per cancel_delayed
        return _os_service.real_detached(argv, *a, **k)

    _os_service.detached = _safe_detached

# fix225: CI su Windows/macOS. Ogni salto è DICHIARATO («SALTATO …», contato da tests/run_all.py), mai un successo finto.
import functools as _functools   # noqa: E402
import stat as _stat   # noqa: E402
import sys as _sys   # noqa: E402
from pathlib import Path   # noqa: E402

from vabs import attachments as _attachments   # noqa: E402

if _os.name == "nt":   # fix258: come sul PC vero. File di lock ancora aperti a fine prova; Git Bash fuori dal PATH
    import tempfile as _tf
    _tf.TemporaryDirectory.__init__.__defaults__ = (None, None, None, True)
    from vabs import oscompat as _osc
    if _osc.find_bash():
        _os.environ["PATH"] = _os.path.dirname(_osc.find_bash()) + _os.pathsep + _os.environ.get("PATH", "")

if _os.name == "nt":   # Windows: le cartelle «conosciute» sono quelle VERE dell'utente anche con una home finta
    _attachments._known_folder = lambda i: None


def posix_mode(path, expected: int) -> int:
    """Permessi del file; su Windows non esistono i permessi POSIX: la sola verifica viene saltata."""
    if _os.name == "nt":
        print("SALTATO: permessi POSIX (Windows)")
        return expected
    return _stat.S_IMODE(_os.stat(path).st_mode)


def salta_su_windows(motivo: str):
    def deco(fn):
        if _os.name != "nt":
            return fn

        @_functools.wraps(fn)
        def skip(*a, **k):
            print(f"SALTATO: {fn.__name__} ({motivo})")
        return skip
    return deco


def come_linux(fn):
    """Test di systemd/.desktop: anche su macOS provano il ramo Linux (quello Mac è in test_fix137); su Windows saltati."""
    from unittest import mock

    @_functools.wraps(fn)
    def run(*a, **k):
        with mock.patch.object(_os_service, "current", lambda: "linux"):
            return fn(*a, **k)
    return salta_su_windows("systemd e shell POSIX")(run)


def solo_linux(motivo: str):
    """Funzione che prova qualcosa che esiste solo nella gabbia/sistema Linux: altrove salto DICHIARATO."""
    def deco(fn):
        if _sys.platform.startswith("linux"):
            return fn

        @_functools.wraps(fn)
        def skip(*a, **k):
            print(f"SALTATO: {fn.__name__} ({motivo})")
        return skip
    return deco

if _os.name == "nt":
    from vabs import oscompat as _oscompat
    _real_data_base = _oscompat.data_base
    _oscompat.data_base = lambda: Path(_os.environ["XDG_DATA_HOME"]) if _os.environ.get("XDG_DATA_HOME") else _real_data_base()


def con_gabbia(fn):
    """Sola CLASSIFICAZIONE dei comandi come se la gabbia ci fosse: i casi «blocked»/«confirm» si provano anche dove non c'è."""
    from unittest import mock

    from vabs import sandbox

    @_functools.wraps(fn)
    def run(*a, **k):
        with mock.patch.dict(sandbox._state, {"ok": True}):
            return fn(*a, **k)
    return run
