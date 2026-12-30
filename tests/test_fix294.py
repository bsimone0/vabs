"""fix294 — I valori noti (.env) si riconoscono anche trasformati: base64, base32, esadecimale, rovesciati, codifica URL, spezzati su più
righe, viste di od/hexdump/xxd; e i valori dei file letti con `find -exec`, `xargs` o una variabile. La docstring di «class TokenStore:»
non è un segreto. Solo valori finti."""
from __future__ import annotations

import asyncio
import base64
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
__import__("tests")  # noqa: E402  (cartella temporanea dei test)
from vabs import sandbox  # noqa: E402
from vabs.agentignore import AgentIgnore  # noqa: E402
from vabs.sanitizer import _MARK, Sanitizer, is_distinctive  # noqa: E402
from vabs.tools import ToolBox  # noqa: E402

LUNGA = "vZq8rT2" + "Lm9Kw7xYp3NbH5d0FgWe4RtUs6Ij"          # come una chiave API
STRANA = "p@ss/W0rd+Zq=8r&T2?" + "é#x"                      # come una password
CORTA = "Kx7#" + "pQ2z"                                    # 8 caratteri: il minimo
FINTI = (LUNGA, STRANA, CORTA)


def _san(*v: str) -> Sanitizer:
    return Sanitizer(env_files=(), extra_secrets=v or FINTI)


def _via(testo: str, resti: tuple[str, ...], san: Sanitizer | None = None) -> str:
    """Oscurato, niente resti, stesso numero di righe, e il ripristino ridà il testo di prima."""
    san = san or _san()
    out = san.redact(testo)
    assert _MARK in out, ("non visto", testo[:300])
    for r in resti:
        assert r not in out, ("resta", r, out[:400])
    assert out.count("\n") == testo.count("\n"), out[:400]
    assert san.restore(out) == testo, (testo[:300], san.restore(out)[:300])
    return out


def _pezzi(s: str, n: int = 7) -> tuple[str, ...]:
    return tuple(s[i:i + n] for i in range(3, len(s) - n - 2, n))


def _b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode()


def _a_capo(s: str, n: int, fine: str = "\n") -> str:
    return fine.join(s[i:i + n] for i in range(0, len(s), n)) + fine


def _dump(dati: bytes, stile: str) -> str:
    """Le viste di xxd, hexdump e od, scritte qui: su Windows e Mac i comandi mancano o cambiano."""
    out = []
    for i in range(0, len(dati), 16):
        r = dati[i:i + 16]
        asc = "".join(chr(c) if 32 <= c < 127 else "." for c in r)
        due = [r[j:j + 2] for j in range(0, len(r), 2)]
        out.append({"xxd": f"{i:08x}: {' '.join(x.hex() for x in due):<39}  {asc}",
                    "hexdump -C": f"{i:08x}  {r[:8].hex(' '):<23}  {r[8:].hex(' '):<23}  |{asc}|",
                    "hexdump": f"{i:07x} " + " ".join(f"{int.from_bytes(x, 'little'):04x}" for x in due),
                    "od": f"{i:07o} " + " ".join(f"{int.from_bytes(x, 'little'):06o}" for x in due),
                    "od -b": f"{i:07o} " + " ".join(f"{c:03o}" for c in r),
                    "od -tx1z": f"{i:07o} {r.hex(' '):<47}  >{asc}<",
                    "od -An -tx1": " " + r.hex(" "),
                    "od -An -tx2": " " + " ".join(f"{int.from_bytes(x, 'little'):04x}" for x in due),
                    "od -tx8": f"{i:07o} " + " ".join(f"{int.from_bytes(r[j:j + 8], 'little'):016x}" for j in range(0, len(r), 8)),
                    "od -c": f"{i:07o} " + " ".join(f"{chr(c) if 32 <= c < 127 else f'{c:03o}':>3}" for c in r)}[stile])
    return "\n".join(out) + "\n"


