"""fix173: allegati (vabs/attachments.py + /api/upload admin-only)."""
import stat
import tempfile
from pathlib import Path

from vabs import attachments as A
from tests import posix_mode   # noqa: E402


def test_nome_ripulito():
    assert A.safe_name("../../etc/passwd") == "passwd"
    assert A.safe_name("a\\b\\foto.png") == "foto.png"
    assert "/" not in A.safe_name("x/y z?.txt")


def test_salva_in_allegati_0600_senza_sovrascrivere():
    with tempfile.TemporaryDirectory() as d:
        ok, p = A.save(Path(d), "nota.txt", b"ciao")
        assert ok and p == "allegati/nota.txt" and (Path(d) / p).read_bytes() == b"ciao"
        assert posix_mode((Path(d) / p), 0o600) == 0o600
        ok2, p2 = A.save(Path(d), "nota.txt", b"altro")
        assert ok2 and p2 != p and (Path(d) / p).read_bytes() == b"ciao"
        assert not (Path(d).parent / "passwd").exists()
        ok3, p3 = A.save(Path(d), "../../fuga.txt", b"x")
        assert ok3 and p3 == "allegati/fuga.txt"


def test_rifiuta_segreti_eseguibili_vuoti_grandi():
    with tempfile.TemporaryDirectory() as d:
        for n in (".env", "id_rsa", "k.pem", "x.exe", "run.sh"):
            assert not A.save(Path(d), n, b"x")[0], n
        assert not A.save(Path(d), "a.txt", b"")[0]
        assert not A.save(Path(d), "a.txt", b"x" * (A.MAX_BYTES + 1))[0]


def test_endpoint_solo_admin():
    import asyncio
    from vabs import webui
    from tests.test_fix149 import make
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv, _ = make(); srv.data = Path(d)
            st, _, _ = await srv.handle(webui.Request("POST", "/api/upload", {"x-filename": "a.txt", "cookie": "vabs_s=" + srv.new_session()}, b"x"))
            assert st.startswith("403")
    asyncio.run(go())


def test_pc_solo_cartelle_utente_senza_nascosti_ne_fughe():
    with tempfile.TemporaryDirectory() as h:
        home = Path(h); (home / "Scrivania" / "sotto").mkdir(parents=True); (home / "Scrivania" / "a.txt").write_text("a")
        (home / "Scrivania" / ".segreto").write_text("s"); (home / "Scrivania" / "link").symlink_to("/etc")
        old = Path.home
        Path.home = classmethod(lambda cls: home)
        try:
            assert A.resolve_in_roots("Scrivania/a.txt") and A.resolve_in_roots("Scrivania/a.txt").read_text() == "a"
            for bad in ("", "..", "Scrivania/../x", "Scrivania/.segreto", ".ssh/id_rsa", "etc/passwd", "Scrivania/link/passwd", "/etc/passwd"):
                assert A.resolve_in_roots(bad) is None, bad
            names = [i["name"] for i in A.listing("Scrivania")["items"]]
            assert "a.txt" in names and ".segreto" not in names and names.index("sotto") < names.index("a.txt")
            assert [i["name"] for i in A.listing("")["items"]] == ["Scrivania"]
            with tempfile.TemporaryDirectory() as w:
                ok, p = A.copy_file(Path(w), A.resolve_in_roots("Scrivania/a.txt"))
                assert ok and (Path(w) / p).read_text() == "a"
            assert A.recent() and A.recent()[0].name == "a.txt"
        finally:
            Path.home = old


def test_endpoint_pcfiles_e_upload_pc_solo_admin():
    import asyncio
    from vabs import webui
    from tests.test_fix149 import make
    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv, _ = make(); srv.data = Path(d)
            h = {"cookie": "vabs_s=" + srv.new_session()}
            for m, path, hd in (("GET", "/api/pcfiles", {}), ("POST", "/api/upload", {"x-from-pc": "Scrivania/a.txt"})):
                st, _, _ = await srv.handle(webui.Request(m, path, {**h, **hd}, b""))
                assert st.startswith("403"), (path, st)
    asyncio.run(go())


