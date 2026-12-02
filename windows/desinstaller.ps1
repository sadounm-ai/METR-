# MétréLocal – désinstallation : retire les raccourcis, l'environnement Python et les outils téléchargés.
# Les projets (dossier data) sont conservés sauf confirmation explicite. Python 3.12 et Tesseract, programmes
# autonomes, restent installés (à retirer par « Applications » de Windows si souhaité).
param([switch]$Silencieux)
$ErrorActionPreference = 'Continue'
$Racine = Split-Path -Parent $PSScriptRoot
Write-Host "MétréLocal – désinstallation" -ForegroundColor White
if (-not $Silencieux) {
    $r = Read-Host "Retirer MétréLocal (raccourcis, environnement Python, outils) ? Vos projets sont conservés. [o/N]"
    if ($r -notmatch '^(o|oui|y|yes)$') { Write-Host "Abandon."; exit 0 }
}
# Arrêter le serveur s'il tourne
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like '*uvicorn*app.main*' -and $_.ExecutablePath -like "$Racine*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Remove-Item -Force (Join-Path ([Environment]::GetFolderPath('Desktop')) 'MétréLocal.lnk') -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force (Join-Path ([Environment]::GetFolderPath('Programs')) 'MétréLocal') -ErrorAction SilentlyContinue
foreach ($d in '.venv', '.outils', 'frontend\node_modules') {
    Remove-Item -Recurse -Force (Join-Path $Racine $d) -ErrorAction SilentlyContinue
}
Write-Host "Raccourcis, environnement et outils retirés."
if (-not $Silencieux) {
    $r = Read-Host "Supprimer AUSSI tous vos projets (dossier data, irréversible) ? Tapez SUPPRIMER pour confirmer"
    if ($r -ceq 'SUPPRIMER') { Remove-Item -Recurse -Force (Join-Path $Racine 'data'); Write-Host "Projets supprimés." }
    else { Write-Host "Projets conservés dans $(Join-Path $Racine 'data')." }
}
Write-Host "Vous pouvez maintenant supprimer le dossier $Racine si vous le souhaitez."
