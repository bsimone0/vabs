"""
fix138: (a) analyze_binary CONSIGLIA rizin/jadx/binwalk/Ghidra/binutils col comando del sistema in uso (mai installa);
(b) view_image: le immagini a un modello gratuito con visione (vabs/vision.py), niente rete nelle prove;
(c) /cartella PERCORSO: cambio della cartella di lavoro senza riavviare.
Esecuzione:   python -m tests.test_fix138
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vabs import binanalysis, vision  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


def test_consigli_per_sistema_mai_installazioni():
    tips = binanalysis.suggestions("PE (Windows, 64 bit)", "disasm", {}, "win")
    names = [t.split(":")[0].strip(" ·") for t in tips]
    assert names == ["binutils", "rizin", "ghidra"], names
    assert "rizinorg/rizin/releases" in tips[1]
    assert binanalysis.suggestions("APK (Android)", "symbols", {}, "mac")[0].endswith("brew install jadx")
    assert "sudo apt install binwalk" in binanalysis.suggestions("sconosciuto", "info", {}, "linux")[0]
    full = {"objdump": "x", "nm": "x", "rizin": "x", "jadx": "x", "binwalk": "x", "ghidra": "x"}
    assert binanalysis.suggestions("ELF", "disasm", full, "linux") == []
    assert binanalysis.suggestions("ELF", "symbols", {"nm": "x"}, "linux") == []       # nm basta per i simboli ELF
    for n, d in binanalysis.INSTALL.items():
        assert {"why", "linux", "mac", "win"} <= set(d), n
    src = (ROOT / "vabs" / "binanalysis.py").read_text()
    assert "subprocess" in src and "apt install" not in src.split("def analyze(")[1].split("tips =")[0]
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "x.bin"
        f.write_bytes(b"\x00\x01dati sconosciuti " * 10)
        ok, text = binanalysis.analyze(f, "info", which=lambda n: None)
        assert ok and "V.A.B.S non li installa" in text and "binwalk" in text
    base = ROOT / "pubblico" if (ROOT / "pubblico" / "README.md").is_file() else ROOT   # privato o copia pubblica
    for doc in ("README.md", "README.it.md"):
        txt = (base / doc).read_text()
        assert "brew install --cask ghidra" in txt and "sudo apt install rizin" in txt, doc


class FakeClient:
    def __init__(self, reply: str | Exception) -> None:
        self.reply, self.calls = reply, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **kw):
        self.calls.append(kw)
        if isinstance(self.reply, Exception):
            raise self.reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply))])


def _router(slots: dict[str, list], order: list[str]):
    san = SimpleNamespace(redact=lambda s: s.replace("sk-SEGRETO", "[KEY]"), restore=lambda s: s)
    return SimpleNamespace(_by_provider=slots, _order=lambda task: order, _terms_ok=lambda p: p != "gemini",
                           san=san, guard=SimpleNamespace(assert_ok=lambda: None, allows=lambda *a: True))


def _slot(prov: str, model: str, client, local: bool = False, pattern: str = ""):
    return SimpleNamespace(provider=SimpleNamespace(name=prov, model_pattern=pattern), model=model, client=client, local=local)


def test_immagini_a_un_modello_gratuito_con_visione():
    groq_bad, orr, gem, local = FakeClient(RuntimeError("no vision")), FakeClient("mai"), \
        FakeClient("mai"), FakeClient("Errore: chiave sk-SEGRETO scaduta")
    r = _router({"groq": [_slot("groq", "openai/gpt-oss-120b", groq_bad)],
                 "openrouter": [_slot("openrouter", "nvidia/nemotron-3.5-super-vl:free", orr, pattern=r":free$")],
                 "gemini": [_slot("gemini", "gemini-2.5-flash", gem)],
                 "ollama": [_slot("ollama", "qwen2.5vl:3b", local, local=True)]}, ["groq", "gemini", "openrouter"])
    cands = [(p, m) for p, _, m, _ in vision.candidates(r)]
    assert cands[0] == ("groq", "qwen/qwen3.8-27b") and ("groq", "openai/gpt-oss-120b") not in cands   # gpt-oss: niente visione
    assert "openrouter" not in {p for p, _ in cands} and ("ollama", "qwen2.5vl:3b") in cands   # fix271: OpenRouter resta per il testo, mai per le immagini
    with tempfile.TemporaryDirectory() as t:
        img = Path(t) / "err.png"
        img.write_bytes(PNG)
        ok, text, used = asyncio.run(vision.describe(r, img, "che errore c'è?", offline=False))
        assert ok and used == "ollama/qwen2.5vl:3b" and "[KEY]" in text and "sk-SEGRETO" not in text
        assert gem.calls == [] and orr.calls == []                                 # Gemini: condizioni non accettate
        part = local.calls[0]["messages"][0]["content"][1]["image_url"]["url"]
        assert part.startswith("data:image/png;base64,")
        ok, text, used = asyncio.run(vision.describe(r, img, "", offline=True))   # senza internet: solo locale
        assert ok and used == "ollama/qwen2.5vl:3b"
        (Path(t) / "x.txt").write_text("non immagine")
        try:
            vision.data_url(Path(t) / "x.txt")
            raise AssertionError("serviva VisionError")
        except vision.VisionError:
            pass
        with mock.patch.dict(os.environ, {"VABS_VISION_MODELS": "openrouter/a/b:free,openrouter/non-gratis"}):
            cands = [(p, m) for p, _, m, _ in vision.candidates(r)]
            assert cands[0] == ("openrouter", "a/b:free") and ("openrouter", "non-gratis") not in cands
    none = _router({"groq": [_slot("groq", "gpt-oss", FakeClient(RuntimeError("x")))]}, ["groq"])
    with tempfile.TemporaryDirectory() as t:
        img = Path(t) / "a.png"
        img.write_bytes(PNG)
        ok, text, _ = asyncio.run(vision.describe(none, img, offline=True))
        assert not ok and "ollama pull qwen2.5vl" in text


def test_strumento_view_image_rispetta_agentignore():
    from vabs.agentignore import AgentIgnore
    from vabs.tools import ToolBox
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        (root / "shot.png").write_bytes(PNG)
        (root / ".env").write_text("X=1")
        r = _router({"groq": [_slot("groq", "llama-4-scout", FakeClient("un grafico"))]}, ["groq"])
        tb = ToolBox(root, AgentIgnore(root), confirm=lambda *a, **k: True, router=r, data=root / "d", snapshots=False)
        with mock.patch("vabs.netcheck.online", lambda *a, **k: True):
            res = asyncio.run(tb.execute("view_image", {"path": "shot.png", "question": "cosa mostra?"}))
            assert res.ok and "un grafico" in res.text and "groq/llama-4-scout" in res.text, res.text
            res = asyncio.run(tb.execute("view_image", {"path": ".env"}))
            assert not res.ok
    names = [t["function"]["name"] for t in __import__("vabs.tools_ext", fromlist=["x"]).EXT_SCHEMAS] \
        if hasattr(__import__("vabs.tools_ext", fromlist=["x"]), "EXT_SCHEMAS") else []
    assert not names or "view_image" in names
    assert "view_image" in (ROOT / "vabs" / "agent.py").read_text()


def test_cartella_senza_riavviare():
    from vabs import commands
    from vabs.agentignore import AgentIgnore
    with tempfile.TemporaryDirectory() as t:
        a, b = Path(t) / "a", Path(t) / "b"
        a.mkdir(), b.mkdir()
        (b / ".agentignore").write_text("segreto.txt\n")
        (b / "segreto.txt").write_text("x")
        guard = AgentIgnore(a)
        changed = []

        def change_dir(new):
            from vabs.agent import Agent
            fake = SimpleNamespace(tools=SimpleNamespace(guard=guard, root=a), cwd=a, core=SimpleNamespace(workdir=a), kind="code",
                                   new_session=lambda: changed.append("new"))   # new_session chiude anche il cervello
            fake.set_kind = lambda kind, folder: Agent.set_kind(fake, kind, folder)   # fix264
            Agent.change_dir(fake, new)
            changed.append(fake)
        c = commands.Commands.__new__(commands.Commands)
        c.agent, c.workdir = SimpleNamespace(change_dir=change_dir), a
        old_cwd = os.getcwd()
        try:
            res = asyncio.run(c._c_cartella(str(b)))
            assert res.lines[0] == f"✓ cartella di lavoro: {b.resolve()}" and c.workdir == b.resolve()
            fake = changed[-1]
            assert fake.tools.root == b.resolve() and fake.cwd == b.resolve() and fake.core.workdir == b.resolve()
            assert changed[0] == "new" and Path(os.getcwd()) == b.resolve()
            assert guard.root == b.resolve()
            assert not guard.check(b / "segreto.txt", "read").ok          # .agentignore della cartella NUOVA
        finally:
            os.chdir(old_cwd)
        for bad in ("/", "/etc", "/usr/lib", str(Path.home()), str(Path(t) / "manca")):
            assert asyncio.run(c._c_cartella(bad)).lines[0].startswith("✗"), bad
        assert asyncio.run(c._c_cartella("")).lines[0].startswith("cartella di lavoro:")
    assert commands.forbidden_workdir(Path("C:/Windows/System32")) and commands.forbidden_workdir(Path("C:/"))
    assert not commands.forbidden_workdir(Path("C:/Users/u/progetti"))
    from vabs import i18n
    assert i18n.COMMANDS["/folder"] == "/cartella"
    assert '"/cartella"' in (ROOT / "vabs" / "webui.py").read_text()                # dal web non si cambia


def test_prompt_dice_il_sistema_vero():
    from vabs.agent import SYSTEM_PROMPT, os_facts
    win = SYSTEM_PROMPT.format(cwd="C:/p", **os_facts("win"))
    assert "Windows" in win and "Git Bash" in win and ".venv/Scripts/python.exe" in win and "Debian" not in win
    mac = SYSTEM_PROMPT.format(cwd="/p", **os_facts("mac"))
    assert "macOS" in mac and "./.venv/bin/python" in mac and "Debian" not in mac
    assert "Debian GNU/Linux 13" not in SYSTEM_PROMPT


def test_modelli_spenti_o_doppi_fuori_dagli_elenchi():
    """27/12: provati dal vero due volte; chi non risponde mai fa solo perdere tempo prima del ripiego."""
    from vabs.providers import BUILTIN
    via = {"gemini": {"gemini-2.5-flash", "gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.1-flash-lite-preview"},
           "openrouter": {"nvidia/nemotron-3-ultra-550b-a55b:free", "google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free",
                          "prime-intellect/intellect-4:free"}}
    salvati = {p["name"]: p.get("models", []) for p in json.loads((Path(__file__).resolve().parent.parent / "providers.json").read_text("utf-8"))["providers"]}
    for prov, morti in via.items():
        for elenco in (BUILTIN[prov].default_models, salvati.get(prov, []), vision.DEFAULT_VISION.get(prov, [])):
            assert not morti & set(elenco), (prov, morti & set(elenco))
        assert len(BUILTIN[prov].default_models) >= 3   # restano abbastanza ripieghi


def main() -> int:
    tests = [test_consigli_per_sistema_mai_installazioni, test_immagini_a_un_modello_gratuito_con_visione,
             test_strumento_view_image_rispetta_agentignore, test_cartella_senza_riavviare,
             test_prompt_dice_il_sistema_vero, test_modelli_spenti_o_doppi_fuori_dagli_elenchi]
    ok = 0
    for t in tests:
        try:
            t()
            ok += 1
            print(f"OK   {t.__name__}")
        except Exception:  # noqa: BLE001
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
