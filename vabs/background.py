"""
Lavori in background (G3): «fai X e avvisami» o /bg X dal telefono. Il lavoro gira con un SUO agente (contesto,
chat salvata e cervello separati) mentre la chat principale resta libera; i Sì/No arrivano nella stessa app (prefisso
[lavoro N]); a fine lavoro avviso in chat + notifica push. Al massimo MAX_RUNNING insieme (PC leggero).
"""
from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .agent import UI

__all__ = ["BgManager", "BgJob", "strip_request", "MAX_RUNNING"]

MAX_RUNNING = 2
KEEP_DONE = 20
_RX = [re.compile(r"^\s*(in\s+(background|sottofondo))\s*[:,]?\s*", re.I),
       re.compile(r"[\s,;.]*\b(e\s+)?(avvisami|avvertimi|fammi\s+sapere)(\s+quando\s+(hai\s+finito|finisci|è\s+pronto|e'\s+pronto))?\s*[.!]*\s*$", re.I),
       re.compile(r"[\s,;.]*\bin\s+(background|sottofondo)\s*[.!]*\s*$", re.I),
       # l'app in inglese prometteva «... and notify me» ma si capiva solo l'italiano. «let me know» da solo no: si dice di continuo.
       re.compile(r"[\s,;.]*\b(and\s+)?(notify\s+me(\s+when\s+(you\s+are|you're|it's|it\s+is)?\s*(done|finished|ready))?"
                  r"|(let\s+me\s+know|tell\s+me)\s+when\s+(you\s+are|you're|it's|it\s+is)\s+(done|finished|ready))\s*[.!]*\s*$", re.I),
       re.compile(r"[\s,;.]*\b(y\s+)?av[ií]same(\s+cuando\s+(termines|acabes|est[ée]\s+listo))?\s*[.!]*\s*$", re.I),
       re.compile(r"[\s,;.]*\b(et\s+)?(pr[ée]viens|avertis)-moi(\s+quand\s+(tu\s+as\s+fini|c['’]est\s+(pr[êe]t|fini)))?\s*[.!]*\s*$", re.I),
       re.compile(r"[\s,;.]*\b(und\s+)?(benachrichtige\s+mich|sag\s+mir\s+bescheid|gib\s+mir\s+bescheid)(,?\s+wenn\s+(du\s+fertig\s+bist|es\s+fertig\s+ist))?\s*[.!]*\s*$", re.I),
       re.compile(r"[\s,;.]*\b(e\s+)?(avisa-me|me\s+avis[ae])(\s+quando\s+(terminar(es)?|acabar(es)?|estiver\s+pronto))?\s*[.!]*\s*$", re.I),
       re.compile(r"[\s,;.，；。]*(并|然后|再)?(在?(完成|做完|结束)(后|之后|了)?)?(请)?通知我\s*[.!。！]*\s*$"),
       re.compile(r"[\s,;.।]*(और\s+)?((पूरा|ख़त्म|खत्म)\s+(होने|हो\s+जाने)\s+पर\s+)?मुझे\s+सूचित\s+(करो|करें|करना|कर\s+देना)\s*[.!।]*\s*$"),
       re.compile(r"[\s,;.،؛]*(و\s*)?(أبلغني|أخبرني|أعلمني)\s+(عند\s+(الانتهاء|الانتهاء\s+منه)|عندما\s+تنتهي)\s*[.!]*\s*$")]


def strip_request(text: str) -> str | None:
    """Se il testo chiede un lavoro in background, il compito senza la formula; altrimenti None."""
    t, hit = (text or "").strip(), False
    for rx in _RX:
        t2 = rx.sub("", t, count=1)
        if t2 != t:
            hit, t = True, t2.strip()
    return t if hit and len(t) >= 3 else None


def short(s: str, n: int) -> str:
    """taglia a fine parola con «…» (prima: «… in vabs/ tro Nessun…»)."""
    s = " ".join((s or "").split())
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0] if " " in s[:n] else s[:n]
    return cut.rstrip(" ,.;:") + "…"


