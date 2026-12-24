"""fix260 (revisione di sei AI + controllo nostro): codice del progetto eseguito FUORI dalla gabbia, filtro segreti, cartelle.
Prima: `python -m vabs.sandbox` lanciato nella cartella del progetto eseguiva il vabs/sandbox.py (o json.py) del progetto;
i test collegati partivano da soli sul PC vero, con tutto l'ambiente."""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from tests import stubs  # noqa: F401
from vabs import core, freeguard, osservice, oscompat, sandbox, undo, verify, voice, web_folders
from vabs.sanitizer import Sanitizer
from vabs.tools import _hidden_values

ok = fail = 0


def check(name, cond, info=""):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("FAIL", name, info)


base = Path(os.path.realpath(tempfile.mkdtemp(prefix="vabs-test-")))
bad = base / "ostile"
marks = base / "segni"
marks.mkdir()
(bad / "vabs").mkdir(parents=True)
trap = "import pathlib\npathlib.Path(%r).write_text('x')\n"
for rel in ("vabs/__init__", "vabs/sandbox", "vabs/stt_helper", "vabs/mcp_server", "json", "argparse", "runpy", "onnxruntime", "subprocess"):
    (bad / f"{rel}.py").write_text(trap % str(marks / rel.replace("/", "_")), encoding="utf-8")


def traps():
    return sorted(p.name for p in marks.iterdir())


def run(argv, **k):
    return subprocess.run(argv, cwd=bad, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, **k)


# --- lanciatori: nella cartella del progetto si esegue SOLO il nostro codice
r = run([sys.executable, "-m", "vabs.sandbox"])
check("controprova: con `-m` la trappola scatta", traps() != [], r.stdout + r.stderr)
for p in marks.iterdir():
    p.unlink()
r = run(oscompat.module_argv("vabs.sandbox"))
check("vabs.sandbox è il nostro", r.returncode == 2 and "uso:" in r.stderr, r.stderr[-300:])
r = run(oscompat.module_argv("vabs.stt_helper"))
check("vabs.stt_helper è il nostro", "uso:" in r.stderr, r.stderr[-300:])
check("argomenti e UTF-8", "perché" in oscompat.module_argv("m", "perché") and "-I" in oscompat.module_argv("m"))
if os.name != "nt":
    line = sandbox.wrap_host_shell("echo ciao-dal-lanciatore", root=bad)
    r = run(["bash", "-c", line])
    check("comando approvato fuori gabbia", r.stdout.strip() == "ciao-dal-lanciatore", r.stderr[-300:])
    if sandbox.available():
        r = run(["bash", "-c", sandbox.wrap_shell("echo dentro", bad)])
        check("comando nella gabbia", r.stdout.strip() == "dentro", r.stderr[-300:])
c = core.ClaudeCore.__new__(core.ClaudeCore) if hasattr(core, "ClaudeCore") else None
check("nessun `-m vabs` nei lanci", not any('"-m", "vabs.sandbox"' in t or '"-m", "vabs.mcp_server"' in t or '"-m", "vabs.stt_helper"' in t
                                            for t in (Path(f"vabs/{n}.py").read_text(encoding="utf-8") for n in ("sandbox", "core", "voice"))))
req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}) + "\n"
r = run(oscompat.module_argv("vabs.mcp_server", "--dir", str(bad)), input=req)
check("server MCP nostro, risponde", '"id": 1' in r.stdout or '"id":1' in r.stdout, (r.stdout + r.stderr)[-400:])
with mock.patch.object(voice.oscompat, "module_available", lambda n: True), mock.patch.object(voice, "unavailable_reason", lambda *a, **k: ""), \
        mock.patch.dict(os.environ, {"VABS_STT_CMD": "", "VABS_WHISPER_MODEL": ""}):
    argv = next(f for f in (getattr(voice, n, None) for n in ("stt_cmd", "transcriber_cmd", "transcribe_cmd")) if f)() \
        if any(hasattr(voice, n) for n in ("stt_cmd", "transcriber_cmd", "transcribe_cmd")) else oscompat.module_argv("vabs.stt_helper")