def test_base64_ogni_allineamento():
    for v in FINTI:
        for prima in ("", "a", "KEY=", "CHIAVE_X=", "zz\n"):
            for dopo in ("", "\n", "\nALTRO=1\n"):
                cod = base64.b64encode((prima + v + dopo).encode()).decode()
                url = base64.urlsafe_b64encode((prima + v + dopo).encode()).decode()
                for t in (cod, cod.rstrip("="), url, url.rstrip("="), f'"{cod}",', f"x={cod}\n"):
                    out = _via(t, _pezzi(base64.b64encode(v.encode()).decode()) if not len(prima) % 3 else ())
                    # niente del valore si decodifica più da ciò che resta
                    resto = out.split(_MARK)[0].strip('"').removeprefix("x=")
                    chiaro = base64.b64decode(resto.replace("-", "+").replace("_", "/")[: len(resto) // 4 * 4])
                    assert v.encode()[:2] not in chiaro, (v, prima, t, out)


def test_base64_e_base32_su_piu_righe():
    testo = "PRIMA=1\nCHIAVE=" + LUNGA + "\nALTRA='" + STRANA + "'\nDOPO=" + "x" * 90 + "\n"
    cod = _b64(testo)
    for n in (76, 64, 60, 20, 5, 1):
        for fine in ("\n", "\r\n"):
            _via(_a_capo(cod, n, fine), _pezzi(_b64(LUNGA)) if n == 76 else ())
    righe = _a_capo(cod, 76).splitlines()
    for forma in ("{:6d}\t{}", "{}:{}", "uscita.b64:{}:{}", "{}\t{}"):   # cat -n, grep -n, grep -rn, read_file
        out = _via("\n".join(forma.format(i, r) for i, r in enumerate(righe, 1)) + "\n", ())
        assert out.splitlines()[1].startswith(forma.format(2, "")), out   # i numeri di riga restano
    assert _via("@@ -0,0 +1,4 @@\n" + "".join("+" + r + "\n" for r in righe), ()).splitlines()[2][0] == "+"
    _via(json.dumps({"uscita": _a_capo(cod, 76)}), ())
    _via(_a_capo(base64.b32encode(testo.encode()).decode(), 76), ())
    for k in range(5):
        _via(base64.b32encode(("a" * k + LUNGA).encode()).decode(), ())


def test_rovesciati_e_spezzati():
    for v in FINTI:
        _via(f"{v[::-1]}\n", (v[::-1],))
        _via(f"KEY={v}\nx\n"[::-1], (v[::-1],))
    for n in (1, 4, 10, 16):
        _via(_a_capo("K=" + LUNGA, n), (LUNGA[:n],) if n > 9 else ())
    _via(" ".join(LUNGA), ())
    _via("\n".join(LUNGA[::-1]), ())
    out = _san().redact("\n".join("aXbX7aXcX8dXeXaX9f"))
    assert _MARK not in out
    assert _san("1 2 3 4 5 6").redact_coded("6 5 4 3 2 1") == "6 5 4 3 2 1"
    s = _san("ab7ab7" + "cdefgh1234")   # pezzi uguali: segnaposto diversi, non si deve capire che lo sono
    segni = s.redact(_a_capo("ab7ab7" + "cdefgh1234", 3)).split("\n")[:-1]
    assert len(set(segni)) == len(segni) == 6, segni


def test_esadecimale():
    for v in FINTI:
        h = v.encode().hex()
        for t in (h, h.upper(), _a_capo(h, 60), v.encode().hex(":"), v.encode().hex(" ").upper(), str([hex(c) for c in v.encode()]),
                  "{" + ", ".join(f"0x{c:02x}" for c in v.encode()) + "}", "".join(f"\\x{c:02x}" for c in v.encode()), "ff00" + h + "0a", str(list(v.encode()))):
            _via(t, (h, h.upper()))


def test_viste_dei_byte():
    for v in FINTI:
        for testa in range(0, 17, 3):
            dati = b"A" * testa + v.encode() + b"\nFINE=1\n"
            for stile in ("xxd", "hexdump -C", "hexdump", "od", "od -b", "od -tx1z", "od -An -tx1", "od -An -tx2", "od -tx8", "od -c"):
                if (stile == "od -tx8" and v != LUNGA) or (stile == "od -c" and v != LUNGA):
                    continue
                t = _dump(dati, stile)
                out = _via(t, ())
                for riga in t.splitlines():   # sparisce ogni riga che mostrava due byte del valore, anche nella colonna del testo
                    corpo = riga.split("|")[-2] if "|" in riga else riga.split(">")[-1] if ">" in riga else riga[51:] if stile == "xxd" else ""
                    if corpo and any(v[i:i + 4] in corpo for i in range(len(v) - 3)):
                        assert corpo not in out, (stile, riga, out)


def test_comandi_veri():
    d = Path(tempfile.mkdtemp())
    f = d / "a.env"
    f.write_bytes(f"UNO=1\nCHIAVE={LUNGA}\nPAROLA='{STRANA}'\n".encode())
    fatti = 0
    for c in (["base64", str(f)], ["base32", str(f)], ["rev", str(f)], ["od", str(f)], ["od", "-An", "-tx1", str(f)], ["od", "-c", str(f)], ["od", "-tx4", str(f)], ["od", "-tu1", str(f)],
              ["hexdump", str(f)], ["hexdump", "-C", str(f)], ["xxd", str(f)], ["xxd", "-p", str(f)], ["xxd", "-i", str(f)], ["openssl", "base64", "-in", str(f)]):
        if sys.platform != "linux" or not shutil.which(c[0]):
            continue
        r = subprocess.run(c, capture_output=True, timeout=20, env={**os.environ, "LC_ALL": "C.UTF-8"})
        if r.returncode == 0:
            _via(r.stdout.decode("utf-8", "replace"), ())
            fatti += 1
    print("      comandi veri provati:", fatti)


def test_codifica_url_e_fughe():
    q = urllib.parse.quote
    for v in (STRANA, CORTA, "a:b c/1"):
        tutto = "".join(f"%{c:02x}" for c in v.encode())
        for t in {q(v, safe=""), q(v), urllib.parse.quote_plus(v), q(v, safe="").lower() if v.islower() else q(v, safe=""), tutto, tutto.upper(), q(q(v, safe=""), safe="")}:
            if t != v:
                _via(f"https://esempio.it/?p={t}&x=1", (t,), _san(v))
    v = 'ab"cd\\ef/9'
    _via(json.dumps({"p": v}), (), _san(v))
    _via(json.dumps({"p": v}).replace("/", "\\/"), (), _san(v))
    _via(json.dumps(STRANA), ())
    _via("p\\@ss\\$8x", (), _san("p@ss$8x"))   # printf %q
    assert _san("a:b c/1").redact("x%61%3a%62%20%63%2f%31y").startswith("x" + _MARK)   # nemmeno mezzo «%61»
    _via("chiave=una+frase+lunga", (), _san("una frase lunga"))
    san = _san("abc123")
    assert san.redact_coded("zabc1234 %20") == "zabc1234 %20"   # in chiaro ci pensa il filtro di sempre


def test_testo_tagliato_accanto():
    for k in range(3):   # il carattere accanto è di più byte: niente errori, niente mezzi caratteri
        cod = base64.b64encode(b"a" * k + LUNGA.encode() + b"zzzz").decode()
        for n in range(k + 2 if k else 1):   # fin dove comincia il valore
            _via("…" + cod[n:-4] + "é€", ())
    san = _san()
    for t in ("\ud800" + _b64(LUNGA), "\0" + LUNGA[::-1] + "\0", "è" * 50):
        assert san.restore(san.redact(t)) == t


def test_niente_falsi_allarmi():
    comuni = ("true", "5432", "test12", "production", "localhost", "postgres", "Development", "20261230", "aaaaaaaa", "--------", "11112222", "enabled", "abcabcab")
    assert not any(is_distinctive(v) for v in comuni) and all(map(is_distinctive, FINTI)) and is_distinctive("correcthorsebattery")
    san = _san(*comuni)
    for v in comuni:
        if v in ("abcabcab",):
            continue
        for t in (_b64(v), v[::-1], v.encode().hex(), _dump(v.encode(), "xxd").split("  ")[0]):
            if t != v and not any(x in t for x in comuni if len(x) >= 5):
                assert san.redact_coded(t) == t, (v, t)
    r = random.Random(294)
    veri = _san(*("sk" + "".join(r.choices("abcdefghijklmnopqrstuvwxyzABCDEFGHJK0123456789", k=n)) for n in (8, 9, 10, 12, 20, 40, 40, 60)), *FINTI)
    for t in (_a_capo(base64.b64encode(r.randbytes(200_000)).decode(), 76), r.randbytes(100_000).hex(), _dump(r.randbytes(60_000), "xxd"), _dump(r.randbytes(60_000), "od"),
              *(p.read_text(encoding="utf-8") for p in sorted((ROOT / "vabs").glob("*.py")))):
        assert veri.redact_coded(t) == t, t[:80]


def test_un_utente_non_e_un_segreto():
    san = Sanitizer(env_files=())
    san.add_secret("utente-7x", "USER")
    assert san.redact_coded(_b64("utente-7x")) == _b64("utente-7x")


def test_dal_file_env():
    d = Path(tempfile.mkdtemp())
    (d / "finto").write_text(f"UNO=si\nCHIAVE={LUNGA}\nPAROLA='{STRANA}'\n", encoding="utf-8")
    san = Sanitizer(env_files=[d / "finto"])
    _via(_a_capo(_b64((d / "finto").read_text(encoding="utf-8")), 76), (), san)
    san.add_secret("nuova" + "8Kw7xYp3N", "KEY")   # aggiunta dopo: le forme si rifanno
    _via(_b64("nuova" + "8Kw7xYp3N"), (), san)
    f = _a_capo(_b64("x" * 40 + LUNGA + "y" * 40), 30)
    out = san.redact_file(f)
    assert out.count("\n") == f.count("\n") and san.restore(out) == f and _MARK in out
    m = san.redact_messages([{"role": "user", "content": f}, {"role": "assistant", "tool_calls": [{"function": {"name": "x", "arguments": json.dumps({"c": f})}}]}])
    assert _MARK in m[0]["content"] and _MARK in m[1]["tool_calls"][0]["function"]["arguments"]
    assert Sanitizer(env_files=[d / "finto"], enabled=False).redact(f) == f


def _box() -> tuple[ToolBox, Path]:
    d = Path(tempfile.mkdtemp())
    (d / "conf").mkdir()
    corpo = f"utente: anna\npassword: |\n  {LUNGA}\ndb_password: Zebra-Quokka-77\napi_token: changed\n"
    (d / "conf" / "creds.yml").write_text(corpo, encoding="utf-8")
    (d / "nota.txt").write_text("ciao\n", encoding="utf-8")

    async def si(*_a, **_k):
        return True

    return ToolBox(d, AgentIgnore(d), si, router=SimpleNamespace(san=Sanitizer(env_files=()))), d


def test_file_letti_senza_nominarli():
    for c in ("find . -name creds.yml -exec sed -n 3p {} \\;", "find . -name '*.yml' -exec sed -n 3p {} +", "find . -type f | xargs sed -n 3p", "f=conf/creds; sed -n 3p $f.yml",
              "d=conf; tail -3 ${d}/creds.yml", "for f in $(ls conf); do sed -n 3p conf/$f; done", "cd conf; for f in *; do sed -n 3p \"$f\"; done", "grep -rh -A1 password . | tail -1"):
        box, _ = _box()
        assert LUNGA not in box._hide_file_lines(c, f"  {LUNGA}\n"), c
        assert "Zebra" not in box._hide_file_lines(c, "Zebra-Quokka-77\n"), c
    box, _ = _box()
    assert box._hide_file_lines("for f in *; do echo $f; done", "3 files changed\n") == "3 files changed\n"   # parola comune, file solo supposto
    assert box._hide_file_lines("echo ciao", LUNGA) == LUNGA   # nessun file in gioco
    for c, u in (("base64 conf/creds.yml", _a_capo(_b64("db_password: Zebra-Quokka-77\n"), 20)), ("rev conf/creds.yml", "77-akkouQ-arbeZ :drowssap_bd\n"),
                 ("xxd conf/creds.yml", _dump(b"db_password: Zebra-Quokka-77\n", "xxd")), ("find . -name '*.yml' -exec xxd -p {} +", b"Zebra-Quokka-77".hex())):
        assert _MARK in box._hide_file_lines(c, u), (c, u)


def test_uscita_di_un_comando():
    if not sandbox.available():
        print("      saltato: qui la gabbia bubblewrap non c'è")
        return
    box, d = _box()
    box.router.san.add_secret(LUNGA, "KEY")
    (d / "dati.txt").write_text("x" * 100 + LUNGA + "\n", encoding="utf-8")
    chi = "$(echo ZGF0aS50eHQ= | base64 -d)"   # «dati.txt», senza nominarlo
    for c in ("base64 -i ", "rev ", "od -c ", "od -An -tx1 ") if sys.platform == "darwin" else ("base64 ", "rev ", "od -c ", "od -An -tx1 ", "base64 -w0 "):   # il base64 del Mac vuole -i
        r = asyncio.run(box._t_run_bash(c + chi))
        assert _MARK in r.text and "exit code 0" in r.text, (c, r.text)
        assert _b64("x" * 100 + LUNGA)[-30:-4] not in r.text.replace("\n", ""), (c, r.text)
    (d / "dati.txt").write_text(" ".join(f"{i} {LUNGA}" for i in range(400)), encoding="utf-8")
    for n in (40, 47, 60, 75):   # il taglio cade dentro il valore: si oscura prima
        box.output_tokens = n
        r = asyncio.run(box._t_run_bash("cat " + chi))
        assert "exit code 0" in r.text and not any(p in r.text for p in _pezzi(LUNGA)), r.text


Q3 = '"' * 3


def test_docstring_di_una_classe():
    san = Sanitizer(env_files=())
    for t in (f"class TokenStore:\n    {Q3}Deposito dei gettoni.{Q3}\n", f"class TokenStore:\n    {Q3}Deposito.\n\n    Altro.\n    {Q3}\n    x = 1\n", "class TokenStore:\n    '''Deposito'''\n",
              'class TokenStore:\r\n\r\n    "Deposito dei gettoni."\r\n', f"  class SecretBox:\n      {Q3}Tiene {{tutto}}{Q3}\n"):
        assert san.redact(t) == t, (t, san.redact(t))
    for t in ('password:\n  "Zq8rT2vLm9"\n', '{"class password":\n  "Zq8rT2vLm9"}', "sottoclass password:\n  'Zq8r T2vLm9'\n", 'class Token:\n    password = "Zq8rT2vLm9"\n',
              f"class TokenStore:\n    {Q3}Usa password=Zq8rT2vLm9 per entrare{Q3}\n", "class Token:\n    'Zq8rT2vLm9'\n"):
        assert "Zq8r" not in san.redact(t), (t, san.redact(t))


def test_veloce_su_1_MB():
    r = random.Random(1)
    san = _san(LUNGA, *("sk-" + "".join(r.choices("abcdefghijklmnopqrstuvwxyzABCDEFGHJK0123456789", k=45)) for _ in range(30)))
    parole = ["".join(r.choices("abcdefghijklmnopqrstuvwxyz", k=r.randint(2, 9))) for _ in range(3000)]
    prosa = "\n".join(" ".join(r.choices(parole, k=12)) for _ in range(17000))[:1_000_000]
    prove = {"prosa": prosa, "base64": _a_capo(base64.b64encode(r.randbytes(740_000)).decode(), 76), "xxd": _dump(r.randbytes(232_000), "xxd"), "od": _dump(r.randbytes(300_000), "od"),
             "spazi": " " * 1_000_000, "percento": "%4" * 500_000, "barre": "\\" * 1_000_000, "cifre": "1" * 1_000_000, "zeri": "00000000 " * 111_000, "due punti": "a:" * 500_000,
             "con segreti": (_a_capo(_b64("x" * 50 + LUNGA), 76) + "riga normale di testo\n" * 20) * 1_700}
    tempi = {}
    for n, t in prove.items():
        a = time.perf_counter()
        san.redact_coded(t)
        tempi[n] = time.perf_counter() - a
    print("      secondi per 1 MB:", " · ".join(f"{n} {s:.2f}" for n, s in tempi.items()))
    assert max(tempi.values()) < 8, tempi   # qui stanno sotto 1 s; il margine è per le macchine lente della CI


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    good = 0
    for t in tests:
        try:
            t(); good += 1; print("ok  ", t.__name__)
        except Exception as e:  # noqa: BLE001
            print("FAIL", t.__name__, type(e).__name__, str(e)[:900])
    print(f"test_fix294: {good}/{len(tests)}")
    sys.exit(0 if good == len(tests) else 1)
