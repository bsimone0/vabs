"""fix263: barra laterale con TUTTE le chat: elenco per data, ricerca anche nel testo, rinomina, elimina. Solo admin.

Esegui: python -m tests.test_fix263
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from tests.stubs import trusted_device
from tests.test_fix20 import ahandle, make
from vabs import devices, i18n, roles
from vabs.commands import CmdResult
from vabs.i18n_en import WEB as EN
from vabs.i18n_web import catalog
from vabs.sessions import SessionStore, find_text, fold

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")


class Case:
    """Server finto con un archivio di chat vero in una cartella temporanea."""

    def __init__(self, t: str) -> None:
        self.d = Path(t)
        self.srv, self.agent = make()
        self.srv.data = self.d
        roles.set_password(self.d, "segreta123")
        self.ck = "vabs_s=" + self.srv.new_session() + "; " + trusted_device(self.d, self.srv.token)
        self.ack = self.ck + f"; {roles.ADMIN_COOKIE}={self.srv.new_admin()}"
        self.st = SessionStore(self.d)
        self.work = self.d / "lavoro"
        self.work.mkdir()
        self.agent.cwd, self.agent.session = self.work, None
        self.srv.commands = SimpleNamespace(store=self.st, jobs=SimpleNamespace(names=lambda: set()))

    def chat(self, title: str, ago: float = 0, cwd: Path | None = None, talk: tuple[str, ...] = ("ciao",), **k):
        m = self.st.new(cwd or self.work, title=title, **k)
        for i, x in enumerate(talk):
            self.st.transcript_add(m.id, "assistant" if i % 2 else "user", x)
        self.st.save(m, [{"role": "user", "content": x} for x in talk])
        m.updated = time.time() - ago
        (self.d / "sessions" / f"{m.id}.meta").write_text(json.dumps({**json.loads((self.d / "sessions" / f"{m.id}.meta").read_text()), "updated": m.updated}))
        return m

    def files(self, sid: str) -> set[str]:
        return {p.name[len(sid):] for p in (self.d / "sessions").glob(sid + ".*")}

    async def get(self, path: str):
        return (await ahandle(self.srv, "GET", path, cookie=self.ack))[2]

    async def post(self, what: str, body: dict, cookie: str | None = None, **k):
        s, _, r = await ahandle(self.srv, "POST", "/api/chats/" + what, body, cookie=self.ack if cookie is None else cookie, **k)
        return s[:3], r


def case(fn):
    def test():
        async def go():
            with tempfile.TemporaryDirectory() as t:
                await fn(Case(t))
        asyncio.run(go())
    test.__name__ = fn.__name__
    return test


@case
async def test_elenco_completo_per_data(c: Case):
    ids = [c.chat(f"chat {i}", ago=i * 60).id for i in range(90)]
    other = c.chat("altrove", ago=30, cwd=c.d)                       # altra cartella ma recente: sta al suo posto per data
    r = await c.get("/api/chats?n=500")
    assert r["total"] == 91 and [x["id"] for x in r["chats"]][:3] == [ids[0], other.id, ids[1]] and len(r["chats"]) == 91
    r = await c.get("/api/chats")
    assert len(r["chats"]) == 80 and r["total"] == 91                # a pagine: niente elenco enorme a ogni aggiornamento
    c.agent.session = c.st.get(ids[89])
    r = await c.get("/api/chats")
    assert r["chats"][-1]["id"] == ids[89] and r["chats"][-1]["current"]   # quella aperta c'è sempre
    for bad in ("0", "-5", "abc", "99999999999999999999"):
        assert (await c.get("/api/chats?n=" + bad))["total"] == 91


@case
async def test_ricerca_titolo_cartella_e_testo(c: Case):
    a = c.chat("Ricetta del Tiramisù", ago=10)
    b = c.chat("ciao", ago=20, talk=("come si fa?", "Perché\nil   router è rotto, riavvialo e riprova"))
    d = c.chat("ciao", ago=30, cwd=c.d, talk=("altro",))
    e = c.chat("ciao", ago=40, talk=("la chiave è SEGRETO ok", "bene"))
    c.st.archive(b.id)                                               # anche nelle chat compresse
    find = lambda r: [x["id"] for x in r["chats"]]
    assert find(await c.get("/api/chats?q=TIRAMISU")) == [a.id]
    r = await c.get("/api/chats?q=perche%20il%20router")
    assert find(r) == [b.id] and r["chats"][0]["hit"][1] == "Perché il router" and "riavvialo" in r["chats"][0]["hit"][2], r
    assert find(await c.get("/api/chats?q=" + c.d.name)) == [d.id]   # nome della cartella
    assert find(await c.get("/api/chats?q=segreto")) == []           # un segreto non si può nemmeno cercare
    r = await c.get("/api/chats?q=la%20chiave")
    assert find(r) == [e.id] and "SEGRETO" not in str(r)
    assert find(await c.get("/api/chats?q=%20%20")) == [a.id, b.id, d.id, e.id]
    assert (await ahandle(c.srv, "GET", "/api/chats?q=x", cookie=c.ck))[0].startswith("403")


@case
async def test_rinomina(c: Case):
    a, b = c.chat("prima", ago=5000), c.chat("seconda", ago=10)
    c.st.archive(a.id)
    before = c.files(a.id)
    s, r = await c.post("rename", {"id": a.id, "title": "  Spesa\n\x07 di \u202eNatale  "})
    assert s == "200" and r["title"] == "Spesa di Natale", r
    m = c.st.get(a.id)
    assert m.title == "Spesa di Natale" and abs(m.updated - a.updated) < 1 and c.files(a.id) == before   # non sale in cima, zip intatto
    assert (await c.post("rename", {"id": a.id, "title": " \n "}))[0] == "400" and c.st.get(a.id).title == "Spesa di Natale"
    assert len((await c.post("rename", {"id": a.id, "title": "x" * 999}))[1]["title"]) == 120
    c.agent.session = b                                              # quella aperta: il prossimo salvataggio non rimette il titolo vecchio
    assert (await c.post("rename", {"id": b.id, "title": "nuova"}))[0] == "200"
    c.st.save(c.agent.session, [{"role": "user", "content": "x"}])
    assert c.st.get(b.id).title == "nuova"


@case
async def test_elimina(c: Case):
    a, b, z = c.chat("a", ago=10), c.chat("b", ago=20), c.chat("z", ago=30)
    c.st.archive(z.id)
    r = await c.post("delete", {"id": z.id})
    assert r[0] == "200" and not c.files(z.id) and c.files(a.id) and c.files(b.id), (r, a.id, b.id, z.id, os.listdir(c.d / "sessions"))
    n = len(list((c.d / "sessions").iterdir()))
    for bad in ("", "ultima", "last", a.id[:-1], a.id[:8], "../sessions/" + a.id, a.id + "/", "*", None, 5, [a.id]):   # solo l'id esatto
        assert (await c.post("delete", {"id": bad}))[0] == "404", bad
        assert (await c.post("rename", {"id": bad, "title": "x"}))[0] == "404", bad
    assert len(list((c.d / "sessions").iterdir())) == n and c.st.get(a.id).title == "a"
    deleg = c.chat("delega", origin="claude")                        # le deleghe non sono nell'elenco: nemmeno qui
    assert (await c.post("delete", {"id": deleg.id}))[0] == "404" and c.files(deleg.id)


@case
async def test_elimina_quella_aperta(c: Case):
    a = c.chat("aperta")
    c.agent.session = a
    c.st.mark_live(a.id)

    def clear():
        c.agent.cleared = True
        c.st.release(a.id)
        c.agent.session = c.st.new(c.work)
    c.agent.clear = clear
    c.srv.hub.push("user", text="vecchio")
    c.srv.hub.push("user", guest="g1", text="ospite")
    c.srv.task = asyncio.get_running_loop().create_task(asyncio.sleep(5))
    s, r = await c.post("delete", {"id": a.id})
    assert s == "409" and c.files(a.id) and not c.agent.cleared, r    # mai mentre risponde
    c.srv.task.cancel()
    await asyncio.sleep(0)
    assert (await c.post("delete", {"id": a.id}))[0] == "200" and c.agent.cleared and not c.files(a.id)
    ev = c.srv.hub.events
    assert [e["type"] for e in ev if "guest" not in e] == ["cleared"] and any(e.get("text") == "ospite" for e in ev)


@case
async def test_aperta_altrove_non_si_tocca(c: Case):
    a = c.chat("nel terminale o in un lavoro in background")
    c.st.mark_live(a.id)                                             # processo vivo, ma non è la chat di questa app
    r = await c.get("/api/chats")
    assert r["chats"][0]["open"] and not r["chats"][0]["current"]
    for what in ("rename", "delete"):
        assert (await c.post(what, {"id": a.id, "title": "x"}))[0] == "409"
    assert c.st.get(a.id).title.startswith("nel terminale")
    ran = []

    async def run(cmd, rest):
        ran.append(rest)
        return CmdResult(["✓ ripresa"])
    c.srv.commands.run = run
    for key in (a.id, a.id[:10], "ultima", ""):                       # lavoro in background = stesso processo: due agenti sulla stessa chat
        await c.srv._command(f"/resume {key}")
    assert not ran and "in uso altrove" in c.srv.hub.events[-1]["text"]
    c.agent.session = a                                              # la propria chat aperta non è «altrove»
    await c.srv._command("/resume " + a.id)
    c.agent.session = None
    c.st.release(a.id)
    await c.srv._command("/resume " + a.id)
    assert ran == [a.id, a.id]


@case
async def test_solo_admin_e_solo_post(c: Case):
    a = c.chat("a")
    for what in ("rename", "delete"):
        body = {"id": a.id, "title": "x"}
        assert (await c.post(what, body, cookie=c.ck))[0] == "403"    # dispositivo fidato ma non admin
        assert (await c.post(what, body, cookie=""))[0] in ("401", "403")
        assert (await c.post(what, body, xj=False))[0] == "403"       # senza X-Vabs (richiesta da un altro sito)
        assert (await ahandle(c.srv, "GET", "/api/chats/" + what, cookie=c.ack))[0].startswith("405")
    assert (await ahandle(c.srv, "POST", "/api/chats/altro", {"id": a.id}, cookie=c.ack))[0].startswith("404")
    assert c.st.get(a.id).title == "a"


@case
async def test_titoli_mai_tradotti(c: Case):
    c.chat("nuova chat")
    old = i18n.is_en
    os.environ["VABS_LANG"], was = "en", os.environ.get("VABS_LANG")
    try:
        assert (await c.get("/api/chats"))["chats"][0]["title"] == "nuova chat"
    finally:
        os.environ.pop("VABS_LANG", None)
        if was is not None:
            os.environ["VABS_LANG"] = was
        assert i18n.is_en is old


def test_ricerca_senza_accenti():
    assert fold("Perché ÀÈÌ Ñandú Œ") == "perche aei nandu œ" and len(fold("İstanbul é")) == len("İstanbul é")
    assert find_text("Il  Caffè\nè pronto", "caffe e") == ["Il ", "Caffè è", " pronto"]
    a, b, z = find_text("x" * 500 + " ago " + "y" * 500, "ago")
    assert b == "ago" and a.startswith("…") and z.endswith("…") and len(a + z) < 160 and find_text("niente", "ago") is None


def _js(name: str) -> str:
    m = re.search(rf"^function {name}\(.*?^\}}\n|^function {name}\([^\n]*\}}\n", HTML, re.S | re.M)
    assert m, name
    return m.group(0)


def test_gruppi_per_data():
    if not shutil.which("node"):
        print("  (node assente: gruppi non provati)")
        return
    js = "const T = s => s;\n" + _js("sideGroup") + """
