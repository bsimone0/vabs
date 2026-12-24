"""fix254: segreti YAML dentro diff e grep; «modifiche» si ferma alla fine della richiesta.

Esegui: python -m tests.test_fix254
"""
from __future__ import annotations

import asyncio
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from vabs import undo
from vabs.agent import Agent
from vabs.sanitizer import Sanitizer

S1, S2 = "Zebra-Quokka-77", "Lontra-Viola-88"


def _san() -> Sanitizer:
    return Sanitizer(env_files=[])


def _hidden(text: str, *secrets: str) -> str:
    san = _san()
    out = san.redact(text)
    for s in secrets:
        assert s not in out, out
    assert san.restore(out) == text, san.restore(out)       # andata e ritorno identici
    assert out.count("\n") == text.count("\n")
    return out


def test_yaml_nei_diff():
    out = _hidden(f"@@ -1,3 +1,3 @@\n db:\n   password: |\n-    {S1}\n+    {S2}\n   porta: 5432\n", S1, S2)
    assert "-    [" in out and "+    [" in out and "porta: 5432" in out       # segni e righe vicine restano
    out = _hidden(f"@@ -1,2 +1,2 @@\n password: |\n-  {S1}\n\\ No newline at end of file\n+  {S2}\n\\ No newline at end of file\n", S1, S2)
    assert out.count("\\ No newline at end of file") == 2
    _hidden(f"@@ -0,0 +1,4 @@\n+password: >-\n+  {S1}\n+\n+  {S2}\n", S1, S2)


def test_yaml_in_grep():
    for a, b in (("x.yml:12:", "x.yml-13-"), ("12:", "13-"), ("x.yml:", "x.yml-"), ("a b/x.yml:12:", "a b/x.yml-13-"),
                 ("allegati/20261219-215518-62bf/x.yml:12:", "allegati/20261219-215518-62bf/x.yml-13-"),
                 ("x.yml-12-", "x.yml-13-")):
        out = _hidden(f"{a}password: |\n{b}  {S1}\n{b}porta: 5432\n", S1)
        assert "porta: 5432" in out and f"{b}  [" in out, out
    altro = _san().redact(f"x.yml:12:password: |\ny.yml-13-  testo normale\n")
    assert "testo normale" in altro                                          # un altro file non è il corpo della chiave


def test_codice_normale_resta_leggibile():
    for t in ("@@ -1,2 +1,2 @@\n def f():\n-    return 1\n+    return 2\n", "a.py:3:def token(x):\na.py-4-    return x\n"):
        assert _san().redact(t) == t


def test_filtro_resta_lineare():
    def t(n: int) -> float:
        best = 9.0
        txts = ["a" + "-1" * n + "\n", ("x-1-1-1:12:password: |\n" * (n // 12)), "@@ -1 +1 @@\n" + "+password: |\n+  abcdefgh\n" * (n // 12)]
        for _ in range(3):
            s = time.perf_counter()
            for x in txts:
                _san().redact(x)
            best = min(best, time.perf_counter() - s)
        return best
    small, big = t(10_000), t(80_000)
    assert big < max(0.05, small) * 24, (small, big)                         # 8 volte il testo: ben sotto le 64 del quadratico


def _in(fn):
    with tempfile.TemporaryDirectory() as t:
        d, old = Path(t), undo.data_dir
        undo.data_dir = lambda: d / "dati"
        work = d / "lavoro"
        work.mkdir()
        try:
            fn(work)
        finally:
            undo.data_dir = old


def _turn(work: Path, text: str, name: str = "", body: str = "") -> None:
    undo.begin_turn(work, text)
    if name:
        assert undo.snapshot(work, "edit " + name)
        (work / name).write_text(body)
    undo.mark_after(work)


def test_modifiche_a_mano_dopo_non_attribuite():
    def go(work: Path):
        (work / "a.txt").write_text("uno\n")
        _turn(work, "cambia a", "a.txt", "due\n")
        r = undo.diff_last(work)
        assert [f["path"] for f in r["files"]] == ["a.txt"] and r["exact"] and r["later"] == 0
        (work / "a.txt").write_text("tre a mano\n")
        (work / "mio.txt").write_text("a mano\n")
        _turn(work, "solo una domanda")                                      # senza modifiche: il segno resta
        r = undo.diff_last(work)
        assert [f["path"] for f in r["files"]] == ["a.txt"] and "+due" in r["files"][0]["diff"], r
        assert "a mano" not in str(r["files"]) and r["later"] == 2 and r["request"] == "cambia a"
        assert len(undo.preview(work)["changes"]) == 2                       # /annulla come prima: tutto, e l'app lo dice
    _in(go)


def test_dopo_annulla_e_richieste_vecchie():
    def go(work: Path):
        (work / "a.txt").write_text("uno\n")
        _turn(work, "prima", "a.txt", "due\n")
        _turn(work, "seconda", "b.txt", "nuovo\n")
        assert [f["path"] for f in undo.diff_last(work)["files"]] == ["b.txt"]
        undo.restore(work, undo.preview(work))
        r = undo.diff_last(work)
        assert [f["path"] for f in r["files"]] == ["a.txt"] and r["request"] == "prima" and not r["exact"], r
        undo.restore(work, undo.preview(work))
        assert undo.diff_last(work)["files"] == []
    _in(go)


def test_segreto_lontano_dalla_chiave():
    def go(work: Path):
        righe = [f"  riga{i} abcdef" for i in range(20)]
        (work / "c.yml").write_text("password: |\n" + "\n".join(righe) + f"\n  {S1}\nporta: 1\n")
        undo.begin_turn(work, "cambia")
        undo.snapshot(work, "edit")
        (work / "c.yml").write_text("password: |\n" + "\n".join(righe) + f"\n  {S2}\nporta: 1\n")
        (work / "grande.txt").write_text("x\n" * undo.SHOW_MAX)
        undo.mark_after(work)
        d = {f["path"]: f["diff"] for f in undo.diff_last(work, redact=_san().redact)["files"]}
        assert S1 not in d["c.yml"] and S2 not in d["c.yml"] and "@@" in d["c.yml"] and "troppo grande" in d["grande.txt"]
        solo = {f["path"]: f["diff"] for f in undo.diff_last(work, redact=lambda s: s.replace(S1, "*").replace(S2, "*"))["files"]}
        assert "oscurata" in solo["c.yml"]
    _in(go)


def test_agente_segna_la_fine_anche_se_interrotto():
    def go(work: Path):
        (work / "a.txt").write_text("uno\n")

        async def turno(_text):
            undo.begin_turn(work, "interrotta")
            fake._turn_began = True
            undo.snapshot(work, "edit")
            (work / "a.txt").write_text("due\n")
            raise asyncio.CancelledError
        fake = SimpleNamespace(_run_turn=turno, guest=False, verify_on=False, delegated=False, unattended=False,
                               router=SimpleNamespace(), tools=SimpleNamespace(root=work), ui=None)
        try:
            asyncio.run(Agent.run_turn(fake, "x"))
            raise AssertionError("doveva interrompersi")
        except asyncio.CancelledError:
            pass
        assert undo.diff_last(work)["exact"]
    _in(go)


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix254: {ok}/{len(ts)} OK")
