"""fix215: lingue web aggiuntive (es/fr/de/pt), logo senza scatti, temi piatti animati, pulsanti Lingua/Aspetto."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from tests import stubs  # noqa: F401
from vabs import i18n, memory
from vabs.i18n_en import WEB
from vabs.i18n_web import catalog

ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    if not cond:
        print("KO:", name)


h = Path("vabs/web_static/index.html").read_text(encoding="utf-8")
os.environ.pop("VABS_LANG", None)
PH = re.compile(r"\{\d+\}")
KEEP = re.compile(r"/(?:collega|spegni|telefono|cervello|allega)\b|V\.A\.B\.S|\./[\w./-]+|~/[\w./_-]+")
for code in i18n.EXTRA:
    cat = catalog(code)
    check(f"{code}: tutte le chiavi", set(cat) == set(WEB))
    check(f"{code}: segnaposto uguali", all(sorted(PH.findall(k)) == sorted(PH.findall(v)) for k, v in cat.items()))
    check(f"{code}: comandi e percorsi intatti", all(set(KEEP.findall(k)) <= set(KEEP.findall(v)) for k, v in cat.items()))
    check(f"{code}: nessuna catena di ritraduzione", all(v not in cat or cat[v] == v for v in cat.values()))
    i18n.use(code)
    check(f"{code}: pagina in {code}, server in inglese", i18n.web_lang() == code and i18n.lang() == "en")
    check(f"{code}: catalogo inviato", json.loads(i18n.web_catalog_json()).get("Elaboro") == cat.get("Elaboro"))
    check(f"{code}: ai modelli si chiede la lingua", i18n.EXTRA_NAME[code] in i18n.reply_rule())
    check(f"{code}: Accept-Language", i18n.from_accept(code + "-XX,en;q=0.5") == code)
i18n.use("it")
check("ritorno all'italiano", i18n.web_lang() == "it" and i18n.web_catalog_json() == "{}" and "italiano" in i18n.reply_rule())
check("pulse senza box-shadow", "@keyframes pulse{50%{transform:scale(1.08)}}" in h)
check("temi piatti animati", "animation:none!important;border-color" not in h and "@keyframes ripple" in h)
check("meno movimento rispettato", "@media (prefers-reduced-motion:reduce){*,*::after{animation:none!important}}" in h)
check("6 bandiere/lingue", all(f'data-l="{c}"' in h for c in ("en", "it", *i18n.EXTRA)))
check("JS: pagina non italiana tradotta", 'LANG !== "en"' not in h and 'const LANG = PAGE === "it" ? "it" : "en"' in h)
if shutil.which("node"):
    norm = next(x for x in h.splitlines() if x.startswith("const normTxt"))
    block = h[h.index("const VC_NO"):h.index("function vcClear")]
    for page, cases in {"es": {"sí": "yes", "claro adelante": "yes", "no": "no", "oui": None}, "fr": {"oui": "yes", "d'accord": "yes", "si": None, "non": "no", "pas ok": "no"},
                        "de": {"ja bitte": "yes", "nein": "no", "nicht ok": "no", "vielleicht": None}, "pt": {"sim": "yes", "não": "no", "talvez": None},
                        "it": {"sì": "yes", "oui": None, "non lo so": None}}.items():
        js = f'const PAGE="{page}";\n' + norm + "\n" + block + "\nconsole.log(JSON.stringify(process.argv.slice(1).map(vcParse)))"
        out = subprocess.run(["node", "-e", js, *cases], capture_output=True, text=True, timeout=30).stdout
        check(f"Sì/No a voce {page}", json.loads(out or "null") == list(cases.values()))
for said, note in {"recuerda que mi gato se llama Tom": "mi gato se llama Tom", "retiens que je pars lundi": "je pars lundi",
                   "merk dir, dass ich Montag fahre": "ich Montag fahre", "lembra-te que saio segunda": "saio segunda"}.items():
    check("ricorda: " + said.split()[0], memory.remember_request(said) == note)
check("promemoria non scambiati per note", memory.remember_request("lembra-me de ligar amanhã") is None)
check("voce del browser assente o muta: l'HUD va avanti", 'if (hudOn) sayDone(); return; }' in h and "speechSynthesis.cancel(); finish();" in h)
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
