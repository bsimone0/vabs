#!/usr/bin/env python3
"""
main.py — V.A.B.S: agente AI per il PC: ingresso e interfaccia classica nel terminale (app in vabs/desktop.py e vabs/webui.py, pannelli in vabs/tui.py).

Uso:
  ./vabs.sh                       sessione interattiva nella cartella corrente
  ./vabs.sh --dir ~/progetto      lavora su un'altra cartella
  ./vabs.sh -p "spiega main.py"   un solo prompt, poi esce
  ./vabs.sh --mode strict         conferma tutto ciò che non è di sola lettura
  ./vabs.sh --tui                 interfaccia Textual a pannelli (Markdown renderizzato, stato, log live)
  ./vabs.sh --resume [ID]         riprende una chat salvata (--history per l'elenco)
  ./vabs.sh --free                stato "solo gratuito" (--free-confirm P.. per confermare un account)
  ./vabs.sh --chatgpt [login|logout|modello NOME]   usa il tuo abbonamento ChatGPT insieme agli altri modelli
  ./vabs.sh --collegamenti [aggiungi|stato]   le chiavi delle altre IA: gratis o a pagamento, accese o spente
  ./vabs.sh --autostart on|off    apre V.A.B.S in un terminale ad ogni accesso al desktop
  ./vabs.sh --vault-create FILE   cifra le chiavi del .env in un vault locale protetto da password
  ./vabs.sh --vault-check FILE    apre il vault (password) e dice quali chiavi contiene, senza stampare valori
  ./vabs.sh --vault-forget-token FILE   elimina dal vault un vecchio token di Claude (le altre chiavi restano)
  ./vabs.sh --web-pubblico [ORE|off|stato]   link dell'app aperto a internet per qualche ora (Funnel)
  ./vabs.sh --dispositivi [AZIONE ID [NOME]]  dispositivi dell'app: elenco, fidati, revoca, nome, principale, togli
  ./vabs.sh --web-cartelle [aggiungi|togli PERCORSO]   cartelle che l'app può usare oltre a ~/progetti
  ./vabs.sh --schermo [on|off]    controllo di schermo, mouse e tastiera (spento di serie; ogni azione chiede Sì/No)
  ./vabs.sh --ollama-permesso     regola polkit: V.A.B.S accende Ollama da solo a ogni avvio (una volta, con sudo)
  ./vabs.sh --admin-password      password ADMIN dell'app web (l'altro ingresso, VOCE con HUD, si accende dall'admin)
  ./vabs.sh --diagnostica [--live] controllo di salute (senza LLM; --live = ping ai provider)
  ./vabs.sh --controlli            controlli d'integrità (codice, sicurezza, config, regole) fatti a ogni avvio
  ./vabs.sh --job-add / --jobs / --job-remove / --run-job     lavori programmati (systemd)
  ./vabs.sh --maintain [--apply] · --tune [--apply] · --watch add|check|... · --history-rows

Comandi: /help /status /mode /ctx /clear /allow-outside /quit    (Ctrl+C interrompe il turno)
Nuovi:   /history /resume /new /voice /free /providers /tune /maintain /watch /jobs /memory
"""
from __future__ import annotations

import argparse
import asyncio
import os
import signal
import sys
from pathlib import Path
from typing import Any

try:
    __import__("readline")   # frecce/cronologia nel prompt
except ImportError:
    pass

from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

if "--web" in sys.argv:
    from vabs import renew  # noqa: E402,F401 — prima di tutto il resto, segna il codice con cui il servizio parte
from vabs.agent import Agent, UI  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs import aimark, i18n, kinds, languages, safety  # noqa: E402
from vabs.cli_admin import run_admin  # noqa: E402
from vabs.commands import HELP_ROWS, Commands  # noqa: E402
from vabs.config import data_dir  # noqa: E402
from vabs.core import make as make_core  # noqa: E402
from vabs.escalate import ClaudeBridge  # noqa: E402
from vabs.freeguard import FreeGuard, FreeGuardLocked  # noqa: E402
from vabs.llm_router import AllProvidersFailed, LLMRouter  # noqa: E402
from vabs.sanitizer import Sanitizer  # noqa: E402
from vabs.sessions import SessionStore  # noqa: E402
from vabs.tools import ToolBox, ToolResult  # noqa: E402

try:
    import psutil
except ImportError:  # opzionale
    psutil = None

console = i18n.console()   # traduce ciò che mostra quando la lingua è l'inglese (vabs/i18n.py)
YES = {"y", "yes", "s", "si", "sì"}

BANNER = r"""
      ██╗ █████╗ ██████╗ ██╗   ██╗██╗███████╗
      ██║██╔══██╗██╔══██╗██║   ██║██║██╔════╝
      ██║███████║██████╔╝██║   ██║██║███████╗
 ██   ██║██╔══██║██╔══██╗╚██╗ ██╔╝██║╚════██║
 ╚█████╔╝██║  ██║██║  ██║ ╚████╔╝ ██║███████║
  ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚═╝╚══════╝"""


