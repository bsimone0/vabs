"""fix300: risposte leggibili nell'app (titoli, elenchi, tabelle, corsivo, citazioni, collegamenti) senza aprire strade a un testo ostile. Avvio: python -m tests.test_fix300"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

from tests.test_fix265 import HTML, _cut
from vabs import tts
from vabs.i18n_en import WEB
from vabs.i18n_web import catalog

CH = chr(64)   # scritta così l'esportazione non la scambia per un indirizzo email
NODE = shutil.which("node")
FINTI = """const log = {addEventListener: (k, f) => { on[k] = f; }}, on = {}, asked = [], aperti = []; let si = true, scelto = "";
const T = s => s, getSelection = () => scelto, ask = async t => { asked.push(t); return si; };
const document = {createElement: () => ({click() { aperti.push([this.href, this.target, this.rel]); }, remove() {}}), body: {appendChild() {}}};
"""


def js(casi: str, dati=None):
    code = FINTI + _cut("function esc(s) {", "function stick() {") + _cut("const plain = t =>", "let hudErr = null;") + \
        f"\nconst D = {json.dumps(dati)};\n(async () => {{ {casi} }})().then(v => console.log(JSON.stringify(v))).catch(e => {{ console.error(e); process.exit(1); }});"
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "p.js"; f.write_text(code, encoding="utf-8")
        r = subprocess.run([NODE, str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def rendi(*testi): return js("return D.map(md);", testi)


def uguali(casi):
    for (testo, atteso), h in zip(casi.items(), rendi(*casi)): assert h == atteso, f"\n{testo!r}\n→ {h}\n≠ {atteso}"


def nudo(h):
    import html
    return html.unescape(re.sub(r"<[^>]+>", "", h))


def test_blocchi():
    uguali({
        "# Titolo #\ntesto": "<h3>Titolo</h3><p>testo</p>", "###### sei": "<h6>sei</h6>", "# Linguaggio C#": "<h3>Linguaggio C#</h3>",
        "uno\ndue\n\ntre": "<p>uno\ndue</p><p>tre</p>", "a\n\n---\n\nb": "<p>a</p><hr><p>b</p>", "> cita\n> due\n\nfine": "<blockquote><p>cita\ndue</p></blockquote><p>fine</p>",
        "- a\n- b": "<ul><li><p>a</p></li><li><p>b</p></li></ul>", "* a\n\n* b": "<ul><li><p>a</p></li><li><p>b</p></li></ul>",
        "1. a\n   - x\n   - y\n2. b": "<ol><li><p>a</p><ul><li><p>x</p></li><li><p>y</p></li></ul></li><li><p>b</p></li></ol>",
        "1. a\n- x\n2. b": '<ol><li><p>a</p></li></ol><ul><li><p>x</p></li></ul><ol start="2"><li><p>b</p></li></ol>',
        "1. a\n1. b\n5. c": '<ol><li><p>a</p></li><li><p>b</p></li><li value="5"><p>c</p></li></ol>',
        "1. a\n\n   ```sh\n   ls\n     -l\n   ```\n\n2. b": "<ol><li><p>a</p><pre><code>ls\n  -l</code></pre></li><li><p>b</p></li></ol>",
        "- a\n  segue\n\ndopo": "<ul><li><p>a\nsegue</p></li></ul><p>dopo</p>", "\t- a\n\t\t- b": "<ul><li><p>a</p><ul><li><p>b</p></li></ul></li></ul>",
        "ecco:\n- a": "<p>ecco:</p><ul><li><p>a</p></li></ul>",
        "```py\n# commento\nx = 2*3*4 <b>\n```\nfine": "<pre><code># commento\nx = 2*3*4 &lt;b&gt;</code></pre><p>fine</p>",
        "````\n```\ndentro\n```\n````": "<pre><code>```\ndentro\n```</code></pre>", "```\nnon chiuso": "<pre><code>non chiuso</code></pre>", "": "", " \n\n": "",
    })


def test_tabelle():
    uguali({
        "| a | b |\n|---|--:|\n| 1 | **2** |\n| 3 |\ndopo": '<div class="tb" tabindex="0"><table><thead><tr><th>a</th><th style="text-align:end">b</th></tr></thead><tbody><tr><td>1</td><td style="text-align:end"><b>2</b></td></tr>'
                                                          '<tr><td>3</td><td style="text-align:end"></td></tr></tbody></table></div><p>dopo</p>',
        "a|b\n-|-\n`x|y`|p\\|q<br>r": '<div class="tb" tabindex="0"><table><thead><tr><th>a</th><th>b</th></tr></thead><tbody><tr><td><code>x|y</code></td><td>p|q<br>r</td></tr></tbody></table></div>',
        "a | b\nc | d": "<p>a | b\nc | d</p>", "a | b\n---": "<p>a | b</p><hr>", "| a | b |\n|---|": "<p>| a | b |\n|---|</p>",
    })


def test_nel_testo():
    uguali({
        "un *corsivo*, **grassetto *insieme***, ~~via~~ e `co*d*ice`": "<p>un <i>corsivo</i>, <b>grassetto <i>insieme</i></b>, <s>via</s> e <code>co*d*ice</code></p>",
        "_così_ e ``a`b``": "<p><i>così</i> e <code>a`b</code></p>",
    })


def test_testo_normale_non_si_rovina():
    for t in ("2*3*4", "a * b * c", "snake_case_nome e __init__.py", "/home/x/_dir_/f_g", "*.py, *.js e *.py,*.js", "C:\\*nome* e C:\\_dir_", "-5 gradi", "- ", "#hashtag", ">5 e <3", "– dialogo", "il 1986.Poi",
              "a ** b ** c", "5 > 3", "tre\n  colonne   allineate\n  a mano", "* ", "[x] fatto", "[a](b)", "![a](b)", "~5 e ~6", "<b>no</b>", "&amp;", "🙂 *", "ok...", "http://", "https://"):
        h, = rendi(t); assert h == "<p>" + js("return esc(D);", t) + "</p>", (t, h)
    # e qualunque cosa succeda le parole ci sono tutte
    t = "# Uno\n\n1. due\n   - tre\n\n| q | c |\n|---|---|\n| s | o |\n\n> sette\n\n```\notto\n```\n1986. Un anno"; assert "".join(nudo(rendi(t)[0]).split()) == "Unoduetreqcsosetteotto" + "Unanno"


def test_collegamenti():
    L = lambda u, t="": f'<a class="lnk" role="link" tabindex="0" data-u="{u}">{t + " " if t else ""}<bdi>{f"({u})" if t else u}</bdi></a>'
    uguali({
        "vedi https://a.it/x.": f"<p>vedi {L('https://a.it/x')}.</p>", "(https://a.it/b_(c))": f"<p>({L('https://a.it/b_(c)')})</p>",
        "[qui](https://a.it/x_y?a=1&b=2)": f"<p>{L('https://a.it/x_y?a=1&amp;b=2', 'qui')}</p>", "[https://a.it](https://a.it)": f"<p>{L('https://a.it/')}</p>",
        "[w](https://a.it/b_(c)) e *poi*": f"<p>{L('https://a.it/b_(c)', 'w')} e <i>poi</i></p>",
        "[https://banca.it](https://ladro.it/)": f"<p>{L('https://ladro.it/', 'https://banca.it')}</p>",       # il testo dice altro: l'indirizzo vero si vede
        "https://аpple.com": f"<p>{L('https://xn--pple-43d.com/', 'https://аpple.com')}</p>",                                    # lettera cirillica: si vede
    })
    for t in ("[x](javascript:alert(1))", "[x](data:text/html,a)", "[x](file:///etc/passwd)", "[x](//a.it)", "[x](/api/x)", "https://banca.it" + CH + "ladro.it/", "[x](https://u:p" + CH + "ladro.it/)", "`https://a.it`", "https://a.it/" + "a" * 2001):
        assert "lnk" not in rendi(t)[0], t


def test_niente_html_ne_immagini():
    cattivi = ["<img src=x onerror=alert(1)>", "![p](https://ladro.it/?d=segreto)", "[a\" onclick=\"x](https://a.it/\"onmouseover=\"x)", "```\"><script>x</script>\n</code></pre><script>y</script>\n```", "| <img src=x> | b |\n|---|---|\n| <br onload=x> | </td><script> |",
               "[<img src=x>](https://a.it)", "https://a.it/<script>", "https://a.it/'onclick='x", "**<svg onload=x>**", "# <iframe src=//a.it>", "- <a href=javascript:x>y</a>", "> <style>*{display:none}</style>", "`<b>`"]
    ammessi = re.compile(r'<(?:/?(?:p|b|i|s|code|pre|h[3-6]|hr|br|ul|li|ol|blockquote|table|thead|tbody|tr|th|td|bdi|a|div)|ol start="\d+"|li value="\d+"|t[hd] style="text-align:(?:end|center)"|div class="tb" tabindex="0"|a class="lnk" role="link" tabindex="0" data-u="https?://[^"<>]*")>')
    for t, h in zip(cattivi, rendi(*cattivi)): assert "<" not in ammessi.sub("", h) and not re.search(r"<img|<script|<iframe|<svg|<style|<[^>]*href=", h), (t, h)
    assert "ladro.it/?d=segreto" in rendi(cattivi[1])[0]


def test_si_apre_solo_dopo_un_si():
    r = js("""const a = {dataset: {u: "https://ladro.it/?q=1"}, classList: {contains: () => true}}, e = {target: {closest: () => a}, key: "Enter", preventDefault() {}}, attendi = () => new Promise(r => setTimeout(r, 5));
      si = false; on.click(e); await attendi(); const no = [...aperti]; si = true; on.click(e); await attendi(); on.keydown({...e, target: a}); await attendi();
      scelto = "copio"; on.click(e); await attendi(); on.click({target: {closest: () => null}}); await attendi(); return {no, aperti, asked};""")
    assert r["no"] == [] and r["aperti"] == [["https://ladro.it/?q=1", "_blank", "noopener noreferrer"]] * 2 and len(r["asked"]) == 3 and all(x.endswith("\n\nhttps://ladro.it/?q=1") for x in r["asked"]), r


def test_mentre_arriva_cambia_solo_la_coda():
    r = js("""const mk = () => { const el = {children: [], nuovi: 0, get lastElementChild() { return {remove: () => el.children.pop()}; }, insertAdjacentHTML(_, h) { if (h) { el.children.push(...h.split(/(?=<p>|<ul>|<div class="tb")/)); el.nuovi++; } }}; return el; };
      const el = mk(), t = "uno\\n\\n| a | b |\\n|---|---|\\n| 1 | 2 |\\n\\nfine **qui** e *là*\\n\\n- x\\n- y"; const primi = []; for (let i = 1; i <= t.length; i++) { mdPaint(el, t.slice(0, i)); if (i > 45) primi.push(el.children[1]); }
      return {finale: el.children.join(""), giusto: md(t), fermi: new Set(primi).size};""")
    assert r["finale"] == r["giusto"] and r["fermi"] == 1, r


def test_testi_enormi_non_bloccano():
    n = 60_000; casi = ["*a" * n, "[" * n, "`" * n, "_a " * n, "**a" * n, "> " * n, "- " * n, "\n".join(" " * (i % 60) + "- a" for i in range(6000)), "|" * n + "\n" + "|-" * n, "\n" * n, "https://a.it/" + ")" * n, " " * n + "x", "![a](https://" * 5000, "- a\n" + "\n" * n + "b"]
    for c, ms in zip(casi, js("return D.map(t => { const a = performance.now(); md(t); return performance.now() - a; });", casi)): assert ms < 4000, (c[:20], ms)
    # una risposta lunga che arriva a pezzi
    t0 = time.monotonic(); js("const t = D.repeat(60); let n = 0; for (let i = 0; i < t.length; i += 12) { mdBlocks(t.slice(0, i).split('\\n')); n++; } return n;", "## Titolo\n\nTesto **forte** con `codice` e https://a.it/x.\n\n- uno\n- due\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```py\nx = 1\n```\n\n"); assert time.monotonic() - t0 < 20


def test_browser_vecchi_e_voce():
    assert js("""const R = RegExp; const src = MD_SRC.map(x => x.startsWith("(?<!") ? "([^\\\\s\\\\S])" : x).join("|"); return ["a **b** https://a.it *c*".match(new R(src, "gu")).length, src.includes("?<!")];""") == [2, False]
    t = "# Titolo\n\n- uno [qui](https://a.it/x)\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n**fine**"
    assert js("return plain(D);", t).split() == "Titolo uno qui a, b 1, 2 fine".split() and "|" not in tts.clean(t) and "https" not in tts.clean(t)


def test_pagina_e_traduzioni():
    assert "mdPaint(aiEl, aiBuf)" in HTML and "aiEl.innerHTML = md(" not in HTML
    k = next(x for x in re.findall(r'T\("([^"]+)"\)', _cut("async function openLink", "log.addEventListener")))
    for lang, cat in [("en", WEB)] + [(x, catalog(x)) for x in ("es", "fr", "de", "pt", "zh", "hi", "ar")]: assert cat.get(k) and cat.get("Apri"), lang


if __name__ == "__main__":
    senza = {"test_pagina_e_traduzioni"}
    ok, tests = 0, [(k, f) for k, f in sorted(globals().items()) if k.startswith("test_") and callable(f)]
    for k, f in tests:
        if not NODE and k not in senza: ok += 1; print("SALTATO:", k, "(node assente)"); continue
        try: f(); ok += 1; print("  PASS ", k)
        except Exception as e: traceback.print_exc(); print("  FAIL ", k, type(e).__name__, str(e)[:300])  # noqa: BLE001
    print(f"test_fix300: {ok}/{len(tests)} OK"); sys.exit(ok != len(tests))
