# install.ps1 - installa (o aggiorna) V.A.B.S su Windows 10/11 x64, senza WSL e senza privilegi di amministratore.
#
#   powershell -ExecutionPolicy Bypass -File .\install.ps1            installa
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Update    aggiorna (git pull --ff-only, poi dipendenze)
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Autostart apre V.A.B.S all'accesso (solo se lo chiedi)
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Voice     voce: Vosk + faster-whisper + Piper (hash verificati) e ffmpeg
#
# -ExecutionPolicy Bypass vale solo per questo processo: la politica del sistema non cambia.
# Pacchetti Python: solo con hash SHA-256 verificati (requirements-pip.lock, requirements.lock): mai senza hash.
# Fuori da pip (voce, opzionale): ffmpeg da winget (firmato dal gestore) e il modello Whisper da Hugging Face, senza hash nostro.
[CmdletBinding()]
param([switch]$Update, [switch]$Autostart, [switch]$Voice, [switch]$Client)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Info($m) { Write-Host "[V.A.B.S] $m" -ForegroundColor Cyan }
function Warn($m) { Write-Host "[V.A.B.S] ! $m" -ForegroundColor Yellow }
function Die($m)  { Write-Host "[V.A.B.S] X $m" -ForegroundColor Red; exit 1 }

if ($env:OS -ne "Windows_NT") { Die "questo script e' per Windows; su Linux usa ./setup.sh" }
$arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }   # PowerShell a 32 bit
if (-not [Environment]::Is64BitOperatingSystem -or $arch -ne "AMD64") {
    Die "serve Windows x64 (AMD64): ARM64 non e' supportato (mancano pacchetti con hash per quella piattaforma)."
}

# Python 3.10-3.13 x64 (le versioni e la piattaforma coperte da requirements.lock)
$PyCheck = "import struct, sys; print(sys.executable if (3,10) <= sys.version_info[:2] <= (3,13) and struct.calcsize('P') == 8 else '')"
function Find-Python {
    # In Windows PowerShell 5.1, con "Stop", lo stderr di un programma esterno rediretto (py senza quella versione)
    # diventerebbe un errore che chiude lo script: qui si continua e si guarda solo il risultato.
    $ErrorActionPreference = "Continue"
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in "3.13", "3.12", "3.11", "3.10") {
            $exe = (& py "-$v-64" -c $PyCheck 2>$null | Select-Object -Last 1)
            if ($LASTEXITCODE -eq 0 -and $exe) { return "$exe".Trim() }
        }
    }
    $p = Get-Command python -ErrorAction SilentlyContinue
    if ($p -and $p.Source -notlike "*WindowsApps*") {
        $exe = (& $p.Source -c $PyCheck 2>$null | Select-Object -Last 1)
        if ($LASTEXITCODE -eq 0 -and $exe) { return "$exe".Trim() }
    }
    return $null
}

if ($Update) {
    if (-not (Test-Path (Join-Path $Root ".git"))) { Die "-Update vuole una copia presa con git clone (qui manca .git)." }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Die "manca git (installa Git for Windows)." }
    $dirty = & git status --porcelain --untracked-files=no
    if ("$dirty" -eq " M providers.json") {   # modelli cambiati dall'app con una versione vecchia
        $vp = Join-Path $Root ".venv\Scripts\python.exe"
        if (-not (Test-Path $vp)) { $vp = Find-Python }
        Info "i modelli scelti da te passano in providers.local.json..."
        if ($vp) { & $vp -m vabs.providers --sposta }
        $dirty = & git status --porcelain --untracked-files=no
    }
    if ($dirty) { Die "ci sono modifiche locali non salvate: salvale o annullale prima di aggiornare." }
    Info "aggiorno il codice (git pull --ff-only)..."
    & git pull --ff-only
    if ($LASTEXITCODE -ne 0) { Die "git pull non riuscito: niente e' stato cambiato." }
}

