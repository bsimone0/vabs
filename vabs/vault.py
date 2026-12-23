"""
vabs/vault.py — Vault locale: chiavi API cifrate con una password, decifrate solo in RAM.

  ./vabs.sh --vault-create ~/.local/share/vabs/chiavi.vault   (cifra il .env del progetto: lo lanci TU)
  ./vabs.sh --vault ~/.local/share/vabs/chiavi.vault          (chiede la password, chiavi solo in RAM)

Formato: MAGIC | salt(16) | nonce(12) | AES-256-GCM(testo del .env), chiave derivata dalla password con scrypt
(n=2^15, r=8, p=1). GCM autentica i dati: password sbagliata o file manomesso = errore, mai chiavi sbagliate.
Le chiavi decifrate finiscono solo in os.environ del processo V.A.B.S (il sanitizer le oscura come quelle del .env).
"""
from __future__ import annotations

import io
import os
from pathlib import Path

from .devices import write_private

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


DPAPI_MAGIC = b"VABSDPAPI1\n"   # Windows, chiavi legate all'utente (dpapi.py), senza password


def is_dpapi(vault_path: Path | str) -> bool:
    try:
        with open(vault_path, "rb") as f:
            return f.read(len(DPAPI_MAGIC)) == DPAPI_MAGIC
    except OSError:
        return False


def encrypt(data: bytes, password: str | None) -> bytes:
    """password None = DPAPI (solo Windows)."""
    if password is None:
        from . import dpapi
        try:
            return DPAPI_MAGIC + dpapi.protect(data)
        except dpapi.DpapiError as e:
            raise VaultError(str(e)) from None
    if len(password) < 8:
        raise VaultError("password troppo corta (minimo 8 caratteri)")
    salt, nonce = os.urandom(16), os.urandom(12)
    return MAGIC + salt + nonce + _aes()(_key(password, salt)).encrypt(nonce, data, MAGIC)


def decrypt(blob: bytes, password: str | None) -> bytes:
    if blob.startswith(DPAPI_MAGIC):
        from . import dpapi
        try:
            return dpapi.unprotect(blob[len(DPAPI_MAGIC):])
        except dpapi.DpapiError as e:
            raise VaultError(str(e)) from None
    if password is None:
        raise VaultError("questo vault vuole la password")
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


TOKEN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"     # vecchi vault: token di `claude setup-token`, NON più usato né copiato


def extra_lines(extra: dict[str, str] | None) -> str:
    """Righe .env aggiunte al contenuto cifrato (valori tra apici singoli: il JSON resta intatto)."""
    out = []
    for k, v in (extra or {}).items():
        if v and "'" not in v and "\n" not in v:
            out.append(f"{k}='{v}'")
    return ("\n" + "\n".join(out) + "\n") if out else ""


def create(env_path: Path | str, out_path: Path | str, password: str | None, extra: dict[str, str] | None = None) -> int:
    """Cifra il .env (+ extra) in out_path. Restituisce il numero di variabili (mai i valori)."""
    text = Path(env_path).read_text(encoding="utf-8")
    text = "\n".join(l for l in text.splitlines() if l.split("=", 1)[0].strip().removeprefix("export ").strip() != TOKEN_ENV)
    extra = {k: v for k, v in (extra or {}).items() if k != TOKEN_ENV}
    if extra:
        keep = {k: v for k, v in extra.items() if v}
        text = "\n".join(l for l in text.splitlines() if l.split("=", 1)[0].strip().removeprefix("export ").strip() not in keep)
        text += extra_lines(keep)
    n = len(parse_env(text))
    if n == 0:
        raise VaultError(f"{env_path} non contiene variabili")
    out = Path(out_path)
    if not out.parent.is_dir():
        if not out.parent.parent.is_dir():
            raise VaultError(f"la cartella {out.parent.parent} non esiste")
        out.parent.mkdir()
    write_private(out, encrypt(text.encode("utf-8"), password))
    return n


def load_into_environ(vault_path: Path | str, password: str | None, override: bool = True) -> list[str]:
    """Decifra e mette le variabili in os.environ. Restituisce i NOMI caricati."""
    values = parse_env(decrypt(Path(vault_path).read_bytes(), password).decode("utf-8"))
    if values.pop(TOKEN_ENV, None) is not None:   # vecchio token: resta nel file finché l'utente non lo elimina, mai usato
        print(OLD_TOKEN_MSG.format(vault_path))
    for k, v in values.items():
        if override or k not in os.environ:
            os.environ[k] = v
    return sorted(values)


