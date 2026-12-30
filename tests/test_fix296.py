"""fix296 — App PC su un computer lento o occupato (provato il 30/12/2026 su un HP 14s con 4 GB mentre Windows si aggiornava): prima diceva
«V.A.B.S non può partire: Command [...] timed out after 60 seconds», e bastava aspettare. E appena installato, senza chiavi, l'app non si apriva."""
from __future__ import annotations

import asyncio
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from vabs import desktop, desktop_start as ds


def _finto(d: str, secondi: float) -> Path:
    (Path(d) / "main.py").write_text(f"import time\ntime.sleep({secondi})\nprint('✓ controlli a posto')\n", encoding="utf-8")
    return Path(d)


def test_si_aspetta_e_lo_si_dice():
    assert ds.CHECK_TIMEOUT >= 240 and desktop.START_WAIT >= 180
    with tempfile.TemporaryDirectory() as d, mock.patch.object(ds, "SLOW_AFTER", 0.4):
        dette = []
        r = ds.precheck(_finto(d, 2.2), slow=lambda: dette.append(1))
        assert r["code"] == 0 and dette == [1], (r, dette)   # una volta sola, e poi va avanti
        dette.clear(); assert ds.precheck(_finto(d, 0), slow=lambda: dette.append(1))["code"] == 0


def test_se_non_basta_lo_dice_in_parole_semplici():
    with tempfile.TemporaryDirectory() as d:
        t0 = time.monotonic(); r = ds.precheck(_finto(d, 60), timeout=1)
        assert r["code"] == 98 and time.monotonic() - t0 < 15
        for lang in ("it", "en"):
            st = ds.state_from(r, lang); tutto = str(st)
            assert st["retry"] and st["phase"] == "error" and "Command" not in tutto and "timed out" not in tutto and "Traceback" not in tutto and st["title"] == "V.A.B.S", st
        assert "Riprova" in str(ds.state_from(r, "it"))


def test_finestra_chiusa_non_si_aspetta_piu():
    with tempfile.TemporaryDirectory() as d:
        t0 = time.monotonic(); r = ds.precheck(_finto(d, 60), stop=lambda: time.monotonic() - t0 > 1)
        assert r["blocking"] and time.monotonic() - t0 < 15


def test_la_schermata_avvisa_anche_mentre_parte_il_servizio():
    with tempfile.TemporaryDirectory() as d, mock.patch.object(ds, "SLOW_AFTER", 0.2), mock.patch.object(desktop, "pair_url", lambda *a: "http://x"), \
            mock.patch.object(ds, "precheck", lambda root, **k: (k["slow"](), {"code": 0, "summary": "ok", "items": [], "blocking": False})[1]):
        visti = []
        sess = desktop.Session(Path(d), Path(d), Path(d), 1)
        with mock.patch.object(desktop.Session, "ensure_local", lambda self, idle_min=0: (time.sleep(0.6), (True, ""))[1]):
            assert desktop.bring_up(sess, "it", visti.append) == (True, "http://x")
        time.sleep(0.4)
        note = [(s["phase"], s["note"]) for s in visti]
        lento = ds.texts("it")["slow"]
        assert ("check", lento) in note and ("backend", lento) in note and note[-1] == ("open", ""), note   # e alla fine non resta scritto


def test_il_servizio_acceso_dall_app_ha_piu_tempo():
    visti = []
    with tempfile.TemporaryDirectory() as d, mock.patch.object(desktop, "backend_ready", lambda *a, **k: False), mock.patch.object(desktop, "port_in_use", lambda p: False), \
            mock.patch.object(desktop, "start_backend", lambda *a, **k: mock.Mock(poll=lambda: None)), \
            mock.patch.object(desktop, "wait_ready", lambda port, proc, timeout=desktop.READY_WAIT: visti.append(timeout) or False):
        sess = desktop.Session(Path(d), Path(d), Path(d), 1)
        assert sess.ensure_local()[0] is False and sess.ensure_local()[0] is False   # «Riprova» riusa lo stesso processo
        assert visti == [desktop.START_WAIT] * 2, visti


