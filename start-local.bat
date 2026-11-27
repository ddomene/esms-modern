@echo off
setlocal
cd /d "%~dp0"
title ESMS Modern - Local Launcher
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-local.ps1" %*
if errorlevel 1 (
    echo.
    echo [ERROR] El arranque fallo. Revisa los mensajes anteriores.
    pause
)
