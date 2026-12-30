"""
vabs/autotest.py — AUTOCOLLAUDO: V.A.B.S rifà da solo TUTTE le prove fatte dall'inizio.

  0. BACKUP prima di tutto: progetto intero (anche .git, mai .env) + dati, in <dati>/backups/ (0600).
  1. SUITE dei test (elenco nella riga «Test:» di CLAUDE.md), con ulimit/timeout: zero token.
  2. COLLAUDO AUTOMATICO con modelli veri: docs/collaudo-auto (giro.sh, webtest.py, b10.py) su una ~/prova-vabs nuova.
  3. CONTROLLO TEORICO delle prove che servono mani o dispositivi (telefono, voce, altri PC): Claude segue
     nel codice il percorso di ogni prova del Collaudo (docs/collaudo.html) e dà OK / DUBBIO / KO con file:riga.
  4. CORREZIONI in modalità auto, senza Sì/No (i dubbi veri → «salta», mai «esegui» fuori dalla cartella): ogni modifica
     passa dalla verifica automatica (test collegati, corpus di attacchi, revisione Haiku).
  5. SUITE DI NUOVO: se ci sono test rotti che PRIMA andavano, si torna da soli al backup (la versione modificata resta
     salvata a parte) → nessun progresso perso, nessun peggioramento tenuto.
Rapporto in logs/autocollaudo-<data>.md + avviso (desktop e telefono).
Uso: `./vabs.sh --autocollaudo [completo|rapido|parallelo|ripristina FILE]` · in chat `/autocollaudo` (parte in sottofondo).
"""
from __future__ import annotations

import asyncio
import html
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import oscompat, verify

__all__ = ["Item", "catalog", "suite_names", "scripted_ids", "backup_project", "restore_project", "parse_results",
           "parse_theory", "Run", "run"]

SUITE_RX = re.compile(r"for t in ([^;]+);|for f in (tests/test_\*\.py);")   # da quando CLAUDE.md dice «tutti i file» l'autocollaudo rispondeva «non disponibile»
RES_RX = re.compile(r"^\s*([A-Z]\d{1,2})\s+(OK|KO)\b[ :·-]*(.*)$", re.M)
THEORY_RX = re.compile(r"^\W*([A-Z]\d{1,2})\W+(OK|DUBBIO|KO)\b\W*(.*)$", re.M | re.I)
ROW_RX = re.compile(r'\["([A-Z]\d{1,2})",\d,"((?:[^"\\]|\\.)*)","((?:[^"\\]|\\.)*)","((?:[^"\\]|\\.)*)"\]')
SEC_RX = re.compile(r'\{k:"([A-Z])",t:"([^"]*)"')
Z_RX = re.compile(r'\["(Z\d)","([^"]*)"\]')
MAX_FIX_TURNS = 6
PROVA = Path.home() / "prova-vabs"
PROVA_PAR = Path.home() / "prova-vabs-auto"   # cartella del giro in parallelo (~/prova-vabs resta all'utente)


@dataclass
class Item:
    id: str
    sec: str
    title: str
    how: str = ""
    expected: str = ""


def _plain(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s.replace('\\"', '"'))).strip()


PRIVATE_DOCS = ("docs/collaudo.html", "CLAUDE.md")


class CollaudoMissing(RuntimeError):
    """mancano i documenti del collaudo (distribuzione pubblica)."""


def missing_private(root: Path | str) -> list[str]:
    """documenti del collaudo che mancano. Nella copia pubblica docs/collaudo.html e CLAUDE.md (con la riga
    «for t in …» della suite) non ci sono: l'autocollaudo completo esiste solo nell'ambiente di sviluppo privato."""
    root = Path(root)
    miss = [f for f in PRIVATE_DOCS if not (root / f).is_file()]
    if "CLAUDE.md" not in miss:
        try:
            if not SUITE_RX.search((root / "CLAUDE.md").read_text(encoding="utf-8")):
                miss.append("CLAUDE.md (riga della suite dei test)")
        except (OSError, UnicodeDecodeError):
            miss.append("CLAUDE.md (illeggibile)")
    return miss


def unavailable_message(missing: list[str]) -> str:
    return ("✗ autocollaudo non disponibile in questa copia: il collaudo completo esiste solo nell'ambiente di sviluppo "
            f"privato di V.A.B.S (mancano: {', '.join(missing)}). Nessuna prova è stata eseguita. Per controllare questa "
            "installazione: la suite dei test (vedi CONTRIBUTING.md) e ./vabs.sh --controlli / --diagnostica.")


