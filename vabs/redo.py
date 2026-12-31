"""
vabs/redo.py — «Rigenera» dopo una nota o un lavoro programmato. Si toglie SOLO ciò che ha creato quella risposta, e solo se è
ancora identico: una nota corretta dall'utente, un lavoro cambiato o già partito restano dove sono, e la risposta non si rifà.
File e comandi stanno in undo.py (redo_turn, touched). Notifiche, telefono, schermo e amministratore non si disfano.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path
from typing import Any

from . import memory, notes, scheduler

__all__ = ["of_note", "of_job", "started", "same", "told", "take", "put", "unline", "changed"]

BAD = (OSError, ValueError, subprocess.SubprocessError)   # ciò che può andare storto togliendo o rimettendo
HEAD = "# Memoria di progetto (V.A.B.S)\n\n"   # VABS.md appena nato (tools_ext.remember)
GONE = "la nota o il lavoro programmato di questa risposta è cambiato: non la posso rifare senza perdere qualcosa"


def changed(back: dict[str, Any]) -> bool:
    """È una nota o un lavoro (e non l'esito di un comando)?"""
    return "note" in back or "job" in back


def _sum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def of_note(saved: Path | None, text: str, line: bool, fresh: bool = False) -> dict[str, Any] | None:
    """`saved`: la nota nella memoria lunga (None = spenta); `line`: scritta anche in VABS.md; `fresh`: VABS.md non c'era."""
    try:
        return {"note": notes.note_id(saved) if saved else "", "sum": _sum(saved.read_bytes()) if saved else "", "text": text, "line": line, "fresh": fresh}
    except (OSError, ValueError):
        return None


def started(data: Path, name: str) -> int:
    """Quando è partito l'ultima volta (cli_admin.run_job riapre il suo .lock a ogni avvio); 0 = mai."""
    try:
        return (Path(data) / "jobs" / f"{name}.lock").stat().st_mtime_ns
    except OSError:
        return 0


def _job_sum(job: scheduler.Job) -> str:
    return _sum(json.dumps(asdict(job), sort_keys=True).encode())


def of_job(job: scheduler.Job, start: int) -> dict[str, Any]:
    return {"job": job.name, "sum": _job_sum(job), "when": job.schedule, "start": start}


def _lines(root: Path) -> list[str]:
    p = Path(root) / memory.FILE
    return p.read_text(encoding="utf-8").splitlines() if p.is_file() else []


def _same(data: Path, root: Path, b: dict[str, Any]) -> bool:
    if "job" in b:
        job = scheduler.JobStore(data).get(b["job"])
        return job is not None and _job_sum(job) == b["sum"] and started(data, b["job"]) == b["start"]
    f = notes.resolve(b["note"]) if b["note"] else None
    return (not b["note"] or (f is not None and _sum(f.read_bytes()) == b["sum"])) and (not b["line"] or _lines(root).count(f"- {b['text']}") == 1)


def same(data: Path, root: Path, made: list[dict[str, Any]]) -> bool:
    """Tutto ciò che quella risposta aveva creato c'è ancora, come l'aveva lasciato?"""
    try:
        return all(_same(data, root, b) for b in made)
    except (OSError, KeyError, TypeError, ValueError):   # ValueError: anche un testo che non è UTF-8
        return False


def told(made: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Per la domanda della pagina."""
    return {"notes": [b["text"] if len(b["text"]) <= 80 else b["text"][:79] + "…" for b in made if "note" in b], "jobs": [f"{b['job']} ({b['when']})" for b in made if "job" in b]}


def unline(root: Path, made: list[dict[str, Any]]) -> None:
    """Toglie da VABS.md le righe di quelle note."""
    p, lines = Path(root) / memory.FILE, {f"- {b['text']}" for b in made if b.get("line")}
    if not lines or not p.is_file():   # l'aveva creato quella risposta, ed è già tornato indietro coi file
        return
    rows = p.read_text(encoding="utf-8").splitlines(keepends=True)
    left = [r for r in rows if r.rstrip("\r\n") not in lines]
    if any(b.get("fresh") for b in made) and "".join(left).strip() == HEAD.strip():
        p.unlink()
    elif left != rows:
        p.write_text("".join(left), encoding="utf-8")


def take(data: Path, root: Path, made: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Toglie ciò che è in `made` e ritorna quanto serve a rimetterlo (put). Se qualcosa non riesce rimette tutto e lo dice (BAD)."""
    gone: list[dict[str, Any]] = []
    try:
        for b in made:
            if "job" in b:
                store = scheduler.JobStore(data)
                job = store.get(b["job"])
                if job is not None:
                    gone.append({"job": asdict(job)})
                    scheduler.uninstall(job.name)
                    store.remove(job.name)
                continue
            f = notes.resolve(b["note"]) if b["note"] else None
            gone.append({**b, "bytes": f.read_bytes() if f else None})
            if f is not None and not notes.delete_note(b["note"]):
                raise OSError("nota non eliminata")
            unline(root, [b])
    except BAD:
        put(data, root, gone)
        raise
    return gone


def put(data: Path, root: Path, gone: list[dict[str, Any]], instead: list[dict[str, Any]] | tuple = ()) -> None:
    """La risposta nuova non è arrivata: torna ciò che take() aveva tolto. `instead`: ciò che la nuova aveva già creato prima di fermarsi."""
    if instead:
        with suppress(*BAD):
            take(data, root, [b for b in instead if same(data, root, [b])])
    store, broken = scheduler.JobStore(data), None
    for b in gone:
        try:
            _back(b, store, root)
        except BAD as e:   # una che non torna non ferma le altre
            broken = broken or e
    if broken is not None:
        raise broken


def _back(b: dict[str, Any], store: scheduler.JobStore, root: Path) -> None:
    if "job" in b:
        job, now = scheduler.Job(**b["job"]), store.get(b["job"]["name"])
        if now is None:
            store.add(job)
        if now is None or now == job:   # se intanto ce n'è un altro con lo stesso nome non si tocca
            scheduler.install(job)
        return
    v = notes.vault_dir()
    if b["bytes"] is not None and v is not None and not (f := v / b["note"]).exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b["bytes"])
        if f.parent != v:
            with open(f.parent.parent / f"{f.parent.name}.md", "a", encoding="utf-8") as idx:
                idx.write(f"- [[{f.stem}]] (nota)\n")
    if b["line"] and f"- {b['text']}" not in _lines(root):
        p = Path(root) / memory.FILE
        p.write_text(memory.insert_note(p.read_text(encoding="utf-8") if p.is_file() else HEAD, b["text"]), encoding="utf-8")