def test_comando_allega_e_android_e_html():
    root = Path(__file__).resolve().parent.parent
    assert "/allega" in (root / "vabs/commands.py").read_text() and "_c_allega" in (root / "vabs/commands.py").read_text()
    j = (root / "android/src/it/vabs/app/MainActivity.java").read_text()
    assert "onShowFileChooser" in j and "trusted()" in j.split("onShowFileChooser")[1][:200] and "onActivityResult" in j
    h = (root / "vabs/web_static/index.html").read_text()
    assert h.index('id="att"') < h.index('id="in"') < h.index('id="mic"') < h.index('id="send"')   # il «+» è il primo a sinistra del campo, il microfono e l'invio in fondo a destra
    up = h[h.index("async function uploadTray"):]
    up = up[:up.index("\n}\n")]
    assert up.count("fetch(") == 1 and 'headers: {"X-Vabs": "1",' in up, "ogni POST dell'app vuole X-Vabs (CSRF)"   # dal file e dal PC
    assert 'id="tray"' in h and "tray.splice" in h and "clearTray" in h and "URL.createObjectURL" in h   # ripiano: anteprima, peso, ✕
    assert "scrollbar-width:none" in h   # la barra di scorrimento del campo (quadrato grigio nell'app)
    assert "isCaptureEnabled" in j and "MediaStore.ACTION_IMAGE_CAPTURE" in j
    assert 'capture="environment"' in h and "/api/pcfiles" in h


# ── fix174 ───────────────────────────────────────────────────────────────────────────────────────────────────
def _home(h):
    old = Path.home
    Path.home = classmethod(lambda cls: h)
    return old


def test_sottocartella_per_chat():
    with tempfile.TemporaryDirectory() as d:
        ok, p = A.save(Path(d), "a.txt", b"x", "chat-AB_1")
        assert ok and p == "allegati/chat-AB_1/a.txt" and (Path(d) / p).exists()
        ok, p = A.save(Path(d), "a.txt", b"x", "../../fuga")
        assert ok and p == "allegati/fuga/a.txt"   # l'id non esce mai dalla cartella
        assert A.save(Path(d), "b.txt", b"x")[1] == "allegati/b.txt"


def test_copia_dagli_allegati_a_documenti_con_conferma():
    """PROVA: bash NON vede Documenti (gabbia, e non chiede nulla); lo strumento export_file copia con Sì, non copia con No."""
    import asyncio
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox
    for answer in (True, False):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); w = home / "progetti"; (home / "Documenti").mkdir(); A.save(w, "ciao.png", b"PNG", "chat1")
            old = _home(home)
            try:
                asked = []
                async def conf(t, det, a=answer):
                    asked.append(t); return a
                box = ToolBox(w, AgentIgnore(w), conf, snapshots=False)
                r = asyncio.run(box.execute("export_file", {"path": "allegati/chat1/ciao.png", "dest": "Documenti/Scuola"}))
                assert asked, "deve chiedere Sì/No"
                assert (home / "Documenti" / "Scuola" / "ciao.png").exists() == answer, (answer, r.text[:200])
                assert (w / "allegati/chat1/ciao.png").exists()   # l'originale resta
                for bad in ("..", "Documenti/../.ssh", ".ssh", "/etc", "progetti", "Documenti/.nascosta"):
                    assert not asyncio.run(box.execute("export_file", {"path": "allegati/chat1/ciao.png", "dest": bad})).ok, bad
                assert not asyncio.run(box.execute("export_file", {"path": "../../etc/passwd", "dest": "Documenti"})).ok
            finally:
                Path.home = old


def test_export_file_in_auto_senza_si_no_ma_voce_negata():
    """fix175: modalità auto = copia senza chiedere; con l'ingresso voce (deny_confirms) resta negata."""
    import asyncio
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox
    class UI:
        deny_confirms = False
        asked = 0
        async def confirm(self, t, det):
            self.asked += 1
            return not self.deny_confirms
    for voice in (False, True):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); w = home / "progetti"; (home / "Documenti").mkdir(); A.save(w, "ciao.png", b"PNG", "chat1")
            old = _home(home)
            try:
                ui = UI(); ui.deny_confirms = voice
                box = ToolBox(w, AgentIgnore(w), ui.confirm, snapshots=False)
                box.mode = "auto"
                asyncio.run(box.execute("export_file", {"path": "allegati/chat1/ciao.png", "dest": "Documenti"}))
                assert (home / "Documenti" / "ciao.png").exists() == (not voice), voice
                assert (ui.asked == 0) == (not voice), (voice, ui.asked)
            finally:
                Path.home = old


def test_cerca_e_scarica_solo_cartelle_utente():
    import asyncio
    from vabs import webui
    from tests.test_fix149 import make
    with tempfile.TemporaryDirectory() as h:
        home = Path(h); (home / "Documenti" / "sotto").mkdir(parents=True)
        (home / "Documenti" / "sotto" / "Ciao Mondo.png").write_bytes(b"PNGDATA"); (home / "Documenti" / "altro.txt").write_text("x")
        (home / ".ssh").mkdir(); (home / ".ssh" / "ciao").write_text("seg")
        old = _home(home)
        try:
            assert A.find_files("ciao png") == ["Documenti/sotto/Ciao Mondo.png"] and A.find_files("ciao") == ["Documenti/sotto/Ciao Mondo.png"]
            assert A.find_files("") == [] and A.find_files("seg") == []
            assert A.downloadable("Documenti/sotto/Ciao Mondo.png") and not A.downloadable("../.ssh/ciao") and not A.downloadable(".ssh/ciao")
            async def go():
                srv, _ = make(); srv.data = Path(h) / "data"; srv.data.mkdir()
                st, _, _ = await srv.handle(webui.Request("GET", "/api/download?p=Documenti/altro.txt", {"cookie": "vabs_s=" + srv.new_session()}, b""))
                assert st.startswith("403")   # non admin
            asyncio.run(go())
        finally:
            Path.home = old


