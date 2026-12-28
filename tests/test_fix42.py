"""
test_fix42 — G6 memoria condivisa (vabs/memory.py + agent + remember): le chat chiuse della cartella vengono riassunte
(modelli gratuiti finti) nella sezione «Chat recenti» di VABS.md, una volta sola, senza raffica al primo avvio, senza
segreti; NIENTE = nessuna riga; quota finita = si riprova dopo; note di remember prima della sezione; VABS.md arriva
anche al cervello Claude nel primo messaggio. Niente rete.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import core, memory  # noqa: E402
from vabs.sessions import SessionStore  # noqa: E402

os.environ["VABS_MEMORY"] = "on"


class SumRouter:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    async def chat(self, messages, tools=None, task="smart", **kw):
        self.calls.append((task, messages[1]["content"]))
        a = self.answers.pop(0) if self.answers else "NIENTE"
        if isinstance(a, Exception):
            raise a
        return {"text": a}


def chat(store, cwd, title, n=6, ago=0.0, live=False):
    m = store.new(cwd, title=title)
    for i in range(n):
        store.transcript_add(m.id, "user", f"{title}: richiesta {i} " + "parole " * 12)
        store.transcript_add(m.id, "assistant", f"risposta {i} " + "testo " * 12)
    store.save(m, [{"role": "user", "content": title}])
    mp = store.dir / f"{m.id}.meta"                                   # save() mette «adesso»: data finta a mano
    d = json.loads(mp.read_text())
    d["updated"] = m.updated = time.time() - ago
    mp.write_text(json.dumps(d))
    if live:
        store.mark_live(m.id)
    return m


def fresh(d):
    data, work, other = Path(d) / "data", Path(d) / "work", Path(d) / "altro"
    for x in (data, work, other):
        x.mkdir()
    return data, work, other, SessionStore(data)


def test_memorize_once_and_filters():
    with tempfile.TemporaryDirectory() as d:
        data, work, other, store = fresh(d)
        old = [chat(store, work, f"vecchia{i}", ago=3600 * (10 + i)) for i in range(3)]   # oltre le 3 più recenti
        chat(store, work, "undo git", ago=60)
        b = chat(store, work, "ricetta pancake", ago=120)
        c = chat(store, work, "chiave", ago=180)
        chat(store, work, "corta", n=1, ago=5000)                     # più vecchia delle 3 recenti: saltata al primo avvio
        chat(store, work, "viva", live=True)                          # ancora aperta: non si tocca
        chat(store, other, "altra cartella")                          # altra cartella: non si tocca
        r = SumRouter(["Aggiunto undo.py con istantanee git; da provare in chat vera.", "NIENTE", "token sk-SEGRETO"])
        added = run(memory.memorize(r, store, work, data, leaks=lambda s: "sk-" in s))
        assert [t for t, _ in r.calls] == ["fast", "fast", "fast"] and "undo git" in r.calls[0][1]
        assert len(added) == 1 and "«undo git»" in added[0]
        md = (work / "VABS.md").read_text()
        assert memory.SECTION in md and "istantanee git" in md and "SEGRETO" not in md and "pancake" not in md
        r2 = SumRouter(["altro"])
        assert run(memory.memorize(r2, store, work, data)) == [] and r2.calls == []   # ognuna una volta sola, corta = niente LLM
        assert all(o.id not in [x for _, x in r.calls] for o in old)
        done = memory._load_done(data)
        assert done[b.id]["state"] == "niente" and done[c.id]["state"] == "niente" and done[old[0].id]["skip"] == "prima volta"
        assert not (other / "VABS.md").exists()


def test_quota_failure_retries_later():
    with tempfile.TemporaryDirectory() as d:
        data, work, _, store = fresh(d)
        memory._save_done(data, {})
        m = chat(store, work, "lavoro", ago=10)
        assert run(memory.memorize(SumRouter([RuntimeError("tutti i provider falliti")]), store, work, data)) == []
        assert m.id not in memory._load_done(data)
        assert len(run(memory.memorize(SumRouter(["Fatto X."]), store, work, data))) == 1


def test_section_caps_and_remember_order():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "VABS.md"
        p.write_text("# Memoria di progetto (V.A.B.S)\n\n- test: python -m tests.x\n")
        for i in range(20):
            memory.add_entry(p, f"2026-12-04 «c{i}»: " + "x" * 150)
        head, lines = memory.section_entries(p.read_text())
        assert "- test: python -m tests.x" in head and len(lines) <= memory.MAX_ENTRIES
        assert sum(len(x) + 1 for x in lines) <= memory.MAX_SECTION and "«c19»" in lines[-1]
        new = memory.insert_note(p.read_text(), "nuova nota")
        assert new.index("- nuova nota") < new.index(memory.SECTION) and new.count(memory.SECTION) == 1
        assert memory.section_entries(new)[1] == lines


def test_remember_tool_keeps_section_last():
    with env() as e:
        ag, fr, tb = _agent(e, None)
        memory.add_entry(e.work / "VABS.md", "2026-12-04 «x»: riassunto")
        res = run(tb.execute("remember", {"note": "i test si lanciano con ulimit"}))
        md = (e.work / "VABS.md").read_text()
        assert res.ok and md.index("ulimit") < md.index(memory.SECTION) and "«x»: riassunto" in md


def test_agent_triggers_and_core_gets_memory():
    with env() as e:
        os.environ["VABS_MEMORY"] = "on"
        try:
            fc = FakeCore(core.Outcome(True, "ok"))
            ag, fr, tb = _agent(e, fc)
            ag.auto = False
            prev = chat(ag.store, e.work, "chat di ieri", ago=60)
            real_router = ag.router
            sr = SumRouter(["Deciso di usare Ollama offline."])

            async def go():
                ag.router = sr
                ag._memorize_bg()
                ag._memorize_bg()                                     # una volta sola per chat
                await asyncio.gather(*ag._bg_tasks)
                ag.router = real_router
            run(go())
            assert len(sr.calls) == 1 and "chat di ieri" in sr.calls[0][1]
            assert "Ollama offline" in (e.work / "VABS.md").read_text() and prev.id in memory._load_done(ag.store.dir.parent)
            run(ag.run_turn("ciao"))
            run(ag.run_turn("seconda"))
            assert "Memoria di progetto" in fc.prompts[0] and "Ollama offline" in fc.prompts[0]
            assert "Memoria di progetto" not in fc.prompts[1]
            assert "Ollama offline" in ag._system_text()
            ag.new_session()
            assert ag._mem_started is False                           # la nuova chat riassumerà quella appena chiusa
        finally:
            os.environ["VABS_MEMORY"] = "on"   # fix281: spenta vale anche per memorize(), qui serve accesa


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f) and f.__module__ == __name__]
    fails = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
        except Exception:  # noqa: BLE001
            fails += 1
            print(f"  FAIL  {name}\n" + "".join("      " + l for l in traceback.format_exc().splitlines(True)))
    print(f"\n{len(tests) - fails}/{len(tests)} test superati")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
