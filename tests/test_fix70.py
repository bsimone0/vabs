"""
test_fix70 (P17) — skill che nominano strumenti MCP che il cervello isolato non ha (browser dell'app, Chrome,
computer-use) restano fuori dall'indice: in Z4 «README §8» attivava built-in-browser e computer-use. Niente rete.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs.skills import SkillIndex  # noqa: E402


def _skill(root: Path, name: str, desc: str) -> None:
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\ntesto\n", encoding="utf-8")


def test_skill_con_strumenti_altrui_escluse():
    with tempfile.TemporaryDirectory() as t:
        r = Path(t)
        _skill(r, "built-in-browser", "Read before using the browser pane, tools named mcp__Claude_Browser__* in the app")
        _skill(r, "computer-use", "Desktop control, tools mcp__computer-use__* and mcp__remote-devices__computer_*")
        _skill(r, "readme-writer", "Write and restructure README sections and documentation")
        _skill(r, "vabs-team", "Delegate reading to the free team with mcp__vabs__delega")
        ix = SkillIndex([r], state=r / "s.json")
        assert sorted(ix.skills()) == ["readme-writer", "vabs-team"]
        assert "built-in-browser" not in ix.pick("rifai la sezione 8 del README: cervello Claude e browser")


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
    print(f"test_fix70: {len(tests)}/{len(tests)} OK")
