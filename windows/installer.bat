@echo off
rem MetreLocal - installation autonome sous Windows 10/11 (double-cliquer ce fichier)
rem Aucun droit administrateur requis. Detail : windows\LISEZMOI.txt
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer.ps1" %*
set "CODE=%ERRORLEVEL%"
echo.
pause
exit /b %CODE%
