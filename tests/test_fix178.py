"""test_fix178 — cartelle dell'utente su Linux (italiano/inglese), macOS e Windows (simulati: nessuna macchina vera).
Nei percorsi dell'app restano i nomi canonici (Scrivania, Documenti, Scaricati, Immagini, Video, Musica); si accettano anche
Desktop/Documents/Downloads/Pictures/Videos/Music; la cartella VERA dipende dal sistema."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
__import__("tests.stubs")  # noqa: F401,E402
from vabs import attachments as A  # noqa: E402


class _Sim:
    """Home finta + sistema finto, ripristinati all'uscita."""
    def __init__(self, home: Path, osn: str, known: dict[int, Path] | None = None):
        self.home, self.osn, self.known = home, osn, known or {}

    def __enter__(self):
        self.old_home, self.old_os, self.old_kf = Path.home, A._os, A._known_folder
        Path.home = classmethod(lambda cls: self.home)
        A._os = lambda: self.osn
        A._known_folder = lambda i: self.known.get(i)
        self.old_env = os.environ.pop("XDG_CONFIG_HOME", None)
        return self

    def __exit__(self, *a):
        Path.home, A._os, A._known_folder = self.old_home, self.old_os, self.old_kf
        if self.old_env is not None:
            os.environ["XDG_CONFIG_HOME"] = self.old_env


def _mk(base: Path, *names: str) -> None:
    for n in names:
        (base / n).mkdir(parents=True, exist_ok=True)


