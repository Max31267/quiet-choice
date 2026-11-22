@echo off
cd /d "%~dp0"
set "QUIET_PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%QUIET_PY%" (
  "%QUIET_PY%" server.py %*
) else (
  py -3 server.py %*
)
pause
