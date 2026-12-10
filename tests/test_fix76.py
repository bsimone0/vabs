"""
test_fix76 — collaudo C4: Claude modificava file con «python3 <<EOF» → Sì/No (fix60b) → No → nulla fatto.
Ora: CORE_PROMPT impone Edit/Write per le modifiche e, se un Bash viene rifiutato, il motivo dice di rifarlo con Edit/Write.
Niente rete.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_fix24 import perms  # noqa: E402
from vabs import core  # noqa: E402


def test_prompt_impone_edit_write():
    p = core.CORE_PROMPT
    assert "solo con Edit/Write" in p and "<<EOF" in p and "rifiutato" in p


def test_heredoc_rifiutato_suggerisce_edit():
    async def go():
        with tempfile.TemporaryDirectory(prefix="fix76-") as t:   # niente cartelle lasciate in /tmp
            await body(Path(t))

    async def body(root: Path):
        pm, asked = perms(root, answer=False)
        ok, why = await core.decide(pm, "Bash", {"command": "python3 <<EOF\nopen('a.txt','w').write('x')\nEOF"})
        assert not ok and asked.asked, (ok, why)
        assert why == core.BASH_REFUSED and "Edit/Write" in why
        (root / "a.txt").write_text("y")
        pm2, asked2 = perms(root, answer=False)
        ok2, _ = await core.decide(pm2, "Edit", {"file_path": str(root / "a.txt"), "old_string": "y", "new_string": "x"})
        assert ok2 and not asked2.asked, (ok2, _)  # in normal Edit passa senza Sì/No (con istantanea undo)
    asyncio.run(go())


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
