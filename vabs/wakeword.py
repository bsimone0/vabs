"""
wakeword.py — avvio vocale di V.A.B.S: ascolta in sottofondo UNA frase (default «agente svegliati») e apre V.A.B.S sul desktop.

  ./vabs.sh --wake on | off | status | prova | frase "ehi agente"

Gratuito e offline: Vosk (Apache 2.0) con il modello piccolo della lingua scelta con /lingua (30-50 MB, scaricato una volta con
impronta SHA-256 verificata), nessun servizio esterno. Ogni lingua ha la sua frase (DEFAULT_PHRASES; quelle aggiunte da
V.A.B.S in languages_table.py; senza un modello libero si usa quella inglese); una frase scelta dall'utente resta quella (con il
modello della lingua attiva).
Leggero per costruzione:
- filtro di energia: finché c'è silenzio l'audio NON viene analizzato (solo una media sui campioni);
- il riconoscitore conosce solo le parole della frase (grammatica ristretta), non fa dettatura;
- il servizio systemd ha Nice=15, CPUQuota=15%, MemoryMax=350M: non può rallentare il PC;
- spento di default; con --wake on ascolta da quando accedi al desktop (autostart), --wake off lo toglie del tutto.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import unicodedata
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Iterable

from vabs import oscompat
from vabs.voice import RATE, recorder_cmd, rms

MODELS = {   # lingua -> (nome, SHA-256 dello zip, MB) — impronte registrate da alphacephei.com il 2026-12-13 (it, en) e il 2026-12-28 (le altre)
    "it": ("vosk-model-small-it-0.22", "9ec65e75861d1c6c2e457cccd932705340dcdf233f5b239f00733b4de0bf3267", 48),
    "en": ("vosk-model-small-en-us-0.15", "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498", 40),
    "es": ("vosk-model-small-es-0.42", "09b239888f633ef2f0b4e09736e3d9936acfd810bc65d53fad45261762c6511f", 38),
    "fr": ("vosk-model-small-fr-0.22", "cabf6180e177eb9b3a9a9d43a437bd5e549f3a7d09525e5d69a3fed787be12ad", 40),
    "de": ("vosk-model-small-de-0.15", "b7e53c90b1f0a38456f4cd62b366ecd58803cd97cd42b06438e2c131713d5e43", 44),
    "pt": ("vosk-model-small-pt-0.3", "6e1ce909032e1afa7a88e68a3d628ecafff302bdf195befab308826c395e93b7", 31),
}
MODEL_NAME = MODELS["it"][0]   # compatibilità; il modello vero dipende dalla lingua (model_name)
DEFAULT_PHRASE = "agente svegliati"
DEFAULT_PHRASES = {"it": DEFAULT_PHRASE, "en": "agent wake up", "es": "agente despiértate", "fr": "agent réveille-toi", "de": "agent wach auf",
                   "pt": "assistente acorda"}   # non «agente acorda»: suona identico ad «a gente acorda» (ci svegliamo), che si dice di continuo
# Parole-esca: simili alla frase predefinita. Potendo scegliere anche queste, il riconoscitore non scatta su «die Agentur macht auf».
# Per it ed en nessuna: il primo ascolto, già provato dall'utente, non cambia. es e pt le hanno nel secondo ascolto (sotto).
DECOYS = {"fr": ("les gens", "gens", "argent", "réveillent", "se", "tôt", "les"),
          "de": ("die", "agentur", "macht", "mach", "wacht", "wache")}
# Secondo ascolto, solo quando la frase è scattata: «la gente si sveglia» suona quasi uguale. Con le esche nel primo ascolto si perdevano avvii
# giusti (con l'eco 23 su 30 invece di 29); qui annulla solo una parola estranea, e «gente sveglia» è la frase sentita male. Due voci sintetiche:
# frase giusta 724 volte su 732 (prima 726), scatti sbagliati su frasi simili e parlato da 399 a 33 su 624. Lingua: (parole vicine, esche)
RECHECK = {"it": (("gente", "sveglia", "svegliami", "sveglio"),
                  ("la gente", "gerente", "si", "è", "svegliato", "svegliata", "svegliate", "svegliatevi", "che", "non", "un", "gentilmente", "niente", "già", "mi")),
           # qui le esche nel primo ascolto coprivano la frase giusta in una stanza con l'eco (due voci sintetiche a lingua: es da 26 a 51 su 60, pt da 51 a 55)
           "es": (("gente", "despierta", "despierto"),
                  ("la gente", "gerente", "despide", "temprano", "la", "despertarse", "despertar", "importante", "se", "es")),
           "pt": ((), ("concorda", "gerente", "gente", "acordo", "de acordo", "de", "a", "o", "acordou", "cliente")),
           # due voci sintetiche, frase giusta 220 su 220 (con l'eco 43 su 100), scatti sbagliati da 2 a 0 su 120
           "hi": (("जाग",), ("एजेंसी", "एजेंटों", "जागते", "जागता", "जाओ", "लोग", "को", "गया", "से", "देर", "जागा", "जगाओ"))}
CHUNK = RATE // 4 * 2          # 0,25 s di audio a 16 bit
THRESHOLD = 450.0              # RMS sotto cui è "silenzio" (prova: --wake prova)
HANG = 6                       # blocchi (1,5 s) di ascolto dopo l'ultimo suono
PREROLL = 2                    # blocchi tenuti prima del suono (non perdere l'inizio della parola)
COOLDOWN = 20.0                # secondi minimi tra due avvii
UNIT = "vabs-wake.service"


def conf_path(data: Path) -> Path:
    return data / "wake.json"


def load_conf(data: Path) -> dict[str, Any]:
    try:
        d = json.loads(conf_path(data).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_conf(data: Path, conf: dict[str, Any]) -> None:
    data.mkdir(parents=True, exist_ok=True)
    conf_path(data).write_text(json.dumps(conf, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _letters(text: str, keep: str = "") -> str:
    """Solo lettere (di ogni alfabeto, coi loro segni) e cifre, più i caratteri in `keep`; il resto diventa spazio."""
    return " ".join("".join(c if c in keep or unicodedata.category(c)[0] in "LMN" else " " for c in text).split())


def normalize(text: str) -> str:
    """Per i confronti: minuscole e senza accenti. vale in ogni alfabeto (prima restavano solo a-z e una frase in russo spariva)."""
    return _letters("".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c)))


def spoken(phrase: str) -> str:
    """La frase come sta nel vocabolario di Vosk: minuscole, con gli accenti e gli apostrofi («Réveille-toi!» → «réveille toi»)."""
    return _letters(unicodedata.normalize("NFC", phrase.lower()), keep="'")


def matches(heard: str, phrase: str) -> bool:
    h, p = f" {normalize(heard)} ", f" {normalize(phrase)} "
    return len(p.strip()) > 0 and p in h


def grammar(phrase: str, decoy: Iterable[str] = ()) -> str:
    """Solo le parole della frase, le esche e [unk]: Vosk non può «sentire» altro, quindi pochi falsi avvii e poca CPU."""
    words = spoken(phrase).split()
    return json.dumps([" ".join(words)] + words + list(decoy) + ["[unk]"], ensure_ascii=False)


def _wake(code: str) -> tuple[tuple[str, str, int], str, tuple[str, ...]] | None:
    """(modello, frase predefinita, esche) di una lingua: di serie, o dalla tabella delle lingue aggiunte; None = nessun modello libero."""
    from vabs import languages
    if code in MODELS:
        return MODELS[code], DEFAULT_PHRASES[code], DECOYS.get(code, ())
    return languages.wake(code)


def _lang() -> str:
    """Lingua della frase: quella scelta (sul PC con /lingua, nell'app dal browser) se ha un modello di ascolto, altrimenti inglese."""
    from vabs import i18n
    code = i18n.web_lang()
    return code if _wake(code) else "en"


def _mine() -> tuple[tuple[str, str, int], str, tuple[str, ...]]:
    found = _wake(_lang())
    assert found is not None   # l'inglese c'è sempre
    return found


def model_name() -> str:
    return _mine()[0][0]


def phrase_for(conf: dict[str, Any]) -> str:
    """La frase da ascoltare: quella scelta dall'utente, oppure la predefinita della lingua attiva (anche se nel file è
    rimasta salvata la predefinita di un'altra lingua)."""
    from vabs import languages
    p = (conf.get("phrase") or "").strip()
    return _mine()[1] if not p or p in DEFAULT_PHRASES.values() or p in languages.wake_phrases() else p


def decoys_for(phrase: str) -> tuple[str, ...]:
    """Le esche valgono solo per la frase predefinita: per una scelta dall'utente non si sa che cosa le somiglia."""
    _, mine, decoy = _mine()
    return decoy if phrase == mine else ()


def model_dir(data: Path) -> Path:
    return data / "vosk" / model_name()


def ensure_model(data: Path, out: Callable[[str], None] = print) -> Path:
    import hashlib
    d = model_dir(data)
    if (d / "conf").is_dir() or (d / "am").is_dir() or (d / "final.mdl").is_file():   # portoghese e turco: file sciolti, senza cartelle
        return d
    name, sha, mb = _mine()[0]
    d.parent.mkdir(parents=True, exist_ok=True)
    tmp = d.parent / (name + ".zip.part")
    out(f"scarico il modello vocale gratuito ({name}, ~{mb} MB, una volta sola)…")  # nosec B310 - https, URL fisso
    urllib.request.urlretrieve(f"https://alphacephei.com/vosk/models/{name}.zip", tmp)   # noqa: S310 (https, URL fisso)
    h = hashlib.sha256()
    with open(tmp, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    if h.hexdigest() != sha:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"impronta diversa da quella attesa per {name}: archivio rifiutato")
    with zipfile.ZipFile(tmp) as z:
        root = d.parent.resolve()
        for name in z.namelist():                      # niente percorsi fuori dalla cartella
            if not (root / name).resolve().is_relative_to(root):
                raise ValueError(f"archivio non valido: {name}")
        z.extractall(d.parent)
    tmp.unlink(missing_ok=True)
    return d


NOISE_WINDOW = 40               # blocchi da 0,25 s = 10 s
NOISE_FACTOR = 2.0              # parlato = almeno il doppio del rumore di fondo


def effective_threshold(threshold: float, recent: list[float]) -> float:
    """Soglia che si adatta al microfono: con un microfono rumoroso (es. cuffia USB, fondo ~4000) la soglia
    fissa veniva sempre superata e il «parlato» non finiva mai. Rumore = 20° percentile degli ultimi ~10 s."""
    if len(recent) < 4:
        return float("inf")                          # primo secondo: misura il rumore, niente frasi
    floor = sorted(recent)[len(recent) // 5]
    return max(threshold, floor * NOISE_FACTOR)


def utterances(frames: Iterable[bytes], threshold: float = THRESHOLD) -> Iterable[list[bytes]]:
    """Raggruppa i blocchi audio in «frasi» separate da silenzio. Il silenzio viene scartato senza analisi."""
    pre: list[bytes] = []
    cur: list[bytes] = []
    quiet = 0
    recent: list[float] = []                         # livelli degli ultimi ~10 s (rumore di fondo)
    for f in frames:
        level = rms(f)
        recent = (recent + [level])[-NOISE_WINDOW:]
        loud = level >= effective_threshold(threshold, recent)
        if cur:
            cur.append(f)
            quiet = 0 if loud else quiet + 1
            if quiet >= HANG or len(cur) > 40:         # fine frase (o 10 s: troppo lunga, non è un comando)
                yield cur
                cur, quiet, pre = [], 0, []
        elif loud:
            cur, quiet = pre + [f], 0
        else:
            pre = (pre + [f])[-PREROLL:]
    if cur:
        yield cur


def confirmed(model: Any, phrase: str, chunks: list[bytes]) -> bool:
    """La frase è scattata: era quella? No solo se, potendo scegliere anche le esche di RECHECK, la frase non c'è più e compare una parola estranea."""
    near, decoy = RECHECK.get(_lang(), ((), ())) if normalize(phrase) == normalize(_mine()[1]) else ((), ())
    if not decoy:
        return True
    again = recognize(model, phrase, chunks[:1 - HANG] if len(chunks) > 2 * HANG else chunks, near + decoy)   # senza il silenzio finale: metà del tempo
    return matches(again, phrase) or not set(again.split()) - set(spoken(phrase).split()) - set(near) - {"[unk]"}


def recognize(model: Any, phrase: str, chunks: list[bytes], decoy: tuple[str, ...] | None = None) -> str:
    import vosk
    rec = vosk.KaldiRecognizer(model, RATE, grammar(phrase, decoys_for(phrase) if decoy is None else decoy))
    for c in chunks:
        rec.AcceptWaveform(c)
    return json.loads(rec.FinalResult()).get("text", "")


def mic_frames(cmd: list[str] | None = None) -> Iterable[bytes]:
    proc = subprocess.Popen(cmd or recorder_cmd(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert proc.stdout is not None
    try:
        while True:
            b = proc.stdout.read(CHUNK)
            if not b or len(b) < CHUNK:
                return
            yield b
    finally:
        proc.kill()


def listen(data: Path, launch: Callable[[], None], frames: Iterable[bytes] | None = None,
           model: Any = None, out: Callable[[str], None] = print, verbose: bool = False) -> None:
    conf = load_conf(data)
    phrase = phrase_for(conf)
    thr = float(conf.get("threshold") or THRESHOLD)
    if model is None:
        import vosk
        vosk.SetLogLevel(-1)
        model = vosk.Model(str(ensure_model(data, out)))
    out(f"in ascolto di «{phrase}» (soglia {thr:.0f})")
    last = 0.0
    for utt in utterances(frames if frames is not None else mic_frames(), thr):
        heard = recognize(model, phrase, utt)
        if verbose:
            out(f"  sentito: «{heard or '…'}»")
        if matches(heard, phrase) and time.monotonic() - last > COOLDOWN and confirmed(model, phrase, utt):
            last = time.monotonic()
            out("✓ frase riconosciuta: avvio V.A.B.S")
            launch()


def unit_text(python: str, main_py: str, workdir: Path | str = "") -> str:
    """Niente [Install]: lo avvia il file di autostart del desktop (serve il display per aprire il terminale)."""
    from vabs import i18n
    desc = i18n.tr("V.A.B.S avvio vocale (ascolta una frase, offline)")
    return (f"[Unit]\nDescription={desc}\n\n"
            f"[Service]\nWorkingDirectory={Path(main_py).parent}\n"
            f"ExecStart={python} -m vabs.wakeword run {workdir}\nRestart=on-failure\nRestartSec=10\n"
            "Nice=15\nCPUQuota=15%\nMemoryMax=350M\nEnvironment=PYTHONUNBUFFERED=1\n")


IMPORT_ENV = ["systemctl", "--user", "import-environment", "DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS"]


def autostart_path() -> Path:
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "vabs-wake.desktop"


def autostart_text() -> str:
    cmd = " ".join(IMPORT_ENV) + f"; systemctl --user start {UNIT}"
    from vabs import i18n
    return (f"[Desktop Entry]\nType=Application\nName={i18n.tr('V.A.B.S avvio vocale')}\n"
            f"Comment={i18n.tr('Ascolta la frase per aprire V.A.B.S')}\n"
            f"Exec=sh -c \"{cmd}\"\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


def unit_path() -> Path:
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user" / UNIT


def cli(action: list[str], home: Path, data: Path, workdir: Path, run: Callable[..., Any] = subprocess.run,
        out: Callable[[str], None] = print) -> int:
    from vabs import autostart, osservice
    act = (action[0] if action else "status").lower()
    conf = load_conf(data)
    other = osservice.current() != "linux"   # launchd (Mac) / Esecuzione automatica (Windows)
    if act in ("frase", "phrase"):
        phrase = " ".join(action[1:]).strip()
        if len(normalize(phrase).split()) < 2:
            out("✗ usa almeno due parole (es. «agente svegliati»): una sola parola scatta per sbaglio")
            return 2
        conf["phrase"] = phrase
        save_conf(data, conf)
        if other:
            on = osservice.active("wake", run=run)
            out(f"✓ frase: «{phrase}»" + ("  (vale dal prossimo avvio dell'ascolto: --wake on)" if on else ""))
            return 0
        out(f"✓ frase: «{phrase}»" + ("  (riavvio l'ascolto)" if unit_path().is_file() else ""))
        if unit_path().is_file():
            run(["systemctl", "--user", "restart", UNIT], capture_output=True, text=True)
        return 0
    if act in ("soglia", "threshold") and len(action) > 1:
        conf["threshold"] = float(action[1])
        save_conf(data, conf)
        out(f"✓ soglia: {conf['threshold']:.0f}")
        return 0
    if act in ("on", "attiva"):
        from vabs.voice import unavailable_reason
        reason = unavailable_reason()
        if reason:
            out(f"✗ avvio vocale non disponibile: {reason}")
            return 2
        if not oscompat.module_available("vosk"):
            out(f"✗ manca vosk (gratuito, offline): esegui {home / 'setup_voice.sh'} (versioni con hash verificati)")
            return 2
        ensure_model(data, out)
        conf.setdefault("phrase", _mine()[1])
        conf["workdir"] = str(workdir)   # al riavvio del servizio (cambio lingua/frase) si riusa la STESSA cartella di lavoro
        save_conf(data, conf)
        if other:
            argv = [osservice.python_for(home, windowless=True), "-m", "vabs.wakeword", "run", str(workdir)]
            ok, where = osservice.install("wake", argv, home, data, at_login=True, keep_alive=True, nice=15, run=run)
            if not ok:
                out(f"✗ avvio vocale non attivato: {where[:300]}")
                return 1
            osservice.start_now("wake", argv, home, run=run)
            out(f"✓ avvio vocale acceso: di' «{phrase_for(conf)}» e si apre V.A.B.S (parte da solo a ogni accesso: {where})")
            out("  cambia frase: --wake frase ehi agente · spegni: --wake off")
            return 0
        up = unit_path()
        up.parent.mkdir(parents=True, exist_ok=True)
        py = home / ".venv" / "bin" / "python"
        up.write_text(unit_text(str(py if py.exists() else "python3"), str(home / "main.py"), workdir), encoding="utf-8")
        ap = autostart_path()
        ap.parent.mkdir(parents=True, exist_ok=True)
        ap.write_text(autostart_text(), encoding="utf-8")
        run(["systemctl", "--user", "daemon-reload"], capture_output=True, text=True)
        run(IMPORT_ENV, capture_output=True, text=True)
        r = run(["systemctl", "--user", "restart", UNIT], capture_output=True, text=True)
        if r.returncode != 0:
            out(f"✗ systemctl: {(r.stderr or r.stdout).strip()[:300]}")
            return 1
        out(f"✓ avvio vocale acceso: di' «{phrase_for(conf)}» e si apre V.A.B.S (limiti: CPU 15%, RAM 350 MB)")
        out("  cambia frase: ./vabs.sh --wake frase ehi agente · spegni: ./vabs.sh --wake off")
        return 0
    if act in ("off", "disattiva") and other:
        osservice.remove("wake", run=run)
        try:   # Windows: l'ascolto in corso non è legato a un servizio → si ferma dal pid che ha scritto
            pid = int((data / "wake.pid").read_text().strip())
            from vabs.oscompat import kill_tree
            kill_tree(pid, hard=True)
        except (OSError, ValueError):
            pass
        (data / "wake.pid").unlink(missing_ok=True)
        out("✓ avvio vocale spento (il modello resta in " + str(model_dir(data)) + ")")
        return 0
    if act in ("off", "disattiva"):
        run(["systemctl", "--user", "stop", UNIT], capture_output=True, text=True)
        unit_path().unlink(missing_ok=True)
        autostart_path().unlink(missing_ok=True)
        run(["systemctl", "--user", "daemon-reload"], capture_output=True, text=True)
        out("✓ avvio vocale spento (il modello resta in " + str(model_dir(data)) + ")")
        return 0
    if act == "run":       # usato dal servizio
        if other:
            data.mkdir(parents=True, exist_ok=True)
            (data / "wake.pid").write_text(str(os.getpid()))
        listen(data, lambda: autostart.launch(home, workdir, data))
        return 0
    if act in ("prova", "test"):
        out("prova di 30 s: parla e guarda cosa viene riconosciuto (Ctrl+C per uscire)")
        end = time.monotonic() + 30

        def timed() -> Iterable[bytes]:
            for f in mic_frames():
                if time.monotonic() > end:
                    return
                yield f
        try:
            listen(data, lambda: out("   (qui si aprirebbe V.A.B.S)"), frames=timed(), verbose=True)
        except KeyboardInterrupt:
            pass
        return 0
    if act == "status":
        active = ("active" if osservice.active("wake", run=run) else "") if other else \
            run(["systemctl", "--user", "is-active", UNIT], capture_output=True, text=True).stdout.strip()
        out(f"avvio vocale: {'ACCESO' if active == 'active' else 'spento'} · frase «{phrase_for(conf)}»"
            f" · modello {'presente' if model_dir(data).is_dir() else 'non scaricato'}")
        return 0
    out("uso: ./vabs.sh --wake on | off | status | prova | frase PAROLE… | soglia N")
    return 2


if __name__ == "__main__":   # usato dal servizio: carica SOLO voce + vosk, non tutto V.A.B.S (meno RAM)
    import sys
    from vabs.config import data_dir
    _home = Path(__file__).resolve().parent.parent
    from vabs import i18n, osservice
    osservice.ensure_streams("wake")   # con pythonw.exe (Windows) non c'è stdout: si scrive nel log
    i18n.install_streams()   # anche i messaggi del servizio (registro di systemd) nella lingua dell'interfaccia
    _wd = Path(sys.argv[2]) if len(sys.argv) > 2 else Path.home()
    sys.exit(cli(sys.argv[1:2] or ["status"], _home, data_dir(), _wd))
