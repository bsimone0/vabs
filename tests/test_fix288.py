"""fix288 — «Sì, e non chiedermelo più» (in questa chat o sempre), sezione Permessi, pollice giù e bandierina, «Ascolta» che si ferma a schermo
spento. I permessi li prova chi cerca di aggirarli: voce, ospiti, rete, gabbia, file cambiati, contenuti esterni. Niente rete, nessun modello vero."""
from __future__ import annotations

import asyncio
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

from tests.test_step11 import env, run
from tests.test_fix264 import Web

from vabs import agent, attachments, core, i18n_en, i18n_web, kinds, oscompat, permits, safety, sandbox
from vabs.agentignore import AgentIgnore

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
JAVA = (ROOT / "android/src/it/vabs/app/MainActivity.java").read_text(encoding="utf-8")


def _web(e):
    """Come nel servizio vero (webui.build): la chat dell'admin sa ricordare."""
    w = Web(e); w.srv.router = w.cmds.router = e.router
    w.ui.permits = permits.Permits(e.data, lambda: (w.ag.session.id, str(w.tb.root), w.tb.mode), relax=lambda: setattr(w.tb, "mode", "normal"))
    w.tb.scoped, w.tb.asks = w.ui.confirm_scoped, w.ui.permits.wants
    return w


async def _ask(w, coro, ok=True, scope="", voice=False):
    """Lancia qualcosa che chiede e risponde come farebbe la pagina: (esito, evento della domanda o None, codice della risposta)."""
    t, ev, code = asyncio.ensure_future(coro), None, 0
    seen = len(w.hub.events) if hasattr(w.hub, "events") else 0
    for _ in range(400):
        await asyncio.sleep(0.01)
        if t.done():
            break
        if w.ui.pending and ev is None:
            cid = next(iter(w.ui.pending)); ev = _event(w, cid)
            code, _r = await w.req("POST", "/api/confirm", {"id": cid, "ok": ok, "scope": scope, **({"via": "voice"} if voice else {})})
            if code != 200:
                w.ui.answer(cid, False)
    return await t, ev, code


def _event(w, cid):
    return w.sent[cid]


def _spy(w):
    w.sent, w.notes, push = {}, [], w.hub.push
    def f(kind, *a, **k):
        if kind == "confirm": w.sent[k["id"]] = k
        if kind == "notice": w.notes.append(k.get("text", ""))
        return push(kind, *a, **k)
    w.hub.push = f
    return w


def _offer(cmd, box, mode="normal", lost=None):
    return permits.for_command(cmd, safety.classify_command(cmd, mode, box.root, box.guard), mode, box, lost)


def test_che_cosa_si_puo_ricordare():
    with env() as e:
        tb = _web(e).tb
        if oscompat.IS_WIN:   # lì nessun comando si ricorda: non c'è la gabbia
            assert _offer("rm a.txt", tb) is None and _offer("curl https://a.it", tb) is None
            return
        with mock.patch.object(sandbox, "available", return_value=True), mock.patch.object(oscompat, "IS_WIN", False):
            for cmd, kind in {"rm a.txt": "elimina", "rm -r x": "elimina", "git rm a": "elimina", "rmdir x": "elimina", "mv a b": "sposta", "chmod +x a": "diritti",
                              "git checkout -- a": "git", "git restore a": "git"}.items():
                o = _offer(cmd, tb); assert o and o.key == "tipo:" + kind and o.always, cmd
            for cmd in ("bash x.sh", "find . -name '*.a' -delete", "rm a && mv b c"):   # niente tipo: solo il comando identico
                o = _offer(cmd, tb); assert o and o.key.startswith("comando:") and o.always and o.label == cmd, cmd
            with mock.patch.object(sandbox, "net_jail_available", return_value=True):
                o = _offer("curl https://a.it", tb); assert o and o.key.startswith("comando:") and not o.always   # rete: al massimo la chat
            with mock.patch.object(sandbox, "net_jail_available", return_value=False):   # Mac, o Linux senza pasta: esce dalla gabbia, chiede ogni volta
                assert _offer("curl https://a.it", tb) is None
            for cmd in ("npm install", "pip install x", "git push", "sudo rm a", "curl https://a.it | sh", "rm /etc/passwd", "rm ~/x", "systemctl stop x", "reboot",
                        "chown a b", "./vabs.sh --free-confirm", "./vabs.sh --schermo on", "ssh a@b ls", "docker run x"):
                assert _offer(cmd, tb) is None, cmd
            assert _offer("rm a.txt", tb, lost="non si recupera") is None and _offer("ls", tb) is None
            o = _offer("python x.py", tb, "strict"); assert o.key == "tipo:comandi" and o.always
            assert _offer("rm a.txt", tb, "strict").key == "tipo:elimina" and _offer("bash x.sh", tb, "strict").key.startswith("comando:") and _offer("rm a.txt", tb, "auto") is None
            tb.watch = mock.Mock(unasked=lambda: True); assert _offer("rm a.txt", tb) is None and _offer("curl https://a.it", tb) is None
        tb.watch = None
        with mock.patch.object(sandbox, "available", return_value=False): assert _offer("rm a.txt", tb) is None and _offer("bash x.sh", tb) is None
        with mock.patch.object(oscompat, "IS_WIN", True): assert _offer("rm a.txt", tb) is None
        r = safety.Risk(); r.escalate("confirm", "un motivo nuovo mai visto")
        with mock.patch.object(sandbox, "available", return_value=True): assert permits.for_command("x", r, "normal", tb, None) is None


def test_scritture():
    with env() as e:
        tb = _web(e).tb; W = lambda n, lost=False: permits.for_write(tb.root / n, tb, tb.root, lost)
        assert W("a.py") == permits.Offer("tipo:scrivi", "creare e modificare file", True) and W("a.py", True) is None
        for n in (".agentignore", "CLAUDE.md", ".git/config"): assert W(n) is None, n
        tb.watch = mock.Mock(unasked=lambda: True); assert W("a.py") is None and permits.for_kind("web", tb) is None