# una cartella di lavoro che contiene V.A.B.S lo rendeva "a integrita' bassa": Windows limitava i suoi programmi e la finestra non partiva
if ((& icacls $Root | Out-String) -match '\(I\)\(OI\)\(CI\)\(NW\)') {
    Info "rimetto a posto i permessi della cartella di V.A.B.S..."
    & icacls $Root /setintegritylevel '(OI)(CI)M' | Out-Null
    if ($LASTEXITCODE -ne 0) { Die "non riesco a sistemare i permessi di ${Root}: riprova da una finestra di PowerShell aperta dal menu Start." }
}

$py = Find-Python
if (-not $py) { Die "serve Python 3.10-3.13 x64 da https://www.python.org/downloads/windows/ (non quello del Microsoft Store)." }
Info "Python: $py"

$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    Info "creo l'ambiente virtuale .venv ..."
    & $py -m venv (Join-Path $Root ".venv")
    if ($LASTEXITCODE -ne 0) { Die "creazione di .venv non riuscita." }
}
foreach ($f in "requirements-pip.lock", "requirements.lock") {
    if (-not (Test-Path (Join-Path $Root $f))) { Die "manca ${f}: senza hash verificati non installo niente." }
}
Info "pip alla versione fissata (hash verificato)..."
& $venvPy -m pip install --disable-pip-version-check --require-hashes --no-deps -r requirements-pip.lock
if ($LASTEXITCODE -ne 0) { Die "aggiornamento di pip non riuscito." }
Info "dipendenze (hash SHA-256 verificati)..."
# Installatore veloce (uv, fissato con hash; facoltativo): con la cache calda e' molto piu' rapido di pip. Se non c'e' o fallisce, pip (stesso lock).
$haveUv = $false
if (Test-Path (Join-Path $Root "requirements-uv.lock")) {
    & $venvPy -m pip install --disable-pip-version-check --quiet --require-hashes --no-deps -r requirements-uv.lock 2>$null
    if ($LASTEXITCODE -eq 0) { $haveUv = $true; Info "installatore veloce attivo (uv, hash verificati)." }
}
$done = $false
if ($haveUv) {
    & $venvPy -m uv pip install --quiet --python $venvPy --require-hashes --no-deps -r requirements.lock 2>$null
    if ($LASTEXITCODE -eq 0) { $done = $true }
}
if (-not $done) {
    & $venvPy -m pip install --disable-pip-version-check --require-hashes --no-deps -r requirements.lock
}
if ($LASTEXITCODE -ne 0) { Die "requirements.lock non si installa: usa Python 3.10-3.13 x64." }

# Finestra nativa dell'app (pywebview + WebView2, gia' in Windows 10/11): OPZIONALE, mai bloccante. Senza, l'app usa Edge/Chrome in modalita' app.
if (Test-Path (Join-Path $Root "requirements-app.lock")) {
    $appDone = $false
    if ($haveUv) {
        & $venvPy -m uv pip install --quiet --python $venvPy --require-hashes --no-deps -r requirements-app.lock 2>$null
        if ($LASTEXITCODE -eq 0) { $appDone = $true }
    }
    if (-not $appDone) {
        & $venvPy -m pip install --disable-pip-version-check --quiet --require-hashes --no-deps -r requirements-app.lock
    }
    if ($LASTEXITCODE -eq 0) { Info "finestra nativa dell'app pronta (pywebview, hash verificati)." }
    else { Warn "finestra nativa non installata: l'app usera' Edge/Chrome in modalita' app." }
}

$envFile = Join-Path $Root ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $Root ".env.example") $envFile
    Info "creato .env da .env.example (mettici le tue chiavi gratuite)"
}
# .env leggibile solo dal tuo utente (come chmod 600 su Linux)
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name   # DOMINIO\utente: niente ambiguita'
& icacls $envFile /inheritance:r /grant:r "${me}:(R,W)" | Out-Null
if ($LASTEXITCODE -ne 0) { Warn "non riesco a restringere i permessi di .env (icacls)." }
New-Item -ItemType Directory -Force -Path (Join-Path $Root "logs") | Out-Null