def ram_text() -> str:
    if not psutil:
        return "RAM n/d"
    vm = psutil.virtual_memory()
    rss = psutil.Process().memory_info().rss // 2**20
    return f"RAM libera {vm.available // 2**20} MB · vabs {rss} MB"


def ram_short() -> str:
    if not psutil:
        return "RAM n/d"
    return f"RAM {psutil.virtual_memory().available // 2**20} MB"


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


class RichUI(UI):
    def __init__(self) -> None:
        self.open_text = False
        self.thinking_shown = False
        self.last_provider: str | None = None
        self.agent: Agent | None = None
        self.arm_sigint = lambda: None
        self.disarm_sigint = lambda: None

    def close(self) -> None:
        if self.open_text:
            console.print()
            self.open_text = False

    def provider(self, name: str, model: str) -> None:
        key = f"{name}/{model}"
        if key != self.last_provider:
            self.close()
            console.print(Text(f"⟡ {key}", style="dim"))
            self.last_provider = key
        self.thinking_shown = False

    def text(self, delta: str) -> None:
        console.print(i18n.raw(delta), end="", markup=False, highlight=False, soft_wrap=True)   # testo del modello: mai tradotto
        self.open_text = True

    def thinking(self, delta: str) -> None:
        if not self.thinking_shown:
            self.close()
            console.print(Text("… ragiona", style="dim italic"))
            self.thinking_shown = True

    def reset(self) -> None:
        self.close()
        console.print(Text("↺ risposta riavviata con un altro provider", style="yellow"))

    def fallback(self, source: str, reason: str) -> None:
        self.close()
        console.print(Text(f"⚠ {source}: {reason} → provider successivo", style="yellow"))
        self.last_provider = None

    def status(self, message: str) -> None:
        self.close()
        console.print(Text(f"⏳ {message}", style="yellow"))

    def notice(self, message: str) -> None:
        self.close()
        console.print(Text(f"◆ {i18n.tr(message)}", style="magenta"))   # col «◆» davanti restava in italiano

    def tool_start(self, name: str, args: dict[str, Any]) -> None:
        self.close()
        console.print(i18n.raw(Text.assemble(("▸ ", "bold cyan"), (name, "bold cyan"), ("  " + short_args(name, args)[:160], "white"))))

    def tool_end(self, name: str, result: ToolResult) -> None:
        mark, style = ("✓", "green") if result.ok else (("⊘", "yellow") if result.refused else ("✗", "red"))
        if result.diff:
            console.print(Panel(Syntax(result.diff[:3000], "diff", theme="ansi_dark", word_wrap=True), border_style="dim", padding=(0, 1)))
        elif not result.ok or name == "run_bash":
            lines = result.text.strip().splitlines()
            shown = lines[-10:] if name == "run_bash" else lines[:6]
            for ln in shown:
                console.print(i18n.raw(Text("  │ " + ln[:180], style="dim" if result.ok else "red dim")))   # output: com'è
        summary = i18n.tr(result.summary or ('ok' if result.ok else 'errore'))   # «avvisi» col «✓» davanti restava IT
        console.print(Text(f"  {mark} {summary}", style=style))

    def turn_end(self) -> None:
        self.close()
        if self.agent:
            prov = (self.last_provider or "-").split("/")[-1]
            console.print(Text(f"— {prov} · {aimark.LABEL} · ctx ~{self.agent.ctx.total_tokens()} tk · {ram_short()}", style="dim"))

    async def confirm(self, title: str, detail: str) -> bool:
        self.close()
        looks_diff = detail.startswith(("---", "+", "@@")) or "\n@@" in detail
        seen = safety.shown(detail, 3000)
        body: Any = Syntax(seen, "diff", theme="ansi_dark", word_wrap=True) if looks_diff else Text(seen)
        console.print(Panel(i18n.raw(body), title=f"⚠ {title}", border_style="yellow"))   # ciò che si approva resta esatto
        self.disarm_sigint()  # durante il prompt Ctrl+C deve annullare la domanda (= N), non il turno
        try:
            ans = console.input("[bold yellow]Procedere? [y/N] [/]")
        except (KeyboardInterrupt, EOFError):
            ans = ""
            console.print()
        finally:
            self.arm_sigint()
        return ans.strip().lower() in YES


    async def choose(self, title: str, options: list[tuple[str, str]], pre: list[str]) -> list[str] | None:
        """G9b: scelta multipla numerata. Invio = quelli segnati ✓, «0» = nessuno."""
        self.close()
        rows = "\n".join(f"{n}. {'✓' if i in pre else ' '} {lab}" for n, (i, lab) in enumerate(options, 1))
        console.print(Panel(rows + "\n\nnumeri separati da virgola (es. 1,3) · Invio = quelli segnati ✓ · 0 = nessuno",
                            title=f"☑ {title}", border_style="cyan"))
        self.disarm_sigint()
        try:
            ans = console.input("[bold cyan]scelta ❯ [/]").strip()
        except (KeyboardInterrupt, EOFError):
            console.print()
            return None
        finally:
            self.arm_sigint()
        from vabs.devices import parse_choice
        return parse_choice(ans, options, pre)

    async def ask_secret(self, prompt: str) -> str | None:
        """Chiave API: prompt locale con eco disattivato. Non passa dal modello e non finisce nella cronologia."""
        self.close()
        console.print(Panel(prompt, title="🔑 chiave API", border_style="yellow"))
        self.disarm_sigint()
        try:
            return console.input("[bold yellow]chiave (invisibile) ❯ [/]", password=True).strip() or None
        except (KeyboardInterrupt, EOFError):
            console.print()
            return None
        finally:
            self.arm_sigint()