def catalog(root: Path | str) -> list[Item]:
    """Tutte le prove del Collaudo (docs/collaudo.html), prova Z compresa."""
    f = Path(root) / "docs" / "collaudo.html"
    if not f.is_file():
        raise CollaudoMissing(unavailable_message(["docs/collaudo.html"]))
    text = f.read_text(encoding="utf-8")
    secs = {m.start(): f"{m.group(1)} {m.group(2)}" for m in SEC_RX.finditer(text)}
    out: list[Item] = []
    for m in ROW_RX.finditer(text):
        sec = [v for k, v in secs.items() if k < m.start()]
        out.append(Item(m.group(1), sec[-1] if sec else "", _plain(m.group(2)), _plain(m.group(3)), _plain(m.group(4))))
    out += [Item(m.group(1), "Z Prova decisiva", _plain(m.group(2))) for m in Z_RX.finditer(text)]
    return out


def suite_names(root: Path | str) -> list[str]:
    f = Path(root) / "CLAUDE.md"
    if not f.is_file():
        raise CollaudoMissing(unavailable_message(["CLAUDE.md"]))
    m = SUITE_RX.search(f.read_text(encoding="utf-8"))
    if m and m.group(2):
        return sorted(p.stem for p in (Path(root) / "tests").glob("test_*.py"))
    return m.group(1).split() if m else []


def scripted_ids(root: Path | str) -> set[str]:
    """Prove che gli script di docs/collaudo-auto fanno davvero (con modelli veri)."""
    d = Path(root) / "docs" / "collaudo-auto"
    ids = set(re.findall(r"\bres ([A-Z]\d{1,2}) ", (d / "giro.sh").read_text(encoding="utf-8")))
    ids |= set(re.findall(r'"([A-Z]\d{1,2})"', (d / "webtest.py").read_text(encoding="utf-8")))
    return ids | {"A4", "B10"}


def parse_results(text: str) -> dict[str, tuple[bool, str]]:
    out: dict[str, tuple[bool, str]] = {}
    for m in RES_RX.finditer(text or ""):
        ok = m.group(2) == "OK"
        if m.group(1) not in out or not ok:   # una prova ripetuta conta KO se una volta è KO
            out[m.group(1)] = (ok, m.group(3).strip()[:160])
    a4 = re.search(r"pronta: (True|False) in [\d.]+s · risposta: (True|False) in ([\d.]+)s", text or "")
    if a4:
        out["A4"] = (a4.group(1) == a4.group(2) == "True", f"risposta in {a4.group(3)} s")
    return out


def parse_theory(text: str) -> dict[str, tuple[str, str]]:
    return {m.group(1): (m.group(2).upper(), m.group(3).strip()[:300]) for m in THEORY_RX.finditer(text or "")}


# ---------------------------------------------------------------------- backup e ripristino
def _files(root: Path) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "-co", "--exclude-standard"],
                         capture_output=True, check=True).stdout.decode(errors="replace")
    return [f for f in out.split("\0") if f and not f.lower().endswith(".env") and Path(f).name.lower() != ".env"]


def backup_project(root: Path | str, data: Path | str) -> Path:
    """Copia del progetto (file del repository, anche non ancora salvati in git, + la cartella .git), mai .env."""
    root, dest = Path(root), Path(data) / "backups"
    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o700)
    stem = time.strftime(f"progetto-{root.name}-%Y%m%d-%H%M%S")
    out, n = dest / f"{stem}.tar.gz", 1
    while out.exists():   # due backup nello stesso secondo: mai sovrascrivere quello buono
        n += 1
        out = dest / f"{stem}-{n}.tar.gz"
    old = os.umask(0o077)
    try:
        with tarfile.open(out, "w:gz") as tf:
            for f in _files(root):
                if (root / f).is_file():
                    tf.add(str(root / f), arcname=f, recursive=False)
            if (root / ".git").is_dir():
                tf.add(str(root / ".git"), arcname=".git")
    finally:
        os.umask(old)
    os.chmod(out, 0o600)
    return out


