"""fix184: app desktop = finestra nativa (pywebview), host senza selettore, controlli e diagnostica nella schermata di avvio,
canale «pc» nei dispositivi. Niente finestre vere né rete: processi e finestre simulati.

Esegui: python -m tests.test_fix184
"""
from __future__ import annotations

import json
import types
import os
import time
import re
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from urllib.request import url2pathname  # noqa: E402
from tests import salta_su_windows, solo_linux  # noqa: E402
from vabs import desktop, desktop_start as ds, devices  # noqa: E402
from tests import posix_mode   # noqa: E402

LINUX = "Mozilla/5.0 (X11; Linux x86_64) Chrome/120"
GOOD = "controlli d'integrità: 3 OK\n✓ OK         codice        81 moduli\n✓ OK         sicurezza     ok\n✓ OK         RAM           4000 MB liberi\n"
WARN = "controlli d'integrità: 2 OK · 1 avviso/i\n! WARN       locali        Ollama spento → ./vabs.sh --ollama\n✓ OK         codice        81 moduli\n"
BAD = "✗ controlli d'integrità: 1 errore/i, V.A.B.S NON parte\n✗ ERR        sicurezza     .env leggibile da altri → chmod 600 .env\n✓ OK         codice        ok\ndettagli: ./vabs.sh --controlli\n"


@solo_linux("user agent del PC Linux")
def test_canale_pc_e_principale_per_canale():
    ua = desktop.desktop_ua()
    assert "VabsDesktop" in ua and "Linux" in ua and devices.guess_name(ua) == "PC Linux" and devices.guess_kind(ua) == "computer"
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        ids = {}
        for n, u in (("pc1", ua), ("pc2", ua), ("web", LINUX)):
            did, _ = devices.touch(d, "", u + (" " if n == "pc2" else "") + ("x" if n == "pc2" else ""))
            x = devices._load(d); x["devices"][did].update(trusted=True); devices._save(d, x)
            ids[n] = did
        assert [devices.channel(devices.get(d, ids[k])) for k in ("pc1", "pc2", "web")] == ["pc", "pc", "web"]
        assert devices.channel({"ua": "Mozilla/5.0 (Linux; Android 14; SM-S916U1; wv)"}) == "app"
        assert devices.make_primary(d, ids["pc1"]) and devices.make_primary(d, ids["web"])
        pr = {k for k, v in devices.all_devices(d).items() if v.get("primary")}
        assert pr == {ids["pc1"], ids["web"]}                    # uno per canale: l'app PC non toglie il principale al web
        assert devices.make_primary(d, ids["pc2"])
        pr = {k for k, v in devices.all_devices(d).items() if v.get("primary")}
        assert pr == {ids["pc2"], ids["web"]}
        order = [r["via"] for r in devices.public_list(d)]
        assert order == sorted(order, key=lambda v: {"app": 0, "pc": 1, "web": 2}[v])
    html = (ROOT / "vabs" / "web_static" / "index.html").read_text(encoding="utf-8")
    assert "🖥 App PC" in html and "★ principale PC" in html
    from vabs import i18n_en
    assert "🖥 App PC" in i18n_en.EN and "★ principale PC" in i18n_en.EN


def test_user_agent_per_sistema():
    old = desktop.PLATFORM
    try:
        for plat, key in (("linux", "Linux"), ("darwin", "Mac OS X"), ("win32", "Windows")):
            desktop.PLATFORM = plat
            ua = desktop.desktop_ua()
            assert key in ua and "VabsDesktop" in ua and devices.channel({"ua": ua}) == "pc"
    finally:
        desktop.PLATFORM = old
    argv = desktop.browser_argv("/usr/bin/chromium", "http://127.0.0.1:1/", Path("/tmp/p"), ua=desktop.desktop_ua())
    assert any(a.startswith("--user-agent=") and "VabsDesktop" in a for a in argv)
    assert not any(a.startswith("--user-agent") for a in desktop.browser_argv("/x", "http://127.0.0.1:1/", Path("/tmp/p")))


def test_host_riconosciuto():
    with tempfile.TemporaryDirectory() as r, tempfile.TemporaryDirectory() as d:
        assert desktop.is_host(Path(r), Path(d)) is False
        (Path(d) / "web_token").write_text("x")
        assert desktop.is_host(Path(r), Path(d)) is True
        (Path(d) / "web_token").unlink()
        (Path(r) / ".env").write_text("")
        assert desktop.is_host(Path(r), Path(d)) is True


def test_parse_e_stato_dei_controlli():
    items = ds.parse_checks(GOOD)
    assert [i[0] for i in items] == ["ok"] * 3 and items[0][1].startswith("OK codice")
    assert ds.state_from({"code": 0, "summary": "controlli: 3 OK", "items": items, "blocking": False}, "it")["phase"] == "ok"
    w = ds.state_from({"code": 0, "summary": "x", "items": ds.parse_checks(WARN), "blocking": False}, "it")
    assert w["phase"] == "warn" and len(w["lines"]) == 1 and "Ollama" in w["lines"][0][1] and w["retry"] is False
    e = ds.state_from({"code": 2, "summary": "✗ controlli: 1 errore/i", "items": ds.parse_checks("riga\n" + BAD), "blocking": True}, "it")
    assert e["phase"] == "error" and e["retry"] is True and any("chmod 600" in l[1] for l in e["lines"]) and "--controlli" in e["note"]
    f = ds.state_from({"code": 99, "summary": "Traceback", "items": [], "blocking": True}, "en")
    assert f["phase"] == "error" and "did not run" in f["lines"][0][1]


