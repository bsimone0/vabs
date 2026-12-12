"""
test_fix41 — G5 pannello consumi (vabs/usage.py + /api/usage + app): conteggi Claude/Haiku/gratuiti/locali dai log,
andamento a 7 giorni, quota a finestre con livello, stato degli slot, API solo admin, /cervello invariato. Niente rete.
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix20 import ahandle, make  # noqa: E402

from vabs import core, roles, usage, webui  # noqa: E402

NOW = time.time()


def logs(d: Path) -> tuple[Path, Path]:
    cl, rl = d / "claude_core.jsonl", d / "router.jsonl"
    rows = [{"t": NOW - 60, "event": "CORE_TURN", "claude_tools": 2, "cost_usd": 0.01,
             "by_model": {"claude-sonnet": {"in": 100, "out": 50, "cache_read": 1000}}, "subagents": {"haiku": 1}, "team": {"delega": 3}},
            {"t": NOW - 30, "event": "TRIAGE", "kind": "gratis", "tokens": 860, "cost_usd": 0.0002},
            {"t": NOW - 3 * 86400, "event": "CORE_TURN", "by_model": {}},
            {"t": NOW - 30 * 86400, "event": "CORE_TURN"}]
    cl.write_text("\n".join(json.dumps(r) for r in rows) + "\nrotta\n")
    ts = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t))   # noqa: E731
    rrows = [{"ts": ts(NOW - 10), "event": "ok", "slot": "groq/llama", "tokens": 500},
             {"ts": ts(NOW - 20), "event": "ok", "slot": "ollama/qwen", "tokens": 200},
             {"ts": ts(NOW - 25), "event": "failure", "slot": "gemini/flash"},
             {"ts": ts(NOW - 2 * 86400), "event": "ok", "slot": "groq/llama", "tokens": 1}]
    rl.write_text("\n".join(json.dumps(r) for r in rrows) + "\n")
    return cl, rl


def fake_router(rl: Path):
    spec = lambda n: SimpleNamespace(name=n)   # noqa: E731
    slots = [SimpleNamespace(provider=spec("groq"), label="groq/llama", dead=False, cooldown_until=0.0, local=False),
             SimpleNamespace(provider=spec("gemini"), label="gemini/flash", dead=False, cooldown_until=time.monotonic() + 600, local=False),
             SimpleNamespace(provider=spec("ollama"), label="ollama/qwen", dead=False, cooldown_until=0.0, local=True)]
    return SimpleNamespace(slots=slots, log_path=rl)


def test_stats_and_days():
    with tempfile.TemporaryDirectory() as d:
        cl, rl = logs(Path(d))
        st = usage.claude_stats(cl)
        assert st["requests"] == 1 and st["models"]["claude-sonnet"]["cache_read"] == 1000 and st["team"] == {"delega": 3}
        assert st["triage"]["count"] == 1 and st["triage"]["tokens"] == 860 and abs(st["triage"]["cost_usd"] - 0.0002) < 1e-9
        r = fake_router(rl)
        f = usage.free_stats(r)
        g = f["providers"]["groq"]   # fix123: in più ms_med / ms_p90 / declassato
        assert {k: g[k] for k in ("req", "tok", "fail", "local")} == {"req": 1, "tok": 500, "fail": 0, "local": False}, g
        assert f["providers"]["ollama"]["local"] and f["providers"]["gemini"]["fail"] == 1 and f["req"] == 2
        states = {s["slot"]: s for s in f["slots"]}
        assert states["gemini/flash"]["state"] == "ricarica" and 500 < states["gemini/flash"]["back_in"] <= 600
        days = usage.daily(cl, rl, 7, local_names={"ollama"})
        assert len(days) == 7 and days[-1] == {"day": time.strftime("%Y-%m-%d"), "claude": 1, "haiku": 1, "free": 1, "local": 1}
        assert days[-3]["free"] == 1 and days[-4]["claude"] == 1 and sum(x["claude"] for x in days) == 2   # 30 giorni fa: fuori


def test_snapshot_quota_levels():
    with tempfile.TemporaryDirectory() as d:
        cl, rl = logs(Path(d))
        c = SimpleNamespace(log_path=cl, enabled=True, paused_until=0.0,
                            quota={"windows": {"five_hour": {"utilization": 0.75, "resetsAt": NOW + 3600},
                                               "seven_day": {"utilization": 0.2, "resetsAt": NOW + 86400}}})
        s = usage.snapshot(fake_router(rl), c)
        q = s["quota"]
        assert q["known"] and q["level"] == "risparmio" and {w["name"] for w in q["windows"]} == {"5 ore", "7 giorni"}
        assert s["claude_on"] and s["claude"]["requests"] == 1 and len(s["days"]) == 7 and s["days"][-1]["local"] == 1
        s = usage.snapshot(fake_router(rl), None)
        assert not s["claude_on"] and not s["quota"]["known"]
        lines = core.consumption(cl)                                   # /cervello e --consumi: stesso testo di prima
        assert lines[0] == "Cervello Claude: 1 richieste nelle ultime 24 h" and any("smistamento Haiku: 1 domande" in ln for ln in lines)
        json.dumps(s)


def test_web_usage_admin_only():
    async def go():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            cl, rl = logs(d)
            srv, agent = make()
            srv.data, srv.router = d, fake_router(rl)
            agent.core = SimpleNamespace(log_path=cl, enabled=True, paused_until=0.0, quota={})
            from tests.stubs import trusted_device
            ck = "vabs_s=" + srv.new_session() + "; " + trusted_device(d, srv.token)
            st, _, _ = await ahandle(srv, "GET", "/api/usage", cookie=ck)
            assert st.startswith("403")
            roles.set_password(d, "segreta123")
            ack = ck + f"; {roles.ADMIN_COOKIE}={srv.new_admin()}"
            st, _, b = await ahandle(srv, "GET", "/api/usage", cookie=ack)
            assert st.startswith("200") and b["claude"]["requests"] == 1 and b["free"]["req"] == 2 and not b["quota"]["known"]
    asyncio.run(go())


def test_static_panel():
    html = (webui.STATIC / "index.html").read_text()
    assert 'id="cUsage"' in html and 'id="usage"' in html and "/api/usage" in html and "renderUsage" in html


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