const now = new Date(2026, 2, 30, 0, 30).getTime();            // 00:30, il giorno dopo il cambio dell'ora
const at = (...a) => sideGroup(new Date(...a).getTime() / 1000, now);
console.log(JSON.stringify([at(2026, 2, 30, 0, 10), at(2026, 2, 29, 23, 50), at(2026, 2, 29, 0, 5), at(2026, 2, 28, 23, 55), at(2026, 2, 23, 12), at(2026, 2, 22, 12), at(2026, 1, 28, 12), at(2026, 1, 20), at(2026, 2, 31, 9)]));
"""
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30, env={**os.environ, "TZ": "Europe/Rome"})
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["Oggi", "Ieri", "Ieri", "Ultimi 7 giorni", "Ultimi 7 giorni", "Ultimi 30 giorni", "Ultimi 30 giorni", "Più vecchie", "Oggi"], r.stdout


def test_pagina():
    for x in ('id="side"', 'id="scrim"', 'id="cSide"', 'id="sNew"', 'id="sQ"', 'id="sList"', 'aria-controls="side"', "aria-modal", ".inert = ",
              'window.sideBack && window.sideBack()', "${esc(c.title)}", "${esc(h[1])}"):
        assert x in HTML, x
    assert 'id="chats"' not in HTML and "openChats" not in HTML       # un elenco solo
    assert "setInterval(sideLoad" not in HTML                          # niente richieste a tempo: il servizio deve potersi spegnere
    block = HTML[HTML.index("// BARRA CHAT"):HTML.index("// FINE BARRA CHAT")]
    assert "clearTray" not in block and '$("#in").value' not in block  # cambiare chat non butta la bozza né gli allegati
    assert 'e.type === "cleared")) { log.scrollTo({top: log.scrollHeight, behavior: "instant"});' in HTML   # chat lunga ripresa: si vede la fine
    assert "if (c.open) {" in block                                    # in uso altrove: non si riapre
    logout = re.search(r"api\(\"/api/admin/logout\"[\s\S]*?homeLoad\(\); \};\n", HTML)
    assert logout and "sideOff()" in logout.group(0)                   # uscendo da admin i titoli spariscono dalla pagina


@case
async def test_accesso_durante_l_attesa(c):
    """La pagina aspetta gli eventi già prima della password: dopo l'accesso la prima risposta andava persa; e un dispositivo tolto non deve ricevere più nulla."""
    b = "b2b2b2b2b2b2b2b2"
    devices.touch(c.d, b)
    ck = "vabs_s=" + c.srv.new_session() + f"; {devices.COOKIE}={devices.cookie_value(c.d, b)}"

    async def during(trust: bool, text: str):
        w = asyncio.ensure_future(ahandle(c.srv, "GET", f"/api/events?since={c.srv.hub.seq}&wait=1", cookie=ck))
        await asyncio.sleep(0.1)
        assert devices.set_trust(c.d, b, trust, from_pc=True)
        c.srv.hub.push("command", text=text)
        return [e.get("text") for e in (await w)[2]["events"]]
    assert await during(True, "prima risposta") == ["prima risposta"]
    assert await during(False, "segreto dell'admin") == []


def test_traduzioni():
    keys = set(re.findall(r'T\("([^"]+)"\)', HTML[HTML.index("// BARRA CHAT"):HTML.index("// FINE BARRA CHAT")]))
    aside = HTML[HTML.index('<aside id="side"'):HTML.index("</aside>")] + re.search(r'<button[^>]*id="cSide".*?>', HTML).group(0)
    keys |= set(re.findall(r'(?:title|aria-label|placeholder)="([^"]+)"', aside)) | set(re.findall(r"<span>([^<]+)</span>", aside))
    assert len(keys) > 15, keys
    for lang, cat in [("en", EN)] + [(x, catalog(x)) for x in ("es", "fr", "de", "pt")]:
        assert not (miss := [k for k in keys if k not in cat]), (lang, miss)


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix263: {ok}/{len(ts)} OK")
    raise SystemExit(ok != len(ts))