def test_precheck_usa_main_py_controlli_e_il_suo_codice_di_uscita():
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        for body, code, blocking in ((GOOD, 0, False), (BAD, 2, True), ("", 1, True)):
            (root / "main.py").write_text(f"import sys\nprint({body!r}, end='')\nsys.exit({code})\n")
            r = ds.precheck(root, sys.executable, timeout=20)
            assert r["blocking"] is blocking, (body, r)
            if body == GOOD:
                assert r["code"] == 0 and len(r["items"]) == 3 and "3 OK" in r["summary"]
            if body == BAD:
                assert r["code"] == 2 and any(i[0] == "err" for i in r["items"])
            if code == 1:
                assert r["code"] == 99
        (root / "main.py").write_text("import time\ntime.sleep(30)\n")
        assert ds.precheck(root, sys.executable, timeout=1)["code"] == 98          # controlli appesi → errore chiaro, non blocco infinito (fix296: «PC occupato», non un errore tecnico)


def test_precheck_vero_sul_progetto():
    r = ds.precheck(ROOT)           # lancia davvero `main.py --controlli` (senza rete né LLM)
    assert r["code"] in (0, 2) and r["items"], r["summary"]


def test_bring_up_mostra_il_motivo_e_non_avvia_se_bloccato():
    states = []
    started = []
    old = (ds.precheck, desktop.Session.ensure_local, desktop.pair_url, desktop.WARN_PAUSE)
    try:
        desktop.pair_url = lambda data, port: f"http://127.0.0.1:{port}/?t=zzz"
        desktop.Session.ensure_local = lambda self, idle_min=0: started.append(1) or (True, "")
        desktop.WARN_PAUSE = 0
        with tempfile.TemporaryDirectory() as t:
            sess = desktop.Session(Path(t), Path(t), Path(t), 8765)
            ds.precheck = lambda root, *a, **k: {"code": 2, "summary": "✗ KO", "items": ds.parse_checks("x\n" + BAD), "blocking": True}
            ok, why = desktop.bring_up(sess, "it", states.append)
            assert ok is False and not started and states[-1]["phase"] == "error" and states[-1]["retry"]     # errore bloccante: niente servizio
            states.clear()
            ds.precheck = lambda root, *a, **k: {"code": 0, "summary": "x", "items": ds.parse_checks(WARN), "blocking": False}
            ok, url = desktop.bring_up(sess, "it", states.append)
            assert ok and url == "http://127.0.0.1:8765/?t=zzz" and started == [1]
            assert [s["phase"] for s in states][0] == "check" and any(s["phase"] == "warn" for s in states)   # avvisi mostrati
            # servizio che non parte → il MOTIVO dal registro
            (Path(t) / "logs").mkdir()
            (Path(t) / "logs" / "desktop-backend.log").write_text("riga\nValueError: porta già usata\n")
            desktop.Session.ensure_local = lambda self, idle_min=0: (False, "il server di V.A.B.S non è partito: vedi logs/desktop-backend.log")
            states.clear()
            ok, why = desktop.bring_up(sess, "it", states.append)
            assert not ok and states[-1]["phase"] == "error" and any("porta già usata" in l[1] for l in states[-1]["lines"])
    finally:
        ds.precheck, desktop.Session.ensure_local, desktop.pair_url, desktop.WARN_PAUSE = old


def test_schermata_senza_iniezioni():
    st = {"phase": "error", "title": "<b>x</b>", "lines": [["err", "<script>alert(1)</script>"]], "note": "a&b", "retry": True}
    page = ds.error_page(st, "it")
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;" in page and "&lt;b&gt;x&lt;/b&gt;" in page
    sp = ds.splash_html("en", "</script><i>")
    assert "</script><i>" not in sp.split("window.vabsStart.update(")[-1] and "Retry" in sp
    init = re.search(r"window\.vabsStart\.update\((\{.*\})\);", sp).group(1)
    assert json.loads(init.replace("<\\/", "</"))["msg"] == "</script><i>"
    assert "pywebview.api[a]" in sp and "vabsAct(\"retry\")" in sp and "vabsAct(\"quit\")" in sp
    api = ds.Api()
    api.retry()
    assert api.retry_ev.is_set() and not api.quit_ev.is_set()


def test_webview_e_motore_con_ripiego():
    """fix190: di serie la finestra NATIVA (app vera, voce col ponte locale); Chromium se non c'è o se lo chiedi."""
    import os
    old = (desktop._webview_installed, desktop.find_browser)
    try:
        os.environ.pop("VABS_APP_ENGINE", None)
        desktop._webview_installed = lambda: True
        desktop.find_browser = lambda: "/usr/bin/chromium"
        assert desktop.engine() == "webview"                        # app vera di serie
        os.environ["VABS_APP_ENGINE"] = "chromium"
        assert desktop.engine() == "chromium"
        os.environ["VABS_APP_ENGINE"] = "webview"
        desktop._webview_installed = lambda: False
        assert desktop.engine() == "chromium"                       # non installata → ripiego su Chromium
        os.environ["VABS_APP_ENGINE"] = "browser"
        assert desktop.engine() == "browser"
        os.environ.pop("VABS_APP_ENGINE")
        desktop.find_browser = lambda: None
        assert desktop.engine() == "browser"
        desktop._webview_installed = lambda: True
        assert desktop.engine() == "webview"
    finally:
        os.environ.pop("VABS_APP_ENGINE", None)
        desktop._webview_installed, desktop.find_browser = old


