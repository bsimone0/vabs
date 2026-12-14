"""
vabs/local_models.py — Modelli LOCALI gratuiti (Ollama) per la squadra di V.A.B.S, senza saturare il PC (F3).

Regole: il budget si ADATTA al PC su cui gira (RAM totale e libera, GPU NVIDIA se c'è): massimo ~45% della RAM totale
(o ~85% della memoria della GPU) e comunque < 60% della RAM libera; VABS_LOCAL_MAX_GB lo fissa a mano. Avvio solo su richiesta, limiti systemd consigliati, PROVA REALE di velocità e RAM prima
di proporli; Claude cerca e prova, poi PROPONE all'utente e applica SOLO dopo il suo Sì.
Qui: niente download e niente installazioni (lo fa l'utente, o Claude con un comando Bash che chiede Sì/No).
  hardware()            RAM totale/libera, core, carico, GPU (rilevati sul PC attuale, ogni volta)
  runtime()             Ollama installato? server attivo? modelli scaricati (dimensione)
  candidates()          catalogo di modelli piccoli che stanno nel budget di RAM
  benchmark(modello)    prova reale: token/s, tempo di caricamento, RAM occupata (/api/ps), RAM libera dopo
  apply(home, modello)  aggiunge il modello al provider locale «ollama» in providers.json (gratuito per definizione)
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

OLLAMA = os.getenv("VABS_OLLAMA_URL", "http://127.0.0.1:11434")
MAX_GB_ENV = os.getenv("VABS_LOCAL_MAX_GB", "").strip()   # vuoto = automatico in base al PC
MAX_GB_CAP = 24.0       # anche sui PC grandi: oltre, i modelli sono troppo lenti per un aiutante
MIN_TOKS = 3.0          # sotto: troppo lento per essere utile
MIN_FREE_AFTER = 1.0    # GB di RAM che devono restare liberi durante la prova
PROVIDER = "ollama"
PROMPT = "Rispondi in italiano in due frasi: che cos'è il limite di una funzione?"

# Modello locale PREDEFINITO (providers.json, esempi, documentazione): Apache-2.0, ~1,4 GB di RAM, strumenti sì.
# qwen2.5:3b NON è più il predefinito: resta selezionabile, ma con la sua licenza (Qwen Research, sotto).
DEFAULT_MODEL = "qwen2.5:1.5b"
# Modelli del catalogo con licenza NON aperta: Qwen Research License (19/09/2024), solo ricerca o valutazione non commerciale.
# Si possono scaricare e usare, ma l'utente deve saperlo prima (report e pull lo dicono). Dettagli: docs licenze di terze parti.
RESEARCH_ONLY = {"qwen2.5:3b", "qwen2.5-coder:3b"}
LICENSE_NOTE = "licenza Qwen Research: solo ricerca/valutazione non commerciale (vedi licenze di terze parti)"

# (nome Ollama, miliardi di parametri, RAM stimata in GB con quantizzazione Q4 e contesto 4k, nota)
CATALOG: list[tuple[str, float, float, str]] = [
    ("qwen2.5:1.5b", 1.5, 1.4, "leggerissimo, strumenti sì, italiano discreto"),
    ("gemma2:2b", 2.6, 2.0, "buon italiano, niente strumenti"),
    ("llama3.2:3b", 3.2, 2.4, "strumenti sì, generalista"),
    ("qwen2.5:3b", 3.1, 2.4, "strumenti sì, buon rapporto qualità/RAM (non più predefinito)"),
    ("qwen2.5-coder:3b", 3.1, 2.4, "codice"),
    ("phi3.5:3.8b", 3.8, 2.9, "ragionamento, italiano medio"),
    ("qwen3:4b", 4.0, 3.0, "strumenti sì, ragiona (più lento)"),
    ("gemma3:4b", 4.3, 3.4, "buon italiano"),
    ("qwen2.5:7b", 7.6, 5.4, "strumenti sì, ottimo generalista"),
    ("qwen2.5-coder:7b", 7.6, 5.4, "codice, strumenti sì"),
    ("llama3.1:8b", 8.0, 5.8, "strumenti sì, generalista"),
    ("qwen3:8b", 8.2, 6.0, "strumenti sì, ragiona"),
    ("gemma3:12b", 12.0, 9.0, "ottimo italiano, niente strumenti"),
    ("qwen2.5:14b", 14.8, 10.0, "strumenti sì, molto bravo"),
    ("qwen2.5-coder:14b", 14.8, 10.0, "codice, strumenti sì"),
    ("qwen3:14b", 14.8, 10.5, "strumenti sì, ragiona"),
    ("gemma3:27b", 27.0, 18.5, "italiano eccellente, niente strumenti"),
    ("qwen2.5-coder:32b", 32.8, 21.5, "codice di alto livello, strumenti sì"),
]
NO_TOOLS = {"gemma2:2b", "gemma3:4b", "phi3.5:3.8b", "gemma3:12b", "gemma3:27b"}


def _http(method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 10) -> dict[str, Any]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(OLLAMA + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 — solo localhost
        return json.loads(r.read() or b"{}")


def gpu_vram(run: Callable[..., Any] = subprocess.run, which: Callable[[str], Any] = shutil.which) -> float:
    """GB di memoria della GPU NVIDIA più grande (0 se non c'è o nvidia-smi manca)."""
    if not which("nvidia-smi"):
        return 0.0
    try:
        r = run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5)
        return round(max((float(x) / 1024 for x in r.stdout.split() if x.strip()), default=0.0), 1)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def hardware(meminfo: str = "/proc/meminfo", vram_fn: Callable[[], float] = gpu_vram) -> dict[str, float]:
    """Hardware del PC su cui V.A.B.S gira ADESSO (Linux: /proc/meminfo; altrove psutil)."""
    vals: dict[str, float] = {}
    try:
        for ln in Path(meminfo).read_text().splitlines():
            k, _, v = ln.partition(":")
            if k in ("MemTotal", "MemAvailable"):
                vals[k] = int(v.split()[0]) / 1024 / 1024
    except (OSError, ValueError, IndexError):
        pass
    if not vals:
        try:
            import psutil
            vm = psutil.virtual_memory()
            vals = {"MemTotal": vm.total / 2**30, "MemAvailable": vm.available / 2**30}
        except Exception:   # noqa: BLE001 — psutil assente o non supportato: budget 0, nessun modello proposto
            pass
    try:
        load = os.getloadavg()[0]
    except (OSError, AttributeError):
        load = 0.0
    return {"ram_total": round(vals.get("MemTotal", 0), 1), "ram_free": round(vals.get("MemAvailable", 0), 1),
            "cores": float(os.cpu_count() or 1), "load": round(load, 2), "vram": vram_fn()}


