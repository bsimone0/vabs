"""fix153: app Android sottile (compilata dall'utente): permessi minimi, solo https, chiavi mai nel repository, ponte voce.

Esegui: python -m tests.test_fix153
"""
from __future__ import annotations

import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "android"
NS = "{http://schemas.android.com/apk/res/android}"


def test_manifest_permessi_minimi_e_niente_http():
    m = ET.parse(A / "AndroidManifest.xml").getroot()
    perms = {e.get(NS + "name") for e in m.iter("uses-permission")}
    assert perms == {"android.permission.INTERNET", "android.permission.RECORD_AUDIO", "android.permission.MODIFY_AUDIO_SETTINGS"}, perms
    app = m.find("application")
    assert app.get(NS + "usesCleartextTraffic") == "false" and app.get(NS + "allowBackup") == "false"
    for svc in app.iter("service"):   # i servizi assistente si legano solo con il permesso di sistema
        if svc.get(NS + "name") == ".VabsRecognitionService":
            continue   # stub che rifiuta ogni richiesta (Android non prevede un permesso di sistema per i RecognitionService)
        assert svc.get(NS + "permission") == "android.permission.BIND_VOICE_INTERACTION"


def test_codice_solo_https_e_azioni_con_tocco():
    src = (A / "src/it/vabs/app/MainActivity.java").read_text()
    assert 'equals("https")' in src and "setAllowFileAccess(false)" in src and "MIXED_CONTENT_NEVER_ALLOW" in src
    assert "ACTION_DIAL" in src and "ACTION_CALL" not in src          # compone, non chiama
    assert "CALL_PHONE" not in src and "SEND_SMS" not in src and "READ_CONTACTS" not in src
    assert "origin.equals(originOf(req.getOrigin()))" in src            # microfono solo per l'origine configurata
    sess = (A / "src/it/vabs/app/VabsSession.java").read_text()
    assert "onHandleAssist" in sess and "// volutamente vuoto" in sess   # non legge lo schermo


