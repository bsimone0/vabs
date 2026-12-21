"""fix210: offer_file tollerante (candidati), evento download con path relativo, diagnostica voce senza audio."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


from vabs import attachments as A  # noqa: E402
from tests.test_fix175 import _box, _home  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    home = Path(d).resolve()
    for n in ("Scaricati", "Documenti", "Scrivania", ".ssh"):
        (home / n).mkdir()
    for i, rel in enumerate(("Scaricati/Relazione_Finale.pdf", "Documenti/relazione bozza.docx", "Scaricati/foto mare.jpg", "Scrivania/unico_file.txt")):
        f = home / rel; f.write_bytes(b"x" * 5); os.utime(f, (1000 + i * 10, 1000 + i * 10))
    (home / "Scaricati" / ".relazione_nascosta").write_bytes(b"x")
    (home / "Scaricati" / "relazione_link.pdf").symlink_to(home / ".ssh")
    old = _home(home)
    try:
        c = A.find_candidates("RELAZIONE")
        check("candidati case-insensitive, recente prima, no nascosti", [r for r, _ in c][:2] == ["Documenti/relazione bozza.docx", "Scaricati/Relazione_Finale.pdf"] and all("nascosta" not in r for r, _ in c))
        check("percorso quasi giusto: usa l'ultimo componente", [r for r, _ in A.find_candidates("/home/x/Scaricati/foto mare")] == ["Scaricati/foto mare.jpg"])
        check("senza estensione e con trattini", [r for r, _ in A.find_candidates("unico-file")] == ["Scrivania/unico_file.txt"])
        check("max 5", len(A.find_candidates("a", 5)) <= 5)
        offered = []
        with tempfile.TemporaryDirectory() as w:
            box = _box(w)
            box.offer = lambda rels, name, size: (offered.append((list(rels), name)) or True)
            r = asyncio.run(box.execute("offer_file", {"query": "foto"}))
            check("un solo candidato → offerto", r.ok and offered and offered[-1][0] == ["Scaricati/foto mare.jpg"])
            n = len(offered)
            r = asyncio.run(box.execute("offer_file", {"path": "Scaricati/relazione"}))
            check("più candidati → elenco con date, niente offerta", r.ok and len(offered) == n and "Scaricati/Relazione_Finale.pdf (" in r.text and "Documenti/relazione bozza.docx" in r.text and "quale" in r.text)
            r = asyncio.run(box.execute("offer_file", {"path": "Scrivania/unico"}))
            check("percorso parziale con un solo candidato → offerto", r.ok and offered[-1][0] == ["Scrivania/unico_file.txt"])
            r = asyncio.run(box.execute("offer_file", {"query": "inesistente123"}))
            check("nessuno → «Non trovato» con le cartelle", "Non trovato" in r.text and "Scaricati" in r.text and "Scrivania" in r.text)
            check("fuori cartelle / nascosti / link non offerti", not asyncio.run(box.execute("offer_file", {"path": "/etc/passwd"})).ok
                  and all("nascosta" not in x[0][0] and "link" not in x[0][0] for x in offered))
            check("query .ssh/.env non trova nulla", "Non trovato" in asyncio.run(box.execute("offer_file", {"query": ".env"})).text)
    finally:
        Path.home = old

# evento download: path relativo, mai assoluto
from vabs import webui  # noqa: E402
pushed = []


class _Hub:
    def push(self, kind, **kw):
        pushed.append((kind, kw))


fake = type("F", (), {"deny_confirms": False, "hub": _Hub()})()
webui.AgentSession.offer_file if hasattr(webui, "AgentSession") else None
cls = next((c for c in vars(webui).values() if isinstance(c, type) and "offer_file" in vars(c)), None)
check("webui ha offer_file", cls is not None)
if cls:
    cls.offer_file(fake, ["Scaricati/x.pdf"], "x.pdf", 3)
    check("evento download con path relativo", pushed and pushed[-1][1].get("path") == "Scaricati/x.pdf" and not pushed[-1][1]["path"].startswith("/"))
    cls.offer_file(fake, ["Scaricati/a.pdf", "Scaricati/b.pdf"], "z.zip", 3)
    check("ZIP: path = cartella", pushed[-1][1].get("path") == "Scaricati")

# diagnostica voce: nessun audio, esiti per OS
from vabs import diagnostics as D, osservice, voice  # noqa: E402
rows = D.check_voice()
areas = {c.area for c in rows}
check("diagnostica voce: tutte le aree", {"voce: registratore", "voce: trascrittore", "voce: sintesi", "voce: app"} <= areas and ({"voce: vosk"} <= areas or {"voce: modello"} <= areas) or rows[0].area == "voce")
check("livelli validi, rimedio dove avviso", all(c.level in (D.OK, D.WARN) and (c.level == D.OK or c.fix) for c in rows))
orig_cur, orig_rec, orig_unav = osservice.current, voice.recorder_cmd, voice.unavailable_reason
try:
    voice.unavailable_reason = lambda version=None: None
    voice.recorder_cmd = lambda: (_ for _ in ()).throw(voice.VoiceError("serve ffmpeg per il microfono: winget"))
    for osn, hint in (("win", "winget install ffmpeg"), ("mac", "brew install ffmpeg"), ("linux", "alsa-utils")):
        osservice.current = lambda o=osn: o
        rec = [c for c in D.check_voice() if c.area == "voce: registratore"]
        check(f"registratore assente su {osn}", rec and rec[0].level == D.WARN and hint in rec[0].fix)
    voice.recorder_cmd = lambda: ["ffmpeg"]
    check("registratore presente", [c for c in D.check_voice() if c.area == "voce: registratore"][0].level == D.OK)
    voice.unavailable_reason = lambda version=None: "python vecchio"
    check("Python 3.10: una riga informativa", len(D.check_voice()) == 1 and D.check_voice()[0].level == D.OK)
finally:
    osservice.current, voice.recorder_cmd, voice.unavailable_reason = orig_cur, orig_rec, orig_unav
check("check_voice dentro la diagnostica", "check_voice()" in Path("vabs/diagnostics.py").read_text())
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
