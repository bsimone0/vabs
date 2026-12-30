"""fix293 — Il servizio che si riavvia da sé prova il codice nuovo con una copia dei dati, senza segreti e cancellata sempre; chi ragiona a lungo non è
scartato dalla ricerca dei modelli; la prova sui tempi di test_fix135 guarda il minimo. Niente rete: fornitori finti su 127.0.0.1."""
from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests import posix_mode, salta_su_windows, solo_linux
from tests.test_fix135 import _cresce_col_testo
from tests import test_fix278 as F
from vabs import chatgpt, collegamenti, devices, oscompat, permits, provider_terms, providers, push, renew, roles, selfimprove as M, sessions, websession
from vabs.i18n_en import EN

SEGRETO = "sk-proj-" + "Zx9kQ7" * 8
PASSWORD = "pass" + "word = Zq8rT2vLm9Kp4w"


# ------------------------------------------------------------------ B9: la prova coi dati
@contextlib.contextmanager
def _casa():
    """Programma e dati finti, cartella temporanea propria: niente dell'utente."""
    with tempfile.TemporaryDirectory() as t:
        h, d, tmp = Path(t) / "programma", Path(t) / "dati" / "vabs", Path(t) / "tmp"
        for x in (h, d, tmp): x.mkdir(parents=True)
        with mock.patch.dict(os.environ, XDG_DATA_HOME=str(d.parent), LOCALAPPDATA=str(d.parent), TMPDIR=str(tmp)), mock.patch.object(tempfile, "tempdir", str(tmp)):
            yield h, d, tmp


def _chat(d: Path, testo: str, chiusa: bool = False, quando: float = 0, cwd: Path | None = None) -> str:
    st = sessions.SessionStore(d); m = st.new(cwd or Path.home(), title="titolo " + testo)
    st.save(m, [{"role": "user", "content": testo}, {"role": "assistant", "content": "ecco", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "x", "arguments": json.dumps({"password": SEGRETO})}}]}, {"role": "tool", "tool_call_id": "c1", "content": "fatto"}])
    st.transcript_add(m.id, "user", testo); st.transcript_add(m.id, "assistant", "ecco")
    if chiusa: assert st.archive(m.id)
    if quando: os.utime(d / f"sessions/{m.id}.meta", (quando, quando))
    return m.id


