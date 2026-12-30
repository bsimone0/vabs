"""
vabs/permits.py — «Sì, e non chiedermelo più»: permessi dati dall'utente nell'app, per questa chat o per sempre.

Scelta esplicita dell'utente del 29/12/2026, col parere sul rischio in STATO.md. Regole:
  - che cosa si può ricordare lo calcola QUESTO file da ciò che sta per succedere: mai il modello, mai la pagina. Ciò che non è
    riconosciuto non si può ricordare e chiede Sì/No ogni volta, come prima;
  - «sempre» vale solo per ciò che resta nella gabbia e nella cartella e che «annulla» recupera: o un tipo di azione (KINDS) o un
    comando identico nella stessa cartella. Ciò che usa la rete si ricorda al massimo per la chat, e solo identico;
  - mai: ciò che gira fuori dalla gabbia (installare pacchetti, git push: il comando resta uguale, ma un modello può cambiare nel frattempo
    il file che esegue, come gli script di package.json), sudo, percorsi fuori dalla cartella o di sistema, regole del progetto, soldi e chiavi, schermo, codice preso dalla rete, file non
    recuperabili, richieste arrivate insieme a un contenuto esterno (allegati, pagine: esterni.py), voce senza password, ospiti, lavori
    in background e programmati, i comandi su Windows (lì non c'è la gabbia);
  - «Personalizzato» = l'elenco KINDS dove l'utente decide, azione per azione, che cosa gli si chiede: può anche far chiedere ciò che di norma
    si fa da soli. Un «sempre» premuto nella domanda cambia la sua voce lì e seleziona «Personalizzato»; le altre voci partono da com'era
    prima, mai più larghe. I permessi della chat finiscono con la chat o cambiando impostazione; restano se il servizio si riavvia (per aggiornarsi o
    perché fermo), tranne in una chat in incognito, che non lascia niente su disco: lì «sempre» non c'è.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .kinds import PRIVATE_ID

__all__ = ["KINDS", "SETUPS", "Offer", "Permits", "ask", "for_command", "for_kind", "for_write", "must", "tight"]

FILE = "permits.json"
SETUPS = ("plan", "strict", "normal", "auto", "custom")   # «plan» = si legge e basta (kinds.PLAN_TOOLS); «custom» = normale, con le voci di KINDS decise dall'utente
MAX_RULES = 200
# voce → (nome per l'utente, di norma si chiede?, motivi del classificatore che copre): nella gabbia, nella cartella, recuperabili con «annulla»
KINDS: dict[str, tuple[str, bool, str]] = {
    "scrivi": ("creare e modificare file", False, ""),
    "comandi": ("eseguire comandi", False, r"modalità strict: .*"),
    "elimina": ("eliminare file", True, r"elimina file/cartelle|git rm elimina file|comando potenzialmente distruttivo \(rmdir\)"),
    "sposta": ("spostare e rinominare file", True, r"comando potenzialmente distruttivo \(mv\)"),
    "diritti": ("cambiare i diritti dei file", True, r"modifica permessi/proprietà \(chmod\)"),
    "git": ("scartare modifiche con git", True, r"git (?:checkout|switch) che sovrascrive file locali|git restore può perdere/pubblicare lavoro"),
    "web": ("cercare e aprire pagine web", False, ""),
    "note": ("salvare note in memoria", False, ""),
}
# motivi per cui si può ricordare il comando IDENTICO; tutto il resto (e ogni motivo nuovo) non si ricorda
_EXACT = re.compile("|".join([*(rx for _, _, rx in KINDS.values() if rx),
                              r"accesso alla rete \([\w.-]+\): .*", r"git [\w-]+ può perdere/pubblicare lavoro", r"find con azioni \(-exec/-delete\)", r"avvia una shell \([\w.-]+\)",
                              r"comando potenzialmente distruttivo \((?:truncate|kill|pkill|killall)\)"]))


@dataclass(frozen=True)
class Offer:
    """Che cosa l'utente può decidere di non farsi più chiedere, per questa richiesta."""
    key: str
    label: str
    always: bool = False   # si può ricordare anche per sempre


def _doubt(box: Any) -> bool:
    """C'è di mezzo un allegato, una pagina o un'immagine che l'utente non ha ordinato di seguire: si chiede sempre."""
    watch = getattr(box, "watch", None)
    return watch is not None and bool(watch.unasked())