def test_ripiego_se_la_finestra_nativa_non_parte():
    seen = []
    old = {n: getattr(desktop, n) for n in ("engine", "run_webview", "_run_host_fallback", "is_host", "find_browser")}
    try:
        desktop.engine = lambda: "webview"
        desktop.is_host = lambda r, d: True
        desktop.find_browser = lambda: "/usr/bin/chromium"
        desktop.run_webview = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("niente GTK"))
        desktop._run_host_fallback = lambda root, data, workdir, lang, port, eng, out: seen.append(eng) or 0
        with tempfile.TemporaryDirectory() as t:
            out = []
            assert desktop.cli(ROOT, Path(t), Path(t), out=out.append) == 0
            assert seen == ["chromium"] and any("RuntimeError" in o for o in out)
    finally:
        for n, v in old.items():
            setattr(desktop, n, v)


def test_lanciatori_client_e_host():
    with tempfile.TemporaryDirectory() as t:
        old = desktop.PLATFORM
        try:
            desktop.PLATFORM = "darwin"
            desktop.install_launcher(ROOT, Path(t), home=Path(t))
            assert " --app\n" in (Path(t) / "Applications/V.A.B.S.app/Contents/MacOS/vabs").read_text()
            desktop.install_launcher(ROOT, Path(t), home=Path(t), client=True)
            assert "--app-client" in (Path(t) / "Applications/V.A.B.S.app/Contents/MacOS/vabs").read_text()
        finally:
            desktop.PLATFORM = old
    sh = (ROOT / "setup_desktop.sh").read_text()
    assert "--client" in sh and "--app-client" in sh and "Cambia PC (questo o un altro)" not in sh
    assert "--client" in (ROOT / "setup.sh").read_text() and "$Client" in (ROOT / "install.ps1").read_text()
    main = (ROOT / "main.py").read_text()
    assert '"--app-client"' in main and "client=args.client" in main and "client=args.app_client" in main


def test_pywebview_nei_lock_e_nelle_licenze():
    """La finestra nativa è OPZIONALE e a parte (requirements-app.*): mai nell'installazione base, sempre con hash."""
    assert "pywebview" not in (ROOT / "requirements.txt").read_text().lower()
    assert "pywebview" in (ROOT / "requirements-app.txt").read_text()
    lock = (ROOT / "requirements-app.lock").read_text()
    assert re.search(r"^pywebview==\d", lock, re.M) and re.search(r"^pygobject==3\.5[1-9]|^pygobject==3\.[6-9]", lock, re.M)
    for m in re.finditer(r"^(\S+==\S+)[^\n]*\\\n((?:\s+--hash=sha256:[0-9a-f]{64}.*\n?)+)", lock, re.M):
        assert m.group(2)                                  # ogni voce ha il suo hash
    assert lock.count("==") == lock.count("--hash=sha256:") or all("--hash=sha256:" in blk for blk in lock.split("\n\n")[1:] if "==" in blk)
    assert "requirements-app.lock" in (ROOT / "aggiorna_lock.sh").read_text()
    for f in ("setup.sh", "install.ps1", "update.sh"):
        t = (ROOT / f).read_text()
        assert "requirements-app.lock" in t and "--require-hashes" in t, f
    ps = (ROOT / "install.ps1").read_text().split("requirements-app.lock", 1)[1][:900]
    assert "Die" not in ps and "Warn" in ps                   # mai bloccante
    for f in ("docs/it/LICENZE-TERZE-PARTI.md", "docs/en/THIRD-PARTY-LICENSES.md"):
        path = next(q for q in (ROOT / "pubblico" / f, ROOT / f) if q.exists())     # privato: pubblico/docs/…; copia pubblica: docs/…
        t = path.read_text()
        assert "pywebview" in t and "PyGObject" in t and "LGPL" in t, f


def _exec_argv(line: str) -> list[str]:
    """Il valore di Exec= come lo legge la specifica freedesktop: 1) nel file «\\\\» è «\\»; 2) tra virgolette «\\"», «\\`», «\\$», «\\\\» sono il carattere
    seguente; 3) «%%» è «%»."""
    BS = chr(92)
    v = line.split("=", 1)[1].replace(BS + BS, BS)
    out, cur, q, i, has = [], "", False, 0, False
    while i < len(v):
        c = v[i]
        if q and c == BS and i + 1 < len(v) and v[i + 1] in ('"', "`", "$", BS):
            cur += v[i + 1]; i += 2; continue
        if c == '"':
            q = not q; has = True
        elif c == " " and not q:
            if has or cur:
                out.append(cur); cur, has = "", False
        else:
            cur += c; has = True
        i += 1
    if has or cur:
        out.append(cur)
    return [a.replace("%%", "%") for a in out]


