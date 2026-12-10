@echo off
setlocal
title Heva Online - Qeon local lab (patched)
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3 and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
python -B "apps\play_win_patched.py"
if not "%ERRORLEVEL%"=="0" (
  echo.
  echo   The lab stopped with exit code %ERRORLEVEL%.
  pause
)
endlocal
