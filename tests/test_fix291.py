"""fix291 — «Rigenera» anche dopo i comandi rimasti nella gabbia, le note e i lavori programmati: prima chiede, rimette com'era, poi rifà.
Metà delle prove sono i casi in cui NON si deve offrire. Niente rete, modelli e Claude finti; gabbia, istantanee e note vere."""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
import traceback
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests.test_step11 import env, run
from tests.test_fix288 import _log, _spy, _turn, _web
from vabs import core, i18n_en, i18n_web, i18n_world, languages, notes, osservice, redo, safety, sandbox, scheduler, undo

HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
GABBIA = sys.platform.startswith("linux") and sandbox.available() and undo.enabled()   # altrove un comando resta com'era: niente Rigenera


def bash(cmd, **k): return {"calls": [{"id": "1", "name": "run_bash", "arguments": {"command": cmd, **k}}]}
def usa(tool, /, **k): return {"calls": [{"id": "1", "name": tool, "arguments": k}]}


@contextlib.contextmanager
def casa(kind="code"):
    """L'app con strumenti, note e lavori programmati veri in cartelle usa e getta; di finto ci sono i modelli e systemd."""
    os.chdir(ROOT)   # la cartella dell'app di prima non c'è più
    with env() as e:
        calls = []; unita = [e.root / "units" / f"vabs-{{}}.{x}" for x in ("service", "timer")]   # Mac e Windows: stessi due file finti, mai launchd o schtasks veri
        def accendi(nome, *a, **k):
            for p in unita: p.parent.mkdir(exist_ok=True); Path(str(p).format(nome)).write_text("x")
            return True, "finto"
        def spegni(nome, *a, **k):
            calls.append(("disable", "--now", f"vabs-{nome}.timer")); [Path(str(p).format(nome)).unlink(missing_ok=True) for p in unita]; return True
        with mock.patch.dict(os.environ, {"VABS_NOTES": str(e.root / "vault"), "VABS_MEMORY": ""}), \
             mock.patch.object(scheduler, "UNIT_DIR", e.root / "units"), mock.patch.object(scheduler, "_systemctl", lambda *a: (calls.append(a) or (True, ""))), \
             mock.patch.object(osservice, "install", accendi), mock.patch.object(osservice, "remove", spegni):
            w = _spy(_web(e)); w.calls, w.root = calls, e.root
            w.ui.harmless = lambda cmd: w.tb._planned("run_bash", {"command": cmd})
            real = w.ag.router.stream; w.ag.router.stream = lambda *a, temperature=None, **k: real(*a, **k)
            run(w.kind(kind)); w.ag.core = None
            yield w


async def _si(w, coro):
    """Risponde Sì a ogni domanda, come farebbe la pagina."""
    t = asyncio.ensure_future(coro)
    while not t.done():
        await asyncio.sleep(0.01)
        for cid in list(w.ui.pending): w.ui.answer(cid, True)
    return await t


async def fai(w, *passi, text="fai quel lavoro nella cartella", **k):
    w.ag.router.scripts = [*passi]
    return await _si(w, _turn(w, text=text, **k))


async def rifai(w, *passi, files=True):
    w.ag.router.scripts = [*passi]
    return await _si(w, _turn(w, redo=True, **({"files": True} if files else {})))


def foto(d: Path) -> dict:
    """Tutto ciò che c'è nella cartella: contenuto e permessi."""
    return {p.relative_to(d).as_posix(): (stat.S_IMODE(p.lstat().st_mode), None if p.is_dir() and not p.is_symlink() else os.readlink(p) if p.is_symlink() else p.read_bytes())
            for p in sorted(d.rglob("*")) if stat.S_ISREG(p.lstat().st_mode) or p.is_dir() or p.is_symlink()}