@salta_su_windows("nome di cartella vietato da Windows")
def test_lanciatore_linux_con_cartella_difficile():
    import shutil, subprocess as sp
    with tempfile.TemporaryDirectory() as t:
        proj = Path(t) / 'Mia cartella $HOME "x" `y` 100%'
        (proj / "assets").mkdir(parents=True)
        for f in ("setup_desktop.sh", "vabs.sh", "vabs-desktop.sh"):
            shutil.copy(ROOT / f, proj / f)
        shutil.copy(ROOT / "assets" / "vabs.svg", proj / "assets" / "vabs.svg")
        (proj / "vabs.sh").chmod(0o755)
        home = Path(t) / "home"
        home.mkdir()
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "XDG_DATA_HOME": str(home / "share"), "XDG_DESKTOP_DIR": str(home / "Scrivania")}
        r = sp.run(["bash", str(proj / "setup_desktop.sh"), "--client"], capture_output=True, text=True, env=env)
        assert r.returncode == 0, r.stderr
        entry = (home / "share" / "applications" / "vabs.desktop").read_text()
        execs = [l for l in entry.splitlines() if l.startswith("Exec=")]
        main = _exec_argv(execs[0])
        assert main == [str(proj / "vabs.sh"), "--app-client"], main
        assert any(_exec_argv(l)[:2] == [str(proj / "vabs.sh"), "--app-cambia"] for l in execs[1:]), execs
        assert any(str(proj / "vabs-desktop.sh") in _exec_argv(l) for l in execs[1:])


def test_codice_non_nella_riga_di_comando_del_browser():
    with tempfile.TemporaryDirectory() as t:
        argv_seen = []
        old = desktop.subprocess.Popen

        class P:
            def __init__(self, argv, **k): argv_seen.append(argv)
            def wait(self): return 0
        desktop.subprocess.Popen = P
        try:
            desktop._run_chromium("/usr/bin/chromium", "http://127.0.0.1:8765/?t=SEGRETO12345", Path(t))
        finally:
            desktop.subprocess.Popen = old
        flat = " ".join(argv_seen[0])
        assert "SEGRETO" not in flat and "--app=file://" in flat and "--user-agent=" in flat
        page = next(Path(t, "desktop-profile").glob("apri-*.html"))
        assert posix_mode(page, 0o600) == 0o600 and "SEGRETO12345" in page.read_text()
        # indirizzi senza codice (client remoto, pagina di scelta) restano diretti
        argv_seen.clear()
        desktop.subprocess.Popen = P
        try:
            desktop._run_chromium("/usr/bin/chromium", "https://pc.x.ts.net/", Path(t))
        finally:
            desktop.subprocess.Popen = old
        assert "--app=https://pc.x.ts.net/" in argv_seen[0]


def test_browser_predefinito_non_ferma_il_server_subito():
    seen = {}
    old = {n: getattr(desktop, n) for n in ("bring_up", "find_browser")}
    import webbrowser as wb
    old_open = wb.open
    try:
        desktop.find_browser = lambda: None
        def fake(sess, lang, report, idle_min=0):
            seen["idle"] = idle_min
            sess.proc = type("Pr", (), {"poll": lambda s: None, "terminate": lambda s: seen.setdefault("killed", True)})()
            return True, "http://127.0.0.1:8765/?t=x"
        desktop.bring_up = fake
        wb.open = lambda u: seen.setdefault("opened", u)
        with tempfile.TemporaryDirectory() as t:
            assert desktop._run_host_fallback(ROOT, Path(t), Path(t), "it", 8765, "browser", print) == 0
        assert seen["idle"] == 30 and "killed" not in seen and seen["opened"].startswith("http://127.0.0.1:8765/")
    finally:
        wb.open = old_open
        for n, v in old.items():
            setattr(desktop, n, v)


def test_starter_chromium_controlli_riprova_e_consegna_unica():
    """La finestra Chromium si apre subito sulla schermata di avvio (server locale con percorso segreto): errore → Riprova → entra; l'indirizzo con il codice esce UNA volta."""
    import http.client, time
    calls = []
    old = desktop.bring_up
    quits = []
    try:
        def fake(sess, lang, report, idle_min=0):
            calls.append(1)
            if len(calls) == 1:
                report({"phase": "error", "title": "V.A.B.S non può partire", "lines": [["err", "sicurezza: .env leggibile da altri"]], "note": "x", "retry": True})
                return False, "KO"
            report({"phase": "open", "title": "V.A.B.S", "msg": "Apro V.A.B.S…", "lines": [], "note": "", "retry": False})
            return True, "http://127.0.0.1:8765/?t=CODICE123"
        desktop.bring_up = fake
        with tempfile.TemporaryDirectory() as t:
            st = desktop.Starter(desktop.Session(Path(t), Path(t), Path(t), 8765), "it", on_quit=lambda: quits.append(1))
            st.start()
            try:
                def req(method, path, host=None, origin=None):
                    c = http.client.HTTPConnection("127.0.0.1", st.port, timeout=5)
                    c.request(method, path, None, {"Host": host or f"127.0.0.1:{st.port}", **({"Origin": origin} if origin else {})})
                    r = c.getresponse()
                    return r.status, r.read().decode()
                def wait_state(pred):
                    for _ in range(100):
                        code, body = req("GET", f"/{st.token}/state")
                        j = json.loads(body)
                        if pred(j):
                            return j
                        time.sleep(0.05)
                    raise AssertionError("stato non raggiunto")
                assert req("GET", "/")[0] == 404 and req("GET", "/sbagliato/state")[0] == 404
                assert req("GET", f"/{st.token}", host="evil.example")[0] == 404 and req("GET", f"/{st.token}/state", origin="https://evil.example")[0] == 404
                code, page = req("GET", f"/{st.token}")
                assert code == 200 and f'"{st.token}"' in page and "/state" in page
                err = wait_state(lambda j: j["phase"] == "error")
                assert err["retry"] and "chmod" not in json.dumps(err) and ".env leggibile" in json.dumps(err, ensure_ascii=False)
                assert req("POST", f"/{st.token}/retry", origin="https://evil.example")[0] == 404
                assert req("POST", f"/{st.token}/retry")[0] == 200
                ok = wait_state(lambda j: "url" in j)
                assert ok["url"] == "http://127.0.0.1:8765/?t=CODICE123" and len(calls) == 2
                assert "url" not in json.loads(req("GET", f"/{st.token}/state")[1])      # consegna unica
                assert req("POST", f"/{st.token}/quit")[0] == 200 and quits == [1] and st.quit_ev.is_set()
            finally:
                st.close()
    finally:
        desktop.bring_up = old


