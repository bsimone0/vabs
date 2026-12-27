"""fix209: stato voce grande, card download dominante, metadati di turno comprimibili, menu Aspetto."""
import sys
from pathlib import Path

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


h = Path("vabs/web_static/index.html").read_text()
from vabs import i18n_en

check("HUD: stato + suggerimento (#hst, #hhint)", 'id="hst"' in h and 'id="hhint"' in h)
check("HUD: stato errore (non ho sentito / microfono negato / non disponibile)",
      all(x in h for x in ('"Non ho sentito"', '"Microfono negato"', '"Microfono non disponibile"', "function hudFail(", "function micFail(")))
check("HUD: suggerimento d'azione", all(x in h for x in ("Consentilo nelle impostazioni, poi tocca di nuovo", "Controlla il microfono e tocca di nuovo", "tocca per fermare")))
check("HUD: errore cancellato al prossimo stato", "if (st) hudErr = null;" in h)
check("HUD: layout invariato (inset/100dvh dei fix159)", "100dvh" in h and "scrollTo(0, 0)" in h)
check("download: pulsante dominante ciano, percorso, annulla discreto",
      'class="dlgo"' in h and ".card.dl .dlgo{" in h and "#26c6da" in h and "dlpath" in h and "e.path || e.rel" in h)
check("download: handler invariato (data-k go/no)", 'data-k="go"' in h and 'b.dataset.k === "no"' in h)
check("metadati comprimibili con ⓘ, chiusi di serie", "function addMeta(" in h and ".sys.meta.open .mdet{display:block}" in h and ".sys.meta .mdet{display:none" in h)
check("avvisi veri non nascosti", "isMeta(e.text)" in h and "⚠|⊘|🔔" in h)
check("Colori e Lingua: nello stesso riquadro, chiuso di serie", (o := h[h.index('<section data-o="aspetto" hidden>'):]) and 0 < o.index('id="themes" aria-label="Tavolozza"') < o.index('id="langs"') < o.index("</section>") and h.count('data-opts="aspetto"') == 3)
check("selettori JS intatti", 'querySelectorAll("#langs button")' in h and 'const thBox = $("#themes")' in h and "localStorage.vabsTheme = k" in h)
for k in ("Elaboro", "Non ho sentito", "Microfono negato", "Microfono non disponibile", "Consentilo nelle impostazioni, poi tocca di nuovo", "Controlla il microfono e tocca di nuovo", "dettagli del turno", "Aspetto e lingua", "Lingua", "Colori"):
    check("EN: " + k, k in i18n_en.WEB)
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