def must(box: Any, kind: str) -> bool:
    """In «Personalizzato» l'utente vuole che gli si chieda questa azione? (Le altre impostazioni hanno già le loro regole.)"""
    asks = getattr(box, "asks", None)
    return asks is not None and getattr(box, "mode", "") == "normal" and bool(asks(kind))


def tight(box: Any) -> bool:
    """L'utente fa chiedere anche cose che di norma si fanno da soli: chi lavora per conto di V.A.B.S (deleghe, background) deve chiederle pure."""
    return any(must(box, k) for k, (_, usual, _) in KINDS.items() if not usual)


def for_kind(kind: str, box: Any) -> Offer | None:
    return None if _doubt(box) else Offer("tipo:" + kind, KINDS[kind][0], always=True)


def for_command(cmd: str, risk: Any, mode: str, box: Any, lost: str | None) -> Offer | None:
    from . import oscompat, sandbox
    if risk.level != "confirm" or not risk.reasons or lost or mode not in ("normal", "strict") or _doubt(box):
        return None
    if risk.host or oscompat.IS_WIN or not sandbox.available():
        return None
    if not all(_EXACT.fullmatch(r) for r in risk.reasons):
        return None
    lasting = not risk.net
    if lasting:
        why = [r for r in risk.reasons if not r.startswith("modalità strict: ")] or risk.reasons
        for kind, (label, _, rx) in KINDS.items():
            if rx and all(re.fullmatch(rx, r) for r in why):
                return Offer("tipo:" + kind, label, always=True)
    return Offer("comando:" + hashlib.sha256(cmd.strip().encode()).hexdigest(), cmd.strip(), always=lasting)


def for_write(target: Path | str, box: Any, root: Path | str, lost: bool = False) -> Offer | None:
    """Dove anche le scritture chiedono («sola lettura», «Personalizzato») si possono lasciar andare, ma non le protezioni né le regole."""
    from . import sandbox
    from .rules import is_rule_file
    p = Path(target)
    if lost or p.name == ".agentignore" or sandbox.is_protected(root, p) or is_rule_file(root, p):
        return None
    return for_kind("scrivi", box)


async def ask(box: Any, confirm: Callable[..., Any], title: str, detail: str, offer: Offer | None) -> bool:
    """La domanda di sempre; se l'interfaccia lo sa fare e qui si può, anche «in questa chat» e «sempre»."""
    scoped = getattr(box, "scoped", None)
    if offer is None or scoped is None or getattr(confirm, "__self__", None) is not getattr(scoped, "__self__", scoped):   # un'altra strada per le conferme
        return bool(await confirm(title, detail))
    return bool(await scoped(title, detail, offer))