def test_chromium_dedicato_usa_la_schermata_e_non_ha_il_codice_in_argv():
    seen = {}
    old = {n: getattr(desktop, n) for n in ("find_browser", "_run_chromium", "Starter")}
    try:
        desktop.find_browser = lambda: "/usr/bin/chromium"
        class FakeStarter:
            worker = type("W", (), {"join": lambda s, t=None: None, "is_alive": lambda s: False})(); state = {"phase": "open"}
            def __init__(self, sess, lang, on_quit=None): seen["lang"] = lang
            def start(self): seen["started"] = True
            def url(self): return "http://127.0.0.1:50000/segreto"
            def close(self): seen["closed"] = True
        desktop.Starter = FakeStarter
        desktop._run_chromium = lambda browser, url, data, wait=True, holder=None: seen.update(url=url) or 0
        with tempfile.TemporaryDirectory() as t:
            assert desktop._run_host_fallback(ROOT, Path(t), Path(t), "it", 8765, "chromium", print) == 0
        assert seen["started"] and seen["closed"] and seen["url"] == "http://127.0.0.1:50000/segreto"
    finally:
        for n, v in old.items():
            setattr(desktop, n, v)
    with tempfile.TemporaryDirectory() as t:                       # percorso segreto locale → paginetta, non riga di comando
        argv_seen = []
        old_p = desktop.subprocess.Popen
        class P:
            def __init__(self, argv, **k): argv_seen.append(argv)
            def wait(self): return 0
        desktop.subprocess.Popen = P
        try:
            desktop._run_chromium("/usr/bin/chromium", "http://127.0.0.1:50000/SEGRETISSIMO", Path(t))
        finally:
            desktop.subprocess.Popen = old_p
        assert "SEGRETISSIMO" not in " ".join(argv_seen[0])


def test_browser_predefinito_errore_apre_la_pagina_con_il_motivo():
    seen = {}
    import webbrowser as wb
    old = {n: getattr(desktop, n) for n in ("bring_up", "find_browser")}
    old_open = wb.open
    try:
        desktop.find_browser = lambda: None
        def fake(sess, lang, report, idle_min=0):
            report({"phase": "error", "title": "T", "lines": [["err", "sicurezza: .env leggibile da altri"]], "note": "x", "retry": True})
            return False, "KO"
        desktop.bring_up = fake
        wb.open = lambda u: seen.setdefault("url", u)
        with tempfile.TemporaryDirectory() as t:
            out = []
            assert desktop._run_host_fallback(ROOT, Path(t), Path(t), "it", 8765, "browser", out.append) == 1
            page = Path(url2pathname(seen["url"][len("file://"):]))
            assert page.name == "avvio-errore.html" and ".env leggibile" in page.read_text() and any(".env" in o for o in out)
    finally:
        wb.open = old_open
        for n, v in old.items():
            setattr(desktop, n, v)


def test_pagina_errore_statica_senza_script():
    pg = ds.error_page({"phase": "error", "title": "T", "lines": [["err", "x"]], "note": ds.texts("it")["fix"]}, "it")
    assert "<script" not in pg and 'id="retry"' not in pg and "riapri l'app" in pg


def test_nessun_riferimento_al_vecchio_nome_nel_codice():
    bad = []
    for f in list((ROOT / "vabs").rglob("*.py")) + [ROOT / "main.py"] + list((ROOT / "vabs" / "web_static").glob("*")):
        if "jarvis" in f.read_text(encoding="utf-8", errors="ignore").lower():
            bad.append(f.name)
    assert not bad, bad


def test_origine_esatta_per_il_microfono():
    o = "http://127.0.0.1:8765"
    assert desktop.same_origin("http://127.0.0.1:8765/?t=1", o) and desktop.same_origin("https://vabs.x/a", "https://vabs.x:443")
    for bad in ("http://127.0.0.1:87650/", "http://127.0.0.1.evil.com:8765/", "https://127.0.0.1:8765/", "http://127.0.0.1:0/", "http://u:p" + chr(64) + "127.0.0.1:8765/", "", "javascript:1"):
        assert not desktop.same_origin(bad, o), bad
    assert not desktop.same_origin("https://vabs.example.attacker.com/", "https://vabs.example")
    assert not desktop.same_origin("http://h.x:0/", "http://h.x") and not desktop.same_origin("http://h.x/", "http://h.x:0")