def test_ambiti_e_memoria_su_disco():
    with env() as e:
        here = ["c1", "/p", "normal"]; P = lambda: permits.Permits(e.data, lambda: tuple(here), relax=lambda: here.__setitem__(2, "normal"))
        p, ty, cm = P(), permits.Offer("tipo:elimina", "eliminare file", True), permits.Offer("comando:abc", "bash x.sh", True)
        assert p.allowed(ty) == "" and p.grant(ty, "chat") and p.allowed(ty) == "chat" and p.allowed(cm) == ""
        here[0] = "c2"; assert p.allowed(ty) == ""             # altra chat
        here[:2] = ["c1", "/q"]; assert p.allowed(ty) == ""    # altra cartella
        here[1] = "/p"; assert p.allowed(ty) == "chat" and P().allowed(ty) == "chat"   # il servizio riparte: resta
        here[0] = "c9"
        assert p.grant(cm, "always") and p.grant(cm, "always") and p.custom and len(p.rules) == 1 and p.allowed(cm) == "always"
        assert (os.stat(e.data / permits.FILE).st_mode & 0o777) == 0o600 or oscompat.IS_WIN
        q = P(); assert q.custom and q.allowed(cm) == "always" and q.allowed(ty) == ""
        here[1] = "/q"; assert q.allowed(cm) == ""             # il comando vale solo nella sua cartella…
        q.grant(ty, "always"); here[1] = "/z"; assert q.allowed(ty) == "always"   # …la voce in tutte
        here[2] = "strict"; assert q.allowed(ty) == ""
        here[2] = "normal"; q.setup("normal"); assert q.allowed(ty) == "" and q.state()["rules"] and not P().custom   # salvati, ma fermi
        q.setup("custom"); assert q.allowed(ty) == "always"
        net = permits.Offer("comando:net", "curl https://a.it"); assert not q.grant(net, "always") and not q.grant(net, "boh") and q.allowed(net) == ""
        q.grant(ty, "chat"); q.set_kind("elimina", True); assert q.allowed(ty) == ""   # rimesso a «chiede» = si chiede di nuovo anche qui
        here[1] = "/p"; q.grant(cm, "chat"); q.remove(q.rules[0]["id"]); assert q.allowed(cm) == "" and q.rules == []
        for bad in (lambda: q.set_kind("sudo", False), lambda: q.remove("x")):
            try: bad()
            except ValueError: pass
            else: raise AssertionError("accettato")
        for junk in ("{", "[]", '{"custom":1,"ask":{"sudo":false,"elimina":"no"},"rules":[{"key":"x"}]}', '{"custom":"si"}', '{"custom":true,"ask":[1]}'):
            (e.data / permits.FILE).write_text(junk); z = P(); assert not z.custom and z.rules == [] and z.allowed(ty) == "", junk
        (e.data / permits.FILE).write_text('{"custom":true,"ask":{"sudo":false,"elimina":false,"git":"no"},"rules":[]}'); z = P(); assert z.ask == {"elimina": False} and z.asks("git")


def test_sempre_parte_da_com_era():
    """«Sempre» allarga solo la voce premuta: le altre restano come in quel momento."""
    with env() as e:
        here = ["c", "/p", "strict"]; mk = lambda: permits.Permits(e.data, lambda: tuple(here), relax=lambda: here.__setitem__(2, "normal"))
        p = mk(); assert p.grant(permits.Offer("tipo:scrivi", "x", True), "always") and here[2] == "normal" and p.active
        assert [k for k in permits.KINDS if not p.asks(k)] == ["scrivi"]                       # da «sola lettura»: tutto il resto chiede ancora
        p.setup("normal"); p.set_kind("comandi", True); p.set_kind("elimina", False)
        assert p.grant(permits.Offer("tipo:git", "x", True), "always") and p.asks("elimina") and p.asks("comandi") and not p.asks("git")   # da «normale»: eliminare lì chiedeva
        assert p.grant(permits.Offer("tipo:elimina", "x", True), "always") and not p.asks("elimina") and not p.asks("git")                 # già su «personalizzato»: si aggiunge
        here[2] = "auto"; assert not p.grant(permits.Offer("tipo:sposta", "x", True), "always")
        here[2] = "strict"; assert not permits.Permits(None, lambda: tuple(here)).grant(permits.Offer("tipo:scrivi", "x", True), "always")


def test_personalizzato_fa_chiedere_cio_che_di_norma_no():
    async def go():
        with env() as e:
            w = _spy(_web(e)); tb, d, P, S = w.tb, w.tb.root, core.Perms.of(w.tb), w.ui.permits
            ex = lambda n, **a: tb.execute(n, a)
            _, ev, _ = await _ask(w, ex("write_file", path="a.txt", content="1")); assert ev is None      # normale: come sempre
            for k in ("scrivi", "comandi", "web", "note"): S.set_kind(k, True)
            _, ev, _ = await _ask(w, ex("write_file", path="b.txt", content="1")); assert ev is None and not permits.tight(tb)   # non ancora scelto
            w.srv.set_setup("custom"); assert permits.tight(tb)
            for call in (ex("write_file", path="c.txt", content="1"), ex("run_bash", command="python3 -c 'print(1)'"), ex("web_search", query="ciao"), ex("remember", note="ciao")):
                r, ev, _ = await _ask(w, call, ok=False); assert ev and r.refused, r
            assert not (d / "c.txt").exists()
            if not oscompat.IS_WIN: r, ev, _ = await _ask(w, ex("run_bash", command="ls")); assert ev is None   # leggere no (su Windows ogni comando chiede)
            for tool, inp in (("Write", {"file_path": str(d / "z"), "content": "x"}), ("Bash", {"command": "python3 -c 'print(1)'"}), ("mcp__vabs__cerca_web", {"q": "x"}), ("mcp__vabs__leggi_pagina", {"url": "https://a.it"}),
                              ("mcp__vabs__ricorda", {"nota": "x"}), ("mcp__vabs__delega", {"permessi": "modifica", "compito": "x"})):
                r, ev, _ = await _ask(w, core.decide(P, tool, inp), ok=False); assert ev and not r[0], tool
                assert ("more" in ev) == (tool != "mcp__vabs__delega" and not (tool == "Bash" and oscompat.IS_WIN)), tool
            r, ev, _ = await _ask(w, ex("write_file", path="c.txt", content="1"), scope="always"); assert ev["more"]["scopes"] == ["chat", "always"] and (d / "c.txt").exists()
            _, ev, _ = await _ask(w, ex("write_file", path="d.txt", content="1")); assert ev is None and S.asks("comandi")
            # dal web è entrato qualcosa: il segno resta anche passando dal Sì
            tb.watch.begin("cerca le notizie", []); r, ev, _ = await _ask(w, core.decide(P, "mcp__vabs__cerca_web", {"q": "x"})); assert r[0] and ev and tb.watch.source
    run(go())


async def _turn(w, **body):
    s, r = await w.req("POST", "/api/send", {**body, **({} if "kind" in body else {"kind": w.srv._kind(), "cwd": str(w.ag.cwd)})})
    if s == 202: await w.srv.task
    return s, r


def _log(w):
    return [(x["type"], x.get("text") or x.get("delta") or "") for x in w.hub.events if x["type"] in ("user", "text", "old_reply", "redo", "can_redo")]


