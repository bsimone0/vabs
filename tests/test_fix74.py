"""
test_fix74 — consigli dati: copia di sicurezza dei dati (backup.py: esclusi undo/voci/.env, permessi 0600, ultime 7,
una al giorno) e controllo di compatibilità del CLI claude quando cambia versione (clicheck.py, zero token). Niente rete.
"""
from __future__ import annotations

import os
import stat
import sys
import tarfile
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import backup, clicheck  # noqa: E402
from tests import posix_mode   # noqa: E402
from tests import salta_su_windows   # noqa: E402


def test_backup():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        (d / "sessions").mkdir()
        (d / "sessions" / "a.zip").write_text("chat")
        (d / "admin.json").write_text("{}")
        (d / ".env").write_text("SEGRETO=1")
        (d / "undo").mkdir()
        (d / "undo" / "x").write_text("grande")
        (d / "voices").mkdir()
        (d / "voices" / "v.onnx").write_text("voce")
        out = backup.make(d)
        assert posix_mode(out, 0o600) == 0o600
        names = tarfile.open(out).getnames()
        assert "./sessions/a.zip" in names and "./admin.json" in names
        assert not any(n.startswith(("./undo", "./voices", "./backups")) or n.endswith(".env") for n in names)
        assert backup.auto(d) is None if os.getenv("VABS_BACKUP") == "off" else True
        os.environ["VABS_BACKUP"] = "on"
        try:
            assert backup.auto(d) is None                        # meno di un giorno: niente nuova copia
            old = time.time() - 2 * 86400
            os.utime(out, (old, old))
            assert backup.auto(d) is not None
            for i in range(9):
                (backup._dir(d) / f"vabs-2000010{i}-000000.tar.gz").write_text("x")
            backup.make(d)
            assert len(list(backup._dir(d).glob("vabs-*.tar.gz"))) == backup.KEEP
        finally:
            os.environ["VABS_BACKUP"] = "off"


def test_backup_con_le_note():
    """27/12: le note (~/vabs-vault o VABS_NOTES) stavano fuori dalla cartella dei dati e quindi dalla copia."""
    prima = os.environ.get("VABS_NOTES")
    with tempfile.TemporaryDirectory() as t:
        d, v = Path(t) / "dati", Path(t) / "note"
        (d / "sessions").mkdir(parents=True)
        (d / "sessions" / "a.zip").write_text("chat")
        (v / "sito").mkdir(parents=True)
        (v / "sito" / "2026-12-27 perché.md").write_text("decisione", encoding="utf-8")
        (v / "sito" / "video.mp4").write_text("allegato pesante")
        (v / ".env").write_text("SEGRETO=1")
        try:
            os.environ["VABS_NOTES"] = str(v)
            tf = tarfile.open(backup.make(d))
            names = tf.getnames()
            assert "./sessions/a.zip" in names and "note-vault/sito/2026-12-27 perché.md" in names, names
            assert tf.extractfile("note-vault/sito/2026-12-27 perché.md").read() == b"decisione"
            assert not any(n.endswith((".mp4", ".env")) for n in names), names
            tf.close()
            for dove in ("off", str(Path(t) / "manca")):   # note spente o cartella assente: la copia dei dati si fa lo stesso
                os.environ["VABS_NOTES"] = dove
                with tarfile.open(backup.make(d)) as tf:
                    assert "./sessions/a.zip" in tf.getnames() and not any(n.startswith("note-vault") for n in tf.getnames())
        finally:
            os.environ.pop("VABS_NOTES", None)
            if prima is not None:
                os.environ["VABS_NOTES"] = prima


@salta_su_windows("finto CLI in shell")
def test_clicheck_solo_al_cambio_di_versione():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        fake = d / "claude"
        ver = d / "ver"
        ver.write_text("2.1.337")
        help_ok = " ".join(clicheck.FLAGS)
        fake.write_text(f'#!/bin/sh\nif [ "$1" = "--version" ]; then cat {ver}; echo " (Claude Code)"; else echo "{help_ok}"; fi\n'
                        '# "set_model" "apply_flag_settings" effortLevel\n')
        fake.chmod(0o755)
        r = clicheck.check(d, str(fake))
        assert r["checked"] and r["missing"] == [] and r["version"] == "2.1.337"
        assert not clicheck.check(d, str(fake))["checked"]           # stessa versione: niente controllo
        ver.write_text("2.2.0")
        fake.write_text(fake.read_text().replace("--effort", "--xx").replace("apply_flag_settings", "x"))
        r = clicheck.check(d, str(fake))
        assert r["checked"] and "--effort" in r["missing"] and "apply_flag_settings" in r["missing"]


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix74: {len(tests)}/{len(tests)} OK")
