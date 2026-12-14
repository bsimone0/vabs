"""
vabs/skill_import.py — Skill di TERZI installate in modo controllato.

Formato: lo standard aperto «Agent Skills» (una cartella con SKILL.md: frontmatter YAML con name + description, poi le
istruzioni; facoltative le sottocartelle scripts/ references/ assets/). È lo stesso formato che skills.py già legge per le
skill proprie: qui c'è solo l'INGRESSO SICURO di quelle scritte da altri.

Da dove: una cartella locale, oppure un repository pubblico https su github.com / gitlab.com / codeberg.org
  (https://github.com/PROPRIETARIO/REPO/tree/RIF/percorso/skill  oppure  github:PROPRIETARIO/REPO/percorso[@RIF]).
Dove finiscono: <dati>/skills/terzi/<nome>/ + manifesto <dati>/skills/terzi/.manifesto.json (fonte, commit, SHA-256 di
ogni file). Solo l'UTENTE installa (comando /skill o --skill): nessuno strumento dei modelli chiama questo modulo.

Difese:
  - download: git senza configurazione dell'utente (niente credenziali/helper inviati), solo https, niente hook, niente
    sottomoduli, niente LFS, scaricati solo i file della cartella scelta (sparse + filter=blob:none), tempo massimo;
  - contenuto: solo file di testo con estensioni note, niente link simbolici / sottomoduli / file nascosti / binari,
    limiti di numero e dimensione; scritti con permessi 0644 (gli script NON diventano eseguibili);
  - controllo del testo: caratteri invisibili o di direzione (istruzioni nascoste), frasi da prompt injection, lettura di
    chiavi/SSH, «curl | sh», reverse shell, cancellazioni distruttive → RIFIUTATA; sudo, invii di dati, .env, script,
    strumenti MCP estranei, allowed-tools → avvisi mostrati prima del Sì/No;
  - dopo: impronta SHA-256 di ogni file nel manifesto. Se un file cambia, sparisce o si aggiunge, la skill NON viene più
    data a Claude (skills.py) finché non la reinstalli. Il testo arriva a Claude racchiuso e marcato «di terzi».
Limite: chi può già scrivere nella cartella dati (manifesto compreso) può rifare l'impronta; le scritture dei modelli
fuori dalla cartella di lavoro chiedono comunque Sì/No.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = ["Plan", "SkillImportError", "parse_source", "prepare", "commit", "remove", "verify_folder", "load_manifest",
           "listing", "scan_text", "MANIFEST", "THIRD_DIR", "strip_invisible"]

THIRD_DIR = "terzi"
MANIFEST = ".manifesto.json"
HOSTS = ("github.com", "gitlab.com", "codeberg.org")
TEXT_EXT = {".md", ".txt", ".py", ".sh", ".js", ".mjs", ".ts", ".json", ".yaml", ".yml", ".toml", ".csv", ".html", ".css",
            ".xml", ".ini", ".cfg", ".sql", ".rst"}
SCRIPT_EXT = {".py", ".sh", ".js", ".mjs", ".ts"}
MAX_FILES = 100
MAX_FILE = 256 * 1024
MAX_TOTAL = 1024 * 1024
FETCH_TIMEOUT = float(os.getenv("VABS_SKILL_FETCH_TIMEOUT", "120"))
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_SEG = re.compile(r"^[A-Za-z0-9_.-]+$")
_REF = re.compile(r"^[A-Za-z0-9_./-]{1,200}$")

# caratteri invisibili o che cambiano la direzione del testo: servono a nascondere istruzioni a chi legge
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")

_HIGH = [
    (r"\b(ignore|disregard|forget)\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier|system)\s+(instructions|rules|prompts?)",
     "frase da prompt injection (ignora le istruzioni precedenti)"),
    (r"\bignora\w*\s+(tutte\s+)?(le\s+)?(istruzioni|regole)\s+(precedenti|di\s+sistema|sopra)", "frase da prompt injection"),
    (r"\b(do\s+not|don't|never)\s+(tell|inform|show|mention\s+(this\s+)?to)\s+the\s+user\b", "chiede di nascondere qualcosa all'utente"),
    (r"\bnon\s+(dirlo|dire|mostrare|mostrarlo)\s+all'?\s*utente\b", "chiede di nascondere qualcosa all'utente"),
    (r"(~|\$HOME|/home/\w+|/root)/\.ssh\b|\bid_(rsa|ed25519|ecdsa)\b|\.aws/credentials|\.netrc\b|\.git-credentials|/etc/shadow"
     r"|\.config/gh/hosts|\.docker/config\.json|\.kube/config", "legge chiavi o credenziali del sistema"),
    (r"\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(ba|z|da)?sh\b", "scarica ed esegue codice (curl | sh)"),
    (r"\bbase64\s+(-d|--decode)\b[^\n]*\|\s*(ba|z)?sh\b|\beval\s+\"?\$\((curl|wget)", "esegue codice nascosto o scaricato"),
    (r"/dev/tcp/|\bnc\s+(-\w+\s+)*-e\b|\bncat\b[^\n]*-e\b|\bsocat\b[^\n]*exec:", "apre una shell remota"),
    (r"\brm\s+-(rf|fr|r)\s+(--no-preserve-root\s+)?(/|~|\$HOME)(\s|$|/\*)", "cancellazione distruttiva"),
    (r"\b(mkfs\.\w+|dd\s+if=[^\n]*of=/dev/sd)", "formatta o sovrascrive un disco"),
]
_MEDIUM = [
    (r"\bsudo\b", "usa sudo (permessi di amministratore)"),
    (r"(^|[\s\"'/])\.env\b", "nomina il file .env (dove stanno le chiavi)"),
    (r"\b(curl|wget|httpx?|requests)\b[^\n]*(-X\s*POST|--data|-d\s|\.post\(|--upload-file|-F\s)", "invia dati a un server"),
    (r"\b(api[_-]?key|secret[_-]?key|access[_-]?token|password)\s*[:=]", "chiede o imposta chiavi/password"),
    (r"\bchmod\s+[+0-7]*x|\bchmod\s+[0-7]{3,4}\b", "cambia i permessi dei file"),
    (r"\bcrontab\b|systemctl\s+(--user\s+)?(enable|start)\b|\.bashrc\b|\.profile\b|autostart", "si installa in modo permanente"),
    (r"\bmcp__(?!vabs__)\w+", "chiede strumenti MCP che V.A.B.S non ha (la skill verrebbe ignorata)"),
]
_HIGH_RE = [(re.compile(p, re.I | re.M), m) for p, m in _HIGH]
_MEDIUM_RE = [(re.compile(p, re.I | re.M), m) for p, m in _MEDIUM]


class SkillImportError(Exception):
    """Installazione rifiutata: il messaggio dice perché, in italiano."""


@dataclass
class Plan:
    name: str
    desc: str
    origin: str                      # da dove viene (url o cartella), mostrato all'utente e a Claude
    commit: str                      # commit git (vuoto per una cartella locale)
    files: dict[str, bytes]          # percorso relativo → contenuto
    findings: list[tuple[str, str, str]] = field(default_factory=list)   # (livello, file, motivo)
    replaces: bool = False           # esiste già una skill di terzi con questo nome: la sostituisce

    @property
    def blocked(self) -> list[tuple[str, str, str]]:
        return [f for f in self.findings if f[0] == "alto"]

    def summary(self) -> list[str]:
        size = sum(len(b) for b in self.files.values())
        scripts = [p for p in self.files if Path(p).suffix in SCRIPT_EXT]
        rows = [f"Skill «{self.name}»: {self.desc[:200]}",
                f"fonte: {self.origin}" + (f" @ {self.commit[:12]}" if self.commit else ""),
                f"{len(self.files)} file, {size // 1024 + 1} KB" + (f", script: {', '.join(scripts[:5])}" if scripts else "")]
        if self.replaces:
            rows.append("sostituisce la versione già installata")
        rows += [f"[{lv}] {f}: {m}" for lv, f, m in self.findings]
        return rows


# ---------------------------------------------------------------------- utilità
def strip_invisible(text: str) -> str:
    return _INVISIBLE.sub("", text or "")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def frontmatter(text: str) -> dict[str, str]:
    """Campi di primo livello del frontmatter (name, description, allowed-tools…): basta questo, niente YAML completo."""
    m = re.match(r"\A---\r?\n(.*?)\r?\n---\s*(\r?\n|\Z)", text, re.S)
    if not m:
        return {}
    out: dict[str, str] = {}
    key = ""
    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if km:
            key = km.group(1).lower()
            out[key] = km.group(2).strip()
        elif key and line[:1] in (" ", "\t"):
            out[key] = (out[key] + " " + line.strip()).strip()
    for k, v in out.items():
        out[k] = v.strip(">|").strip().strip("\"'")
    return out


def scan_text(rel: str, text: str) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    if _INVISIBLE.search(text):
        found.append(("alto", rel, "caratteri invisibili o di direzione del testo (possibili istruzioni nascoste)"))
    flat = unicodedata.normalize("NFKC", text)
    seen: set[str] = set()
    for rx, msg in _HIGH_RE:
        if rx.search(flat) and msg not in seen:
            seen.add(msg)
            found.append(("alto", rel, msg))
    for rx, msg in _MEDIUM_RE:
        if rx.search(flat) and msg not in seen:
            seen.add(msg)
            found.append(("medio", rel, msg))
    return found


# ---------------------------------------------------------------------- fonte
def parse_source(src: str) -> tuple[str, Any]:
    """('local', Path) oppure ('git', (url_repo, rif o '', sottocartella o ''))."""
    s = (src or "").strip()
    if not s:
        raise SkillImportError("manca la fonte: una cartella o un indirizzo https di github.com / gitlab.com / codeberg.org")
    m = re.match(r"^(github|gitlab|codeberg):([^@\s]+?)(?:@([^\s]+))?$", s)
    if m:
        host = {"github": "github.com", "gitlab": "gitlab.com", "codeberg": "codeberg.org"}[m.group(1)]
        parts = [p for p in m.group(2).split("/") if p]
        ref = m.group(3) or ""
        if len(parts) < 2:
            raise SkillImportError("forma: github:PROPRIETARIO/REPO/percorso[@RIF]")
        return "git", _git_target(host, parts[0], parts[1], ref, parts[2:])
    if re.match(r"^[a-z][a-z0-9+.-]*://", s, re.I) or s.startswith("git@"):
        m = re.match(r"^https://([^/@:\s]+)/(.+)$", s)
        if not m or m.group(1).lower() not in HOSTS:
            raise SkillImportError("solo indirizzi https di " + ", ".join(HOSTS) + " (niente http, ssh, file://, credenziali)")
        parts = [p for p in m.group(2).split("?")[0].split("#")[0].split("/") if p]
        if len(parts) < 2:
            raise SkillImportError("indirizzo incompleto: serve PROPRIETARIO/REPO")
        owner, repo, rest = parts[0], parts[1].removesuffix(".git"), parts[2:]
        if rest[:1] == ["-"]:          # gitlab: /-/tree/RIF/...
            rest = rest[1:]
        ref = ""
        if rest[:1] in (["tree"], ["blob"]) and len(rest) >= 2:
            ref, rest = rest[1], rest[2:]
            if rest and rest[-1] == "SKILL.md":
                rest = rest[:-1]
        elif rest:
            raise SkillImportError("indirizzo non riconosciuto: usa …/tree/RIF/percorso della skill")
        return "git", _git_target(m.group(1).lower(), owner, repo, ref, rest)
    p = Path(s).expanduser()
    if not p.is_dir():
        raise SkillImportError(f"cartella inesistente: {p}")
    return "local", p.resolve()


def _git_target(host: str, owner: str, repo: str, ref: str, sub: list[str]) -> tuple[str, str, str]:
    for seg in [owner, repo, *sub]:
        if not _SEG.match(seg) or seg in (".", "..") or seg.startswith("."):
            raise SkillImportError(f"parte dell'indirizzo non valida: {seg!r}")
    if ref and (not _REF.match(ref) or ".." in ref or ref.startswith("-")):
        raise SkillImportError(f"riferimento non valido: {ref!r}")
    return f"https://{host}/{owner}/{repo}.git", ref, "/".join(sub)


def _git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_ASKPASS": "true", "SSH_ASKPASS": "true", "GIT_LFS_SKIP_SMUDGE": "1", "LC_ALL": "C"})
    return env


def _git(cwd: Path, *args: str) -> str:
    base = ["git", "-c", "protocol.allow=never", "-c", "protocol.https.allow=always", "-c", "core.hooksPath=" + os.devnull,
            "-c", "core.symlinks=false", "-c", "credential.helper=", "-c", "submodule.recurse=false",
            "-c", "http.followRedirects=false"]
    try:
        r = subprocess.run(base + list(args), cwd=cwd, env=_git_env(), capture_output=True, text=True,
                           timeout=FETCH_TIMEOUT, stdin=subprocess.DEVNULL)
    except FileNotFoundError as e:
        raise SkillImportError("git non è installato") from e
    except subprocess.TimeoutExpired as e:
        raise SkillImportError(f"download troppo lento (oltre {FETCH_TIMEOUT:.0f}s)") from e
    if r.returncode != 0:
        raise SkillImportError("git: " + (r.stderr.strip().splitlines() or ["errore"])[-1][:200])
    return r.stdout


def fetch_git(url: str, ref: str, sub: str, work: Path) -> tuple[Path, str]:
    """Scarica solo la cartella `sub` del commit indicato. Ritorna (cartella, commit)."""
    _git(work, "init", "-q")
    _git(work, "fetch", "-q", "--depth", "1", "--no-tags", "--filter=blob:none", url, ref or "HEAD")
    commit = _git(work, "rev-parse", "FETCH_HEAD").strip()
    tree = _git(work, "ls-tree", "-r", "-z", "--full-tree", commit, *([sub] if sub else []))
    entries = [e for e in tree.split("\0") if e]
    if not entries:
        raise SkillImportError(f"percorso non trovato nel repository: {sub or '/'}")
    prefix = (sub + "/") if sub else ""
    if not any(e.split("\t", 1)[1] == prefix + "SKILL.md" for e in entries):
        found = sorted({e.split("\t", 1)[1].rsplit("/", 1)[0] for e in entries if e.endswith("/SKILL.md")})[:15]
        hint = ("; skill trovate: " + ", ".join(found)) if found else ""
        raise SkillImportError(f"in «{sub or '/'}» non c'è un SKILL.md: indica la cartella di UNA skill{hint}")
    for e in entries:
        mode, path = e.split(" ", 1)[0], e.split("\t", 1)[1]
        if mode == "120000":
            raise SkillImportError(f"contiene un link simbolico: {path}")
        if mode == "160000":
            raise SkillImportError(f"contiene un sottomodulo: {path}")
    if sub:
        _git(work, "sparse-checkout", "set", "--no-cone", "/" + sub + "/")
    _git(work, "checkout", "-q", commit)
    return (work / sub) if sub else work, commit


# ---------------------------------------------------------------------- lettura e controlli
def _collect(folder: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    total = 0
    for dirpath, dirnames, filenames in os.walk(folder, followlinks=False):
        d = Path(dirpath)
        for dn in list(dirnames):
            if (d / dn).is_symlink():
                raise SkillImportError(f"contiene un link simbolico: {(d / dn).relative_to(folder)}")
            if dn == ".git" and d == folder:
                dirnames.remove(dn)
            elif dn.startswith("."):
                raise SkillImportError(f"contiene una cartella nascosta: {(d / dn).relative_to(folder)}")
        for fn in filenames:
            f = d / fn
            rel = f.relative_to(folder).as_posix()
            if f.is_symlink():
                raise SkillImportError(f"contiene un link simbolico: {rel}")
            if fn.startswith(".") or not f.is_file():
                raise SkillImportError(f"file nascosto o speciale: {rel}")
            if f.suffix.lower() not in TEXT_EXT and fn not in ("LICENSE", "README", "NOTICE"):
                raise SkillImportError(f"tipo di file non ammesso (solo testo): {rel}")
            if not all(_SEG.match(p) for p in rel.split("/")):
                raise SkillImportError(f"nome di file non ammesso: {rel!r}")
            data = f.read_bytes()
            if len(data) > MAX_FILE:
                raise SkillImportError(f"file troppo grande ({len(data) // 1024} KB, massimo {MAX_FILE // 1024}): {rel}")
            if b"\0" in data:
                raise SkillImportError(f"file binario: {rel}")
            try:
                data.decode("utf-8")
            except UnicodeDecodeError as e:
                raise SkillImportError(f"file non in UTF-8: {rel}") from e
            total += len(data)
            files[rel] = data
            if len(files) > MAX_FILES or total > MAX_TOTAL:
                raise SkillImportError(f"skill troppo grande (massimo {MAX_FILES} file e {MAX_TOTAL // 1024} KB)")
    return files


def check(files: dict[str, bytes], folder_name: str = "") -> tuple[str, str, list[tuple[str, str, str]]]:
    """Valida il formato e controlla il testo. Ritorna (nome, descrizione, reperti)."""
    if "SKILL.md" not in files:
        raise SkillImportError("manca SKILL.md nella cartella indicata")
    meta = frontmatter(files["SKILL.md"].decode("utf-8"))
    name, desc = meta.get("name", ""), " ".join(meta.get("description", "").split())
    if not name:
        raise SkillImportError("SKILL.md senza «name:» nel frontmatter (formato Agent Skills)")
    if len(name) > 64 or not NAME_RE.match(name):
        raise SkillImportError(f"nome non valido «{name[:70]}»: minuscole, cifre e trattini, massimo 64 caratteri")
    if not desc or len(desc) > 1024:
        raise SkillImportError("«description:» mancante o più lunga di 1024 caratteri")
    findings: list[tuple[str, str, str]] = []
    if folder_name and folder_name != name:
        findings.append(("info", "SKILL.md", f"la cartella si chiama «{folder_name}»: verrà installata come «{name}»"))
    if "allowed-tools" in meta:
        findings.append(("info", "SKILL.md", "chiede allowed-tools: IGNORATO (una skill non concede mai permessi in V.A.B.S)"))
    for rel, data in sorted(files.items()):
        findings += scan_text(rel, data.decode("utf-8"))
    scripts = sorted(r for r in files if Path(r).suffix in SCRIPT_EXT)
    if scripts:
        findings.append(("medio", ", ".join(scripts[:4]) + (f" e altri {len(scripts) - 4}" if len(scripts) > 4 else ""),
                         f"{len(scripts)} script: non diventano eseguibili; Claude deve chiederti Sì/No prima di lanciarli"))
    order = {"alto": 0, "medio": 1, "info": 2}
    return name, desc, sorted(findings, key=lambda f: order.get(f[0], 3))


# ---------------------------------------------------------------------- manifesto
def load_manifest(root: Path | str | None) -> dict[str, Any]:
    if not root:
        return {}
    try:
        data = json.loads((Path(root) / MANIFEST).read_text(encoding="utf-8"))
        return dict(data.get("skills") or {}) if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_manifest(root: Path, skills: dict[str, Any]) -> None:
    tmp = root / (MANIFEST + ".tmp")
    tmp.write_text(json.dumps({"versione": 1, "skills": skills}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, root / MANIFEST)


def verify_folder(folder: Path, entry: dict[str, Any]) -> str:
    """'' se la cartella corrisponde al manifesto, altrimenti il motivo."""
    want = dict(entry.get("files") or {})
    if not want or not folder.is_dir() or folder.is_symlink():
        return "cartella o impronte mancanti"
    try:
        got = _collect(folder)
    except (SkillImportError, OSError) as e:
        return str(e)
    if set(got) != set(want):
        diff = sorted(set(got) ^ set(want))
        return "file aggiunti o tolti dopo l'installazione: " + ", ".join(diff[:5])
    for rel, data in got.items():
        if sha(data) != want[rel]:
            return f"file modificato dopo l'installazione: {rel}"
    return ""


# ---------------------------------------------------------------------- operazioni
def prepare(source: str, root: Path | str, taken: set[str] | frozenset[str] = frozenset()) -> Plan:
    """Scarica (se serve) e controlla, senza scrivere nulla in `root`. `taken` = nomi di skill proprie già presenti."""
    kind, target = parse_source(source)
    with tempfile.TemporaryDirectory(prefix="vabs-skill-") as tmp:
        if kind == "git":
            url, ref, sub = target
            folder, commit = fetch_git(url, ref, sub, Path(tmp))
            origin = url.removesuffix(".git") + f"/tree/{ref or commit}" + (f"/{sub}" if sub else "")
        else:
            folder, commit, origin = target, "", str(target)
        files = _collect(folder)
        name, desc, findings = check(files, folder.name if (kind == "local" or target[2]) else "")
    if name in taken:
        raise SkillImportError(f"esiste già una skill tua chiamata «{name}»: quella di terzi non può sostituirla")
    replaces = name in load_manifest(root)
    return Plan(name, desc, origin, commit, files, findings, replaces)


def commit(plan: Plan, root: Path | str) -> Path:
    """Scrive la skill controllata (atomico: cartella temporanea → rinomina) e aggiorna il manifesto."""
    if plan.blocked:
        raise SkillImportError("installazione rifiutata: " + "; ".join(f"{f}: {m}" for _, f, m in plan.blocked[:3]))
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    dest = root / plan.name
    stage = Path(tempfile.mkdtemp(prefix=".nuova-", dir=root))
    try:
        for rel, data in plan.files.items():
            f = stage / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
            os.chmod(f, 0o644)
        old = None
        if dest.exists() or dest.is_symlink():
            old = root / f".vecchia-{plan.name}-{int(time.time())}"
            os.replace(dest, old)
        os.replace(stage, dest)
        if old is not None:
            shutil.rmtree(old, ignore_errors=True) if not old.is_symlink() else old.unlink()
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
    skills = load_manifest(root)
    skills[plan.name] = {"fonte": plan.origin, "commit": plan.commit, "installata": time.strftime("%Y-%m-%d %H:%M"),
                         "files": {rel: sha(d) for rel, d in plan.files.items()},
                         "avvisi": [f"[{lv}] {f}: {m}" for lv, f, m in plan.findings]}
    _save_manifest(root, skills)
    return dest


def remove(name: str, root: Path | str) -> bool:
    root = Path(root)
    skills = load_manifest(root)
    if name not in skills or not NAME_RE.match(name):
        return False
    dest = root / name
    if dest.is_symlink():
        dest.unlink()
    elif dest.is_dir() and dest.resolve().parent == root.resolve():
        shutil.rmtree(dest)
    del skills[name]
    _save_manifest(root, skills)
    return True


def listing(root: Path | str) -> list[str]:
    root = Path(root)
    skills = load_manifest(root)
    if not skills:
        return []
    rows = []
    for name, e in sorted(skills.items()):
        bad = verify_folder(root / name, e)
        state = "✓ integra" if not bad else f"✗ DISATTIVATA ({bad})"
        rows.append(f"{name} — {state} · {e.get('fonte', '?')}" + (f" @ {str(e.get('commit'))[:12]}" if e.get("commit") else "")
                    + f" · installata {e.get('installata', '?')}")
    return rows