class Permits:
    """I permessi dati. `where()` dice dove si è adesso: (id della chat, cartella, modalità); `relax()` porta la modalità a «normal»."""

    def __init__(self, data: Path | str | None, where: Callable[[], tuple[str, str, str]], redact: Callable[[str], str] = str,
                 relax: Callable[[], None] | None = None) -> None:
        self.path = Path(data) / FILE if data is not None else None
        self.where, self.redact, self.relax = where, redact, relax
        self.custom, self.rules = False, list[dict[str, Any]]()
        self.base = ""   # "plan" o "strict": si tiene, se no il servizio che si spegne da fermo ripartirebbe più largo di com'era. «auto» non si tiene mai
        self.ask: dict[str, bool] = {}   # voci decise dall'utente; chi manca segue la norma
        self._chat: set[tuple[str, str, str]] = set()   # (chat, cartella, permesso)
        self._load()

    def _load(self) -> None:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8")) if self.path is not None and self.path.is_file() else {}
            rules = [{"id": str(r["id"]), "key": str(r["key"]), "root": str(r["root"]), "label": str(r["label"]), "at": float(r["at"])} for r in d.get("rules", [])]
            self._chat = {(str(c), str(r), str(k)) for c, r, k in d.get("chat", [])}
            self.base = d["base"] if d.get("base") in ("plan", "strict") else ""
            self.custom, self.ask, self.rules = d.get("custom") is True and not self.base, {k: v for k, v in d.get("ask", {}).items() if k in KINDS and isinstance(v, bool)}, rules[-MAX_RULES:]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):   # file rovinato: nessun permesso, si torna a chiedere
            self.custom, self.ask, self.rules, self._chat = False, {}, [], set()

    def _save(self) -> None:
        if self.path is None:
            return
        chat = sorted(c for c in self._chat if not c[0].startswith(PRIVATE_ID))[-MAX_RULES:]   # gli id cominciano con la data: restano le chat più nuove
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"custom": self.custom, "base": self.base, "ask": self.ask, "rules": self.rules, "chat": chat}, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    @property
    def active(self) -> bool:
        return self.custom and self.where()[2] == "normal"

    def asks(self, kind: str) -> bool:
        return self.ask.get(kind, KINDS[kind][1])

    def wants(self, kind: str) -> bool:
        """Per ToolBox.asks: conta solo se «Personalizzato» è scelto."""
        return self.active and self.asks(kind)

    def allowed(self, offer: Offer) -> str:
        """"" = si chiede; "chat" o "always" = l'utente l'ha già permesso."""
        chat, root, _ = self.where()
        if (chat, root, offer.key) in self._chat:
            return "chat"
        if offer.always and self.active:
            if offer.key.startswith("tipo:") and not self.asks(offer.key[5:]):
                return "always"
            if any(r["key"] == offer.key and r["root"] == root for r in self.rules):
                return "always"
        return ""

    def scopes(self, offer: Offer) -> list[str]:
        """Che cosa si può ricordare adesso. In incognito al massimo la chat: «sempre» cambierebbe un'impostazione che resta."""
        return ["chat", "always"] if offer.always and not self.where()[0].startswith(PRIVATE_ID) else ["chat"]

    def grant(self, offer: Offer, scope: str) -> bool:
        chat, root, mode = self.where()
        if scope == "chat" and chat:
            self._chat.add((chat, root, offer.key))
            self._save()
            return True
        if scope != "always" or "always" not in self.scopes(offer) or mode not in ("normal", "strict") or (mode == "strict" and self.relax is None):
            return False
        if not self.active:   # si parte da com'è adesso: da «sola lettura» le altre voci chiedono tutte, da «normale» le solite più quelle volute
            self.ask = {k: mode == "strict" or usual or self.ask.get(k, False) for k, (_, usual, _) in KINDS.items()}
            if mode == "strict" and self.relax is not None:
                self.relax()
        if offer.key.startswith("tipo:"):
            self.ask[offer.key[5:]] = False
        elif not any(r["key"] == offer.key and r["root"] == root for r in self.rules):
            rid = hashlib.sha256(f"{root}\n{offer.key}".encode()).hexdigest()[:12]
            self.rules = [*self.rules, {"id": rid, "key": offer.key, "root": root, "label": self.redact(offer.label)[:200], "at": time.time()}][-MAX_RULES:]
        self.custom, self.base = True, ""
        self._save()
        return True

    def setup(self, name: str) -> None:
        """Cambiare impostazione azzera i permessi della chat: chi sceglie «sola lettura» vuole di nuovo tutte le domande."""
        had, self._chat = bool(self._chat), set()
        now = (name == "custom", name if name in ("plan", "strict") else "")
        if had or now != (self.custom, self.base):
            self.custom, self.base = now
            self._save()

    def drop(self, chats: set[str]) -> None:
        """Chat eliminate: via anche i loro permessi."""
        if any(c[0] in chats for c in self._chat):
            self._chat = {c for c in self._chat if c[0] not in chats}
            self._save()

    def set_kind(self, kind: str, ask: bool) -> None:
        if kind not in KINDS:
            raise ValueError("permesso sconosciuto")
        self.ask[kind] = ask
        self._forget("tipo:" + kind, not ask)
        self._save()

    def remove(self, rid: str) -> None:
        gone = [r for r in self.rules if r["id"] == rid]
        if not gone:
            raise ValueError("questo permesso non c'è più")
        self.rules = [r for r in self.rules if r["id"] != rid]
        self._forget(gone[0]["key"])
        self._save()

    def _forget(self, key: str, keep: bool = False) -> None:   # tolto dalle Impostazioni = si torna a chiedere anche nella chat aperta
        if not keep:
            self._chat = {c for c in self._chat if c[2] != key}

    def state(self) -> dict[str, Any]:
        return {"kinds": [{"id": k, "name": n, "ask": self.asks(k), "cmd": k not in ("scrivi", "web", "note")} for k, (n, _, _) in KINDS.items()],
                "rules": [{"id": r["id"], "label": r["label"], "root": r["root"]} for r in reversed(self.rules)]}
