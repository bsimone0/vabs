"""fix287 — install.ps1 -Voice su un PC senza winget (Windows 11 vero, 29/12/2026): lo script moriva a metà, prima del modello, dell'icona e
del controllo finale. Ora avvisa e va avanti. E sul telefono vero: un dispositivo approvato dal terminale, rientrando nell'app, teneva per 25 secondi
i pulsanti da ospite sopra quelli da admin, senza Code. Niente rete."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PS = (ROOT / "install.ps1").read_text(encoding="utf-8")
HTML = (ROOT / "vabs" / "web_static" / "index.html").read_text(encoding="utf-8")


def _blocco(testo: str, da: int) -> str:
    """Il blocco { … } che si apre dalla posizione «da», graffe comprese."""
    i = testo.index("{", da)
    n = 0
    for j in range(i, len(testo)):
        n += (testo[j] == "{") - (testo[j] == "}")
        if n == 0:
            return testo[i:j + 1]
    raise AssertionError("graffe non chiuse")


def test_winget_solo_se_esiste() -> None:
    """Con ErrorActionPreference=Stop un comando che manca ferma tutto: ogni «& winget» sta dentro il controllo."""
    assert '$ErrorActionPreference = "Stop"' in PS
    m = re.search(r"if \(Get-Command winget -ErrorAction SilentlyContinue\)", PS)
    assert m, "manca il controllo di winget"
    dentro = _blocco(PS, m.end())
    assert dentro.count("& winget") == PS.count("& winget") == 1


def test_senza_winget_avvisa_e_va_avanti() -> None:
    m = re.search(r"if \(Get-Command winget -ErrorAction SilentlyContinue\)", PS)
    assert m
    dopo = PS[PS.index(_blocco(PS, m.end())) + len(_blocco(PS, m.end())):]
    assert dopo.lstrip().startswith("else")
    altro = _blocco(dopo, 0)
    assert "Warn" in altro and "ffmpeg" in altro and "Die" not in altro and "exit" not in altro
    resto = dopo[dopo.index(altro) + len(altro):]
    for pezzo in ("WhisperModel('small'", "--app-installa", "--diagnostica"):
        assert pezzo in resto, pezzo


def test_solo_ascii() -> None:
    """PowerShell 5.1 legge un file senza BOM con la codepage del PC: un accento diventerebbe illeggibile."""
    assert PS.isascii()


def test_approvato_pulsanti_da_admin_subito() -> None:
    """chooseMode vera in node: da ospite ad admin il tipo si chiede subito, prima di aprire la pagina; se la rete manca si apre lo stesso."""
    node = shutil.which("node")
    if not node:
        print("  (node non c'è: prova saltata)"); return
    vera = HTML[HTML.index("async function chooseMode() {"):HTML.index("function openBg()")]
    r = subprocess.run([node, "-"], input="""
      let role, hudOn = false, guestShown, cmdsLoaded = true, giri, stato; const out = [];
      const document = {body: {dataset: {}, classList: {remove() {}}}}, localStorage = {};
      const add = () => {}, loadCmds = () => {}, tabs = () => {}, exitHud = () => {}, gate = () => giri.push("gate"), enterGuest = () => giri.push("ospite");
      const loadRole = async () => role, openPage = () => giri.push("pagina:" + document.body.dataset.kind);
      const api = async p => { giri.push(p); if (!stato) throw new Error("rete"); return stato; };
      const kindSeen = s => { document.body.dataset.kind = s.guest ? "guest" : s.kind; };
    """ + vera + """
      (async () => {
        for (const [r, prima, s] of [[{admin: true}, "guest", {kind: "code", cwd: "/x"}], [{admin: true}, "guest", null], [{admin: true}, "chat", {kind: "code", cwd: "/x"}],
                                     [{guest: true, logged: true}, "guest", {guest: true}]]) {
          role = r; guestShown = prima === "guest"; document.body.dataset.kind = prima; stato = s; giri = []; await chooseMode(); out.push(giri);
        }
        console.log(JSON.stringify(out));
      })();
    """, capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-600:]
    assert json.loads(r.stdout) == [["/api/state", "pagina:code"], ["/api/state", "pagina:guest"], ["pagina:chat"], ["ospite"]], r.stdout


def main() -> int:
    prove = [f for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    ok = 0
    for f in prove:
        try:
            f(); ok += 1
        except Exception:  # noqa: BLE001 - si contano tutte
            print(f"FAIL {f.__name__}"); traceback.print_exc()
    print(f"test_fix287: {ok}/{len(prove)}")
    return 0 if ok == len(prove) else 1


if __name__ == "__main__":
    raise SystemExit(main())