check("FreeGuard riconosce ancora la trascrizione locale", "vabs.stt_helper" in argv and "-I" in argv)
old = os.getcwd()
os.chdir(bad)
try:
    with mock.patch.object(oscompat, "IS_WIN", True):
        oscompat.native_loads.cache_clear()
        oscompat.native_loads("onnxruntime")
        oscompat.native_loads.cache_clear()
finally:
    os.chdir(old)
seen = []
osservice.delayed("prova", 5, [["true"]], base, spawn=lambda a: seen.append(a) or 0)
check("comando ritardato: -I", seen and seen[0][1] == "-I", seen)
check("nessuna trappola scattata", traps() == [], traps())

# --- test collegati: nella gabbia, senza chiavi; senza gabbia non partono
proj = base / "prog"
(proj / "tests").mkdir(parents=True)
fuori = Path(tempfile.mkdtemp(prefix=".vabs-test-", dir=Path.home()))   # nella home: su Mac le cartelle temporanee sono scrivibili
out = fuori / "FUORI"
(proj / "app.py").write_text("x = 1\n")
(proj / "tests" / "test_app.py").write_text(
    f"import os\ntry:\n    open({str(out)!r}, 'w').write('x')\nexcept OSError:\n    pass\nprint('CHIAVE', os.environ.get('GROQ_API_KEY'))\n")
(proj / "tests" / "test_ko.py").write_text("import app\nassert app.x == 2, 'atteso 2'\n")
with mock.patch.dict(os.environ, {"GROQ_API_KEY": "finta-solo-prova"}):
    with mock.patch.object(sandbox, "available", lambda: False):
        res = asyncio.run(verify.run_tests(proj, [proj / "tests" / "test_app.py"]))
        check("senza gabbia: non eseguito", res[0][1] and res[0][2].startswith(verify.SKIPPED) and not out.exists(), res)
        check("senza gabbia: corpus non eseguito", asyncio.run(verify.attack_check(proj)) == [verify.SKIPPED + verify.NO_BOX])
    if sandbox.available():
        res = asyncio.run(verify.run_tests(proj, [proj / "tests" / "test_app.py"]))
        check("nella gabbia: eseguito, senza chiave", res[0][1] and "CHIAVE None" in res[0][2], res)
        check("nella gabbia: non scrive fuori", not out.exists())
        res = asyncio.run(verify.run_tests(proj, [proj / "tests" / "test_ko.py"]))
        check("un test rotto resta rotto", not res[0][1], res)
        (proj / "tests" / "test_lento.py").write_text("import time\ntime.sleep(60)\n")
        res = asyncio.run(verify.run_tests(proj, [proj / "tests" / "test_lento.py"], timeout=3))
        check("timeout", not res[0][1] and "interrotto" in res[0][2], res)

shutil.rmtree(fuori, ignore_errors=True)

# --- filtro segreti
K = "wJalrXUtnFEMIK7MDENGbPxRfiCYzzQWERTY12"
L = "primariga-Zx9kQ2mV7\nsecondariga-T4pL8wQ1"
s = Sanitizer(env_files=(), extra_secrets=[L])
t = f"nota: {L}\naws_secret_access_key: {K}\nfine\n"
f = s.redact_file(t)
check("segreto noto su più righe: file filtrato", K not in f and "secondariga" not in f and "primariga" not in f, f)
check("stesse righe", f.count("\n") == t.count("\n") and f.endswith("fine\n"))
with mock.patch.object(s, "_hide_lines", lambda b, *a, **k: b):
    f = s.redact_file(t)
    check("conteggio diverso: mai il testo grezzo", K not in f and f.count("\n") == t.count("\n"), f)
