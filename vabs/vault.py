"""
vabs/vault.py — Chiavi API cifrate con password, per la chiavetta portatile.

  ./vabs.sh --vault-create /media/…/vabs-usb/chiavi.vault     (cifra il .env del progetto: lo lanci TU)
  python start.py                                                  (sulla chiavetta: chiede la password, chiavi solo in RAM)

Formato: MAGIC | salt(16) | nonce(12) | AES-256-GCM(testo del .env), chiave derivata dalla password con scrypt
(n=2^15, r=8, p=1). GCM autentica i dati: password sbagliata o file manomesso = errore, mai chiavi sbagliate.
Le chiavi decifrate finiscono solo in os.environ del processo V.A.B.S (il sanitizer le oscura come quelle del .env).
"""
from __future__ import annotations

import io
import os
import re
from pathlib import Path

MAGIC = b"JVAULT1\n"
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1


class VaultError(Exception):
    pass


def _key(password: str, salt: bytes) -> bytes:
    import hashlib
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=64 * 2**20, dklen=32)


def _aes():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as e:  # pragma: no cover - dipende dall'installazione
        raise VaultError("manca il pacchetto 'cryptography' (.venv/bin/pip install --require-hashes --no-deps -r requirements.lock)") from e
    return AESGCM


def encrypt(data: bytes, password: str) -> bytes:
    if len(password) < 8:
        raise VaultError("password troppo corta (minimo 8 caratteri)")
    salt, nonce = os.urandom(16), os.urandom(12)
    return MAGIC + salt + nonce + _aes()(_key(password, salt)).encrypt(nonce, data, MAGIC)


def decrypt(blob: bytes, password: str) -> bytes:
    if not blob.startswith(MAGIC) or len(blob) < len(MAGIC) + 28 + 16:
        raise VaultError("non è un file di chiavi V.A.B.S")
    i = len(MAGIC)
    salt, nonce, ct = blob[i:i + 16], blob[i + 16:i + 28], blob[i + 28:]
    from cryptography.exceptions import InvalidTag
    try:
        return _aes()(_key(password, salt)).decrypt(nonce, ct, MAGIC)
    except InvalidTag:
        raise VaultError("password sbagliata (o file danneggiato)") from None


def parse_env(text: str) -> dict[str, str]:
    from dotenv import dotenv_values
    return {k: v for k, v in dotenv_values(stream=io.StringIO(text)).items() if k and v}


ATTEST_ENV = "VABS_FREE_ATTESTATIONS"   # conferme /free del PC, portate sulla chiavetta (niente /free confirm a ogni avvio)
TOKEN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"     # da `claude setup-token`: il cervello Claude sulla chiavetta, solo in RAM


def extra_lines(extra: dict[str, str] | None) -> str:
    """Righe .env aggiunte al contenuto cifrato (valori tra apici singoli: il JSON resta intatto)."""
    out = []
    for k, v in (extra or {}).items():
        if v and "'" not in v and "\n" not in v:
            out.append(f"{k}='{v}'")
    return ("\n" + "\n".join(out) + "\n") if out else ""


def create(env_path: Path | str, out_path: Path | str, password: str, extra: dict[str, str] | None = None) -> int:
    """Cifra il .env (+ extra) in out_path. Restituisce il numero di variabili (mai i valori)."""
    text = Path(env_path).read_text(encoding="utf-8")
    if extra:
        keep = {k: v for k, v in extra.items() if v}
        text = "\n".join(l for l in text.splitlines() if l.split("=", 1)[0].strip().removeprefix("export ").strip() not in keep)
        text += extra_lines(keep)
    n = len(parse_env(text))
    if n == 0:
        raise VaultError(f"{env_path} non contiene variabili")
    out = Path(out_path)
    if not out.parent.is_dir():
        if not out.parent.parent.is_dir():   # es. /media/utente/CHIAVETTA assente = chiavetta non montata
            raise VaultError(f"la cartella {out.parent.parent} non esiste: la chiavetta è montata? (udisksctl mount -b /dev/sdX)")
        out.parent.mkdir()
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_bytes(encrypt(text.encode("utf-8"), password))
    os.replace(tmp, out)
    return n


