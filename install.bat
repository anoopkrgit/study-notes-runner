@echo off
title study-notes-runner installer
echo ============================================================
echo   study-notes-runner - one-click installer (Windows)
echo ============================================================
echo.
echo This installs git, Python, the Claude CLI, Poppler and
echo LibreOffice as needed, then installs study-notes-runner.
echo No administrator rights are required.
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; iwr -useb https://raw.githubusercontent.com/anoopkrgit/study-notes-runner/main/install.ps1 | iex"
set _rc=%ERRORLEVEL%

echo.
if "%_rc%"=="0" goto ok
echo ------------------------------------------------------------
echo   Install FAILED (exit %_rc%). See the messages above.
echo ------------------------------------------------------------
goto end

:ok
echo ------------------------------------------------------------
echo   Install complete. Close this window, open a NEW terminal,
echo   then run:
echo       claude login
echo       study-notes-runner --dry-run
echo ------------------------------------------------------------

:end
echo.
pause