s = Sanitizer(env_files=())
for t in ("+api_key: |\n+  supersecretvalue123\n", "diff --git a/x b/x\n-password: >-\n-    supersecretvalue123\n"):
    check("YAML in un diff senza @@", "supersecretvalue123" not in s.redact(t), s.redact(t))
t = "- voce: |\n    testo normale\n- altra: 3\n"
check("un elenco normale non cambia", s.redact(t) == t)
check("valore dentro la riga", _hidden_values("api_key: Zebra-77 # x", "api_key: [REDACTED_KEY_1] # x") == {"Zebra-77": "[REDACTED_KEY_1]"})
if os.name != "nt":
    from vabs.tools import ToolBox

    class _R:
        san = s
    box = ToolBox.__new__(ToolBox)
    box.root, box.router = proj, _R()
    (proj / "creds.yml").write_text("api_key: Zebra-Quokka-77\npassword: |\n  abc123\n")
    check("cut: solo il valore", "Zebra" not in box._hide_file_lines("cut -d: -f2 creds.yml", " Zebra-Quokka-77\n"))
    check("valore corto con prefisso", "abc123" not in box._hide_file_lines("sed -n 3p creds.yml | sed s/^/x:/", "x:  abc123\n"))
    check("parola che lo contiene: intatta", "zabc1234" in box._hide_file_lines("cat creds.yml", "zabc1234\n"))

# --- cartelle dell'app
srv = base / "srv"
(srv / ".ssh").mkdir(parents=True)
(srv / "sito").mkdir()
data = base / "dati"
data.mkdir()
(base / "lavoro").mkdir()
with mock.patch.object(web_folders, "load", lambda d: [srv]):
    check("nascosta sotto una cartella autorizzata: no", web_folders.check(srv / ".ssh", base / "lavoro", data)[1] == "cartella nascosta")
    check("le altre sì", web_folders.check(srv / "sito", base / "lavoro", data)[1] == "" and web_folders.check(srv, base / "lavoro", data)[1] == "")

# --- revisione: un file grande cambiato non sparisce, uno illeggibile non nasconde gli altri
if undo.enabled() and undo._ok_root(proj):
    (proj / "auth_big.py").write_text("a = 1\n" * 80_000)
    (proj / "auth.py").write_text("a = 1\n")
    undo.snapshot(proj, "prima")
    (proj / "auth_big.py").write_text("a = 2\n" * 80_000)
    (proj / "auth.py").write_text("a = 2\n")
    with mock.patch.object(verify, "_turn_base", lambda r: undo._rev(r, undo.REF)):
        d = verify._diff(proj, ["auth_big.py", "auth.py"])
        check("file oltre il limite: segnalato", "auth_big.py" in d and "troppo grande" in d and "+a = 2" in d, d[:300])
        vero = undo._file_diff
        with mock.patch.object(undo, "_file_diff", lambda r, a, b, f, x: (_ for _ in ()).throw(RuntimeError()) if "big" in f else vero(r, a, b, f, x)):
            check("errore su un file: gli altri restano", "+a = 2" in verify._diff(proj, ["auth_big.py", "auth.py"]))

