@echo off
rem MetreLocal - desinstallation (les projets du dossier data sont conserves sauf confirmation)
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0desinstaller.ps1" %*
echo.
pause
