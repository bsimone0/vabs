@echo off
rem Telecomando: usa il V.A.B.S del PC di casa via Tailscale (Windows): doppio clic
where py >nul 2>nul
if %errorlevel%==0 (py -3 "%~dp0remoto.py" %*) else (python "%~dp0remoto.py" %*)
if errorlevel 1 pause