def restore_project(root: Path | str, archive: Path | str) -> list[str]:
    """Riporta il progetto com'era nel backup: file ripristinati, file NUOVI (non nel backup e non ignorati) tolti.
    .env e i file ignorati da git non si toccano. Restituisce i file tolti."""
    root = Path(root)
    with tarfile.open(archive) as tf:
        names = {n for n in tf.getnames() if not n.startswith(".git/") and n != ".git"}
        gone = [f for f in _files(root) if f not in names]
        members = []
        for m in tf.getmembers():
            target = root / m.name
            if m.isfile() and target.exists():
                if m.name.startswith(".git/objects/"):
                    continue   # oggetti git: stesso nome = stesso contenuto, e sono in sola lettura
                if not os.access(target, os.W_OK):
                    target.chmod(target.stat().st_mode | 0o200)
            members.append(m)
        tf.extractall(root, members=members, filter="data")
    for f in gone:
        try:
            (root / f).unlink()
        except OSError:
            pass
    return gone


# ---------------------------------------------------------------------- esecuzione
@dataclass
class Run:
    root: Path
    data: Path
    log: Path
    started: float = field(default_factory=time.time)
    backup: Path | None = None
    data_backup: Path | None = None
    suite_before: list[tuple[str, bool, str]] = field(default_factory=list)
    suite_after: list[tuple[str, bool, str]] = field(default_factory=list)
    scripts: dict[str, tuple[bool, str]] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    theory: dict[str, tuple[str, str]] = field(default_factory=dict)
    fixes: list[str] = field(default_factory=list)
    restored: bool = False
    report_path: Path | None = None
    prova: Path | None = None   # None = PROVA letta al momento (non fissata alla definizione della classe)
    parallel: bool = False

    def say(self, line: str) -> None:
        print(time.strftime("%H:%M:%S ") + line, flush=True)   # avanzamento visibile in logs/autocollaudo-ultimo.out
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + line + "\n")


async def run_suite(root: Path, names: list[str], par: int = 3) -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []
    for i in range(0, len(names), par):
        batch = [root / "tests" / f"{n}.py" for n in names[i:i + par] if (root / "tests" / f"{n}.py").exists()]
        out += await verify.run_tests(root, batch, boxed=False)   # la suite prova la gabbia, da dentro non può
    return out


async def _proc(cmd: list[str], cwd: Path, timeout: float, env: dict[str, str] | None = None) -> str:
    try:
        p = await asyncio.create_subprocess_exec(*cmd, cwd=str(cwd), stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                                                 env={**os.environ, **(env or {})}, start_new_session=True)
    except OSError as e:
        return f"(non avviato: {e})"
    try:
        out, _ = await asyncio.wait_for(p.communicate(), timeout)
    except asyncio.TimeoutError:
        from .oscompat import kill_tree
        kill_tree(p.pid, hard=True)
        await p.wait()
        return "(interrotto: tempo scaduto)"
    return out.decode(errors="replace")


def _fresh_prova(prova: Path = PROVA) -> None:
    """Cartella di prova nuova per il giro (quella vecchia va in una cartella temporanea, non si cancella)."""
    if prova.exists():
        shutil.move(str(prova), tempfile.mkdtemp(prefix="vabs-prova-vecchia-"))
    prova.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=prova, check=False)


async def run_scripts(r: Run, only: list[str] | None = None) -> None:
    from . import oscompat, osservice   # anche su macOS/Windows (Git Bash), app web dal servizio di quel sistema
    d = r.root / "docs" / "collaudo-auto"
    py = str(Path(oscompat.venv_bin(r.root / ".venv")) / ("python.exe" if osservice.current() == "win" else "python"))
    logs = r.data / "autocollaudo" / "giro"
    logs.mkdir(parents=True, exist_ok=True)
    if not only:
        _fresh_prova(r.prova)
    env = {"S": str(logs), "VABS_PROVA": str(r.prova)}
    r.say(f"giro.sh (modelli veri, in {r.prova})…")
    out = await _proc([oscompat.find_bash() or "bash", str(d / "giro.sh"), *(only or [])], r.prova, 5400, env)
    r.scripts.update(parse_results(out))
    if only and not any(i in only for i in ("G2", "G3", "G4", "G5", "G7", "J1", "J2", "J3", "O12", "R7", "R8", "B10")):
        return
    if r.parallel:   # webtest fa /clear sulla chat dell'app web: disturberebbe le prove dell'utente
        r.skipped.append("app web non provata (modalità parallelo): G2-G5 G7 J1-J3 O12 R7 R8 → giro completo o rapido")
        web_ok = None
    elif osservice.current() != "linux":
        web_ok = osservice.active("web")   # servizio web di --web-setup (launchd / Esecuzione automatica)
    else:
        web_ok = subprocess.run(["systemctl", "--user", "start", "vabs-web.socket"], capture_output=True).returncode == 0
    if web_ok:
        r.say("webtest.py (app web)…")
        r.scripts.update(parse_results(await _proc([py, str(d / "webtest.py")], r.root, 1800)))
    elif web_ok is False:
        r.skipped.append("app web: il servizio vabs-web non parte (prove G2-G7, J1-J3, O12, R7, R8 non fatte)")
    for mode in ("classic", "tui"):
        res = parse_results(await _proc([py, str(d / "b10.py"), mode], r.root, 600, env))
        if "B10" in res:
            ok, note = res["B10"]
            prev = r.scripts.get("B10", (True, ""))
            r.scripts["B10"] = (ok and prev[0], f"{mode}: {'OK' if ok else 'KO'} " + prev[1])


