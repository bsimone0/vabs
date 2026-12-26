"""fix255: cambio cartella dall'app (solo cartelle autorizzate) e filtro segreti sulle letture parziali.

Esegui: python -m tests.test_fix255
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

from vabs import oscompat, undo, verify, web_folders, webui
from vabs.agentignore import AgentIgnore
from vabs.commands import CmdResult, Commands
from vabs.sanitizer import Sanitizer
from vabs.tools import ToolBox

S1 = "Zebra-Quokka-77"


def _san() -> Sanitizer:
    return Sanitizer(env_files=[])


def _dirs(t: str) -> tuple[Path, Path, Path]:
    d = Path(t).resolve()
    base, other, data = d / "progetti", d / "altro", d / "dati"
    for p in (base / "sito", base / ".git", other / "sub", data):
        p.mkdir(parents=True)
    return base, other, data


def test_cartelle_consentite():
    with tempfile.TemporaryDirectory() as t:
        base, other, data = _dirs(t)

        def ok(p):
            return not web_folders.check(p, base, data)[1]
        assert ok(base) and ok("sito") and ok(base / "sito")
        for bad in (other, "../altro", "..", "/", "/etc", "~", "~/.ssh", ".git", "manca", data, web_folders.APP_HOME):
            assert not ok(bad), bad
        (base / "furbo").symlink_to(other)                                    # un link dentro ~/progetti non fa uscire
        assert not ok("furbo") and other not in web_folders.choices(base, data)
        out: list[str] = []
        assert web_folders.cli(data, ["aggiungi", str(other)], out.append) == 0
        assert ok(other) and ok(other / "sub")
        assert os.name == "nt" or (data / "web_folders.json").stat().st_mode & 0o077 == 0
        assert web_folders.choices(base, data) == [base, other, base / "sito"]
        for bad in ("/", "/etc", str(Path.home()), str(web_folders.APP_HOME), str(web_folders.APP_HOME / "vabs"), str(data), str(Path(t).resolve())):
            assert web_folders.cli(data, ["aggiungi", bad], out.append) == 1, bad
        (other / "sub").rmdir()
        other.rmdir()
        other.symlink_to("/etc")                                              # sostituita da un link: non vale più
        assert not ok(other) and not ok(other / "ssl")
        other.unlink()
        other.mkdir()
        assert web_folders.cli(data, ["togli", str(other)], out.append) == 0 and not ok(other)
        (data / "web_folders.json").write_text("rotto")
        assert ok(base) and not ok(other)


def _server(base: Path, data: Path):
    moves: list[Path] = []
    agent = SimpleNamespace(cwd=base, session=None, transcript=[], kind="code")

    def change_dir(new):
        agent.cwd = Path(new).resolve()
        moves.append(agent.cwd)
        return agent.cwd
    agent.change_dir = change_dir
    cmds = Commands.__new__(Commands)
    cmds.agent, cmds.workdir, cmds.follow = agent, base, None
    hub = webui.Hub()
    srv = webui.WebServer.__new__(webui.WebServer)
    srv.data, srv.base, srv.agent, srv.commands, srv.hub, srv.bg = data, base, agent, cmds, hub, None
    srv.redact, srv.router, srv.toolbox = (lambda s: s), None, None
    cmds.follow = srv.may_go
    return srv, agent, cmds, moves


def test_comando_cartella_dall_app():
    async def go():
        with tempfile.TemporaryDirectory() as t:
            base, other, data = _dirs(t)
            srv, agent, _, moves = _server(base, data)
            srv.hub.push("user", text="vecchia")
            await srv._command("/cartella")
            assert webui.tilde(str(base / "sito")) in srv.hub.events[-1]["text"] and not moves   # su Windows i temporanei stanno nella home
            await srv._command(f"/cartella {other}")
            assert "non autorizzata" in srv.hub.events[-1]["text"] and not moves
            srv.bg = SimpleNamespace(running=lambda: [1])
            await srv._command("/cartella sito")
            assert "background" in srv.hub.events[-1]["text"] and not moves
            srv.bg = None
            await srv._command("/cartella sito")
            assert moves == [base / "sito"] and not any(e.get("text") == "vecchia" for e in srv.hub.events)
            await srv._command("/cartella sito")                              # sempre relativo alla cartella del servizio
            assert "sei già" in srv.hub.events[-1]["text"]
            await srv._command(f"/cartella {base}")
            assert moves[-1] == base
    asyncio.run(go())


def test_percorsi_leggibili():
    assert webui.tilde("a /home/u/progetti e /home/u", "/home/u") == "a ~/progetti e ~"
    hub = webui.Hub()
    webui.WebUI(hub, _san().redact).notice(f"Write {Path.home()}/progetti/a.txt")
    assert "Write ~" in hub.events[-1]["text"] and "REDACTED" not in hub.events[-1]["text"], hub.events[-1]
    with tempfile.TemporaryDirectory() as t:                                  # V.A.B.S: il motivo vero, non «autorizzala dal PC»
        base, other, data = _dirs(t)
        assert "V.A.B.S" in web_folders.check(web_folders.APP_HOME, base, data)[1]
        assert "non autorizzata" in web_folders.check(other, base, data)[1]
    assert webui.tilde("/home/u2/x /home/u-b", "/home/u") == "/home/u2/x /home/u-b" and webui.tilde("/x", "/") == "/x"


def test_riprendere_segue_la_cartella_solo_se_autorizzata():
    async def go():
        with tempfile.TemporaryDirectory() as t:
            base, other, data = _dirs(t)
            srv, agent, cmds, moves = _server(base, data)
            where = {"a": base / "sito", "b": other}
            cmds.store = SimpleNamespace(live_pid=lambda i: 1 if i == "viva" else 0, load=lambda i, kind=None: (
                SimpleNamespace(id=i, cwd=str(where.get(i, base / "sito")), title=i, messages=1), [], ""))
            agent.restore = lambda *a: None
            r = await cmds._c_resume("viva")
            assert "attiva" in r.text and not moves                           # non ripresa → non ci si sposta
            r = await cmds._c_resume("a")
            assert moves == [base / "sito"] and "✓ cartella di lavoro" in r.text and cmds.workdir == base / "sito"
            r = await cmds._c_resume("b")
            assert len(moves) == 1 and "⚠" in r.text
            cmds.follow = None                                                # nel terminale resta com'era
            cmds.workdir = base
            assert "⚠" in (await cmds._c_resume("a")).text and len(moves) == 1
    asyncio.run(go())


def _box(work: Path, san: Sanitizer) -> ToolBox:
    async def yes(*_a):
        return True
    return ToolBox(work, AgentIgnore(work), yes, router=SimpleNamespace(san=san))


def test_letture_parziali_senza_segreti():
    async def go():
        with tempfile.TemporaryDirectory() as t:
            work, san = Path(t).resolve(), _san()
            (work / "c.yml").write_text(f"porta: 1\npassword: |\n  riga-uno-abc\n  {S1}\nfine: 2\n")
            pem = "\n".join(["-----BEGIN PRIVATE KEY-----", "MIIEvQIBADANBgkq", "hkiG9w0BAQEFAASC", "-----END PRIVATE KEY-----"])
            (work / "k.txt").write_text("prima\n" + pem + "\ndopo\n")
            box = _box(work, san)
            r = (await box._t_read_file("c.yml", 4, 5)).text
            assert S1 not in r and "fine: 2" in r, r
            assert S1 in san.restore(r)                                       # le modifiche del modello ritrovano il valore vero
            r = (await box._t_read_file("k.txt", 3, 5)).text
            assert "MIIEvQ" not in r and "hkiG9w" not in r
            assert "dopo" in (await box._t_read_file("k.txt", 6, 6)).text  # numeri di riga invariati
            r = (await box._t_grep("Zebra|fine|hkiG9")).text
            assert S1 not in r and "hkiG9w" not in r and "c.yml:5: fine: 2" in r, r
            box.router = None                                                 # senza filtro (test, avvio) come prima
            assert S1 in (await box._t_read_file("c.yml", 4, 5)).text
    asyncio.run(go())


def test_fix257_comandi_che_mostrano_un_pezzo_di_file():
    async def go():
        with tempfile.TemporaryDirectory() as t:
            work, san = Path(t).resolve(), _san()
            (work / "sub").mkdir()
            text = f"porta: 1\npassword: |\n  riga-uno-abc\n  {S1}\nfine: 2\n"
            (work / "c.yml").write_text(text)
            (work / "sub" / "d.yml").write_text(text)
            (work / "corto.yml").write_text("password: |\n  abcdef\naltro: abcdefg\n")
            box = _box(work, san)
            for cmd in ("sed -n '4,5p' c.yml", "tail -n 2 c.yml", "tail -2 < c.yml", "cd sub && tail -n 2 d.yml", "tail -n 2 *.yml",
                        "cat -n c.yml | tail -2", "head -4 c.yml | tail -1; echo 'fine: 2'", "tail -n 2 'c.yml'\necho ok"):
                r = box._hide_file_lines(cmd, subprocess.run([oscompat.find_bash() or "bash", "-c", cmd], cwd=work, capture_output=True, text=True).stdout)
                assert S1 not in r and "fine: 2" in r, (cmd, r)
                assert S1 in san.restore(r)
            r = box._hide_file_lines("tail -2 corto.yml", "  abcdef\naltro: abcdefg")
            assert r.endswith("altro: abcdefg") and "  abcdef\n" not in r, r      # un valore corto non rovina le altre righe
            assert box._hide_file_lines("echo 'x", "x") == "x" and box._hide_file_lines("ls [", "a") == "a"
            r = (await box._t_run_bash("tail -n 2 c.yml")).text               # il percorso vero, gabbia compresa
            assert S1 not in r and "fine: 2" in r, r
    asyncio.run(go())


def test_diff_ai_revisori_filtrato_per_intero():
    with tempfile.TemporaryDirectory() as t:
        d, old = Path(t).resolve(), undo.data_dir
        undo.data_dir = lambda: d / "dati"
        work = d / "w"
        work.mkdir()
        try:
            corpo = "\n".join(f"  riga{i} abcdef" for i in range(20))
            (work / "c.yml").write_text(f"password: |\n{corpo}\n  prima-segreta\n")
            (work / "u.txt").write_text("uguale\n")
            undo.begin_turn(work, "x")
            undo.snapshot(work, "edit")
            (work / "c.yml").write_text(f"password: |\n{corpo}\n  {S1}\n")
            r = verify._diff(work, ["c.yml", "u.txt"], _san().redact)
            assert "+++ b/c.yml" in r and "@@" in r and S1 not in r and "prima-segreta" not in r and "u.txt" not in r, r
            assert S1 in verify._diff(work, ["c.yml"])
        finally:
            undo.data_dir = old


def test_pagina_e_traduzioni():
    from vabs.i18n_web import catalog
    html = (Path(webui.__file__).parent / "web_static" / "index.html").read_text(encoding="utf-8")
    k = "Questa chat è di un'altra cartella: V.A.B.S si sposta lì. Riprenderla?"
    assert k in html and all(k in catalog(x) for x in ("es", "fr", "de", "pt"))
    assert "/cartella" in [c.split()[0] for c, _ in webui.web_rows()]
    assert isinstance(CmdResult(["x"]).text, str) and os.path.isdir(web_folders.APP_HOME)


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix255: {ok}/{len(ts)} OK")