def load_into_environ(vault_path: Path | str, password: str, override: bool = True) -> list[str]:
    """Decifra e mette le variabili in os.environ. Restituisce i NOMI caricati."""
    values = parse_env(decrypt(Path(vault_path).read_bytes(), password).decode("utf-8"))
    for k, v in values.items():
        if override or k not in os.environ:
            os.environ[k] = v
    return sorted(values)


def cli_create(env_path: Path, out_path: Path) -> int:
    import getpass
    if not env_path.is_file():
        print(f"✗ {env_path} non esiste")
        return 2
    pw = getpass.getpass("Password per le chiavi (min 8 caratteri): ")
    if pw != getpass.getpass("Ripeti la password: "):
        print("✗ le password non coincidono")
        return 2
    extra = portable_extras()
    try:
        tok = read_token()
    except (EOFError, KeyboardInterrupt):
        tok = ""
    if tok:
        if bad := token_problem(tok):
            print(f"✗ {bad}: non lo salvo")
            return 2
        print("  … provo il token con Claude (Haiku, una risposta di una parola)")
        ok, why = test_token(tok)
        if not ok:
            print(f"✗ token rifiutato da Claude ({why}): rifai `claude setup-token` e copialo INTERO")
            return 2
        extra[TOKEN_ENV] = tok
    try:
        n = create(env_path, out_path, pw, extra)
    except VaultError as e:
        print(f"✗ {e}")
        return 2
    except OSError as e:
        print(f"✗ non riesco a scrivere {out_path}: {e.strerror or e}")
        return 2
    if ATTEST_ENV in extra:
        print("  + conferme /free di questo PC (sulla chiavetta niente /free confirm)")
    print("  + token Claude (cervello sulla chiavetta)" if TOKEN_ENV in extra else
          "  ! senza token Claude: sulla chiavetta solo modelli gratuiti (o il claude già accesso del computer ospite)")
    print(f"✓ {n} variabili cifrate in {out_path} (senza password sono illeggibili; se la dimentichi rifai questo comando)")
    return 0


_TOKEN_RE = re.compile(r"sk-ant-oat\d\d-[A-Za-z0-9_-]+")
_NOISE_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z~]|[\s\u2500-\u257f]")   # escape del terminale, spazi/a capo, bordi │ ─ ╭


def clean_token(raw: str) -> str:
    """Il token come arriva incollato: tolti a capo, spazi, bordi dei riquadri e codici del terminale; se c'è testo
    intorno («Your token: …») si tiene solo sk-ant-oatNN-…. Se non c'è un token, resta il testo pulito (per l'errore)."""
    flat = _NOISE_RE.sub("", raw)
    m = _TOKEN_RE.search(flat)
    return m.group(0) if m else flat


def _read_hidden(prompt: str) -> str:
    """Una riga senza eco, SENZA svuotare ciò che il terminale ha già in coda (getpass usa TCSAFLUSH: incollando
    il token su due righe la seconda andava persa → token di 79 caratteri nel vault, collaudo M3)."""
    import sys
    print(prompt, end="", flush=True)
    if not sys.stdin.isatty():
        line = sys.stdin.readline()
    else:
        import termios
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        new = termios.tcgetattr(fd)
        new[3] &= ~termios.ECHO
        try:
            termios.tcsetattr(fd, termios.TCSANOW, new)
            line = sys.stdin.readline()
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, old)
            print()
    if not line:
        raise EOFError
    return line


def read_token() -> str:
    """Token di `claude setup-token`, anche incollato su più righe: finché è a metà chiede il seguito (max 4 righe)."""
    raw = _read_hidden("Token Claude per la chiavetta (da `claude setup-token`, anche su due righe; Invio = salta): ")
    tok = clean_token(raw)
    for _ in range(3):
        if not (tok.startswith("sk-ant-oat") and len(tok) < 90):
            break
        more = _read_hidden(f"  … token a metà ({len(tok)} caratteri): incolla la riga che segue (Invio = finito): ")
        if not more.strip():
            break
        raw += more
        tok = clean_token(raw)
    return tok


