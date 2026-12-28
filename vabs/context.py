"""
vabs/context.py — Gestione intelligente del contesto per non bruciare i token gratuiti.

  * estimate_tokens(text)            stima prudente (len/3), nessun tokenizer
  * truncate_text(text, max_tokens)  tiene testa+coda, dichiara cosa ha omesso
  * view_file(text, start, end, max_tokens)
                                     file numerato a pagine; se enorme: testa+coda + OUTLINE (def/class/titoli)
                                     e istruzioni per chiedere un intervallo di righe
  * truncate_tool_output(text, n)    output di comandi: coda privilegiata (gli errori stanno in fondo)
  * ContextManager                   cronologia + riassunto automatico quando si supera il budget del provider

ContextManager.fit() applica 4 livelli, dal meno al più invasivo:
  1. riduce i vecchi output dei tool (>400 token) mantenendo testa/coda
  2. riassume i turni più vecchi con un modello veloce e li sposta nel system prompt
  3. (se il riassunto fallisce: REGOLA ANTI-STALLO, non si insiste) scarta i turni più vecchi
  4. riduce l'ultimo output di tool se da solo sfora ancora
Non spezza mai le coppie assistant(tool_calls) ↔ tool: i tagli avvengono solo ai confini dei turni (messaggi 'user').
"""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

from . import esterni
from .lean_tools import SMALL_LIMIT, compact, extra_from

__all__ = ["estimate_tokens", "truncate_text", "view_file", "truncate_tool_output", "ContextManager"]

CHARS_PER_TOKEN = 3


def estimate_tokens(text: str) -> int:
    return len(text) // CHARS_PER_TOKEN + 1


def _msg_tokens(msg: dict[str, Any]) -> int:
    if msg.get("tool_calls"):  # 'extra_content' (thought_signature di Gemini 3) è lunga ma non pesa sul contesto del modello
        msg = {**msg, "tool_calls": [{k: v for k, v in tc.items() if k != "extra_content"} for tc in msg["tool_calls"]]}
    return estimate_tokens(json.dumps(msg, ensure_ascii=False)) + 4


# ---------------------------------------------------------------------- troncamento
def truncate_text(text: str, max_tokens: int, head_ratio: float = 0.6, what: str = "righe") -> str:
    """Tiene l'inizio e la fine (per righe), omette il centro con un marcatore esplicito."""
    if estimate_tokens(text) <= max_tokens:
        return text
    lines = text.splitlines()
    budget = max(max_tokens * CHARS_PER_TOKEN - 120, 200)  # 120 char per il marcatore
    head_budget, tail_budget = int(budget * head_ratio), int(budget * (1 - head_ratio))
    head: list[str] = []
    used = 0
    for ln in lines:
        if used + len(ln) + 1 > head_budget:
            break
        head.append(ln)
        used += len(ln) + 1
    tail: list[str] = []
    used = 0
    for ln in reversed(lines[len(head):]):
        if used + len(ln) + 1 > tail_budget:
            break
        tail.append(ln)
        used += len(ln) + 1
    tail.reverse()
    if not lines or (not head and not tail):  # una sola riga gigantesca (es. JSON minificato)
        h, t = int(budget * head_ratio), int(budget * (1 - head_ratio))
        omitted = len(text) - h - t
        return f"{text[:h]}\n[... {omitted} caratteri omessi ...]\n{text[-t:] if t else ''}"
    omitted = len(lines) - len(head) - len(tail)
    return "\n".join(head + [f"[... {omitted} {what} omesse ...]"] + tail)


def truncate_tool_output(text: str, max_tokens: int = 1500) -> str:
    """Output di comandi/test: la coda conta di più (traceback, riepilogo errori)."""
    return truncate_text(text, max_tokens, head_ratio=0.3)


_OUTLINE_PATTERNS = (
    re.compile(r"^\s*(?:async\s+def|def|class)\s+\w+"),            # Python
    re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface|type|const)\s+\w+"),  # JS/TS
    re.compile(r"^\s*(?:func|fn|pub fn|impl|struct|enum|trait)\s+\w*"),                           # Go/Rust
    re.compile(r"^#{1,4}\s+\S"),                                   # Markdown
    re.compile(r"^\s*(?:public|private|protected)?\s*(?:static\s+)?\w[\w<>\[\]]*\s+\w+\s*\([^;]*\)\s*\{?\s*$"),  # C/Java
)


def _outline(lines: list[str], limit: int = 60) -> list[str]:
    out = []
    for i, ln in enumerate(lines, 1):
        if any(p.match(ln) for p in _OUTLINE_PATTERNS):
            out.append(f"{i:>6}: {ln.strip()[:100]}")
            if len(out) >= limit:
                out.append("        ...")
                break
    return out


