"""fix292 — I comandi che nell'app si potevano solo scrivere: lavori avviati dalla chat (/bg) e cartelle tenute d'occhio (/watch) in «Lavori»,
/autocollaudo in «Manutenzione». Modelli finti: niente rete, nessuna prova vera avviata."""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import traceback
from pathlib import Path
from unittest import mock

from tests.test_step11 import env, run
from tests.test_fix264 import Web

from vabs import autotest, background, sandbox, scheduler, watcher, web_tools, webui
from vabs.i18n_en import WEB as EN
from vabs.i18n_web import catalog
from vabs.i18n_world import CATALOGS

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
JS = HTML[HTML.index("<script>"):]
CAT = {"en": EN, **{c: catalog(c) for c in ("es", "fr", "de", "pt")}, **CATALOGS}


def _web(e, reply="**fatto**"):
    """Come nel servizio vero: le Impostazioni leggono i modelli, i lavori hanno un agente loro (qui finto)."""
    w = Web(e); w.srv.router = w.cmds.router = e.router
    w.visti, w.avvisi = [], []

    class A:
        session = None
        last_reply = ""

        async def run_turn(self, t):
            w.visti.append(t)
            if "lungo" in t: await asyncio.sleep(60)
            if "guasto" in t: raise RuntimeError("quota finita")
            self.last_reply = reply
    w.srv.bg = background.BgManager(lambda ui, c: (A(), None), w.ui.confirm, lambda t, b: w.avvisi.append(t))
    return w


def _prove(home):
    """La copia privata: ci sono i documenti delle prove."""
    (home / "docs").mkdir(exist_ok=True); (home / "docs/collaudo.html").write_text("x"); (home / "logs").mkdir(exist_ok=True)
    (home / "CLAUDE.md").write_text("Test: `for f in tests/test_*.py; do t=$(basename $f .py); done`\n")


# ------------------------------------------------------------------ lavori avviati dalla chat
def test_lavori_dalla_chat():
    async def go():
        with env() as e:
            w = _web(e, "x" * 9000); w.srv.redact = lambda s: s.replace("SEGRETO", "[tolto]"); T = lambda **b: w.req("POST", "/api/tools", b)
            assert (await w.req("GET", "/api/tools"))[1]["bg"] == []
            a, _ = w.srv.bg.start("compito con SEGRETO " + "parola " * 20); b, _ = w.srv.bg.start("lavoro lungo"); await asyncio.sleep(0.05)
            s, r = await w.req("GET", "/api/tools"); lungo, corto = r["bg"]
            assert [x["state"] for x in r["bg"]] == ["run", "ok"] and lungo["text"] == "" and lungo["name"] == lungo["what"] == "lavoro lungo", r["bg"]
            assert "SEGRETO" not in json.dumps(r) and corto["name"].endswith("…") and len(corto["name"]) < 75 < len(corto["what"]) and corto["cut"] and len(corto["text"]) == web_tools.RESULT_MAX
            w.visti.clear(); s, r = await T(act="bg_stop", name=str(b.id))
            assert s == 200 and r["text"] == "lavoro fermato" and r["bg"][0]["state"] == "stop" and r["bg"][0]["text"] == "" and not w.srv.bg.running() and w.avvisi[-1].startswith("■"), r
            for n in (str(b.id), "99", "", "x", "²", "-1"): assert (await T(act="bg_stop", name=n))[0] == 400, n
            w.srv.bg.start("guasto"); await asyncio.sleep(0.05); r = (await w.req("GET", "/api/tools"))[1]["bg"][0]; assert r["state"] == "err" and "quota finita" in r["text"], r
            w.srv.bg = None; assert (await w.req("GET", "/api/tools"))[1]["bg"] == [] and (await T(act="bg_stop", name="1"))[0] == 400
    run(go())


