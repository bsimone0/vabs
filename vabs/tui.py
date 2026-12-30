"""
vabs/tui.py — Interfaccia Textual stile V.A.B.S. Avvio:  ./vabs.sh --tui

Layout: [chat con Markdown renderizzato + streaming live + barra di attività + prompt]  |  [pannello di stato + log eventi]
Tasti:  Invio invia · Esc / Ctrl+C interrompe il turno · F2 mostra/nasconde il pannello · F4 detta con il microfono · Ctrl+L pulisce · Ctrl+D esce
Copia: trascina col mouse sulla chat per selezionare, poi Ctrl+C copia il testo selezionato.
Conferme (y/N) dei comandi pericolosi: finestra modale (y = sì; n / Invio / Esc = no).
Comandi: /help /status /mode plan|strict|normal|auto /ctx /clear /allow-outside /quit
Nuovi:   /history /resume /new /voice /free /providers /tune /maintain /watch /jobs /memory   (vedi vabs/commands.py)
Solo gratuito: se il FreeGuard trova qualcosa che non è gratuito i turni sono bloccati finché non lo sistemi (/free).

Usa la stessa interfaccia `UI` del loop dell'agente: nessuna logica duplicata.
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from rich.segment import Segment
from rich.style import Style as RichStyle
from textual.strip import Strip
from textual.widgets import Button, Footer, Header, Input, ProgressBar, RichLog, SelectionList, Static

from . import aimark, i18n, kinds, safety
from .agent import Agent, UI
from .agentignore import AgentIgnore
from .commands import CORE_ROWS, HELP_ROWS, Commands, suggest
from .core import make as make_core
from .escalate import ClaudeBridge
from .freeguard import FreeGuard, FreeGuardLocked
from .llm_router import AllProvidersFailed, NobodyToAsk
from .sessions import SessionStore
from .tools import ToolBox, ToolResult

try:
    import psutil
except ImportError:  # opzionale
    psutil = None

HELP_HEAD = """Comandi:
  /status              stato degli slot LLM
  /mode plan|strict|normal|auto  plan = solo la scaletta · strict = conferma tutto · auto = niente Sì/No (opzioni solo fuori cartella)
  /ctx                 riassunto della sessione   ·   /clear  azzera la conversazione
  /allow-outside       consenti LETTURE fuori dalla cartella di lavoro
  /quit                esci"""
HELP_KEYS = """Tasti: Esc/Ctrl+C interrompe · F2 pannello · F4 voce · Ctrl+L pulisci chat · Ctrl+D esci
Copiare: trascina col mouse sulla chat, poi Ctrl+C (Ctrl+Maiusc+V per incollare)."""


def help_text() -> str:
    """Aiuto della TUI nella lingua dell'interfaccia (nomi dei comandi inglesi con l'inglese)."""
    rows = "\n".join(f"  {i18n.cmd_label(c):<38} {i18n.tr(d)}" for c, d in HELP_ROWS)
    return "\n".join([i18n.tr(HELP_HEAD), rows, i18n.tr(HELP_KEYS)])


def short_args(name: str, args: dict[str, Any]) -> str:
    if name == "run_bash":
        return "$ " + str(args.get("command", ""))
    if name in ("read_file", "write_file", "edit_file", "list_dir"):
        extra = f" [{args.get('start', '')}-{args.get('end', '')}]" if name == "read_file" and (args.get("start") or args.get("end")) else ""
        return str(args.get("path", ".")) + extra
    if name == "grep":
        return f"/{args.get('pattern', '')}/ in {args.get('path', '.')}"
    if name == "find_files":
        return str(args.get("pattern", ""))
    return str(args)[:100]


def ram_parts() -> tuple[int, int]:
    if not psutil:
        return 0, 0
    return psutil.virtual_memory().available // 2**20, psutil.Process().memory_info().rss // 2**20


def bar(used: int, total: int, width: int = 16) -> str:
    frac = 0.0 if total <= 0 else min(1.0, used / total)
    n = round(width * frac)
    return "█" * n + "░" * (width - n)


TITLE_MAX = 200


TERMINAL_SETUPS = ("plan", "strict", "normal", "auto")   # «personalizzato» si sceglie nell'app


class ConfirmScreen(ModalScreen[bool]):
    """Finestra di conferma y/N: il default è NO."""

    BINDINGS = [Binding("y", "yes", i18n.tr("Sì")), Binding("n", "no", "No"), Binding("escape", "no", "No"), Binding("enter", "no", "No")]

    def __init__(self, title: str, detail: str) -> None:
        super().__init__()
        self._title, self._detail = title, safety.shown(detail, 4000)
        self._diff = detail.startswith(("---", "+", "@@")) or "\n@@" in detail

    def compose(self) -> ComposeResult:
        body: Any = Syntax(self._detail, "diff", theme="ansi_dark", word_wrap=True) if self._diff else Text(self._detail)
        title = self._title
        if len(title) > TITLE_MAX:   # P20: un titolo lungo spingeva i pulsanti Sì/No fuori dallo schermo
            body = Text(f"{title}\n\n") + (body if isinstance(body, Text) else Text(self._detail))
            title = title[:TITLE_MAX].rsplit(" ", 1)[0] + i18n.tr(" … (testo completo qui sotto)")
        with Vertical(id="dialog"):
            yield Static(Text(f"⚠ {i18n.tr(title)}", style="bold yellow"))
            with VerticalScroll(id="detail"):
                yield Static(body)
            yield Static(Text(i18n.tr("Procedere?   y = sì    n / Invio / Esc = no"), style="bold"))
            with Horizontal(id="buttons"):
                yield Button("No (n)", id="no", variant="error")
                yield Button(i18n.tr("Sì (y)"), id="yes", variant="success")

    def on_mount(self) -> None:
        self.query_one("#no", Button).focus()  # Invio = NO, mai per sbaglio "sì"

    def action_yes(self) -> None:
        self.dismiss(True)

    def action_no(self) -> None:
        self.dismiss(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")


class ChooseScreen(ModalScreen["list[str] | None"]):
    """G9b: scelta multipla (spazio = segna/togli, Invio sul pulsante OK). Esc = nessuna risposta (valgono i predefiniti)."""

    BINDINGS = [Binding("escape", "cancel", i18n.tr("Annulla"))]

    def __init__(self, title: str, options: list[tuple[str, str]], pre: list[str]) -> None:
        super().__init__()
        self._title, self._options, self._pre = title, options, pre

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(Text(f"☑ {i18n.tr(self._title)}", style="bold cyan"))
            yield SelectionList[str](*[(lab, i, i in self._pre) for i, lab in self._options], id="choices")
            yield Static(Text(i18n.tr("spazio = segna/togli · Tab → OK · Esc = predefiniti"), style="dim"))
            with Horizontal(id="buttons"):
                yield Button("OK", id="ok", variant="success")

    def on_mount(self) -> None:
        self.query_one("#choices", SelectionList).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(list(self.query_one("#choices", SelectionList).selected))


class SecretScreen(ModalScreen["str | None"]):
    """Richiesta di una chiave API: eco disattivato, il valore va solo a chi l'ha chiesto (mai al modello)."""

    def __init__(self, prompt: str) -> None:
        super().__init__()
        self._prompt = prompt

    def compose(self) -> ComposeResult:
        with Vertical(id="secdlg"):
            yield Static(Text("🔑 " + i18n.tr(self._prompt), style="bold yellow"))
            yield Input(password=True, placeholder=i18n.tr("incolla la chiave e premi Invio · Esc annulla"), id="secret")

    def on_mount(self) -> None:
        self.query_one("#secret", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.dismiss(event.value.strip() or None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class TuiUI(UI):
    """Adattatore: traduce gli eventi dell'agente in aggiornamenti dei widget (stesso event loop, nessun thread)."""

    def __init__(self, app: "VabsApp") -> None:
        self.app = app
        self.buf = ""
        self.last_render = 0.0
        self.last_provider: str | None = None
        self.thinking_shown = False

    def stamp(self, line: str, style: str = "") -> None:
        self.app.w_events.write(Text(f"{time.strftime('%H:%M:%S')} {line}", style=style))

    def commit(self) -> None:
        if self.buf.strip():
            self.app.w_chat.write(i18n.raw(Markdown(self.buf.strip())))   # risposta del modello: mai tradotta
        self.buf = ""
        self.app.w_live.update("")

    def provider(self, name: str, model: str) -> None:
        self.commit()
        key = f"{name}/{model}"
        if key != self.last_provider:
            self.stamp(f"⟡ {key}", "cyan")
            self.last_provider = key
        self.thinking_shown = False
        self.app.update_status()

    def text(self, delta: str) -> None:
        self.buf += delta
        now = time.monotonic()
        if now - self.last_render > 0.06:  # max ~16 aggiornamenti/s: fluido anche con Groq veloce
            self.app.w_live.update(Text(self.buf[-3000:]))
            self.last_render = now

    def thinking(self, delta: str) -> None:
        if not self.thinking_shown and not self.buf:
            self.app.w_live.update(Text(i18n.tr("… ragiona"), style="dim italic"))
            self.thinking_shown = True

    def reset(self) -> None:
        self.buf = ""
        self.app.w_live.update("")
        self.app.w_chat.write(Text("↺ risposta riavviata con un altro provider", style="yellow"))

    def fallback(self, source: str, reason: str) -> None:
        self.app.w_chat.write(Text(f"⚠ {source}: {reason} → provider successivo", style="yellow"))
        self.stamp(f"⚠ {source}: {reason}", "yellow")
        self.last_provider = None

    def status(self, message: str) -> None:
        self.app.w_chat.write(Text(f"⏳ {message}", style="yellow"))
        self.stamp(f"⏳ {message}", "yellow")

    def notice(self, message: str) -> None:
        self.commit()
        self.app.w_chat.write(Text(f"◆ {message}", style="magenta"))
        self.stamp(f"◆ {message}", "magenta")

    def tool_start(self, name: str, args: dict[str, Any]) -> None:
        self.commit()
        self.app.w_chat.write(i18n.raw(Text.assemble(("▸ ", "bold cyan"), (name, "bold cyan"), ("  " + short_args(name, args)[:200], "white"))))
        self.stamp(f"▸ {name}", "cyan")

    def tool_end(self, name: str, result: ToolResult) -> None:
        mark, style = ("✓", "green") if result.ok else (("⊘", "yellow") if result.refused else ("✗", "red"))
        chat = self.app.w_chat
        if result.diff:
            chat.write(Panel(Syntax(result.diff[:3000], "diff", theme="ansi_dark", word_wrap=True), border_style="dim", padding=(0, 1)))
        elif not result.ok or name == "run_bash":
            lines = result.text.strip().splitlines()
            for ln in (lines[-10:] if name == "run_bash" else lines[:6]):
                chat.write(i18n.raw(Text("  │ " + ln[:200], style="dim" if result.ok else "red dim")))
        chat.write(Text(f"  {mark} {result.summary or ('ok' if result.ok else 'errore')}", style=style))
        self.stamp(f"  {mark} {name}: {result.summary}", style)

    def turn_end(self) -> None:
        self.commit()
        a = self.app.agent
        avail, rss = ram_parts()
        prov = (self.last_provider or "-").split("/")[-1]
        self.app.w_chat.write(Text(f"— {prov} · {aimark.LABEL} · ctx ~{a.ctx.total_tokens()} tk · RAM {avail} MB", style="dim"))
        self.app.update_status()

    async def confirm(self, title: str, detail: str) -> bool:
        self.commit()
        fut: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self.app.push_screen(ConfirmScreen(title, detail), lambda r: fut.set_result(bool(r)) if not fut.done() else None)
        self.stamp(f"⚠ attende conferma: {title}", "yellow")
        return await fut

    async def choose(self, title: str, options: list[tuple[str, str]], pre: list[str]) -> list[str] | None:
        self.commit()
        fut: asyncio.Future[list[str] | None] = asyncio.get_running_loop().create_future()
        self.app.push_screen(ChooseScreen(title, options, pre), lambda r: fut.set_result(r) if not fut.done() else None)
        self.stamp(f"☑ attende una scelta: {title}", "cyan")
        return await fut

    async def ask_secret(self, prompt: str) -> str | None:
        self.commit()
        fut: asyncio.Future[str | None] = asyncio.get_running_loop().create_future()
        self.app.push_screen(SecretScreen(prompt), lambda r: fut.set_result(r) if not fut.done() else None)
        self.stamp("🔑 attende la chiave API", "yellow")
        return await fut


TUI_ROWS = CORE_ROWS + HELP_ROWS


class ChatLog(RichLog):
    """RichLog che si RIADATTA alla larghezza: RichLog manda a capo il testo una volta sola, quando lo scrive; qui si
    ricordano gli elementi scritti e, se la larghezza cambia, si riscrivono tutti (gli ultimi KEEP)."""
    KEEP = 2000

    def __init__(self, *a: Any, **k: Any) -> None:
        super().__init__(*a, **k)
        self._items: list[Any] = []
        self._reflowing = False
        self._last_width = 0

    def write(self, content: Any, *a: Any, **k: Any) -> Any:   # type: ignore[override]
        # Prima che la larghezza sia nota RichLog rimanda la scrittura e la rifà (con write) al primo on_resize:
        # si ricorda l'elemento solo allora, altrimenti finiva due volte in _items («V.A.B.S online» doppio).
        content = i18n.tr(content)   # lingua dell'interfaccia (in italiano resta lo stesso oggetto)
        if not self._reflowing and getattr(self, "_size_known", True):
            self._items.append(content)
            if len(self._items) > self.KEEP:
                del self._items[: len(self._items) - self.KEEP]
        return super().write(content, *a, **k)

    def clear(self) -> Any:   # type: ignore[override]
        if not self._reflowing:
            self._items.clear()
        return super().clear()

    # --- selezione col mouse (RichLog non la supporta: come textual.widgets.Log) ---
    def get_selection(self, selection: Any) -> Any:
        text = "\n".join(strip.text.rstrip() for strip in self.lines)
        return selection.extract(text), "\n"

    def selection_updated(self, selection: Any) -> None:
        self._line_cache.clear()
        self.refresh()

    def render_line(self, y: int) -> Any:
        strip = super().render_line(y)
        scroll_x, scroll_y = self.scroll_offset
        ly = scroll_y + y
        sel = self.text_selection
        if sel is not None and ly < len(self.lines):
            span = sel.get_span(ly)
            if span is not None:
                start, end = span
                total = strip.cell_length
                end = total if end == -1 else min(end, total)
                start = max(0, min(start, total))
                if end > start:
                    style = RichStyle(color="white", bgcolor="#1565c0")   # colori espliciti: lo stile di Textual lasciava il testo invisibile
                    parts = strip.divide([start, end, total])
                    mid = Strip(Segment.apply_style(parts[1]._segments, post_style=style), parts[1].cell_length)   # post_style = SOPRA lo stile esistente
                    strip = Strip.join([parts[0], mid, *parts[2:]])
        return strip.apply_offsets(scroll_x, ly)

    def on_resize(self, event: Any) -> None:
        w = self.size.width
        if w == self._last_width or not self._items:
            self._last_width = w
            return
        self._last_width = w
        self.call_after_refresh(self._reflow)

    def _reflow(self) -> None:
        self._reflowing = True
        try:
            super().clear()
            for item in self._items:
                super().write(item, width=self.scrollable_content_region.width or None)
        finally:
            self._reflowing = False
        self.scroll_end(animate=False)


def suggest_text(value: str) -> Text | None:
    rows = suggest(value, TUI_ROWS)
    if not rows:
        return None
    t = Text()
    for i, (c, d) in enumerate(rows):
        t.append(("\n" if i else "") + f"{c:<34}", style="bold cyan" if i == 0 else "cyan")
        t.append(d, style="#90a4ae")
    t.append("\nTab = completa", style="dim")
    return t


PASTE_MAX = 4000   # caratteri: come PASTE_MAX in web_static/index.html


class PromptInput(Input):
    """Campo di input a riga singola che NON perde le righe incollate.
    Textual, di serie, di un incolla su più righe tiene solo la PRIMA: un prompt con un elenco numerato arrivava al modello troncato.
    Qui le righe vengono unite in una sola (separate da spazio), così il modello riceve tutto il testo."""

    BINDINGS = [Binding("tab", "complete", i18n.tr("Completa"), show=False)]

    def action_complete(self) -> None:
        """Tab: completa il primo comando dell'anteprima; senza anteprima, passa al campo successivo come sempre."""
        rows = suggest(self.value, TUI_ROWS)
        if rows:
            self.value = rows[0][0].split()[0] + " "
            self.cursor_position = len(self.value)
        else:
            self.screen.focus_next()

    def _on_paste(self, event: events.Paste) -> None:
        event.prevent_default()   # niente gestore di serie (quello che taglia alla prima riga)
        event.stop()
        raw = event.text or ""
        if len(raw) > PASTE_MAX and not self.value.startswith("/"):   # come nell'app, il testo lungo diventa un allegato
            put = getattr(self.app, "attach_text", None)
            rel = put(raw) if put is not None else ""
            if rel:
                self.insert_text_at_cursor(f"[allegato: {rel}] ")
                return
        text = " ".join(ln.strip() for ln in raw.splitlines() if ln.strip())
        if text:
            self.insert_text_at_cursor(text)


class VabsApp(App[None]):
    def notify(self, message: Any, *a: Any, **k: Any) -> None:   # type: ignore[override]
        super().notify(i18n.tr(message), *a, **k)

    def attach_text(self, text: str) -> str:
        """Salva il testo incollato fra gli allegati della chat e ritorna il percorso ("" = non riuscito: si incolla come prima)."""
        from . import attachments
        sess = getattr(self.agent, "session", None)
        ok, res = attachments.save(Path(self.agent.cwd), i18n.tr("Testo incollato") + ".txt", text.encode("utf-8", "replace"), getattr(sess, "id", "") or "")
        if ok:
            self.notify(i18n.tr("{0} caratteri incollati come allegato: scrivi la domanda e premi Invio").format(len(text)))
        return res if ok else ""

    TITLE = "V.A.B.S."
    CSS = """
    Screen { background: #0b1020; }
    #main { width: 1fr; }
    #side { width: 42; border-left: tall #00bcd4; padding: 0 1; }
    #chat { border: round #00bcd4; height: 1fr; }
    #live { height: auto; max-height: 12; padding: 0 1; color: #cfd8dc; }
    #activity { height: 1; display: none; padding: 0 1; }
    #prompt { border: round #00bcd4; }
    #suggest { height: auto; max-height: 10; display: none; padding: 0 1; background: #121826; }
    #status { height: auto; padding: 0 0 1 0; }
    #events { height: 1fr; border-top: solid #455a64; }
    ConfirmScreen, SecretScreen, ChooseScreen { align: center middle; }
    #choices { height: auto; max-height: 14; }
    #secdlg { width: 80%; max-width: 100; height: auto; border: thick #ffb300; background: #121826; padding: 1 2; }
    #dialog { width: 90%; max-width: 110; height: auto; max-height: 85%; border: thick #ffb300; background: #121826; padding: 1 2; }
    #detail { height: auto; max-height: 14; }
    #buttons { height: 3; align-horizontal: center; }
    #buttons Button { margin: 0 2; }
    """
    BINDINGS = [
        Binding("escape,ctrl+c", "interrupt", i18n.tr("Interrompi"), priority=True),
        Binding("ctrl+a", "select_all_smart", i18n.tr("Seleziona tutto"), priority=True, show=False),
        Binding("f2", "toggle_sidebar", i18n.tr("Pannello")),
        Binding("shift+tab", "next_mode", i18n.tr("Modalità"), priority=True, show=False),
        Binding("f4", "voice", i18n.tr("Voce")),
        Binding("ctrl+l", "clear_log", i18n.tr("Pulisci")),
        Binding("ctrl+d", "quit", i18n.tr("Esci")),
    ]

    def __init__(self, workdir: Path, router: Any, mode: str = "normal", allow_outside: bool = False,
                 pivot_log: str | Path = "logs/agent_pivots.jsonl", free: FreeGuard | None = None,
                 store: SessionStore | None = None, data: str | Path | None = None, resume: str | None = None) -> None:
        super().__init__()
        self.workdir = Path(workdir).resolve()
        self.router = router
        self.free = free or FreeGuard()
        self.store = store
        self.resume = resume
        self.jui = TuiUI(self)
        self.guard = AgentIgnore(self.workdir, allow_outside_read=allow_outside)
        self.toolbox = ToolBox(self.workdir, self.guard, self.jui.confirm, mode=mode, router=router, free=self.free,
                               ask_secret=self.jui.ask_secret, data=data)
        self.toolbox.choose = self.jui.choose
        self.agent = Agent(router, self.toolbox, self.jui, self.workdir, pivot_log=pivot_log, free=self.free, store=store,
                           session=store.new(self.workdir, mode, "smart") if store else None,
                           claude=ClaudeBridge(self.toolbox.data, Path(pivot_log).parent / "claude_escalations.jsonl"),
                           core=make_core(self.workdir, self.toolbox.data))
        self.commands = Commands(self.agent, router, self.toolbox, self.free, store, self.toolbox.data, self.workdir) if store else None
        self.is_busy = False
        self.turn_worker: Any = None
        self.cmd_worker: Any = None

    # ------------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal():
            with Vertical(id="main"):
                yield ChatLog(id="chat", wrap=True, markup=False, highlight=False, auto_scroll=True, min_width=40)
                yield Static("", id="live")
                yield ProgressBar(id="activity", show_eta=False, show_percentage=False)
                yield Static("", id="suggest")
                yield PromptInput(placeholder=i18n.tr("❯ scrivi un compito o /help"), id="prompt")
            with Vertical(id="side"):
                yield Static("", id="status")
                yield RichLog(id="events", wrap=True, markup=False, highlight=False, max_lines=300, min_width=30)
        yield Footer()

    def on_mount(self) -> None:
        self.w_chat = self.query_one("#chat", RichLog)
        self.w_live = self.query_one("#live", Static)
        self.w_activity = self.query_one("#activity", ProgressBar)
        self.w_input = self.query_one("#prompt", Input)
        self.w_status = self.query_one("#status", Static)
        self.w_events = self.query_one("#events", RichLog)
        for w in (self.w_status, self.w_events, self.w_live, self.query_one("#suggest"), self.query_one(Header), self.query_one(Footer)):
            w.ALLOW_SELECT = False   # si seleziona SOLO la chat (pannello slot/eventi, barra e prompt restano fuori)
        self.sub_title = str(self.workdir)
        self.w_chat.write(Text("V.A.B.S online. Scrivi un compito, oppure /help.", style="bold cyan"))
        self.jui.stamp("sistema avviato", "green")
        self.free.refresh()
        if self.free.locked:
            self.show_lock()
        if self.store and self.agent.session:
            if self.resume is not None:
                found = self.store.load(self.resume or "ultima", kinds.CODE)
                if found and kinds.kind_of(found[0]) != kinds.CODE:
                    self.w_chat.write(Text(kinds.NOT_HERE, style="yellow"))
                elif found and not self.store.live_pid(found[0].id):
                    self.agent.restore(*found)
                    self.w_chat.write(Text(f"ripresa «{found[0].title[:60]}» ({found[0].messages} messaggi)", style="green"))
                else:
                    self.w_chat.write(Text("nessuna chat da riprendere (o già attiva altrove): nuova chat", style="yellow"))
            self.store.mark_live(self.agent.session.id)  # type: ignore[union-attr]
        self.update_status()
        self.set_interval(1.0, self.update_status)
        self.w_input.focus()

    def show_lock(self) -> None:
        self.w_chat.write(Panel(self.free.report() + "\n\nFinché non è sistemato V.A.B.S non esegue richieste. Restano attivi: /free, /status, /quit.",
                                title="⛔ SOLO GRATUITO: bloccato", border_style="red"))

    # ------------------------------------------------------------------ pannello di stato
    def update_status(self) -> None:
        a, r = self.agent, self.router
        avail, rss = ram_parts()
        used, budget = a.ctx.total_tokens(), r.context_budget(a.turn_task)
        t = Text()
        t.append("STATO   ", style="dim")
        t.append("● elabora\n" if self.is_busy else "● pronto\n", style="bold yellow" if self.is_busy else "bold green")
        t.append("LLM     ", style="dim")
        t.append(f"{self.jui.last_provider or '-'}\n", style="cyan")
        t.append("MODO    ", style="dim")
        t.append(f"{self.toolbox.setup} · task {a.task_label}\n")
        t.append("CTX     ", style="dim")
        t.append(f"{bar(used, budget)} {used}/{budget}\n", style="yellow" if used > budget * 0.8 else "green")
        t.append("RAM     ", style="dim")
        t.append(f"libera {avail} MB · vabs {rss} MB\n")
        t.append("SPESA   ", style="dim")
        t.append(self.free.headline() + "\n\n", style="bold red" if self.free.locked else "yellow" if self.free.aside else "green")
        t.append("SLOT LLM\n", style="bold cyan")
        for row in r.status()[:14]:
            st = row["state"]
            dot, style = ("●", "green") if st == "pronto" else (("◌", "yellow") if st.startswith("cooldown") else ("✕", "red"))
            t.append(f"{dot} ", style=style)
            t.append(f"{row['slot'][:26]:<26} ", style="white")
            t.append(f"{st[:12]}\n", style=style)
        self.w_status.update(t)

    # ------------------------------------------------------------------ input
    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "prompt":
            return
        box, t = self.query_one("#suggest", Static), suggest_text(event.value)
        box.display = t is not None
        if t is not None:
            box.update(t)

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "prompt":
            return
        text = event.value.strip()
        event.input.value = ""
        if not text:
            return
        if text.startswith("/"):
            self.handle_command(text)
            return
        if self.is_busy:
            self.notify("Turno in corso: attendi o premi Esc per interrompere.")
            return
        self.w_chat.write(i18n.raw(Text(f"❯ {text}", style="bold cyan")))
        self.turn_worker = self.run_worker(self._run_turn(text), exclusive=True, name="turn")

    async def _run_turn(self, text: str) -> None:
        self.is_busy = True
        self.w_activity.display = True
        self.update_status()
        try:
            await self.agent.run_turn(text)
        except asyncio.CancelledError:
            self.jui.commit()
            self.w_chat.write(Text("■ interrotto", style="yellow"))
            raise
        except FreeGuardLocked:
            self.show_lock()
        except AllProvidersFailed as e:
            self.w_chat.write(Panel(self.router.san.redact(str(e)), border_style="red") if isinstance(e, NobodyToAsk) else
                              Panel(self.router.san.redact(str(e)) + "\n\n/status per i cooldown · aggiungi un'altra chiave in .env · riprova tra poco.",
                                    title="Tutti i provider hanno fallito", border_style="red"))
        except Exception as e:  # noqa: BLE001
            self.w_chat.write(Text(f"Errore: {type(e).__name__}: {self.router.san.redact(str(e))}", style="red"))
        finally:
            self.is_busy = False
            self.w_activity.display = False
            self.w_live.update("")
            self.update_status()
            self.w_input.focus()

    def handle_command(self, line: str) -> None:
        line = i18n.norm_command(line)   # /undo → /annulla … (comandi in inglese)
        cmd, _, rest = line.partition(" ")
        rest = rest.strip()
        w = self.w_chat
        if cmd in ("/quit", "/exit", "/q"):
            self.exit()
        elif cmd == "/help":
            w.write(Text(help_text(), style="cyan"))
        elif cmd == "/status":
            w.write(Text("\n".join(self.router.status_text()) or "(nessuno slot)"))
        elif cmd == "/mode" and rest in (*TERMINAL_SETUPS, "piano"):
            self._set_mode("plan" if rest == "piano" else rest)
        elif cmd == "/ctx":
            w.write(Text(self.agent.ctx.summary or "(nessun riassunto: la conversazione sta ancora nel budget)", style="dim"))
        elif cmd in ("/clear", "/new"):   # stesso comando: chat nuova E schermo pulito (la vecchia resta in /history)
            if self.is_busy:
                self.notify("Non durante un turno.")
            else:
                self.agent.clear()
                w.clear()
                w.write(Text("✓ nuova chat (la precedente è in /history)", style="green"))
        elif cmd == "/allow-outside":
            self.guard.allow_outside_read = True
            w.write(Text("letture fuori dalla cartella di lavoro abilitate (le regole .agentignore restano attive)", style="yellow"))
        elif self.commands is None:
            w.write(Text("comando sconosciuto — /help", style="red"))
        elif cmd in ("/resume", "/new") and self.is_busy:
            self.notify("Non durante un turno.")
        else:  # comandi di commands.py: possono durare (voce, controlli): worker, così l'interfaccia resta viva
            self.cmd_worker = self.run_worker(self._run_command(cmd, rest), name="cmd", exclusive=True)
        self.update_status()

    async def _run_command(self, cmd: str, rest: str) -> None:
        w = self.w_chat
        if cmd == "/voice":
            w.write(Text("🎤 parla… (si ferma da solo dopo ~1,4 s di silenzio · Esc annulla)", style="cyan"))
        from . import progress
        _msg = progress.notice(cmd, rest)
        if _msg:   # i comandi lunghi dicono subito che stanno lavorando
            w.write(Text(i18n.tr(_msg), style="yellow"))
        try:
            res = await self.commands.run(cmd, rest, on_level=self._on_level if cmd == "/voice" else None)  # type: ignore[union-attr]
        except asyncio.CancelledError:
            w.write(Text("■ annullato", style="yellow"))
            raise
        finally:
            self.w_live.update("")
        if res is None:
            w.write(Text("comando sconosciuto — /help", style="red"))
        else:
            w.write(Text(res.text, style="red" if res.text.startswith("✗") else ""))
            if res.submit:   # es. /claude RICHIESTA, /ripara: il comando passa un prompt all'agente
                if self.is_busy:
                    self.notify("Turno in corso: riprova quando ha finito.")
                else:
                    w.write(i18n.raw(Text(f"❯ {res.submit[:300]}", style="bold cyan")))
                    self.turn_worker = self.run_worker(self._run_turn(res.submit), exclusive=True, name="turn")
            if res.fill and cmd == "/voice" and not self.is_busy:   # finito di parlare parte da solo, senza Invio
                w.write(i18n.raw(Text(f"❯ {res.fill[:300]}", style="bold cyan")))
                self.turn_worker = self.run_worker(self._run_turn(res.fill), exclusive=True, name="turn")
            elif res.fill:
                self.w_input.value = res.fill
                self.w_input.focus()
                self.notify("Dettato: correggi se serve e premi Invio.")
        if cmd in ("/new", "/resume"):
            self.update_status()

    def _on_level(self, level: float, verdict: str) -> None:
        self.w_live.update(Text("🎤 " + bar(int(min(level, 4000)), 4000, 24) + i18n.tr("  ● registra" if verdict == "speech" else "  in ascolto"), style="cyan"))

    # ------------------------------------------------------------------ azioni (tasti)
    def action_select_all_smart(self) -> None:
        """Ctrl+A: se nel campo c'è già testo (sto scrivendo) seleziona quello, altrimenti tutta la chat."""
        if isinstance(self.screen, (ConfirmScreen, SecretScreen, ChooseScreen)):
            return
        if self.w_input.value:
            self.screen.clear_selection()
            self.w_input.focus()
            self.w_input.select_all()
        else:
            self.w_chat.text_select_all()

    def action_interrupt(self) -> None:
        if not isinstance(self.screen, (ConfirmScreen, SecretScreen, ChooseScreen)) and self.w_input.selected_text:
            self.copy_to_clipboard(self.w_input.selected_text)   # Ctrl+C con testo selezionato nel campo: copia
            self.notify("Testo copiato.")
            return
        sel = self.screen.get_selected_text() if not isinstance(self.screen, (ConfirmScreen, SecretScreen, ChooseScreen)) else None
        if sel:   # testo selezionato col mouse: Ctrl+C lo copia (come nei terminali), non interrompe
            self.copy_to_clipboard(sel)
            self.screen.clear_selection()
            self.notify("Testo copiato.")
        elif isinstance(self.screen, ConfirmScreen):
            self.screen.dismiss(False)
        elif isinstance(self.screen, (SecretScreen, ChooseScreen)):
            self.screen.dismiss(None)
        elif self.cmd_worker is not None and not self.cmd_worker.is_finished:
            self.cmd_worker.cancel()
        elif self.is_busy and self.turn_worker is not None:
            self.turn_worker.cancel()
        else:
            self.notify("Nessun turno in corso (Ctrl+D per uscire).")

    def _set_mode(self, name: str) -> None:
        self.toolbox.setup = name
        self.w_chat.write(Text(f"modalità: {name}", style="green"))

    def action_next_mode(self) -> None:
        """Maiusc+Tab, come nell'app. Non mentre lavora: passerebbe da «auto» con un comando in corso."""
        if isinstance(self.screen, (ConfirmScreen, SecretScreen, ChooseScreen)):
            self.screen.focus_previous()
        elif self.is_busy:
            self.notify("sto già lavorando: aspetta o premi Esc")
        else:
            self._set_mode(TERMINAL_SETUPS[(TERMINAL_SETUPS.index(self.toolbox.setup) + 1) % len(TERMINAL_SETUPS)])

    def action_voice(self) -> None:
        if self.commands is None or self.is_busy:
            self.notify("Voce non disponibile ora.")
        elif self.cmd_worker is None or self.cmd_worker.is_finished:
            self.cmd_worker = self.run_worker(self._run_command("/voice", ""), name="cmd", exclusive=True)

    def action_toggle_sidebar(self) -> None:
        side = self.query_one("#side")
        side.display = not side.display

    def action_clear_log(self) -> None:
        self.w_chat.clear()


async def run_tui(workdir: Path, router: Any, mode: str, allow_outside: bool, pivot_log: str | Path,
                  free: FreeGuard | None = None, store: SessionStore | None = None, data: str | Path | None = None,
                  resume: str | None = None) -> int:
    app = VabsApp(workdir, router, mode=mode, allow_outside=allow_outside, pivot_log=pivot_log, free=free,
                    store=store, data=data, resume=resume)
    try:
        await app.run_async()
    finally:
        if store and app.agent.session:
            store.release(app.agent.session.id)
    return 0