def view_file(text: str, start: int | None = None, end: int | None = None, max_tokens: int = 4000) -> str:
    """Vista numerata di un file, pensata per il tool read_file.

    * start/end (1-based, inclusi) chiedono un intervallo; viene comunque rispettato max_tokens.
    * Se il file è troppo grande e non è stato chiesto un intervallo: testa + coda + outline.
    """
    lines = text.splitlines()
    total = len(lines)
    if total == 0:
        return "[file vuoto]"
    width = len(str(total))

    def fmt(a: int, b: int) -> str:
        return "\n".join(f"{n:>{width}}\t{lines[n - 1]}" for n in range(a, b + 1))

    if start is not None or end is not None:
        a = max(1, start or 1)
        b = min(total, end or total)
        if a > total:
            return f"[righe richieste oltre la fine: il file ha {total} righe]"
        body = fmt(a, b)
        if estimate_tokens(body) > max_tokens:
            body = truncate_text(body, max_tokens, head_ratio=0.7)
            body += f"\n[intervallo {a}-{b} ridotto: richiedi un intervallo più piccolo per vedere tutto]"
        return f"[righe {a}-{b} di {total}]\n{body}"

    full = fmt(1, total)
    if estimate_tokens(full) <= max_tokens:
        return full

    # Troppo grande: testa + coda + outline
    per_line = max(1, estimate_tokens(full) // total)
    outline = _outline(lines)
    outline_tokens = estimate_tokens("\n".join(outline)) if outline else 0
    keep_lines = max(10, (max_tokens - outline_tokens - 150) // per_line)
    head_n = int(keep_lines * 0.65)
    tail_n = max(0, keep_lines - head_n)
    parts = [f"[FILE GRANDE: {total} righe, mostrate 1-{head_n} e {total - tail_n + 1}-{total}. "
             f"Usa read_file con start/end per le righe mancanti]", fmt(1, head_n)]
    if outline:
        parts += ["--- struttura del file (numero riga: definizione) ---", *outline]
    parts += [f"[... righe {head_n + 1}-{total - tail_n} omesse ...]"]
    if tail_n:
        parts.append(fmt(total - tail_n + 1, total))
    return "\n".join(parts)


# ---------------------------------------------------------------------- cronologia
class _Router(Protocol):
    def context_budget(self, task: str = "smart") -> int: ...
    async def chat(self, messages: list[dict[str, Any]], tools: Any = None, task: str = "smart", **kw: Any) -> dict[str, Any]: ...


SUMMARY_PROMPT = (
    "Sei un compressore di contesto per un agente di coding. Riassumi in italiano, in modo denso e fattuale "
    "(max 350 parole), la conversazione seguente. Conserva: obiettivo dell'utente, decisioni prese, file creati/modificati "
    "(con percorso), comandi eseguiti e loro esito, errori ancora aperti, prossimi passi. Ometti convenevoli e codice lungo. "
    "I segnaposto tipo [REDACTED_KEY_1] vanno copiati identici."
)


@dataclass
class FitReport:
    tokens_before: int
    tokens_after: int
    shrunk_tool_outputs: int = 0
    summarized_messages: int = 0
    dropped_messages: int = 0


class ContextManager:
    def __init__(self, system_prompt: str, keep_recent: int = 6, reserve_output: int = 500) -> None:
        self.system_prompt = system_prompt
        self.summary = ""
        self.messages: list[dict[str, Any]] = []
        self.keep_recent = keep_recent
        self.reserve_output = reserve_output
        self.last_report: FitReport | None = None

    # ---- accesso
    def add(self, msg: dict[str, Any]) -> None:
        self.messages.append(msg)

    def system_message(self) -> dict[str, Any]:
        content = self.system_prompt
        if self.summary:
            content += "\n\n## Riassunto della sessione finora\n" + self.summary
        return {"role": "system", "content": content}

    def build(self) -> list[dict[str, Any]]:
        return [self.system_message(), *self.messages]

    def total_tokens(self) -> int:
        return _msg_tokens(self.system_message()) + sum(_msg_tokens(m) for m in self.messages)

    def clear(self) -> None:
        self.messages.clear()
        self.summary = ""

    # ---- confini dei turni (indici dei messaggi 'user')
    def _turn_starts(self) -> list[int]:
        return [i for i, m in enumerate(self.messages) if m.get("role") == "user"]

    # ---- livelli di compressione
    def _shrink_old_tool_outputs(self, limit_tokens: int = 400) -> int:
        n = 0
        protected_from = max(0, len(self.messages) - self.keep_recent)
        for i, m in enumerate(self.messages[:protected_from]):
            c = m.get("content")
            if m.get("role") == "tool" and isinstance(c, str) and estimate_tokens(c) > limit_tokens:
                m["content"] = truncate_text(c, limit_tokens, head_ratio=0.4) + "\n[output vecchio ridotto]"
                n += 1
        return n

    @staticmethod
    def _transcript(msgs: list[dict[str, Any]]) -> str:
        out = []
        for m in msgs:
            role, c = m.get("role"), m.get("content") or ""
            if m.get("tool_calls"):
                calls = "; ".join(f"{t['function']['name']}({t['function']['arguments'][:160]})" for t in m["tool_calls"])
                c = (c + " " if c else "") + f"[chiama: {calls}]"
            if role == "tool":
                c = truncate_text(str(c), 150, head_ratio=0.5)
            out.append(f"{role.upper()}: {c[:1200]}".replace("\r", "\n").replace("\n", "\n    "))   # «USER: …» dentro un file non sembra un turno
        return "\n".join(out)

    async def fit(self, router: _Router, task: str = "smart", tools: list[dict[str, Any]] | None = None,
                  preload: tuple[str, ...] = ()) -> FitReport:
        # (collaudo B10/F4): max_input_tokens dei provider è GIÀ solo ingresso (Groq: 5000 + 1000 di uscita = TPM 6000;
        # Ollama: 6000 su 8192). Prima si toglievano altri 4096 → budget 1500, meno del prompt di sistema: OGNI turno
        # riassumeva tutta la chat (e il riassunto della richiesta interrotta finiva nella risposta a «ciao»).
        # Ora: ingresso − schemi degli strumenti inviati (pesano ~2200 token) − un margine.
        room = router.context_budget(task)
        if room < SMALL_LIMIT:   # allo slot piccolo vanno gli strumenti ridotti
            tools = compact(tools, extra_from(self.messages, preload)) or tools
        tools_tok = len(json.dumps(tools, ensure_ascii=False)) // 3 if tools else 0
        budget = max(room - tools_tok - self.reserve_output, 1500)
        report = FitReport(self.total_tokens(), 0)

        if self.total_tokens() > budget:
            report.shrunk_tool_outputs = self._shrink_old_tool_outputs()

        attempts = 0
        while self.total_tokens() > budget and attempts < 3:
            starts = self._turn_starts()
            cut = self._choose_cut(starts)
            if cut is None:
                break
            old = self.messages[:cut]
            attempts += 1
            try:
                res = await router.chat(
                    [{"role": "system", "content": SUMMARY_PROMPT},
                     {"role": "user", "content": (self.summary + "\n\n" if self.summary else "") + self._transcript(old)}],
                    task="fast", max_tokens=700,
                )
                text = res["text"].strip()
                if not text:
                    raise ValueError("riassunto vuoto")
                kept = esterni.KEPT in self.summary or any(k in str(m.get("content") or "") for m in old for k in (esterni.MARK, "[allegato: "))
                self.summary = text.replace(esterni.KEPT, "") + ("\n" + esterni.KEPT if kept else "")
                report.summarized_messages += len(old)
            except Exception:
                report.dropped_messages += len(old)  # PIVOT: il riassunto non funziona -> scarto i turni vecchi
                if self.summary:
                    self.summary += "\n[Turni precedenti scartati per limite di contesto.]"
            del self.messages[:cut]

        if self.total_tokens() > budget and self.messages:  # ultimo livello: riduci i tool output più grandi
            for m in sorted((m for m in self.messages if m.get("role") == "tool"), key=_msg_tokens, reverse=True):
                if self.total_tokens() <= budget:
                    break
                m["content"] = truncate_tool_output(str(m["content"]), max(300, budget // 4)) + "\n[ridotto per limite di contesto]"
                report.shrunk_tool_outputs += 1

        report.tokens_after = self.total_tokens()
        self.last_report = report
        return report

    def _choose_cut(self, starts: list[int]) -> int | None:
        """Indice del primo messaggio da CONSERVARE: un confine di turno che libera ~metà dei token,
        senza toccare gli ultimi turni."""
        if len(starts) < 2:
            return None
        total = sum(_msg_tokens(m) for m in self.messages)
        acc, target = 0, total // 2
        candidates = starts[1:]
        recent_limit = max(0, len(self.messages) - self.keep_recent)
        best = None
        for s in candidates:
            acc = sum(_msg_tokens(m) for m in self.messages[:s])
            if s > recent_limit and best is not None:
                break
            best = s
            if acc >= target:
                break
        return best

    def snapshot(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.messages)