def test_linux_italiano_con_xdg():
    with tempfile.TemporaryDirectory() as d:
        h = Path(d).resolve(); _mk(h, "Scaricati", "Scrivania", ".config")
        (h / "Scaricati" / "a.pdf").write_bytes(b"x")
        (h / ".config" / "user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Scaricati"\nXDG_DESKTOP_DIR="$HOME/Scrivania"\n')
        with _Sim(h, "linux"):
            assert A.real_dirs()["Scaricati"] == h / "Scaricati"
            assert A.find_files("a pdf") == ["Scaricati/a.pdf"]
            assert A.resolve_in_roots("Downloads/a.pdf") == (h / "Scaricati" / "a.pdf")


def test_linux_inglese_xdg_e_cartella_disattivata():
    with tempfile.TemporaryDirectory() as d:
        h = Path(d).resolve(); _mk(h, "Downloads", "Documents", ".config")
        (h / "Downloads" / "x.png").write_bytes(b"x")
        # XDG_DESKTOP_DIR="$HOME/" = «disattivata»: non deve diventare la home intera
        (h / ".config" / "user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Downloads"\nXDG_DESKTOP_DIR="$HOME/"\n')
        with _Sim(h, "linux"):
            r = A.real_dirs()
            assert r["Scaricati"] == h / "Downloads" and r["Documenti"] == h / "Documents" and "Scrivania" not in r
            assert A.find_files("x png") == ["Scaricati/x.png"]
            assert A.newest("Scaricati", 1) == ["Scaricati/x.png"] and A.newest("Downloads", 1) == ["Scaricati/x.png"]
            assert A.dest_dir("Documents/Scuola") == h / "Documents" / "Scuola"


def test_mac_nomi_inglesi_e_percorso_assoluto():
    with tempfile.TemporaryDirectory() as d:
        h = Path(d).resolve(); _mk(h, "Desktop", "Documents", "Downloads", "Movies", "Music", "Pictures")
        (h / "Downloads" / "a b.pdf").write_bytes(b"x")
        with _Sim(h, "mac"):
            r = A.real_dirs()
            assert set(r) == set(A.ROOT_NAMES) and r["Video"] == h / "Movies"
            assert A.normalize_rel(str(h / "Downloads" / "a b.pdf")) == "Scaricati/a b.pdf"
            assert A.normalize_rel("~/Downloads/a b.pdf") == "Scaricati/a b.pdf"
            assert A.normalize_rel("movies/x.mp4") == "Video/x.mp4"
            ok, name, files = A.plan_download([A.normalize_rel(str(h / "Downloads" / "a b.pdf"))])
            assert ok and name == "a b.pdf", name
            assert A.normalize_rel("/etc/passwd") == "/etc/passwd" and A.resolve_in_roots("/etc/passwd") is None


def test_windows_known_folder_spostata_e_onedrive():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as other:
        h = Path(d).resolve(); o = Path(other).resolve()
        _mk(h, "Downloads", "OneDrive/Desktop"); _mk(o, "Docs")
        (o / "Docs" / "tesi.docx").write_bytes(b"x")
        with _Sim(h, "win", {1: o / "Docs"}):   # Documenti spostata su un altro disco (cartella nota)
            r = A.real_dirs()
            assert r["Documenti"] == o / "Docs" and r["Scaricati"] == h / "Downloads" and r["Scrivania"] == h / "OneDrive" / "Desktop"
            assert A.find_files("tesi") == ["Documenti/tesi.docx"]
            ok, shown = A.export_copy(h / "Downloads" / "none", "Documents")   # file inesistente: rifiutato, senza eccezioni
            assert not ok
            (h / "Downloads" / "ok.txt").write_bytes(b"x")
            ok, shown = A.export_copy(h / "Downloads" / "ok.txt", "Documents/Sotto")
            assert ok and shown == "Documenti/Sotto/ok.txt", shown   # niente ValueError: la cartella sta fuori dalla home
            assert (o / "Docs" / "Sotto" / "ok.txt").exists()


def test_windows_percorsi_pericolosi_e_nomi_riservati():
    with tempfile.TemporaryDirectory() as d:
        h = Path(d).resolve(); _mk(h, "Documents", "Downloads")
        with _Sim(h, "win"):
            for bad in ("C:/Windows/System32", "Documents/C:/x", "Documents/a:stream", "Documents/../x", "Documents/.ssh", "\\\\server\\share\\x"):
                assert A.resolve_in_roots(bad) is None, bad
                assert A.dest_dir(bad) is None, bad
            assert A.dest_dir("Documents/NUL") is None and A.dest_dir("Documents/aux.txt") is None
            assert A.safe_name("CON.txt") == "_CON.txt" and A.safe_name("nul") == "_nul" and A.safe_name("COM1.log") == "_COM1.log"
            assert A.safe_name("con1.txt") == "con1.txt"
            (h / "Downloads" / "desktop.ini").write_bytes(b"x"); (h / "Downloads" / "Thumbs.db").write_bytes(b"x")
            (h / "Downloads" / "v.pdf").write_bytes(b"x")
            assert A.newest("Downloads", 5) == ["Scaricati/v.pdf"], A.newest("Downloads", 5)
            names = [i["name"] for i in A.listing("Downloads")["items"]]
            assert names == ["v.pdf"], names


def test_estensioni_eseguibili_di_windows_e_mac_rifiutate():
    with tempfile.TemporaryDirectory() as d:
        for n in ("a.lnk", "b.reg", "c.vbs", "d.command", "e.dmg", "f.pkg", "g.hta", "h.scpt"):
            ok, why = A.save(Path(d), n, b"x", "c1")
            assert not ok and "non ammesso" in why, n
        assert A.save(Path(d), "foto.jpg", b"x", "c1")[0]


def test_etichette_in_inglese():
    with tempfile.TemporaryDirectory() as d:
        h = Path(d).resolve(); _mk(h, "Downloads", "Documents")
        old = os.environ.get("VABS_LANG")
        try:
            with _Sim(h, "mac"):
                os.environ["VABS_LANG"] = "en"
                assert [i["name"] for i in A.listing("")["items"]] == ["Documents", "Downloads"]
                os.environ["VABS_LANG"] = "it"
                assert [i["name"] for i in A.listing("")["items"]] == ["Documenti", "Scaricati"]
        finally:
            if old is None:
                os.environ.pop("VABS_LANG", None)
            else:
                os.environ["VABS_LANG"] = old


def test_maintain_mostra_il_modello_locale_e_le_alternative():
    """fix179: --maintain dice anche quale modello locale è in uso e quali alternative con strumenti stanno nel budget (senza scaricare nulla)."""
    from vabs import local_models, selfimprove
    oh, om, oi = local_models.hardware, selfimprove._models_of, local_models.installed_models
    local_models.installed_models = lambda *a, **k: ({"qwen2.5:1.5b": 0.9}, True)   # niente Ollama vero: il test non dipende dal PC
    local_models.hardware = lambda *a, **k: {"ram_total": 7.6, "ram_free": 5.3, "vram": 6.0, "cores": 12, "load": 0.1}
    selfimprove._models_of = lambda router, prov: ["qwen2.5:1.5b"] if prov == "ollama" else []
    try:
        out = selfimprove.local_hint(object())
        assert out and "budget" in out[0], out
        assert any("qwen3:4b-instruct" in l or "llama3.2:3b" in l for l in out[1:]), out
        assert not any("da installare" in l and "qwen3:4b " in l for l in out), "il qwen3:4b che ragiona non si propone"
        assert not any("qwen2.5:7b" in l for l in out), "oltre il budget: non si propone"
        assert any("scarica" in l for l in out)
        selfimprove._models_of = lambda router, prov: (_ for _ in ()).throw(RuntimeError("x"))
        assert selfimprove.local_hint(object()) == []   # informazione accessoria: mai un'eccezione
    finally:
        local_models.hardware, selfimprove._models_of, local_models.installed_models = oh, om, oi


if __name__ == "__main__":
    fails = tot = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            tot += 1
            try:
                fn()
                print("OK", name)
            except Exception as e:  # noqa: BLE001
                import traceback
                fails += 1
                print("KO", name, repr(e)); traceback.print_exc(limit=3)
    print(f"test_fix178: {tot - fails}/{tot}")
    sys.exit(1 if fails else 0)