def max_gb(hw: dict[str, float]) -> float:
    """Tetto per un modello locale su QUESTO PC: VABS_LOCAL_MAX_GB se impostata, se no ~45% della RAM totale
    (o ~85% della GPU, se più grande), tra 1.5 e MAX_GB_CAP GB."""
    if MAX_GB_ENV:
        try:
            return float(MAX_GB_ENV)
        except ValueError:
            pass
    total = hw.get("ram_total") or hw.get("ram_free", 0)
    auto = max(total * 0.45, hw.get("vram", 0) * 0.85)
    return round(min(MAX_GB_CAP, max(1.5, auto)), 1)


def budget(hw: dict[str, float]) -> float:
    free = hw.get("ram_free", 0) * 0.6
    if hw.get("vram", 0):            # con la GPU il modello sta (quasi) tutto nella sua memoria, non nella RAM
        free = max(free, hw["vram"] * 0.85)
    return round(min(max_gb(hw), free), 1)


def runtime(http: Callable[..., dict[str, Any]] = _http) -> dict[str, Any]:
    info: dict[str, Any] = {"ollama": shutil.which("ollama"), "llama_server": shutil.which("llama-server"), "server": False,
                            "installed": {}}
    try:
        tags = http("GET", "/api/tags", timeout=3)
        info["server"] = True
        info["installed"] = {m["name"]: round(float(m.get("size", 0)) / 2**30, 1) for m in tags.get("models", []) if "name" in m}
    except (OSError, ValueError, KeyError, urllib.error.URLError):
        pass
    return info


