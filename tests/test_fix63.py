"""
test_fix63 (P2) — app web: la risposta a voce solo se la richiesta è arrivata a voce (microfono o modo VOCE).
Testo scritto → nessuna voce (e la lettura in corso si ferma). Esegue la logica vera di index.html con node.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "vabs" / "web_static" / "index.html").read_text(encoding="utf-8")


def _send_head() -> str:
    m = re.search(r"async function send\(text, viaVoice = false\) \{\n(.*?)\n  if \(voiceCommand", HTML, re.S)
    assert m, "send() senza viaVoice"
    return m.group(1)


def _run(ttsOn, hudOn, viaVoice, dictated):
    decl = re.search(r"const voiceReply = .*?;", HTML).group(0)
    js = f"""
let ttsOn={json.dumps(ttsOn)}, hudOn={json.dumps(hudOn)}, lastVoice=false, dictated={json.dumps(dictated)}, stopped=0;
const stopTalk=()=>stopped++; const $=()=>({{value:""}});
{decl}
function head(text, viaVoice) {{ {_send_head()} }}
head("ciao", {json.dumps(viaVoice)});
console.log(JSON.stringify({{speak: voiceReply(), stopped, dictated}}));
"""
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_scritto_niente_voce():
    r = _run(True, False, False, False)
    assert r["speak"] is False and r["stopped"] == 1


def test_microfono_voce():
    assert _run(True, False, True, False)["speak"] is True
    r = _run(True, False, False, True)   # dettato e poi Invia a mano
    assert r["speak"] is True and r["dictated"] is False


def test_hud_sempre_voce_e_interruttore():
    assert _run(False, True, False, False)["speak"] is True
    assert _run(False, False, True, False)["speak"] is False   # 🔇 spento: niente voce


def test_collegamenti():
    assert "send(inHud ? t : undefined, true)" in HTML   # fine dettato → invio vocale (fix271: nello schermo della voce solo le parole dette)
    assert "dictated = true;" in HTML and "if (!voiceReply() ||" in HTML


if __name__ == "__main__":
    if not shutil.which("node"):
        print("test_fix63: node assente, SALTATO"); sys.exit(0)
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix63: {len(tests)}/{len(tests)} OK")