def test_riprova_non_avvia_un_secondo_server():
    started = []
    old = (desktop.start_backend, desktop.wait_ready, desktop.backend_ready, desktop.port_in_use)
    class Pr:
        def poll(self): return None
    try:
        desktop.backend_ready = lambda port, timeout=3.0: False
        desktop.port_in_use = lambda port: False
        desktop.start_backend = lambda *a, **k: started.append(1) or Pr()
        desktop.wait_ready = lambda port, proc, timeout=0: False
        with tempfile.TemporaryDirectory() as t:
            sess = desktop.Session(Path(t), Path(t), Path(t), 8765)
            assert sess.ensure_local()[0] is False and sess.ensure_local()[0] is False and sess.ensure_local()[0] is False
            assert started == [1]                          # un solo processo, anche dopo più «Riprova»
    finally:
        desktop.start_backend, desktop.wait_ready, desktop.backend_ready, desktop.port_in_use = old


def test_host_origin_rigorosi():
    ok = desktop._local_request_ok
    H = lambda host, origin=None: {k: v for k, v in (("Host", host), ("Origin", origin)) if v is not None}
    class D(dict):
        def get(self, k, d=None): return dict.get(self, k, d)
    assert ok(D(H("127.0.0.1:5000")), 5000) and ok(D(H("localhost:5000", "http://127.0.0.1:5000")), 5000) and ok(D(H("127.0.0.1:5000")))
    for host, origin in (("127.0.0.1:5001", None), ("127.0.0.1", None), ("127.0.0.1:abc", None), ("127.0.0.1:5000:1", None), ("evil.com:5000", None),
                         ("127.0.0.1:5000", "https://127.0.0.1:5000"), ("127.0.0.1:5000", "http://127.0.0.1:5001"), ("127.0.0.1:5000", "http://u:p" + chr(64) + "127.0.0.1:5000"),
                         ("127.0.0.1:5000", "http://evil.com:5000"), ("127.0.0.1:5000", "null"), ("", None), ("u:p" + chr(64) + "127.0.0.1:5000", None)):
        assert not ok(D(H(host, origin)), 5000), (host, origin)


def test_chiusura_durante_l_avvio_non_lascia_servizi():
    stopped, started = [], []
    old = (desktop.start_backend, desktop.wait_ready, desktop.backend_ready, desktop.port_in_use)
    class Pr:
        def poll(self): return None if not stopped else 0
        def terminate(self): stopped.append("t")
        def wait(self, t=None): return 0
    try:
        desktop.backend_ready = lambda port, timeout=3.0: False
        desktop.port_in_use = lambda port: False
        def start(*a, **k):
            started.append(1)
            return Pr()
        desktop.start_backend = start
        with tempfile.TemporaryDirectory() as t:
            sess = desktop.Session(Path(t), Path(t), Path(t), 8765)
            def slow_ready(port, proc, timeout=0):
                sess.stop()                       # la finestra si chiude proprio mentre il servizio sta partendo
                return True
            desktop.wait_ready = slow_ready
            ok, why = sess.ensure_local()
            assert not ok and why == "chiuso" and stopped == ["t"] and sess.proc is None
            assert sess.ensure_local() == (False, "chiuso") and started == [1]   # dopo la chiusura non si avvia più nulla
    finally:
        desktop.start_backend, desktop.wait_ready, desktop.backend_ready, desktop.port_in_use = old


def test_avvio_lento_o_finestra_gia_aperta_non_lascia_server_orfano():
    stops, seen = [], {}
    old = {n: getattr(desktop, n) for n in ("find_browser", "_run_chromium", "Starter", "STARTER_GRACE", "Session")}
    try:
        desktop.find_browser = lambda: "/usr/bin/chromium"
        desktop.STARTER_GRACE = 0.2
        class S:
            proc = "PROC"
            def __init__(self, *a, **k): pass
            def stop(self): stops.append(1)
        desktop.Session = S
        class FakeStarter:
            state = {"phase": "check"}
            class worker:
                @staticmethod
                def join(t=None): pass
                @staticmethod
                def is_alive(): return True          # l'avvio non è finito entro il tempo
            def __init__(self, sess, lang, on_quit=None): seen["sess"] = sess
            def start(self): pass
            def url(self): return "http://127.0.0.1:1/x"
            def close(self): pass
        desktop.Starter = FakeStarter
        desktop._run_chromium = lambda *a, **k: 0       # Chromium esce subito (finestra già aperta altrove)
        with tempfile.TemporaryDirectory() as t:
            desktop._run_host_fallback(ROOT, Path(t), Path(t), "it", 8765, "chromium", print)
        assert stops == [1] and seen["sess"].proc == "PROC"   # niente proc=None: lo ferma il finally
    finally:
        for n, v in old.items():
            setattr(desktop, n, v)


def test_riprova_premuto_subito_dopo_l_errore_non_si_perde():
    calls = []
    old = desktop.bring_up
    try:
        def fake(sess, lang, report, idle_min=0):
            calls.append(1)
            if len(calls) == 1:
                report({"phase": "error", "title": "T", "lines": [["err", "x"]], "note": "", "retry": True})
                st.retry_ev.set()           # «Riprova» premuto PRIMA che il worker arrivi ad aspettare
                return False, "KO"
            return True, "http://127.0.0.1:1/?t=a"
        desktop.bring_up = fake
        with tempfile.TemporaryDirectory() as t:
            st = desktop.Starter(desktop.Session(Path(t), Path(t), Path(t), 8765), "it")
            st.worker.start()
            st.worker.join(5)
            assert not st.worker.is_alive() and len(calls) == 2 and "url" in st.state
            st.httpd.server_close()
    finally:
        desktop.bring_up = old


