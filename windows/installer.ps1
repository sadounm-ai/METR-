# MétréLocal – installation autonome sous Windows 10/11 (64 bits)
# Lancé par installer.bat. Installe tout dans le dossier de MétréLocal, sans droits administrateur :
#   Python 3.12 (si absent), environnement .venv, dépendances aux versions testées, interface compilée,
#   fichier .env, raccourcis Bureau et menu Démarrer. Tesseract (OCR des scans) est proposé en option.
# Téléchargements uniquement depuis python.org, nodejs.org, pypi.org (et winget/GitHub pour l'OCR facultatif),
# chacun contrôlé par empreinte SHA-256 (pip vérifie lui-même les paquets).
param(
    [switch]$Silencieux,      # aucune question : options par défaut (pas de Tesseract)
    [switch]$AvecOcr,         # installer Tesseract sans poser la question
    [switch]$SansRaccourcis
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest bien plus rapide sans barre de progression
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Racine = Split-Path -Parent $PSScriptRoot
$Outils = Join-Path $Racine '.outils'
$Journal = Join-Path $Racine 'installation.log'
Set-Location $Racine
Start-Transcript -Path $Journal -Force | Out-Null

# Versions et empreintes SHA-256 vérifiées (python.org : signature Sigstore ; nodejs.org : SHASUMS256.txt)
$PythonVersion = '3.12.10'
$PythonUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-amd64.exe"
$PythonSha = '67b5635e80ea51072b87941312d00ec8927c4db9ba18938f7ad2d27b328b95fb'
$NodeVersion = '20.18.1'
$NodeUrl = "https://nodejs.org/dist/v$NodeVersion/node-v$NodeVersion-win-x64.zip"
$NodeSha = '56e5aacdeee7168871721b75819ccacf2367de8761b78eaceacdecd41e04ca03'
$FraUrl = 'https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/fra.traineddata'
$FraSha = 'ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca'

function Etape($texte) { Write-Host ""; Write-Host "=== $texte ===" -ForegroundColor Cyan }
function Ok($texte) { Write-Host "  OK  $texte" -ForegroundColor Green }
function Info($texte) { Write-Host "      $texte" }
function Echec($texte) { throw $texte }

function Telecharger($url, $cible, $sha) {
    Info "Téléchargement de $url"
    Invoke-WebRequest -Uri $url -OutFile $cible -UseBasicParsing
    $obtenu = (Get-FileHash -Algorithm SHA256 $cible).Hash.ToLower()
    if ($obtenu -ne $sha) {
        Remove-Item $cible -Force
        Echec "Empreinte SHA-256 incorrecte pour $url (fichier altéré ou incomplet). Réessayez ; si le problème persiste, téléchargez-le à la main."
    }
    Ok "Fichier vérifié (SHA-256)"
}

function Executer($exe, [string[]]$arguments, $message) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { Echec "$message (code $LASTEXITCODE)" }
}

function Version-Python($exe) {
    $ancien = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $v = & $exe -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null } catch { $v = $null }
    $ErrorActionPreference = $ancien
    if ($v) { return "$v".Trim() } else { return $null }
}

function Trouver-Python {
    $candidats = @()
    $ancien = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try {
        $p = & py -3.12 -c "import sys;print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $p) { $candidats += "$p".Trim() }
    } catch {}
    $ErrorActionPreference = $ancien
    $candidats += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe')
    $candidats += (Join-Path $env:ProgramFiles 'Python312\python.exe')
    foreach ($c in $candidats) {
        if ($c -and (Test-Path $c) -and ((Version-Python $c) -eq '3.12')) { return $c }
    }
    return $null
}

function Ecrire-Utf8($chemin, $texte) {
    [IO.File]::WriteAllText($chemin, $texte, (New-Object Text.UTF8Encoding($false)))
}