def cli_create(env_path: Path, out_path: Path, use_dpapi: bool = False) -> int:
    """`--vault-create FILE`: cifra le chiavi del .env in un vault locale. Il token di Claude NON entra mai nel vault:
    Claude si usa col login fatto dentro `claude` (flusso ufficiale di Anthropic) o con ANTHROPIC_API_KEY."""
    import getpass
    if not env_path.is_file():
        print(f"✗ {env_path} non esiste")
        return 2
    pw: str | None = None
    if use_dpapi:   # Windows, nessuna password: le apre solo il tuo utente su questo PC
        from . import dpapi
        if not dpapi.available():
            print("✗ --dpapi esiste solo su Windows: qui il vault usa una password")
            return 2
    else:
        pw = getpass.getpass("Password per le chiavi (min 8 caratteri): ")
        if pw != getpass.getpass("Ripeti la password: "):
            print("✗ le password non coincidono")
            return 2
    try:
        n = create(env_path, out_path, pw)
    except VaultError as e:
        print(f"✗ {e}")
        return 2
    except OSError as e:
        print(f"✗ non riesco a scrivere {out_path}: {e.strerror or e}")
        return 2
    if use_dpapi:
        print(f"✓ {n} variabili cifrate in {out_path} con DPAPI (le apre solo il tuo utente Windows su questo PC)")
    else:
        print(f"✓ {n} variabili cifrate in {out_path} (senza password sono illeggibili; se la dimentichi rifai questo comando)")
    return 0


def _ask(vault_path: Path) -> str | None:
    import getpass
    return None if is_dpapi(vault_path) else getpass.getpass(f"Password delle chiavi ({vault_path.name}): ")


def _read_values(vault_path: Path, password: str | None) -> dict[str, str]:
    return parse_env(decrypt(Path(vault_path).read_bytes(), password).decode("utf-8"))


def has_old_token(vault_path: Path, password: str | None) -> bool:
    return TOKEN_ENV in _read_values(vault_path, password)


def forget_token(vault_path: Path, password: str | None) -> bool:
    """Toglie dal vault un vecchio token di Claude (le altre chiavi restano). True se c'era. Mai il valore a video."""
    from dotenv.parser import parse_stream
    out = Path(vault_path)
    old = decrypt(out.read_bytes(), password).decode("utf-8")
    values = parse_env(old)
    if TOKEN_ENV not in values:
        return False
    # si tolgono solo le righe del token; il resto resta identico (riscriverlo tra apici perdeva chi ha apostrofi)
    text = "".join(b.original.string for b in parse_stream(io.StringIO(old)) if b.key != TOKEN_ENV)
    if parse_env(text) != {k: v for k, v in values.items() if k != TOKEN_ENV}:
        raise VaultError("non riesco a togliere solo il token: vault lasciato com'era (rifallo con --vault-create)")
    write_private(out, encrypt(text.encode("utf-8"), password))
    return True


def cli_check(vault_path: Path) -> int:
    """`--vault-check FILE`: sblocca (password) e dice quali chiavi ci sono. Nessun valore stampato."""
    try:
        pw = _ask(vault_path)
        values = _read_values(vault_path, pw)
    except (EOFError, KeyboardInterrupt):
        return 2
    except (OSError, VaultError) as e:
        print(f"✗ {e}")
        return 2
    print(f"✓ vault aperto: {len(values)} variabili ({', '.join(sorted(values))})")
    if TOKEN_ENV in values:
        print(OLD_TOKEN_MSG.format(vault_path))
        return 1
    return 0


def cli_forget_token(vault_path: Path) -> int:
    """`--vault-forget-token FILE`: elimina il vecchio token di Claude, con conferma. Le altre chiavi restano."""
    try:
        pw = _ask(vault_path)
        if not has_old_token(vault_path, pw):
            print("✓ nel vault non c'è nessun token di Claude: niente da fare")
            return 0
        if input("Eliminare il vecchio token di Claude da questo vault? [s/N] ").strip().lower() not in ("s", "si", "sì", "y", "yes"):
            print("annullato: il token resta nel vault (V.A.B.S comunque non lo usa)")
            return 1
        forget_token(vault_path, pw)
    except (EOFError, KeyboardInterrupt):
        return 2
    except (OSError, VaultError) as e:
        print(f"✗ {e}")
        return 2
    print("✓ token di Claude eliminato dal vault; le altre chiavi sono rimaste")
    return 0


OLD_TOKEN_MSG = ("! il vault contiene un vecchio token di Claude (da `claude setup-token`): V.A.B.S non lo usa più. "
                 "Per eliminarlo: ./vabs.sh --vault-forget-token {0}")


def unlock_interactive(vault_path: Path, tries: int = 3) -> list[str] | None:
    import getpass
    if is_dpapi(vault_path):
        try:
            return load_into_environ(vault_path, None)
        except (OSError, VaultError) as e:
            print(f"✗ {e}")
            return None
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


__all__ = ["VaultError", "encrypt", "decrypt", "create", "load_into_environ", "cli_create", "cli_check", "cli_forget_token", "forget_token", "has_old_token", "unlock_interactive", "TOKEN_ENV",
           "DPAPI_MAGIC", "is_dpapi"]