def test_in_incognito_non_parte_niente():
    """«/bg compito» passava, «compito e avvisami» no: un lavoro lascia una chat salvata."""
    async def go():
        with env() as e:
            w = _web(e); await w.kind("chat", new=True, private=True); assert w.ag.private
            assert w.srv.send("/bg cosa mia")[1] == "200 OK" and "incognito" in w.told() and w.srv.send("cosa mia e avvisami")[1].startswith("409"); await asyncio.sleep(0.02)
            assert w.visti == [] == w.srv.bg.jobs
            w.srv.send("/bg"); assert "nessun lavoro" in w.told()   # guardare l'elenco si può
            s, r = await w.req("GET", "/api/tools"); assert r["watch"] == {"dirs": [], "here": ""}   # né si segna la cartella
            assert (await w.req("POST", "/api/tools", {"act": "watch_add"}))[0] == 400 and not (e.data / "watch.json").exists()
            await w.kind("chat", new=True); w.srv.send("/bg cosa mia"); await asyncio.sleep(0.02); assert w.visti == ["cosa mia"]
    run(go())


# ------------------------------------------------------------------ cartelle tenute d'occhio
def test_cartelle():
    async def go():
        with env() as e:
            w = _web(e); T = lambda **b: w.req("POST", "/api/tools", b)

            async def fine():
                for _ in range(200):
                    r = (await w.req("GET", "/api/tools"))[1]
                    if r["done"].get("state") != "attesa": return r["done"]
                    await asyncio.sleep(0.02)
            s, r = await T(act="watch"); assert s == 400 and "cartella" in r["error"], r   # niente da guardare
            (w.base / "vecchio.txt").write_text("a"); (w.base / "via.txt").write_text("a")
            s, r = await T(act="watch_add", name="/etc", path="/etc"); d = r["watch"]["dirs"]   # solo quella in uso: un percorso mandato dalla pagina non conta
            assert s == 200 and watcher.WatchConfig(e.data).paths == [str(w.base)] and len(d) == 1 and d[0]["path"].endswith("progetti") and r["watch"]["here"] == "", r
            assert (await T(act="watch_add"))[0] == 400   # c'è già
            (w.base / "nuovo.txt").write_text("b"); (w.base / "vecchio.txt").write_text("cambiato"); (w.base / "via.txt").unlink(); (w.base / ".env").write_text("K=1")
            with mock.patch.object(watcher, "health_alerts", lambda: ["disco / al 95% (3 GB liberi)"]):
                s, r = await T(act="watch"); assert s == 200, r
                r = await fine()   # il punto di partenza era già stato preso: il primo controllo dice già qualcosa
                assert r["state"] == "ok" and [(x["added"], x["modified"], x["removed"]) for x in r["dirs"]] == [(1, 1, 1)] and r["bad"] and ".env" not in json.dumps(r), r
            with mock.patch.object(watcher, "health_alerts", list):
                await T(act="watch"); r = await fine(); assert r["dirs"] == [] == r["bad"], r
            for n in ("", "/etc", str(w.base)): assert (await T(act="watch_remove", name=n))[0] == 400, n
            s, r = await T(act="watch_remove", name=d[0]["id"]); assert s == 200 and r["watch"]["dirs"] == [] and r["watch"]["here"] and (w.base / "nuovo.txt").exists(), r
    run(go())