def test_strumento_offer_file_evento_e_voce_negata():
    import asyncio
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox
    with tempfile.TemporaryDirectory() as h:
        home = Path(h); (home / "Documenti").mkdir(); (home / "Documenti" / "ciao.png").write_bytes(b"P")
        (home / "Documenti" / "ciao2.png").write_bytes(b"P")
        old = _home(home)
        try:
            box = ToolBox(home / "w", AgentIgnore(home), None, snapshots=False); sent = []
            box.offer = lambda rels, name, size: sent.append((rels, name, size)) or True
            r = asyncio.run(box.execute("offer_file", {"query": "ciao"}))
            assert "Documenti/ciao.png" in r.text and not sent   # più risultati: prima si sceglie
            r = asyncio.run(box.execute("offer_file", {"path": "Documenti/ciao.png"}))
            assert r.ok and sent == [(["Documenti/ciao.png"], "ciao.png", 1)]
            box.offer = lambda *a: False   # ingresso voce
            assert not asyncio.run(box.execute("offer_file", {"path": "Documenti/ciao.png"})).ok
            assert not asyncio.run(box.execute("offer_file", {"path": "../.ssh/x"})).ok
        finally:
            Path.home = old


def test_piu_file_o_file_grande_diventano_zip():
    import io, zipfile
    with tempfile.TemporaryDirectory() as h:
        home = Path(h); (home / "Documenti").mkdir()
        (home / "Documenti" / "a.txt").write_text("AAA"); (home / "Documenti" / "b.txt").write_text("BBB")
        (home / "Documenti" / "grande.bin").write_bytes(b"0" * 2048)
        old = _home(home)
        try:
            ok, name, data = A.build_download(["Documenti/a.txt"])
            assert ok and name == "a.txt" and data == b"AAA"            # uno solo e piccolo: il file
            ok, name, data = A.build_download(["Documenti/a.txt", "Documenti/b.txt"])
            assert ok and name == "vabs-2-file.zip" and sorted(zipfile.ZipFile(io.BytesIO(data)).namelist()) == ["a.txt", "b.txt"]
            A.MAX_DOWNLOAD = 1024                                        # «oltre 50 MB» simulato
            ok, name, data = A.build_download(["Documenti/grande.bin"])
            assert ok and name == "grande.zip" and zipfile.ZipFile(io.BytesIO(data)).read("grande.bin") == b"0" * 2048
            assert not A.build_download(["Documenti/a.txt", ".ssh/x"])[0] and not A.build_download([])[0]
            A.ZIP_LIMIT = 10
            assert not A.build_download(["Documenti/a.txt", "Documenti/b.txt"])[0]   # pacchetto troppo grande
        finally:
            Path.home = old; A.MAX_DOWNLOAD = 50 * 1024 * 1024; A.ZIP_LIMIT = 200 * 1024 * 1024


def test_cervello_claude_ha_offri_e_copia():
    from vabs import mcp_server
    names = {t["name"] for t in mcp_server.TOOLS}
    assert {"offri_file", "copia_file"} <= names
    src = (Path(__file__).resolve().parent.parent / "vabs/core.py").read_text()
    assert 'req.get("kind") == "file_tool"' in src and "offer_file" in src and "export_file" in src
    team = mcp_server.Team.__init__ and mcp_server.Team
    assert hasattr(team, "offri_file") and hasattr(team, "copia_file")


def test_voce_niente_si_no_e_nota_all_agente():
    from vabs import webui
    assert "VOCALE" in webui.VOICE_NOTE and "a voce non puoi fare" in webui.VOICE_NOTE
    src = (Path(__file__).resolve().parent.parent / "vabs/webui.py").read_text()
    assert "text += VOICE_NOTE" in src and "a voce non posso fare questo tipo di richieste" in src
    h = (Path(__file__).resolve().parent.parent / "vabs/web_static/index.html").read_text()
    assert 'case "download"' in h and "VabsNative.saveBegin" in h
    j = (Path(__file__).resolve().parent.parent / "android/src/it/vabs/app/MainActivity.java").read_text()
    assert "saveBegin" in j and "saveChunk" in j and "MediaStore.Downloads" in j and "trusted()" in j.split("private synchronized boolean saveBegin")[1][:150]


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix173: {ok}/{len(ts)} OK")