def test_nell_app_con_strumenti_veri():
    """Il giro intero: domanda, risposta della pagina, comando vero nella gabbia, seconda volta senza domanda."""
    async def go():
        with env() as e:
            w = _spy(_web(e)); tb, d = w.tb, w.tb.root
            for n in "abcdef": (d / n).write_text(n)
            sh = lambda c: tb.execute("run_bash", {"command": c})
            if not sandbox.available() or oscompat.IS_WIN:
                _, ev, _ = await _ask(w, sh("rm a")); assert ev and "more" not in ev; return
            _, ev, c = await _ask(w, sh("rm a"), scope="chat")
            assert c == 200 and ev["more"] == {"what": "eliminare file", "scopes": ["chat", "always"]} and not (d / "a").exists()
            _, ev, _ = await _ask(w, sh("rm b")); assert ev is None and not (d / "b").exists() and any("in questa chat" in x for x in w.notes)
            w.ag.session = w.st.new(d)
            _, ev, _ = await _ask(w, sh("rm c"), ok=False); assert ev and (d / "c").exists()
            # a voce: mai ricordare, e senza password si rifiuta anche ciò che è permesso
            _, ev, c = await _ask(w, sh("rm c"), scope="always", voice=True); assert c != 200 and (d / "c").exists() and w.ui.permits.asks("elimina")
            _, ev, c = await _ask(w, sh("rm c"), scope="tutto"); assert c == 400 and (d / "c").exists()
            _, ev, c = await _ask(w, sh("rm c"), scope="always"); assert c == 200 and w.srv._set_now()["mode"] == "custom" and not (d / "c").exists()
            _, ev, _ = await _ask(w, sh("rm d")); assert ev is None and not (d / "d").exists()
            w.ui.deny_confirms = True; _, ev, _ = await _ask(w, sh("rm e")); assert ev is None and (d / "e").exists(); w.ui.deny_confirms = False
            # il permesso non apre la gabbia: fuori dalla cartella non cancella
            out = d.parent / "fuori"; out.write_text("x"); await _ask(w, sh("rm ../fuori"), ok=True)
            assert out.exists() or sys.platform == "darwin"   # la gabbia del Mac lascia scrivere nella cartella temporanea, e questa prova sta lì: fuori da lì lo controlla sandbox_os._probe a ogni avvio
            # un lavoro in background non eredita niente
            conf, tb.confirm = tb.confirm, functools.partial(w.ui.confirm, job=True)
            _, ev, _ = await _ask(w, sh("rm e"), ok=False); assert ev and "more" not in ev and (d / "e").exists(); tb.confirm = conf
            # la rete non si offre per sempre, nemmeno se la pagina lo chiede
            _, ev, c = await _ask(w, tb.confirm("x", "y"), scope="always"); assert "more" not in ev and c != 200
            o = permits.Offer("comando:n", "curl x"); _, ev, c = await _ask(w, w.ui.confirm_scoped("t", "d", o), scope="always")
            assert ev["more"] == {"what": "", "scopes": ["chat"]} and c != 200
            # un «sì» a voce, anche idoneo e acceso, vale una volta sola
            t = asyncio.ensure_future(w.ui.confirm_scoped("t", "d", permits.Offer("tipo:elimina", "eliminare file", True))); w.ui.permits.set_kind("elimina", True); await asyncio.sleep(0.02)
            cid = next(iter(w.ui.pending)); w.ui.voice_confirm, _ = True, w.ui.voice_cids.add(cid)
            assert w.ui.answer(cid, True, voice=True, scope="always") is False and w.ui.permits.asks("elimina") and w.ui.answer(cid, False); await t
            assert w.ui.offers == {} and w.ui.pending == {}
    run(go())


def test_claude():
    if oscompat.IS_WIN: return   # comandi mai ricordati e Bash di Claude spento: vedi test_piano_non_cambia_niente
    async def go():
        with env() as e:
            w = _spy(_web(e)); P = core.Perms.of(w.tb); d = w.tb.root
            with mock.patch.object(sandbox, "available", return_value=True), mock.patch.object(oscompat, "IS_WIN", False):
                B = lambda c: core.decide(P, "Bash", {"command": c})
                for n in "ab": (d / n).write_text(n)
                r, ev, _ = await _ask(w, B("rm a"), scope="always"); assert r[0] and ev["more"]["scopes"] == ["chat", "always"]
                r, ev, _ = await _ask(w, B("rm b")); assert r[0] and ev is None
                r, ev, _ = await _ask(w, B("sudo rm b"), ok=False); assert not r[0] and ev and "more" not in ev
                r, ev, _ = await _ask(w, B("npm install"), ok=False); assert not r[0] and "more" not in ev
                w.srv.set_setup("strict"); wr = lambda n: core.decide(P, "Write", {"file_path": str(d / n), "content": "x"})
                r, ev, _ = await _ask(w, B("rm b"), ok=False); assert ev and not r[0]                                  # sola lettura: si chiede di nuovo
                r, ev, _ = await _ask(w, wr("n1"), scope="chat"); assert r[0] and ev["more"] == {"what": "creare e modificare file", "scopes": ["chat", "always"]}
                r, ev, _ = await _ask(w, wr("n2")); assert r[0] and ev is None
                r, ev, _ = await _ask(w, wr("CLAUDE.md"), ok=False); assert ev and not r[0]
                w.srv.set_setup("normal"); w.srv.set_setup("strict"); r, ev, _ = await _ask(w, wr("n3"), ok=False); assert ev and not r[0]
    run(go())


def test_impostazioni():
    async def go():
        with env() as e:
            w = _web(e); T = lambda **b: w.req("POST", "/api/tools", b)
            async def st(): return (await w.req("GET", "/api/tools"))[1]["perm"]
            s = await st(); assert s["setup"] == "normal" and [k["id"] for k in s["kinds"]] == list(permits.KINDS) and s["rules"] == []
            for name, mode in (("strict", "strict"), ("custom", "normal"), ("auto", "auto"), ("normal", "normal")):
                assert (await T(act="perm_setup", level=name))[0] == 200 and (await st())["setup"] == name and w.tb.mode == mode, name
            assert (await T(act="perm_setup", level="boh"))[0] == 400 and (await T(act="perm_kind", name="sudo", ask=False))[0] == 400 and (await T(act="perm_remove", name="x"))[0] == 400
            await T(act="perm_setup", level="custom"); await T(act="perm_kind", name="elimina", ask=False); await T(act="perm_kind", name="web", ask=True)
            assert {k["id"]: k["ask"] for k in (await st())["kinds"]} == {"scrivi": False, "comandi": False, "elimina": False, "sposta": True, "diritti": True, "git": True, "web": True, "note": False}
            w.ui.permits.grant(permits.Offer("comando:z", "bash x.sh", True), "always"); r = (await st())["rules"][0]
            assert r["label"] == "bash x.sh" and (await T(act="perm_remove", name=r["id"]))[0] == 200 and (await st())["rules"] == []
            for ck in (w.ck, ""): assert (await w.req("POST", "/api/tools", {"act": "perm_setup", "level": "auto"}, cookie=ck))[0] in (401, 403)
            assert w.tb.mode == "normal"
            # dopo un riavvio: «personalizzato» resta, «automatico» no
            await T(act="perm_setup", level="auto"); assert not permits.Permits(e.data, lambda: ("", "", "normal")).custom
    run(go())