def test_voce_locale_nella_finestra_nativa():
    """WebKitGTK non ha SpeechRecognition: la finestra espone listen/stop (ponte come l'app Android) e la trascrizione è locale."""
    calls = []
    old = (desktop._eval_js,)
    from vabs import voice
    old_listen = voice.listen
    try:
        desktop._eval_js = lambda win, js: calls.append(js)
        class B:
            def retry(self): pass
            def quit(self): pass
        api = desktop.VoiceApi(B(), "it")
        api._window = object()
        async def fake(lang, ev=None, on_level=None):
            assert lang == "en"
            return " ciao mondo "
        voice.listen = fake
        api.listen("en-US")
        for _ in range(100):
            if any("onend" in c for c in calls):
                break
            time.sleep(0.05)
        joined = " ".join(calls)
        assert 'onresult&&window.vabsNative.onresult("ciao mondo")' in joined and calls[-1].count("onend") == 2
        calls.clear()
        async def boom(lang, ev=None, on_level=None):
            raise voice.VoiceError("nessun trascrittore")
        voice.listen = boom
        api.listen("it")
        for _ in range(100):
            if any("onend" in c for c in calls):
                break
            time.sleep(0.05)
        assert any("onerror" in c and "nessun trascrittore" in c for c in calls)
        assert api._busy.acquire(blocking=False)       # il blocco si rilascia sempre
        api._busy.release()
    finally:
        desktop._eval_js = old[0]
        voice.listen = old_listen
    assert "VabsNative" in desktop.SHIM_JS and "SpeechRecognition" in desktop.SHIM_JS and "messageHandlers.vabs" in desktop.SHIM_JS   # Linux: ponte WebKit (js_api di pywebview usa eval(), vietato dalla CSP)   # il ponte si crea solo se il motore non ha la voce
    pub = {n for n in dir(desktop.VoiceApi) if not n.startswith("_")}
    assert pub == {"listen", "stop", "retry", "quit", "password"}, pub     # solo questi comandi (password: la prima, e solo mentre la chiede, fix296) sono esposti alla pagina


def test_una_sola_app_aperta_e_biglietto_per_la_sveglia():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        import subprocess as sp
        assert desktop.single_instance(d) is True
        code = "import sys;from pathlib import Path;from vabs import desktop;print(desktop.single_instance(Path(sys.argv[1]), wake=sys.argv[2]=='1'))"
        env = {**os.environ, "PYTHONPATH": str(ROOT)}
        r = sp.run([sys.executable, "-c", code, str(d), "0"], capture_output=True, text=True, env=env)
        assert r.stdout.strip() == "False" and (d / "desktop.signal").read_text() == "raise"
        r = sp.run([sys.executable, "-c", code, str(d), "1"], capture_output=True, text=True, env=env)
        assert r.stdout.strip() == "False" and (d / "desktop.signal").read_text() == "wake"
        assert "signal.signal(signal.SIGUSR" not in (ROOT / "vabs" / "desktop.py").read_text()   # WebKit usa SIGUSR1: segnali nostri = crash


@salta_su_windows("registratore finto POSIX")
def test_voce_streaming_vosk_con_registratore_finto():
    """Il ponte nativo usa Vosk in streaming (testo mentre parli) e termina sul silenzio; senza modello ripiega su Whisper."""
    import math, struct
    pcm = bytearray(b"\0\0" * 16000) + bytearray(b"".join(struct.pack("<h", int(6000 * math.sin(i * 0.12))) for i in range(16000 * 2))) + bytearray(b"\0\0" * 16000 * 4)
    with tempfile.TemporaryDirectory() as t:
        raw = Path(t) / "x.raw"
        raw.write_bytes(bytes(pcm))
        os.environ["VABS_REC_CMD"] = f"sh -c 'cat {raw}; sleep 5'"
        calls = []
        old = desktop._eval_js
        desktop._eval_js = lambda w, js: calls.append(js)
        try:
            class B:
                def retry(self): pass
                def quit(self): pass
            data = Path.home() / ".local" / "share" / "vabs"
            api = desktop.VoiceApi(B(), "it", data)
            api._window = object()
            fake = {"n": 0}
            class Rec:
                def __init__(self, *a): pass
                def AcceptWaveform(self, f):
                    fake["n"] += 1
                    return fake["n"] % 20 == 0
                def Result(self): return json.dumps({"text": "apri i documenti"})
                def PartialResult(self): return json.dumps({"partial": "apri"})
                def FinalResult(self): return json.dumps({"text": "apri i documenti"})
            import types
            vosk = types.SimpleNamespace(KaldiRecognizer=Rec)
            sys.modules["vosk"] = vosk
            desktop._VOSK_MODELS["it"] = object()
            api.listen("it")
            for _ in range(200):
                if any("onend" in c for c in calls):
                    break
                time.sleep(0.05)
            joined = " ".join(calls)
            assert '.onresult("apri")' in joined and '.onresult("apri i documenti")' in joined and joined.rstrip().endswith("onend&&window.vabsNative.onend()")
        finally:
            desktop._eval_js = old
            desktop._VOSK_MODELS.pop("it", None)
            sys.modules.pop("vosk", None)
            os.environ.pop("VABS_REC_CMD", None)


