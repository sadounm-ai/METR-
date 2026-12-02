; MétréLocal – installeur Windows (NSIS 3, Unicode). Fabriqué par windows/fabriquer_setup.py, qui prépare le
; dossier !define SOURCE (application + Python 3.12 embarqué + bibliothèques + runtime Visual C++).
; Installation par utilisateur (sans droits administrateur), entièrement hors ligne.
Unicode true
ManifestDPIAware true
SetCompressor /SOLID lzma
SetCompressorDictSize 64

!include "MUI2.nsh"
!include "FileFunc.nsh"

!ifndef VERSION
  !define VERSION "0.0.0"
!endif
!ifndef SOURCE
  !error "SOURCE non défini (dossier préparé par fabriquer_setup.py)"
!endif
!ifndef SORTIE
  !define SORTIE "MetreLocal-Setup.exe"
!endif
!define NOM "MétréLocal"
!define CLE_DESINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\MetreLocal"

Name "${NOM} ${VERSION}"
OutFile "${SORTIE}"
InstallDir "$LOCALAPPDATA\Programs\MetreLocal"
InstallDirRegKey HKCU "Software\MetreLocal" "Dossier"
RequestExecutionLevel user
BrandingText "${NOM} ${VERSION} – métré bâtiment sur votre poste"
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1036 "ProductName" "${NOM}"
VIAddVersionKey /LANG=1036 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1036 "FileDescription" "Installation de ${NOM}"
VIAddVersionKey /LANG=1036 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1036 "LegalCopyright" "${NOM}"

!define MUI_ICON "metrelocal.ico"
!define MUI_UNICON "metrelocal.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Installation de ${NOM} ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Métré bâtiment assisté, entièrement sur votre poste : plans PDF, IFC, DXF/DWG et scans, règles de métré par lot, export Excel avec formules, chiffrage.$\r$\n$\r$\nL'installation ne demande ni droits administrateur ni connexion Internet. Vos projets sont enregistrés dans le dossier d'installation (sous-dossier data) et conservés lors des mises à jour.$\r$\n$\r$\nCliquez sur Suivant pour continuer."
!define MUI_FINISHPAGE_RUN "$INSTDIR\windows\MetreLocal.bat"
!define MUI_FINISHPAGE_RUN_TEXT "Lancer ${NOM}"
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\windows\LISEZMOI.txt"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Lire le mode d'emploi"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

Section "MétréLocal" SecPrincipale
  SectionIn RO
  ; arrêter un serveur MétréLocal en cours (mise à jour)
  IfFileExists "$INSTDIR\windows\arreter.ps1" 0 +2
    nsExec::Exec 'powershell -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\windows\arreter.ps1"'
  ; ancienne version : on remplace le programme, on garde data et .env
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\backend\app"
  RMDir /r "$INSTDIR\frontend\dist"

  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*.*"

  ; .env créé une seule fois (assistant IA désactivé) ; jamais écrasé
  IfFileExists "$INSTDIR\.env" +2 0
    CopyFiles /SILENT "$INSTDIR\.env.example" "$INSTDIR\.env"
  CreateDirectory "$INSTDIR\data"

  ; raccourcis
  CreateDirectory "$SMPROGRAMS\${NOM}"
  CreateShortcut "$SMPROGRAMS\${NOM}\${NOM}.lnk" "$INSTDIR\windows\MetreLocal.bat" "" "$INSTDIR\windows\metrelocal.ico" 0 SW_SHOWMINIMIZED "" "Métré bâtiment sur votre poste"
  CreateShortcut "$SMPROGRAMS\${NOM}\Mode d'emploi.lnk" "$INSTDIR\windows\LISEZMOI.txt"
  CreateShortcut "$SMPROGRAMS\${NOM}\Dossier des projets.lnk" "$INSTDIR\data"
  CreateShortcut "$SMPROGRAMS\${NOM}\Désinstaller ${NOM}.lnk" "$INSTDIR\Desinstaller.exe"
  CreateShortcut "$DESKTOP\${NOM}.lnk" "$INSTDIR\windows\MetreLocal.bat" "" "$INSTDIR\windows\metrelocal.ico" 0 SW_SHOWMINIMIZED "" "Métré bâtiment sur votre poste"

  ; « Applications » de Windows
  WriteUninstaller "$INSTDIR\Desinstaller.exe"
  WriteRegStr HKCU "Software\MetreLocal" "Dossier" "$INSTDIR"
  WriteRegStr HKCU "${CLE_DESINSTALL}" "DisplayName" "${NOM}"
  WriteRegStr HKCU "${CLE_DESINSTALL}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${CLE_DESINSTALL}" "Publisher" "${NOM}"
  WriteRegStr HKCU "${CLE_DESINSTALL}" "DisplayIcon" "$INSTDIR\windows\metrelocal.ico"
  WriteRegStr HKCU "${CLE_DESINSTALL}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${CLE_DESINSTALL}" "UninstallString" '"$INSTDIR\Desinstaller.exe"'
  WriteRegDWORD HKCU "${CLE_DESINSTALL}" "NoModify" 1
  WriteRegDWORD HKCU "${CLE_DESINSTALL}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${CLE_DESINSTALL}" "EstimatedSize" "$0"
SectionEnd

Section "Uninstall"
  nsExec::Exec 'powershell -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\windows\arreter.ps1"'
  Delete "$DESKTOP\${NOM}.lnk"
  RMDir /r "$SMPROGRAMS\${NOM}"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\backend"
  RMDir /r "$INSTDIR\frontend"
  RMDir /r "$INSTDIR\rules"
  RMDir /r "$INSTDIR\samples"
  RMDir /r "$INSTDIR\windows"
  RMDir /r "$INSTDIR\docs"
  Delete "$INSTDIR\.env.example"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\Desinstaller.exe"
  DeleteRegKey HKCU "${CLE_DESINSTALL}"
  DeleteRegKey HKCU "Software\MetreLocal"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Supprimer aussi vos projets et votre configuration (dossier data et fichier .env) ?$\r$\n$\r$\nChoisissez Non pour les conserver (réinstallation, sauvegarde)." IDYES supprimer IDNO garder
  supprimer:
    RMDir /r "$INSTDIR\data"
    Delete "$INSTDIR\.env"
    RMDir /r "$INSTDIR"
    Goto fin
  garder:
    DetailPrint "Projets conservés dans $INSTDIR\data"
  fin:
SectionEnd
