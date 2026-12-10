"""
vabs/claude_models.py — Modelli Claude del piano dell'utente, letti dal CLI stesso.

Il CLI `claude` risponde a una control_request «initialize» (nessun prompt: zero token, ~2 s) con l'elenco dei modelli che
l'account può usare (alias, nome, descrizione, livelli di ragionamento) e il piano (es. «Claude Pro»). Il catalogo si salva in
data/claude_models.json e si rilegge ogni CACHE_H ore o quando un modello viene rifiutato: se il piano cambia (modelli nuovi,
tolti o declassati) lo smistamento si adegua da solo, senza toccare il codice.

ATTENZIONE (verificato 2026-12-05): l'elenco del CLI comprende anche modelli NON inclusi nel piano (su Claude Pro «fable»
risponde «requires usage credits» = crediti a pagamento). Quindi ogni modello nuovo viene PROVATO con una richiesta minima
prima di usarlo (verify): rifiutato → escluso (data/claude_models.json «denied») finché il piano non cambia. Lo stesso errore
durante una chat lo esclude subito e la richiesta passa al modello inferiore. Si usano solo gli alias (opus, sonnet…): il CLI
li risolve nella versione più recente (es. opus → Opus 5.5); le versioni vecchie («overflow») non servono.

Livello (tier) di ogni modello: famiglia nota (haiku 1 · sonnet 2 · opus 3 · fable 4), altrimenti dalle parole della
descrizione (toughest/hardest → 4, complex → 3, efficient/routine → 2, fast/quick → 1). Più alto = più capace e più quota.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from pathlib import Path
from typing import Any

__all__ = ["Catalog", "tier_of", "parse_init", "probe", "FALLBACK", "CACHE_H", "CREDITS_RE", "KNOWN"]

CACHE_H = 24.0
FAMILY = {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4}
_DESC_TIER = ((r"toughest|hardest|most capable|longest", 4), (r"complex", 3), (r"efficient|routine|balanced", 2),
              (r"fast|quick|light", 1))
CREDITS_RE = re.compile(r"usage credits|requires? (?:a )?(?:paid|upgrade|credits)|not (?:available|included) (?:on|in) your (?:plan|subscription)|"
                        r"switch to another model", re.I)
KNOWN = {"Claude Pro": {"ok": ["haiku", "sonnet", "opus"], "denied": {"fable": "richiede crediti a pagamento (provato 2026-12-05)"}}}
FALLBACK = [{"alias": "haiku", "name": "Haiku", "desc": "Fastest for quick answers", "tier": 1, "efforts": []},
            {"alias": "sonnet", "name": "Sonnet", "desc": "Efficient for routine tasks", "tier": 2, "efforts": []}]


def tier_of(alias: str, name: str = "", desc: str = "") -> int:
    low = f"{alias} {name}".lower()
    for fam, t in FAMILY.items():
        if fam in low:
            return t
    for pat, t in _DESC_TIER:
        if re.search(pat, (desc or "").lower()):
            return t
    return 2


def parse_init(resp: dict[str, Any]) -> dict[str, Any]:
    """Dalla risposta di initialize: un modello per alias (le versioni vecchie «overflow» e «default» non servono)."""
    out: list[dict[str, Any]] = []
    for m in resp.get("models") or []:
        alias = str(m.get("value") or "")
        if not alias or alias == "default" or m.get("overflow") or not re.fullmatch(r"[a-z0-9][a-z0-9.\-\[\]]{1,40}", alias):
            continue
        name, desc = str(m.get("displayName") or alias), str(m.get("description") or "")
        out.append({"alias": alias, "name": name, "desc": desc[:120], "tier": tier_of(alias, name, desc),
                    "efforts": [e for e in m.get("supportedEffortLevels") or [] if isinstance(e, str)]})
    plan = str(((resp.get("account") or {}).get("subscriptionType")) or "")
    return {"plan": plan, "models": sorted(out, key=lambda x: x["tier"]), "ts": time.time()}


async def probe(binary: str, env: dict[str, str] | None = None, timeout: float = 20.0) -> dict[str, Any] | None:
    """Chiede al CLI i modelli disponibili. Nessun messaggio all'IA: solo la control_request initialize."""
    try:
        p = await asyncio.create_subprocess_exec(
            binary, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--setting-sources", "", "--disable-slash-commands", "--strict-mcp-config", "--no-session-persistence",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=env)
    except OSError:
        return None
    req = {"type": "control_request", "request_id": "vabs-models", "request": {"subtype": "initialize"}}
    try:
        assert p.stdin and p.stdout
        p.stdin.write((json.dumps(req) + "\n").encode())
        await p.stdin.drain()

        async def read() -> dict[str, Any] | None:
            while line := await p.stdout.readline():   # type: ignore[union-attr]
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get("type") == "control_response":
                    return ((ev.get("response") or {}).get("response")) or {}
            return None
        resp = await asyncio.wait_for(read(), timeout)
    except (asyncio.TimeoutError, OSError, AssertionError):
        resp = None
    finally:
        if p.returncode is None:
            p.kill()
            await p.wait()
    return parse_init(resp) if resp and resp.get("models") else None


class Catalog:
    def __init__(self, data: Path | str | None, binary: str | None = None, env: dict[str, str] | None = None) -> None:
        self.path = Path(data) / "claude_models.json" if data else None
        self.binary, self.env = binary, env
        self.info: dict[str, Any] = {}
        if self.path and self.path.is_file():
            try:
                self.info = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.info = {}

    @property
    def models(self) -> list[dict[str, Any]]:
        """Solo i modelli USABILI col piano: esclusi quelli rifiutati e quelli non ancora provati."""
        denied = self.info.get("denied", KNOWN.get(self.plan, {}).get("denied", {}))
        ok = self.info.get("verified")
        ms = [m for m in self.info.get("models") or [] if m["alias"] not in denied and (ok is None or m["alias"] in ok)]
        return ms or list(FALLBACK)

    @property
    def denied(self) -> dict[str, str]:
        return dict(self.info.get("denied") or {})

    def deny(self, alias: str, reason: str) -> None:
        self.info.setdefault("denied", {})[alias] = reason[:160]
        if alias in (self.info.get("verified") or []):
            self.info["verified"].remove(alias)
        self._save()

    def _save(self) -> None:
        if self.path:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps(self.info, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError:
                pass

    @property
    def plan(self) -> str:
        return str(self.info.get("plan") or "")

    def stale(self) -> bool:
        return not self.info.get("models") or time.time() - float(self.info.get("ts", 0)) > CACHE_H * 3600

    def invalidate(self) -> None:
        self.info["ts"] = 0

    async def refresh(self, force: bool = False) -> bool:
        """Rilegge il catalogo dal CLI se vecchio (o force). True = cambiato."""
        if not self.binary or os.getenv("VABS_CLAUDE_MODELS", "on") == "off" or not (force or self.stale()):
            return False
        new = await probe(self.binary, self.env)
        if not new:
            return False
        old = [m["alias"] for m in self.models]
        same_plan = bool(self.info.get("models")) and self.info.get("plan") == new["plan"]
        known = KNOWN.get(new["plan"], {})
        new["verified"] = list(self.info.get("verified") or []) if same_plan else list(known.get("ok", []))
        new["denied"] = dict(self.info.get("denied") or {}) if same_plan else dict(known.get("denied", {}))
        self.info = new
        for m in new["models"]:   # modelli mai provati con questo piano: richiesta minima prima di usarli
            a = m["alias"]
            if a not in new["verified"] and a not in new["denied"]:
                ok, why = await self.verify(a)
                if ok:
                    new["verified"].append(a)
                elif why:
                    new["denied"][a] = why
        self._save()
        return old != [m["alias"] for m in self.models]

    async def verify(self, alias: str) -> tuple[bool, str]:
        """Prova minima (poche decine di token): (True, "") usabile; (False, motivo) non incluso nel piano; (False, "") errore."""
        try:
            p = await asyncio.create_subprocess_exec(
                str(self.binary), "-p", "--model", alias, "--tools", "", "--setting-sources", "", "--disable-slash-commands",
                "--strict-mcp-config", "--no-session-persistence", "--output-format", "json", "Rispondi solo: ok",
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=self.env)
            out, _ = await asyncio.wait_for(p.communicate(), 90)
            d = json.loads(out or b"{}")
        except (OSError, ValueError, asyncio.TimeoutError):
            return False, ""
        res = str(d.get("result") or "")
        if not d.get("is_error"):
            return True, ""
        return (False, "non incluso nel piano: " + res[:120]) if CREDITS_RE.search(res) else (False, "")

    def aliases(self) -> list[str]:
        return [m["alias"] for m in self.models]

    def tier(self, alias: str | None) -> int:
        for m in self.models:
            if m["alias"] == alias:
                return int(m["tier"])
        return tier_of(alias or "")

    def best(self, tier: int) -> str:
        """Il modello più capace con livello <= tier (se non ce n'è nessuno, il più leggero)."""
        ms = self.models
        below = [m for m in ms if m["tier"] <= tier]
        return str((max(below, key=lambda m: m["tier"]) if below else min(ms, key=lambda m: m["tier"]))["alias"])

    def fit(self, alias: str | None, cap: int = 9) -> str:
        """Il modello disponibile più vicino a quello chiesto, mai sopra `cap` (il piano può averlo tolto)."""
        if alias in self.aliases() and self.tier(alias) <= cap:
            return str(alias)
        return self.best(min(self.tier(alias), cap))

    def effort(self, alias: str, effort: str | None) -> str | None:
        """Livello di ragionamento supportato dal modello (alcuni non hanno xhigh/max: si scende al più vicino)."""
        order = ("low", "medium", "high", "xhigh", "max")
        sup = next((m.get("efforts") or [] for m in self.models if m["alias"] == alias), [])
        if not effort or not sup or effort in sup:
            return effort
        i = order.index(effort) if effort in order else 1
        lower = [e for e in order[:i] if e in sup]
        return lower[-1] if lower else sup[0]

    def lines(self) -> str:
        """Per lo smistamento (Haiku): «alias: descrizione» dal meno al più potente."""
        return "\n".join(f"- {m['alias']}: {m['desc'] or m['name']}" for m in self.models)

    @staticmethod
    def cap_for(used: float) -> int:
        """Quota dell'abbonamento già usata (0-1) → livello massimo ammesso: i modelli potenti consumano di più."""
        return 4 if used < 0.4 else 3 if used < 0.6 else 2