def print_free_lock(free: FreeGuard) -> None:
    console.print(Panel(free.report() + "\n\nFinché non è sistemato V.A.B.S non esegue richieste. Restano attivi: /free, /status, /quit.",
                        title="⛔ SOLO GRATUITO: bloccato", border_style="red"))


def print_help() -> None:
    t = Table(show_header=False, box=None, padding=(0, 2))
    for c, d in [("/status", "provider, cooldown, contesto, RAM"), ("/mode plan|strict|normal|auto", "plan = solo la scaletta · strict = conferma tutto · auto = niente Sì/No, opzioni solo fuori cartella"),
("/ctx", "mostra il riassunto della sessione"),
                 ("/clear", "azzera la conversazione"), ("/allow-outside", "consenti LETTURE fuori dalla cartella di lavoro"),
                 ("/quit", "esci (anche Ctrl+D)"), ("Ctrl+C", "interrompe il turno in corso"), ("riga finita con \\", "continua su più righe"), *HELP_ROWS]:
        t.add_row(Text(i18n.cmd_label(c), style="bold cyan"), d)
    console.print(t)


async def amain(args: argparse.Namespace) -> int:
    workdir = Path(args.dir).expanduser().resolve()
    if not workdir.is_dir():
        console.print(f"[red]Cartella non trovata: {workdir}")
        return 2
    os.chdir(workdir)

    if args.vault:   # vault locale: chiavi cifrate, decifrate solo in RAM PRIMA di sanitizer e router
        from vabs import vault
        names = vault.unlock_interactive(Path(args.vault).expanduser())
        if names is None:
            console.print("[red]Chiavi non sbloccate: esco.[/]")
            return 2
        console.print(f"[dim]chiavi sbloccate: {len(names)} variabili[/]")
    data = data_dir()
    san = Sanitizer(env_files=[HERE / ".env", workdir / ".env"])
    free = FreeGuard(HERE, data)
    router = LLMRouter(sanitizer=san, env_path=HERE / ".env", log_path=HERE / "logs" / "router_events.jsonl", home=HERE, guard=free)

    if args.backup:
        from vabs import backup
        out = backup.make(data)
        print(f"✓ copia dei dati: {out} ({out.stat().st_size // 1024} KB) · ripristino: tar -xzf {out} -C {data} (a V.A.B.S chiuso)")
        return 0
    if args.diagnostica:   # prima del controllo sulle chiavi: deve funzionare anche (soprattutto) quando qualcosa manca
        from vabs import diagnostics
        from vabs import progress
        _run = diagnostics.run_all(router, free, data, live=args.live)
        checks = await (progress.with_status(progress.notice("diagnostica", "live") or "", _run) if args.live else _run)
        print("\n".join(diagnostics.report(checks, args.live)))
        return diagnostics.exit_code(checks)
    if args.desktop or args.wake:   # collegamento sul desktop / avvio vocale (non servono chiavi né LLM)
        from vabs import autostart, wakeword
        wd = workdir if args.dir != "." else Path.home()
        if args.desktop:
            lines = autostart.shortcut(HERE, wd, data)
            print("\n".join(lines))
            if not args.wake:
                return 1 if lines[0].startswith("✗") else 0
        return wakeword.cli(args.wake, HERE, data, wd)
    if args.web_pubblico is not None:   # link dell'app aperto a internet (Tailscale Funnel) per qualche ora
        from vabs import funnel
        return funnel.cli(args.web_pubblico, data, args.web_port)
    if args.web_token_nuovo:   # token nuovo, tutte le sessioni (app e admin, ogni dispositivo) annullate
        from vabs import webui
        webui.rotate_token(data)
        print("✓ token nuovo salvato in", webui.token_path(data), "— tutte le sessioni sono state chiuse.\n"
              "  Telefono: /collega nella chat di V.A.B.S sul PC (link + QR usa-e-getta) o ./vabs.sh --web-setup")
        return 0
    if args.web_setup:   # controllo remoto: token, servizio systemd, tailscale serve
        from vabs import webui
        return webui.setup(HERE, data, workdir if args.dir != "." else webui.default_workdir(), args.web_port)
    if args.controlli:   # controlli d'integrità, resoconto completo
        from vabs import integrity
        checks = await integrity.run(router, free, data, HERE, workdir)
        print("\n".join(integrity.summary(checks)[:1] + [c.line() for c in checks]))
        return 2 if integrity.blocking(checks) else 0
    rc = await run_admin(args, router, free, san, HERE, data)   # --free, --history, --jobs, --run-job, --maintain, ...
    if rc is not None:
        return rc
    # Controlli d'integrità a ogni avvio (TUI, web, terminale, -p): con un errore V.A.B.S NON parte.
    from vabs import integrity
    checks = await integrity.run(router, free, data, HERE, workdir)
    lines = integrity.summary(checks)
    if integrity.blocking(checks):
        console.print(Panel("\n".join(lines), border_style="red"))
        return 2
    import threading
    from vabs import backup
    threading.Thread(target=backup.auto, args=(data,), daemon=True, name="backup").start()   # copia dei dati, 1/giorno
    if len(lines) > 1:
        console.print(Panel("\n".join(lines), border_style="yellow"))
    elif not args.prompt:
        console.print(f"[dim]{lines[0]}[/]")
    if args.autocollaudo is not None:   # V.A.B.S rifà da solo tutte le prove (backup prima, auto, ripristino se peggiora)
        from vabs import autotest, cli_admin
        return await autotest.cli(args.autocollaudo, HERE, data, lambda root: autotest_agent(root, router, free, data),
                                  cli_admin.notify)
    if not router.has_providers and not args.web:   # l'app parte lo stesso, le chiavi si aggiungono da lì (Impostazioni → Collegamenti)
        console.print(Panel("Nessuna API key valida.\nCompila [bold]%s[/] (vedi README.it.md, sezione «Chiavi gratuite») e riprova." % (HERE / ".env"), border_style="red"))
        return 1
    try:
        await asyncio.wait_for(free.verify_live(), 8)   # prezzi OpenRouter (cache 12 h); senza rete = solo un avviso
    except Exception:  # noqa: BLE001
        pass
    store = SessionStore(data)
    if not args.prompt:   # autostart creato da una versione vecchia (senza --tui) → rigenerato in silenzio
        try:
            from vabs import autostart
            if msg := autostart.repair(HERE, data):
                console.print(f"[dim]{msg}[/]")
        except Exception:  # noqa: BLE001
            pass

    if args.web:   # server per telefono/browser (di solito avviato dal servizio vabs-web)
        from vabs import webui
        return await webui.serve(workdir, router, free, store, data, san, mode=args.mode, allow_outside=args.allow_outside,
                                 port=args.web_port, pivot_log=HERE / "logs" / "agent_pivots.jsonl",
                                 claude=ClaudeBridge(data, HERE / "logs" / "claude_escalations.jsonl"), idle_min=args.web_idle)
    if args.tui and not args.prompt:
        try:
            from vabs.tui import run_tui
        except Exception as e:  # noqa: BLE001 — qualunque guasto all'import della TUI deve restare visibile
            console.print(Panel(f"Textual non disponibile ({e}).\nParte l'interfaccia CLASSICA (senza pannelli).\n"
                                f"Rimedio: {HERE}/.venv/bin/pip install -r {HERE}/requirements.txt", border_style="yellow"))
            if os.getenv("VABS_AUTOSTART") and sys.stdin.isatty():
                console.input("[dim]Invio per continuare…[/] ")
        else:
            return await run_tui(workdir, router, args.mode, args.allow_outside, HERE / "logs" / "agent_pivots.jsonl",
                                 free=free, store=store, data=data, resume=args.resume)

    ui = RichUI()
    guard = AgentIgnore(workdir, allow_outside_read=args.allow_outside)
    toolbox = ToolBox(workdir, guard, ui.confirm, mode=args.mode, router=router, free=free, ask_secret=ui.ask_secret, data=data)
    toolbox.choose = ui.choose
    agent = Agent(router, toolbox, ui, workdir, pivot_log=HERE / "logs" / "agent_pivots.jsonl",
                  free=free, store=store, session=store.new(workdir, args.mode, "smart"),
                  claude=ClaudeBridge(data, HERE / "logs" / "claude_escalations.jsonl"), core=make_core(workdir, data))
    ui.agent = agent
    commands = Commands(agent, router, toolbox, free, store, data, workdir)
    if args.resume is not None:
        found = store.load(args.resume or "ultima", kinds.CODE)
        if found is None:
            console.print("[yellow]nessuna chat da riprendere (vedi --history): parto da una nuova[/]")
        elif kinds.kind_of(found[0]) != kinds.CODE:
            console.print(f"[yellow]{kinds.NOT_HERE}[/]")
        elif store.live_pid(found[0].id):
            console.print(f"[yellow]la chat {found[0].id} è attiva in un altro processo: parto da una nuova[/]")
        else:
            agent.restore(*found)
            console.print(f"[green]ripresa «{found[0].title[:60]}» ({found[0].messages} messaggi)[/]")
    store.mark_live(agent.session.id)  # type: ignore[union-attr]

    loop = asyncio.get_running_loop()
    current: dict[str, asyncio.Task[None] | None] = {"task": None}

    def arm() -> None:
        t = current["task"]
        if t is not None:
            try:
                loop.add_signal_handler(signal.SIGINT, t.cancel)
            except (NotImplementedError, RuntimeError):
                pass

    def disarm() -> None:
        try:
            loop.remove_signal_handler(signal.SIGINT)
        except (NotImplementedError, RuntimeError):
            pass

    ui.arm_sigint, ui.disarm_sigint = arm, disarm

    def safe(exc: BaseException) -> str:
        return san.redact(str(exc))

    async def run(text: str) -> None:
        task = asyncio.create_task(agent.run_turn(text))
        current["task"] = task
        arm()
        try:
            await task
        except asyncio.CancelledError:
            ui.close()
            console.print(Text("■ interrotto", style="yellow"))
        except FreeGuardLocked:
            ui.close()
            print_free_lock(free)
        except AllProvidersFailed as e:
            ui.close()
            console.print(Panel(safe(e) + "\n\nSuggerimenti: /status per i cooldown · aggiungi un'altra chiave/provider in .env · riprova tra un minuto.", title="Tutti i provider hanno fallito", border_style="red"))
        except Exception as e:  # noqa: BLE001
            ui.close()
            console.print(Text(f"Errore: {type(e).__name__}: {safe(e)}", style="red"))
        finally:
            disarm()
            current["task"] = None

    if args.prompt:
        await run(" ".join(args.prompt))
        store.release(agent.session.id)  # type: ignore[union-attr]
        return 3 if free.locked else 0

    console.print(Text(BANNER, style="bold cyan"))
    console.print(Panel.fit(
        f"[bold]cartella[/] {workdir}\n[bold]modalità[/] {toolbox.setup}   [bold]task[/] {agent.task_label}   [bold]slot LLM[/] {len(router.slots)}\n"
        f"{ram_text()}\n[dim]/help per i comandi · Ctrl+C interrompe · Ctrl+D esce[/]", border_style="cyan"))
    free.refresh()
    if free.locked:
        print_free_lock(free)
    elif free.warnings:
        console.print(Text("⚠ " + " · ".join(free.warnings), style="yellow"))

    async def do_voice(lang: str) -> str | None:
        """Registra e trascrive: il dettato parte da solo dopo il silenzio."""
        console.print(Text("🎤 parla… (si ferma dopo ~1,4 s di silenzio · Ctrl+C annulla)", style="cyan"))
        task = asyncio.create_task(commands.run("/voice", lang))
        current["task"] = task
        arm()
        try:
            res = await task
        except asyncio.CancelledError:
            console.print(Text("■ annullato", style="yellow"))
            return None
        finally:
            disarm()
            current["task"] = None
        assert res is not None
        console.print(Text(res.text, style="red" if res.fill is None else "bold"))
        return res.fill or None   # il dettato parte da solo dopo il silenzio (prima serviva Invio)

    while True:
        try:
            line = console.input("[bold cyan]❯ [/]")
            while line.endswith("\\"):
                line = line[:-1] + "\n" + console.input("[cyan]… [/]")
        except EOFError:
            console.print()
            break
        except KeyboardInterrupt:
            console.print("\n[dim](usa /quit o Ctrl+D per uscire)[/]")
            continue
        line = i18n.norm_command(line.strip())   # /undo → /annulla … (comandi in inglese)
        if not line:
            continue
        if line.split()[0] == "/voice":
            text = await do_voice(line.partition(" ")[2].strip() or languages.whisper(i18n.web_lang()))
            if not text:
                continue
            line = text
        elif line.startswith("/"):
            cmd, _, rest = line.partition(" ")
            rest = rest.strip()
            if cmd in ("/quit", "/exit", "/q"):
                break
            elif cmd == "/help":
                print_help()
            elif cmd == "/status":
                tb = Table(title="Router LLM", header_style="bold cyan")
                for col in ("slot", "chiave", "stato", "fallimenti"):
                    tb.add_column(col)
                for r in router.status():
                    tb.add_row(r["slot"], r["key"], r["state"], str(r["fails"]))
                console.print(tb)
                console.print(Text(f"contesto ~{agent.ctx.total_tokens()} tk (budget {router.context_budget(agent.turn_task)}) · {ram_text()} · modalità {toolbox.setup} · task {agent.task_label}", style="dim"))
                console.print(Text("spesa: " + free.headline(), style="red" if free.locked else "yellow" if free.aside else "green"))
            elif cmd == "/mode" and rest in ("plan", "piano", "strict", "normal", "auto"):
                toolbox.setup = "plan" if rest == "piano" else rest
                console.print(f"[green]modalità: {rest}")
            elif cmd == "/ctx":
                console.print(agent.ctx.summary or "[dim](nessun riassunto: la conversazione sta ancora nel budget)[/]")
            elif cmd in ("/clear", "/new"):   # stesso comando (chat nuova, la vecchia resta in /history)
                agent.clear()
                console.clear()
                console.print("[green]✓ nuova chat (la precedente è in /history)")
            elif cmd == "/allow-outside":
                guard.allow_outside_read = True
                console.print("[yellow]letture fuori dalla cartella di lavoro abilitate (le regole .agentignore restano attive)")
            else:
                from vabs import progress as _progress
                _msg = _progress.notice(cmd, rest)
                if _msg:
                    console.print(f"[yellow]{_msg}")
                res = await commands.run(cmd, rest)
                if res is None:
                    console.print("[red]comando sconosciuto[/] — /help")
                else:
                    console.print(res.text, markup=False, highlight=False)
                    if res.submit:   # /claude RICHIESTA, /ripara
                        await run(res.submit)
            continue
        await run(line)
    store.release(agent.session.id)  # type: ignore[union-attr]
    return 0