def test_rigenera():
    async def go():
        with env() as e:
            w = _spy(_web(e)); await w.kind("chat"); w.ag.core = None
            R = w.ag.router; R.scripts = [{"text": "prima"}, {"text": "seconda"}, {"text": "terza"}]
            heat, real = [], R.stream
            def stream(*a, temperature=None, **k): heat.append(temperature); return real(*a, **k)
            R.stream = stream
            assert (await _turn(w, redo=True))[0] == 409                                       # niente da rifare
            await _turn(w, text="ciao, parlami dei gatti neri"); await _turn(w, text="e dei cani bianchi?")
            sid, n = w.ag.session.id, w.ag.replies; assert _log(w)[-1][0] == "can_redo" and w.ag.redo_ok
            assert w.st.load(sid)[0].extra["redo"] is True
            assert (await _turn(w, redo=True))[0] == 202
            rows = [("user", "ciao, parlami dei gatti neri"), ("assistant", "prima"), ("user", "e dei cani bianchi?"), ("assistant", "terza")]
            assert w.ag.transcript == rows == w.st.transcript(sid) and w.ag.session.id == sid and w.ag.replies == n
            asked = json.dumps(R.last_messages, ensure_ascii=False); assert "seconda" in asked and "Rigenera" in asked   # il modello sa che cosa non andava…
            assert [m["content"] for m in w.ag.ctx.messages if m["role"] == "user"] == [rows[0][1], rows[2][1]] and "seconda" not in json.dumps(w.ag.ctx.messages)   # …ma non resta nella chat
            assert _log(w)[-4:] == [("user", rows[2][1]), ("redo", ""), ("text", "terza"), ("can_redo", "")]
            assert heat == [None, None, agent.REDO_HEAT]
            assert "seconda" not in json.dumps(w.st.load(sid)[1]) and w.ag._redo == ""
            # la nuova non arriva: torna quella di prima
            R.scripts = []; s, _ = await _turn(w, redo=True); assert s == 202 and w.ag.transcript == rows == w.st.transcript(sid) and w.ag.redo_ok
            assert w.ag.last_reply == "terza" and any("ho rimesso" in x for x in w.notes) and [m["content"] for m in w.ag.ctx.messages if m["role"] == "assistant"][-1] == "terza"
            # anche una Chat scrive nella sua cartella: prima di rifare lo chiede; ciò che non si può disfare (una nota) non si rifà
            R.scripts = [{"calls": [{"id": "1", "name": "write_file", "arguments": {"path": "x.txt", "content": "x"}}]}, {"text": "fatto"}, {"text": "rifatto"}]
            await _turn(w, text="scrivimi un file x.txt con dentro x"); assert w.ag.redo_ok and (Path(w.ag.cwd) / "x.txt").exists() and (await _turn(w, redo=True))[1]["ask"] == ["x.txt"]
            assert (await _turn(w, redo=True, files=True))[0] == 202 and w.ag.last_reply == "rifatto" and not (Path(w.ag.cwd) / "x.txt").exists()
            R.scripts = [{"calls": [{"id": "1", "name": "remember", "arguments": {"text": "x"}}]}, {"text": "fatto"}]
            await _turn(w, text="ricordati che mi piace il blu"); assert not w.ag.redo_ok and _log(w)[-1][0] == "text" and (await _turn(w, redo=True))[0] == 409
            (Path(w.ag.cwd) / "leggi.txt").write_text("dentro"); R.scripts = [{"calls": [{"id": "2", "name": "read_file", "arguments": {"path": "leggi.txt"}}]}, {"text": "letto"}, {"text": "riletto"}]
            await _turn(w, text="che cosa c'è scritto in leggi.txt?"); assert w.ag.redo_ok
            await _turn(w, redo=True); assert w.ag.transcript[-1] == ("assistant", "riletto") and not any(m["role"] == "tool" and "dentro" in str(m) for m in w.ag.ctx.messages)
            await _turn(w, text="quanto fa 17 per 23?"); assert not w.ag.redo_ok                 # conto di V.A.B.S: verrebbe uguale
            # ripresa la chat il pulsante c'è; chi non è admin non può
            R.scripts = [{"text": "ultima"}]; await _turn(w, text="dimmi una curiosità sui delfini"); await w.kind("chat", new=True); assert not w.ag.redo_ok
            await w.srv._command("/resume " + sid); assert w.ag.redo_ok and any(t == "can_redo" for t, _ in _log(w))
            assert (await w.req("POST", "/api/send", {"redo": True}, cookie=w.ck))[0] == 403 and w.ag.transcript[-1][1] == "ultima"
    run(go())


