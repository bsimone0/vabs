"""
test_fix83 — memoria lunga su OGNI telefono (pannello «📝 note» dell'app web, /api/notes solo admin: cerca, leggi,
correggi, aggiungi) e sulla CHIAVETTA (notes.sync_dirs a due vie: all'inserimento con usbwatch, all'avvio da start.py,
in build_usb; sui PC estranei VABS_NOTES = vault della chiavetta). Percorsi solo dentro il vault. Niente rete.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix20 import ahandle, make  # noqa: E402
from tests.test_fix81 import _Vault  # noqa: E402
from vabs import notes, roles, webui  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_sync_due_vie_indice_unito_niente_nascosti():
    with tempfile.TemporaryDirectory() as t:
        pc, usb = Path(t) / "pc", Path(t) / "usb"
        (pc / "p").mkdir(parents=True), (usb / "p").mkdir(parents=True)
        (pc / "p" / "a.md").write_text("dal pc")
        (usb / "p" / "b.md").write_text("dalla chiavetta")
        (pc / "p.md").write_text("# p\n- [[a]]\n")
        (usb / "p.md").write_text("# p\n- [[b]]\n")
        (pc / "p" / "c.md").write_text("vecchia")
        (usb / "p" / "c.md").write_text("corretta sul portatile")
        old = time.time() - 600
        os.utime(pc / "p" / "c.md", (old, old))
        (pc / ".obsidian").mkdir()
        (pc / ".obsidian" / "x.md").write_text("config")
        notes.sync_dirs(pc, usb)
        assert (usb / "p" / "a.md").read_text() == "dal pc" and (pc / "p" / "b.md").read_text() == "dalla chiavetta"
        assert (pc / "p" / "c.md").read_text() == "corretta sul portatile"           # vince la più recente
        for side in (pc, usb):
            idx = (side / "p.md").read_text()
            assert "[[a]]" in idx and "[[b]]" in idx                                 # indice unito, nessun link perso
        assert not (usb / ".obsidian").exists()
        assert notes.sync_dirs(pc, usb) == (0, 0)                                    # seconda volta: niente da fare


def test_percorsi_solo_nel_vault_e_correzione():
    with _Vault() as tmp:
        proj = tmp / "calc"
        proj.mkdir()
        p = notes.write_note(proj, "porta 8080")
        nid = notes.note_id(p)
        assert notes.resolve(nid) == p.resolve()
        for bad in ("../x.md", "/etc/passwd", ".obsidian/app.json", "calc/../../x.md", "calc/" + p.name + "x", ""):
            assert notes.resolve(bad) is None, bad
        assert notes.update_note(nid, "porta 9090")
        text = p.read_text()
        assert text.startswith("---\ntipo: nota") and "porta 9090" in text and "8080" not in text and "[[calc]]" in text
        assert [b for _, b in notes.recent(proj)] == ["porta 9090"]


def test_api_note_solo_admin():
    async def go():
        with _Vault() as tmp:
            d = tmp / "data"
            d.mkdir()
            srv, agent = make()
            srv.data = d
            agent.cwd = tmp / "calc"
            agent.cwd.mkdir()
            from tests.stubs import trusted_device
            ck = "vabs_s=" + srv.new_session() + "; " + trusted_device(d, srv.token)
            st, _, _ = await ahandle(srv, "GET", "/api/notes", cookie=ck)
            assert st.startswith("403")                                              # non admin: niente note del PC
            roles.set_password(d, "segreta123")
            ack = ck + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
            st, _, b = await ahandle(srv, "POST", "/api/notes", {"text": "deploy con make release"}, cookie=ack)
            assert st.startswith("200") and b["notes"][0]["text"] == "deploy con make release", b
            nid = b["notes"][0]["id"]
            st, _, b = await ahandle(srv, "POST", "/api/notes?q=deploy", {"id": nid, "text": "deploy con make publish"}, cookie=ack)
            assert b["notes"][0]["text"] == "deploy con make publish"
            st, _, b = await ahandle(srv, "POST", "/api/notes", {"id": "../../etc/passwd.md", "text": "x"}, cookie=ack)
            assert "error" in b
            st, _, b = await ahandle(srv, "GET", "/api/notes?q=publish", cookie=ack)
            assert len(b["notes"]) == 1 and b["project"] == "calc"
    asyncio.run(go())


def test_app_chiavetta_e_estranei():
    html = (webui.STATIC / "index.html").read_text()
    assert 'id="cNotes"' in html and 'id="notes"' in html and "/api/notes" in html
    start = (ROOT / "portable" / "start.py").read_text()
    assert '"VABS_NOTES": str(ROOT / "vault")' in start and "sync_notes(home)" in start
    assert "sync_vault(root)" in (ROOT / "portable" / "build_usb.py").read_text()
    from vabs import usbwatch
    assert hasattr(usbwatch.Watcher if hasattr(usbwatch, "Watcher") else
                   next(v for v in vars(usbwatch).values() if isinstance(v, type) and hasattr(v, "handle")), "sync_vault")


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix83: {len(tests)}/{len(tests)} OK")
