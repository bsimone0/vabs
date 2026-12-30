"""
vabs/watcher.py — Controllo locale del dispositivo SENZA token: file/cartelle cambiati + salute del sistema.

Tutto il lavoro lo fa codice locale (os.scandir, psutil, systemctl, journalctl). L'LLM interviene SOLO se c'è qualcosa da dire
e SOLO se lo chiedi (summarize=True): riceve un digest di poche righe, mai l'elenco completo.

  cfg  = WatchConfig(data_dir())            cfg.add("~/progetti") · cfg.remove(...) · cfg.paths
  rep  = check(cfg, commit=True)            confronta con lo snapshot precedente (e lo aggiorna se commit=True)
  rep.text · rep.changed · rep.alerts       digest compatto + avvisi di salute

Le regole di .agentignore (default compresi: .env, chiavi, ecc.) valgono anche qui: quei file non entrano mai nello snapshot.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .agentignore import AgentIgnore
from .config import atomic_write

__all__ = ["WatchConfig", "WatchReport", "scan", "diff_snapshots", "health_alerts", "check", "summarize"]

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".cache", ".mypy_cache", ".pytest_cache", ".ruff_cache",
             ".vabs", "dist", "build", ".tox", ".idea", ".vscode"}
MAX_FILES = 50_000


class WatchConfig:
    def __init__(self, data: str | Path) -> None:
        self.data = Path(data)
        self.file = self.data / "watch.json"
        self.snap_dir = self.data / "snapshots"
        self.paths: list[str] = []
        try:
            self.paths = [str(p) for p in json.loads(self.file.read_text(encoding="utf-8")).get("paths", [])]
        except (OSError, ValueError):
            pass

    def _save(self) -> None:
        atomic_write(self.file, json.dumps({"paths": self.paths}, indent=1))

    def add(self, path: str | Path) -> Path:
        p = Path(path).expanduser().resolve()
        if not p.is_dir():
            raise ValueError(f"non è una cartella: {p}")
        if str(p) not in self.paths:
            self.paths.append(str(p))
            self._save()
        return p

    def remove(self, path: str | Path) -> bool:
        p = str(Path(path).expanduser().resolve())
        if p in self.paths:
            self.paths.remove(p)
            self._save()
            return True
        return False

    def snap_file(self, path: str) -> Path:
        return self.snap_dir / (hashlib.sha1(path.encode(), usedforsecurity=False).hexdigest()[:16] + ".json")


Snapshot = dict[str, list[int]]   # percorso relativo -> [mtime_s, size]  (size -1 = cartella)


def scan(root: str | Path, max_files: int = MAX_FILES) -> tuple[Snapshot, bool]:
    """Snapshot (mtime, dimensione) di una cartella. Salta cartelle di build/cache e tutto ciò che .agentignore protegge."""
    base = Path(root).resolve()
    guard = AgentIgnore(base, allow_outside_read=True)
    snap: Snapshot = {}
    stack = [base]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                entries = list(it)
        except OSError:
            continue
        for e in entries:
            rel = os.path.relpath(e.path, base).replace(os.sep, "/")
            try:
                is_dir = e.is_dir(follow_symlinks=False)
                if is_dir and e.name in SKIP_DIRS:
                    continue
                if guard.matches(rel, is_dir):
                    continue
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            snap[rel] = [int(st.st_mtime), -1 if is_dir else st.st_size]
            if is_dir:
                stack.append(Path(e.path))
            if len(snap) >= max_files:
                return snap, True
    return snap, False


def diff_snapshots(old: Snapshot, new: Snapshot) -> dict[str, list[str]]:
    added = sorted(k for k in new if k not in old)
    removed = sorted(k for k in old if k not in new)
    modified = sorted(k for k in new if k in old and new[k][1] != -1 and new[k] != old[k])
    return {"added": added, "removed": removed, "modified": modified}


def _group(paths: list[str], limit: int) -> str:
    if len(paths) <= limit:
        return ", ".join(paths)
    c = Counter(p.split("/")[0] + ("/" if "/" in p else "") for p in paths)
    return ", ".join(f"{k} ({n})" for k, n in c.most_common(limit))


def digest(root: str, d: dict[str, list[str]], since: float | None, limit: int = 12) -> str:
    since_txt = time.strftime(" dal %Y-%m-%d %H:%M", time.localtime(since)) if since else ""
    lines = [f"📁 {root}{since_txt}"]
    for key, sign, label in (("added", "+", "nuovi"), ("modified", "~", "modificati"), ("removed", "-", "rimossi")):
        if d[key]:
            lines.append(f"  {sign} {len(d[key])} {label}: {_group(d[key], limit)}")
    return "\n".join(lines)


# ---------------------------------------------------------------------- salute del sistema (nessun LLM)
def _cmd(args: list[str]) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=6, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def health_alerts() -> list[str]:
    alerts: list[str] = []
    for label, path in (("/", "/"), ("home", str(Path.home()))):
        try:
            u = shutil.disk_usage(path)
            if u.used / u.total >= 0.90:
                alerts.append(f"disco {label} al {u.used / u.total:.0%} ({u.free // 2**30} GB liberi)")
        except OSError:
            pass
    avail_mb: int | None = None
    try:
        import psutil
        avail_mb = psutil.virtual_memory().available // 2**20
    except Exception:  # noqa: BLE001
        try:
            for ln in Path("/proc/meminfo").read_text().splitlines():
                if ln.startswith("MemAvailable:"):
                    avail_mb = int(ln.split()[1]) // 1024
        except (OSError, ValueError):
            pass
    if avail_mb is not None and avail_mb < 400:
        alerts.append(f"RAM disponibile bassa: {avail_mb} MB")
    try:
        if os.getloadavg()[0] > (os.cpu_count() or 1) * 2:
            alerts.append(f"carico CPU alto: {os.getloadavg()[0]:.1f}")
    except (OSError, AttributeError):   # su Windows os.getloadavg non esiste
        pass
    if shutil.which("systemctl"):
        for scope in ([], ["--user"]):
            for ln in _cmd(["systemctl", *scope, "--failed", "--no-legend", "--plain"]).splitlines():
                if ln.strip():
                    alerts.append(("unità utente " if scope else "unità ") + "fallita: " + ln.split()[0])
    if shutil.which("journalctl"):
        n = len([x for x in _cmd(["journalctl", "-p", "err", "--since", "-1h", "--no-pager", "-q"]).splitlines() if x.strip()])
        if n > 20:
            alerts.append(f"{n} errori nel journal nell'ultima ora")
    return alerts


# ---------------------------------------------------------------------- controllo completo
@dataclass
class WatchReport:
    text: str = ""
    changed: bool = False
    alerts: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    dirs: list[tuple[str, dict[str, int]]] = field(default_factory=list)   # quanti file nuovi, modificati e tolti, per cartella

    @property
    def interesting(self) -> bool:
        return self.changed or bool(self.alerts)


def check(cfg: WatchConfig, commit: bool = True, with_health: bool = True, paths: list[str] | None = None) -> WatchReport:
    rep = WatchReport()
    parts: list[str] = []
    cfg.snap_dir.mkdir(parents=True, exist_ok=True)
    for path in paths or cfg.paths:
        new, truncated = scan(path)
        sf = cfg.snap_file(path)
        try:
            old_rec: dict[str, Any] | None = json.loads(sf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old_rec = None
        if old_rec is None:
            rep.notes.append(f"{path}: prima scansione, baseline di {len(new)} voci" + (" (troncata)" if truncated else ""))
        else:
            d = diff_snapshots(old_rec["entries"], new)
            if any(d.values()):
                rep.changed = True
                parts.append(digest(path, d, old_rec.get("ts")))
                rep.dirs.append((path, {k: len(v) for k, v in d.items()}))
            if truncated:
                rep.notes.append(f"{path}: oltre {MAX_FILES} voci, controllo parziale: restringi la cartella")
        if commit or old_rec is None:
            atomic_write(sf, json.dumps({"ts": time.time(), "path": path, "entries": new}, separators=(",", ":")))
    if with_health:
        rep.alerts = health_alerts()
    if rep.alerts:
        parts.append("⚠ " + "\n⚠ ".join(rep.alerts))
    rep.text = "\n".join(parts) if parts else "Nessun cambiamento e nessun problema rilevato."
    if rep.notes:
        rep.text += "\n" + "\n".join("• " + n for n in rep.notes)
    return rep


async def summarize(router: Any, text: str) -> str:
    """Riassunto a 2-3 righe con il modello 'fast': poche centinaia di token, solo su richiesta."""
    try:
        res = await router.chat(
            [{"role": "system", "content": "Riassumi in italiano, in massimo 3 righe, cosa è cambiato su questo computer e cosa merita attenzione."},
             {"role": "user", "content": text[:2500]}], task="fast", max_tokens=200)
        return res["text"].strip() or text
    except Exception:  # noqa: BLE001 - il digest locale resta valido
        return text


async def acheck(cfg: WatchConfig, **kw: Any) -> WatchReport:
    return await asyncio.to_thread(check, cfg, **kw)
