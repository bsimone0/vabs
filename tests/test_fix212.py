"""fix212: protezioni multipiattaforma (Windows/macOS) in safety, agentignore, sandbox, automode."""
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("KO", name)


from vabs import agentignore, automode, safety, sandbox  # noqa: E402

root = Path(tempfile.mkdtemp())


def lvl(cmd):
    return safety.classify_command(cmd, "normal", root).level


for c in ("powershell -File x.ps1", "pwsh", "cmd /c dir", "CMD.EXE /c dir", "wsl ls", r"C:\Windows\System32\cmd.exe /c dir"):
    check("shell: " + c, lvl(c) != "auto")
for c in ("reg add HKCU\\x", "REG.EXE delete HKLM\\x", "schtasks /create", "taskkill /f /im a.exe", "icacls x /grant a", "takeown /f x",
          "certutil -urlcache -f http://x y", "bitsadmin /transfer", "netsh advfirewall set", "sc stop svc", "wmic process list",
          r"C:\Windows\System32\reg.exe query HKLM", "launchctl load x", "security find-generic-password", "defaults write a b",
          "hdiutil attach x.dmg", "tccutil reset All", "networksetup -setdnsservers Wi-Fi 1.1.1.1", "pmset sleepnow",
          "spctl --master-disable", "csrutil disable", "dscl . -create /Users/x", "Remove-Item -Recurse x", "DEL /s x", "rmdir /s x"):
    check("rischio: " + c, lvl(c) != "auto")
for c in ("diskpart", "format D:", "FORMAT.COM D:", "diskutil eraseDisk JHFS+ x disk2", "diskutil partitionDisk disk2"):
    check("bloccato: " + c, lvl(c) == "blocked")
check("diskutil list = confirm host", lvl("diskutil list") == "confirm")
check("ls resta auto", lvl("ls -la") == "auto")
check("nome case-insensitive", safety._norm_cmd("REG.EXE") == "reg" and safety._norm_cmd("/usr/bin/ls") == "ls"
      and safety._norm_cmd("PowerShell.exe") == "powershell" and safety._norm_cmd("C:WindowsSystem32reg.exe") == "reg")
check("Rscript non alterato", safety._norm_cmd("Rscript") == "Rscript")
check("iwr = rete", lvl("iwr http://x") != "auto" and lvl("Invoke-WebRequest http://x") != "auto")

# automode
for c in ("diskpart", "format D:", "diskutil eraseDisk JHFS+ x disk2", "hdiutil erase -volume x", "Remove-Item -Recurse -Force a",
          "del /s /q a", "rmdir /s /q a", "rd /s a", r"C:\Windows\System32\diskpart.EXE"):
    check("irreversibile: " + c, automode.unrecoverable(c, root) is not None)
check("echo non irreversibile", automode.unrecoverable("echo ciao", root) is None)
check("DEL.EXE e' distruttivo", automode._verb("C:/x/DEL.EXE") == "del" and automode._verb("/bin/rm") == "rm")

# agentignore: cartella dati vera per OS
dd = {"w": Path("/nonexistent")}
with mock.patch("vabs.oscompat.data_base", return_value=Path.home() / "AppData" / "Local"):
    pats = agentignore._data_dir_patterns()
check("pattern Windows AppData/Local/vabs/", "AppData/Local/vabs/" in pats)
with mock.patch("vabs.oscompat.data_base", return_value=Path("/srv/dati")):
    check("data dir fuori dalla home (assoluta)", "srv/dati/vabs/" in agentignore._data_dir_patterns())
with mock.patch("vabs.oscompat.data_base", return_value=Path.home() / "Library" / "Application Support"):
    check("macOS Library/Application Support/vabs/", "Library/Application Support/vabs/" in agentignore._data_dir_patterns())
check("regola Linux ancora presente", ".local/share/vabs/" in agentignore.DEFAULT_DENY)
check("cartella dati corrente protetta in DEFAULT_DENY", any(p.endswith("vabs/") for p in agentignore.DEFAULT_DENY))
from pathspec import GitIgnoreSpec  # noqa: E402
spec = GitIgnoreSpec.from_lines(("AppData/Local/vabs/",))
check("web_token sotto AppData/Local/vabs bloccato", spec.match_file("AppData/Local/vabs/web_token"))

# sandbox HOME_SECRETS
hs = set(sandbox.HOME_SECRETS)
for r in ("Library/Keychains", "Library/Cookies", "Library/Messages", "Library/Application Support/Google/Chrome",
          "AppData/Roaming/Microsoft/Credentials", "AppData/Local/Microsoft/Credentials", "AppData/Local/Microsoft/Vault",
          "AppData/Local/Google/Chrome/User Data", "AppData/Local/Microsoft/Edge/User Data", "AppData/Roaming/Mozilla/Firefox",
          ".ssh", ".aws", ".gnupg"):
    check("HOME_SECRETS " + r, r in hs)
check("HOME_SECRETS senza barre rovesciate (Path le normalizza)", all("\\" not in r for r in sandbox.HOME_SECRETS))
check("nessuna voce assoluta/..", all(not r.startswith("/") and ".." not in r.split("/") for r in sandbox.HOME_SECRETS))

print(f"{ok}/{ok + fail}")
sys.exit(1 if fail else 0)