def test_rigenera_dopo_aver_cambiato_dei_file():
    """La risposta ha scritto dei file: Rigenera lo chiede, li rimette com'erano e rifà; se la nuova non arriva tornano anche loro."""
    from vabs import undo

    def scrive(testo, nome="a.txt"): return {"calls": [{"id": "1", "name": "write_file", "arguments": {"path": nome, "content": testo}}]}
    async def go():
        with env() as e:
            w = _spy(_web(e)); await w.kind("code"); w.ag.core = None; d = Path(w.ag.cwd); R = w.ag.router; f = d / "a.txt"; f.write_text("zero")
            w.ui.harmless = lambda cmd: w.tb._planned("run_bash", {"command": cmd})
            real_stream = R.stream; R.stream = lambda *a, temperature=None, **k: real_stream(*a, **k)
            R.scripts = [scrive("uno"), {"text": "scritto uno"}]; await _turn(w, text="metti uno in a.txt per favore")
            assert f.read_text() == "uno" and w.ag.redo_ok and w.ag.redo_turn and _log(w)[-1][0] == "can_redo"
            s, r = await _turn(w, redo=True); assert s == 200 and r["ask"] == ["a.txt"] and f.read_text() == "uno"      # prima lo chiede, e non tocca niente
            visto = []; real = w.tb.execute
            async def execute(name, args, *a, **k): visto.append(f.read_text()); return await real(name, args, *a, **k)
            with mock.patch.object(w.tb, "execute", execute):
                R.scripts = [scrive("due"), {"text": "scritto due"}]; assert (await _turn(w, redo=True, files=True))[0] == 202
            assert visto == ["zero"] and f.read_text() == "due" and [x for r, x in w.ag.transcript] == ["metti uno in a.txt per favore", "scritto due"]
            R.scripts = []; assert (await _turn(w, redo=True, files=True))[0] == 202                                    # la nuova non arriva
            assert f.read_text() == "due" and w.ag.last_reply == "scritto due" and w.ag.redo_ok and (await _turn(w, redo=True))[1]["ask"] == ["a.txt"]
            sid = w.ag.session.id; await w.kind("code", new=True); await w.srv._command("/resume " + sid); assert w.ag.redo_turn and (await _turn(w, redo=True))[1].get("ask")
            f.write_text("mio"); s, r = await _turn(w, redo=True, files=True); assert s == 409 and f.read_text() == "mio" and w.ag.last_reply == "scritto due"   # l'ho cambiato io: non si butta
            R.scripts = [scrive("segreto", "node_modules/x.js"), {"text": "fatto"}]; await _turn(w, text="scrivi node_modules/x.js"); assert not w.ag.redo_ok    # fuori dalle istantanee
            if oscompat.IS_WIN: return   # lì ogni comando aspetta un Sì
            R.scripts = [{"calls": [{"id": "1", "name": "run_bash", "arguments": {"command": "ls"}}]}, {"text": "visto"}]; await _turn(w, text="elenca i file della cartella")
            assert w.ag.redo_ok and not w.ag.redo_turn                                              # sola lettura: si rifà e basta
            R.scripts = [{"calls": [{"id": "1", "name": "run_bash", "arguments": {"command": "touch node_modules/z"}}]}, {"text": "fatto"}]; await _turn(w, text="crea z con touch"); assert not w.ag.redo_ok   # quelli che si disfano: test_fix291
    if undo.enabled():
        run(go())


def test_in_questa_chat_resta_dopo_un_riavvio():
    d = Path(tempfile.mkdtemp()); qui = ["20261229-1", "/x", "normal"]; P = lambda: permits.Permits(d, lambda: tuple(qui), str, lambda: None); o = permits.Offer("tipo:elimina", "x", True)
    assert P().grant(o, "chat") and P().allowed(o) == "chat" and (oscompat.IS_WIN or (d / permits.FILE).stat().st_mode & 0o777 == 0o600)
    qui[0] = "20261229-2"; assert P().allowed(o) == ""; qui[:2] = ["20261229-1", "/altra"]; assert P().allowed(o) == ""; qui[1] = "/x"
    p = P(); p.drop({"20261229-2"}); assert P().allowed(o) == "chat"; p.drop({"20261229-1"}); assert P().allowed(o) == ""          # chat eliminata
    P().grant(o, "chat"); P().setup("normal"); assert P().allowed(o) == ""                                                       # cambiare impostazione li azzera
    P().grant(o, "chat"); P().set_kind("elimina", True); assert P().allowed(o) == ""                                              # tolto dalle Impostazioni
    qui[0] = kinds.PRIVATE_ID + "abc"; p = P(); p.grant(o, "chat"); assert p.allowed(o) == "chat" and "abc" not in (d / permits.FILE).read_text()   # incognito: niente su disco
    (d / permits.FILE).write_text('{"chat": [["a"]]}'); assert P()._chat == set(); shutil.rmtree(d)


SEGRETO = "zanzibarella"


def _tracce(root):
    """Ogni file sotto root che contiene la parola segreta, nel nome o dentro (anche compresso da git)."""
    import zlib
    out = []
    for p in Path(root).rglob("*"):
        b = p.read_bytes() if p.is_file() else b""
        try: b += zlib.decompress(b)
        except zlib.error: pass
        if SEGRETO.encode() in b.lower() or SEGRETO in str(p).lower(): out.append(str(p))
    return out


def test_incognito_non_lascia_tracce():
    async def go():
        with env() as e:
            w = _spy(_web(e)); await w.kind("chat"); w.ag.core = None; w.cmds.agent = w.ag; R = w.ag.router
            for bad in ({"kind": "code", "new": True}, {"kind": "chat"}): assert (await w.req("POST", "/api/kind", {**bad, "private": True}))[0] == 400
            s, r = await w.kind("chat", new=True, private=True); assert s == 200 and r["private"] is True and w.srv.state()["private"] and w.ag.session.id.startswith("incognito-")
            here = dict(kind="chat", cwd=str(w.ag.cwd), private=True)
            up = attachments.save(Path(w.ag.cwd), SEGRETO + ".txt", SEGRETO.encode(), w.srv._chat_id()); assert up[0]
            R.scripts = [{"text": "ecco " + SEGRETO}, {"calls": [{"id": "1", "name": "remember", "arguments": {"note": SEGRETO}}, {"id": "2", "name": "schedule_job", "arguments": {"name": SEGRETO, "task": SEGRETO, "when": "daily 09:00"}},
                         {"id": "3", "name": "search_notes", "arguments": {"query": SEGRETO}}]}, {"text": "non posso"}, {"calls": [{"id": "4", "name": "write_file", "arguments": {"path": "chiesto.txt", "content": "ciao"}}]}, {"text": "ok"}]
            await _turn(w, text=f"parlami di {SEGRETO}", **here); assert w.ag.redo_ok
            await _turn(w, text=f"adesso segnati {SEGRETO} e cerca nelle note", **here)
            assert sum("incognito" in str(m.get("content")) for m in w.ag.ctx.messages if m["role"] == "tool") == 3
            await _turn(w, text=f"ricorda che mi piace {SEGRETO}", **here); await _turn(w, text=f"fammi il file chiesto.txt ({SEGRETO})", **here)
            assert (await _turn(w, text=f"fai una ricerca su {SEGRETO} e avvisami quando hai finito", **here))[0] in (202, 409)
            assert w.ag._recalls(f"cosa ci eravamo detti su {SEGRETO}?") is False and w.ag._memory_text(3000) == ""
            assert [t for t in _tracce(e.root) if "allegati" not in Path(t).parts] == [], _tracce(e.root)
            assert w.st._metas() == [] or all(SEGRETO not in json.dumps(m.title) for m in w.st._metas())
            s, r = await w.req("GET", "/api/chats"); assert s == 200 and "incognito-" not in json.dumps(r)
            avvisi = []   # nella notifica della domanda non resta scritto niente; fuori dall'incognito il titolo c'è
            with mock.patch("vabs.push.notify_bg", lambda d, t, b="", **k: avvisi.append(b)):
                _, ev, _ = await _ask(w, w.ui.confirm(f"Scrivo {SEGRETO}?", SEGRETO), ok=False); assert ev and SEGRETO in ev["title"] and avvisi == [""]
            from vabs import renew; w.srv.acted, w.srv.held = -1e9, 0; assert not renew.quiet(w.srv)
            await w.kind("chat", new=True); assert not w.ag.private and not w.tb.private and _tracce(e.root) == []   # chiusa: via anche gli allegati
            with mock.patch("vabs.push.notify_bg", lambda d, t, b="", **k: avvisi.append(b)):
                await _ask(w, w.ui.confirm("Scrivo a.txt?", "x"), ok=False); assert avvisi == ["", "Scrivo a.txt?"]
            assert SEGRETO not in json.dumps(w.hub.events) and (Path(w.ag.cwd) / "chiesto.txt").exists()              # il file chiesto resta
            # la pagina credeva di essere ancora in incognito: niente parte, niente si salva
            s, r = await _turn(w, text=SEGRETO, **here); assert s == 409 and "incognito" in r["error"] and r["private"] is False and _tracce(e.root) == []
            await w.kind("chat", new=True, private=True); assert (await _turn(w, text="x", **{**here, "private": False}))[0] == 409
            await w.kind("code"); assert not w.ag.private and w.srv.state()["private"] is False
            # guasto a metà: gli allegati rimasti si tolgono all'avvio, gli altri no
            chat = Path(w.srv.base) / "Chat" / "allegati"; (chat / "incognito-abc").mkdir(parents=True, exist_ok=True); (chat / "incognito-abc" / "f").write_text("x"); (chat / "20261229-1").mkdir(exist_ok=True)
            w.srv.back_to_kind(); assert not (chat / "incognito-abc").exists() and (chat / "20261229-1").exists()
    run(go())


