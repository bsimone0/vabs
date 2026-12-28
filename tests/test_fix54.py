"""
test_fix54 — telefono: un dispositivo FIDATO è admin senza ridare la password e ha sempre la voce (niente interruttore
dell'admin); i non fidati restano fuori. Voce che risponde: /api/tts con Piper locale (stub, niente modello vero),
ripiego 404 → voce del browser; pulizia del testo da leggere. Niente rete.
"""
from __future__ import annotations

import shutil
import asyncio
import os
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix32 import _srv  # noqa: E402
from tests.test_fix20 import ahandle  # noqa: E402

from vabs import roles, tts  # noqa: E402
from tests import salta_su_windows   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_trusted_needs_admin_session():   # fix95 (B1): prima un fidato era admin per sempre senza password
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _, ck = _srv(d)
            roles.set_voice(d, False)   # fix89b: la voce ora è accesa di serie; qui si prova la voce spenta
            roles.set_password(d, "segreta123")
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=ck)
            assert not b["admin"] and b["trusted"], b
            ck += f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie=ck)
            assert b["admin"] and b["voice"] and not roles.voice_enabled(d), b
            st, _, b = await ahandle(srv, "GET", "/api/commands", cookie=ck)
            assert b["commands"]
            st, _, b = await ahandle(srv, "GET", "/api/role", cookie="vabs_s=" + srv.new_session())   # dispositivo nuovo
            assert not b["admin"] and not b["trusted"] and not b["voice"]
    asyncio.run(go())


def test_tts_endpoint_and_fallback():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _, ck = _srv(d)
            roles.set_voice(d, False)   # fix89b: la voce ora è accesa di serie; qui si prova la voce spenta
            roles.set_password(d, "segreta123")
            ck += f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
            old = (tts.available, tts.synth)
            try:
                tts.available, tts.synth = (lambda voice=None: True), (lambda t, voice=None: b"RIFF....WAVE" + t.encode())
                st, h, body = await ahandle(srv, "POST", "/api/tts", {"text": "ciao"}, cookie=ck)
                assert st.startswith("200"), st
                st, _, _ = await ahandle(srv, "POST", "/api/tts", {"text": "ciao"}, cookie="vabs_s=" + srv.new_session())
                assert st.startswith("403")
                tts.available = lambda voice=None: False
                st, _, _ = await ahandle(srv, "POST", "/api/tts", {"text": "ciao"}, cookie=ck)
                assert st.startswith("404")                       # l'app passa alla voce del browser
            finally:
                tts.available, tts.synth = old
    asyncio.run(go())


def test_tts_clean_and_off():
    assert tts.clean("Ecco **fatto**: ```x=1``` vedi https://a.b/c") == "Ecco fatto : codice omesso. vedi a.b"   # fix56c: url nudo → nome del sito
    assert len(tts.clean("a" * 5000)) == tts.MAX_CHARS
    os.environ["VABS_TTS"] = "off"
    try:
        assert not tts.available() and tts.synth("ciao") is None
    finally:
        del os.environ["VABS_TTS"]


def test_app_asks_mic_and_uses_server_voice():
    h = (ROOT / "vabs" / "web_static" / "index.html").read_text()
    assert "getUserMedia({audio: true})" in h and "voicePerms()" in h
    assert '"/api/tts"' in h and "speechSynthesis" in h
    import re as _re
    tts_call = _re.search(r"const ttsFetch = .*?;\n", h, _re.S).group(0)
    assert '"X-Vabs": "1"' in tts_call                               # fix54b: senza, il server rifiuta e la voce di Piper non parte
    assert "if (played) { sayDone(); return played === parts.length; }" in h                   # se Piper fallisce: voce del browser, mai silenzio
    assert 'case "notice": case "error": hudMsg' not in h               # VOCE: solo conversazione
    assert "min-height:0" in h and "footer{flex:none" in h          # chat lunga: la barra per scrivere resta visibile


