"""V.A.B.S — agente AI per il PC (app, telefono, voce, terminale) sui modelli gratuiti o su quelli che colleghi."""
import os as _os

if _os.name == "nt":
    # Windows cerca i programmi PRIMA nella cartella corrente (quella del progetto): un `git.exe` messo lì
    # girerebbe al posto di quello vero. La variabile lo vieta a CreateProcess e, da Python 3.12, a shutil.which.
    _os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    import shutil as _shutil
    import sys as _sys
    if _sys.version_info < (3, 12):
        _which = _shutil.which

        def _which_no_cwd(cmd, mode=_os.F_OK | _os.X_OK, path=None):
            """Come shutil.which, ma un nome senza percorso non si cerca nella cartella corrente."""
            if _os.path.dirname(cmd):
                return _which(cmd, mode, path)
            dirs = (path if path is not None else _os.environ.get("PATH", _os.defpath)).split(_os.pathsep)
            exts = [""] + [e for e in _os.environ.get("PATHEXT", ".EXE;.CMD;.BAT").split(_os.pathsep) if e]
            if _os.path.splitext(cmd)[1].lower() not in [e.lower() for e in exts[1:]]:
                exts = exts[1:]
            for d in dirs:
                if d and _os.path.isabs(d):
                    for e in exts:
                        f = _os.path.join(d, cmd + e)
                        if _os.path.isfile(f) and _os.access(f, mode):
                            return f
            return None

        _shutil.which = _which_no_cwd
