"""fix149: marcatura IA (TUI/CLI/trascrizione) + INVARIANTI di sicurezza di serie + ospiti senza strumenti di amministrazione.

Esegui: python -m tests.test_fix149
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_fix20 import make  # noqa: E402
from vabs import aimark, funnel, integrity, invarianti, webui  # noqa: E402


def test_marcatura_ia():
    assert aimark.flag("assistant") == {"ai_generated": True} and aimark.flag("user") == {}
    for f in ("vabs/tui.py", "main.py"):
        assert "aimark.LABEL" in (ROOT / f).read_text(), f
    from vabs import sessions
    with tempfile.TemporaryDirectory() as d:
        st = sessions.SessionStore(d)
        m = st.new(d)
        st.save(m, [{"role": "user", "content": "x"}])
        st.transcript_add(m.id, "assistant", "ciao")
        st.transcript_add(m.id, "user", "x")
        rows = [json.loads(x) for x in (st.dir / f"{m.id}.transcript.jsonl").read_text().splitlines()]
        assert rows[0].get("ai_generated") is True and "ai_generated" not in rows[1], rows


def test_invarianti_senza_violazioni():
    assert invarianti.violations(ROOT) == []
    c = integrity.check_invariants(ROOT)
    assert c and c[0].level == integrity.OK


def test_invarianti_rilevano_allentamenti():
    old = funnel.MAX_HOURS
    funnel.MAX_HOURS = 24 * 30
    try:
        assert any("funnel" in v for v in invarianti.violations(ROOT))
        c = integrity.check_invariants(ROOT)
        assert c[0].level == integrity.ERR and integrity.blocking(c)   # V.A.B.S non parte
    finally:
        funnel.MAX_HOURS = old


def test_non_admin_non_raggiunge_funzioni_di_amministrazione():
    admin_only = [("POST", "/api/poweroff", {"what": "off"}), ("POST", "/api/pair", {"hours": "1"}),
                  ("POST", "/api/admin/token/rotate", {}), ("GET", "/api/devices", None), ("GET", "/api/notes", None),
                  ("POST", "/api/devices/block", {"id": "x"}), ("POST", "/api/devices/trust", {"id": "x"}),
                  ("POST", "/api/devices/primary", {"id": "x"}), ("POST", "/api/admin/voice", {"on": True}),
                  ("GET", "/api/telefono", None), ("GET", "/api/telefono/apk", None),
                  ("GET", "/api/telefono/token", None), ("POST", "/api/upload", {}), ("GET", "/api/pcfiles", None), ("GET", "/api/download?p=Documenti/x", None),   # fix151, fix154
                  ("GET", "/api/chats", None), ("GET", "/api/diff", None),   # fix253
                  ("POST", "/api/chats/rename", {"id": "x", "title": "y"}), ("POST", "/api/chats/delete", {"id": "x"}),   # fix263
                  ("POST", "/api/kind", {"kind": "chat"}), ("GET", "/api/kind", None),   # fix264
                  ("POST", "/api/chats/clear", {"kind": "all"}), ("GET", "/api/tools", None), ("POST", "/api/tools", {"act": "search"}), ("POST", "/api/tools", {"act": "job_run", "name": "x"}),   # fix279
                  ("POST", "/api/tools", {"act": "perm_setup", "level": "auto"}), ("POST", "/api/tools", {"act": "perm_kind", "name": "elimina", "on": True}),   # fix288
                  ("POST", "/api/tools", {"act": "selftest", "level": "completo"}), ("POST", "/api/tools", {"act": "watch_add"}), ("POST", "/api/tools", {"act": "bg_stop", "name": "1"}),   # fix292
                  ("GET", "/api/links", None), ("POST", "/api/links", {"act": "toggle", "name": "groq", "value": False}),   # fix278
                  ("GET", "/api/skills", None), ("POST", "/api/skills", {"name": "x", "on": False})]

    async def go():
        with tempfile.TemporaryDirectory() as d:
            srv, _ = make()
            srv.data = Path(d)
            for method, path, body in admin_only:
                for hdr in ({}, {"cookie": "vabs_s=" + srv.new_session()},
                            {funnel.HEADER: "?1", "cookie": "vabs_s=" + srv.new_session()}):
                    st, _, out = await srv.handle(webui.Request(method, path, dict(hdr), json.dumps(body or {}).encode()))
                    assert not st.startswith("200"), (method, path, hdr, st, out[:80])

    asyncio.run(go())


if __name__ == "__main__":
    ts = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for t in ts:
        try:
            t(); ok += 1; print("  PASS ", t.__name__)
        except Exception:  # noqa: BLE001
            import traceback; print("  FAIL ", t.__name__); traceback.print_exc()
    print(f"test_fix149: {ok}/{len(ts)} OK")