# ---------------------------------------------------------------- comandi (B4)
def test_dopo_un_comando_nella_gabbia():
    """Il caso che prima restava fuori: chiede, rimette tutto com'era (anche i file tolti e i permessi), rifà; se la nuova non arriva torna la vecchia."""
    if not GABBIA: return
    with casa() as w:
        d = Path(w.ag.cwd); (d / "a.txt").write_text("zero"); (d / "via.txt").write_text("resto"); (d / "sub").mkdir(); (d / "sub/x").write_text("x"); (d / "vuota").mkdir()
        (d / "node_modules").mkdir(); (d / "node_modules/m.js").write_text("mio"); (d / "avvia.sh").write_text("echo"); prima = foto(d)
        lavoro = "mkdir -p src/dentro && printf due > src/dentro/b.txt && printf uno > a.txt && rm via.txt && rm -r sub && chmod +x avvia.sh && ln -s a.txt link && touch node_non && mv node_non c.txt"
        async def go():
            await fai(w, bash(lavoro), {"text": "fatto"}); dopo = foto(d)
            assert w.ag.redo_ok and w.ag.redo_turn and _log(w)[-1][0] == "can_redo", (w.ui.acted, w.ui.open, w.ui.backs)
            s, r = await rifai(w, files=False); assert s == 200 and len(r["ask"]) == 6 and r["more"] == 1 and "a.txt" in r["ask"] and foto(d) == dopo   # prima lo chiede
            visto = []; real = w.tb.execute
            async def execute(name, args, *a, **k): visto.append(foto(d)); return await real(name, args, *a, **k)
            with mock.patch.object(w.tb, "execute", execute):
                assert (await rifai(w, bash("printf tre > a.txt"), {"text": "rifatto"}))[0] == 202
            assert visto == [prima], {k for k in visto[0].keys() | prima.keys() if visto[0].get(k) != prima.get(k)}
            assert (d / "a.txt").read_text() == "tre" and w.ag.last_reply == "rifatto" and w.ag.redo_ok
            ora = foto(d); assert (await rifai(w))[0] == 202 and foto(d) == ora and w.ag.last_reply == "rifatto" and w.ag.redo_ok                    # la nuova non arriva
            (d / "a.txt").write_text("mio"); assert (await rifai(w))[0] == 409 and (d / "a.txt").read_text() == "mio"                                # l'ho cambiato io
        run(go())


def test_comando_che_non_cambia_niente():
    """Un calcolo, o i test di un progetto che non lasciano file: si rifà senza domande."""
    if not GABBIA: return
    with casa() as w:
        async def go():
            await fai(w, bash("python3 -c 'print(6*7)'"), {"text": "42"}); assert w.ag.redo_ok
            s, r = await rifai(w, {"text": "quarantadue"}, files=False); assert s == 202 and w.ag.last_reply == "quarantadue"
            await fai(w, bash("mkdir -p nuova/sotto"), usa("write_file", path="nuova/sotto/a.txt", content="x"), {"text": "fatto"}); assert w.ag.redo_ok   # vuota solo per un momento
            assert (await rifai(w, {"text": "niente file"}))[0] == 202 and not (Path(w.ag.cwd) / "nuova").exists()
        run(go())


def test_comandi_che_no():
    """Qualcosa che le istantanee non rimettono: niente pulsante, e nemmeno chiedendolo a mano."""
    if not GABBIA: return
    casi = {
        "cartella esclusa": "echo x > node_modules/m.js", "file ignorato": "echo x > diario.log", "ignorato nuovo": "echo x > nuovo.log", "ignorato tolto": "rm diario.log",
        "file di segreti": "echo A=1 > .env.prova", "non più ignorato": ": > .gitignore", "cache di python": "echo 'import m' > n.py; echo > m.py; python3 n.py",
        "cartella vuota nuova": "mkdir vuota", "cartella vuota riempita": "echo x > attesa/a.txt", "cartella vuota tolta": "rmdir attesa",
        "permessi che git non tiene": "chmod 600 a.txt", "file già riservato": "echo x > riservato.txt", "due nomi per un file": "ln a.txt b.txt", "coda": "mkfifo coda",
        "database": "echo x > dati.db", "database senza nome": "printf 'SQLite format 3\\0abc' > dati", "fine riga convertita": "printf 'x\\r\\n' > testo.crlf",
        "git": "git init -q nuovo && touch nuovo/a", "git che salva": "git add -A; git -c user.name=t -c user.email=t@t commit -qm uno", "progetto dentro il progetto": "echo x > altro/file.txt",
    }
    for nome, cmd in casi.items():
        with casa() as w:
            d = Path(w.ag.cwd); (d / ".gitignore").write_text("*.log\n"); (d / ".gitattributes").write_text("*.crlf text eol=lf\n"); (d / "a.txt").write_text("zero")
            (d / "diario.log").write_text("caro diario"); (d / "node_modules").mkdir(); (d / "node_modules/m.js").write_text("mio"); (d / "attesa").mkdir()
            (d / "riservato.txt").write_text("r"); (d / "riservato.txt").chmod(0o600); (d / "testo.crlf").write_bytes(b"a\r\n")
            for r in (d, d / "altro"):
                r.mkdir(exist_ok=True); subprocess.run(["git", "init", "-q", str(r)], check=True, capture_output=True)
            (d / "altro/file.txt").write_text("suo"); subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(d / "altro"), "commit", "-qm", "uno", "--allow-empty"], check=True)
            async def go():
                await fai(w, bash(cmd), {"text": "fatto"}); assert not w.ag.redo_ok and _log(w)[-1][0] != "can_redo", nome
                ora = foto(d); assert (await rifai(w))[0] == 409 and foto(d) == ora, nome
                (d / "coda").unlink(missing_ok=True); shutil.rmtree(d / "nuovo", ignore_errors=True); await fai(w, bash("echo x > pulito.txt"), {"text": "fatto"}); assert w.ag.redo_ok, nome   # la volta dopo, con un comando a posto, sì
            run(go())


