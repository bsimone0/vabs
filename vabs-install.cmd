@echo off
rem vabs-install.cmd - installa o aggiorna V.A.B.S su Windows con un doppio clic / installs or updates V.A.B.S with a double click.
rem Fa solo questo: Git e Python con winget se mancano (solo per il tuo utente), copia da GitHub, poi install.ps1 (pacchetti con hash verificati).
rem   vabs-install.cmd /y   non chiede conferma (per le prove)
setlocal EnableExtensions DisableDelayedExpansion
title V.A.B.S
set "REPO=https://github.com/bsimone0/vabs.git"
set "HERE=%~dp0"
set "DEST=%USERPROFILE%\vabs"
if exist "%HERE%install.ps1" if exist "%HERE%main.py" set "DEST=%HERE:~0,-1%"

if /i not "%PROCESSOR_ARCHITECTURE%"=="AMD64" if /i not "%PROCESSOR_ARCHITEW6432%"=="AMD64" (
  echo [V.A.B.S] Serve Windows x64: questo PC non lo e'. / Windows x64 is required.
  goto fail
)

echo.
echo   V.A.B.S - installazione / setup
echo.
echo   Cartella / Folder:  %DEST%
echo   Se mancano, installa Git e Python per il tuo utente (winget).
echo   If missing, Git and Python are installed for your user only (winget).
echo   Gratuito, nessun account richiesto. / Free, no account needed.
echo.
if /i "%~1"=="/y" goto go
choice /c SYN /n /m "  Continuo? S/N   Continue? Y/N  "
if errorlevel 3 goto cancelled
if not errorlevel 1 goto cancelled

:go
call :paths
where git >nul 2>&1
if errorlevel 1 call :get Git.Git "https://git-scm.com/download/win"
where git >nul 2>&1
if errorlevel 1 goto fail
call :python
if errorlevel 1 call :get Python.Python.3.13 "https://www.python.org/downloads/windows/"
call :python
if errorlevel 1 (
  echo [V.A.B.S] Python 3.10-3.13 a 64 bit non trovato. / 64-bit Python 3.10-3.13 not found.
  goto fail
)

if exist "%DEST%\install.ps1" if exist "%DEST%\main.py" goto present
if exist "%DEST%\" (
  dir /b /a "%DEST%" 2>nul | findstr "^" >nul && (
    echo [V.A.B.S] "%DEST%" esiste gia' e contiene altro: non tocco niente. / already exists with other files: nothing was changed.
    echo [V.A.B.S] Se e' uno scaricamento interrotto, elimina quella cartella e riapri questo file.
    echo [V.A.B.S] If it is an interrupted download, delete that folder and open this file again.
    goto fail
  )
)
echo [V.A.B.S] Scarico V.A.B.S... / Downloading V.A.B.S...
git clone "%REPO%" "%DEST%"
if errorlevel 1 goto fail
set "MODE="
goto run

:present
set "MODE="
if exist "%DEST%\.venv\Scripts\python.exe" if exist "%DEST%\.git" set "MODE=-Update"

:run
powershell -NoProfile -ExecutionPolicy Bypass -File "%DEST%\install.ps1" %MODE%
if errorlevel 1 goto fail
echo.
echo [V.A.B.S] Fatto: V.A.B.S e' nel menu Start. / Done: V.A.B.S is in the Start menu.
if /i "%~1"=="/y" exit /b 0
if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\V.A.B.S.lnk" start "" "%APPDATA%\Microsoft\Windows\Start Menu\Programs\V.A.B.S.lnk"
pause
exit /b 0

:cancelled
echo [V.A.B.S] Annullato: non ho cambiato niente. / Cancelled: nothing was changed.
if /i not "%~1"=="/y" pause
exit /b 2

:fail
echo.
echo [V.A.B.S] Non riuscito. Il motivo e' scritto qui sopra. / Failed. The reason is written above.
if /i not "%~1"=="/y" pause
exit /b 1

:paths
rem appena installati da winget non sono ancora nel PATH di questa finestra
for %%d in ("%ProgramFiles%\Git\cmd" "%LOCALAPPDATA%\Programs\Git\cmd" "%LOCALAPPDATA%\Microsoft\WindowsApps" "%LOCALAPPDATA%\Programs\Python\Launcher" "%LOCALAPPDATA%\Programs\Python\Python313") do if exist "%%~d\" call set "PATH=%%PATH%%;%%~d"
exit /b 0

:python
for %%v in (3.13 3.12 3.11 3.10) do (
  py -%%v-64 -c "import sys" >nul 2>&1 && exit /b 0
)
python -c "import sys, struct; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 13) and struct.calcsize('P') == 8))" >nul 2>&1
if errorlevel 1 exit /b 1
exit /b 0

:get
where winget >nul 2>&1
if errorlevel 1 (
  echo [V.A.B.S] Manca %1 e su questo PC non c'e' winget. Installalo da %~2 e riapri questo file.
  echo [V.A.B.S] %1 is missing and winget is not available. Install it from %~2 and open this file again.
  if not defined VABS_NO_BROWSER start "" "%~2"
  exit /b 1
)
echo [V.A.B.S] Installo %1... / Installing %1...
winget install --id %1 -e --scope user --accept-source-agreements --accept-package-agreements
if errorlevel 1 winget install --id %1 -e --accept-source-agreements --accept-package-agreements
call :paths
exit /b 0