def _tutto(d: Path) -> str:
    """Ogni testo della cartella, anche dentro gli zip."""
    out = []
    for p in sorted(x for x in d.rglob("*") if x.is_file()):
        if p.suffix == ".zip":
            with zipfile.ZipFile(p) as z: out += [z.read(n).decode("utf-8") for n in z.namelist()]
        else: out.append(p.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(out)


PRIVATI = {"web_token", "vault.json", ".env", "nuovo_file_di_domani.json", websession.FILE, websession.PAIR, websession.SECRET, devices.FILE, roles.FILE, chatgpt.FILE, collegamenti.FILE, provider_terms.FILE,
           "push.json", "jobs.json", "watch.json", "funnel.json", "free_attestations.json", "wake.pid", "desktop.json"}


def test_copia_senza_segreti():
    assert not PRIVATI & set(renew.COPY) and permits.FILE in renew.COPY
    with _casa() as (h, d, tmp):
        for n in PRIVATI: (d / n).write_text(json.dumps({"x": SEGRETO}))
        for n in ("undo", "backups", "guest/a", "vosk"): (d / n).mkdir(parents=True); (d / n / "x.json").write_text(SEGRETO)
        (d / "lang").write_text("it"); (d / "permits.json").write_text(json.dumps({"voci": [f"curl -H 'Authorization: Bearer {SEGRETO}'"], "api_key": "corta", "n": [1, None, True]}))
        (d / "triage.json").write_text('{"rotto": '); (d / "orchestrator.json").write_bytes(b'{"vecchio": "caff\xe8"}')   # file rovinato, file in un'altra codifica: restano così
        (d / "models_discovered.json").write_text(json.dumps({"x": "a" * renew.COPY_FILE}))   # troppo grande
        (d / "lingue").mkdir(); (d / "lingue/eo.json").write_text('{"password: x9Kp4wT2vL":   "resta com\'è"}')
        with contextlib.suppress(OSError): (d / "wake.json").symlink_to(d / "web_token")   # un collegamento può portare a una chiave
        vecchia = _chat(d, "la prima", chiusa=True, quando=1000); nuova = _chat(d, "la mia " + PASSWORD + " e " + SEGRETO)
        prima = {str(p): p.read_bytes() for p in d.rglob("*") if p.is_file()}
        from vabs.sanitizer import Sanitizer
        def copia(nome):
            c = tmp / nome; c.mkdir(mode=0o700); renew._copy(d, c, Sanitizer(env_files=[]).redact); return c
        c = copia("uno")
        assert {str(p): p.read_bytes() for p in d.rglob("*") if p.is_file()} == prima                        # i dati veri non si toccano
        nomi = {p.relative_to(c).as_posix() for p in c.rglob("*") if p.is_file()}
        assert nomi == {"lang", "permits.json", "triage.json", "orchestrator.json", "lingue/eo.json", "web_back.json", "web_folders.json", f"sessions/{vecchia}.meta",
                        *(f"sessions/{nuova}.{x}" for x in ("meta", "json", "transcript.jsonl"))}, nomi       # per intero solo la chat che si riaprirebbe
        testo = _tutto(c); assert SEGRETO not in testo and "Zq8rT2vLm9Kp4w" not in testo and "corta" not in testo and "la mia" in testo, testo
        assert posix_mode(c / "lang", 0o600) == 0o600 and (os.name == "nt" or all(p.stat().st_mode & 0o777 == (0o700 if p.is_dir() else 0o600) for p in c.rglob("*")))
        assert (c / "triage.json").read_text() == '{"rotto": ' and (c / "orchestrator.json").read_bytes() == b'{"vecchio": "caff\xe8"}'
        assert (c / "lingue/eo.json").read_bytes() == (d / "lingue/eo.json").read_bytes() and json.loads((c / "permits.json").read_text())["n"] == [1, None, True]
        assert json.loads((c / "web_back.json").read_text())["chat"] == nuova and json.loads((c / "web_folders.json").read_text()) == [str(Path.home())]   # nella copia la chat può riaprirsi nella sua cartella
        meta, msgs, _ = sessions.SessionStore(c).load(nuova); assert meta.id == nuova and len(msgs) == 3 and len(sessions.SessionStore(c).transcript(nuova)) == 2   # il formato è quello vero
        # la più recente è chiusa (zip), oppure troppo grande: si riapre quella che si può copiare
        ora = time.time(); os.utime(d / f"sessions/{vecchia}.meta", (ora + 10, ora + 10)); c = copia("due"); assert json.loads((c / "web_back.json").read_text())["chat"] == vecchia and sessions.SessionStore(c).load(vecchia)[1]
        with mock.patch.object(renew, "COPY_FILE", 900): os.utime(d / f"sessions/{nuova}.meta", (ora + 20, ora + 20)); (d / f"sessions/{nuova}.json").write_text("x" * 901); c = copia("tre")
        assert json.loads((c / "web_back.json").read_text())["chat"] == vecchia
        with mock.patch.object(renew, "COPY_MAX", 300): c = copia("quattro"); assert sum(p.stat().st_size for p in c.rglob("*") if p.is_file() and not p.name.startswith("web_")) <= 400   # tetto in tutto
        with mock.patch.object(renew, "COPY_TIME", -1.0): assert not list(copia("cinque").iterdir())          # tempo finito
        assert not renew._copy(d / "non-c-e", tmp / "uno", str)


# Un programma nuovo che non sa leggere le chat vecchie: `updated` una volta era una frase. Lascia scritto che cosa ha visto.
NUOVO = """import json, os, sys, pathlib
if sys.argv[1:] == ['--controlli']: sys.exit(0)
qui = pathlib.Path(__file__).parent; d = pathlib.Path(os.environ['LOCALAPPDATA' if os.name == 'nt' else 'XDG_DATA_HOME']) / 'vabs'
(qui / 'visto.json').write_text(json.dumps({'file': sorted(p.relative_to(d).as_posix() for p in d.rglob('*') if p.is_file()), 'env': dict(os.environ), 'cwd': os.getcwd(), 'pid': os.getpid()}))
for p in d.glob('sessions/*.meta'): float(json.loads(p.read_text(encoding='utf-8'))['updated'])
(d / 'scritto_dalla_prova').write_text('x')
FERMO
from http.server import *
class H(BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b'<script>')
import socket; socket.getfqdn = lambda *a: 'x'   # sul Mac chiede il nome al DNS e può aspettare mezzo minuto
s = HTTPServer(('127.0.0.1', 0), H)
sys.stdout.buffer.write('\\u2502 ! ATTENZIONE locali  http://127.0.0.1:1 spento: il modello locale non risponde \\u2502\\n'.encode()); sys.stdout.flush()
print(f'in ascolto su http://127.0.0.1:{s.server_port}', flush=True); s.serve_forever()
"""


def test_un_errore_solo_coi_dati_veri_si_vede():
    async def go():
        with _casa() as (h, d, tmp):
            (h / "main.py").write_text(NUOVO.replace("FERMO", ""), encoding="utf-8"); visto = lambda: json.loads((h / "visto.json").read_text())
            assert await renew._probe(h) is True and visto()["file"] == []                                    # nessun dato: come prima. L'avviso di Ollama spento non è il server
            sid = _chat(d, "ciao"); (d / "web_token").write_text(SEGRETO); prima = _tutto(d)
            assert await renew._probe(h) is True and f"sessions/{sid}.json" in visto()["file"] and "web_token" not in visto()["file"]
            e = visto()["env"]; assert all(e[k] == "off" for k in ("VABS_OLLAMA_AUTOSTART", "VABS_CORE", "VABS_TTS", "VABS_NOTES", "VABS_MEMORY", "VABS_BACKUP")) and Path(visto()["cwd"]).name == "lavoro"
            m = d / f"sessions/{sid}.meta"; buono = m.read_text(); m.write_text(json.dumps({**json.loads(buono), "updated": "ieri sera"}))
            assert await renew._probe(h) is False                                                             # il formato vecchio lo ferma PRIMA di spegnere quello buono
            m.write_text(buono); assert _tutto(d) == prima and not list(tmp.iterdir())
            # la copia non riesce: si prova coi dati vuoti, come prima
            for guasto in (OSError("disco pieno"), RuntimeError("x")):
                with mock.patch.object(renew, "_copy", mock.Mock(side_effect=guasto)): assert await renew._probe(h) is True and visto()["file"] == []
            assert not list(tmp.iterdir())
    asyncio.run(go())


def test_cancellata_anche_se_si_interrompe():
    async def go():
        with _casa() as (h, d, tmp):
            _chat(d, "ciao"); (h / "main.py").write_text(NUOVO.replace("FERMO", "import time; time.sleep(60)"), encoding="utf-8")
            async def ferma(quando):
                t = asyncio.create_task(renew._trial(h)); end = time.monotonic() + 30
                while not quando() and time.monotonic() < end: await asyncio.sleep(0.02)
                assert quando() and list(tmp.iterdir()); t.cancel()
                with contextlib.suppress(asyncio.CancelledError): await t
                assert t.cancelled()
            await ferma(lambda: (h / "visto.json").exists()); assert not list(tmp.iterdir())                  # col server di prova acceso
            veri, giri = renew._hidden, []
            def lento(raw, redact): giri.append(1); time.sleep(0.15); return veri(raw, redact)
            with mock.patch.object(renew, "_hidden", lento):                                                  # a metà della copia, che va avanti in un altro filo
                await ferma(lambda: len(giri) > 1); n = len(giri); await asyncio.sleep(1.2)
            assert not list(tmp.iterdir()), (n, len(giri), list(tmp.rglob("*")))
            c = tmp / "c"; c.mkdir()                                                                          # cancellata mentre si copia l'ultima chat: non rinasce
            def cancella(raw, redact):
                if b'"text"' in raw: via.append(threading.Thread(target=renew._wipe, args=(str(c),))); via[-1].start(); via[-1].join(0.3)   # in un altro filo, come nell'app
                return veri(raw, redact)
            via = []
            with mock.patch.object(renew, "_hidden", cancella): renew._copy(d, c, str)
            for x in via: x.join()
            assert via
            assert not list(tmp.iterdir()), list(tmp.rglob("*"))
            with mock.patch.object(renew, "CHECK_MAX", 1.0): assert await renew._trial(h) is False and not list(tmp.iterdir())
    asyncio.run(go())


def test_un_file_ancora_aperto_si_riprova():
    """Come su Windows: finché il file è aperto non si rinomina e non si cancella. E se non si libera mai non resta bloccato."""
    for libero in (3, 10**9):
        with tempfile.TemporaryDirectory() as x:
            t = Path(x) / "copia"; t.mkdir(); (t / "a").write_text("a"); giri, vera, veri = [], os.rename, shutil.rmtree
            def rename(a, b):
                giri.append(1)
                if len(giri) < libero: raise PermissionError(13, "in uso")
                vera(a, b)
            def rmtree(p, **k):
                if len(giri) >= libero: veri(p, **k)
            with mock.patch.object(renew.os, "rename", rename), mock.patch.object(renew.shutil, "rmtree", rmtree), mock.patch.object(renew, "WIPE_WAIT", 0.4): renew._wipe(str(t))
            assert (not list(Path(x).iterdir()) and len(giri) == 3) if libero == 3 else (t.exists() and 3 < len(giri) < 20), len(giri)


@salta_su_windows("SIGTERM: lì il servizio non si riavvia da sé")
def test_cancellata_anche_se_fermano_il_servizio():
    with _casa() as (h, d, tmp):
        _chat(d, "ciao"); (h / "main.py").write_text(NUOVO.replace("FERMO", "import time; time.sleep(60)"), encoding="utf-8")
        p = subprocess.Popen([sys.executable, "-c", f"import asyncio, pathlib; from vabs import renew; asyncio.run(renew._trial(pathlib.Path({str(h)!r})))"], cwd=ROOT, env=dict(os.environ))
        try:
            end = time.monotonic() + 60
            while not (h / "visto.json").exists() and time.monotonic() < end: time.sleep(0.05)
            time.sleep(0.2); figlio = json.loads((h / "visto.json").read_text())["pid"]
            assert [x.name for x in tmp.iterdir()] and oscompat.pid_alive(figlio)
            p.send_signal(signal.SIGTERM); assert p.wait(20) == -signal.SIGTERM                               # si ferma davvero, come prima
            assert not list(tmp.iterdir()), list(tmp.rglob("*"))
            while oscompat.pid_alive(figlio) and time.monotonic() < end: time.sleep(0.05)
            assert not oscompat.pid_alive(figlio)                                                              # e non lascia acceso il server di prova
        finally:
            p.kill()


def test_resti_di_un_servizio_ucciso():
    with _casa() as (h, d, tmp):
        morto = subprocess.Popen([sys.executable, "-c", ""]); morto.wait()
        via, resta, altro = tmp / f"{renew.TRIAL}{morto.pid}-abc", tmp / f"{renew.TRIAL}{os.getpid()}-abc", tmp / "vabs-altro-1-x"
        for x in (via, resta, altro): (x / "vabs").mkdir(parents=True); (x / "vabs/lang").write_text("it")
        with contextlib.suppress(OSError): (tmp / f"{renew.TRIAL}{morto.pid}-link").symlink_to(altro)
        renew.Renewer(h, ({}, "")); assert not via.exists() and (resta / "vabs/lang").exists() and (altro / "vabs/lang").exists()   # quella di una prova in corso non si tocca


@solo_linux("il servizio si riavvia da sé solo con systemd")
def test_il_server_vero_riapre_la_chat():
    """Il V.A.B.S vero, senza `.env` e senza rete: parte con la copia, riapre la chat, non scrive nei dati né accanto al programma."""
    async def go():
        with _casa() as (h, d, tmp):
            for n in ("main.py", "providers.json", ".agentignore", "CLAUDE.md"):
                if (ROOT / n).is_file(): shutil.copy(ROOT / n, h / n)
            shutil.copytree(ROOT / "vabs", h / "vabs", ignore=shutil.ignore_patterns("__pycache__"))
            casa = tmp.parent / "casa"; sito = casa / "progetti/sito"; sito.mkdir(parents=True); sid = _chat(d, "ciao", chiusa=True, cwd=sito); (d / "web_kind").write_text("chat"); (d / "web_token").write_text(SEGRETO)
            prima, accanto, visti = _tutto(d), {p.name for p in h.iterdir()} | {"logs"}, []
            def guarda(t, vera=renew._wipe): visti.append({p.relative_to(t).as_posix(): p.read_text(errors="replace") for p in Path(t).rglob("*") if p.is_file()}); vera(t)
            chiavi = {k: "" for k in os.environ if k.endswith(("_API_KEY", "_API_KEYS", "_MODELS", "_BASE_URL"))}
            with mock.patch.dict(os.environ, {**chiavi, "HOME": str(casa), "VABS_OFFLINE": "1", "GROQ_API_KEY": "gsk_" + "finta" * 6, "PYTHONDONTWRITEBYTECODE": "1"}), mock.patch.object(renew, "_wipe", guarda):
                assert await renew._trial(h) is True
            v = visti[-1]; assert f"vabs/sessions/{sid}.live" in v and "vabs/web_back.json" not in v and v["vabs/web_token"] != SEGRETO, sorted(v)
            assert _tutto(d) == prima and {p.name for p in h.iterdir()} <= accanto and not list(tmp.iterdir()) and not list(sito.iterdir()), (sorted(p.name for p in h.iterdir()), list(tmp.iterdir()), list(sito.iterdir()))
    asyncio.run(go())


# ------------------------------------------------------------------ B11: chi ragiona a lungo
def _r(testo="", fine="stop", **campi):
    usati = campi.pop("usati", None)
    return {"id": "r", "object": "chat.completion", "created": 1, "model": "m", "choices": [{"index": 0, "finish_reason": fine, "message": {"role": "assistant", "content": testo, **campi}}],
            **({"usage": {"prompt_tokens": 9, "completion_tokens": usati, "total_tokens": 9 + usati}} if usati else {})}


PENSO = {"reasoning": "6 per 7… vediamo… " * 5}
meno = lambda b: b.get("reasoning") or b.get("reasoning_effort")
MODI = {
    "a/pensa-tanto:free": lambda b: _r("42") if b["max_tokens"] >= 3000 else _r(fine="length", **PENSO),
    "a/pensa-meno:free": lambda b: _r("42", **PENSO) if meno(b) else _r(None, fine="length", reasoning_content="uhm"),
    "a/pensa-zitto:free": lambda b: _r("42") if b["max_tokens"] >= 3000 else _r(fine="stop", usati=b["max_tokens"]),   # non dice «length»: si vede dai token spesi
    "a/pensa-dentro:free": lambda b: _r("42") if b["max_tokens"] >= 3000 else _r("<think>sei volte sette", fine="length"),
    "a/pensa-sempre:free": lambda b: _r(fine="length", **PENSO),
    "a/pensa-rifiuta:free": lambda b: (400, "Reasoning is mandatory for this model endpoint") if meno(b) else _r(fine="length", **PENSO),
    "a/muto:free": lambda b: _r(),
    "a/sbaglia:free": lambda b: _r("41", **PENSO),
    "qwen/qwen3-coder:free": lambda b: _r(fine="length", **PENSO),                                                       # quello già in uso
    "openai/gpt-oss-20b": lambda b: _r("42") if b.get("reasoning_effort") == "low" else _r(fine="length", **PENSO),
    "qwen/qwen3-32b": lambda b: _r() if meno(b) else _r(fine="length", **PENSO),                                         # al secondo tentativo tace
    "misterioso-70b": lambda b: _r(fine="length", **PENSO),
}


class Pensatori(F.Finto):
    """Il fornitore finto di test_fix278, con modelli che ragionano."""

    def __init__(self):
        super().__init__(); me, base = self, self.srv.RequestHandlerClass

        class H(base):
            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"])); b = json.loads(raw)
                if not (str(b["messages"][0]["content"]).startswith("Quanto fa") or b["model"].startswith("qwen/")):
                    self.rfile = io.BytesIO(raw); return super().do_POST()
                me.log.append((self.path.strip("/").split("/")[0], "POST", b, "")); r = MODI[b["model"]](b)
                self.out(r[0], {"error": {"message": r[1]}}) if isinstance(r, tuple) else self.out(200, r)
        self.srv.RequestHandlerClass = H


@contextlib.contextmanager
def _ricerca():
    with mock.patch.object(F, "Finto", Pensatori), mock.patch.dict(F.MODELLI, openrouter=[m for m in MODI if m.endswith(":free")], groq=["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3-32b", "misterioso-70b"]), \
            mock.patch.object(providers, "is_local_url", lambda u: "/ollama/" in u), F.casa() as c:
        os.environ["OPENROUTER_MODELS"] = "qwen/qwen3-coder:free"; os.environ["GROQ_MODELS"] = "openai/gpt-oss-120b"
        c.collega("openrouter", F.ORT); c.collega("groq", F.GROQ); c.f.log.clear()
        yield c, c.router()


def _prove(c, m):
    """Le richieste «quanto fa 6 per 7» arrivate per quel modello."""
    return [b for _, p, b, _ in c.f.log if p == "POST" and b["model"] == m and "Quanto fa" in b["messages"][0]["content"]]


def test_chi_ragiona_non_e_scartato():
    async def go():
        with _ricerca() as (c, r):
            righe = await M.maintain(r, r.guard, apply=True, data=c.d); txt = "\n".join(righe)
            stato = {k.split("/", 1)[1]: v["state"] for k, v in M._cache(c.d)["models"].items()}
            buoni = ["a/pensa-tanto:free", "a/pensa-meno:free", "a/pensa-zitto:free", "a/pensa-dentro:free"]
            assert {m for m, s in stato.items() if s == "ok"} == {*buoni, "openai/gpt-oss-20b"}, stato
            assert {m for m, s in stato.items() if s == M._UNSURE} == {"a/pensa-sempre:free", "a/pensa-rifiuta:free", "qwen/qwen3-32b", "misterioso-70b"}, stato
            assert stato["a/muto:free"] == "errore" and stato["a/sbaglia:free"] == "scarso", stato                       # «vuota e basta» e «sbagliata» sono un'altra cosa
            # la quota gratuita: una richiesta in più e basta, e solo a chi è stato tagliato mentre ragionava
            n = {m: len(_prove(c, m)) for m in MODI}; assert all(n[m] == 2 for m in [*buoni, "a/pensa-sempre:free", "a/pensa-rifiuta:free", "openai/gpt-oss-20b"]) and n["a/muto:free"] == n["a/sbaglia:free"] == 1, n
            assert _prove(c, "a/pensa-sempre:free")[1]["max_tokens"] == M.PROBE_MORE and _prove(c, "a/pensa-sempre:free")[1]["reasoning"] == {"effort": "low"}
            groq = _prove(c, "openai/gpt-oss-20b"); assert [b["max_tokens"] for b in groq] == [M.PROBE_TOKENS] * 2 and groq[1]["reasoning_effort"] == "low"   # Groq conta anche i token solo chiesti
            assert n["misterioso-70b"] == 1                                                                              # né meno ragionamento né più spazio: una seconda uguale sarebbe sprecata
            # lo dice, e il modello che c'era già resta anche se risponde vuoto
            dubbi = [x for x in righe if "non lo so" in x]; assert len(dubbi) == 2 and "a/pensa-sempre:free" in dubbi[0] + dubbi[1] and "misterioso-70b" in dubbi[0] + dubbi[1], txt
            assert not any("pensa-" in x.split("scartati:")[1] for x in righe if "scartati:" in x) and "a/muto:free (risposta vuota)" in txt, txt
            ora = {s.name: ms for s, ms in r.active_providers()}; assert ora["openrouter"][0] == "qwen/qwen3-coder:free" and set(ora["openrouter"][1:]) == set(buoni), ora
            assert set(ora["groq"]) == {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}, ora
            # il giorno dopo non si spende di nuovo per chi è in dubbio; chi era stato scartato dalla prova vecchia si riprova subito
            c.f.log.clear(); await M.discover(r, None, c.d); assert not any(_prove(c, m) for m in ("a/pensa-sempre:free", "a/sbaglia:free", "misterioso-70b"))
            f = c.d / M.DISCOVER_FILE; j = json.loads(f.read_text()); j["models"]["groq/misterioso-70b"] = {"state": "scarso", "why": "ragiona troppo: 2000 token senza rispondere", "ms": 9, "t": time.time()}
            f.write_text(json.dumps(j)); await M.discover(r, None, c.d); assert len(_prove(c, "misterioso-70b")) == 1
    asyncio.run(go())


def test_lento_solo_se_lo_e():
    """Una prima risposta tagliata dopo tanto non dice che il modello è lento: conta quella buona. E chi è in dubbio non diventa il sostituto di un ritirato."""
    async def go():
        with _ricerca() as (c, r):
            s = next(x for x in r.slots if x.provider.name == "openrouter"); passa = iter([0, 25, 25, 27, 0, 25])
            with mock.patch.object(M, "time", SimpleNamespace(monotonic=lambda: next(passa))):
                assert (await M._probe(s, "a/pensa-tanto:free", 30))[0] == "ok"                       # 25 s a ragionare, poi 2 s per rispondere
                assert (await M._probe(s, "a/sbaglia:free", 30))[0] == "lento"
            with mock.patch.object(M, "DISCOVER_SLOW_MS", -1): assert (await M._probe(s, "a/pensa-tanto:free", 30))[0] == "lento"
            # il modello in uso non è più nel catalogo e non risponde; l'unico altro è in dubbio: resta dov'è
            (c.d / M.DISCOVER_FILE).write_text(json.dumps({"ts": time.time(), "found": {}, "models": {"groq/misterioso-70b": {"state": M._UNSURE, "why": M._CUT, "ms": 1, "t": time.time()}}}))
            ritirato = [M.ModelCheck("groq", "openai/gpt-oss-120b", False, False, "modello non disponibile")]
            async def controlli(*a, **k): return ritirato, {"groq": ["misterioso-70b"]}
            async def niente(*a, **k): return []
            with mock.patch.object(M, "check_models", controlli), mock.patch.object(M, "discover", niente): await M.maintain(r, r.guard, apply=True, data=c.d)
            assert next(ms for s, ms in r.active_providers() if s.name == "groq") == ["openai/gpt-oss-120b"]
    asyncio.run(go())


def test_testi_in_inglese():
    src = (ROOT / "vabs/selfimprove.py").read_text(encoding="utf-8")
    riga = re.search(r'lines\.append\(f"(  \{spec\.name\}: non lo so.*?): \{', src).group(1).replace("{spec.name}", "{0}") + ": {1}"
    assert riga in EN and "{0}" in EN[riga] and "{1}" in EN[riga]
    from vabs import i18n
    with mock.patch.dict(os.environ, VABS_LANG="en"): assert "not sure" in i18n.tr(riga.replace("{0}", "groq").replace("{1}", "x"))


# ------------------------------------------------------------------ C6: la prova sui tempi
def test_la_prova_sui_tempi_guarda_il_minimo():
    def finto(costo, disturbo):
        ora, giro = [0.0], [0]
        def fai(testo): ora[0] += costo(len(testo)) * disturbo.get(giro[0], 1); giro[0] += 1
        return _cresce_col_testo(fai, "x".__mul__, lambda: ora[0])
    lineare, quadrato = (lambda n: n / 80000), (lambda n: (n / 8000) ** 2 / 2)
    assert finto(lineare, {})[0]
    assert finto(lineare, {1: 9, 3: 9, 5: 9, 7: 9})[0]              # macchina carica: quattro misure lunghe su cinque gonfiate, non è un difetto
    assert not finto(quadrato, {})[0]                               # mezzo secondo, poi due: la prova di prima lo lasciava passare
    assert not any(finto(quadrato, {i: 5})[0] for i in range(12))   # una misura corta gonfiata, in qualunque giro, non nasconde un difetto vero
    assert not finto(lambda n: n / 400, {})[0]                      # 40 s per un testo solo: troppo comunque


if __name__ == "__main__":
    tests = [(k, f) for k, f in list(globals().items()) if k.startswith("test_") and callable(f)]
    ok = 0
    for k, f in tests:
        try: f(); ok += 1; print("  PASS ", k)
        except Exception as e:  # noqa: BLE001
            import traceback; traceback.print_exc(); print("  FAIL ", k, type(e).__name__)
    print(f"test_fix293: {ok}/{len(tests)} OK"); sys.exit(ok != len(tests))