def test_comandi_fuori_dalla_gabbia_o_con_la_rete():
    """Conta come ha girato: sul sistema vero, con la rete, con git, senza gabbia, su un altro sistema."""
    d = Path(tempfile.mkdtemp())
    def ok(cmd, **k):
        r = safety.classify_command(cmd, "normal", d); [setattr(r, a, v) for a, v in k.items()]
        return sandbox.sealed(cmd, r, d)
    try:
        assert ok("echo x > a") == GABBIA
        assert not ok("echo x > a", host=True) and not ok("echo x > a", net=True) and not ok("git add a") and not ok("ls; FOO=1 git stash")
        for cmd in ("sudo touch /etc/x", "curl -o x https://example.org", "pip install x", "git push", "git status"): assert not ok(cmd), cmd
        with mock.patch.object(sandbox, "available", lambda: False): assert not ok("echo x > a")
        with mock.patch.object(sys, "platform", "darwin"): assert not ok("echo x > a")                      # lì chi si stacca sopravvive
        with mock.patch.dict(os.environ, {"VABS_SANDBOX_NET": "on"}): assert not ok("echo x > a")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_servizi_del_pc():
    """La rete è chiusa, ma il socket di un database si apre anche in sola lettura: se ce n'è uno che si raggiunge non si sa che cosa è cambiato di là."""
    if not GABBIA: return
    fuori = Path(tempfile.mkdtemp())
    with casa() as w, contextlib.closing(socket.socket(socket.AF_UNIX)) as s, contextlib.closing(socket.socket(socket.AF_UNIX)) as t:
        d = Path(w.ag.cwd); r = safety.classify_command("echo x > a", "normal", d)
        s.bind(str(fuori / "s")); s.listen(); assert sandbox.sealed("echo x > a", r, d)                    # /tmp nella gabbia è un'altra
        with mock.patch.object(sandbox, "UNSEEN", ("/run", *(str(p) for p in {*Path("/tmp").iterdir(), *Path(tempfile.gettempdir()).iterdir()} - {fuori, *fuori.parents}))):
            assert not sandbox.sealed("echo x > a", r, d); (fuori / "s").chmod(0o400)
            assert sandbox.sealed("echo x > a", r, d) or os.geteuid() == 0                                 # c'è ma non si può usare
        run(fai(w, bash("echo x > a"), {"text": "fatto"})); assert w.ag.redo_ok
        t.bind(str(d / "db")); t.listen()
        run(fai(w, bash("echo y > a"), {"text": "fatto"})); assert not w.ag.redo_ok                        # il servizio lavora nella cartella
    shutil.rmtree(fuori, ignore_errors=True)


def test_sottofondo_e_comandi_fermati():
    if not GABBIA: return
    with casa() as w:
        d = Path(w.ag.cwd)
        async def go():
            await fai(w, bash("(setsid sh -c 'sleep 1; echo x > tardi' >/dev/null 2>&1 &) ; echo x > presto"), {"text": "fatto"}); assert w.ag.redo_ok
            time.sleep(1.5); assert not (d / "tardi").exists() and (await rifai(w, files=False))[1]["ask"] == ["presto"]     # finito il comando non resta nessuno
            await fai(w, bash("echo x > lento; sleep 9", timeout=1), {"text": "fatto"}); assert not w.ag.redo_ok
            await fai(w, bash("echo x > tanto; head -c 1500000 /dev/zero | tr '\\0' a"), {"text": "fatto"}); assert not w.ag.redo_ok
        run(go())


def test_due_richieste_nello_stesso_istante():
    """fix305: l'orologio di Windows va a scatti; con lo stesso id «Annulla» e «Rigenera» le prendevano per una sola."""
    if not undo.enabled(): return
    with casa() as w, mock.patch.object(undo.time, "time", lambda: 1000.0):
        d = Path(w.ag.cwd); a, b = undo.begin_turn(d, "una"), undo.begin_turn(d, "due")
        assert a != b and undo._turn_of(d) == (b, "due"), (a, b)