def autotest_agent(root: Path, router: Any, free: Any, data: Path) -> Any:
    """Agente dell'autocollaudo: modalità auto, nessuna domanda (i Sì/No rimasti = No, le scelte = «salta»), Claude acceso."""
    from vabs import automode, core as core_mod
    from vabs.agent import Agent
    from vabs.agentignore import AgentIgnore
    from vabs.cli_admin import _LogUI
    from vabs.sessions import SessionStore
    from vabs.tools import ToolBox
    import time as _t
    ui = _LogUI(root / "logs" / _t.strftime("autocollaudo-%Y%m%d-%H%M.agente.log"))

    async def deny(title: str, detail: str) -> bool:
        ui.notice(f"⊘ senza chiedere: NO a «{title[:160]}»")
        return False

    async def choose(title: str, opts: list, pre: list) -> list:
        ui.notice(f"⊘ senza chiedere: «salta» per «{title[:160]}»")
        return [automode.SKIP]
    tb = ToolBox(root, AgentIgnore(root), deny, mode="auto", router=router, free=free, ask_secret=None, data=data)
    tb.choose, tb.web_ok = choose, True
    store = SessionStore(data)
    meta = store.new(root, "auto", "smart", origin="autocollaudo", title="[autocollaudo]")
    return Agent(router, tb, ui, root, free=free, store=store, session=meta, core=core_mod.make(root, data),
                 pivot_log=root / "logs" / "agent_pivots.jsonl")


