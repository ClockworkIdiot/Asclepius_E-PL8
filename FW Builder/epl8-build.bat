@echo off
rem SPDX-License-Identifier: GPL-3.0-only
rem Copyright (C) 2026 ClockworkIdiot
rem Windows launcher: drop the official E-PL8 v1.1 firmware file on this file, or double-click it and type the path.
rem The result goes to the folder "out" beside this file.
setlocal
set "HERE=%~dp0"
set "FIRMWARE=%~1"
set "CHECK=import sys; raise SystemExit(sys.version_info < (3, 10))"

set "PYTHON=py -3"
%PYTHON% -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto ask
set "PYTHON=python"
%PYTHON% -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto ask
echo This needs Python 3.10 or newer: https://www.python.org/downloads/
echo In the installer, tick "Add python.exe to PATH".
goto failed

:ask
if not defined FIRMWARE set /p "FIRMWARE=Path of your firmware file: "
if not defined FIRMWARE goto failed
set "FIRMWARE=%FIRMWARE:"=%"
%PYTHON% "%HERE%epl8mods.py" "%FIRMWARE%" "%HERE%out"
if errorlevel 1 goto failed
explorer "%HERE%out"
pause
exit /b 0

:failed
echo Nothing was built.
pause
exit /b 1
