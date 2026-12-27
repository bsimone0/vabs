"""fix252: «indietro» dell'app Android chiude i pannelli, icona di spegnimento visibile ovunque, niente azzeramento già passato.

Esegui: python -m tests.test_fix252
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

from tests import stubs  # noqa: F401
from vabs import usage

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs/web_static/index.html").read_text(encoding="utf-8")
JAVA = ROOT / "android/src/it/vabs/app/MainActivity.java"

DOM = """
const els = {};
function $(s) { const k = s.slice(1); return els[k] = els[k] || {style: {display: "none"}, c: new Set(),
  classList: {contains: x => els[k].c.has(x), remove: x => els[k].c.delete(x)}}; }
const window = {}, role = {admin: true}; let hudOn = false, uscite = 0, scelte = 0;
function exitHud() { hudOn = false; uscite++; } function chooseMode() { scelte++; }
"""
CASES = """
const out = {};
out.niente = window.vabsBack();
for (const id of ["diffs", "notes", "devs", "usage", "opts"]) { $("#" + id).style.display = "flex"; out[id] = [window.vabsBack(), $("#" + id).style.display, window.vabsBack()]; }
$("#pcb").c.add("show"); out.pcb = [window.vabsBack(), $("#pcb").c.has("show")];
let barra = true; window.sideBack = () => { const era = barra; barra = false; return era; }; $("#devs").style.display = $("#opts").style.display = "flex"; hudOn = true;
out.ordine = [window.vabsBack(), $("#devs").style.display, $("#opts").style.display, window.vabsBack(), $("#opts").style.display, barra, window.vabsBack(), barra, hudOn, window.vabsBack(), hudOn, window.vabsBack()]; out.uscite = [uscite, scelte];
role.admin = false; hudOn = true; out.ospite = [window.vabsBack(), hudOn, scelte];
$("#gate").c.add("show"); out.password = window.vabsBack();
console.log(JSON.stringify(out));
"""


def test_indietro_chiude_un_livello_alla_volta():
    m = re.search(r"window\.vabsBack = \(\) => \{.*?\n\};\n", HTML, re.S)
    assert m
    if not shutil.which("node"):
        print("  (node assente: comportamento non provato)")
        return
    r = subprocess.run(["node", "-e", DOM + m.group(0) + CASES], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["niente"] is False and o["password"] is False             # niente da chiudere: l'app esce
    assert all(o[k] == [True, "none", False] for k in ("diffs", "notes", "devs", "usage", "opts")), o
    assert o["pcb"] == [True, False] and o["ospite"] == [True, False, 1], o   # chi non è admin, uscendo da Parla, ritrova la sua pagina
    assert o["ordine"] == [True, "none", "flex", True, "none", True, True, False, True, True, False, False] and o["uscite"] == [1, 0], o   # Dispositivi, il pannello da cui si era aperto, la barra delle chat, Parla; poi l'app esce


def test_app_chiede_alla_pagina_e_non_resta_bloccata():
    if not JAVA.is_file():
        return
    body = JAVA.read_text(encoding="utf-8").split("public void onBackPressed()", 1)[1].split("@Override", 1)[0]
    assert "window.vabsBack&&window.vabsBack()" in body and "postDelayed(leave" in body and "isAttachedToWindow" in body


def test_icona_spegnimento_senza_simbolo_mancante():
    for f in ("vabs/web_static/index.html", "vabs/webui.py", "vabs/i18n_web.py", "vabs/i18n_en.py"):
        t = (ROOT / f).read_text(encoding="utf-8")
        assert not re.search(r"""[>"']⏻ """, t), f
    assert re.search(r'<button id="cOff"><svg class="ic".*?</svg><span>Spegni PC</span></button>', HTML)   # fix272: icona disegnata, non un simbolo che nel font può mancare
    assert (ROOT / "vabs/i18n_web.py").read_text(encoding="utf-8").count("'Spegni PC': ") == 4


def test_chat_scorre_in_fondo_quando_si_invia_o_si_entra():
    assert "function toEnd() { log.scrollTop = log.scrollHeight; }" in HTML
    send = HTML.split("async function send(text, viaVoice = false) {", 1)[1]
    assert send.index("toEnd();") < send.index('api("/api/send"')
    assert "const why = await setKind(k); openPage(); toEnd();" in HTML and HTML.count("await enterKind(") == 1   # password appena messa (fix265: una strada sola)
    assert "toEnd();" in HTML.split("function exitHud() {", 1)[1].split("\n", 1)[0]   # tornando da Parla


def test_note_dentro_lo_schermo():
    """«.screen input» allarga ogni campo: senza eccezione la casella «tutti» usciva dallo schermo."""
    assert "#notes input[type=checkbox]{width:auto" in HTML and "#notes #nQ,#notes #nNew{width:auto;min-width:0}" in HTML


def test_finestra_scaduta_senza_data_passata():
    now = time.time()
    q = usage._quota(SimpleNamespace(paused_until=0, quota={"windows": {
        "five_hour": {"utilization": 0.5, "resetsAt": now - 3600}, "seven_day": {"utilization": 0.11, "resetsAt": now + 3600}}}))
    w = {x["name"]: x for x in q["windows"]}
    assert w["5 ore"]["used"] == 0 and w["5 ore"]["resets_at"] == 0
    assert w["7 giorni"]["used"] == 0.11 and w["7 giorni"]["resets_at"] > now
    assert "w.resets_at ? ` · si azzera" in HTML


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix252: {ok}/{len(ts)} OK")