THEORY_PROMPT = """AUTOCOLLAUDO, controllo TEORICO. Queste prove del collaudo di V.A.B.S servono mani o dispositivi
(telefono, voce, altri PC) e non posso farle davvero. Per OGNUNA segui nel codice di ~/vabs il percorso
che la prova attraversa (delega le letture alla squadra gratuita, a pezzi, con estratti file:riga) e decidi se, in
teoria, il risultato atteso si ottiene. Se trovi un bug evidente e la correzione è sicura e dentro ~/vabs, CORREGGILO
e aggiungi o aggiorna un test in tests/. Non fare commit, non usare la rete se non serve.
Alla fine scrivi UNA riga per prova, esattamente in questa forma (e nient'altro dopo le righe):
ID | OK oppure DUBBIO oppure KO | motivo breve con file:riga

{items}"""

FIX_PROMPT = """AUTOCOLLAUDO, correzioni. Questi controlli sono falliti. Trova la causa vera di ognuno nel codice di ~/vabs
e correggila (modalità auto: niente conferme). Regole: non togliere né indebolire controlli di sicurezza o test per far
passare qualcosa; se la prova è sbagliata lei (aspettativa superata da una decisione dell'utente scritta in STATO.md),
non toccare il codice e dillo; aggiungi o aggiorna un test per ogni correzione; niente commit.
Alla fine una riga per problema: ID | CORRETTO oppure NON CORRETTO | cosa hai fatto (file:riga).

{items}"""


def _batches(items: list[Item]) -> list[list[Item]]:
    by: dict[str, list[Item]] = {}
    for it in items:
        by.setdefault(it.sec[:1], []).append(it)
    out: list[list[Item]] = []
    for group in by.values():
        out += [group[i:i + 8] for i in range(0, len(group), 8)]
    return out


def _fmt(it: Item) -> str:
    return f"- {it.id} ({it.sec}) {it.title}. Come: {it.how[:300]} Atteso: {it.expected[:300]}"


async def _turn(agent: Any, prompt: str) -> str:
    agent.replies = 0   # il limite delle 10 risposte vale per le chat dell'utente, non per l'autocollaudo
    await agent.run_turn(prompt)
    return agent.last_reply or ""


def _claude_low(agent: Any) -> bool:
    core = getattr(agent, "core", None)
    try:
        return core is not None and core.pressure()[0] == "stop"   # senza cervello lavora la squadra gratuita
    except Exception:  # noqa: BLE001
        return False


