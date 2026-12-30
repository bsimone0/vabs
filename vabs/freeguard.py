"""
vabs/freeguard.py — GUARDIA DELLA SPESA: niente costa denaro senza che l'utente l'abbia deciso (prima «solo gratuito»).

Viene rieseguita all'avvio, a ogni turno, dopo ogni modifica (write/edit, pip/apt, .env, providers.json), prima di ogni lavoro
programmato e prima di usare il microfono. Due esiti diversi:
  * un collegamento che non risulta gratuito, e di cui l'utente non ha permesso la spesa, viene MESSO DA PARTE (`aside`):
    il router non lo usa, tutti gli altri continuano. Si decide nella pagina Collegamenti (collegamenti.py);
  * se è il programma stesso a essere cambiato (codice, pacchetti o trascrizione che chiamano servizi a pagamento) tutto si
    ferma (`locked`): il router rifiuta qualsiasi richiesta (FreeGuardLocked), i lavori programmati escono con codice 3.

Cosa controlla (per i provider con una chiave configurata):
  PAID_HOST         l'endpoint è un servizio notoriamente a pagamento (OpenAI, Anthropic, xAI, DeepSeek, Azure, Bedrock...)
  NO_EVIDENCE       manca l'URL che documenta il piano gratuito (free_evidence)
  MODEL_NOT_FREE    un modello non rispetta la regola di gratuità del provider (es. OpenRouter: solo ':free')
  NO_ATTESTATION /  l'utente non ha confermato (o la conferma è scaduta) che l'account non ha fatturazione/piani a pagamento;
  ATTESTATION_EXPIRED   vale per i provider che lo richiedono e per OGNI provider aggiunto dopo l'installazione
  LIVE_PRICING      OpenRouter dichiara un prezzo diverso da zero per un modello configurato (verifica online, in cache)
  PAID_RESPONSE     il provider ha risposto 402 Payment Required / "billing": lo slot è marcato a pagamento
  PAID_PACKAGE      pacchetto Python installato che è un servizio a pagamento o con licenza proprietaria
  PAID_REFERENCE    il codice di V.A.B.S (o providers.json / jobs.json) punta a un host a pagamento
  STT_UNKNOWN       il programma di trascrizione vocale non è tra quelli locali/gratuiti noti e non è stato confermato
  CONFIG            providers.json non valido

A pagamento per scelta dell'utente: il suo abbonamento ChatGPT (chatgpt.py) e le chiavi di cui ha permesso la spesa nella
pagina Collegamenti. Solo collegamenti.py può segnare `paid` un fornitore: providers.json e i modelli no.

LIMITI ONESTI: nessun programma può PROVARE che un account non verrà mai addebitato. Dove l'API non lo permette la garanzia è
la conferma scritta dell'utente (con scadenza) più il blocco automatico alla prima risposta 402. Il controllo riguarda la
configurazione e il codice di V.A.B.S, non i progetti dell'utente su cui lavora.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import time
import urllib.request
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from .chatgpt import API as PLAN_API, NAME as PLAN
from .config import atomic_write, data_dir, vabs_home
from .providers import ProviderSpec, is_local_url

__all__ = ["FreeGuard", "FreeGuardLocked", "Violation", "is_paid_host", "PAID_HOSTS", "ATTEST_DAYS"]

ATTEST_DAYS = 90
WARN_DAYS = 7

PAID_HOSTS = (
    "api.openai.com", "api.anthropic.com", "api.x.ai", "api.grok.com", "api.deepseek.com", "api.perplexity.ai",
    "openai.azure.com", "cognitiveservices.azure.com", "api.elevenlabs.io", "api.assemblyai.com",
    "api.deepgram.com", "speech.googleapis.com", "texttospeech.googleapis.com",
)
_BEDROCK = re.compile(r"(^|\.)bedrock[\w-]*\.[\w-]+\.amazonaws\.com$")
PAID_PACKAGES = {
    "elevenlabs", "assemblyai", "deepgram-sdk", "azure-cognitiveservices-speech", "google-cloud-speech",
    "google-cloud-texttospeech", "speechmatics-python", "anthropic",
}
FREE_STT = {"whisper-cli", "whisper-cpp", "whisper", "vosk-transcriber", "faster-whisper"}
_URL_HOST = re.compile(r"https?://([A-Za-z0-9._-]+)")


def is_paid_host(host: str) -> bool:
    host = (host or "").lower().rstrip(".")
    return any(host == h or host.endswith("." + h) for h in PAID_HOSTS) or bool(_BEDROCK.search(host))


@dataclass(frozen=True)
class Violation:
    code: str
    subject: str
    message: str
    fix: str


class FreeGuardLocked(RuntimeError):
    def __init__(self, violations: list[Violation]) -> None:
        self.violations = list(violations)
        super().__init__("V.A.B.S è BLOCCATO: qualcosa non risulta gratuito e non hai deciso di pagarlo (Impostazioni → Collegamenti).\n"
                         + FreeGuard.format(violations))


class FreeGuard:
    def __init__(self, home: str | Path | None = None, data: str | Path | None = None,
                 attest_days: int | None = None, clock: Callable[[], float] = time.time) -> None:
        self.home = Path(home) if home else vabs_home()
        self.data = Path(data) if data else data_dir()
        self.attest_days = attest_days or int(os.getenv("VABS_FREE_ATTEST_DAYS", ATTEST_DAYS))
        self.clock = clock
        self.router: Any = None
        self.violations: list[Violation] = []
        self.warnings: list[str] = []
        self.aside: dict[str, list[Violation]] = {}      # fornitore → perché è messo da parte
        self.stop: list[Violation] = []                  # ciò che ferma tutto
        self._pkg_cache: tuple[float, list[Violation]] = (0.0, [])

    def bind(self, router: Any) -> None:
        self.router = router

    # ------------------------------------------------------------------ file di stato
    def _read(self, name: str) -> dict[str, Any]:
        try:
            data = json.loads((self.data / name).read_text(encoding="utf-8"))
            data = data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            data = {}
        return data

    def _write(self, name: str, obj: dict[str, Any]) -> None:
        atomic_write(self.data / name, json.dumps(obj, indent=1))

    # ------------------------------------------------------------------ attestazioni (solo l'UTENTE le crea)
    def attest(self, key: str, how: str = "utente") -> None:
        d = self._read("free_attestations.json")
        d[key] = {"ts": self.clock(), "iso": time.strftime("%Y-%m-%d", time.localtime(self.clock())), "how": how}
        self._write("free_attestations.json", d)

    def observe(self, provider: str, text: str) -> bool:
        """la conferma di gratuità si rinnova DA SOLA quando il provider stesso lo dimostra: nei messaggi di limite
        scrive cose che vedono solo gli account gratuiti (spec.free_signal: Gemini «free_tier», Groq «Upgrade to Dev Tier»).
        Al massimo una scrittura al giorno. Non crea conferme per provider mai confermati: quelle le dà l'utente (/chiave)."""
        spec = next((s for s, _ in self.router.active_providers() if s.name == provider), None) if self.router else None
        if spec is None or not spec.free_signal or not re.search(spec.free_signal, text or "", re.I):
            return False
        age = self.attestation_age(provider)
        if age is None or age < 1:
            return False
        self.attest(provider, how="automatica: messaggio del provider riservato ai piani gratuiti")
        self.refresh()
        return True

    def attestations(self) -> list[str]:
        out = []
        for k, rec in sorted(self._read("free_attestations.json").items()):
            if isinstance(rec, dict) and "ts" in rec:
                left = self.attest_days - (self.clock() - float(rec["ts"])) / 86400.0
                out.append(f"  {k}: confermata il {rec.get('iso', '?')} ({rec.get('how', 'utente')}), valida ancora {max(left, 0):.0f} giorni")
        return out

    def revoke(self, key: str) -> None:
        d = self._read("free_attestations.json")
        d.pop(key, None)
        self._write("free_attestations.json", d)

    def attestation_age(self, key: str) -> float | None:
        rec = self._read("free_attestations.json").get(key)
        if not isinstance(rec, dict) or "ts" not in rec:
            return None
        return (self.clock() - float(rec["ts"])) / 86400.0

    # ------------------------------------------------------------------ segnalazioni a runtime (402)
    def report_paid(self, label: str, reason: str) -> None:
        d = self._read("free_runtime.json")
        d[label] = {"ts": self.clock(), "reason": reason[:200]}
        self._write("free_runtime.json", d)
        self.refresh()

    # ------------------------------------------------------------------ audit
    def refresh(self, force: bool = False) -> list[Violation]:
        v: list[Violation] = []
        self.warnings = []
        active: list[tuple[ProviderSpec, list[str]]] = self.router.active_providers() if self.router else []
        aside: dict[str, list[Violation]] = {}
        if self.router:   # la voce sbagliata non viene caricata: si segnala e basta
            v += [Violation("CONFIG", "providers.json", e, "correggi o rimuovi la voce in providers.json") for e in self.router.config_errors]
        for spec, models in active:
            if bad := self._check_provider(spec, models):
                aside[spec.name] = bad
        runtime = self._check_runtime({f"{spec.name}/{m}" for spec, ms in active for m in ms})
        for x in runtime:   # il modello che ha chiesto un pagamento; il resto del fornitore continua
            aside.setdefault(x.subject, []).append(x)
        for x in self._check_live():
            aside.setdefault(x.subject, []).append(x)
        v += [x for bad in aside.values() for x in bad]
        sources = self._check_sources()
        v += sources
        self.stop = [x for x in sources if x.subject != "providers.json"] + self._check_packages(force) + self._check_stt()
        v += [x for x in self.stop if x not in v]
        self.violations, self.aside = v, aside
        return v

    def halted(self, force: bool = False) -> list[Violation]:
        """Ciò che ferma tutto: il programma stesso, oppure nessun fornitore utilizzabile. Uno solo messo da parte non ferma gli altri."""
        self.refresh(force)
        return self.stop or ([x for bad in self.aside.values() for x in bad] if self.stuck else [])

    def problems(self, name: str) -> list[Violation]:
        """Ciò che impedisce di usare questo fornitore (o che ferma tutto)."""
        self.refresh()
        return self.stop + [x for k, bad in self.aside.items() if k == name or k.startswith(name + "/") for x in bad]

    def _check_provider(self, spec: ProviderSpec, models: list[str]) -> list[Violation]:
        out: list[Violation] = []
        host = urlparse(spec.base_url).hostname or ""
        if spec.name == PLAN and spec.base_url == PLAN_API and not spec.key_env:   # abbonamento collegato dall'utente (chatgpt.py), mai una chiave
            return out
        if spec.paid:   # la spesa con questa chiave l'ha permessa l'utente (solo collegamenti.py mette `paid`)
            return out
        if is_paid_host(host):
            out.append(Violation("PAID_HOST", spec.name, f"{host} è un servizio a pagamento", f"togli '{spec.name}' da providers.json e metti la chiave da Impostazioni → Collegamenti"))
            return out
        if is_local_url(spec.base_url):
            return out  # modello locale: gratuito per definizione
        if not spec.free_evidence:
            out.append(Violation("NO_EVIDENCE", spec.name, "manca l'URL che documenta il piano gratuito", f"aggiungi 'free_evidence' a '{spec.name}' in providers.json"))
        if spec.model_pattern:
            bad = [m for m in models if not re.search(spec.model_pattern, m)]
            if bad:
                out.append(Violation("MODEL_NOT_FREE", spec.name, f"modelli non gratuiti ({spec.model_pattern}): {', '.join(bad)}",
                                     f"correggi {spec.name.upper()}_MODELS in .env o in providers.json usando solo modelli gratuiti"))
        if spec.needs_attestation or not spec.builtin:
            age = self.attestation_age(spec.name)
            fix = f"verifica che l'account {spec.name} non abbia fatturazione/piano a pagamento, poi: /free confirm {spec.name}"
            if age is None:
                out.append(Violation("NO_ATTESTATION", spec.name, "non hai ancora confermato che l'account è gratuito", fix))
            elif age > self.attest_days:
                out.append(Violation("ATTESTATION_EXPIRED", spec.name, f"conferma scaduta ({age:.0f} giorni fa, validità {self.attest_days})", fix))
            elif self.attest_days - age <= WARN_DAYS:
                self.warnings.append(f"conferma gratuità di {spec.name} in scadenza tra {self.attest_days - age:.0f} giorni")
        return out

    def _check_runtime(self, active_labels: set[str]) -> list[Violation]:
        d = self._read("free_runtime.json")
        stale = [k for k in d if k not in active_labels]
        if stale:  # lo slot non è più configurato: il problema è stato risolto
            for k in stale:
                d.pop(k)
            self._write("free_runtime.json", d)
        return [Violation("PAID_RESPONSE", k, f"il provider ha richiesto un pagamento: {rec.get('reason', '')}",
                          f"rimuovi il modello {k} dalla configurazione (o passa a un modello gratuito)") for k, rec in d.items()]

    def _check_packages(self, force: bool) -> list[Violation]:
        ts, cached = self._pkg_cache
        if not force and self.clock() - ts < 60:
            return cached
        out: list[Violation] = []
        try:
            for dist in metadata.distributions():
                name = (dist.metadata.get("Name") or "").lower().replace("_", "-")
                if not name:
                    continue
                cls = " ".join(dist.metadata.get_all("Classifier") or [])
                if name in PAID_PACKAGES:
                    out.append(Violation("PAID_PACKAGE", name, "servizio a pagamento", f"pip uninstall {name}"))
                elif "Proprietary" in cls:
                    out.append(Violation("PAID_PACKAGE", name, "licenza proprietaria", f"pip uninstall {name}"))
        except Exception:  # noqa: BLE001 - un metadata corrotto non deve bloccare tutto
            pass
        self._pkg_cache = (self.clock(), out)
        return out

    def _check_sources(self) -> list[Violation]:
        files = [self.home / "main.py", self.home / "providers.json", self.home / "providers.local.json", self.data / "jobs.json"]
        files += [p for p in sorted((self.home / "vabs").glob("*.py")) if p.name not in ("freeguard.py", "chatgpt.py", "collegamenti.py")]
        out: list[Violation] = []
        for f in files:
            try:
                text = f.read_text(encoding="utf-8")
            except OSError:
                continue
            for host in sorted(set(_URL_HOST.findall(text))):
                if is_paid_host(host):
                    out.append(Violation("PAID_REFERENCE", f.name, f"punta a {host} (a pagamento)", f"rimuovi il riferimento a {host} da {f.name}"))
        return out

    def stt_violation(self, argv: list[str]) -> Violation | None:
        if not argv:
            return None
        base = os.path.basename(argv[0])
        if base in FREE_STT or (base.startswith("python") and "vabs.stt_helper" in argv):
            return None
        age = self.attestation_age("stt")
        if age is not None and age <= self.attest_days:
            return None
        return Violation("STT_UNKNOWN", base, "programma di trascrizione non incluso tra quelli locali/gratuiti noti",
                         "usa whisper-cli / faster-whisper / vosk, oppure dopo aver verificato che sia locale e gratuito: /free confirm stt")

    def _check_stt(self) -> list[Violation]:
        cmd = os.getenv("VABS_STT_CMD", "").strip()
        if not cmd:
            return []
        try:
            v = self.stt_violation(shlex.split(cmd))
        except ValueError:
            v = Violation("STT_UNKNOWN", "VABS_STT_CMD", "comando non analizzabile", "correggi VABS_STT_CMD in .env")
        return [v] if v else []

    def _check_live(self) -> list[Violation]:
        rec = self._read("free_live.json").get("openrouter")
        if isinstance(rec, dict) and rec.get("bad") and self.router is not None:
            active = {m for spec, ms in self.router.active_providers() if spec.name == "openrouter" and not spec.paid for m in ms}
            bad = [m for m in rec["bad"] if m in active]
            if bad:
                return [Violation("LIVE_PRICING", "openrouter", f"prezzo diverso da zero per: {', '.join(bad)}",
                                  "togli questi modelli da OPENROUTER_MODELS / providers.json")]
        return []

    # ------------------------------------------------------------------ verifica online (OpenRouter espone i prezzi)
    async def verify_live(self, max_age_h: float = 12.0) -> list[str]:
        """Controlla i prezzi reali dei modelli OpenRouter configurati. Rete assente = avviso, non blocco.
        Usa una cache di `max_age_h` ore (0 = forza la verifica)."""
        if not self.router:
            return []
        models = [m for spec, ms in self.router.active_providers() if spec.name == "openrouter" for m in ms]
        if not models:
            return []
        rec = self._read("free_live.json").get("openrouter")
        if isinstance(rec, dict) and self.clock() - float(rec.get("ts", 0)) < max_age_h * 3600 and set(models) <= set(rec.get("checked", [])):
            return self.warnings
        try:
            raw = await asyncio.to_thread(self._http_json, "https://openrouter.ai/api/v1/models")
        except Exception as e:  # noqa: BLE001
            self.warnings.append(f"verifica prezzi OpenRouter non eseguita: {type(e).__name__}")
            return self.warnings
        prices = {m.get("id"): m.get("pricing") or {} for m in raw.get("data", [])}
        bad, missing = [], []
        for m in models:
            pr = prices.get(m)
            if pr is None:
                missing.append(m)
            elif any(_nonzero(pr.get(k)) for k in ("prompt", "completion", "request")):
                bad.append(m)
        live = self._read("free_live.json")
        live["openrouter"] = {"ts": self.clock(), "bad": bad, "missing": missing, "checked": models}
        self._write("free_live.json", live)
        self.refresh()                                   # refresh() azzera gli avvisi: aggiungi i nuovi DOPO
        if missing:
            self.warnings.append("modelli OpenRouter non più in catalogo (probabilmente rimossi): " + ", ".join(missing))
        return self.warnings

    @staticmethod
    def _http_json(url: str) -> dict[str, Any]:
        from .oscompat import https_context
        req = urllib.request.Request(url, headers={"User-Agent": "vabs-agent"})
        with urllib.request.urlopen(req, timeout=15, context=https_context()) as r:  # noqa: S310 - URL fisso https  # nosec B310 - URL https fisso
            return json.loads(r.read(5_000_000).decode("utf-8"))

    # ------------------------------------------------------------------ uso
    @property
    def locked(self) -> bool:
        return bool(self.stop)

    @property
    def stuck(self) -> bool:
        """Tutto ciò che è collegato è messo da parte: nessun modello del router può rispondere finché l'utente non decide."""
        rows = self.router.active_providers() if self.router and self.aside else []
        return bool(rows) and not any(self.allows(s.name, m) for s, ms in rows for m in ms)

    def allows(self, name: str, model: str = "") -> bool:
        return name not in self.aside and f"{name}/{model}" not in self.aside

    def assert_ok(self) -> None:
        if self.stop:
            raise FreeGuardLocked(self.stop)

    def headline(self) -> str:
        """Una riga per la barra di stato."""
        if self.stop:
            return "⛔ BLOCCATO (/free)"
        paid = self._paid()
        out = "€ a pagamento acceso: " + ", ".join(paid) if paid else "✓ tutto gratuito"
        return out + (" · messi da parte: " + ", ".join(self.aside) if self.aside else "")

    def _paid(self) -> list[str]:
        return [s.name for s, _ in self.router.active_providers() if s.paid or s.name == PLAN] if self.router else []

    @staticmethod
    def format(violations: list[Violation]) -> str:
        return "\n".join(f"  ✗ [{v.code}] {v.subject}: {v.message}\n      → {v.fix}" for v in violations)

    def report(self) -> str:
        att = self.attestations()
        tail = "".join("\n  ⚠ " + w for w in self.warnings)
        if self.stop:
            return "✗ BLOCCATO — da sistemare:\n" + self.format(self.stop) + tail
        paid = self._paid()
        out = "✓ Nessuna violazione." if paid else "✓ Tutto gratuito: nessuna violazione."
        rest = [x for x in self.violations if x not in self.stop]
        if rest:
            out = "⚠ Messo da parte finché non decidi (il resto funziona):\n" + self.format(rest)
        if PLAN in paid:
            out += "\n  • ChatGPT: collegato da te col tuo abbonamento. Non è gratuito: consuma il tuo piano"
        keys = [n for n in paid if n != PLAN]
        if keys:
            out += "\n  • A pagamento per tua scelta: " + ", ".join(keys) + " (Impostazioni → Collegamenti)"
        return out + tail + (("\nConferme di gratuità:\n" + "\n".join(att)) if att else "")


def _nonzero(v: Any) -> bool:
    try:
        return float(v) != 0.0
    except (TypeError, ValueError):
        return v not in (None, "")
