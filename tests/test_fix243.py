"""fix243: allegati, export e download non escono dalle cartelle ammesse (collegamenti, segreti, corse, ZIP, nomi)."""
import io
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from vabs import attachments as A

ok = fail = skip = 0


def check(name, fn):
    global ok, fail
    try:
        good = bool(fn())
    except Exception as e:  # noqa: BLE001 - un'eccezione è un fallimento della prova
        good = False
        name = f"{name} ({type(e).__name__}: {str(e)[:80]})"
    if good:
        ok += 1
    else:
        fail += 1
        print("KO", name)


def data_of(*rels):
    good, name, data = A.build_download(list(rels))
    return (name, data) if good else (None, b"")


tmp = tempfile.TemporaryDirectory()
H = Path(tmp.name).resolve()
D, OUT, W = H / "Documenti", H / "fuori", H / "progetto"
for x in (D, OUT, W):
    x.mkdir()
old_home, old_xdg = Path.home, os.environ.get("XDG_CONFIG_HOME")
Path.home = classmethod(lambda cls: H)
os.environ["XDG_CONFIG_HOME"] = str(H / ".config")

try:
    os.symlink(OUT, H / "prova-link", target_is_directory=True)
    LINKS = True
except (OSError, NotImplementedError):
    LINKS = False
    print("SALTATE: prove con collegamenti (non creabili qui)")