# solo il bash di Git for Windows: quello in System32 o WindowsApps e' WSL, che V.A.B.S non usa mai
$gitBash = @(Get-Command bash -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -notmatch '\\(System32|WindowsApps)\\' })
if (-not $gitBash -and -not (Test-Path "$env:ProgramFiles\Git\bin\bash.exe")) {
    Warn "Git Bash non trovato: V.A.B.S funziona, ma lo strumento shell resta spento (installa Git for Windows)."
}
Warn "su Windows non c'e' la gabbia (sandbox): ogni comando della shell chiede Si/No e il Bash di Claude e' spento."

$startup = Join-Path ([Environment]::GetFolderPath("Startup")) "V.A.B.S.cmd"
if ($Autostart) {
    Set-Content -Path $startup -Encoding ASCII -Value "@echo off`r`nstart `"V.A.B.S`" /D `"$Root`" `"$Root\vabs.cmd`""
    Info "avvio all'accesso attivato: $startup (togli con uninstall.ps1 o cancellando il file)"
}

if ($Voice) {   # voce anche su Windows (stessi pacchetti e hash di Linux/macOS)
    & $venvPy -c "import sys; sys.exit(sys.version_info < (3, 11))"
    if ($LASTEXITCODE -ne 0) { Die "la voce richiede Python 3.11 o piu' recente: ricrea .venv con Python 3.11-3.13." }
    if (-not (Test-Path (Join-Path $Root "requirements-voice.lock"))) { Die "manca requirements-voice.lock." }
    Info "voce: pacchetti con hash verificati (requirements-voice.lock)..."
    & $venvPy -m pip install --disable-pip-version-check --require-hashes --no-deps -r requirements-voice.lock
    if ($LASTEXITCODE -ne 0) { Die "requirements-voice.lock non si installa con questo Python." }
    if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            Info "microfono: installo ffmpeg (winget, gratuito)..."
            & winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
            if ($LASTEXITCODE -ne 0) { Warn "ffmpeg non installato: fallo tu (winget install ffmpeg) e riapri il terminale." }
        } else {   # senza winget lo script moriva qui, prima del modello, dell'icona e del controllo finale
            Warn "microfono spento: manca ffmpeg e su questo PC non c'e' winget. Installa 'Programma di installazione app' dal Microsoft Store, poi: winget install ffmpeg, e riapri il terminale."
        }
    }
    Info "voce: scarico il modello di trascrizione 'small' (una volta sola, poi offline)..."
    & $venvPy -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"
    Info "voce: scarico le voci che rispondono (impronte verificate, una volta sola)..."
    & $venvPy -c "from vabs import i18n, tts; tts.ensure(i18n.web_lang())"
    if ($LASTEXITCODE -ne 0) { Warn "voci non scaricate adesso: ci riprova l'app al primo avvio." }
    Info "voce pronta. Microfono diverso dal primo trovato: variabile VABS_MIC_DEVICE (nome come in ffmpeg -list_devices)."
}

$env:PYTHONUTF8 = "1"   # come vabs.cmd: senza, con l'uscita su file o pipe Python usa cp1252
Info "icona dell'app nel menu Start..."
if ($Client) { & $venvPy (Join-Path $Root "main.py") --app-installa --client } else { & $venvPy (Join-Path $Root "main.py") --app-installa }
if ($LASTEXITCODE -ne 0) { Warn "icona non creata (codice $LASTEXITCODE): avvia con .\vabs.cmd" }

Info "controllo finale..."
& $venvPy (Join-Path $Root "main.py") --diagnostica
if ($LASTEXITCODE -lt 0 -or $LASTEXITCODE -gt 2) {   # crollo (es. 0xC0000005): non e' un avviso della diagnostica
    Warn "il controllo finale si e' interrotto (codice $LASTEXITCODE). Riavvia il PC, installa Visual C++ da https://aka.ms/vs/17/release/vc_redist.x64.exe e riprova: .\vabs.cmd --diagnostica"
    exit 1
}
Info "fatto. Apri l'app V.A.B.S dal menu Start (oppure .\vabs.cmd). Terminale: .\vabs.cmd --tui"