def desktop_default(argv: list[str]) -> bool:
    """`vabs` senza argomenti apre l'app desktop se c'è uno schermo e un browser Chromium (VABS_UI=tui/cli per non farlo)."""
    from vabs import desktop
    return desktop.wanted(argv)


def main() -> None:
    from vabs import osservice
    osservice.ensure_streams("background")   # pythonw.exe su Windows (lavori, app web) non ha stdout/stderr
    i18n.install_streams()   # in inglese i print() dei comandi da riga di comando vengono tradotti
    ap = argparse.ArgumentParser(prog="vabs", allow_abbrev=False, description="Agente AI per il tuo PC, su modelli gratuiti o quelli che colleghi")
    ap.add_argument("prompt", nargs="*", help="(opzionale) prompt singolo, equivale a -p")
    ap.add_argument("-p", "--print", dest="oneshot", metavar="TESTO", help="esegue un solo prompt ed esce")
    ap.add_argument("--dir", default=".", help="cartella di lavoro (default: corrente)")
    ap.add_argument("--mode", choices=["plan", "strict", "normal", "auto"], default="normal")
    ap.add_argument("--tui", action="store_true", default=os.getenv("VABS_UI", "") == "tui", help="interfaccia Textual (o VABS_UI=tui)")
    ap.add_argument("--app", "--finestra", action="store_true", help="app desktop (finestra): è l'ingresso predefinito se c'è uno schermo")
    ap.add_argument("--app-cambia", "--app-change", action="store_true", help="app desktop: sul PC con V.A.B.S torna a questo PC; su un altro PC riscegli l'indirizzo")
    ap.add_argument("--app-client", action="store_true", help="app desktop su un ALTRO PC: si collega al V.A.B.S di un PC remoto (indirizzo o link di /collega)")
    ap.add_argument("--client", action="store_true", help="con --app-installa: l'icona apre l'app in modalità client (altro PC)")
    ap.add_argument("--app-installa", "--app-install", action="store_true", help="crea l'icona dell'app (menu Start / Applicazioni)")
    ap.add_argument("--classica", "--classic", action="store_true", help="interfaccia a riga di comando classica (senza app né pannelli)")
    ap.add_argument("--allow-outside", action="store_true", help="consenti letture fuori dalla cartella di lavoro")
    ap.add_argument("--resume", nargs="?", const="", default=None, metavar="ID", help="riprende una chat salvata (senza ID: l'ultima)")
    ap.add_argument("--history", nargs="?", const="", default=None, metavar="STATO", help="elenco chat (attive|chiuse|programmate)")
    ap.add_argument("--free", action="store_true", help="mostra lo stato 'solo gratuito'")
    ap.add_argument("--free-confirm", nargs="+", metavar="PROVIDER", help="confermi che l'account non ha fatturazione (o 'all', o 'stt')")
    ap.add_argument("--autostart", nargs="+", metavar="on|off|status", help="apre V.A.B.S in un terminale ad ogni accesso al desktop (on [CARTELLA] | off | status)")
    ap.add_argument("--autocollaudo", "--selftest", nargs="?", const="completo", default=None, metavar="completo|rapido|parallelo|ripristina",
                    help="V.A.B.S rifà da solo tutte le prove del collaudo (backup prima; in modalità auto si corregge; "
                         "se peggiora torna al backup). rapido = senza controllo teorico e correzioni")
    ap.add_argument("--backup", action="store_true", help="copia di sicurezza dei dati di V.A.B.S adesso (le ultime 7 restano)")
    ap.add_argument("--diagnostica", "--diagnostics", action="store_true", help="controllo di salute senza LLM (0 = tutto OK, 1 = attenzione, 2 = errori)")
    ap.add_argument("--controlli", "--checks", action="store_true", help="controlli d'integrità fatti a ogni avvio (0 = si parte, 2 = bloccato)")
    ap.add_argument("--live", action="store_true", help="con --diagnostica: fa anche un ping reale ai provider")
    ap.add_argument("--web", action="store_true", help="server web per usare V.A.B.S da telefono/browser (via Tailscale)")
    ap.add_argument("--web-idle", type=float, default=0, metavar="MIN", help="con --web: si spegne dopo MIN minuti senza richieste")
    ap.add_argument("--desktop", action="store_true", help="crea il collegamento a V.A.B.S sul desktop")
    ap.add_argument("--wake", nargs="+", metavar="AZIONE", help="avvio vocale: on | off | status | prova | frase PAROLE… | soglia N")
    ap.add_argument("--web-port", type=int, default=8765, metavar="PORTA", help="porta locale del server web (default 8765)")
    ap.add_argument("--web-setup", action="store_true",
                    help="configura il controllo remoto (servizio all'avvio, tailscale serve)")
    ap.add_argument("--web-token-nuovo", "--web-new-token", action="store_true",
                    help="cambia il token dell'app web: ogni sessione aperta (anche copiata) smette di valere")
    ap.add_argument("--web-pubblico", "--web-public", nargs="?", const="", default=None, metavar="ORE|off|stato",
                    help="link dell'app usabile da qualsiasi telefono senza Tailscale (Funnel) per ORE ore (default 3)")
    ap.add_argument("--chatgpt", nargs="*", metavar="ARG", default=None,
                    help="usa il tuo abbonamento ChatGPT insieme agli altri modelli: login, logout, modello NOME o stato")
    ap.add_argument("--collegamenti", "--links", nargs="*", metavar="ARG", default=None,
                    help="le chiavi delle altre IA: stato, aggiungi, togli NOME, gratis NOME, pagamento NOME, accendi NOME, spegni NOME")
    ap.add_argument("--gemini-terms", nargs="?", const="", metavar="revoke", help="mostra le condizioni di Gemini e registra (o revoca) la tua conferma")
    ap.add_argument("--groq-terms", nargs="?", const="", metavar="revoke",
                    help="mostra le condizioni di Groq (non per uso consumer) e registra (o revoca) la conferma")
    ap.add_argument("--nvidia-terms", nargs="?", const="", metavar="revoke",
                    help="mostra le condizioni di prova di NVIDIA e registra (o revoca) la conferma")
    ap.add_argument("--vault-create", metavar="FILE", help="cifra con una password il .env del progetto in FILE (vault locale)")
    ap.add_argument("--dispositivi", "--devices", nargs="*", metavar="ARG", default=None,
                    help="dispositivi dell'app web: elenco, oppure fidati|revoca|nome|principale|togli ID [NOME]")
    ap.add_argument("--web-cartelle", "--web-folders", nargs="*", metavar="ARG", default=None,
                    help="cartelle che l'app può usare oltre a quella del servizio: elenco, oppure aggiungi|togli PERCORSO")
    ap.add_argument("--schermo", "--screen", nargs="?", const="stato", metavar="on|off|stato",
                    help="controllo di schermo, mouse e tastiera: on, off o stato (spento di serie; ogni azione chiede Sì/No)")
    ap.add_argument("--ollama-permesso", "--ollama-permission", action="store_true",
                    help="prepara la regola polkit per accendere Ollama a ogni avvio di V.A.B.S senza password")
    ap.add_argument("--admin-password", action="store_true", help="imposta la password ADMIN dell'app web (l'altro ingresso è solo voce)")
    ap.add_argument("--dpapi", action="store_true",
                    help="con --vault-create su Windows: chiavi protette da DPAPI (il tuo utente Windows), senza password")
    ap.add_argument("--vault-check", metavar="FILE", help="apre il vault e dice quali chiavi contiene (nessun valore stampato)")
    ap.add_argument("--vault-forget-token", metavar="FILE", help="elimina dal vault un vecchio token di Claude (le altre chiavi restano)")
    ap.add_argument("--vault", metavar="FILE", help="sblocca le chiavi da un file cifrato (chiede la password)")
    ap.add_argument("--jobs", action="store_true", help="elenca i lavori programmati")
    ap.add_argument("--job-add", metavar="NOME", help="programma un lavoro (con --schedule e --job-prompt)")
    ap.add_argument("--job-remove", metavar="NOME", help="rimuove un lavoro programmato")
    ap.add_argument("--run-job", metavar="NOME", help="(usato da systemd) esegue un lavoro in modo non presidiato")
    ap.add_argument("--job-prompt", metavar="TESTO", help="con --job-add: cosa deve fare il lavoro (per --action agent)")
    ap.add_argument("--schedule", help='quando: boot · hourly · daily 09:00 · weekly lun 18:00 · every 6h · cal:<OnCalendar>')
    ap.add_argument("--action", choices=["agent", "maintain", "watch"], default="agent", help="cosa esegue il lavoro (default: agent)")
    ap.add_argument("--policy", choices=["readonly", "write"], default="readonly", help="permessi del lavoro non presidiato")
    ap.add_argument("--fresh", action="store_true", help="il lavoro riparte da una chat nuova a ogni esecuzione")
    ap.add_argument("--maintain", action="store_true", help="controlla i modelli configurati e propone sostituti gratuiti")
    ap.add_argument("--tune", action="store_true", help="propone un ordine migliore dei provider dai log")
    ap.add_argument("--apply", action="store_true", help="con --maintain/--tune: applica le modifiche")
    ap.add_argument("--history-rows", action="store_true", help="scrive in logs/ le righe proposte per la tabella strategie del README")
    ap.add_argument("--watch", nargs="+", metavar="AZIONE", help="add|remove|list|check|summary [CARTELLA]")
    ap.add_argument("--notify", action="store_true", help="con --watch check: notifica desktop se c'è qualcosa")
    for a in ap._actions:   # aiuto nella lingua dell'interfaccia
        a.help = i18n.tr(a.help) if isinstance(a.help, str) else a.help
        if i18n.is_en():   # nome inglese per primo nell'aiuto (dest e nome italiano restano validi), segnaposto tradotti
            a.option_strings = sorted(a.option_strings, key=lambda o: o in i18n.IT_OPTIONS)
            if isinstance(a.metavar, str):
                a.metavar = i18n.METAVARS.get(a.metavar, a.metavar)
    ap.description = i18n.tr(ap.description)
    args = ap.parse_args(i18n.argv(sys.argv[1:]))
    from vabs import oscompat
    if not sys.platform.startswith("linux") and (bad := oscompat.linux_only(args)):   #/135/135b: solo Linux
        osname = "Windows" if oscompat.IS_WIN else "macOS"
        print(f"{bad}: non serve su {osname}: {oscompat.NOT_NEEDED[bad]}.", file=sys.stderr)
        sys.exit(0)
    if args.oneshot:
        args.prompt = [args.oneshot]
    if args.groq_terms is not None:
        from vabs import provider_terms
        sys.exit(provider_terms.cli_groq(args.groq_terms))
    if args.nvidia_terms is not None:
        from vabs import provider_terms
        sys.exit(provider_terms.cli_nvidia(args.nvidia_terms))
    if args.chatgpt is not None:
        from vabs import chatgpt
        sys.exit(chatgpt.cli(args.chatgpt))
    if args.collegamenti is not None:
        from dotenv import load_dotenv
        from vabs import collegamenti
        load_dotenv(HERE / ".env", override=False)
        sys.exit(collegamenti.cli(args.collegamenti, HERE / ".env"))
    if args.gemini_terms is not None:
        from vabs import provider_terms
        sys.exit(provider_terms.cli(args.gemini_terms))
    if args.vault_forget_token:
        from vabs import vault
        sys.exit(vault.cli_forget_token(Path(args.vault_forget_token).expanduser()))
    if args.vault_check:
        from vabs import vault
        sys.exit(vault.cli_check(Path(args.vault_check).expanduser()))
    if args.vault_create:
        from vabs import vault
        sys.exit(vault.cli_create(HERE / ".env", Path(args.vault_create).expanduser(), use_dpapi=args.dpapi))
    if args.dispositivi is not None:
        from vabs import devices
        from vabs.config import data_dir
        sys.exit(devices.cli(data_dir(), args.dispositivi))
    if args.web_cartelle is not None:
        from vabs import web_folders
        from vabs.config import data_dir
        sys.exit(web_folders.cli(data_dir(), args.web_cartelle))
    if args.schermo is not None:
        from vabs import screen
        from vabs.config import data_dir
        sys.exit(screen.cli(data_dir(), args.schermo, lambda s: print(i18n.tr(s))))
    if args.ollama_permesso:
        from vabs import local_models
        from vabs.config import data_dir
        sys.exit(local_models.cli_permission(data_dir()))
    if args.admin_password:
        from vabs import roles
        from vabs.config import data_dir
        sys.exit(roles.cli_set(data_dir()))
    if args.autostart:
        from vabs import autostart
        from vabs.config import data_dir
        sys.exit(autostart.cli(args.autostart, HERE, Path(args.dir), data_dir()))
    if args.app_installa:   # icona dell'app (Mac: .app locale, Windows: menu Start, Linux: setup_desktop.sh)
        from vabs import desktop
        from vabs.config import data_dir
        print("\n".join(desktop.install_launcher(HERE, data_dir(), client=args.client)))
        sys.exit(0)
    if args.app or args.app_cambia or args.app_client or (not args.classica and not args.tui and desktop_default(sys.argv[1:])):
        from vabs import desktop, webui
        from vabs.config import data_dir
        sys.exit(desktop.cli(HERE, data_dir(), webui.default_workdir() if args.dir == "." else Path(args.dir).expanduser(),
                             change=args.app_cambia, client=args.app_client))
    try:
        sys.exit(asyncio.run(amain(args)))
    except KeyboardInterrupt:
        console.print()


if __name__ == "__main__":
    main()