def test_incognito_e_claude():
    with env() as e:
        c = core.ClaudeCore(e.root, home=e.root); c.session_id = "0" * 8 + "-0000-0000-0000-" + "0" * 12
        assert "--resume" in c.argv() and "--no-session-persistence" not in c.argv()
        c.private = True; assert "--resume" not in c.argv() and "--no-session-persistence" in c.argv() and not c.keeps(None)
        w = _web(e); P = core.Perms.of(w.tb); w.tb.private = True
        for t in ("ricorda", "cerca_note", "programma_lavoro"): assert run(core.decide(P, "mcp__vabs__" + t, {})) == (False, kinds.PRIVATE_NO), t
        w.ag.core = c; w.ag._set_private(False); assert c.private is False


def _js(name):
    i = HTML.index(name); j = HTML.index("{", HTML.index(")", i)); n = 0
    for k in range(j, len(HTML)):
        n += (HTML[k] == "{") - (HTML[k] == "}")
        if n == 0: return HTML[i:k + 1]
    raise AssertionError(name)


def test_pagina():
    node = shutil.which("node"); assert node or not shutil.which("npm")
    if node:
        js = "const T=s=>s, esc=s=>String(s).replace(/</g,'&lt;');" + _js("function againHtml(m)") + (
            "const a=againHtml(undefined), b=againHtml({what:'eliminare file',scopes:['chat','always']}), c=againHtml({what:'',scopes:['chat']});console.log(JSON.stringify([a,b,c]))")
        a, b, c = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=30, check=True).stdout)
        assert a == "" and "per: eliminare file" in b and b.count("<button") == 2 and 'data-s="always"' in b and "stesso comando" in c and c.count("<button") == 1
    assert "window.vabsScreenOff" in HTML and "ACTION_SCREEN_OFF" in JAVA and "vabsScreenOff" in JAVA and "unregisterReceiver(screenOff)" in JAVA
    assert "if (!readBtn) stopTalk(); freshStart();" in HTML
    assert [n for n in ("Risposta buona", "Risposta da migliorare", "Segnala un problema") if HTML.count(f'"{n}"') < 2] == []
    assert "body.side #kPriv{width:36px;margin-inline-start:0;justify-self:end}" in HTML   # col pannello aperto «Nuova chat» sparisce: il fantasmino va al suo posto
    assert "const fix = k.cmd && !p.caged" in HTML and '${fix ? " disabled" : ""}' in HTML     # senza gabbia (Windows) l'interruttore diceva «non chiede» e chiedeva
    with env() as e:
        assert {k["id"] for k in permits.Permits(Path(e.d if hasattr(e, "d") else "."), lambda: Path("."), str, lambda *_: None).state()["kinds"] if k["cmd"]} == {"comandi", "elimina", "sposta", "diritti", "git"}
    lascia = HTML[HTML.index("const leavePriv = "):]; lascia = lascia[:lascia.index("\n};")]
    assert "return false;" in lascia and lascia.index("return false;") < lascia.index('inp.value = ""')   # visto sul telefono: la bozza in incognito passava in Code; chi annulla invece la tiene
    modi = HTML[HTML.index("const MODES = {"):].split("\n")[0]                                # chiesto dall'utente: «personalizzato» sotto «auto», e le sue voci solo se lo si sceglie
    assert [m for m in re.findall(r"(\w+): \[", modi)] == list(permits.SETUPS) == ["plan", "strict", "normal", "auto", "custom"]
    assert HTML.index('(p.setup !== "custom" ? `<p class="sys">') < HTML.index("<h3>Che cosa ti chiede</h3>")
    assert "svg[data-no]{transform:rotate(180deg)}" in HTML and '<svg data-no ' in HTML   # visto in Chrome: due pollici in su
    assert "Dai un parere" not in HTML and 'data-o="permessi"' in HTML and "#mdBox,#peBox" in HTML


def test_traduzioni():
    words = [n for n, _, _ in permits.KINDS.values()] + ["chiede prima", "non chiede", "Rigenera", "Incognito: chat che non si salva", "Chat in incognito", "la chat in incognito è ancora aperta", "In questa chat", "Permessi", "personalizzato", "Togli il permesso", "Apri GitHub",
             "Sì, e non chiederlo più per: {n}", "Sì, e non chiedere più questo stesso comando", "Segnala un problema", "Risposta buona", "Risposta da migliorare"]
    words += [t for t in re.findall(r'<p class="sys">([^<$]+)</p>', HTML[HTML.index("function permPaint"):HTML.index("function savedPaint") if "function savedPaint" in HTML else None][:4000])]
    assert len(words) > 14
    for lang in ("ES", "FR", "DE", "PT"):
        d = getattr(i18n_web, lang); assert [w for w in words if not d.get(w)] == [], lang
    en = (ROOT / "vabs/i18n_en.py").read_text(encoding="utf-8"); assert [w for w in words if json.dumps(w, ensure_ascii=False) + ":" not in en] == [] and i18n_en


def test_comandi_scritti_per_windows():
    """Sulla pagina vista da Windows c'era scritto ./vabs.sh, che lì non esiste."""
    from vabs import webui
    with env() as e:
        w = _web(e)
        for win in (True, False):
            with mock.patch.object(oscompat, "IS_WIN", win):
                body = run(w.srv.handle(webui.Request("GET", "/", {}, b"")))[2].decode()
            assert ("./vabs.sh" in body) is not win and (r'sul PC  .\\vabs.cmd --admin-password";' in body) is win
            for m in re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', body, re.S):
                json.loads(m)