@dataclass
class BgJob:
    id: int
    task: str
    started: float = field(default_factory=time.time)
    ended: float = 0.0
    state: str = "in corso"          # in corso | finito | errore | fermato
    last_step: str = ""
    result: str = ""
    session_id: str = ""
    runner: asyncio.Task[Any] | None = None

    def line(self) -> str:
        dur = int((self.ended or time.time()) - self.started)
        extra = f" · {self.last_step}" if self.state == "in corso" and self.last_step else ""
        return f"#{self.id} [{self.state}, {dur // 60}m{dur % 60:02d}s] {self.task[:70]}{extra}"


class BgUI(UI):
    """UI del lavoro: niente streaming in chat; conferme girate alla UI principale con il numero del lavoro."""

    def __init__(self, job: BgJob, confirm: Callable[[str, str], Any]) -> None:
        self.job, self._confirm, self.buf = job, confirm, []

    def text(self, delta: str) -> None:
        self.buf.append(delta)

    def reset(self) -> None:
        self.buf.clear()

    rejected = reset   # la risposta bocciata non finisce nel risultato

    def status(self, message: str) -> None:
        self.job.last_step = message[:80]

    def tool_start(self, name: str, args: dict[str, Any]) -> None:
        self.job.last_step = name

    async def confirm(self, title: str, detail: str) -> bool:
        return await self._confirm(f"[lavoro {self.job.id}] {title}", detail)


class BgManager:
    """make_agent(ui, confirm) -> (agent, cleanup async | None). notify(titolo, testo) per l'avviso di fine."""

    def __init__(self, make_agent: Callable[..., Any], confirm: Callable[[str, str], Any],
                 notify: Callable[[str, str], None], redact: Callable[[str], str] = lambda s: s) -> None:
        self.make_agent, self.confirm, self.notify, self.redact = make_agent, confirm, notify, redact
        self.jobs: list[BgJob] = []
        self._next = 1

    def running(self) -> list[BgJob]:
        return [j for j in self.jobs if j.state == "in corso"]

    def get(self, jid: int) -> BgJob | None:
        return next((j for j in self.jobs if j.id == jid), None)

    def start(self, task: str) -> tuple[BgJob | None, str]:
        if len(self.running()) >= MAX_RUNNING:
            return None, f"ci sono già {MAX_RUNNING} lavori in corso: aspetta che uno finisca o fermalo (/bg stop N)"
        job = BgJob(self._next, task.strip())
        self._next += 1
        self.jobs.append(job)
        done = [j for j in self.jobs if j.state != "in corso"]
        for j in done[:max(0, len(done) - KEEP_DONE)]:
            self.jobs.remove(j)
        job.runner = asyncio.get_running_loop().create_task(self._run(job))
        return job, ""

    def stop(self, jid: int) -> bool:
        j = self.get(jid)
        if j is None or j.runner is None or j.runner.done():
            return False
        j.runner.cancel()
        return True

    async def _run(self, job: BgJob) -> None:
        ui = BgUI(job, self.confirm)
        cleanup = None
        try:
            agent, cleanup = self.make_agent(ui, ui.confirm)
            job.session_id = str(getattr(getattr(agent, "session", None), "id", "") or "")
            await agent.run_turn(job.task)
            job.result = (getattr(agent, "last_reply", "") or "".join(ui.buf)).strip() or "(nessun testo)"
            job.state = "finito"
        except asyncio.CancelledError:
            job.state, job.result = "fermato", "fermato dall'utente"
        except Exception as e:  # noqa: BLE001
            job.state, job.result = "errore", self.redact(f"{type(e).__name__}: {e}")[:500]
        finally:
            job.ended = time.time()
            if cleanup is not None:
                try:
                    await cleanup()
                except Exception:  # noqa: BLE001
                    pass
            mark = {"finito": "✓", "errore": "✗", "fermato": "■"}.get(job.state, "•")
            body = self.redact(job.result)
            self.notify(f"{mark} lavoro {job.id} {job.state}: {short(job.task, 60)}", body)

    def lines(self) -> list[str]:
        return [j.line() for j in reversed(self.jobs)] or ["nessun lavoro in background"]
