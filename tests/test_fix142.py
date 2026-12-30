"""fix142: analyze_video — il video diventa testo + fotogrammi per i modelli gratuiti (idea da claude-video, MIT).

Esegui: python -m tests.test_fix142
"""
from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_fix138 import FakeClient, _router, _slot  # noqa: E402
from vabs import video  # noqa: E402

VTT = """WEBVTT
Kind: captions

00:00:01.000 --> 00:00:03.000
<c>Ciao a tutti</c>

00:00:03.000 --> 00:00:05.000
Ciao a tutti
oggi vediamo un errore

00:00:30.000 --> 00:00:32.000
la chiave è sk-SEGRETO
"""


def test_sottotitoli_senza_tag_ne_ripetizioni():
    out = video.parse_subs(VTT)
    assert out.count("Ciao a tutti") == 1 and "<c>" not in out and "WEBVTT" not in out
    assert "[0:30]" in out and "[0:01]" in out and "oggi vediamo un errore" in out
    assert video.frame_times(100, 4) == [12.5, 37.5, 62.5, 87.5]
    assert len(video.frame_times(10, 99)) == video.MAX_FRAMES and video.frame_times(0, 3) == [0.0]


def test_url_solo_pubblici():
    for bad in ("file:///etc/passwd", "http://127.0.0.1:8080/x", "http://192.168.1.5/v", "http://10.0.0.1/", "ftp://a.b/c", "http://localhost/"):
        assert video.check_url(bad), bad
    assert video.check_url("http://8.8.8.8/v.mp4") is None


def test_url_senza_ytdlp_dice_come_installarlo_e_non_scarica():
    r = _router({}, [])
    with mock.patch("vabs.netcheck.online", lambda *a, **k: True), mock.patch("shutil.which", lambda n: None):
        ok, text = asyncio.run(video.analyze(r, "http://8.8.8.8/v.mp4", None))
    assert not ok and "yt-dlp" in text
    src = (ROOT / "vabs" / "video.py").read_text()
    assert "--skip-download" in src and '"--", url' in src
    # con yt-dlp finto: i sottotitoli tornano ripuliti e con la nota legale
    def fake_run(argv, timeout=120):
        d = Path(argv[argv.index("-o") + 1]).parent
        (d / "v.it.vtt").write_text(VTT)
        return subprocess.CompletedProcess(argv, 0, "Titolo prova\n", "")
    with mock.patch("vabs.netcheck.online", lambda *a, **k: True), mock.patch("shutil.which", lambda n: "/usr/bin/yt-dlp"), \
            mock.patch.object(video, "_run", fake_run):
        ok, text = asyncio.run(video.analyze(r, "http://8.8.8.8/v.mp4", None))
    assert ok and "Titolo prova" in text and "[KEY]" in text and "sk-SEGRETO" not in text and "non scarica il video" in text


def test_file_locale_fotogrammi_sottotitoli_e_agentignore():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("  (ffmpeg o ffprobe assente: prova saltata)")
        return
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        mp4 = root / "prova.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=4:size=320x240:rate=5", str(mp4)], check=True)
        (root / "prova.vtt").write_text(VTT)
        (root / ".env").write_text("X=1")
        cli = FakeClient("Una schermata di prova con sk-SEGRETO")
        r = _router({"groq": [_slot("groq", "llama-4-scout", cli)]}, ["groq"])
        tb = ToolBox(root, AgentIgnore(root), confirm=lambda *a, **k: True, router=r, data=root / "d", snapshots=False)
        with mock.patch("vabs.netcheck.online", lambda *a, **k: True):
            res = asyncio.run(tb.execute("analyze_video", {"source": "prova.mp4", "question": "cosa vedi?", "frames": 3}))
            assert res.ok, res.text
            assert "durata 0:04" in res.text and "Ciao a tutti" in res.text and "[0:01]" in res.text
            assert len(cli.calls) == 3 and "sk-SEGRETO" not in res.text and "[KEY]" in res.text
            assert not list(Path(tempfile.gettempdir()).glob("vabs-video-*")), "temporanei non cancellati"
            res = asyncio.run(tb.execute("analyze_video", {"source": ".env"}))
            assert not res.ok
            res = asyncio.run(tb.execute("analyze_video", {"source": "../fuori.mp4"}))
            assert not res.ok


def test_dice_quale_programma_manca():
    """fix306: con ffmpeg ma senza ffprobe dava la colpa al file («non riesco a leggere questo file come video»)."""
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "prova.mp4"
        f.write_bytes(b"non un video")
        def prova(*presenti):
            with mock.patch("shutil.which", lambda n: f"/usr/bin/{n}" if n in presenti else None), \
                    mock.patch.object(video, "_run", lambda argv, timeout=120: subprocess.CompletedProcess(argv, 1, "", "")):
                return asyncio.run(video.analyze(_router({}, []), "prova.mp4", f))
        ok, text = prova("ffmpeg")
        assert not ok and text.startswith("ffprobe non installato") and "→" in text and "non riesco" not in text, text
        ok, text = prova()
        assert not ok and text.startswith("ffmpeg non installato"), text
        ok, text = prova("ffmpeg", "ffprobe")   # i programmi ci sono: allora è davvero il file
        assert not ok and "non riesco a leggere questo file come video" in text, text


def test_strumento_registrato_e_non_per_gli_ospiti():
    from vabs import tools, tools_ext
    names = [s["function"]["name"] for s in getattr(tools_ext, "EXT_SCHEMAS", [])]
    assert not names or "analyze_video" in names
    assert "analyze_video" not in getattr(tools, "GUEST_TOOLS", ())
    assert "analyze_video" in (ROOT / "vabs" / "agent.py").read_text()


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print(f"OK   {t.__name__}")
        except Exception:  # noqa: BLE001
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