def test_collaudo_routing_fixes():
    from vabs import core, escalate
    from vabs.skills import SkillIndex
    assert escalate.is_hard("rinomina somma in addizione in tutti i file e rilancia i test") == ""      # B5: niente Opus
    assert escalate.is_hard("progetta e implementa una cache LRU thread-safe con test") != ""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "sk"
        for name, desc in (("xlsx", "spreadsheet python data formulas excel"), ("debugging", "bug errore test fallisce")):
            (root / name).mkdir(parents=True)
            (root / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\ncorpo\n")
        ix = SkillIndex([root], Path(d) / "learned.json")
        assert ix.pick("cerca sul web l'ultima versione di Python e la data di uscita") == []                # B9
        assert ix.pick("il test fallisce con un bug strano") == ["debugging"]
    assert core._TURN_TAG.sub("", "[Turno 2/10] Fatto.") == "Fatto."


def test_strict_blocks_delegated_writes():
    from tests.test_fix24 import perms
    from vabs import core
    with tempfile.TemporaryDirectory() as d:
        pm, asked = perms(Path(d), answer=False, mode="strict")
        ok, why = asyncio.run(core.decide(pm, "mcp__vabs__delega", {"compito": "crea x.txt", "permessi": "modifica"}))
        assert not ok and asked.asked and "strict" in why                     # D4: rifiutato
        ok, _ = asyncio.run(core.decide(pm, "mcp__vabs__delega", {"compito": "leggi", "permessi": "lettura"}))
        assert ok                                                       # sola lettura: libera
        pm2, asked2 = perms(Path(d), answer=False, mode="normal")
        ok, _ = asyncio.run(core.decide(pm2, "mcp__vabs__delega", {"compito": "crea x.txt", "permessi": "modifica"}))
        assert ok and not asked2.asked


@salta_su_windows("notifica notify-send")
def test_job_warns_on_pc_when_phone_unreachable():
    from vabs import cli_admin, push
    calls = []
    old = (push.send_all, cli_admin.subprocess.run, shutil.which)
    try:
        push.send_all = lambda *a, **k: 0
        cli_admin.subprocess.run = lambda args, **k: calls.append(args)
        shutil.which = lambda n: "/usr/bin/" + n
        cli_admin._notify("V.A.B.S · lavoro", "fatto", ["pc", "tel1"])
        assert any("Telefono non raggiunto" in a for c in calls for a in c), calls
        calls.clear()
        push.send_all = lambda *a, **k: 1
        cli_admin._notify("V.A.B.S · lavoro", "fatto", ["tel1"])
        assert not calls
    finally:
        push.send_all, cli_admin.subprocess.run, shutil.which = old


def test_notification_opens_job_result():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            srv, _, ck = _srv(d)
            roles.set_password(d, "segreta123")
            ck += f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
            (d / "jobs").mkdir()
            (d / "jobs" / "notizie.log").write_text("===== ieri =====\nvecchio\n===== oggi =====\n1. notizia completa\n")
            st, _, b = await ahandle(srv, "GET", "/api/job?name=notizie", cookie=ck)
            assert st.startswith("200") and "notizia completa" in b["text"] and "vecchio" not in b["text"], b
            st, _, _ = await ahandle(srv, "GET", "/api/job?name=../admin", cookie=ck)
            assert st.startswith("400")
            st, _, _ = await ahandle(srv, "GET", "/api/job?name=notizie", cookie="vabs_s=" + srv.new_session())
            assert st.startswith("403")
    asyncio.run(go())
    src = (ROOT / "vabs" / "cli_admin.py").read_text()
    assert 'd.tag === "reply" || d.tag === "confirm"' in (ROOT / "vabs" / "web_static" / "sw.js").read_text()
    assert 'url = f"/#job-{name}"' in src and "postMessage({open: url})" in (ROOT / "vabs" / "web_static" / "sw.js").read_text()


def test_voice_speed_and_app_restart_to_gate():
    os.environ["VABS_VOICE_SPEED"] = "9"
    try:
        assert tts.speed() == 2.0
        os.environ["VABS_VOICE_SPEED"] = "x"
        assert tts.speed() == tts.SPEED == 1.35
    finally:
        del os.environ["VABS_VOICE_SPEED"]
    h = (ROOT / "vabs" / "web_static" / "index.html").read_text()
    assert "function freshStart()" in h and "freshStart();" in h                 # ogni apertura: scelta ADMIN / VOCE
    assert "replay = firstLoad || !!d.gap;" in h and "function chunks(t)" in h                  # niente rilettura; voce a frasi
    assert 'if (!role.admin) await loadRole();' in h                             # ADMIN non chiede la password per fretta


def test_voice_switch_and_follow_up():
    h = (ROOT / "vabs" / "web_static" / "index.html").read_text()
    assert "function voiceCommand(t)" in h and "if (voiceCommand(text))" in h        # «cambia voce» senza modelli
    assert "voice: localStorage.ttsVoice" in h
    assert "followUp = true; $(\"#mic\").click()" in h                               # resta in ascolto dopo la risposta
    old = (tts.available, tts._voice)
    old_piper, seen = tts._piper, []

    class _V:
        def synthesize_wav(self, t, w, syn_config=None):
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\0\0")

    try:
        tts.available = lambda voice=None: True
        tts._voice = lambda name=None: seen.append(name) or _V()
        if not tts._installed():   # fix258: PC dove la libreria vera non si carica
            tts._piper = lambda: SimpleNamespace(SynthesisConfig=lambda **k: None)
        tts.synth("ciao", "it_IT-riccardo-x_low"); tts.synth("ciao", "../../etc/passwd")
        assert seen == ["it_IT-riccardo-x_low", None]                                 # solo voci note
    finally:
        tts._piper = old_piper
        tts.available, tts._voice = old


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f) and f.__module__ == __name__]
    fails = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
        except Exception:  # noqa: BLE001
            fails += 1
            print(f"  FAIL  {name}\n" + "".join("      " + l for l in traceback.format_exc().splitlines(True)))
    print(f"\n{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
