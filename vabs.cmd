@echo off
rem vabs.cmd - avvia V.A.B.S su Windows (prima: install.ps1). Gli argomenti passano a main.py.
setlocal
set "ROOT=%~dp0"
if not exist "%ROOT%.venv\Scripts\python.exe" (
  echo [V.A.B.S] manca .venv: esegui  powershell -ExecutionPolicy Bypass -File "%ROOT%install.ps1"
  exit /b 1
)
set "PYTHONUTF8=1"
"%ROOT%.venv\Scripts\python.exe" "%ROOT%main.py" %*
exit /b %ERRORLEVEL%
