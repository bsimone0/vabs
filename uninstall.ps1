# uninstall.ps1 - disinstalla V.A.B.S da Windows.
#
#   powershell -ExecutionPolicy Bypass -File .\uninstall.ps1             toglie .venv, log e avvio all'accesso
#   powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeData  anche i dati (%LOCALAPPDATA%\vabs), con conferma
#
# Non tocca mai .env (le tue chiavi) ne' la cartella del codice: cancellale tu se vuoi.
[CmdletBinding()]
param([switch]$PurgeData)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

$lnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\V.A.B.S.lnk"
if (Test-Path $lnk) { Remove-Item $lnk; Write-Host "tolta l'app dal menu Start" }
$startup = Join-Path ([Environment]::GetFolderPath("Startup")) "V.A.B.S.cmd"
if (Test-Path $startup) { Remove-Item $startup; Write-Host "tolto l'avvio all'accesso" }
# avvio all'accesso, avvio vocale e app web (vabs-*.cmd) + lavori programmati (cartella VABS di schtasks)
Get-ChildItem -Path ([Environment]::GetFolderPath("Startup")) -Filter "vabs-*.cmd" -ErrorAction SilentlyContinue |
    ForEach-Object { Remove-Item $_.FullName; Write-Host "tolto $($_.Name)" }
$tasks = @(& schtasks /Query /FO CSV /NH 2>$null | Where-Object { $_ -match '^"\\VABS\\' })
foreach ($t in $tasks) { $n = ($t -split '","')[0].Trim('"'); & schtasks /Delete /TN $n /F | Out-Null; Write-Host "tolto il lavoro $n" }
foreach ($d in ".venv", "logs") {
    $p = Join-Path $Root $d
    if (Test-Path $p) {
        try { Remove-Item -Recurse -Force $p; Write-Host "tolto $p" }
        catch { Write-Host "non riesco a togliere $p (V.A.B.S e' ancora aperto?): chiudilo e rilancia uninstall.ps1"; exit 1 }
    }
}
# qui restavano la copia di cmd.exe e i testi dei comandi eseguiti nell'ultimo giorno
$low = Join-Path $env:LOCALAPPDATA "lowil"
if (Test-Path (Join-Path $low "cmd.exe")) {
    try { Remove-Item -Recurse -Force $low; Write-Host "tolto $low" }
    catch { Write-Host "non riesco a togliere $low (V.A.B.S e' ancora aperto?): chiudilo e rilancia uninstall.ps1"; exit 1 }
}
$data = Join-Path $env:LOCALAPPDATA "vabs"
if ($PurgeData -and (Test-Path $data)) {
    $a = Read-Host "Cancellare TUTTI i dati di V.A.B.S in $data (chat, memoria, vault)? [s/N]"
    if ($a -match '^(s|si|y|yes)$') { Remove-Item -Recurse -Force $data; Write-Host "tolto $data" }
    else { Write-Host "dati lasciati in $data" }
} elseif (Test-Path $data) {
    Write-Host "dati lasciati in $data (per toglierli: -PurgeData)"
}
Write-Host "fatto. Restano il codice e .env in $Root"