def test_build_non_mette_chiavi_nel_repository():
    sh = (A / "build.sh").read_text()
    assert ".local/share/vabs}/android" in sh and "vabs.keystore" in sh and "umask 077" in sh
    gi = (ROOT / ".gitignore").read_text()
    assert all(x in gi for x in ("*.keystore", "*.keypass", "*.apk"))
    tracked = subprocess.run(["git", "ls-files", "android"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert not [t for t in tracked if t.endswith((".keystore", ".keypass", ".apk", ".jks"))]


def test_pagina_usa_il_ponte_voce_nativo():
    h = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
    assert "window.VabsNative" in h and "function nativeMic" in h and "window.vabsNative = {" in h
    assert 'if (window.VabsNative) { nativeMic(); return; }' in h


def test_microfono_errore_11():
    """fix271: «errore 11» = Android scollega il riconoscitore mentre riparte. L'app ne riusa uno solo; la pagina riprova e parla solo se non passa."""
    j = (A / "src/it/vabs/app/MainActivity.java").read_text()
    avvio = j[j.index("private void startListening("):j.index("private SpeechRecognizer newRecognizer(")]
    assert j.count("createSpeechRecognizer(") == 1 and "destroy()" not in avvio, avvio   # distruggere e rifare a ogni ascolto era la causa
    assert avvio.index("rec.cancel()") < avvio.index("rec.startListening(i)")
    from tests.test_fix265 import _cut, _run
    o = _run(r"""
      const via = f => { reset(CHAT); ascolti = 0; coda.length = attese.length = inviati.length = fallito.length = 0; nativeTries = 0; followUp = false; vc = rec = null; hudOn = true; f && f(); nativeMic(); };
      const evento = (err, testo) => { const n = window.vabsNative; if (testo) n.onresult(testo); if (err) n.onerror(err); n.onend(); }, poi = () => coda.shift()();
      const com = () => [ascolti, attese.slice(), inviati.slice(), said.map(x => x[1]), fallito.slice()];
      out.sr = SR;
      via(); evento("error-11"); const zitto = com(); poi(); evento("", "ciao"); out.riprova = [zitto, com()];
      via(); for (let i = 0; i < 3; i++) { evento("error-11"); poi(); } evento("error-11"); out.quattro = [com(), coda.length];
      via(() => { hudOn = false; inp.value = "bozza"; }); evento("error-8"); poi(); out.casella = [com(), inp.value];
      via(); evento("error-2"); out.rete = com();
      via(() => { followUp = true; }); evento("no-speech"); out.replica = [com(), followUp];
      via(() => { followUp = true; }); evento("error-11"); poi(); evento("no-speech"); out.replica11 = com();
      via(); for (let i = 0; i < 3; i++) { evento("no-speech"); poi(); } evento("no-speech"); out.silenzio = com();
      via(); evento("error-11"); hudOn = false; poi(); out.uscito = [ascolti, nativeTries];
      via(() => { hudOn = false; busy = true; }); evento("error-11"); poi(); out.occupato = ascolti;
      via(() => { busy = true; }); evento("error-11"); poi(); out.risponde = ascolti;
      via(() => { vc = {id: "x"}; busy = true; }); evento("error-11"); poi(); out.sino = [ascolti, fine.length];
      via(); evento("error-11", "cancella la cartella"); out.spezzata = [com(), inp.value];
      via(() => { hudOn = false; inp.value = "bozza"; }); evento("error-8", "e poi"); out.spezzata_casella = [com().slice(0, 4), inp.value];
      via(() => { fine.length = 0; vc = {id: "x"}; busy = true; }); evento("error-11", "sì"); out.si_tagliato = [fine.slice(), inviati.length];
      via(() => { fine.length = 0; vc = {id: "x"}; busy = true; }); evento("error-11"); document.hidden = true; poi(); document.hidden = false; out.sino_nascosto = [ascolti, fine.slice(), nativeTries];
      via(() => { inp.value = "bozza"; }); evento("", "che ore sono"); out.bozza = [inviati.slice(), inp.value, $("#hme").textContent];
      via(() => { hudOn = false; inp.value = "bozza"; nativeTries = 3; }); evento("no-speech"); out.zitto = [inviati.slice(), inp.value];
      via(() => { hudOn = false; inp.value = "bozza"; }); evento("", "e poi"); out.dettata = [inviati.slice(), inp.value];
      via(); window.vabsNative.onresult("cancella"); hudOn = false; hudTurn++; window.vabsNative.onend(); out.esce = [inviati.slice(), inp.value];
      via(); evento("error-11"); busy = true; stati = 0; poi(); out.risposta_di_altri = [ascolti, stati];
      const ferma = e => { via(); nativeMic(); evento(e); return [ascolti, coda.length, fallito.length]; }; out.fermo = [ferma("no-speech"), ferma("error-11")];
      via(); window.vabsNative.onresult("ciao"); nativeMic(); evento(""); out.finito = inviati.slice();
      via(); evento("error-11"); nativeMic(); evento(""); out.fermato_a_mano = [ascolti, coda.length];""",
             r"""let ascolti = 0, stati = 0, hudTurn = 0, vc = null, followUp = false, dictated = false; const fine = [], coda = [], attese = [], inviati = [], fallito = [];
      globalThis.setTimeout = (f, t) => { attese.push(t); coda.push(f); return f; }; globalThis.clearTimeout = f => { const i = coda.indexOf(f); if (i >= 0) coda.splice(i, 1); };
      window.webkitSpeechRecognition = class {}; window.VabsNative = {listen() { ascolti++; }, stop() {}};
      function hudFail(t) { fallito.push(t); } function hudState() { stati++; } function wakeStop() {} function wakeStart() {} function vcEnd(t) { fine.push(t); }
      async function send(t) { inviati.push(t ?? inp.value); if (t == null) inp.value = ""; }
      """ + _cut("const SR = window.VabsNative", '$("#mic").onclick'))
    if not o:
        return
    assert o["sr"] is None   # nell'app ascolta solo il sistema: le WebView recenti hanno anche il loro riconoscimento
    assert o["riprova"] == [[1, [500], [], [], []], [2, [500], ["ciao"], [], []]], o["riprova"]
    assert o["quattro"] == [[4, [500] * 3, [], ["🎤 Microfono non disponibile (error-11)"], ["Microfono non disponibile"]], 0], o["quattro"]
    assert o["casella"] == [[2, [500], [], [], []], "bozza"], o["casella"]
    assert o["rete"] == [1, [], [], ["🎤 Microfono non disponibile (error-2)"], ["Microfono non disponibile"]], o["rete"]
    assert o["replica"] == [[1, [], [], [], []], False] and o["replica11"] == [2, [500], [], [], []], o   # riaperto da solo dopo una risposta: se non dici niente si chiude e basta
    assert o["silenzio"] == [4, [250] * 3, [], [], ["Non ho sentito"]], o["silenzio"]
    assert o["occupato"] == 2 and o["risponde"] == 1, o   # nella casella si detta anche mentre risponde; nello schermo della voce no: sentirebbe sé stesso
    # il pezzo già sentito quando il microfono si scollega non è una richiesta: partiva da solo, tagliato («cancella la cartella…» senza il resto)
    guasto = ["🎤 Microfono non disponibile (error-11)"]
    assert o["spezzata"] == [[1, [], [], guasto, ["Microfono non disponibile"]], ""], o["spezzata"]
    assert o["spezzata_casella"] == [[1, [], [], ["🎤 Microfono non disponibile (error-8)"]], "bozza e poi"], o["spezzata_casella"]   # resta lì da completare
    assert o["si_tagliato"] == [[""], 0], o["si_tagliato"]   # «sì… no, aspetta» tagliato a «sì» non approva niente: si richiede
    assert o["sino_nascosto"] == [1, [""], 0], o["sino_nascosto"]   # app in secondo piano: la domanda va avanti (e dopo 3 volte annulla), non resta appesa
    # lo schermo della voce non tocca la casella: una bozza mai inviata partiva insieme alle parole dette
    assert o["bozza"] == [["che ore sono"], "bozza", "che ore sono"], o["bozza"]
    assert o["zitto"] == [[], "bozza"] and o["dettata"] == [["bozza e poi"], ""], o   # nella casella si detta in coda alla bozza; se non si dice niente non parte
    assert o["esce"] == [[], ""], o["esce"]   # uscire mentre si parla è un ripensamento: prima il pezzo già detto partiva
    assert o["fermo"] == [[1, 0, 0], [1, 0, 0]] and o["finito"] == ["ciao"], o   # un tocco per fermare ferma: prima, se non avevi parlato, si riaccendeva da solo fino a 3 volte
    assert o["risposta_di_altri"] == [1, 1], o["risposta_di_altri"]   # un altro dispositivo ha chiesto qualcosa: non riascolta e non resta scritto «Ti ascolto»
    assert o["fermato_a_mano"] == [2, 0], o["fermato_a_mano"]   # riaperto e fermato a mano durante l'attesa: la riprova di prima non riaccende il microfono
    h = _run(r"""
      hudOn = true; hudMsg("Microfono negato"); hudState(); const prima = $("#hmsg").textContent; hudState("listen"); out.avviso = [prima, $("#hmsg").textContent, $("#hst").textContent];""",
             r"""let rec = null, hudErr = null; const wakeOn = false, SR = null, FLAT = false, wakePhrase = "x"; globalThis.scrollTo = () => {};
      """ + _cut("function hudState(st) {", "function enterHud() {"))
    assert h["avviso"] == ["Microfono negato", "", "Ti ascolto"], h   # l'avviso vecchio sparisce quando ricomincia ad ascoltare
    assert o["uscito"] == [1, 0] and o["sino"] == [2, 0], o # uscito mentre aspettava: non riapre il microfono; un Sì/No a voce non conta come risposta


def test_frase_spezzata_nel_browser():
    """fix271: la stessa regola nel browser: con un guasto del microfono il pezzo già sentito non parte e non vale come Sì."""
    from tests.test_fix265 import _cut, _run
    o = _run(r"""
      const via = f => { reset(CHAT); inviati.length = fallito.length = fine.length = 0; followUp = false; vc = rec = null; hudOn = true; f && f(); $("#mic").onclick(); };
      const evento = (err, testo) => { const r = rec; if (testo) r.onresult({results: [[{transcript: testo}]]}); if (err) r.onerror({error: err}); r.onend(); return [inviati.slice(), inp.value, fallito.slice(), fine.slice()]; };
      via(); out.bene = evento("", "ciao"); via(); out.rete = evento("network", "cancella la cartella");
      via(() => { hudOn = false; }); out.casella = evento("network", "cancella la"); via(() => { vc = {id: "x"}; busy = true; }); out.sino = evento("network", "sì");
      via(() => { vc = {id: "x"}; busy = true; }); out.sino_bene = evento("", "sì"); via(); out.fermato = evento("aborted", "ciao");""",
             r"""let vc = null, hudTurn = 0, followUp = false, dictated = false; const inviati = [], fallito = [], fine = [];
      window.webkitSpeechRecognition = class { start() {} stop() {} }; window.isSecureContext = true;
      function hudFail(t) { fallito.push(t); } function hudState() {} function wakeStop() {} function wakeStart() {} function vcEnd(t) { fine.push(t); }
      async function send(t) { inviati.push(t ?? inp.value); if (t == null) inp.value = ""; }
      """ + _cut("const SR = window.VabsNative", "// Ascolto della frase di avvio"))
    if o:
        assert o["bene"] == [["ciao"], "", [], []] and o["fermato"][0] == ["ciao"], o
        assert o["rete"] == [[], "", ["Microfono non disponibile"], []] and o["casella"][:2] == [[], "cancella la"], o
        assert o["sino"][3] == [""] and o["sino_bene"][3] == ["sì"], o


def test_uscire_dallo_schermo_della_voce_annulla():
    """fix271: uscendo con un Sì/No in attesa il microfono si riapriva da solo, fuori dallo schermo della voce; rientrando subito partivano le parole lasciate a metà."""
    from tests.test_fix265 import _cut, _run
    o = _run(r"""
      const via = () => { reset(CHAT); ascolti = coda.length = inviati.length = 0; vc = rec = null; nativeTries = 0; followUp = false; enterHud(); }, poi = () => { while (coda.length) coda.shift()(); };
      via(); busy = true; vc = {id: "x", tries: 0, timer: null}; sayDone(); poi(); out.dentro = ascolti;
      via(); busy = true; vc = {id: "x", tries: 0, timer: null}; sayDone(); exitHud(); poi(); out.uscito = [ascolti, vc];
      via(); nativeMic(); let n = window.vabsNative; n.onresult("parole lasc"); exitHud(); enterHud(); n.onresult("parole lasciate"); n.onend(); out.rientro = [inviati.slice(), $("#hme").textContent, inp.value];
      nativeMic(); n = window.vabsNative; n.onresult("nuove"); n.onend(); out.nuove = [inviati.slice(), $("#hme").textContent];""",
             r"""let vc = null, dictated = false, ascolti = 0; const coda = [], inviati = [], wakeOn = false, FLAT = false, wakePhrase = "x"; globalThis.scrollTo = () => {}; window.isSecureContext = true;
      globalThis.setTimeout = f => { coda.push(f); return f; }; window.VabsNative = {listen() { ascolti++; }, stop() {}}; $("#mic").onclick = () => nativeMic();
      function wakeStop() {} function wakeStart() {} function stopTalk() {} const speaking = () => false; function vcEnd() {} async function send(t) { inviati.push(t ?? inp.value); }
      """ + _cut("function sayDone() {", "const VOICES = ") + _cut("function vcClear()", "async function vcAnswer(") + _cut("let hudErr = null;", "setInterval(() => { if (hudOn)")
             + _cut("const SR = window.VabsNative", '$("#mic").onclick'))
    if o:
        assert o["dentro"] == 1 and o["uscito"] == [0, None], o   # la domanda resta nella chat, coi pulsanti
        assert o["rientro"] == [[], "", ""] and o["nuove"] == [["nuove"], "nuove"], o


def test_nell_app_il_microfono_si_apre_una_volta_sola():
    """fix271: nell'app il permesso lo chiede Android; aprire il microfono anche dalla pagina metteva l'audio in «chiamata» per 0,6 s prima di ogni conversazione."""
    from tests.test_fix265 import _cut, _run
    for app, volte in (("{}", 0), ("undefined", 1)):
        o = _run("let ttsAudio = null, volte = 0; const nav = {mediaDevices: {getUserMedia: async () => { volte++; return {getTracks: () => []}; }}}; Object.defineProperty(globalThis, 'navigator', {value: nav, configurable: true});"
                 f"window.VabsNative = {app}; hudOn = true; await voicePerms(); out.volte = volte;", "function hudFail() {} " + _cut("async function voicePerms() {", '$("#gVoice").onclick').replace("ttsAudio = ttsAudio || new Audio();", ""))
        assert not o or o["volte"] == volte, (app, o)
    j = (A / "src/it/vabs/app/MainActivity.java").read_text()
    assert "requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}" in j[j.index("void onCreate("):j.index("void onNewIntent(")]


def test_il_guasto_si_legge_nello_schermo_della_voce():
    """fix271: l'avviso arrivava col microfono ancora «acceso» e hudState lo cancellava subito: restava «In attesa», anche col microfono negato."""
    from tests.test_fix265 import _cut, _run
    finte = r"""let vc = null, hudTurn = 0, followUp = false, dictated = false; const wakeOn = false, FLAT = false, wakePhrase = "x"; globalThis.scrollTo = () => {}; window.isSecureContext = true;
      function wakeStop() {} function wakeStart() {} function vcEnd() {} async function send() {}
      """ + _cut("let hudErr = null;", "function enterHud() {")
    casi = r"""const caso = (err, f) => { reset(CHAT); hudOn = true; hudErr = rec = vc = null; followUp = false; nativeTries = 3; f && f(); parla(); const s = $("#hst").textContent; finisce(err); return [s, $("#hst").textContent]; };
      for (const e of ["error-2", "network", "not-allowed", "error-9", "no-speech", "aborted"]) out[e] = caso(e);
      out.replica = caso("no-speech", () => { followUp = true; });"""
    app = _run(r"const parla = nativeMic, finisce = e => { const n = window.vabsNative; n.onerror(e); n.onend(); };" + casi,
               "window.VabsNative = {listen() {}, stop() {}}; " + finte + _cut("const SR = window.VabsNative", '$("#mic").onclick'))
    web = _run(r"const parla = () => $('#mic').onclick(), finisce = e => { const r = rec; r.onerror({error: e}); r.onend(); }; let vecchio = globalThis.setTimeout; globalThis.setTimeout = () => 0;" + casi,
               "window.webkitSpeechRecognition = class { start() {} stop() {} }; " + finte + _cut("const SR = window.VabsNative", "// Ascolto della frase di avvio"))
    for o in (app, web):
        if o:
            assert o["error-2"] == o["network"] == ["Ti ascolto", "Microfono non disponibile"] and o["not-allowed"][1] == o["error-9"][1] == "Microfono negato", o   # 9 = Android: permesso mancante
            assert o["no-speech"][1] == "Non ho sentito" and o["aborted"][1] == "In attesa", o
            assert o["replica"][1] == "In attesa", o   # riaperto da solo dopo una risposta: se non dici niente si chiude in silenzio


def test_icona_e_indirizzo_nel_pannello():
    root = Path(__file__).resolve().parent.parent
    assert "ic_launcher" in (root / "android/AndroidManifest.xml").read_text()
    assert (root / "android/res/drawable/ic_launcher.xml").is_file()
    h = (root / "vabs/web_static/index.html").read_text()
    assert 'id="phUrl"' in h and "dal 2027" not in h
    # add(cls, html, raw): raw=true mostra i tag come testo → le card con HTML non devono passarlo
    assert "pwaNow" not in h   # fix154c: pulsante «suggerimento» tolto
    assert 'case "device_ask": case "device_new": break;' in h   # niente card in chat, resta la notifica push
    assert 'T("Annulla")}</button></div>`);' in h
    import re as _re
    assert not _re.search(r'add\("card", `[^;]*`, true\);', h), 'card con HTML e raw=true'
    assert "overflow-wrap:anywhere" in h
    assert "flex-wrap:nowrap;overflow-x:auto" in h and 'id="phTok"' in h   # fix154: chips su una riga, token nel pannello


def test_assistente_ha_recognition_service():
    m = (A / "AndroidManifest.xml").read_text()
    x = (A / "res/xml/interaction_service.xml").read_text()
    assert "VabsRecognitionService" in m and "android.speech.RecognitionService" in m
    assert 'android:recognitionService="it.vabs.app.VabsRecognitionService"' in x
    assert "supportsLaunchVoiceAssistFromKeyguard" in x
    assert (A / "src/it/vabs/app/VabsRecognitionService.java").exists()


def test_webview_fidata_solo_origine_completa():
    j = (A / "src/it/vabs/app/MainActivity.java").read_text()
    assert "host.equals" not in j and "getOrigin().getHost()" not in j      # mai il solo nome host
    assert "static String originOf" in j and "getPort()" in j               # schema+host+porta
    assert "RESOURCE_AUDIO_CAPTURE" in j and "req.grant(req.getResources())" not in j   # solo microfono
    assert "shouldInterceptRequest" in j and "403" in j                    # niente iframe/sottorisorse esterne col ponte
    assert j.count("trusted()") >= 3                                       # il ponte controlla la pagina corrente
    m = (A / "AndroidManifest.xml").read_text()
    assert "category.DEFAULT" in m and "@xml/recognition_service" in m
    assert (A / "res/xml/recognition_service.xml").exists()
    assert "frame-src 'none'" in (ROOT / "vabs/webui.py").read_text()          # il ponte è visibile ai frame: la pagina non ne ha
    assert "NON è un riconoscitore" in (A / "README.md").read_text()


def test_icona_web_e_la_v_dell_app():
    """L'icona della PWA è la stessa «V» azzurra dell'app Android (vettoriale), centrata e nella zona sicura."""
    from vabs import webui
    import struct, zlib
    png = webui.icon_png(192)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and webui.icon_png(192) is png      # in cache
    raw = zlib.decompress(b"".join(png[i + 8:i + 8 + struct.unpack(">I", png[i:i + 4])[0]] for i in range(8, len(png)) if png[i + 4:i + 8] == b"IDAT"))
    px = lambda x, y: tuple(raw[y * (192 * 3 + 1) + 1 + x * 3:][:3])
    assert px(2, 2) == (8, 13, 24)                                    # sfondo scuro negli angoli
    assert px(96, 118) == (34, 211, 238)                              # punta della V (azzurro; fix165: V più piccola + «w» sotto)
    assert (webui._V_POLY[0], webui._V_POLY[-1]) == ((30, 32), (48, 82))
    xml = (ROOT / "android/res/drawable/ic_launcher.xml").read_text()
    assert "M30,32 L42,32 L54,68 L66,32 L78,32 L60,82 L48,82 Z" in xml

def test_ponte_non_chiama_webview_dal_thread_del_ponte():
    """Il ponte (saveBegin/saveChunk/saveEnd) gira sul thread JavaBridge: WebView.getUrl() lì lancia un'eccezione e il download falliva.
    trusted() deve usare l'ultimo indirizzo visto quando NON è sul thread dell'interfaccia."""
    src = next(Path(__file__).resolve().parent.parent.glob("android/src/**/MainActivity.java")).read_text()
    i = src.index("private boolean trusted()")
    body = src[i:i + 600]
    assert "getMainLooper" in body and "seenUrl" in body, body
    for hook in ("onPageStarted", "doUpdateVisitedHistory", "onPageFinished"):
        assert hook in src
    assert src.count("seenUrl = ") >= 3

def test_badge_notifiche_e_trasparente():
    """La barra di stato di Android usa solo il canale alfa: il badge deve essere RGBA con sfondo trasparente (non un quadrato pieno)."""
    import zlib
    from vabs import webui
    b = webui.badge_png(96)
    assert b[:8] == b"\x89PNG\r\n\x1a\n" and b[25] == 6, "serve colore RGBA (tipo 6)"
    raw = zlib.decompress(b[b.index(b"IDAT") + 4:b.index(b"IEND") - 8])
    st = 96 * 4 + 1
    al = [raw[y * st + 1 + x * 4 + 3] for y in range(96) for x in range(96)]
    assert al[0] == 0 and al[-1] == 0, "gli angoli devono essere trasparenti"
    assert 0.03 < sum(a > 0 for a in al) / len(al) < 0.35, "la «V» occupa solo una parte"
    sw = (Path(webui.__file__).parent / "web_static" / "sw.js").read_text()
    assert 'badge: "/badge-96.png"' in sw and 'badge: "/icon-192.png"' not in sw


def test_fix232_schermate_android_anche_in_inglese():
    """Emulatore in inglese: la schermata di collegamento era solo in italiano."""
    import re
    j = next(Path(__file__).resolve().parent.parent.glob("android/src/**/MainActivity.java")).read_text()
    shown = re.findall(r"(?:makeText\([^,]+,|setText\(|askAddress\()\s*(.*)", j)
    assert shown and 'getLanguage()) ? it : en' in j
    for code in shown:
        if re.search(r'"[^"]*[a-zà-ù]{3} [a-zà-ù]', code):
            assert "tr(" in code, code[:120]


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix153: {ok}/{len(ts)} OK")
