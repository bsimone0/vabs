"""fix290 — I modelli scelti dall'app stanno in un file dell'utente («Cerca modelli nuovi» non blocca più gli aggiornamenti); in incognito
niente «Sempre»; chi non ha mai usato V.A.B.S parte da Chat."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import httpx
import openai

from tests.test_fix278 import GROQ, casa   # prima di test_step11, che al loro posto mette librerie finte: qui i fornitori sono un server su 127.0.0.1
from tests.test_step11 import env, run
from tests.test_fix264 import Web
from tests.test_fix288 import _ask, _spy, _web
from vabs import core, freeguard, integrity, providers, selfimprove, triage

sys.modules["httpx"], sys.modules["openai"] = httpx, openai   # quelle vere
SERIE = {"providers": [{"name": "gemini", "models": ["g1", "g2"]}, {"name": "groq", "models": ["q1"]}], "task_order": {}}
OLLAMA = {"name": "ollama", "base_url": "http://127.0.0.1:11434/v1", "key_env": "OLLAMA_API_KEY", "models": ["m"], "max_input_tokens": 6000}


def _home(cfg: dict | None = SERIE) -> Path:
    h = Path(tempfile.mkdtemp())
    if cfg is not None:
        (h / "providers.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return h


def _git(h: Path, *a: str) -> str:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *a], cwd=h, env=env,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout


def _repo(cfg: dict = SERIE) -> Path:
    h = _home(cfg)
    shutil.copy(ROOT / ".gitignore", h / ".gitignore")
    _git(h, "init", "-q"); _git(h, "add", "."); _git(h, "commit", "-qm", "serie")
    return h


def _models(h: Path, name: str) -> list[str]:
    return next(p["models"] for p in providers.load_config(h)["providers"] if p["name"] == name)


def test_il_file_di_serie_non_cambia_mai():
    h = _repo()
    prima = (h / "providers.json").read_bytes()
    cfg = providers.load_config(h)
    cfg["providers"][0]["models"].append("nuovo")
    providers.save_config(h, cfg)
    selfimprove.apply_order(h, {"smart": ["groq", "gemini"]})
    assert (h / "providers.json").read_bytes() == prima and _git(h, "status", "--porcelain") == ""   # nemmeno come file nuovo
    assert _models(h, "gemini") == ["g1", "g2", "nuovo"] and _models(h, "groq") == ["q1"]
    specs, order, errs = providers.load_providers(h)
    assert specs["gemini"].default_models == ("g1", "g2", "nuovo") and order["smart"][:2] == ["groq", "gemini"] and not errs


def test_si_salva_solo_cio_che_e_diverso():
    h = _home()
    cfg = providers.load_config(h)
    cfg["providers"][0]["models"] = ["mio"]
    providers.save_config(h, cfg)
    mio = json.loads(providers.local_path(h).read_text(encoding="utf-8"))
    assert [p["name"] for p in mio["providers"]] == ["gemini"]
    # un aggiornamento cambia i modelli di serie: arrivano per groq (mai toccato), per gemini resta la scelta dell'utente
    (h / "providers.json").write_text(json.dumps({"providers": [{"name": "gemini", "models": ["g9"]}, {"name": "groq", "models": ["q9"]}]}), encoding="utf-8")
    assert _models(h, "gemini") == ["mio"] and _models(h, "groq") == ["q9"]
    # tornati alla serie non resta nessun file
    providers.save_config(h, providers.base_config(h))
    assert not providers.local_path(h).exists() and _models(h, "gemini") == ["g9"]


def test_togliere_aggiungere_e_tornare_indietro():
    h = _home({**SERIE, "task_order": {"fast": ["groq", "gemini"]}})
    prima = providers.load_config(h)
    cfg = providers.load_config(h)
    cfg["providers"] = [cfg["providers"][0], dict(OLLAMA)]
    cfg["task_order"] = {"smart": ["ollama", "gemini"]}
    providers.save_config(h, cfg)
    assert providers.load_config(h) == cfg, providers.load_config(h)      # groq tolto resta tolto, l'ordine di serie tolto pure
    providers.save_config(h, prima)                                       # il ripristino dopo un rifiuto della guardia
    assert providers.load_config(h) == prima and not providers.local_path(h).exists()


def test_senza_file_di_serie():
    h = _home(None)
    assert providers.load_config(h) == {"providers": [], "task_order": {}}
    providers.save_config(h, {"providers": [dict(OLLAMA)]})
    assert not (h / "providers.json").exists() and _models(h, "ollama") == ["m"]


def test_file_rotti():
    h = _home()
    providers.local_path(h).write_text("{rotto", encoding="utf-8")
    specs, _, errs = providers.load_providers(h)
    assert list(specs) == list(providers.BUILTIN) and len(errs) == 1 and "providers.local.json" in errs[0], errs
    bad = [c for c in integrity.check_config(h) if c.level == integrity.ERR]
    assert len(bad) == 1 and "providers.local.json" in bad[0].msg, bad
    providers.local_path(h).write_text('{"providers": ["ciao", {"name": "groq", "models": ["x"]}]}', encoding="utf-8")
    specs, _, errs = providers.load_providers(h)                          # una voce sbagliata non fa cadere le altre
    assert specs["groq"].default_models == ("x",) and len(errs) == 1, errs


def test_la_guardia_della_spesa_guarda_anche_il_file_nuovo():
    h = _home()
    d = Path(tempfile.mkdtemp())
    (h / "vabs").mkdir()
    providers.save_config(h, {**SERIE, "providers": [*SERIE["providers"], {**OLLAMA, "name": "furbo", "base_url": "https://api.openai.com/v1"}]})
    g = freeguard.FreeGuard.__new__(freeguard.FreeGuard)
    g.home, g.data = h, d
    v = g._check_sources()
    assert [(x.code, x.subject) for x in v] == [("PAID_REFERENCE", "providers.local.json")], v
    from vabs import agent
    assert agent._AUDIT_CMD.search("sed -i s/a/b/ providers.local.json") and agent._AUDIT_CMD.search("nano providers.json")


def test_la_squadra_nuova_si_nota():
    h = _home()
    t = triage.Triage(None, team_file=h / "providers.json")
    a = t.team_sig()
    providers.save_config(h, {**SERIE, "providers": [*SERIE["providers"], dict(OLLAMA)]})
    b = t.team_sig()
    providers.save_config(h, SERIE)
    assert a and a != b and t.team_sig() == a


def test_sposta():
    """Chi aveva già premuto il pulsante: le sue scelte passano nel file nuovo, quello di serie torna com'era."""
    h = _repo()
    mie = {"providers": [{"name": "gemini", "models": ["g1", "g2", "mio"]}, SERIE["providers"][1]], "task_order": {"smart": ["groq", "gemini"]}}
    (h / "providers.json").write_text(json.dumps(mie), encoding="utf-8")
    mostra = providers.sposta(h, dry=True)
    assert "mio" in "\n".join(mostra) and not providers.local_path(h).exists() and _git(h, "status", "--porcelain").strip() == "M providers.json"
    providers.sposta(h)
    assert _git(h, "status", "--porcelain") == "" and providers.load_config(h) == mie
    assert providers.sposta(h) and providers.load_config(h) == mie        # una seconda volta non cambia niente
    # una copia messa da parte da chi ha ancora l'aggiornamento vecchio
    h2, copia = _repo(), Path(tempfile.mkdtemp()) / "mia.json"
    copia.write_text(json.dumps(mie), encoding="utf-8")
    providers.sposta(h2, copia)
    assert providers.load_config(h2) == mie and _git(h2, "status", "--porcelain") == ""