# ------------------------------------------------------------------ autocollaudo
def test_prove():
    async def go():
        with env() as e:
            w = _web(e); T = lambda **b: w.req("POST", "/api/tools", b); home, lock, partiti = Path(e.router.home), e.data / "autocollaudo.lock", []

            def parte(h, mode="completo"):
                partiti.append(mode); (home / "logs/autocollaudo-ultimo.out").write_text("".join(f"riga {i}\n" for i in range(20))); lock.write_text(str(os.getpid())); return "log"
            with mock.patch.object(autotest, "launch_background", parte):
                assert (await w.req("GET", "/api/tools"))[1]["selftest"] is None   # copia pubblica: il pulsante non c'è
                s, r = await T(act="selftest", level="parallelo"); assert s == 400 and "non disponibile" in r["error"] and not partiti, r
                _prove(home); assert (await w.req("GET", "/api/tools"))[1]["selftest"] == {"on": False, "lines": []}
                for x in (None, "", "ripristina", "rapido", "completo; rm", ["completo"]): assert (await T(act="selftest", level=x))[0] == 400 and not partiti, x
                w.srv.bg.start("lavoro lungo"); await asyncio.sleep(0.02); assert (await T(act="selftest", level="completo"))[1]["error"] == web_tools.BUSY; await T(act="bg_stop", name="1")
                for ck in (w.ck, "vabs_s=" + w.srv.new_session(), ""):   # dispositivo fidato senza password, ospite, nessuno
                    for b in ({"act": "selftest", "level": "completo"}, {"act": "watch_add"}, {"act": "watch"}, {"act": "watch_remove", "name": "x"}, {"act": "bg_stop", "name": "1"}):
                        assert (await w.req("POST", "/api/tools", b, cookie=ck))[0] in (401, 403), (ck, b)
                assert not partiti and not (e.data / "watch.json").exists()
                s, r = await T(act="selftest", level="parallelo"); assert s == 200 and partiti == ["parallelo"] and r["selftest"]["on"] and r["selftest"]["lines"] == [f"riga {i}" for i in range(8, 20)], r
                s, r = await T(act="selftest", level="completo"); assert s == 400 and "già in corso" in r["error"] and len(partiti) == 1   # un giro alla volta, anche dal comando scritto
                assert "già in corso" in (await w.cmds._c_autocollaudo("rapido")).text and len(partiti) == 1
                lock.unlink(); assert (await w.req("GET", "/api/tools"))[1]["selftest"]["on"] is False
            with mock.patch.object(autotest, "launch_background", lambda h, m="": partiti.append("muto") or "log"), mock.patch.object(web_tools, "START_WAIT", 1):
                (s, r), (s2, r2) = await asyncio.gather(T(act="selftest", level="completo"), T(act="selftest", level="completo"))   # due tocchi; e non dice «partite» se non lo sono
                assert (s, s2) == (400, 400) and {"non sono ancora partite" in r["error"], "non sono ancora partite" in r2["error"]} == {True, False} and partiti.count("muto") == 1, (r, r2)
    run(go())


def test_si_puo_di_nuovo_avviare():
    """CLAUDE.md dice «tutti i file di tests/» e non più i nomi uno per uno: da allora il comando rispondeva «non disponibile» anche nella copia privata."""
    with env() as e:
        h = e.root / "copia"; (h / "tests").mkdir(parents=True); _prove(h)
        for n in ("test_b", "test_a", "aiuto"): (h / "tests" / f"{n}.py").write_text("")
        assert autotest.missing_private(h) == [] and autotest.suite_names(h) == ["test_a", "test_b"]
        (h / "CLAUDE.md").write_text("for t in test_x test_y; do\n"); assert autotest.suite_names(h) == ["test_x", "test_y"]
        (h / "CLAUDE.md").write_text("niente\n"); assert autotest.missing_private(h)
        if (ROOT / "CLAUDE.md").is_file(): assert autotest.missing_private(ROOT) == [] and "test_fix292" in autotest.suite_names(ROOT)
        # partito dall'app sta fuori dal servizio, che si spegne e si riavvia da solo: prima moriva con lui
        for amb, scope, atteso in (("x", True, True), ("x", False, False), ("", True, False)):
            with mock.patch.dict(os.environ, {"INVOCATION_ID": amb}), mock.patch.object(sandbox, "limits_available", lambda: scope), mock.patch.object(subprocess, "Popen") as P:
                autotest.launch_background(h, "parallelo"); cmd = P.call_args[0][0]
            assert ("--scope" in cmd) is atteso and cmd[-5:] == [str(h / "vabs.sh"), "--dir", str(h), "--autocollaudo", "parallelo"], cmd


