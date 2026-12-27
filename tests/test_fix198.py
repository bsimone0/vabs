"""test_fix198 — Sì/No a voce per l'admin nella modalità PARLA (spenti di serie, solo richieste idonee decise dal server)."""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
__import__("tests.stubs")  # noqa: F401,E402
from vabs import roles, voiceconfirm, webui  # noqa: E402


def test_idoneita_decisa_dal_server():
    e = voiceconfirm.eligible
    assert e("Copiare cartella in Documenti", "da: /x\na: Documenti/cartella")
    assert e("Creare note.txt", "diff")
    assert e("Eseguire questo comando? Da confermare: mv", "$ mv ~/progetti/a ~/Documenti/a\n\nMotivo: fuori cartella")
    assert e("Eseguire questo comando?", "$ mkdir -p ~/Documenti/nuova")
    for t, d in [
        ("Eseguire questo comando?", "$ rm -rf ~/Documenti/a"),
        ("Eseguire questo comando?", "$ mv a b && rm c"),
        ("Eseguire questo comando?", "$ mv a b\n⚠ NON recuperabile: b"),
        ("Eseguire questo comando?", "$ sudo mv a b"),
        ("Eseguire questo comando?", "$ cat x > y"),
        ("Eseguire questo comando?", "$ mv $(whoami) b"),
        ("Schermo — click", "x"), ("Aggiungere il provider 'x'?", "x"), ("Aggiungere la chiave di groq?", "x"),
        ("Programmare questo lavoro?", "x"), ("Accesso alla rete: x", "x"), ("Claude vuole eseguire un comando", "x"),
        ("Togliere la chiave di groq?", "x"), ("Installare la skill di terzi «x»?", "x"),
        ("Modificare a.py", "⚠ NON recuperabile con «annulla»"),
    ]:
        assert not e(t, d), (t, d)


def _ui(data: Path):
    pushed: list = []

    class Hub:
        def push(self, kind, **kw):
            pushed.append((kind, kw))
    ui = webui.WebUI.__new__(webui.WebUI)
    ui.hub = Hub(); ui.redact = lambda s: s; ui.pending = {}; ui.choices = {}; ui.voice_cids = set()
    ui.deny_confirms = False; ui._notify_tasks = set(); ui.push_data = data
    return ui, pushed


def test_spento_di_serie_poi_acceso_e_risposta_a_voce():
    from vabs import push
    old = push.notify_bg
    push.notify_bg = lambda *a, **k: None
    try:
        with tempfile.TemporaryDirectory() as t:
            data = Path(t)
            assert roles.voice_confirm_enabled(data) is False           # spento di serie

            async def run(on: bool, ok_voice: bool) -> tuple[bool, list]:
                if on:
                    roles.set_voice_confirm(data, True)
                ui, pushed = _ui(data)
                task = asyncio.get_running_loop().create_task(ui.confirm("Copiare a in Documenti", "da: a\na: Documenti/a"))
                await asyncio.sleep(0.05)
                ev = [kw for k, kw in pushed if k == "confirm"][0]
                assert ev["voice_ok"] is on
                assert ui.answer(ev["id"], True, voice=True) is on      # «sì» a voce: solo se acceso e idonea
                if not on:
                    assert ui.answer(ev["id"], False, voice=True) is True   # un «no» a voce vale sempre
                res = await asyncio.wait_for(task, 2)
                return res, pushed
            r, _ = asyncio.run(run(False, False))
            assert r is False
            r, _ = asyncio.run(run(True, True))
            assert r is True
            # richiesta NON idonea con l'opzione accesa: il «sì» a voce è rifiutato, il tocco funziona
            async def non_idonea() -> bool:
                ui, pushed = _ui(data)
                task = asyncio.get_running_loop().create_task(ui.confirm("Aggiungere il provider 'x'?", "x"))
                await asyncio.sleep(0.05)
                ev = [kw for k, kw in pushed if k == "confirm"][0]
                assert ev["voice_ok"] is False
                assert ui.answer(ev["id"], True, voice=True) is False
                assert ui.answer(ev["id"], True) is True
                return await asyncio.wait_for(task, 2)
            assert asyncio.run(non_idonea()) is True
    finally:
        push.notify_bg = old


def test_endpoint_resta_admin_only_e_rifiuta_voce_spenta():
    src = (ROOT / "vabs" / "webui.py").read_text()
    i = src.index('if p == "/api/confirm"')
    blk = src[i:i + 900]
    assert "if not admin" in blk and "Sì/No a voce spenti" in blk and "voice=by_voice" in blk
    j = src.index('if p == "/api/admin/voice"')
    assert "if not admin" in src[j:j + 200] and "set_voice_confirm" in src[j:j + 500]
    roles_src = (ROOT / "vabs" / "roles.py").read_text()
    assert '"voice_confirm", False' in roles_src


def test_ingresso_voce_non_admin_resta_bloccato():
    src = (ROOT / "vabs" / "webui.py").read_text()
    assert "self.ui.deny_confirms = not admin" in src and "a voce non posso fare questo tipo di richieste" in src


def test_parser_sì_no_nel_browser():
    html = (ROOT / "vabs" / "web_static" / "index.html").read_text()
    for k in ('#cVConf', 'via: "voice"', "function vcParse", "function vcEnd(", "hudConfirm(e)", "role.voice_confirm && e.voice_ok"):
        assert k in html, k
    node = shutil.which("node")
    if not node:
        return
    i = html.index("const VC_NO"); j = html.index("function vcClear")
    code = ('const normTxt = t => t.toLowerCase().normalize("NFKD").replace(/[\\u0300-\\u036f]/g, "").replace(/[^a-z0-9 ]+/g, " ").split(/\\s+/).filter(Boolean).join(" ");\n'
            + html[i:j] + '\nconsole.log(JSON.stringify(process.argv.slice(1).map(vcParse)));')
    cases = ["sì", "Sì, procedi", "certo", "ok vai", "yes", "no", "no grazie", "annulla", "ferma tutto", "non lo so", "sì no",
             "sì però prima cancella tutto il resto", "", "forse", "il telegiornale dice che sì", "procedi pure grazie"]
    out = subprocess.run([node, "-e", code, *cases], capture_output=True, text=True, timeout=20)
    got = json.loads(out.stdout)
    want = ["yes", "yes", "yes", "yes", "yes", "no", "no", "no", "no", None, "no", None, None, None, None, "yes"]
    assert got == want, list(zip(cases, got, want))


def test_i18n_en_e_script_valido():
    en = (ROOT / "vabs" / "i18n_en.py").read_text()
    for k in ("Sì/No a voce", "in Parla rispondi «sì» o «no» a voce, solo per le azioni adatte. Vale anche il «sì» di chi ti sta vicino", "Vuoi che lo faccia? Dì sì o no.", "Nessuna risposta chiara: annullo."):
        assert k in en, k


def main() -> int:
    tests = [test_idoneita_decisa_dal_server, test_spento_di_serie_poi_acceso_e_risposta_a_voce,
             test_endpoint_resta_admin_only_e_rifiuta_voce_spenta, test_ingresso_voce_non_admin_resta_bloccato,
             test_parser_sì_no_nel_browser, test_i18n_en_e_script_valido]
    ok = 0
    for t in tests:
        try:
            t(); ok += 1; print("OK  ", t.__name__)
        except Exception:  # noqa: BLE001
            print("FAIL", t.__name__); traceback.print_exc()
    print(f"test_fix198: {ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    raise SystemExit(main())