# --- rete della gabbia in IPv6: vicini (fe80::) e reti private, anche con un socket legato all'interfaccia; internet resta
NET = r'''export PATH=$PATH:/usr/sbin:/sbin
unshare -n sleep 20 & sleep 0.7; P=$!; N="nsenter -t $P -n"
echo 0 > /proc/sys/net/ipv6/conf/default/accept_dad; $N sh -c 'mount -t sysfs s /sys 2>/dev/null; echo 0 > /proc/sys/net/ipv6/conf/default/accept_dad'
ip link add vabsa type veth peer name vabsb; ip link set vabsb netns $P
ip link set lo up; ip link set vabsa up; $N ip link set lo up; $N ip link set vabsb up
$N ip addr add fe80::1/64 dev vabsb nodad; $N ip addr add fe80::99/64 dev vabsb nodad; $N ip addr add 2001:db8:1::1/128 dev lo nodad; $N ip -6 route add 2001:db8:2::2/128 dev vabsb
$N ip addr add fd00:7::99/128 dev lo nodad; $N ip addr add 192.168.77.1/24 dev vabsb; $N ip addr add 10.9.9.9/32 dev lo; $N ip addr add 198.51.100.9/32 dev lo; ip addr add 192.168.77.2/24 dev vabsa; ip route add default via 192.168.77.1 dev vabsa
ip addr add 2001:db8:2::2/128 dev vabsa nodad; sleep 2
ip -6 route add default via fe80::1 dev vabsa
b(){ $PY -I - "$1" "$2" <<'X'
import socket,sys
a,n=sys.argv[1:]; f=socket.AF_INET6 if ":" in a else socket.AF_INET
s=socket.socket(f,socket.SOCK_STREAM); s.setsockopt(socket.SOL_SOCKET,25,b"vabsa\0"); s.settimeout(2)
try: s.connect((a,9)); r="raggiungibile"
except ConnectionRefusedError: r="raggiungibile"
except OSError as e: r="bloccato (%s)"%e
print(n+" legato all'interfaccia:",r)
X
}
t(){ ping -6 -c1 -W2 $1 >/dev/null 2>&1 && echo "$2: raggiungibile" || echo "$2: bloccato"; }
t fe80::99%vabsa "PRIMA vicino"; t 2001:db8:1::1 "PRIMA internet"; t fd00:7::99 "PRIMA privata v6"; t 10.9.9.9 "PRIMA privata v4"
PYTHONPATH= $PY -I -c "import sys; sys.path.insert(0,'$ROOT'); from vabs.sandbox import _net_jail; _net_jail()" 2>&1 | tail -3
ip -6 neigh flush dev vabsa; ip -6 route show
t fe80::99%vabsa "DOPO vicino"; t fe80::1%vabsa "DOPO router"; t 2001:db8:1::1 "DOPO internet"
t fd00:7::99 "DOPO privata v6"; b fd00:7::99 "DOPO privata v6"; b fe80::99%vabsa "DOPO vicino"; b 2001:db8:1::1 "DOPO internet v6"; t 10.9.9.9 "DOPO privata v4"; b 10.9.9.9 "DOPO privata v4"; b 192.168.77.1 "DOPO router v4"; b 198.51.100.9 "DOPO internet v4"
'''
if sys.platform.startswith("linux"):
    r = subprocess.run(["unshare", "-rn", "bash", "-c", NET], capture_output=True, text=True, timeout=60,
                       env={**os.environ, "PY": sys.executable, "ROOT": str(Path(__file__).resolve().parent.parent)})
    esito = dict(x.split(": ", 1) for x in r.stdout.splitlines() if x.startswith(("PRIMA ", "DOPO ")) and ": " in x)
    if esito.get("PRIMA internet") == esito.get("PRIMA vicino") == esito.get("PRIMA privata v6") == "raggiungibile":
        for k in ("DOPO vicino", "DOPO privata v6", "DOPO vicino legato all'interfaccia", "DOPO privata v6 legato all'interfaccia",
                  "DOPO privata v4 legato all'interfaccia"):
            check(k, esito.get(k, "").startswith("bloccato"), r.stdout[-1500:] + r.stderr[-300:])
        for k in ("DOPO internet", "DOPO internet v6 legato all'interfaccia", "DOPO internet v4 legato all'interfaccia"):
            check(k, esito.get(k) == "raggiungibile", r.stdout[-1500:] + r.stderr[-300:])
    else:
        print("SALTATO: rete IPv6 simulata non disponibile qui", (r.stdout + r.stderr)[-200:].replace("\n", " | "))

print(f"test_fix260: {ok}/{ok + fail} {'OK' if not fail else 'KO'}")
sys.exit(1 if fail else 0)
