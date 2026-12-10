@echo off
rem Windows (sperimentale): doppio clic, oppure  avvia.bat --dir C:\progetto
where py >nul 2>nul
if %errorlevel%==0 (py -3 "%~dp0start.py" %*) else (python "%~dp0start.py" %*)
pause