async def run(root: Path | str, data: Path | str, make_agent: Callable[[Path], Any] | None, quick: bool = False,
              notify: Callable[[str, str], None] | None = None, parallel: bool = False) -> Run:
    """parallel: mentre l'utente fa le sue prove. Cartella ~/prova-vabs-auto, niente app web, niente teoria
    né correzioni, suite un test alla volta, e MAI ripristino: un test peggiorato è dell'utente, si segnala e basta."""
    root, data = Path(root).resolve(), Path(data)
    (root / "logs").mkdir(exist_ok=True)
    r = Run(root, data, root / "logs" / time.strftime("autocollaudo-%Y%m%d-%H%M.log"))
    r.prova = PROVA
    if parallel:
        r.prova, r.parallel, quick = PROVA_PAR, True, True
    par = 1 if parallel else 3
    from . import backup
    r.backup = backup_project(root, data)
    r.data_backup = backup.make(data)
    r.say(f"backup: {r.backup} · dati: {r.data_backup}")
    names = suite_names(root)
    r.say(f"suite: {len(names)} test…")
    r.suite_before = await run_suite(root, names, par)
    r.say(f"suite: {sum(ok for _, ok, _ in r.suite_before)}/{len(r.suite_before)} OK")
    await run_scripts(r)
    r.say(f"collaudo automatico: {sum(ok for ok, _ in r.scripts.values())}/{len(r.scripts)} OK")
    agent = None
    if not quick and make_agent is not None:
        agent = make_agent(root)
        manual = [it for it in catalog(root) if it.id not in r.scripts]
        for batch in _batches(manual):
            if _claude_low(agent):
                r.skipped.append("controllo teorico fermato: quota Claude esaurita (riprova più tardi)")
                break
            r.say("teoria: " + " ".join(i.id for i in batch))
            r.theory.update(parse_theory(await _turn(agent, THEORY_PROMPT.format(items="\n".join(map(_fmt, batch))))))
            agent.clear()
        bad = [f"- suite {n}: {tail[-400:]}" for n, ok, tail in r.suite_before if not ok]
        bad += [f"- {i} (collaudo automatico): {note}" for i, (ok, note) in r.scripts.items() if not ok]
        bad += [f"- {i} (teoria, {v}): {why}" for i, (v, why) in r.theory.items() if v == "KO"]
        for k in range(0, min(len(bad), MAX_FIX_TURNS * 4), 4):
            if _claude_low(agent):
                r.skipped.append("correzioni fermate: quota Claude esaurita")
                break
            r.say("correzioni: " + str(k // 4 + 1))
            r.fixes.append(await _turn(agent, FIX_PROMPT.format(items="\n".join(bad[k:k + 4]))))
            agent.clear()
    r.suite_after = await run_suite(root, names, par)
    before_ok = {n for n, ok, _ in r.suite_before if ok}
    worse = [n for n, ok, _ in r.suite_after if not ok and n in before_ok]
    if worse and r.parallel:
        r.skipped.append(f"test peggiorati durante il giro ({', '.join(worse)}): modifiche di qualcun altro, NON ripristinato")
    elif worse:
        keep = backup_project(root, data)   # la versione modificata non si perde
        restore_project(root, r.backup)
        r.restored = True
        r.say(f"PEGGIORATO ({', '.join(worse)}): ripristinato il backup; versione modificata salvata in {keep}")
        r.skipped.append(f"modifiche annullate perché rompevano {', '.join(worse)}; sono salvate in {keep}")
    elif r.fixes:
        ko = [i for i, (ok, _) in r.scripts.items() if not ok]
        if ko:
            r.say("riprovo le prove automatiche fallite: " + " ".join(ko))
            await run_scripts(r, only=ko)
    r.report_path = write_report(r)
    if notify is not None:
        notify("V.A.B.S · autocollaudo finito", summary(r))
    return r


def summary(r: Run) -> str:
    s_ok = sum(ok for _, ok, _ in r.suite_after)
    c_ok = sum(ok for ok, _ in r.scripts.values())
    t = {v: sum(1 for x, _ in r.theory.values() if x == v) for v in ("OK", "DUBBIO", "KO")}
    return (f"suite {s_ok}/{len(r.suite_after)} · prove automatiche {c_ok}/{len(r.scripts)} · teoria OK {t['OK']}, "
            f"dubbi {t['DUBBIO']}, KO {t['KO']}" + (" · MODIFICHE ANNULLATE (peggioravano)" if r.restored else "")
            + (f" · rapporto: {r.report_path}" if r.report_path else ""))


def write_report(r: Run) -> Path:
    out = r.root / "logs" / time.strftime("autocollaudo-%Y%m%d-%H%M.md", time.localtime(r.started))
    L = [f"# Autocollaudo V.A.B.S — {time.strftime('%d/%m/%Y %H:%M', time.localtime(r.started))}", "",
         f"Durata {(time.time() - r.started) / 60:.0f} min. Backup progetto: `{r.backup}` · dati: `{r.data_backup}`",
         f"Ripristino a mano: `./vabs.sh --autocollaudo ripristina {r.backup}`", "", "## Riepilogo", summary(r), ""]
    if r.skipped:
        L += ["## Non fatto / note"] + [f"- {s}" for s in r.skipped] + [""]
    L += ["## Suite (prima → dopo)"]
    after = {n: ok for n, ok, _ in r.suite_after}
    L += [f"- {n}: {'OK' if ok else 'KO'} → {'OK' if after.get(n) else 'KO'}" for n, ok, _ in r.suite_before
          if not ok or not after.get(n)] or ["- tutti OK prima e dopo"]
    L += ["", "## Collaudo automatico (modelli veri)"] + [f"- {i} {'OK' if ok else 'KO'} {n}" for i, (ok, n) in sorted(r.scripts.items())]
    L += ["", "## Controllo teorico (prove che servono mani o dispositivi)"]
    L += [f"- {i} {v} — {why}" for i, (v, why) in sorted(r.theory.items())] or ["- non fatto"]
    if r.fixes:
        L += ["", "## Correzioni fatte da V.A.B.S"] + [f"### Giro {k + 1}\n{t.strip()}" for k, t in enumerate(r.fixes)]
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


def running(data: Path | str) -> bool:
    try:
        return oscompat.pid_alive(int((Path(data) / "autocollaudo.lock").read_text() or 0))
    except (ValueError, OSError):
        return False


def progress(home: Path | str, n: int = 12) -> list[str]:
    """le ultime righe dell'ultimo giro partito dalla chat o dall'app: a che punto è, o com'è finito."""
    try:
        return [x for x in (Path(home) / "logs" / "autocollaudo-ultimo.out").read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()][-n:]
    except OSError:
        return []


async def cli(arg: str, root: Path, data: Path, make_agent: Callable[[Path], Any] | None,
              notify: Callable[[str, str], None] | None = None) -> int:
    parts = (arg or "completo").split(maxsplit=1)
    if parts[0] not in ("completo", "rapido", "parallelo", "ripristina"):
        print("uso: --autocollaudo [completo|rapido|parallelo|ripristina [FILE]]")
        return 1
    if parts[0] == "ripristina":
        arc = Path(parts[1]).expanduser() if len(parts) > 1 else None
        if arc is None:
            found = sorted((data / "backups").glob(f"progetto-{root.name}-*.tar.gz"))
            arc = found[-1] if found else None
        if arc is None or not arc.exists():
            print("nessun backup del progetto trovato")
            return 1
        keep = backup_project(root, data)
        gone = restore_project(root, arc)
        print(f"✓ progetto riportato a {arc.name} (stato di prima salvato in {keep}; file nuovi tolti: {len(gone)})")
        return 0
    miss = missing_private(root)
    if miss:   # niente collaudo finto né eccezioni nella copia pubblica
        print(unavailable_message(miss))
        return 3
    lock = data / "autocollaudo.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
    except FileExistsError:
        if running(data):
            print("un autocollaudo è già in corso")
            return 1
        lock.unlink(missing_ok=True)
        return await cli(arg, root, data, make_agent, notify)
    try:
        if parts[0] == "parallelo":
            try:
                os.nice(10)   # PC leggero mentre l'utente lavora (i processi figli ereditano)
            except OSError:
                pass
        r = await run(root, data, make_agent, quick=parts[0] == "rapido", notify=notify, parallel=parts[0] == "parallelo")
    finally:
        lock.unlink(missing_ok=True)
    print(summary(r))
    return 0 if not r.restored else 2


def launch_background(home: Path, mode: str = "completo") -> str:
    """Per /autocollaudo in chat: parte come processo separato (sopravvive alla chat), avviso a fine lavoro."""
    log = home / "logs" / "autocollaudo-ultimo.out"
    log.parent.mkdir(exist_ok=True)
    cmd = [str(home / "vabs.sh"), "--dir", str(home), "--autocollaudo", mode]
    from . import sandbox
    if os.environ.get("INVOCATION_ID") and sandbox.limits_available():   # partito dall'app moriva col servizio, che si spegne e si riavvia da solo
        cmd = [shutil.which("systemd-run") or "systemd-run", "--user", "--scope", "--collect", "--quiet", *cmd]
    with open(log, "w") as fh:
        subprocess.Popen(cmd, cwd=str(home),
                         stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT, start_new_session=True)
    return str(log)