def test_piano_non_cambia_niente():
    """Modalità «piano»: si legge e basta, per ogni strada, senza nemmeno chiedere."""
    async def go():
        with env() as e:
            tb0 = _web(e).tb; tb = type(tb0)(tb0.root, tb0.guard, tb0.confirm, mode="plan"); assert (tb.setup, tb.mode, tb.plan) == ("plan", "strict", True)   # da --mode plan
        with env() as e:
            w = _spy(_web(e)); tb, d = w.tb, w.tb.root; P = core.Perms.of(tb); mcp = f"mcp__{core.MCP_NAME}__"
            (d / "a.txt").write_text("uno"); w.srv.set_setup("plan"); assert (tb.setup, tb.mode, tb.plan) == ("plan", "strict", True)
            async def free(name, **a):   # nessuna domanda deve partire: risposta subito
                return await asyncio.wait_for(tb.execute(name, a), 20)
            for name, a in (("write_file", {"path": "b.txt", "content": "x"}), ("edit_file", {"path": "a.txt", "old": "uno", "new": "due"}), ("run_bash", {"command": "rm a.txt"}),
                            ("run_bash", {"command": "echo x > b.txt"}), ("run_bash", {"command": "ls; touch b.txt"}), ("run_bash", {"command": "python3 -c 'open(1)'"}), ("run_bash", {}),
                            ("remember", {"text": "x"}), ("schedule_job", {}), ("screen_control", {}), ("export_file", {"path": "a.txt"}), ("add_provider", {}), ("strumento_nuovo", {})):
                r = await free(name, **a); assert r.refused and r.text == kinds.PLAN_NO, (name, a, r.text[:200])
            assert (await free("read_file", path="a.txt")).ok and (await free("list_dir")).ok and (d / "a.txt").read_text() == "uno" and not (d / "b.txt").exists()
            if not oscompat.IS_WIN:
                assert (await free("run_bash", command="ls")).ok
            for tool, inp, ok in (("Write", {"file_path": str(d / "b.txt"), "content": "x"}, False), ("Edit", {"file_path": str(d / "a.txt")}, False), ("NotebookEdit", {}, False),
                                  ("Bash", {"command": "rm a.txt"}, False), ("Bash", {"command": "ls && git commit -am x"}, False), ("Bash", {}, False), (mcp + "delega", {"compito": "x", "permessi": "modifica"}, False),
                                  (mcp + "ricorda", {}, False), (mcp + "programma_lavoro", {}, False), (mcp + "scarica_modello_locale", {}, False), (mcp + "nuovo", {}, False), ("Nuovo", {}, False),
                                  ("Read", {"file_path": str(d / "a.txt")}, True), ("Bash", {"command": "ls -la"}, True), ("Task", {}, True), (mcp + "delega", {"compito": "x", "permessi": "lettura"}, True), (mcp + "cerca_web", {"query": "x"}, True)):
                got = await asyncio.wait_for(core.decide(P, tool, inp), 20); assert got[0] is ok and (ok or oscompat.IS_WIN or got[1] == kinds.PLAN_NO), (tool, inp, got)
            if oscompat.IS_WIN: assert (await core.decide_full(P, "Bash", {"command": "ls -la"}))[:2] == (False, oscompat.CLAUDE_BASH_REFUSED)
            assert w.srv._set_now()["mode"] == "plan" and not w.asked if hasattr(w, "asked") else True
            for n in ("strict", "normal", "auto"):
                w.srv.set_setup(n); assert tb.setup == tb.mode == n and not tb.plan
            assert (await free("write_file", path="b.txt", content="x")).ok
    run(go())


def test_piano_istruzioni_e_strade():
    """Le istruzioni arrivano a gratuiti e Claude, spariscono quando finisce, e il vecchio ponte (che modifica) non parte."""
    with env() as e:
        w = _web(e); ag = w.ag; ag.replies = 3; w.srv.set_setup("plan")
        text = ag._system_text(); assert kinds.PLAN_TURN in text and "aggiornalo alla fine" not in text and ag.planning
        assert kinds.PLAN_TURN not in ag._system_text(chat=True)
        w.srv.set_setup("normal"); assert kinds.PLAN_TURN not in ag._system_text() and not ag.planning
        dette = []

        class Finto:
            async def ask(self, prompt, *a, **k): dette.append(prompt); return core.Outcome(True, "ecco")
            def keeps(self, effort): return True

        class Ponte:
            async def run(self, *a, **k): raise AssertionError("il vecchio ponte modifica i file")
        ag.core, ag.claude = Finto(), Ponte()
        for s in ("plan", "normal", "normal"):
            w.srv.set_setup(s); ag.ctx.add({"role": "user", "content": "x"}); run(ag._via_core("x"))
        assert [kinds.PLAN_TURN in p for p in dette] == [True, False, False] and [kinds.PLAN_OVER in p for p in dette] == [False, True, False]
        w.srv.set_setup("plan")
        with mock.patch.object(type(ag), "_core_on", lambda self: False):
            run(ag._escalate("x", "prova")); assert "riprova" in ag.last_reply


def test_piano_resta_dopo_un_riavvio():
    """Il servizio si spegne da fermo: «piano» non deve tornare «normale» di nascosto; «auto» invece non si tiene."""
    with env() as e:
        d = Path(tempfile.mkdtemp()); P = lambda: permits.Permits(d, lambda: ("c", "/x", "normal"), str, lambda: None)
        for s, base, custom in (("plan", "plan", False), ("custom", "", True), ("strict", "strict", False), ("auto", "", False), ("normal", "", False)):
            P().setup(s); assert (P().base, P().custom) == (base, custom), s
        P().setup("strict"); q = permits.Permits(d, lambda: ("c", "/x", "strict"), str, lambda: None)
        assert q.grant(permits.Offer("tipo:elimina", "x", True), "always") and (P().base, P().custom) == ("", True)
        shutil.rmtree(d)
        src = (ROOT / "vabs/webui.py").read_text(encoding="utf-8"); assert "toolbox.setup = ui.permits.base" in src and "tb.plan = toolbox.plan" in src