def test_senza_chiavi_l_app_parte_lo_stesso():
    """Provato il 30/12/2026 su Windows appena installato: «Il servizio di V.A.B.S non è partito… Nessuna API key valida. Compila .env»."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        casa = Path(d) / "vabs"; casa.mkdir()
        shutil.copy(ROOT / "main.py", casa); shutil.copytree(ROOT / "vabs", casa / "vabs", ignore=shutil.ignore_patterns("__pycache__"))
        (casa / "providers.json").write_text("{}", encoding="utf-8"); (casa / ".env").write_text("", encoding="utf-8"); (casa / "logs").mkdir()
        os.chmod(casa / ".env", 0o600)
        with socket.socket() as k:
            k.bind(("127.0.0.1", 0)); porta = k.getsockname()[1]
        e = {k: v for k, v in os.environ.items() if not k.endswith(("_API_KEY", "_API_KEYS", "_MODELS", "_BASE_URL")) and not k.startswith("VABS_")}
        e.update(HOME=d, USERPROFILE=d, LOCALAPPDATA=str(Path(d) / "dati"), XDG_DATA_HOME=str(Path(d) / "dati"), XDG_CONFIG_HOME=str(Path(d) / "conf"), XDG_CACHE_HOME=str(Path(d) / "cache"),
                 VABS_OLLAMA_AUTOSTART="off", VABS_TTS="off", VABS_DISCOVER="off", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        with open(Path(d) / "uscita.txt", "wb") as f:
            p = subprocess.Popen([sys.executable, "main.py", "--web", "--web-port", str(porta)], cwd=casa, env=e, stdin=subprocess.DEVNULL, stdout=f, stderr=f)
            try:
                fine, su = time.monotonic() + 90, False
                while time.monotonic() < fine and p.poll() is None and not su:
                    time.sleep(0.4); su = desktop.backend_ready(porta)
                assert su, (p.poll(), (Path(d) / "uscita.txt").read_text(encoding="utf-8", errors="replace")[-900:])
            finally:
                p.terminate()
                try: p.wait(15)
                except subprocess.TimeoutExpired: p.kill(); p.wait(15)
        # dal terminale invece lo dice e si ferma, come prima
        # in tutte e due le lingue: nella copia pubblica la frase è diversa e in inglese restava in italiano (fix306)
        for lingua, frase in (("it", "Nessuna API key valida"), ("en", "No valid API key")):
            r = subprocess.run([sys.executable, "main.py", "-p", "ciao"], cwd=casa, env={**e, "VABS_LANG": lingua}, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
            assert r.returncode == 1 and frase in r.stdout, (lingua, r.returncode, r.stdout[-500:], r.stderr[-300:])


def test_con_la_sola_chiave_da_confermare_l_app_parte_e_non_spende():
    """Trovato il 30/12/2026 sulla copia pubblica: incollata una chiave di Groq e chiusa l'app prima di confermare le condizioni, il controllo
    «solo-gratis» fermava l'avvio, ma si conferma proprio dall'app. Ora avvisa; le richieste restano ferme come prima."""
    from vabs import diagnostics, freeguard, integrity, llm_router
    v = freeguard.Violation("condizioni", "groq", "da confermare", "conferma")
    g = SimpleNamespace(locked=False, stop=[], stuck=True, aside={"groq": [v]})
    async def avvio():
        async def tutti(router, free, data, live=False): return diagnostics.check_free(free)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(diagnostics, "run_all", tutti):
            return [c for c in await integrity.run(None, g, Path(d), Path(d), Path(d)) if c.area == "solo-gratis"]
    cs = asyncio.run(avvio()); assert [c.level for c in cs] == [diagnostics.WARN] and "groq" in cs[0].msg and not integrity.blocking(cs), cs
    assert diagnostics.check_free(g)[0].level == diagnostics.ERR                             # nella diagnostica resta un errore: nessuno può rispondere
    g.locked, g.stop = True, [v]; assert integrity.blocking(asyncio.run(avvio()))            # un problema vero del programma ferma ancora tutto

    async def chiede():
        r = object.__new__(llm_router.LLMRouter); r._links = llm_router.collegamenti.stamp(); r.slots = [1]
        r.guard = SimpleNamespace(assert_ok=lambda: None, stuck=True, aside={"groq": [v]})
        async for _ in r.stream([{"role": "user", "content": "ciao"}]): raise AssertionError("è partita una richiesta")
    try: asyncio.run(chiede()); raise AssertionError("doveva fermarsi")
    except freeguard.FreeGuardLocked: pass


def test_senza_modelli_la_pagina_porta_ai_collegamenti():
    from tests.test_step11 import env, run
    from tests.test_fix264 import Web
    from vabs import kinds, llm_router

    async def go():
        with env() as e:
            w = Web(e); r = w.srv.router = w.ag.router = w.ag.ctx.router = SimpleNamespace(slots=[], context_budget=lambda *a: 4000, log_path=e.root / "x")
            w.ag.core = None; assert w.srv.state()["empty"] is True
            r.slots = [1]; assert w.srv.state()["empty"] is False
            r.guard = SimpleNamespace(stuck=True); assert w.srv.state()["empty"] is True; r.guard = None   # c'è una chiave, ma va ancora confermata
            r.slots, w.ag.core = [], SimpleNamespace(active=True); assert w.srv.state()["empty"] is False   # risponde Claude
            w.ag.core = None; assert "empty" not in w.srv.guest_state("x")          # agli ospiti non si dice

            async def niente(*a, **k):
                raise llm_router.NobodyToAsk(kinds.LOCAL_NONE)
                yield
            r.stream = niente; r.assistant_message = lambda *a: {}
            w.hub.events.clear(); await w.kind("chat", new=True); await w.say("Dimmi una cosa sui gatti e spiegami perché fanno le fusa")
            err = [x for x in w.hub.events if x["type"] == "error"]
            assert [x["text"] for x in err] == [kinds.LOCAL_NONE] and not any("comprimo" in x.get("text", "") for x in w.hub.events if x["type"] == "notice"), w.hub.events
    run(go())
    html = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
    assert 'empty ? openOpts("collegamenti", true) : openUsage()' in html and html.count("Collega un modello per cominciare") == 1
    assert issubclass(llm_router.NobodyToAsk, llm_router.AllProvidersFailed)


def test_la_prima_password_si_sceglie_nella_finestra():
    """Provato il 30/12/2026 su Windows: la pagina si apriva su «Password admin non impostata: sul PC .\\vabs.cmd --admin-password»."""
    import http.client
    import json
    import threading

    from vabs import roles
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        data = Path(d) / "dati"; data.mkdir()
        sess = desktop.Session(ROOT, data, Path(d), 8765); sess.ensure_local = lambda idle_min=0: (True, "")
        buono = {"code": 0, "blocking": False, "items": [], "summary": "ok"}
        with mock.patch.object(ds, "precheck", lambda *a, **k: buono), mock.patch.object(desktop, "pair_url", lambda *a: "http://127.0.0.1:8765/?t=x"):
            assert desktop.bring_up(sess, "it", lambda st: None)[0]   # chi non sa chiederla (browser di ripiego) entra come prima
            assert not roles.has_password(data)
            st = desktop.Starter(sess, "it"); st.start()
            try:
                def manda(cosa, corpo=None, **testa):
                    c = http.client.HTTPConnection("127.0.0.1", st.port, timeout=10)
                    c.request("POST" if cosa != "state" else "GET", f"/{st.token}/{cosa}", None if corpo is None else json.dumps(corpo), testa)
                    r = c.getresponse(); testo = r.read(); c.close()
                    return r.status, json.loads(testo or b"{}")

                def fase(vuole):
                    fine = time.monotonic() + 10
                    while time.monotonic() < fine:
                        x = manda("state")[1]
                        if vuole(x):
                            return x
                        time.sleep(0.05)
                    raise AssertionError(x)
                assert "Almeno 8 caratteri" in fase(lambda x: x["phase"] == "password")["msg"]
                assert manda("password", "password-giusta", Origin="https://altrosito.example")[0] == 404
                manda("password", {"non": "testo"}); manda("password", "x" * 2000)
                time.sleep(0.2); assert not roles.has_password(data)
                manda("password", "corta"); assert fase(lambda x: x["lines"])["lines"] == [["err", "Servono almeno 8 caratteri"]]
                time.sleep(0.1); manda("password", "password-giusta")
                assert fase(lambda x: "url" in x)["url"].endswith("?t=x") and roles.check_password(data, "password-giusta")
                manda("password", "password-altrui"); time.sleep(0.2)   # finita la domanda il comando non fa più niente
                assert roles.check_password(data, "password-giusta")
            finally:
                st.close()
            # finestra nativa: stesso comando, muto quando nessuno lo chiede; chiudendo la finestra non resta niente in attesa
            api = ds.Api(); voce = desktop.VoiceApi(api, "it", data, ROOT)
            voce.password("password-altrui"); assert roles.check_password(data, "password-giusta")
            assert ds.first_password(data, api._ask, "it", lambda st: 1 / 0)   # c'è già: non chiede
            vuota = Path(d) / "vuota"; vuota.mkdir(); esito = []
            t = threading.Thread(target=lambda: esito.append(ds.first_password(vuota, api._ask, "it", lambda st: None))); t.start()
            time.sleep(0.2); assert t.is_alive(); voce.quit(); t.join(5)
            assert esito == [False] and not roles.has_password(vuota)
    for lang in ("it", "en"):
        html = ds.splash_html(lang); assert ds.texts(lang)["pw_go"] in html and 'type="password"' in html


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    good = 0
    for t in tests:
        try:
            t(); good += 1; print("ok  ", t.__name__)
        except Exception as e:   # noqa: BLE001
            traceback.print_exc(); print("FAIL", t.__name__, type(e).__name__, str(e)[:900])
    print(f"test_fix296: {good}/{len(tests)}")
    sys.exit(good != len(tests))
