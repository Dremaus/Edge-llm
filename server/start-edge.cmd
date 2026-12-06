@echo off
rem Uruchamia Edge LLM w tle (bez okna). Używane przez autostart i ręczny start.
setlocal
set "SCRIPT=%~dp0run-online.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%SCRIPT%" -Port 8088 -Tunnel
endlocal