def test_maiusc_tab_nel_terminale():
    """Maiusc+Tab nel terminale: le modalità in fila, non mentre lavora; dentro una domanda sposta il fuoco come sempre."""
    from textual.app import App
    from vabs import tui
    assert set(tui.TERMINAL_SETUPS) == set(permits.SETUPS) - {"custom"}

    async def go(tb):
        class Mini(App):
            BINDINGS = [b for b in tui.VabsApp.BINDINGS if getattr(b, "action", "") == "next_mode"]
            toolbox, is_busy, said, w_chat = tb, False, [], type("W", (), {"write": lambda self, t: None})()
            action_next_mode, _set_mode = tui.VabsApp.action_next_mode, tui.VabsApp._set_mode

            def notify(self, text, **k): self.said.append(text)

            def compose(self):
                yield tui.PromptInput(id="prompt")
        app = Mini(); assert app.BINDINGS
        async with app.run_test() as p:
            app.query_one("#prompt").focus(); seen = []
            for _ in range(5):
                await p.press("shift+tab"); seen.append(tb.setup)
            assert seen == ["auto", "plan", "strict", "normal", "auto"] and tb.mode == "auto" and app.focused.id == "prompt", seen
            app.is_busy = True; await p.press("shift+tab"); assert tb.setup == "auto" and app.said
    with env() as e:
        run(go(_web(e).tb))


def test_maiusc_tab_nella_pagina():
    tasto = HTML[HTML.index("inp.onkeydown = e => {"):][:900]
    assert tasto.index("e.shiftKey && !e.ctrlKey") < tasto.index("matches().length") and 'role.admin && kd.now === "code"' in tasto and "modeGo.then(() => send())" in tasto
    corpo = HTML[HTML.index("const setMode = "):][:700]; assert corpo.index("if (busy)") < corpo.index('act: "perm_setup"')   # mentre lavora no: passerebbe da «auto» con un comando in corso


def test_windows_vabs_dentro_la_cartella_di_lavoro():
    """Il primo comando rende «bassa» la cartella di lavoro con tutto il contenuto: V.A.B.S che ci sta dentro va protetto PRIMA."""
    from vabs import sandbox_os as so
    calls, code = [], [0]

    def icacls(a, **kw):
        calls.append((Path(a[1]).name, a[-1])); return subprocess.CompletedProcess(a, code[0], "progetti (I)(OI)(CI)(F)\n  Livello basso:(I)(OI)(CI)(NW)", "")
    with tempfile.TemporaryDirectory() as td:
        lav = Path(td).resolve() / "progetti"; mia, dati, low = lav / "strumenti" / "vabs", Path(td).resolve() / "dati", Path(td).resolve() / "lowil"
        for p in (mia / "vabs", dati, low, lav / "altro"):
            p.mkdir(parents=True)
        (low / "cmd.exe").write_text("x"); held = []
        with mock.patch.object(so, "_own", lambda: [mia, dati, low]), mock.patch.object(so, "_lowil_dir", lambda: low), mock.patch.object(so, "_copy_if_changed", lambda: False), \
                mock.patch.object(so, "_hold", lambda p: held.append(p) or True):
            assert so.win_prepare(lav, icacls) == (True, "") and held == [mia]
            assert calls[0] == ("vabs", "(OI)(CI)M") and calls[-1] == ("progetti", "(OI)(CI)low")   # prima si protegge, poi si apre
            calls.clear(); assert so.win_prepare(lav / "altro", icacls)[0] and ("vabs", "(OI)(CI)M") not in calls   # V.A.B.S è altrove
            for dentro in (mia, mia / "vabs"):   # la cartella di V.A.B.S non si apre mai
                calls.clear(); assert so.win_prepare(dentro, icacls)[0] is False and not calls
            with mock.patch.object(so, "_hold", lambda p: False):   # non si riesce a impedirne la rinomina = niente
                calls.clear(); assert so.win_prepare(lav, icacls)[0] is False and ("progetti", "(OI)(CI)low") not in calls
            code[0] = 5; calls.clear(); assert so.win_prepare(lav, icacls)[0] is False and len(calls) == 1
            code[0] = 0
            with mock.patch.object(so, "IS_WIN", True):
                assert so.win_damaged(icacls) and not so.win_damaged(lambda a, **k: subprocess.CompletedProcess(a, 0, "x medio:(OI)(CI)(NW)", ""))
            assert oscompat.IS_WIN or not so.win_damaged(icacls)
    ps = (ROOT / "install.ps1").read_text(encoding="utf-8"); assert ps.index("/setintegritylevel '(OI)(CI)M'") < ps.index("$py = Find-Python")   # il python del .venv girerebbe «basso»
    un = (ROOT / "uninstall.ps1").read_text(encoding="utf-8"); assert un.index('"lowil"') < un.index("Read-Host")   # i testi dei comandi non restano sul PC
    d = (ROOT / "vabs/desktop.py").read_text(encoding="utf-8"); assert d.index("win_damaged()") < d.index("return run_webview(root, data, workdir, lang, True")


def test_app_su_windows():
    """Visto sul PC Windows vero: ferma su «Controllo che tutto sia a posto…» al primo avvio, e il fondo della finestra sotto la barra."""
    import inspect
    from vabs import desktop, desktop_start as ds

    class Pozzo:   # come la finestra nativa: ogni attributo ne apre un altro
        letti = 0

        def __getattr__(self, n):
            Pozzo.letti += 1
            return Pozzo()

        def __dir__(self):
            return ["altro", "load_url"]
    base = ds.Api()
    api = desktop.VoiceApi(base, "it", None, None)
    api._window = base._window = Pozzo()
    for o, comandi in ((api, {"retry", "quit", "stop", "listen", "password"}), (base, {"retry", "quit", "password"})):
        pubblici = [n for n in dir(o) if not n.startswith("_")]
        assert {n for n in pubblici if inspect.ismethod(getattr(o, n))} == comandi, pubblici
        assert not any(isinstance(getattr(o, n), Pozzo) for n in pubblici), pubblici
    assert Pozzo.letti == 0 and "api.window" not in inspect.getsource(desktop.run_webview)
    box = desktop._window_box
    assert box((0, 0, 1366, 720)) == {"width": 1100, "height": 704, "x": 133, "y": 8}          # quel PC: sta tutta sopra la barra
    assert box((0, 0, 1920, 1040)) == {"width": 1100, "height": 820, "x": 410, "y": 110}
    assert box((60, 0, 1000, 600)) == {"width": 924, "height": 584, "x": 68, "y": 8}           # barra a sinistra
    assert box((0, 0, 0, 0)) == {"width": 1100, "height": 820} and "**_window_box()" in inspect.getsource(desktop.run_webview)
    with mock.patch.object(desktop, "PLATFORM", "linux"):
        assert desktop._work_area() is None and box() == {"width": 1100, "height": 820}


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    good = 0
    for t in tests:
        try:
            os.chdir(ROOT); t(); good += 1; print("ok  ", t.__name__)
        except Exception:
            print("FAIL", t.__name__); traceback.print_exc()
    print(f"{good}/{len(tests)}")
    raise SystemExit(good != len(tests))
