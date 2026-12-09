@echo off
setlocal
title Heva Online - Qeon local lab
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo   Python was not found.
  echo   Install Python 3 from https://www.python.org/downloads/windows/
  echo   and tick "Add python.exe to PATH" during setup, then run this file again.
  echo.
  pause
  exit /b 1
)

python -B "qeon\tools\play_win.py"
set CODE=%ERRORLEVEL%
if not "%CODE%"=="0" (
  echo.
  echo   The lab stopped with exit code %CODE%.
  pause
)
endlocal