try:
    # ── 2: allegati/ o allegati/<chat> collegamento ──
    if LINKS:
        (W / "allegati").symlink_to(OUT, target_is_directory=True)
        check("allegati collegamento: rifiutato", lambda: not A.save(W, "u.service", b"x")[0])
        check("allegati collegamento (con chat): niente creato fuori", lambda: not A.save(W, "u.txt", b"x", "c1")[0] and not list(OUT.iterdir()))
        W1 = H / "w1"
        (W1 / "allegati").mkdir(parents=True)
        (W1 / "allegati" / "c1").symlink_to(OUT, target_is_directory=True)
        check("allegati/<chat> collegamento: rifiutato", lambda: not A.save(W1, "u.txt", b"x", "c1")[0] and not list(OUT.iterdir()))
    check("cartella di lavoro non ancora creata: salva", lambda: A.save(H / "nuova" / "w", "a.txt", b"x", "c1") == (True, "allegati/c1/a.txt"))

    # ── 1: export su collegamento pendente ──
    (W / "r.txt").write_text("contenuto")
    if LINKS:
        (D / "r.txt").symlink_to(OUT / "creato")

        def export_dangling():
            good, res = A.export_copy(W / "r.txt", "Documenti")
            new = H / res
            return good and not (OUT / "creato").exists() and not new.is_symlink() and new.read_text() == "contenuto"

        check("export: collegamento pendente non seguito, nome nuovo", export_dangling)
        (D / "penzola").symlink_to(OUT / "nondir", target_is_directory=True)
        check("export: sottocartella pendente rifiutata", lambda: not A.export_copy(W / "r.txt", "Documenti/penzola/x")[0] and not (OUT / "nondir").exists())
        (D / ".nasc").mkdir()
        (D / "vis").symlink_to(D / ".nasc", target_is_directory=True)
        check("export: collegamento verso cartella nascosta rifiutato", lambda: not A.export_copy(W / "r.txt", "Documenti/vis")[0] and not list((D / ".nasc").iterdir()))

    # ── 3: stesso nome nello stesso secondo ──
    real_strftime = time.strftime
    time.strftime = lambda f, *a: "000000"
    try:
        def thrice_export():
            names = []
            for c in ("uno", "due", "tre"):
                (W / "k.txt").write_text(c)
                good, res = A.export_copy(W / "k.txt", "Documenti")
                assert good
                names.append(res)
            return len(set(names)) == 3 and [(H / n).read_text() for n in names] == ["uno", "due", "tre"]

        check("export: tre volte nello stesso secondo, niente sovrascritto", thrice_export)

        def thrice_save():
            res = [A.save(H / "w2", "n.txt", c) for c in (b"1", b"2", b"3")]
            return all(r[0] for r in res) and len({r[1] for r in res}) == 3 and [(H / "w2" / r[1]).read_bytes() for r in res] == [b"1", b"2", b"3"]

        check("upload: tre volte nello stesso secondo", thrice_save)
    finally:
        time.strftime = real_strftime

    # ── 4: conta il percorso risolto ──
    (D / "p").mkdir()
    (D / "p" / ".env").write_text("FAKE=1")
    (D / "normale.txt").write_text("normale")
    (D / ".segreta").mkdir()
    (D / ".segreta" / "s.txt").write_text("finto")
    if LINKS:
        (D / "x").symlink_to(D / "p" / ".env")
        (D / "vedo").symlink_to(D / ".segreta", target_is_directory=True)
        (D / "scorciatoia").symlink_to(D / "normale.txt")
        check("collegamento -> .env non scaricabile", lambda: A.downloadable("Documenti/x") is None and data_of("Documenti/x")[0] is None)
        check("collegamento -> cartella nascosta: niente elenco né file", lambda: "error" in A.listing("Documenti/vedo") and A.downloadable("Documenti/vedo/s.txt") is None)
        check("collegamento interno a file normale: si scarica", lambda: data_of("Documenti/scorciatoia")[1] == b"normale")

    # ── 5: segreti e .agentignore sul download ──
    for n in ("id_ed25519", "a.pem", "b.kdbx", "x.gpg", "id_rsa.bak", "id_dsa", "A.PEM2.KEY"):
        (D / n).write_text("finto")
        check(f"non scaricabile: {n}", lambda: A.downloadable(f"Documenti/{n}") is None)
    check("copia in allegati di un segreto rifiutata", lambda: not A.copy_file(W.parent / "w3", D / "x.gpg")[0])
    (D / "prog" / "sub").mkdir(parents=True)
    (D / "prog" / ".agentignore").write_text("riservato.txt\nsub/\n")
    for rel in ("prog/riservato.txt", "prog/sub/dentro.txt", "prog/libero.txt"):
        (D / rel).write_text("x")
    check(".agentignore del progetto: file negato", lambda: A.downloadable("Documenti/prog/riservato.txt") is None)
    check(".agentignore del progetto: cartella negata", lambda: A.downloadable("Documenti/prog/sub/dentro.txt") is None)
    check(".agentignore del progetto: il resto si scarica", lambda: A.downloadable("Documenti/prog/libero.txt") is not None)
    check("i segreti non compaiono tra i recenti/candidati", lambda: not any("a.pem" in r for r in (A.newest("Documenti", 20) or [])) and not any(r.endswith("/a.pem") for r, _ in A.find_candidates("a.pem")))

    # ── 6: il nome originale negato resta negato ──
    for n in (".git-credentials", ".bash_history", ".git-credentials.", "id_dsa", "x.gpg", "id_rsa.bak", ".netrc", ".env"):
        check(f"upload rifiutato: {n}", lambda: not A.save(H / "w4", n, b"finto")[0])
    check("upload normale ammesso: env.txt", lambda: A.save(H / "w4", "env.txt", b"x")[0])

    # ── 7: corsa tra il controllo e l'apertura ──
    if LINKS:
        (OUT / "priv").write_text("FUORI-RADICE")
        real_plan = A.plan_download

        def raced(rels, make):
            def swap(r):
                res = real_plan(r)
                make()
                return res

            A.plan_download = swap
            try:
                good, _, fh, _ = A.open_download(rels)
                if fh is None:
                    return not good
                body = fh.read()
                fh.close()
                return b"FUORI-RADICE" not in body and not good
            finally:
                A.plan_download = real_plan

        def swap_file(name):
            (D / name).unlink()
            (D / name).symlink_to(OUT / "priv")

        (D / "t.txt").write_text("innocuo")
        # src già approvato (risolto) che poi diventa un collegamento: non si segue
        (D / "approvato.txt").symlink_to(D / "p" / ".env")
        check("export: sorgente diventato collegamento", lambda: not A.export_copy(D / "approvato.txt", "Documenti/uscita")[0] and not list((D / "uscita").glob("*")))
        check("allegati: sorgente diventato collegamento", lambda: not A.copy_file(H / "w5", D / "approvato.txt")[0] and not (H / "w5").exists())
        check("corsa: file diventato collegamento", lambda: raced(["Documenti/t.txt"], lambda: swap_file("t.txt")))
        (D / "t1.txt").write_text("innocuo")
        (D / "t2.txt").write_text("innocuo")
        check("corsa nello ZIP", lambda: raced(["Documenti/t1.txt", "Documenti/t2.txt"], lambda: swap_file("t2.txt")))
        (D / "mezzo").mkdir()
        (D / "mezzo" / "priv").write_text("innocuo")

        def swap_dir():
            (D / "mezzo").rename(D / "mezzo-vecchio")
            (D / "mezzo").symlink_to(OUT, target_is_directory=True)

        check("corsa: cartella intermedia diventata collegamento", lambda: raced(["Documenti/mezzo/priv"], swap_dir))

        (D / "g.txt").write_text("ok")

        def grown():
            def swap(r):
                res = real_plan(r)
                (D / "g.txt").write_bytes(b"0" * 100)
                return res

            old = A.SRC_LIMIT
            A.plan_download, A.SRC_LIMIT = swap, 10
            try:
                return A.open_download(["Documenti/g.txt"])[2] is None
            finally:
                A.plan_download, A.SRC_LIMIT = real_plan, old

        check("corsa: file cresciuto oltre il limite", grown)

    # ── 9: date prima del 1980 ──
    (D / "old.txt").write_text("a")
    os.utime(D / "old.txt", (0, 0))
    (D / "b.txt").write_text("b")

    def old_zip():
        name, body = data_of("Documenti/old.txt", "Documenti/b.txt")
        z = zipfile.ZipFile(io.BytesIO(body))
        return z.read("old.txt") == b"a" and z.getinfo("old.txt").date_time[0] == 1980 and z.getinfo("b.txt").compress_type == zipfile.ZIP_DEFLATED

    check("zip con data < 1980", old_zip)

    # ── 10: nome non UTF-8 ──
    E = D / "e"
    E.mkdir()
    (E / "buono.txt").write_text("a")
    try:
        with open(os.fsencode(E) + b"/cattivo\xff.txt", "wb") as f:
            f.write(b"a")
        BAD = True
    except (OSError, UnicodeError):
        BAD = False
        print("SALTATE: prove con nomi non UTF-8 (non creabili qui)")
    if BAD:
        check("elenco senza nomi non UTF-8", lambda: [i["name"] for i in A.listing("Documenti/e")["items"]] == ["buono.txt"])
        check("recenti senza nomi non UTF-8", lambda: A.newest("Documenti/e", 5) == ["Documenti/e/buono.txt"])
        check("ricerca senza nomi non UTF-8", lambda: A.find_files("cattivo") == [])
        if LINKS:
            os.symlink(os.fsencode(E) + b"/cattivo\xff.txt", os.fsencode(E) + b"/pulito.txt")
            check("collegamento a nome non UTF-8: rifiutato", lambda: A.downloadable("Documenti/e/pulito.txt") is None)

    # ── 11: un singolo .zip arriva com'è ──
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("dentro.txt", "ciao")
    (D / "z.zip").write_bytes(raw.getvalue())
    check("zip singolo identico byte per byte", lambda: data_of("Documenti/z.zip") == ("z.zip", raw.getvalue()))
finally:
    Path.home = old_home
    if old_xdg is None:
        os.environ.pop("XDG_CONFIG_HOME", None)
    else:
        os.environ["XDG_CONFIG_HOME"] = old_xdg
    tmp.cleanup()

print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