# ------------------------------------------------------------------ pagina
def test_pagina():
    assert '<span>Lavori</span>' in HTML and '<h2 class="oh">Lavori</h2>' in HTML and re.search(r'<p class="sys aa"[^>]*>Ne vuoi un\'altra\?', HTML)
    node = shutil.which("node")
    if not node: return
    bg = lambda i, st, **k: {"id": i, "name": f"<i>n{i}", "what": f"<i>n{i}", "state": st, "at": 1766900000 + i, "text": "", "cut": False, **k}   # noqa: E731
    base = {"done": {}, "team": [], "waiting": 0, "claude": None, "bg": [], "watch": {"dirs": [], "here": "~/progetti/sito"}, "selftest": {"on": False, "lines": []},
            "jobs": [{"name": n, "when": "daily 09:00", "what": "leggi" if a == "agent" else "", "action": a, "write": wr, "on": True, "next": ""} for n, a, wr in (("uno", "agent", True), ("due", "agent", False), *((x, x, False) for x in scheduler.ACTIONS[1:]))]}
    pieno = {**base, "bg": [bg(4, "run", what="tutto <i>il testo"), bg(3, "ok", text="**a** <img src=x>", cut=True), bg(2, "err", text="E: x"), bg(1, "stop")], "watch": {"dirs": [{"id": "abc", "path": "~/progetti/<b>x"}], "here": ""}, "selftest": {"on": True, "lines": ["<b>riga"]}}
    stati = [base, pieno, {**base, "jobs": []}, {**pieno, "bg": [bg(3, "ok", text="t")], "selftest": {"on": False, "lines": ["x"]}},
             *({**pieno, "done": {"act": "watch", **d}} for d in ({"state": "attesa"}, {"state": "ok", "dirs": [], "bad": [], "lines": []}, {"state": "ok", "dirs": [{"path": "~/<u>", "added": 2, "modified": 0, "removed": 1}], "bad": ["disco"], "lines": ["l"]}))]
    a, b = JS.index("const more = {};"), JS.index("// FINE STRUMENTI")
    prova = """const el = {}, $ = q => el[q] ||= {html: "", n: 0, set innerHTML(v) { this.html = v; this.n++; }, get innerHTML() { return this.html; }, style: {display: "flex"}, setAttribute() {}, classList: {contains: () => false}, addEventListener(t, f) { (this.ear ||= {})[t] = f; }},
      visti = new Set(), T = s => (visti.add(s), s), out = {}, oMsg = t => visti.add(t), oJump = () => {}, oFull = () => true, LANG = "it", PAGE = "it", linksLoad = () => {}, sideLoad = () => {}, openNotes = () => {}, mandati = [], plain = t => t.replace(/[*`#]/g, "");
      let timer = [], stato; const setTimeout = (f, ms) => { timer.push([f, ms]); return timer.length; }, clearTimeout = () => {}, api = async (p, x) => { if (x) mandati.push(x); return stato; };
      const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;"), sw = () => "", send = () => {}, toChat = () => {}, document = {}, boxErr = () => {}, OLD_SRV = "";
      """ + JS[a:b] + "const S = " + json.dumps(stati) + """, html = [], due = () => $("#jbBox").innerHTML + $("#cuBox").innerHTML;
      const tocca = (q, a, n) => $(q).ear.click({target: {closest: s => s === "[data-a]" ? {isConnected: true, dataset: {a}, getAttribute: () => "", classList: {contains: () => false}} : n ? {dataset: {n}} : null}}), pausa = () => new Promise(r => setImmediate(r));
      (async () => { for (const s of S) for (const n of ["", "selftest", "bg:1", "bg:2", "bg:3", "bg:4", ...s.jobs.map(j => j.name)]) { tl = s; tlOpen = tlArm = n; toolsPaint(); html.push(due()); }
        out.html = html.join("\\n"); tlOpen = tlArm = ""; tl = null; timer = [];
        toolsTake(S[0]); out.fermo = timer.length; out.vuoto = due(); toolsTake(S[1]); out.chiede = timer.map(x => x[1]); const n = $("#jbBox").n;
        stato = JSON.parse(JSON.stringify(S[1])); await timer[0][0](); out.uguale = [$("#jbBox").n - n, timer.length]; stato = S[3]; await timer[1][0](); out.cambiato = [$("#jbBox").n - n, timer.length];   // si ridisegna solo se è cambiato qualcosa, e finito il lavoro non chiede più
        tl = S[0]; tocca("#cuBox", "selftest"); out.prima = [mandati.length, $("#cuBox").innerHTML]; tocca("#cuBox", "selftest"); out.richiude = $("#cuBox").innerHTML.includes("st_"); tocca("#cuBox", "selftest"); tocca("#cuBox", "no"); out.annulla = mandati.length + $("#cuBox").innerHTML.includes("st_");
        tocca("#cuBox", "selftest"); tocca("#cuBox", "st_parallelo"); await pausa(); tocca("#cuBox", "st_completo"); tocca("#jbBox", "bg_stop", "bg:4"); tocca("#jbBox", "watch_add"); tocca("#jbBox", "watch_remove", "abc"); tocca("#jbBox", "watch"); await pausa();
        console.log(JSON.stringify({...out, mandati, visti: [...visti]})); })();"""
    r = subprocess.run([node, "-"], input=prova, capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-900:]
    o = json.loads(r.stdout); h = o["html"]
    assert not re.search(r"<(i>n|i>il|img|b>x|b>riga|u>)", h) and "&lt;img" in h and "&lt;b>x" in h, re.findall(r"<(?:i>n|i>il|img|b>x|b>riga|u>).{30}", h)[:3]   # ciò che scrivono l'utente e i modelli non è mai codice della pagina
    assert o["fermo"] == 0 and o["chiede"] == [5000] and o["uguale"] == [0, 2] and o["cambiato"] == [1, 2], [o[k] for k in ("fermo", "chiede", "uguale", "cambiato")]
    n, scheda = o["prima"]; assert n == 0 and all(x in scheda for x in ("piano Claude", "chiavi a pagamento", "senza chiederti Sì/No", "qualche ora")) and not o["richiude"] and o["annulla"] == 0, o   # prima dice quanto costa, poi parte
    assert "bg_stop" not in o["vuoto"] and 'data-a="watch"' not in o["vuoto"] and 'data-a="watch_add"' in o["vuoto"]
    assert o["mandati"] == [{"act": "selftest", "level": "parallelo"}, {"act": "selftest", "level": "completo"}, {"act": "bg_stop", "name": "4"}, {"act": "watch_add", "name": ""}, {"act": "watch_remove", "name": "abc"}, {"act": "watch", "name": ""}], o["mandati"]
    # ogni testo, in tutte le lingue
    h = re.sub(r'<(\w+)[^>]*class="ct"[^>]*>.*?</\1>', "", h, flags=re.S)
    testi = {t.strip() for t in re.findall(r">([^<>]+)<", h)} | set(re.findall(r'(?:title|aria-label)="([^"]+)"', h)) | set(o["visti"])
    testi = {t for t in testi if re.search(r"[A-Za-zÈè]{3}", t) and not re.match(r"iniziato: \d", t)}
    detti = set(re.findall(r'(?:ValueError\(|return )"([^"{]{12,})"', (ROOT / "vabs/web_tools.py").read_text(encoding="utf-8"))) - {"richiesta sconosciuta"} | {"lo sto fermando", "lavoro fermato", "✗ un autocollaudo è già in corso"}
    assert len(testi) > 40 and {"Avviati dalla chat", "Prova tutto", "Guarda che cosa è cambiato"} <= testi, sorted(testi)
    for lang, cat in CAT.items():
        assert not (miss := [t for t in testi | detti if t not in cat]), (lang, miss)


def test_elenco_dei_comandi():
    scritti = [c.split()[0] for c, _ in webui.web_typed()]
    assert "/bg" in scritti and not {"/watch", "/autocollaudo", "/jobs"} & set(scritti)   # /bg resta fra quelli da scrivere: un lavoro si avvia da lì
    assert "Impostazioni → Lavori: `/jobs`" in webui.help_text().replace(" [on|off|remove|run NOME]", "") and "/watch" in webui.WEB_BUTTONS["Impostazioni → Lavori"]


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]


def main() -> int:
    ok = 0
    for t in TESTS:
        try:
            t(); ok += 1; print("PASS", t.__name__)
        except Exception:  # noqa: BLE001
            print("FAIL", t.__name__); traceback.print_exc()
    print(f"test_fix292: {ok}/{len(TESTS)} OK")
    return 0 if ok == len(TESTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