def candidates(hw: dict[str, float]) -> list[dict[str, Any]]:
    b = budget(hw)
    return [{"model": n, "params_b": p, "ram_gb": r, "note": note, "fits": r <= b, "tools": n not in NO_TOOLS}
            for n, p, r, note in CATALOG]


async def benchmark(model: str, http: Callable[..., dict[str, Any]] = _http,
                    hw_fn: Callable[[], dict[str, float]] = hardware) -> dict[str, Any]:
    """Prova REALE su un modello già scaricato. Il modello resta in memoria solo 30 s dopo la prova (keep_alive)."""
    before = hw_fn()
    threads = max(1, int(before["cores"]) // 2)   # metà dei core: il PC resta usabile
    t0 = time.monotonic()
    try:
        r = await asyncio.to_thread(http, "POST", "/api/generate",
                                    {"model": model, "prompt": PROMPT, "stream": False, "keep_alive": "30s",
                                     "options": {"num_ctx": 4096, "num_thread": threads, "num_predict": 120}}, 300)
    except (OSError, ValueError, urllib.error.URLError) as e:
        return {"model": model, "ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    wall = time.monotonic() - t0
    ram = 0.0
    try:
        ps = await asyncio.to_thread(http, "GET", "/api/ps", None, 5)
        ram = max((float(m.get("size", 0)) / 2**30 for m in ps.get("models", []) if m.get("name", "").startswith(model)), default=0.0)
    except (OSError, ValueError, urllib.error.URLError):
        pass
    after = hw_fn()
    ev_n, ev_d = float(r.get("eval_count") or 0), float(r.get("eval_duration") or 0) / 1e9
    toks = ev_n / ev_d if ev_d > 0 else 0.0
    res = {"model": model, "ok": True, "tok_s": round(toks, 1), "load_s": round(float(r.get("load_duration") or 0) / 1e9, 1),
           "wall_s": round(wall, 1), "ram_gb": round(ram, 1), "ram_free_after": after["ram_free"], "threads": threads,
           "sample": str(r.get("response") or "")[:200]}
    why = []
    if ram and ram > budget(before):
        why.append(f"occupa {ram:.1f} GB (budget {budget(before)} GB)")
    if toks < MIN_TOKS:
        why.append(f"lento: {toks:.1f} token/s (minimo {MIN_TOKS})")
    if after["ram_free"] < MIN_FREE_AFTER:
        why.append(f"durante la prova restavano solo {after['ram_free']} GB liberi")
    res["verdict"] = "ok" if not why else "; ".join(why)
    return res


RULE_NAME = "49-vabs-ollama.rules"
PERM_HINT = "manca il permesso di avviarlo: esegui una volta  ./vabs.sh --ollama-permesso"


def polkit_rule(user: str) -> str:
    """Regola polkit: QUESTO utente può avviare/fermare/riavviare SOLO ollama.service, senza password."""
    return ("// V.A.B.S: avvio di Ollama all'apertura di V.A.B.S senza password (solo ollama.service, solo questo utente)\n"
            "polkit.addRule(function(action, subject) {\n"
            "    if (action.id == \"org.freedesktop.systemd1.manage-units\" &&\n"
            "        action.lookup(\"unit\") == \"ollama.service\" &&\n"
            "        [\"start\", \"stop\", \"restart\"].indexOf(action.lookup(\"verb\")) >= 0 &&\n"
            f"        subject.user == {json.dumps(user)}) {{\n"
            "        return polkit.Result.YES;\n"
            "    }\n"
            "});\n")


def start_service(run: Callable[..., Any] = subprocess.run, which: Callable[[str], Any] = shutil.which) -> str:
    """Avvia ollama.service (servizio di sistema) senza chiedere password. '' = avviato, altrimenti il motivo."""
    if os.getenv("VABS_OLLAMA_AUTOSTART", "").lower() in ("off", "0", "no"):
        return "avvio automatico spento (VABS_OLLAMA_AUTOSTART=off)"
    if not which("ollama") or not which("systemctl"):
        return "Ollama non installato"
    try:
        r = run(["systemctl", "--no-ask-password", "start", "ollama.service"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as e:
        return f"avvio non riuscito ({type(e).__name__})"
    if r.returncode == 0:
        return ""
    err = (r.stderr or "").strip()
    if any(k in err.lower() for k in ("authentication", "access denied", "interactive", "not authorized")):
        return PERM_HINT
    return "avvio non riuscito: " + (err.splitlines()[-1][:160] if err else f"codice {r.returncode}")


# --- Server Ollama DELL'UTENTE -------------------------------------------------------------------------
# Il servizio di sistema (utente «ollama», archivio /usr/share/ollama) non vede i modelli scaricati dall'utente in
# ~/.ollama/models. Se l'archivio dell'utente contiene modelli, V.A.B.S avvia un `ollama serve` suo, come l'utente,
# con OLLAMA_MODELS = quell'archivio e OLLAMA_HOST = l'indirizzo del provider; lo ferma quando V.A.B.S si chiude
# (atexit + PR_SET_PDEATHSIG se V.A.B.S muore). Non tocca mai il servizio di sistema né processi non suoi.
USER_PID = "ollama-utente.pid"
USER_LOG = "ollama-utente.log"
USER_LOCK = "ollama-utente.lock"
_STARTED: dict[str, Any] = {}     # processo avviato da QUESTO V.A.B.S: {"proc": Popen, "pid_file": Path}


def user_models_dir() -> Path:
    """Archivio dei modelli dell'utente: OLLAMA_MODELS se impostata, altrimenti ~/.ollama/models."""
    env = os.getenv("OLLAMA_MODELS", "").strip()   # percorso (Ollama); un elenco di modelli (override del router) no
    is_path = "/" in env or "\\" in env or env.startswith("~")   # anche D:\modelli su Windows
    return Path(env).expanduser() if env and is_path else Path.home() / ".ollama" / "models"


def has_model(store: Path, model: str) -> bool:
    """Il modello (es. qwen2.5:1.5b) è nell'archivio? Cerca il manifest di Ollama (nessuna rete, nessun server)."""
    name, _, tag = model.partition(":")
    tag = tag or "latest"
    parts = name.split("/")
    if len(parts) == 1:
        parts = ["registry.ollama.ai", "library"] + parts
    elif len(parts) == 2:
        parts = ["registry.ollama.ai"] + parts
    return (store / "manifests" / Path(*parts) / tag).is_file()


def store_models(store: Path) -> list[str]:
    """Modelli presenti nell'archivio (nome:tag; libreria ufficiale senza prefisso)."""
    root = store / "manifests"
    out = []
    if root.is_dir():
        for f in root.rglob("*"):
            if f.is_file():
                rel = f.relative_to(root).parts
                name = "/".join(rel[2:-1]) if rel[:2] == ("registry.ollama.ai", "library") else "/".join(rel[:-1])
                out.append(f"{name}:{rel[-1]}")
    return sorted(out)


def _host_port(base: str) -> tuple[str, int]:
    from urllib.parse import urlsplit
    u = urlsplit(base if "//" in base else "http://" + base)
    return (u.hostname or "127.0.0.1"), (u.port or 11434)


def port_busy(host: str, port: int) -> bool:
    import socket
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _is_ollama_pid(pid: int) -> bool:
    """Il processo pid è un `ollama serve`? (legge /proc: mai segnali a processi che non lo sono)."""
    try:
        argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    return bool(argv) and Path(argv[0].decode(errors="replace")).name == "ollama" and b"serve" in argv[1:]


def _pdeathsig() -> None:
    """Nel figlio (Linux): se V.A.B.S muore anche di SIGKILL, il server riceve SIGTERM. Niente processi orfani."""
    try:
        import ctypes
        import signal
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)   # 1 = PR_SET_PDEATHSIG
    except Exception:  # noqa: BLE001 — non Linux/glibc: resta atexit
        pass


def start_user_server(base: str = OLLAMA, data: Path | None = None, *, popen: Callable[..., Any] = subprocess.Popen,
                      which: Callable[[str], Any] = shutil.which, busy: Callable[[str, int], bool] = port_busy,
                      store: Path | None = None) -> str:
    """Avvia `ollama serve` come l'utente sull'indirizzo del provider. '' = avviato (o già avviato da V.A.B.S)."""
    import atexit

    from . import oscompat
    exe = which("ollama")
    if not exe:
        return "Ollama non installato (https://ollama.com/download)"
    store = store or user_models_dir()
    host, port = _host_port(base)
    if host not in ("127.0.0.1", "localhost", "::1"):
        return f"{host} non è un indirizzo locale: V.A.B.S avvia Ollama solo su questo PC"
    if data is None:
        from .config import data_dir
        data = data_dir()
    pid_file = data / USER_PID
    with open(data / USER_LOCK, "a+") as lock:       # due V.A.B.S che partono insieme: uno solo avvia il server
        oscompat.lock_file(lock)
        try:
            old = int(pid_file.read_text().strip() or 0) if pid_file.exists() else 0
        except (OSError, ValueError):
            old = 0
        if old and _is_ollama_pid(old):
            return ""                                 # avviato da un altro V.A.B.S ancora aperto: si riusa, niente doppioni
        pid_file.unlink(missing_ok=True)
        if busy(host, port):
            return (f"la porta {port} è occupata da un altro programma che non risponde come Ollama: "
                    f"V.A.B.S non avvia un secondo server (controlla con: ss -ltnp | grep {port})")
        env = dict(os.environ, OLLAMA_HOST=f"{host}:{port}", OLLAMA_MODELS=str(store))
        env.setdefault("OLLAMA_KEEP_ALIVE", "2m")
        try:
            log = open(data / USER_LOG, "ab")
            proc = popen([exe, "serve"], env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         close_fds=True, **oscompat.session_kwargs(), **oscompat.child_limits(_pdeathsig))
            log.close()
        except OSError as e:
            return f"avvio di `ollama serve` non riuscito ({type(e).__name__}: {e})"[:200]
        pid_file.write_text(str(proc.pid))
        _STARTED.update(proc=proc, pid_file=pid_file)
        atexit.register(stop_user_server)
    return ""


def user_server_exited() -> str:
    """Il server avviato da V.A.B.S è già terminato? Motivo (ultime righe del log) o ''."""
    proc = _STARTED.get("proc")
    if proc is None or proc.poll() is None:
        return ""
    tail = ""
    try:
        lines = (Path(_STARTED["pid_file"]).parent / USER_LOG).read_text(errors="replace").strip().splitlines()
        tail = lines[-1][:160] if lines else ""
    except OSError:
        pass
    return f"`ollama serve` si è chiuso subito (codice {proc.returncode})" + (f": {tail}" if tail else "")


def stop_user_server(timeout: float = 5.0) -> bool:
    """Ferma SOLO il server avviato da questo V.A.B.S (pid controllato). True se c'era qualcosa da fermare."""
    proc, pid_file = _STARTED.pop("proc", None), _STARTED.pop("pid_file", None)
    if proc is None:
        return False
    try:
        if proc.poll() is None and _is_ollama_pid(proc.pid):
            proc.terminate()
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=timeout)
    finally:
        try:
            if pid_file and pid_file.read_text().strip() == str(proc.pid):
                pid_file.unlink()
        except OSError:
            pass
    return True


def start_local(base: str = OLLAMA, models: tuple[str, ...] | list[str] = (), data: Path | None = None) -> str:
    """Ollama spento all'avvio di V.A.B.S: server dell'utente se il suo archivio ha i modelli, altrimenti il servizio
    di sistema (comportamento di prima). '' = avviato, altrimenti il motivo."""
    if os.getenv("VABS_OLLAMA_AUTOSTART", "").lower() in ("off", "0", "no"):
        return "avvio automatico spento (VABS_OLLAMA_AUTOSTART=off)"
    mode = os.getenv("VABS_OLLAMA_AVVIO", "auto").strip().lower()   # auto | utente | sistema
    store = user_models_dir()
    if mode == "utente" or (mode != "sistema" and (any(has_model(store, m) for m in models) or store_models(store)
                                                   or not shutil.which("systemctl"))):
        return start_user_server(base, data, store=store)
    return start_service()


def missing_models(base: str, models: tuple[str, ...] | list[str], timeout: float = 2.0) -> list[str]:
    """Modelli del provider che il server Ollama attivo NON ha (via /api/tags). [] se tutti presenti o non verificabile."""
    try:
        with urllib.request.urlopen(base.rstrip("/").removesuffix("/v1") + "/api/tags", timeout=timeout) as r:
            have = {m.get("name", "") for m in json.loads(r.read().decode() or "{}").get("models", [])}
    except Exception:  # noqa: BLE001
        return []
    have |= {h.removesuffix(":latest") for h in have}
    return [m for m in models if m not in have and m.removesuffix(":latest") not in have]


def missing_hint(model: str, store: Path | None = None) -> str:
    """Cosa fare se il server attivo non ha il modello."""
    store = store or user_models_dir()
    if has_model(store, model):
        return (f"{model} è nell'archivio dell'utente ({store}), ma il server Ollama attivo non lo vede (di solito è il "
                "servizio di sistema, che usa /usr/share/ollama): fermalo (sudo systemctl stop ollama) e riapri V.A.B.S, "
                "che avvierà il server dell'utente")
    return f"scaricalo una volta con: ollama pull {model}"


def cli_permission(data: Path, out: Callable[[str], Any] = print, user: str | None = None) -> int:
    """./vabs.sh --ollama-permesso: scrive la regola e dice l'unico comando con sudo da lanciare (una volta)."""
    import getpass
    user = user or getpass.getuser()
    data.mkdir(parents=True, exist_ok=True)
    f = data / RULE_NAME
    f.write_text(polkit_rule(user), encoding="utf-8")
    out(f"Regola pronta in {f} (permette a «{user}» di avviare solo ollama.service senza password).")
    out("Installala una volta con:")
    out(f"  sudo install -m 0644 {f} /etc/polkit-1/rules.d/{RULE_NAME}")
    out("Da lì V.A.B.S accende Ollama da solo a ogni avvio (si riprova con: ./vabs.sh --controlli).")
    return 0


def systemd_limits(hw: dict[str, float]) -> str:
    cpu = int(max(1, hw.get("cores", 2) // 2) * 100)
    mem = max(2, int(max_gb(hw) + 1.5))
    return (f"sudo systemctl edit ollama → [Service] MemoryMax={mem}G · CPUQuota=%d%% · Environment=OLLAMA_KEEP_ALIVE=2m "
            "OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=8192 — modello in systemd/ollama-vabs.conf "
            "(sudo install -D -m 644 systemd/ollama-vabs.conf /etc/systemd/system/ollama.service.d/vabs.conf)   "
            "(avvio solo su richiesta: sudo systemctl disable --now ollama, poi `sudo systemctl start ollama` quando serve)") % cpu


def report(http: Callable[..., dict[str, Any]] = _http, hw_fn: Callable[[], dict[str, float]] = hardware) -> list[str]:
    hw, rt = hw_fn(), runtime(http)
    out = [f"PC: RAM {hw['ram_total']} GB (libera {hw['ram_free']} GB), {int(hw['cores'])} core, carico {hw['load']}"
           + (f", GPU NVIDIA {hw['vram']} GB" if hw.get("vram") else ", nessuna GPU NVIDIA")
           + f" → budget per un modello locale: {budget(hw)} GB"]
    if not rt["ollama"]:
        out.append("Ollama NON installato (https://ollama.com/download/linux; installazione con sudo: decide l'utente)")
    elif not rt["server"]:
        out.append("Ollama installato ma spento: `ollama serve` (o systemctl start ollama) prima di provare un modello")
    if rt["installed"]:
        out.append("Modelli già scaricati: " + ", ".join(f"{k} ({v} GB)" for k, v in rt["installed"].items()))
    out.append("Candidati (RAM stimata Q4):")
    for c in candidates(hw):
        out.append(f"  {'✓' if c['fits'] else '✗'} {c['model']:<18} ~{c['ram_gb']} GB · {c['note']}"
                   + ("" if c["fits"] else " (oltre il budget)") + (" · scaricato" if c["model"] in rt["installed"] else "")
                   + (" · predefinito" if c["model"] == DEFAULT_MODEL else "")
                   + (f" · {LICENSE_NOTE}" if c["model"] in RESEARCH_ONLY else ""))
    out.append("Procedura: scarica_modello_locale (chiede Sì/No) → prova_modello_locale → proposta all'utente → "
               "aggiungi_modello_locale (chiede Sì/No). Limiti consigliati: " + systemd_limits(hw))
    return out


def pull(model: str, http: Callable[..., dict[str, Any]] = _http, hw_fn: Callable[[], dict[str, float]] = hardware) -> str:
    """Scarica un modello con l'API di Ollama (niente Bash né sudo). Rifiuta i modelli del catalogo oltre il budget di RAM."""
    model = (model or "").strip()
    if not model or any(ch in model for ch in " /\\;&|`$"):
        return f"ERRORE: nome di modello non valido: {model!r}"
    rt = runtime(http)
    if not rt["server"]:
        return "ERRORE: Ollama non attivo o non installato. " + ("Va avviato (`systemctl start ollama`, lo fa l'utente)."
                                                              if rt["ollama"] else "Va installato dall'utente (https://ollama.com/download/linux).")
    if model in rt["installed"] or f"{model}:latest" in rt["installed"]:
        return f"{model} è già scaricato: provalo con prova_modello_locale."
    hw = hw_fn()
    est = next((c[2] for c in CATALOG if c[0] == model), None)
    if est is not None and est > budget(hw):
        return f"ERRORE: {model} usa ~{est} GB di RAM, oltre il budget di {budget(hw)} GB di questo PC: scegline uno più piccolo."
    try:
        r = http("POST", "/api/pull", {"model": model, "stream": False}, timeout=1800)
    except (OSError, ValueError, urllib.error.URLError) as e:
        return f"ERRORE: download di {model} non riuscito: {e}"
    if r.get("error"):
        return f"ERRORE: Ollama: {r['error']}"
    size = runtime(http)["installed"].get(model) or runtime(http)["installed"].get(f"{model}:latest")
    return f"✓ {model} scaricato" + (f" ({size} GB su disco)" if size else "") + ": ora provalo con prova_modello_locale." + (
        "" if est is not None else " (non è nel catalogo: RAM non stimata, controlla la prova)") + (
        f" ATTENZIONE: {LICENSE_NOTE}." if model in RESEARCH_ONLY else "")


def apply(home: str | Path, model: str) -> str:
    """Aggiunge il modello al provider locale (in coda all'ordine: usato come ripiego, non al posto dei modelli cloud)."""
    from .providers import load_config, save_config, validate_new_provider
    cfg = load_config(home)
    provs = cfg.setdefault("providers", [])
    cur = next((p for p in provs if p.get("name") == PROVIDER), None)
    if cur is None:
        cur = {"name": PROVIDER, "base_url": OLLAMA + "/v1", "key_env": "OLLAMA_API_KEY", "models": [model],
               "max_input_tokens": 6000, "supports_tools": model not in NO_TOOLS}
        validate_new_provider(cur)
        provs.append(cur)
    elif model in cur.get("models", []):
        return f"{model} è già nel provider locale"
    else:
        cur["models"] = [*cur.get("models", []), model]
        validate_new_provider(cur)
    save_config(home, cfg)
    return f"✓ {model} aggiunto al provider locale «{PROVIDER}» (providers.json): usato quando i modelli cloud gratuiti non bastano"
