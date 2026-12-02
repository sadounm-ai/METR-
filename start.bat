@echo off
rem MetreLocal - lancement en un clic sous Windows 10/11
rem Prerequis : Python 3.12 (https://www.python.org) et Node.js 20+ (https://nodejs.org)
setlocal
cd /d "%~dp0"
echo === MetreLocal ===

set "PY=python"
py -3.12 --version >nul 2>nul && set "PY=py -3.12"
%PY% --version >nul 2>nul || (echo Python 3.12 introuvable : installez-le depuis python.org & goto erreur)
where npm >nul 2>nul || (echo Node.js introuvable : installez Node.js 20 ou plus depuis nodejs.org & goto erreur)

if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Fichier .env cree a partir de .env.example : LLM desactive par defaut.
)

if not exist ".venv\Scripts\python.exe" (
  echo Creation de l'environnement Python .venv ...
  %PY% -m venv .venv || goto erreur
)
echo Installation des dependances Python ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r backend\requirements.txt || goto erreur

if not exist "frontend\node_modules" (
  echo Installation des dependances de l'interface ...
  pushd frontend
  call npm install --no-audit --no-fund || (popd & goto erreur)
  popd
)

echo Demarrage du serveur (port 8000) et de l'interface (port 5173) ...
start "MetreLocal - serveur" /D "%~dp0backend" cmd /k ""%~dp0.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
start "MetreLocal - interface" /D "%~dp0frontend" cmd /k "npm run dev -- --host 127.0.0.1"

timeout /t 6 /nobreak >nul
start "" "http://localhost:5173"
echo MetreLocal est lance. Fermez les deux fenetres pour l'arreter.
exit /b 0

:erreur
echo.
echo Echec du lancement. Voir le message ci-dessus et le README.
pause
exit /b 1