try {
    Write-Host "MétréLocal – installation" -ForegroundColor White
    Info "Dossier : $Racine"
    Info "Journal : $Journal"

    # 1. Contrôles préalables -------------------------------------------------------------------------------
    Etape "1/7 Contrôles"
    if (-not [Environment]::Is64BitOperatingSystem) { Echec "Windows 64 bits requis." }
    try { $t = Join-Path $Racine '.test_ecriture'; Set-Content -Path $t -Value 'x'; Remove-Item $t }
    catch { Echec "Le dossier $Racine n'est pas accessible en écriture. Copiez MétréLocal dans vos Documents (pas dans « Program Files ») et relancez." }
    if ($Racine -match '[^\x20-\x7E]') {
        Info "Attention : le chemin contient des caractères accentués ; en cas d'échec, placez le dossier dans un chemin simple (ex. C:\MetreLocal)."
    }
    New-Item -ItemType Directory -Force -Path $Outils | Out-Null
    Ok "Windows 64 bits, dossier accessible en écriture"

    # 2. Python 3.12 ----------------------------------------------------------------------------------------
    Etape "2/7 Python $PythonVersion"
    $py = Trouver-Python
    if ($py) { Ok "Python 3.12 déjà présent : $py" }
    else {
        $exe = Join-Path $Outils "python-$PythonVersion-amd64.exe"
        if (-not (Test-Path $exe)) { Telecharger $PythonUrl $exe $PythonSha }
        Info "Installation de Python pour l'utilisateur courant (sans droits administrateur)…"
        $proc = Start-Process -FilePath $exe -Wait -PassThru -ArgumentList @(
            '/quiet', 'InstallAllUsers=0', 'PrependPath=0', 'Include_launcher=0', 'Include_test=0',
            'Include_doc=0', 'Shortcuts=0', 'AssociateFiles=0')
        if ($proc.ExitCode -ne 0) { Echec "L'installation de Python a échoué (code $($proc.ExitCode))." }
        $py = Trouver-Python
        if (-not $py) { Echec "Python 3.12 installé mais introuvable. Installez-le depuis python.org puis relancez." }
        Ok "Python installé : $py"
    }

    # 3. Environnement et dépendances -------------------------------------------------------------------------
    Etape "3/7 Environnement Python et dépendances (quelques minutes, ~250 Mo)"
    $venvPy = Join-Path $Racine '.venv\Scripts\python.exe'
    if ((Test-Path $venvPy) -and ((Version-Python $venvPy) -ne '3.12')) {
        Info "Environnement .venv d'une autre version de Python : recréation"
        Remove-Item -Recurse -Force (Join-Path $Racine '.venv')
    }
    if (-not (Test-Path $venvPy)) {
        Executer $py @('-m', 'venv', (Join-Path $Racine '.venv')) "Création de l'environnement .venv impossible"
    }
    Executer $venvPy @('-m', 'pip', 'install', '--disable-pip-version-check', '-q', '--upgrade', 'pip') "Mise à jour de pip impossible"
    Executer $venvPy @('-m', 'pip', 'install', '--disable-pip-version-check', '--only-binary=:all:',
        '-r', (Join-Path $Racine 'backend\requirements.txt'),
        '-c', (Join-Path $Racine 'backend\contraintes-windows.txt')) "Installation des dépendances impossible (connexion Internet ? proxy ?)"
    Ok "Dépendances installées (versions testées)"

    # 4. Interface ----------------------------------------------------------------------------------------------
    Etape "4/7 Interface"
    $index = Join-Path $Racine 'frontend\dist\index.html'
    if (Test-Path $index) { Ok "Interface déjà compilée (frontend\dist)" }
    else {
        Info "Interface non compilée : Node.js $NodeVersion portable est utilisé le temps de la compiler (.outils)"
        $nodeDir = Join-Path $Outils "node-v$NodeVersion-win-x64"
        if (-not (Test-Path (Join-Path $nodeDir 'npm.cmd'))) {
            $zip = Join-Path $Outils 'node.zip'
            Telecharger $NodeUrl $zip $NodeSha
            Expand-Archive -Path $zip -DestinationPath $Outils -Force
            Remove-Item $zip
        }
        $env:Path = "$nodeDir;$env:Path"
        Push-Location (Join-Path $Racine 'frontend')
        try {
            Executer (Join-Path $nodeDir 'npm.cmd') @('ci', '--no-audit', '--no-fund') "Installation des modules de l'interface impossible"
            Executer (Join-Path $nodeDir 'npm.cmd') @('run', 'build') "Compilation de l'interface impossible"
        } finally { Pop-Location }
        Ok "Interface compilée"
    }

    # 5. Configuration -------------------------------------------------------------------------------------------
    Etape "5/7 Configuration (.env)"
    $envFichier = Join-Path $Racine '.env'
    if (-not (Test-Path $envFichier)) {
        $contenu = Get-Content -Raw -Encoding UTF8 (Join-Path $Racine '.env.example')
        $contenu = $contenu -replace '(?m)^FRONTEND_URL=.*$', 'FRONTEND_URL=http://localhost:8000'
        Ecrire-Utf8 $envFichier $contenu
        Ok ".env créé (assistant IA désactivé : LLM_ENABLED=false)"
    } else { Ok ".env existant conservé" }

    # 6. OCR facultatif -----------------------------------------------------------------------------------------
    Etape "6/7 OCR des plans scannés (facultatif)"
    $tesseract = Join-Path $env:ProgramFiles 'Tesseract-OCR\tesseract.exe'
    if (Test-Path $tesseract) { Ok "Tesseract présent : $tesseract" }
    else {
        $installer = [bool]$AvecOcr
        if (-not $Silencieux -and -not $AvecOcr) {
            $r = Read-Host "Installer Tesseract (lecture des textes sur les plans scannés) ? Une fenêtre d'autorisation Windows s'ouvrira. [o/N]"
            $installer = $r -match '^(o|oui|y|yes)$'
        }
        if ($installer) {
            if (Get-Command winget -ErrorAction SilentlyContinue) {
                & winget install --id UB-Mannheim.TesseractOCR -e --silent --accept-source-agreements --accept-package-agreements
            } else { Info "winget absent : installez « Tesseract at UB Mannheim » à la main (cocher French)." }
        } else { Info "Tesseract non installé : les scans restent utilisables (noms « Local n », échelle à caler)." }
    }
    if (Test-Path $tesseract) {
        $fraInstalle = Join-Path $env:ProgramFiles 'Tesseract-OCR\tessdata\fra.traineddata'
        $local = Join-Path $Outils 'tessdata'
        if (-not (Test-Path $fraInstalle)) {
            # langue française absente de l'installation de Tesseract : copie locale dans .outils\tessdata
            New-Item -ItemType Directory -Force -Path $local | Out-Null
            $fra = Join-Path $local 'fra.traineddata'
            if (-not (Test-Path $fra)) { Telecharger $FraUrl $fra $FraSha }
            $contenu = Get-Content -Raw -Encoding UTF8 $envFichier
            if ($contenu -notmatch '(?m)^TESSDATA_PREFIX=') {
                $contenu = $contenu.TrimEnd() + "`r`n`r`n# Langue française de Tesseract installée par l'installeur`r`nTESSDATA_PREFIX=$local`r`n"
                Ecrire-Utf8 $envFichier $contenu
            }
            Ok "Langue française de Tesseract installée dans .outils\tessdata"
        } else { Ok "Langue française de Tesseract présente" }
    }
    Info "DWG : installez ODA File Converter (gratuit, opendesign.com) si vous importez des DWG ; sinon exportez un DXF."

    # 7. Vérification et raccourcis ------------------------------------------------------------------------------
    Etape "7/7 Vérification et raccourcis"
    Push-Location (Join-Path $Racine 'backend')
    try {
        Executer $venvPy @('-c', 'import app.main, ifcopenshell, pymupdf, shapely, cv2, ezdxf, openpyxl') "Vérification des modules impossible"
        Ok "Modules chargés"
    } finally { Pop-Location }
    if (-not $SansRaccourcis) {
        $shell = New-Object -ComObject WScript.Shell
        $lanceur = Join-Path $PSScriptRoot 'MetreLocal.bat'
        $icone = Join-Path $PSScriptRoot 'metrelocal.ico'
        $menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'MétréLocal'
        New-Item -ItemType Directory -Force -Path $menu | Out-Null
        $cibles = @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'MétréLocal.lnk'), (Join-Path $menu 'MétréLocal.lnk'))
        foreach ($lnk in $cibles) {
            $s = $shell.CreateShortcut($lnk)
            $s.TargetPath = $lanceur; $s.WorkingDirectory = $Racine; $s.WindowStyle = 7
            $s.IconLocation = $icone; $s.Description = 'MétréLocal – métré bâtiment sur votre poste'
            $s.Save()
        }
        $s = $shell.CreateShortcut((Join-Path $menu 'Désinstaller MétréLocal.lnk'))
        $s.TargetPath = Join-Path $PSScriptRoot 'desinstaller.bat'; $s.WorkingDirectory = $Racine; $s.Save()
        Ok "Raccourcis « MétréLocal » créés (Bureau et menu Démarrer)"
    }

    Write-Host ""
    Write-Host "Installation terminée." -ForegroundColor Green
    Write-Host "Lancez MétréLocal par l'icône du Bureau : le navigateur s'ouvre sur http://localhost:8000"
    Write-Host "Vos projets sont enregistrés dans $(Join-Path $Racine 'data')"
    Stop-Transcript | Out-Null
    exit 0
}
catch {
    Write-Host ""
    Write-Host "ÉCHEC : $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Détail dans $Journal ; relancez installer.bat après correction (les étapes réussies sont conservées)."
    Stop-Transcript | Out-Null
    exit 1
}
