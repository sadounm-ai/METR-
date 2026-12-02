@echo off
rem MetreLocal - lanceur : demarre le serveur local (port 8000) et ouvre le navigateur.
rem Fermer cette fenetre arrete MetreLocal.
setlocal
chcp 65001 >nul
cd /d "%~dp0.."
set "RACINE=%CD%"
rem Python embarque (setup.exe), sinon environnement .venv (installer.bat)
set "PY=%RACINE%\python\python.exe"
if not exist "%PY%" set "PY=%RACINE%\.venv\Scripts\python.exe"
set "URL=http://localhost:8000"
if not exist "%PY%" (
  echo MetreLocal n'est pas installe : lancez MetreLocal-Setup.exe ou windows\installer.bat
  pause
  exit /b 1
)
if not exist "%RACINE%\frontend\dist\index.html" (
  echo Interface absente : relancez windows\installer.bat
  pause
  exit /b 1
)
rem Deja lance ? On ouvre simplement le navigateur.
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing %URL%/api/sante -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if %ERRORLEVEL%==0 (
  start "" "%URL%"
  exit /b 0
)
title MetreLocal - serveur local (fermer cette fenetre pour arreter)
echo MetreLocal demarre... le navigateur va s'ouvrir sur %URL%
echo Fermez cette fenetre pour arreter MetreLocal.
rem Ouvre le navigateur des que le serveur repond (60 s au plus)
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 60; $i++) { try { Invoke-WebRequest -UseBasicParsing %URL%/api/sante -TimeoutSec 2 | Out-Null; Start-Process '%URL%'; break } catch { Start-Sleep -Seconds 1 } }"
cd /d "%RACINE%\backend"
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 (
  echo.
  echo Le serveur s'est arrete sur une erreur. Le port 8000 est peut-etre deja utilise par un autre logiciel.
  pause
)
