"""fix200: download a blocchi (mai tutto in RAM), pulizia pyflakes/bandit, lockcheck su tutti i lock."""
import asyncio
import io
import sys
import tempfile
from pathlib import Path

__import__("tests.stubs")
from vabs import attachments as A, webui

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


class W:
    def __init__(self):
        self.buf = bytearray()
        self.closed = False

    def write(self, b):
        self.buf.extend(b)

    async def drain(self):
        pass

    def close(self):
        self.closed = True


async def serve(body):
    srv = webui.WebServer.__new__(webui.WebServer)

    async def fake_handle(req):
        return "200 OK", {"Content-Type": "application/octet-stream"}, body
    srv.handle = fake_handle
    srv._read = lambda reader: asyncio.sleep(0, result=webui.Request("GET", "/x", {}, b""))
    srv.__dict__.setdefault("version", "t")
    w = W()
    await srv._client(None, w)
    return bytes(w.buf)


data = bytes(range(256)) * 2000
fh = io.BytesIO(data)
out = asyncio.run(serve(webui.Streamed(fh, len(data))))
head, _, body = out.partition(b"\r\n\r\n")
check("Content-Length esatto", f"Content-Length: {len(data)}".encode() in head)
check("corpo identico a blocchi", body == data)
check("file chiuso", fh.closed)
out2 = asyncio.run(serve(b"abc"))
check("corpo normale invariato", out2.endswith(b"\r\n\r\nabc") and b"Content-Length: 3" in out2)

tmp = Path(tempfile.mkdtemp())
(tmp / "Documenti").mkdir()
(tmp / "Documenti" / "a.txt").write_text("ciao")
(tmp / "Documenti" / "b.txt").write_text("mondo")
old = Path.home
Path.home = staticmethod(lambda: tmp)
try:
    ok1, name, f1, size = A.open_download(["Documenti/a.txt"])
    check("singolo: file aperto + size", ok1 and f1.read() == b"ciao" and size == 4)
    f1.close()
    ok2, name2, f2, size2 = A.open_download(["Documenti/a.txt", "Documenti/b.txt"])
    check("zip: file temporaneo + size", ok2 and name2.endswith(".zip") and size2 == len(f2.read()))
    f2.close()
    check("non disponibile: niente file", A.open_download(["../x"])[2] is None)
finally:
    Path.home = old

src = Path("vabs/webui.py").read_text()
check("apk in streaming", "apk.read_bytes()" not in src and "Streamed(open(apk" in src)
check("sha apk a blocchi", "hashlib.sha256(apk.read_bytes())" not in src)

lc = Path("lockcheck.py").read_text()
check("lockcheck: tutti i lock", all(n in lc for n in ("requirements-voice.lock", "requirements-app.lock")))
print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