def token_problem(tok: str) -> str:
    """Controllo di forma del token di `claude setup-token` (sk-ant-oat01-…, ~100 caratteri); "" = forma giusta."""
    if not _TOKEN_RE.fullmatch(tok):
        odd = sorted({c for c in tok if not (c.isascii() and (c.isalnum() or c in "-_"))})
        why = f"caratteri estranei {''.join(odd)!r}" if odd else (
            "non inizia con sk-ant-oat" if not tok.startswith("sk-ant-oat") else "forma non riconosciuta")
        return f"il token di `claude setup-token` ha la forma sk-ant-oat01-… ({why}, {len(tok)} caratteri)"
    if len(tok) < 90:
        return f"token troppo corto ({len(tok)} caratteri): probabilmente copiato a metà (va a capo nel terminale)"
    return ""


def test_token(tok: str, timeout: float = 90) -> tuple[bool, str]:
    """Prova vera del token: `claude -p` con Haiku, senza strumenti, in una cartella di configurazione VUOTA
    (così non usa l'accesso di questo PC). Il token passa solo nell'ambiente del processo, mai in argomenti o file."""
    import subprocess, tempfile
    from .escalate import find_claude
    exe = find_claude()
    if not exe:
        return False, "programma claude non trovato"
    with tempfile.TemporaryDirectory(prefix="vabs-tok-") as cfg:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_"))}
        env.update({TOKEN_ENV: tok, "CLAUDE_CONFIG_DIR": cfg})
        try:
            r = subprocess.run([exe, "-p", "Rispondi solo: ok", "--model", "haiku", "--tools", ""], env=env, cwd=cfg,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, f"nessuna risposta in {timeout:.0f} s"
        except OSError as e:
            return False, str(e)
    out = (r.stdout + r.stderr).strip()
    if r.returncode == 0 and out and "401" not in out:
        return True, "ok"
    return False, (out.replace(tok, "***").splitlines() or [f"codice {r.returncode}"])[-1][:200]


def cli_check(vault_path: Path) -> int:
    """`--vault-check FILE`: sblocca (password), dice quali chiavi ci sono e prova il token Claude. Nessun valore stampato."""
    import getpass
    try:
        pw = getpass.getpass(f"Password delle chiavi ({vault_path.name}): ")
        values = parse_env(decrypt(vault_path.read_bytes(), pw).decode("utf-8"))
    except (EOFError, KeyboardInterrupt):
        return 2
    except (OSError, VaultError) as e:
        print(f"✗ {e}")
        return 2
    print(f"✓ vault aperto: {len(values)} variabili ({', '.join(sorted(values))})")
    tok = values.get(TOKEN_ENV, "")
    if not tok:
        print("! nessun token Claude: sulla chiavetta solo modelli gratuiti")
        return 1
    if bad := token_problem(tok):
        print(f"✗ token Claude: {bad}")
        return 1
    print(f"  token Claude: forma giusta ({len(tok)} caratteri); lo provo con Haiku…")
    ok, why = test_token(tok)
    print("✓ token Claude VALIDO" if ok else f"✗ token Claude RIFIUTATO: {why}\n  rifai `claude setup-token`, poi --vault-create")
    return 0 if ok else 1


def portable_extras() -> dict[str, str]:
    """Conferme /free (free_attestations.json) di questo PC, in forma compatta."""
    import json
    from .config import data_dir
    try:
        d = json.loads((data_dir() / "free_attestations.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {ATTEST_ENV: json.dumps(d, separators=(",", ":"))} if isinstance(d, dict) and d else {}


def unlock_interactive(vault_path: Path, tries: int = 3) -> list[str] | None:
    import getpass
    for _ in range(tries):
        try:
            pw = getpass.getpass(f"Password delle chiavi ({vault_path.name}): ")
        except (EOFError, KeyboardInterrupt):
            return None
        try:
            return load_into_environ(vault_path, pw)
        except VaultError as e:
            print(f"✗ {e}")
    return None


__all__ = ["VaultError", "encrypt", "decrypt", "create", "load_into_environ", "cli_create", "cli_check", "token_problem", "test_token", "clean_token", "read_token", "unlock_interactive", "portable_extras", "ATTEST_ENV", "TOKEN_ENV"]