def test_istantanea_non_riuscita():
    """Cartella troppo grande, istantanee spente: non c'è niente da rimettere, nemmeno dopo una scrittura semplice (prima si offriva, e i file restavano)."""
    if not undo.enabled(): return
    scrive = usa("write_file", path="a.txt", content="uno")
    with casa() as w:
        d = Path(w.ag.cwd); (d / "a.txt").write_text("zero"); passi = [scrive, *([bash("echo x > b.txt")] if GABBIA else [])]
        async def go():
            for p in passi:
                with mock.patch.object(undo, "MAX_FILES", 0): await fai(w, p, {"text": "fatto"}); assert not w.ag.redo_ok, p
                with mock.patch.dict(os.environ, {"VABS_UNDO": "off"}): await fai(w, p, {"text": "fatto"}); assert not w.ag.redo_ok, p
                await fai(w, p, {"text": "fatto"}); assert w.ag.redo_ok, p
            if GABBIA:
                with mock.patch.object(undo, "LOOK_MAX", 1): await fai(w, bash("echo x > c.txt"), {"text": "fatto"}); assert not w.ag.redo_ok
                vero = undo.look; fat = lambda r: {k: (*v[:4], v[4] // 10**7 * 10**7) if len(v) > 1 else v for k, v in vero(r).items()}      # chiavetta FAT: ore arrotondate, un tocco può non vedersi
                with mock.patch.object(undo, "look", fat): await fai(w, bash("echo x > e.txt"), {"text": "fatto"}); assert not w.ag.redo_ok
            await fai(w, usa("write_file", path=".gitignore", content="*.tmp\n"), {"text": "fatto"}); assert not w.ag.redo_ok      # cambia che cosa si salva
            other = undo.begin_turn
            def altra(root, text): mine = other(root, text); other(root, "lavoro in background"); return mine
            with mock.patch.object(undo, "begin_turn", altra): await fai(w, scrive, {"text": "fatto"}); assert not w.ag.redo_ok      # di chi sono le modifiche?
        run(go())


def test_rifiutati_e_altri_strumenti():
    """Un comando rifiutato non ha fatto niente. Notifiche, telefono, schermo e copie fuori cartella non si disfano."""
    with casa() as w:
        async def go():
            w.ag.router.scripts = [bash("sudo true"), {"text": "come vuoi"}]; t = asyncio.ensure_future(_turn(w, text="fai una cosa da amministratore"))
            while not t.done():
                await asyncio.sleep(0.01); [w.ui.answer(c, False) for c in list(w.ui.pending)]
            await t; assert w.ag.redo_ok and not w.ag.redo_turn
            w.tb.notify = lambda *a, **k: "ok"
            for p in (usa("notify_me", text="ciao"), usa("phone_action", action="call", number="123"), usa("screen_control", action="screenshot"), usa("export_file", path="a", dest="Documenti"), bash("sudo -n true")):
                await fai(w, p, {"text": "fatto"}); assert not w.ag.redo_ok, p
        run(go())


# ---------------------------------------------------------------- note e lavori programmati (B5)
def _note(w): return sorted(p.name for p in (w.root / "vault").rglob("*.md") if p.parent != w.root / "vault")


def test_dopo_una_nota():
    with casa("chat") as w:
        d = Path(w.ag.cwd); v = d / "VABS.md"
        async def go():
            await fai(w, usa("remember", note="la gatta si chiama Zoe"), {"text": "segnato"}); assert w.ag.redo_ok and not w.ag.redo_turn
            vecchia, testo = _note(w), v.read_text(); assert len(vecchia) == 1
            await fai(w, usa("remember", note="mi piace il blu"), {"text": "segnato"}); assert len(_note(w)) == 2
            s, r = await rifai(w, files=False); assert s == 200 and r["notes"] == ["mi piace il blu"] and not r["ask"] and not r["jobs"] and "blu" in v.read_text()   # prima lo chiede
            assert (await rifai(w, usa("remember", note="colore: blu"), {"text": "risegnato"}))[0] == 202
            assert "mi piace il blu" not in v.read_text() and "- colore: blu" in v.read_text() and "Zoe" in v.read_text() and len(_note(w)) == 2 and vecchia[0] in _note(w)
            indice = next((w.root / "vault").glob("*.md")).read_text(); assert "piace" not in indice and "colore" in indice
            ora = {p: p.read_bytes() for p in [v, *(w.root / "vault").rglob("*.md")]}
            assert (await rifai(w))[0] == 202 and {p: p.read_bytes() for p in [v, *(w.root / "vault").rglob("*.md")]} == ora and w.ag.redo_ok                     # la nuova non arriva: tutto torna
            sid = w.ag.session.id; await w.kind("chat", new=True); assert not w.ag.redo_made; await w.srv._command("/resume " + sid)                              # anche dopo aver ripreso la chat
            assert (await rifai(w, files=False))[1]["notes"] == ["colore: blu"] and (await rifai(w, {"text": "niente note"}))[0] == 202
            assert v.read_text() == testo and _note(w) == vecchia
        run(go())


def test_prima_nota_di_una_cartella():
    """VABS.md l'ha creato quella risposta: va via anche lui."""
    with casa("chat") as w:
        async def go():
            await fai(w, usa("remember", note="uso le tabulazioni"), {"text": "segnato"}); assert (Path(w.ag.cwd) / "VABS.md").exists()
            await rifai(w, {"text": "ok"}); assert not (Path(w.ag.cwd) / "VABS.md").exists() and not _note(w)
        run(go())


def test_note_da_non_toccare():
    """C'era già, o l'utente l'ha corretta, eliminata, spostata: resta com'è e non si rifà."""
    with casa("chat") as w:
        v = Path(w.ag.cwd) / "VABS.md"
        async def go():
            await fai(w, usa("remember", note="mi piace il blu"), {"text": "segnato"})
            await fai(w, usa("remember", note="mi piace il blu"), {"text": "segnato"}); assert not w.ag.redo_ok                      # la riga in VABS.md c'era già
            for cambia in (lambda: notes.update_note(notes.note_id(f), "mi piace il rosso"), lambda: notes.delete_note(notes.note_id(f)),
                           lambda: v.write_text(v.read_text().replace("- prova", "- prova corretta a mano")), lambda: v.unlink()):
                prima = set((w.root / "vault").rglob("*.md")); await fai(w, usa("remember", note=f"prova {len(prima)} {time.time_ns()}"), {"text": "segnato"}); assert w.ag.redo_ok
                f = (set((w.root / "vault").rglob("*.md")) - prima).pop(); cambia()
                ora = {p: p.read_bytes() for p in Path(w.root).rglob("*.md")}
                for sicuro in (False, True):
                    s, r = await rifai(w, {"text": "no"}, files=sicuro); assert s == 409 and "nota" in r["error"] and {p: p.read_bytes() for p in Path(w.root).rglob("*.md")} == ora
                assert w.ag.last_reply == "segnato"
            await fai(w, text="ricordati che mi piace il giallo"); assert not w.ag.redo_ok                                          # la risposta è di V.A.B.S, non di un modello
        run(go())


NOTIZIE = dict(name="notizie", schedule="daily 09:00", prompt="riassumi le notizie")


def test_dopo_un_lavoro_programmato():
    with casa("chat") as w:
        st = scheduler.JobStore(w.tb.data); unita = lambda: sorted(p.name for p in (w.root / "units").glob("*"))
        async def go():
            st.add(scheduler.Job(name="mio", schedule="hourly", prompt="controlla", directory=str(w.ag.cwd)))
            await fai(w, usa("schedule_job", **NOTIZIE), usa("remember", note="le notizie alle nove"), {"text": "programmato"}); assert w.ag.redo_ok and len(unita()) == 2
            s, r = await rifai(w, files=False); assert s == 200 and r["jobs"] == ["notizie (daily 09:00)"] and r["notes"] == ["le notizie alle nove"] and st.get("notizie")
            w.calls.clear(); assert (await rifai(w, usa("schedule_job", **{**NOTIZIE, "schedule": "daily 08:00"}), {"text": "alle otto"}))[0] == 202
            assert ("disable", "--now", "vabs-job-notizie.timer") in w.calls and st.get("notizie").schedule == "daily 08:00" and st.names() == {"mio", "notizie"} and not _note(w)
            ora = st.get("notizie"); s, _ = await rifai(w, usa("schedule_job", **{**NOTIZIE, "schedule": "hourly"}), usa("remember", note="a metà"))   # si ferma dopo averne creati altri
            assert s == 202 and st.get("notizie") == ora and len(unita()) == 2 and not _note(w) and w.ag.last_reply == "alle otto" and (await rifai(w, files=False))[1]["jobs"]
            assert (await rifai(w, {"text": "niente lavori"}))[0] == 202 and st.names() == {"mio"} and not unita()
        run(go())


def test_lavori_da_non_toccare():
    """C'era già, l'utente l'ha cambiato, o è già partito almeno una volta."""
    with casa("chat") as w:
        st = scheduler.JobStore(w.tb.data)
        async def go():
            st.add(scheduler.Job(name="notizie", schedule="hourly", prompt="mio", directory=str(w.ag.cwd)))
            await fai(w, usa("schedule_job", **NOTIZIE), {"text": "programmato"}); assert not w.ag.redo_ok
            def spento(): j = st.get(nome); j.enabled = False; st.update(j)
            def partito(): (w.tb.data / "jobs").mkdir(exist_ok=True); (w.tb.data / "jobs" / f"{nome}.lock").open("w").close()
            for i, cambia in enumerate((spento, partito, lambda: st.remove(nome))):
                nome = f"lavoro-{i}"
                if cambia is partito: partito(); time.sleep(0.05)                                                                    # un lavoro di prima con lo stesso nome non conta
                await fai(w, usa("schedule_job", **{**NOTIZIE, "name": nome}), {"text": "programmato"}); assert w.ag.redo_ok
                cambia(); ora = st.all(); s, r = await rifai(w, {"text": "no"}); assert s == 409 and "lavoro" in r["error"] and st.all() == ora and w.ag.last_reply == "programmato"
        run(go())


def test_una_nota_che_non_torna_non_ferma_le_altre():
    """fix310: se rimettere una nota fallisce, le altre tornano lo stesso e l'errore si sa."""
    import tempfile
    from unittest import mock
    from vabs import notes, redo
    with tempfile.TemporaryDirectory() as t:
        v = Path(t) / "vault"; v.mkdir()
        (v / "occupata").write_text("un file dove servirebbe la cartella", encoding="utf-8")
        gone = [{"note": n, "bytes": b"testo", "line": False, "text": ""} for n in ("occupata/a.md", "b.md", "c.md")]
        with mock.patch.object(notes, "vault_dir", lambda *_a, **_k: v):
            try:
                redo.put(Path(t), Path(t), gone); raise SystemExit("doveva dirlo")
            except redo.BAD:
                pass
        assert (v / "b.md").read_bytes() == (v / "c.md").read_bytes() == b"testo"


def test_tutto_insieme():
    """File, comando, nota e lavoro nella stessa risposta; e se togliere qualcosa non riesce non si tocca niente."""
    if not GABBIA: return
    with casa() as w:
        d = Path(w.ag.cwd); (d / "a.txt").write_text("zero"); (d / "VABS.md").write_text("# Memoria di progetto (V.A.B.S)\n\n- regola vecchia\n"); prima = foto(d); st = scheduler.JobStore(w.tb.data)
        passi = usa("write_file", path="b.txt", content="b"), usa("remember", note="prima dei comandi"), bash("printf uno > a.txt"), usa("remember", note="dopo i comandi"), usa("schedule_job", **NOTIZIE)
        async def go():
            await fai(w, *passi, {"text": "fatto"}); assert w.ag.redo_ok; dopo = foto(d)
            r = (await rifai(w, files=False))[1]; assert set(r["ask"]) == {"a.txt", "b.txt", "VABS.md"} and len(r["notes"]) == 2 and len(r["jobs"]) == 1
            with mock.patch.object(scheduler, "uninstall", side_effect=OSError("niente")):
                s, r = await rifai(w, {"text": "no"}); assert s == 409 and foto(d) == dopo and len(_note(w)) == 3 and st.get("notizie") and w.ag.last_reply == "fatto"
            with mock.patch.object(undo, "_git", side_effect=lambda r, *a, _g=undo._git, **k: (_ for _ in ()).throw(RuntimeError("disco pieno")) if a[:1] == ("checkout",) else _g(r, *a, **k)):
                s, r = await rifai(w, {"text": "no"}); assert s == 409 and len(_note(w)) == 3 and st.get("notizie") and w.ag.last_reply == "fatto" and w.ag.redo_ok
            assert foto(d) == dopo and w.ag.transcript[-1] == ("assistant", "fatto")
            real = redo.same
            def cambia(*a): w.ag.redo_made = []; return real(*a)                                                                      # intanto un altro dispositivo ha cambiato chat
            with mock.patch.object(redo, "same", cambia): made = w.ag.redo_made; assert (await rifai(w))[0] == 409 and len(_note(w)) == 3; w.ag.redo_made = made
            assert (await rifai(w))[0] == 202 and foto(d) == dopo and len(_note(w)) == 3 and st.get("notizie") and w.ag.redo_ok        # la nuova non arriva
            assert (await rifai(w, {"text": "basta"}))[0] == 202
            assert {k: v for k, v in foto(d).items() if k != "VABS.md"} == {k: v for k, v in prima.items() if k != "VABS.md"} and (d / "VABS.md").read_text().split("\n- ")[1:] == ["regola vecchia\n"]
            assert not st.all() and len(_note(w)) == 1                                                                                # resta quella nata dalla riga vecchia
            await fai(w, usa("remember", note="prima dei comandi"), bash("printf uno > a.txt"), usa("remember", note="dopo i comandi"), {"text": "fatto"}); assert w.ag.redo_ok
            assert (await rifai(w, {"text": "basta"}))[0] == 202 and (d / "a.txt").read_text() == "zero" and "comandi" not in (d / "VABS.md").read_text()   # l'istantanea del comando ha già la prima riga
        run(go())


# ---------------------------------------------------------------- Claude
CLAUDE = textwrap.dedent(r'''
    import asyncio, json, os, subprocess, sys
    from pathlib import Path
    from vabs import mcp_server, oscompat
    a = sys.argv; os.environ["VABS_CORE_SOCK"] = sock = json.loads(a[a.index("--mcp-config") + 1])["mcpServers"]["vabs"]["env"]["VABS_CORE_SOCK"]
    def out(ev): sys.stdout.write(json.dumps(ev) + "\n"); sys.stdout.flush()
    team = mcp_server.Team(Path.cwd(), home=Path(os.environ["FAKE_HOME"]), data=Path(os.environ["FAKE_DATA"]))
    out({"type": "system", "subtype": "init", "session_id": "S1"})
    for line in sys.stdin:
        steps = json.loads(Path(os.environ["FAKE_PLAN"]).read_text())
        for i, (name, inp, how) in enumerate(steps):
            out({"type": "assistant", "message": {"id": f"m{i}", "model": "claude-sonnet", "content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}})
            if how == "senza permesso": continue
            ok = asyncio.run(oscompat.perm_request(sock, {"tool_name": name, "input": inp}, 60))
            if not ok.get("ok"): continue
            inp = ok.get("input") or inp
            if name == "Bash":
                p = subprocess.Popen(["bash", "-c", inp["command"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if how == "fermato": __import__("time").sleep(2); p.terminate()
                if how != "in sottofondo": p.wait()
            elif name == "Write": Path(inp["file_path"]).write_text(inp["content"])
            elif name.startswith("mcp__"): asyncio.run(getattr(team, name.split("__")[2])(**inp))
        out({"type": "result", "subtype": "success", "is_error": False, "result": "fatto da Claude" if steps else "", "num_turns": 1, "session_id": "S1"})
''')


@contextlib.contextmanager
def con_claude(kind="code"):
    with casa(kind) as w:
        f = w.root / "claude"; f.write_text(f"#!{sys.executable}\n" + CLAUDE); f.chmod(0o755); plan = w.root / "piano.json"; (w.root / "casa").mkdir()
        with mock.patch.dict(os.environ, {"FAKE_PLAN": str(plan), "FAKE_HOME": str(w.root / "casa"), "FAKE_DATA": str(w.tb.data)}):
            w.ag.core = c = core.ClaudeCore(w.ag.cwd, home=ROOT, log_path=w.root / "core.jsonl", binary=str(f), data=w.tb.data); c.attach(w.tb)
            def steps(*s): plan.write_text(json.dumps([(*x, "")[:3] for x in s]))
            async def claude(*s, **k): steps(*s); return await _si(w, _turn(w, **(k or {"text": "fai quel lavoro nella cartella"})))
            w.claude = claude
            try: yield w
            finally: c.reset()


def test_claude_comandi_e_file():
    """Il comando gira in un altro processo: come si disfa lo scrive il lanciatore della gabbia, a comando finito."""
    if not GABBIA: return
    with con_claude() as w:
        d = Path(w.ag.cwd); (d / "a.txt").write_text("zero"); (d / "node_modules").mkdir(); prima = foto(d); c = w.ag.core
        async def go():
            await w.claude(("Bash", {"command": "ls"})); assert w.ag.last_reply == "fatto da Claude" and w.ag.redo_ok and not w.ag.redo_turn, w.notes[-3:]
            await w.claude(("Bash", {"command": "mkdir s && echo x > s/b && echo uno > a.txt"}), ("Write", {"file_path": str(d / "c.txt"), "content": "c"}), ("Bash", {"command": "cat c.txt >> a.txt"}))
            assert w.ag.redo_ok and w.ag.redo_turn and (d / "a.txt").read_text() == "uno\nc", (w.ui.acted, w.ui.open, w.ui.backs)
            s, r = await w.claude(redo=True); assert s == 200 and set(r["ask"]) == {"a.txt", "c.txt", "s/b"}
            dopo = foto(d); await w.claude(redo=True, files=True); assert foto(d) == dopo and w.ag.last_reply == "fatto da Claude" and w.ag.redo_ok      # non ha risposto: tutto torna
            s, _ = await w.claude(("Bash", {"command": "ls"}), redo=True, files=True); assert s == 202 and foto(d) == prima
            for no in (("Bash", {"command": "echo x > node_modules/m.js"}), ("Bash", {"command": "sleep 3; echo x > tardi"}, "in sottofondo"), ("Bash", {"command": "echo x > a.txt; sleep 20"}, "fermato"),
                       ("Bash", {"command": "echo x > a.txt"}, "senza permesso"), ("Bash", {"command": "git init -q g; rm -rf g"}), ("Write", {"file_path": str(d / "node_modules/z.js"), "content": "z"}),
                       ("mcp__vabs__delega", {"compito": "x"}, "senza permesso"), ("Task", {"prompt": "x"}, "senza permesso")):
                await w.claude(("Bash", {"command": "echo y > pulito.txt"}), no); assert not w.ag.redo_ok, no
            await w.claude(("Bash", {"command": "cat .env"})); assert w.ag.redo_ok and not w.ag.redo_turn                                             # negato: non ha fatto niente
            await asyncio.sleep(2); await w.claude(("Bash", {"command": "true > a.txt"})); assert w.ag.redo_ok
            assert not c.done and not list(undo.undo_base().glob("esito-*"))                                                                          # niente fogli dimenticati
        run(go())


def test_claude_note_e_lavori():
    if os.name == "nt": return   # il finto claude è uno script
    with con_claude("chat") as w:
        v = Path(w.ag.cwd) / "VABS.md"; nota = lambda t: ("mcp__vabs__ricorda", {"nota": t})
        async def go():
            await w.claude(nota("mi piace il blu"), ("mcp__vabs__programma_lavoro", NOTIZIE)); assert w.ag.redo_ok, (w.ui.acted, w.ui.open, w.notes[-3:])
            r = (await w.claude(redo=True))[1]; assert r["notes"] == ["mi piace il blu"] and r["jobs"] == ["notizie (daily 09:00)"] and "blu" in v.read_text()
            assert (await w.claude(nota("colore: blu"), redo=True, files=True))[0] == 202 and "piace" not in v.read_text() and len(_note(w)) == 1 and not scheduler.JobStore(w.tb.data).all() and w.ag.redo_ok
            await w.claude(nota("colore: blu")); assert not w.ag.redo_ok                                                                              # c'era già
            await w.claude(("mcp__vabs__ricorda", {"nota": "persa per strada"}, "senza permesso")); assert not w.ag.redo_ok                           # non si sa com'è finita
        run(go())


# ---------------------------------------------------------------- la verifica automatica e la pagina
def test_correzione_automatica():
    """Dopo una verifica fallita corregge Claude: se fa qualcosa che non si disfa, il pulsante già deciso va tolto."""
    if not undo.enabled(): return
    with casa() as w:
        async def go():
            async def verifica(testo): w.ui.used("notify_me", {})
            w.ag.verify_on = True
            for fa, atteso in ((verifica, False), (lambda t: asyncio.sleep(0), True)):
                with mock.patch.object(w.ag, "_verify_turn", fa): await fai(w, usa("write_file", path="a.txt", content="x"), {"text": "fatto"})
                assert w.ag.redo_ok is atteso and (_log(w)[-1][0] == "can_redo") is atteso and w.st.load(w.ag.session.id)[0].extra["redo"] is atteso
        run(go())


def test_solo_nell_app():
    """Altrove «Rigenera» non c'è: non si perde tempo a guardare la cartella a ogni comando."""
    from vabs import agent
    with casa() as w:
        assert w.tb.track
        tb = type(w.tb)(w.tb.root, w.tb.guard, w.ui.confirm, data=w.tb.data); agent.Agent(w.ag.router, tb, agent.UI(), w.tb.root); assert not tb.track
        with mock.patch.object(undo, "look", side_effect=AssertionError): assert not GABBIA or run(tb.execute("run_bash", {"command": "echo x > a"})).ok


def test_pagina_e_traduzioni():
    node = shutil.which("node")
    if node:
        riga = next(x for x in HTML.split("\n") if x.startswith("const redoAsk = "))
        js = "const T = s => s;" + riga + "\nconsole.log(JSON.stringify([redoAsk({ask:['a','b'],more:2}), redoAsk({ask:[],more:0,notes:['blu'],jobs:['n (hourly)']}), redoAsk({ask:['a'],more:0,notes:[],jobs:['n']})]))"
        a, b, c = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=30, check=True).stdout)
        assert a == "Rimetto com'erano questi file e rifaccio la risposta? a, b + 2"
        assert b == "Prima di rifare la risposta tolgo ciò che aveva creato. Va bene? Note: «blu» · Lavori programmati: n (hourly)", b
        assert c.endswith("Va bene? Lavori programmati: n · File che tornano com'erano: a"), c
    cat = [i18n_en.WEB, i18n_web.ES, i18n_web.FR, i18n_web.DE, i18n_web.PT, *i18n_world.CATALOGS.values()]
    for s in ("Prima di rifare la risposta tolgo ciò che aveva creato. Va bene?", "File che tornano com'erano", "Note", "Lavori programmati", redo.GONE):
        assert all(c.get(s) and c[s] != s or s == "Note" for c in cat), s
        assert s not in i18n_world.CATALOGS["ar"] or languages.check(s, i18n_world.CATALOGS["ar"][s])
    assert redo.GONE in i18n_en.EN and "la nota o il lavoro programmato di prima non è tornato: {0}" in i18n_en.EN


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]
    good = 0
    for t in tests:
        try:
            t(); good += 1; print("ok  ", t.__name__)
        except Exception as e:  # noqa: BLE001
            print("FAIL", t.__name__, type(e).__name__, str(e)[:600]); traceback.print_exc(limit=-3)
    print(f"test_fix291: {good}/{len(tests)}")
    sys.exit(0 if good == len(tests) else 1)