def test_ponte_gtk_non_usa_js_api_con_eval():
    src = (ROOT / "vabs" / "desktop.py").read_text()
    assert "register_script_message_handler(\"vabs\")" in src and "_install_bridge(win, api" in src
    assert 'msg.get("a") == "listen"' in src and 'msg.get("a") == "stop"' in src     # solo questi due comandi
    assert "win.evaluate_js(" not in src.replace("        win.evaluate_js(js)", "")   # niente evaluate_js (eval) fuori dal ripiego non-Linux


def test_blocco_windows_simulato():
    """Su Windows non c'è fcntl: si usa msvcrt.locking (simulato: il primo blocco riesce, i successivi no)."""
    import types
    held = {"n": 0}
    fake = types.SimpleNamespace(LK_NBLCK=2)
    def locking(fd, mode, n):
        held["n"] += 1
        if held["n"] > 1:
            raise OSError("bloccato")
    fake.locking = locking
    saved = {k: sys.modules.get(k) for k in ("fcntl", "msvcrt")}
    sys.modules["fcntl"] = None          # import fcntl → ImportError, come su Windows
    sys.modules["msvcrt"] = fake
    old_fd, old_path = desktop._LOCK_FD, desktop._LOCK_PATH
    try:
        with tempfile.TemporaryDirectory() as t:
            desktop._LOCK_FD = desktop._LOCK_PATH = None
            assert desktop.single_instance(Path(t)) is True
            desktop._LOCK_FD = desktop._LOCK_PATH = None            # un altro processo non conosce il nostro blocco
            assert desktop.single_instance(Path(t), wake=True) is False
            assert (Path(t) / "desktop.signal").read_text() == "wake"
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
        desktop._LOCK_FD, desktop._LOCK_PATH = old_fd, old_path


def test_mac_microfono_wake_fresco_e_fail_open_avvisa():
    import tempfile as tf
    old = desktop.PLATFORM
    try:
        desktop.PLATFORM = "darwin"
        with tf.TemporaryDirectory() as t:
            desktop.install_launcher(ROOT, Path(t), home=Path(t))
            plist = (Path(t) / "Applications" / "V.A.B.S.app" / "Contents" / "Info.plist").read_text()
            assert "NSMicrophoneUsageDescription" in plist      # senza, macOS chiude l'app alla richiesta del microfono
    finally:
        desktop.PLATFORM = old
    assert "VABS_WAKE" in (ROOT / "vabs" / "desktop.py").read_text() and "WAKE_FRESH_JS" in (ROOT / "vabs" / "desktop.py").read_text()
    warns = []
    with tf.TemporaryDirectory() as t:
        blocker = Path(t) / "dati"
        blocker.write_text("file, non cartella")                # la cartella dati non si può creare → fail-open DICHIARATO
        assert desktop.single_instance(blocker / "sub", warn=warns.append) is True and warns and "più finestre" in warns[0]
    # un secondo avvio con Chromium: porta in primo piano come può (xdotool/wmctrl/osascript), mai un crash
    seen = []
    old_run, old_which, old_pl = desktop.subprocess.run, desktop.shutil.which, desktop.PLATFORM
    try:
        desktop.PLATFORM = "linux"
        desktop.shutil.which = lambda n: "/usr/bin/xdotool" if n == "xdotool" else None
        desktop.subprocess.run = lambda argv, **k: seen.append(argv) or types.SimpleNamespace(returncode=0)
        assert desktop.raise_external_window() is True and seen[0][:3] == ["xdotool", "search", "--class"]
        desktop.PLATFORM = "win32"
        assert desktop.raise_external_window() is False
    finally:
        desktop.subprocess.run, desktop.shutil.which, desktop.PLATFORM = old_run, old_which, old_pl


def test_sveglia_a_freddo_con_chromium_via_frammento():
    html = (ROOT / "vabs" / "web_static" / "index.html").read_text()
    assert 'location.hash !== "#ascolta"' in html and '$("#gVoice")' in html and "history.replaceState" in html
    old = desktop.bring_up
    try:
        desktop.bring_up = lambda sess, lang, report, idle_min=0: (True, "http://127.0.0.1:8765/?t=ABCDEF")
        os.environ["VABS_WAKE"] = "1"
        with tempfile.TemporaryDirectory() as t:
            st = desktop.Starter(desktop.Session(Path(t), Path(t), Path(t), 8765), "it")
            st.worker.start()
            st.worker.join(5)
            assert st.state["url"].endswith("?t=ABCDEF#ascolta") and "VABS_WAKE" not in os.environ
            st.httpd.server_close()
        with tempfile.TemporaryDirectory() as t:
            st = desktop.Starter(desktop.Session(Path(t), Path(t), Path(t), 8765), "it")
            st.worker.start()
            st.worker.join(5)
            assert st.state["url"].endswith("?t=ABCDEF")            # senza sveglia: nessun ascolto automatico
            st.httpd.server_close()
    finally:
        os.environ.pop("VABS_WAKE", None)
        desktop.bring_up = old


def test_app_pc_senza_pulsante_notifiche_push():
    html = (ROOT / "vabs" / "web_static" / "index.html").read_text()
    assert "const DESKTOP_APP = /VabsDesktop/.test(navigator.userAgent)" in html
    assert "NATIVE || DESKTOP_APP" in html and "#oNav [data-s=notifiche]{display:none}" in html
    assert "nell'app PC non ci sono le notifiche push" in html


def test_nessun_endpoint_nuovo():
    src = (ROOT / "vabs" / "webui.py").read_text()
    assert "desktop" not in src.lower().replace("desktop,", "")


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix184: {ok}/{len(ts)} OK")