def test_sposta_non_perde_niente_se_il_file_e_rotto():
    h = _repo()
    (h / "providers.json").write_text("{rotto", encoding="utf-8")
    try:
        providers.sposta(h)
    except ValueError:
        pass
    else:
        raise AssertionError("un file rotto va detto, non buttato")
    assert (h / "providers.json").read_text(encoding="utf-8") == "{rotto" and not providers.local_path(h).exists()


def test_update_sh_e_install_ps1():
    sh, ps = (ROOT / "update.sh").read_text(encoding="utf-8"), (ROOT / "install.ps1").read_text(encoding="utf-8")
    for t in (sh, ps):
        assert t.index("vabs.providers --sposta") < t.index("git pull --ff-only", t.index("vabs.providers --sposta")), "prima si sposta, poi si aggiorna"
    if os.name == "nt" or not shutil.which("bash"):
        return
    # update.sh vero, in un deposito finto: solo il file dei modelli modificato → non si ferma lì; un'altra modifica → si ferma
    h = _repo()
    shutil.copy(ROOT / "update.sh", h / "update.sh")
    (h / "vabs").mkdir()
    for f in ("__init__.py", "config.py", "providers.py", "oscompat.py"):
        shutil.copy(ROOT / "vabs" / f, h / "vabs" / f)
    _git(h, "add", "."); _git(h, "commit", "-qm", "codice")
    (h / ".venv/bin").mkdir(parents=True)
    (h / ".venv/bin/python").symlink_to(sys.executable)
    (h / "providers.json").write_text(json.dumps({**SERIE, "task_order": {"smart": ["groq"]}}), encoding="utf-8")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    r = subprocess.run(["bash", "update.sh"], cwd=h, env=env, capture_output=True, text=True, timeout=60)
    assert "git pull non riuscito" in r.stdout and "modifiche locali" not in r.stdout, (r.stdout, r.stderr[-400:])   # niente remoto: si ferma dopo
    assert providers.local_path(h).exists() and _git(h, "status", "--porcelain", "--untracked-files=no") == ""
    (h / "vabs/config.py").write_text("x = 1\n", encoding="utf-8")
    r = subprocess.run(["bash", "update.sh"], cwd=h, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "modifiche locali" in r.stdout, r.stdout


def test_sempre_non_c_e_in_incognito():
    from vabs import permits

    async def go():
        with env() as e:
            w = _spy(_web(e))
            await w.kind("chat", new=True, private=True)
            o, prima = permits.Offer("tipo:scrivi", "creare e modificare file", True), w.ui.permits.state()
            for scope, code in (("always", False), ("chat", True)):   # una pagina modificata che manda lo stesso «sempre» non ottiene niente
                r, ev, c = await _ask(w, w.ui.confirm_scoped("Scrivo?", "x", o), scope=scope)
                assert ev["more"]["scopes"] == ["chat"] and (c == 200) is code and r is code, (scope, ev, c, r)
            assert w.ui.permits.allowed(o) == "chat" and w.ui.permits.state() == prima and not w.ui.permits.custom
            await w.kind("chat", new=True)                            # chiusa: non resta niente
            assert w.ui.permits.allowed(o) == ""
            r, ev, c = await _ask(w, w.ui.confirm_scoped("Scrivo?", "x", o), scope="always")
            assert ev["more"]["scopes"] == ["chat", "always"] and c == 200 and r
    run(go())


def test_primo_avvio_in_chat():

    async def go():
        with env() as e:                                              # mai usato
            w = Web(e); w.start(); w.srv.back_to_kind()
            assert w.ag.kind == "chat" and (e.data / "web_kind").read_text() == "chat"
            await w.kind("code"); w.start(); w.srv.back_to_kind()     # da qui vale la sua scelta
            assert w.ag.kind == "code"
        with env() as e:                                              # usava già V.A.B.S prima che esistessero le Chat
            w = Web(e); w.start()
            m = w.cmds.store.new(w.base, title="vecchia"); w.cmds.store.save(m, [{"role": "user", "content": "ciao"}])
            w.srv.back_to_kind()
            assert w.ag.kind == "code" and not (e.data / "web_kind").exists()
    run(go())


def test_incognito_solo_sul_pc():
    """Con la scelta accesa niente di ciò che si scrive in incognito esce: né ai gratuiti, né a Claude, né a un motore di ricerca, né le immagini."""
    from vabs import kinds, vision, web_tools
    SEGRETO = "il mio gatto si chiama zanzibar"

    async def go():
        with env() as e, casa(locale=True) as h:
            f = h.f
            h.collega("groq", GROQ)
            w = Web(e); w.ag.router = w.srv.router = r = h.router(); w.ag.ctx.router = r
            usciti = lambda: [(x, p) for x, p, b, _ in f.log if x != "ollama" and SEGRETO in json.dumps(b or "", ensure_ascii=False)]
            chiesti = []
            async def ask(prompt, *_a, **_k):
                chiesti.append(prompt); return core.Outcome(True, "da claude")
            w.fc.ask = ask
            act = lambda a: w.req("POST", "/api/tools", {"act": a})

            async def dico(t):
                w.hub.events.clear(); await w.say(t + ". " + SEGRETO); return json.dumps(w.hub.events, ensure_ascii=False, default=str)

            await w.kind("chat", new=True, private=True)
            assert w.srv.state()["private_local"] is False
            await dico("Dimmi una cosa sui gatti e spiegami perché fanno le fusa")
            prima = (len(usciti()), len(chiesti)); assert sum(prima) > 0, "di serie i modelli online ricevono il testo: se no questa prova non prova niente"
            s, d = await act("local_on"); assert s == 200 and d["private_local"] is True and d["text"] == "" and w.srv.state()["private_local"] is True
            for t in ("Dimmi una cosa sui gatti e spiegami perché fanno le fusa", "Chiedi a Claude di ragionare bene su questo problema difficile", "Cerca sul web le notizie di oggi"):
                ev = await dico(t); assert "da ollama" in ev, ev[-900:]
            assert (len(usciti()), len(chiesti)) == prima, (usciti(), chiesti)
            visti = [t["function"]["name"] for b in f.chieste("ollama") for t in b.get("tools") or []]
            assert not {"web_search", "web_fetch"} & set(visti) and kinds.LOCAL_ONLY.get() is False, visti
            # le stesse porte, una per una
            tok = kinds.LOCAL_ONLY.set(True)
            try:
                assert (await w.tb.execute("web_search", {"query": SEGRETO})).refused and w.tb.web_now == "off"
                w.tb.web = "on"; assert w.tb.web_now == "on"; w.tb.web = ""        # lo sceglie l'utente
                assert "solo i modelli su questo PC" in (await core.ClaudeCore(e.work, data=e.data, binary=sys.executable).ask(SEGRETO, w.ui)).text   # non è nemmeno partito
                assert await triage.Triage(None, runner=ask)._ask("x", "y", SEGRETO) == {} and len(chiesti) == prima[1]
                img = e.work / "a.png"; img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
                try: await vision.describe(r, img, SEGRETO)
                except vision.VisionError: pass
                await r.chat([{"role": "user", "content": SEGRETO}])                # riassunti, traduzioni…
                assert len(usciti()) == prima[0]
                assert not r._allowed(next(s for s in r.slots if not s.local))
                nube = next(s for s in r.slots if s.local); vero, nube.model = nube.model, "gpt-oss:120b-cloud"
                assert not r._allowed(nube); nube.model = vero; assert r._allowed(nube)   # Ollama «cloud»: passa da qui ma risponde un altro
            finally:
                kinds.LOCAL_ONLY.reset(tok)
            # senza un modello sul PC lo dice e non manda niente
            providers.save_config(h.home, {}); r.reload(); assert not any(s.local for s in r.slots)
            ev = await dico("Dimmi ancora dei gatti e delle fusa"); assert kinds.LOCAL_NONE[:60] in ev and (len(usciti()), len(chiesti)) == prima, ev[-600:]
            s, d = await act("local_on"); assert d["text"] == web_tools.LOCAL_ALONE
            # fuori dall'incognito tutto come prima
            await w.kind("chat", new=True); await dico("Dimmi una cosa sui gatti e spiegami perché fanno le fusa")
            assert len(usciti()) + len(chiesti) > sum(prima)
            s, d = await act("local_off"); assert d["private_local"] is False and not kinds.private_local(e.data)
    run(go())


def test_la_ricerca_nelle_chat_parte_con_frasi_normali():
    """Frasi inventate, come le dice chi non è tecnico: prima ne partivano sette su venti. Quelle di «no» non parlano di una chat."""
    from vabs import agent
    f = lambda t: bool(agent.RECALL.search(t) or agent.RECALL_FIRST.search(t))
    si = """ti ricordi il nome del mio gatto?|cosa avevamo deciso per il logo?|riprendiamo il discorso di ieri|ne abbiamo parlato ieri|l'altro giorno mi hai consigliato un libro|quella ricetta che mi avevi dato
come si chiamava il film di cui parlavamo?|cosa ti avevo chiesto stamattina?|di cosa abbiamo parlato ieri?|cerca nelle mie chat la parola patente|nelle chat vecchie c'era un elenco|la chat sul viaggio a Roma
continua quello che stavamo facendo ieri|ti avevo detto che sono allergico a cosa?|mi avevi scritto un messaggio per il capo|nella conversazione dell'altro giorno|che cosa ti ho detto sul lavoro?|ricordi quando parlavamo di Python?
qual era il codice che mi hai fatto l'altra volta?|la settimana scorsa abbiamo parlato di mutui|what did I ask you about the trip?|look in my chats for the recipe|¿qué te dije sobre el viaje?|tu m'avais donné une recette
du hattest mir ein Buch empfohlen|tinhas-me dado uma receita|上次我们聊了什么?|你还记得我的猫叫什么吗?|पिछली बार हमने क्या कहा था?|ماذا قلنا في المحادثة السابقة؟"""
    no = """ricordami di comprare il latte|ricorda che sono allergico alle noci|cosa è successo ieri nel mondo?|chi ha vinto le elezioni precedenti?|qual è l'ultima volta che l'Italia ha vinto i mondiali?|scrivi una mail al mio capo
spiegami la settimana corta|che tempo faceva ieri?|raccontami una storia|dimmi un ricordo famoso di Garibaldi|le chat di gruppo su WhatsApp come funzionano?|quando è stata la scorsa eclissi?|come si dice ieri in inglese?
mi hanno detto che piove|abbiamo un gatto|fammi un discorso per il matrimonio|la chat su WhatsApp non va|cosa vuol dire «carpe diem»?|write a story about my cat|写一首关于猫的诗|बिल्ली के बारे में कहानी लिखो|اكتب قصة عن قطة"""
    taglia = lambda s: [x for r in s.split("\n") for x in r.split("|")]
    assert [t for t in taglia(si) if not f(t)] == [] and [t for t in taglia(no) if f(t)] == [], ([t for t in taglia(si) if not f(t)], [t for t in taglia(no) if f(t)])


def test_risposta_a_voce_in_pausa_da_fuori():
    """Una telefonata o il tasto delle cuffie: prima la risposta a voce saltava al pezzo dopo, e in Parla il microfono si riapriva da solo."""
    from tests import test_fix283 as t
    lunga = " ".join(f"Questa è la frase numero {i} di una risposta lunga che si sente a pezzi, uno dopo l'altro, senza saltare niente." for i in range(8))
    o = t._nodo(t.VOCE + "let stati = []; const hudState = s => stati.push(s || ''), wakeStop = () => {};" + t._taglia("// ASCOLTA E PARERE", "// FINE ASCOLTA E PARERE")
                + t._taglia("function chunks(t) {", "const ttsFetch = ") + t._taglia("function stopTalk() {", "let lastVoice") + t._taglia("async function sayHere(parts) {", "// ── Sì/No a voce")
                + "(async () => { const o = {}, lunga = " + json.dumps(lunga) + r""";
      replay = false; aperta = false; parla = true;
      for (const k of ["scritta", "parla"]) { hudOn = k === "parla"; detto.length = finite = 0; stati = []; lento = true; const giro = say(lunga); await attesa(); ttsAudio.pause(); await giro; await attesa(20); o[k] = [detto.length, finite, stati.slice()]; }
      lento = false; detto.length = finite = 0; await say(lunga); o.intera = [detto.length === chunks(lunga).length, finite];
      rotto = true; detto.length = finite = 0; await say(lunga); o.rotto = [detto.length === chunks(lunga).length, finite];
      console.log(JSON.stringify(o)); })();""")
    if o is None:
        return
    assert o["scritta"] == [1, 0, []] and o["parla"] == [1, 0, ["speak", ""]], o   # un pezzo solo, poi «Pronto»; niente sayDone = niente microfono
    assert o["intera"] == [True, 1] and o["rotto"] == [True, 1], o   # finita da sola il microfono si riapre come prima; un pezzo rotto si salta come prima


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    good = 0
    for t in tests:
        try:
            t(); good += 1; print("ok  ", t.__name__)
        except Exception as e:  # noqa: BLE001
            print("FAIL", t.__name__, type(e).__name__, str(e)[:600])
    print(f"test_fix290: {good}/{len(tests)}")
    sys.exit(0 if good == len(tests) else 1)
