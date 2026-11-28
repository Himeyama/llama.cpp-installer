Unicode true
!include "MUI2.nsh"
Name "llama.cpp (${BACKEND})"
OutFile "${OUTPUT_FILE}"
InstallDir "$LOCALAPPDATA\Programs\llama.cpp-${BACKEND}"
RequestExecutionLevel user
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "Japanese"

Section "llama.cpp"
  SetOutPath "$INSTDIR\app"
  File /r "${SOURCE_DIR}\*"
!ifdef KPACK_DIR
  SetOutPath "$INSTDIR\.kpack"
  File /r "${KPACK_DIR}\*"
!endif
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\llama.cpp-${BACKEND}" "DisplayName" "llama.cpp (${BACKEND})"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\llama.cpp-${BACKEND}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\llama.cpp-${BACKEND}" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\llama.cpp-${BACKEND}" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\llama.cpp-${BACKEND}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  RMDir /r "$INSTDIR\app"
!ifdef KPACK_DIR
  RMDir /r "$INSTDIR\.kpack"
!endif
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\llama.cpp-${BACKEND}"
SectionEnd
