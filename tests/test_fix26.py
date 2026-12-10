"""
test_fix26 — F3: autoriparazione (vabs/watchdog.py): router in pausa, servizi in errore, cartelle temporanee del cervello,
diagnostica → problemi passati a Claude con /ripara (solo se il cervello è acceso), lavoro programmato «watchdog». Niente rete.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import FakeCore, _agent  # noqa: E402
from tests.test_step11 import env, run  # noqa: E402

from vabs import core, diagnostics, scheduler, watchdog  # noqa: E402
from vabs.commands import Commands  # noqa: E402


class R:
    def __init__(self, states):
        self.states, self.reset = states, 0
        self.home = str(Path(__file__).resolve().parent.parent)

    def status(self):
        return [{"slot": f"s{i}", "state": s} for i, s in enumerate(self.states)]

    def reset_cooldowns(self):
        self.reset += 1
        return len(self.states)


def test_router_all_in_cooldown_is_reset_only_then():
    rep = watchdog.Report()
    r = R(["cooldown 30s", "cooldown 5s", "disattivato: 404"])
    watchdog.fix_router(r, rep)
    assert r.reset == 1 and rep.fixed
    r2, rep2 = R(["pronto", "cooldown 5s"]), watchdog.Report()
    watchdog.fix_router(r2, rep2)
    assert r2.reset == 0 and not rep2.fixed
    rep3 = watchdog.Report()
    watchdog.fix_router(R(["disattivato: x"]), rep3)
    assert rep3.problems and "maintain" in rep3.problems[0]


def test_failed_units_restarted_but_disabled_ones_left_alone():
    calls = []
    state = {"vabs-web.socket": ["failed", "active"], "vabs-wake.service": []}

    def fake(argv, **kw):
        calls.append(argv[2:])
        verb, unit = argv[2], argv[3]
        if verb == "is-enabled":
            out = "enabled" if unit == "vabs-web.socket" else "disabled"
        elif verb == "is-failed":
            out = state[unit].pop(0) if state[unit] else "active"
        else:
            out = ""
        return SimpleNamespace(stdout=out)
    rep = watchdog.Report()
    orig = watchdog.shutil.which
    watchdog.shutil.which = lambda n: "/bin/systemctl"
    try:
        watchdog.fix_units(rep, fake)
    finally:
        watchdog.shutil.which = orig
    assert ["restart", "vabs-web.socket"] in calls and not any(c[1:] == ["vabs-wake.service"] and c[0] == "restart" for c in calls)
    assert rep.fixed == ["servizio vabs-web.socket era in errore: riavviato"]


def test_old_core_temp_dirs_cleaned():
    with tempfile.TemporaryDirectory() as t:
        old, new = Path(t) / "vabs-core-old", Path(t) / "vabs-core-new"
        old.mkdir(), new.mkdir()
        os.utime(old, (time.time() - 3 * 86400,) * 2)
        rep = watchdog.Report()
        watchdog.clean_core_sockets(rep, t)
        assert not old.exists() and new.exists() and rep.fixed


def test_run_collects_errors_and_ripara_hands_them_to_claude():
    async def go():
        with env() as e:
            orig = diagnostics.run_all

            async def fake_all(router, free, data, live=False):
                return [diagnostics.Check("chiavi", diagnostics.ERR, "nessuna chiave valida", "compila .env"),
                        diagnostics.Check("ram", diagnostics.WARN, "RAM bassa"), diagnostics.Check("x", diagnostics.OK, "ok")]
            diagnostics.run_all = fake_all
            try:
                rep = await watchdog.run(R(["pronto"]), e.free, e.data, e.root, sysrun=lambda *a, **k: SimpleNamespace(stdout=""),
                                         tmp=str(e.root))
                assert rep.problems == ["chiavi: nessuna chiave valida (suggerimento: compila .env)"] and rep.notes == ["ram: RAM bassa"]
                p = rep.claude_prompt(e.root)
                assert "ulimit -v 2000000" in p and "timeout -s KILL 120" in p and ".env" in p
                fc = FakeCore(core.Outcome(True, "ok"))
                ag, fr, tb = _agent(e, fc)
                fr.home = str(e.root)
                fr.status = lambda: [{"slot": "a", "state": "pronto"}]
                cmds = Commands(ag, fr, tb, e.free, ag.store, e.data, e.work)
                res = await cmds.run("ripara", "")
                assert res.submit and "nessuna chiave valida" in res.submit
                assert (await cmds.run("ripara", "solo")).submit is None
                fc.enabled = False
                assert (await cmds.run("ripara", "")).submit is None                 # cervello spento: Claude non coinvolto
            finally:
                diagnostics.run_all = orig
    run(go())


def test_watchdog_is_a_schedulable_action():
    assert "watchdog" in scheduler.ACTIONS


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
