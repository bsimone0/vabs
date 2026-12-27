"""fix253: nell'app l'elenco delle chat (si riprendono con un tocco) e le modifiche dell'ultima richiesta. Solo admin, sola lettura.

Esegui: python -m tests.test_fix253
"""
from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

from tests.stubs import trusted_device
from tests.test_fix20 import ahandle, make
from vabs import roles, undo
from vabs.commands import CmdResult
from vabs.i18n_web import catalog
from vabs.sessions import SessionStore

ROOT = Path(__file__).resolve().parent.parent


def _server(d: Path):
    srv, agent = make()
    srv.data = d
    roles.set_password(d, "segreta123")
    ck = "vabs_s=" + srv.new_session() + "; " + trusted_device(d, srv.token)
    return srv, agent, ck, ck + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"


def _undo_in(d: Path):
    os.environ["VABS_DATA_DIR"] = str(d)
    old = undo.data_dir
    undo.data_dir = lambda: d
    return old


def test_elenco_chat_solo_admin_e_senza_deleghe():
    async def go():
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            srv, agent, ck, ack = _server(d)
            st = SessionStore(d)
            work = d / "lavoro"
            work.mkdir()
            a = st.new(work, title="prima SEGRETO")
            st.save(a, [{"role": "user", "content": "x"}])
            b = st.new(d, title="altra cartella")
            st.save(b, [{"role": "user", "content": "y"}])
            c = st.new(work, origin="claude", title="[claude] delega")
            st.save(c, [{"role": "user", "content": "z"}])
            st.new(work, title="vuota")
            agent.cwd, agent.session = work, a
            srv.commands = SimpleNamespace(store=st, jobs=SimpleNamespace(names=lambda: set()))
            assert (await ahandle(srv, "GET", "/api/chats", cookie=ck))[0].startswith("403")
            assert (await ahandle(srv, "POST", "/api/chats", {}, cookie=ack))[0].startswith("405")
            s, _, r = await ahandle(srv, "GET", "/api/chats", cookie=ack)
            rows = {x["id"]: x for x in r["chats"]}
            assert s.startswith("200") and set(rows) == {a.id, b.id} and r["total"] == 2, r
            assert rows[a.id]["current"] and rows[a.id]["here"] and not rows[b.id]["here"]
            assert rows[a.id]["title"] == "prima ***"                      # passa dal filtro segreti
    asyncio.run(go())


def test_diff_ultima_richiesta_senza_file_protetti():
    async def go():
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            srv, agent, ck, ack = _server(d)
            work = d / "lavoro"
            work.mkdir()
            old = _undo_in(d / "dati")
            try:
                (work / ".agentignore").write_text("privato.txt\n")
                (work / "a.py").write_text("x = 1\n")
                (work / "privato.txt").write_text("uno\n")
                agent.cwd = work
                assert (await ahandle(srv, "GET", "/api/diff", cookie=ack))[2]["files"] == []
                undo.begin_turn(work, "cambia x")
                assert undo.snapshot(work, "edit a.py")
                (work / "a.py").write_text("x = 'SEGRETO'\n")
                (work / "nuovo.txt").write_text("ciao\n")
                (work / "privato.txt").write_text("pin 1234\n")
                (work / "f.bin").write_bytes(b"\0\1\2")
                before = {p.name: p.read_bytes() for p in work.iterdir() if p.is_file()}
                assert (await ahandle(srv, "GET", "/api/diff", cookie=ck))[0].startswith("403")
                _, _, r = await ahandle(srv, "GET", "/api/diff", cookie=ack)
                f = {x["path"]: x for x in r["files"]}
                assert set(f) == {"a.py", "nuovo.txt", "f.bin"} and r["hidden"] == 1 and r["request"] == "cambia x", r
                assert "-x = 1" in f["a.py"]["diff"] and "+x = '***'" in f["a.py"]["diff"] and "SEGRETO" not in str(r)
                assert f["nuovo.txt"]["status"] == "A" and "+ciao" in f["nuovo.txt"]["diff"]
                assert "binario" in f["f.bin"]["diff"] and "1234" not in str(r) and "privato" not in str(r)
                assert before == {p.name: p.read_bytes() for p in work.iterdir() if p.is_file()}   # sola lettura
                assert undo.preview(work) is not None                                               # /annulla resta possibile
                big = undo.diff_last(work, max_files=1, max_chars=5)
                assert big["more"] == 3 and len(big["files"]) == 1
                srv.task = asyncio.get_running_loop().create_task(asyncio.sleep(5))
                assert (await ahandle(srv, "GET", "/api/diff", cookie=ack))[0].startswith("409")   # mai durante una risposta
                srv.task.cancel()
            finally:
                undo.data_dir = old
                os.environ.pop("VABS_DATA_DIR", None)
    asyncio.run(go())


def test_riprendere_mostra_i_messaggi_della_chat():
    async def go():
        srv, agent, = make()
        out = ["✓ ripresa «x» (45 messaggi)", "⚠ la chat era in altrove", "  tu: ciao"]

        async def run(cmd, rest):
            agent.transcript = [("user" if i % 2 == 0 else "assistant", f"m{i} SEGRETO") for i in range(45)]
            return CmdResult(out)
        srv.commands = SimpleNamespace(run=run)
        srv.hub.push("user", text="chat di prima")
        srv.hub.push("user", guest="g1", text="ospite")
        await srv._command("/resume abc")
        ev = srv.hub.events
        assert not any(e.get("text") == "chat di prima" for e in ev) and any(e.get("text") == "ospite" for e in ev)
        old = [e for e in ev if e["type"] == "old_reply"]
        assert len(old) == 20 and all(e["ai_generated"] for e in old) and "SEGRETO" not in str(ev)
        assert [e["type"] for e in ev if "guest" not in e][:2] == ["cleared", "notice"]
        assert ev[-1]["type"] == "command" and "⚠" in ev[-1]["text"] and "tu: ciao" not in ev[-1]["text"]
        n = len(ev)
        out[:] = ["Chat non trovata"]
        await srv._command("/resume zzz")                                   # non trovata: la chat attuale resta
        assert len(srv.hub.events) == n + 1
    asyncio.run(go())


def test_pagina_e_traduzioni():
    html = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
    for x in ('id="cSide"', 'data-k="see"', 'id="diffs"', 'case "old_reply"', '["diffs", "notes"'):   # fix263: l'elenco delle chat è nella barra laterale
        assert x in html, x
    assert "${esc(l) || " in html and "${esc(c.title)}" in html and "${esc(f.path)}" in html   # niente HTML dai file o dai titoli
    for lang in ("es", "fr", "de", "pt"):
        c = catalog(lang)
        assert all(k in c for k in ("Modifiche", "Vedi", "▶ riprendi", "nessuna chat salvata", "file protetti non mostrati")), lang


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix253: {ok}/{len(ts)} OK")
