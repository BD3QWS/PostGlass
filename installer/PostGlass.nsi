Unicode true
SetCompressor /SOLID lzma
SetCompressorDictSize 32
RequestExecutionLevel admin
ManifestSupportedOS all
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "WordFunc.nsh"
!include "WinVer.nsh"
!include "nsDialogs.nsh"

!ifndef VERSION
  !define VERSION "0.9.47"
!endif
!ifdef TEMPLATE_PAYLOAD
  !include "${TEMPLATE_PAYLOAD}"
!endif
!define PRODUCT "邮境 (PostGlass)"
!define PUBLISHER "PostGlass 项目"
!define APP "PostGlass.exe"
!define LEGACY_APP "PostalLabelStudio.exe"
!define PENDING "PostGlass.pending.exe"
!define INSTALL_KEY "Software\PostGlass"
!define LEGACY_KEY "Software\PostalLabelStudio\Installation"
!define ARP_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PostGlass"
!define LEGACY_ARP "Software\Microsoft\Windows\CurrentVersion\Uninstall\PostalLabelStudio"
!define CLASSES "Software\Classes"
!define PROGID "PostGlass.CPForm"
!define RUN_KEY "Software\Microsoft\Windows\CurrentVersion\Run"
!define LOCK_NAME "Global\PostGlass.Setup.v1"
!define DATA_DEFAULT "%APPDATA%\PostGlass\Data"
!define CACHE_DEFAULT "%LOCALAPPDATA%\PostGlass\Cache"

Name "${PRODUCT}"
OutFile "${SETUP_OUT}"
InstallDir "$PROGRAMFILES\PostGlass"
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=2052 "ProductName" "${PRODUCT}"
VIAddVersionKey /LANG=2052 "FileDescription" "邮境 Windows 安装向导"
VIAddVersionKey /LANG=2052 "CompanyName" "${PUBLISHER}"
VIAddVersionKey /LANG=2052 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=2052 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=2052 "LegalCopyright" "PostGlass"
AllowSkipFiles off
ShowInstDetails show
ShowUninstDetails show

Var SetupMutex
Var NativeArch
Var PreviousDir
Var PreviousVersion
Var DataPath
Var CachePath
Var DataEdit
Var CacheEdit
Var TaskDesktop
Var TaskMenu
Var TaskAssoc
Var TaskStartup
Var DesktopCheck
Var MenuCheck
Var AssocCheck
Var StartupCheck
Var KeepData
Var KeepCheck

!define MUI_ABORTWARNING
!define MUI_ICON "assets\postglass.ico"
!define MUI_UNICON "assets\uninstall.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "assets\wizard.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "assets\wizard.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "assets\header.bmp"
!define MUI_WELCOMEPAGE_TITLE "欢迎安装邮境 (PostGlass)"
!define MUI_WELCOMEPAGE_TEXT "版本 ${VERSION}$\r$\n$\r$\n面向邮政单式的原件预览与毫米级套打工作台。向导将引导您选择安装位置、资料路径和快捷方式。"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "installation-notice.txt"
!define MUI_PAGE_CUSTOMFUNCTION_PRE DirectoryPre
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE DirectoryLeave
!insertmacro MUI_PAGE_DIRECTORY
Page custom UpgradePage
Page custom StoragePage StorageLeave
Page custom TasksPage TasksLeave
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "邮境安装完成"
!define MUI_FINISHPAGE_TEXT "您可以使用预览、空白打印、填空套打与完整制单。路径和打印校准可在应用设置中管理。"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "立即启动 邮境 (PostGlass)"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchPostGlass
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_WELCOME
!insertmacro MUI_UNPAGE_CONFIRM
UninstPage custom un.RetentionPage un.RetentionLeave
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "SimpChinese"

!macro LockSetup
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "${LOCK_NAME}") p.s ?e'
  Pop $0
  Pop $SetupMutex
  ${If} $SetupMutex = 0
  ${OrIf} $0 = 183
    MessageBox MB_ICONSTOP "另一个安装或卸载进程正在运行。" /SD IDOK
    SetErrorLevel 1618
    Quit
  ${EndIf}
!macroend

Function DetectArchitecture
  System::Call 'kernel32::GetModuleHandleW(w "kernel32.dll") p.r0'
  System::Call 'kernel32::GetProcAddress(p r0, m "IsWow64Process2") p.r1'
  ${If} $1 != 0
    System::Call '::$1(p -1, *i 0, *i 0 .r2) i.r3'
    ${If} $3 != 0
      IntOp $2 $2 & 65535
      ${If} $2 = 43620
        StrCpy $NativeArch "arm64"
        Return
      ${ElseIf} $2 = 34404
        StrCpy $NativeArch "x64"
        Return
      ${EndIf}
    ${EndIf}
  ${EndIf}
  System::Alloc 36
  Pop $0
  System::Call 'kernel32::GetNativeSystemInfo(p r0)'
  System::Call '*$0(&i2 .r2)'
  System::Free $0
  StrCpy $NativeArch "x86"
  ${If} $2 = 9
    StrCpy $NativeArch "x64"
  ${ElseIf} $2 = 12
    StrCpy $NativeArch "arm64"
  ${ElseIf} $2 != 0
    SetErrorLevel 1633
    Quit
  ${EndIf}
FunctionEnd

Function .onInit
  SetRegView 32
  SetShellVarContext all
  ${IfNot} ${AtLeastWinXP}
    SetErrorLevel 1633
    Quit
  ${EndIf}
  Call DetectArchitecture
  ${If} $INSTDIR == "$PROGRAMFILES\PostGlass"
  ${AndIf} $NativeArch != "x86"
    StrCpy $INSTDIR "$PROGRAMFILES64\PostGlass"
  ${EndIf}
  !ifdef MODERN_PREVIEW
    ${IfNot} ${AtLeastWin10}
    ${OrIf} $NativeArch == "x86"
      MessageBox MB_ICONSTOP "此构建需要 Windows 10/11 x64 或 ARM64。" /SD IDOK
      SetErrorLevel 1633
      Quit
    ${EndIf}
  !endif
  System::Call 'shell32::IsUserAnAdmin() i.r0'
  ${If} $0 = 0
    ; XP uses Run As rather than the Vista+ UAC consent screen.
    ${GetParameters} $0
    ClearErrors
    ${GetOptions} $0 "/ELEVATED" $1
    ${If} ${Errors}
      ClearErrors
      ExecShell "runas" "$EXEPATH" '/ELEVATED $0 /D=$INSTDIR' SW_SHOWNORMAL
      IfErrors +2 0
      Quit
    ${EndIf}
    MessageBox MB_ICONSTOP "请提供本机管理员凭据。" /SD IDOK
    SetErrorLevel 740
    Quit
  ${EndIf}
  !insertmacro LockSetup
  ReadRegStr $PreviousDir HKLM "${INSTALL_KEY}" "InstallDir"
  ReadRegStr $PreviousVersion HKLM "${INSTALL_KEY}" "Version"
  ${If} $PreviousDir == ""
    ReadRegStr $PreviousDir HKLM "${ARP_KEY}" "InstallLocation"
    ReadRegStr $PreviousVersion HKLM "${ARP_KEY}" "DisplayVersion"
  ${EndIf}
  ${If} $PreviousDir == ""
    ReadRegStr $PreviousDir HKLM "${LEGACY_KEY}" "InstallDir"
    ReadRegStr $PreviousVersion HKLM "${LEGACY_KEY}" "Version"
  ${EndIf}
  ${If} $PreviousDir == ""
    ReadRegStr $PreviousDir HKLM "${LEGACY_ARP}" "InstallLocation"
    ReadRegStr $PreviousVersion HKLM "${LEGACY_ARP}" "DisplayVersion"
  ${EndIf}
  ${If} $PreviousDir != ""
    StrCpy $INSTDIR $PreviousDir
    ${If} $PreviousVersion == ""
      StrCpy $PreviousVersion "版本未登记"
    ${Else}
      ${VersionCompare} "$PreviousVersion" "${VERSION}" $0
      ${If} $0 = 1
        MessageBox MB_ICONSTOP "此计算机已安装较新版本 v$PreviousVersion。" /SD IDOK
        SetErrorLevel 1638
        Quit
      ${EndIf}
    ${EndIf}
  ${EndIf}
  StrCpy $DataPath "${DATA_DEFAULT}"
  StrCpy $CachePath "${CACHE_DEFAULT}"
  StrCpy $TaskDesktop ${BST_CHECKED}
  StrCpy $TaskMenu ${BST_CHECKED}
  StrCpy $TaskAssoc ${BST_UNCHECKED}
  StrCpy $TaskStartup ${BST_UNCHECKED}
  !macro RestoreTask name var
    ClearErrors
    ReadRegDWORD $0 HKLM "${INSTALL_KEY}" "${name}"
    ${IfNot} ${Errors}
      StrCpy ${var} $0
    ${EndIf}
  !macroend
  !insertmacro RestoreTask "DesktopShortcut" $TaskDesktop
  !insertmacro RestoreTask "StartMenu" $TaskMenu
  !insertmacro RestoreTask "FileAssociation" $TaskAssoc
  !insertmacro RestoreTask "AutoStart" $TaskStartup
FunctionEnd

; Validate and normalize a local path. Input and output are on the stack.
Function LocalPath
  Pop $0
  StrCpy $1 $0 2 1
  StrCmp $1 ":\" 0 invalid
  StrCpy $5 3
  characters:
    StrCpy $6 $0 1 $5
    StrCmp $6 "" normalize
    StrCmp $6 '$\"' invalid
    StrCmp $6 "*" invalid
    StrCmp $6 "?" invalid
    StrCmp $6 ":" invalid
    StrCmp $6 "<" invalid
    StrCmp $6 ">" invalid
    StrCmp $6 "|" invalid
    StrCmp $6 "/" invalid
    StrCmp $6 "$\r" invalid
    StrCmp $6 "$\n" invalid
    IntOp $5 $5 + 1
    Goto characters
  normalize:
  System::Call 'kernel32::GetFullPathNameW(w r0, i ${NSIS_MAX_STRLEN}, w .r1, p 0) i.r2'
  ${If} $2 < 4
  ${OrIf} $2 > 215
    Goto invalid
  ${EndIf}
  StrCpy $2 $1 3
  System::Call 'kernel32::GetDriveTypeW(w r2) i.r3'
  ${If} $3 != 3
  ${AndIf} $3 != 2
    Goto invalid
  ${EndIf}
  ; Walk ancestors. Accept new folders and reject file, junction and mount-point targets.
  StrCpy $2 $1
  loop:
    System::Call 'kernel32::GetFileAttributesW(w r2) i.r3'
    ${If} $3 != -1
      IntOp $4 $3 & 1040
      StrCmp $4 16 0 invalid
    ${EndIf}
    ${GetParent} "$2" $2
    StrLen $3 $2
    IntCmp $3 3 valid valid loop
  valid:
    StrCpy $2 $1 1 -1
    StrCmp $2 '\' 0 +2
    StrCpy $1 $1 -1
    Push $1
    Return
  invalid:
    Push ""
FunctionEnd

Function CheckProgramPath
  Push "$INSTDIR"
  Call LocalPath
  Pop $0
  ${If} $0 == ""
    Push "请选择本地磁盘下的有效文件夹。"
    Return
  ${EndIf}
  StrCpy $INSTDIR $0
  ${If} $PreviousDir == ""
    IfFileExists "$INSTDIR\${APP}" conflict
    IfFileExists "$INSTDIR\${PENDING}" conflict
    IfFileExists "$INSTDIR\StorageDefaults.ini" conflict
    IfFileExists "$INSTDIR\Uninstall.exe" conflict
    IfFileExists "$INSTDIR\Uninstall.pending.exe" conflict
    IfFileExists "$INSTDIR\ThirdPartyNotices.txt" conflict
    IfFileExists "$INSTDIR\PostGlass.ico" conflict
    IfFileExists "$INSTDIR\安装说明.txt" conflict
  ${EndIf}
  Push ""
  Return
  conflict:
    Push "目录已有邮境程序或配置文件。请为首次安装选择新文件夹。"
FunctionEnd

Function DirectoryPre
  ${If} $PreviousDir != ""
    Abort
  ${EndIf}
FunctionEnd

Function DirectoryLeave
  Call CheckProgramPath
  Pop $0
  ${If} $0 != ""
    MessageBox MB_ICONEXCLAMATION "$0"
    Abort
  ${EndIf}
FunctionEnd

Function UpgradePage
  ${If} $PreviousDir == ""
    Abort
  ${EndIf}
  nsDialogs::Create 1018
  Pop $0
  StrCmp $0 error 0 +2
  Abort
  !insertmacro MUI_HEADER_TEXT "确认原位置升级" "程序文件将在已登记的目录内更新。"
  ${NSD_CreateLabel} 0 6u 100% 28u "检测到已安装版本 v$PreviousVersion，将进行原位置升级至 v${VERSION}。"
  Pop $0
  ${NSD_CreateText} 0 39u 100% 15u "$PreviousDir"
  Pop $0
  SendMessage $0 ${EM_SETREADONLY} 1 0
  ${NSD_CreateLabel} 0 65u 100% 36u "如邮境正在运行，会在覆盖前提示并等待程序正常退出。现有资料、校准、历史记录和存储配置会保留。"
  Pop $0
  nsDialogs::Show
FunctionEnd

!macro BrowseStorage var label
  Pop $0
  ${NSD_GetText} ${var} $0
  ExpandEnvStrings $0 $0
  IfFileExists "$0\*.*" +2 0
  StrCpy $0 "$PROFILE"
  nsDialogs::SelectFolderDialog "${label}" "$0"
  Pop $0
  ${If} $0 != "error"
  ${AndIf} $0 != ""
    ${NSD_SetText} ${var} "$0"
  ${EndIf}
!macroend

Function BrowseData
  !insertmacro BrowseStorage $DataEdit "选择数据存储文件夹"
FunctionEnd
Function BrowseCache
  !insertmacro BrowseStorage $CacheEdit "选择缓存文件夹"
FunctionEnd

Function StoragePage
  nsDialogs::Create 1018
  Pop $0
  StrCmp $0 error 0 +2
  Abort
  !insertmacro MUI_HEADER_TEXT "数据与缓存" "为个人资料和临时文件分别选择位置。"
  ${If} $PreviousDir != ""
    ${NSD_CreateLabel} 0 7u 100% 53u "本次为原位置升级。各账户已有的数据和缓存目录会继续使用，包括自定义目录、模板、打印历史和校准参数。升级后可在邮境的存储管理中迁移。"
    Pop $0
  ${Else}
    ${NSD_CreateLabel} 0 5u 100% 12u "数据存储目录 · 模板、打印历史与校准"
    Pop $0
    ${NSD_CreateDirRequest} 0 20u 75% 14u "$DataPath"
    Pop $DataEdit
    ${NSD_CreateBrowseButton} 77% 19u 23% 16u "浏览(&D)…"
    Pop $0
    ${NSD_OnClick} $0 BrowseData
    ${NSD_CreateLabel} 0 51u 100% 12u "缓存目录 · 预览与临时文件"
    Pop $0
    ${NSD_CreateDirRequest} 0 66u 75% 14u "$CachePath"
    Pop $CacheEdit
    ${NSD_CreateBrowseButton} 77% 65u 23% 16u "浏览(&C)…"
    Pop $0
    ${NSD_OnClick} $0 BrowseCache
    ${NSD_CreateLabel} 0 98u 100% 36u "请选择空文件夹或现有的邮境资料目录。默认路径按首次启动邮境的 Windows 账户展开。"
    Pop $0
  ${EndIf}
  nsDialogs::Show
FunctionEnd

Function StorageLeave
  ${If} $PreviousDir != ""
    Return
  ${EndIf}
  ${NSD_GetText} $DataEdit $DataPath
  ${NSD_GetText} $CacheEdit $CachePath
  ${If} $DataPath != "${DATA_DEFAULT}"
    Push "$DataPath"
    Call LocalPath
    Pop $DataPath
  ${EndIf}
  ${If} $CachePath != "${CACHE_DEFAULT}"
    Push "$CachePath"
    Call LocalPath
    Pop $CachePath
  ${EndIf}
  ${If} $DataPath == ""
  ${OrIf} $CachePath == ""
    Goto bad_storage
  ${EndIf}
  ExpandEnvStrings $R0 $DataPath
  ExpandEnvStrings $R1 $CachePath
  !macro Disjoint left right
    System::Call 'shlwapi::PathIsPrefixW(w "${left}", w "${right}") i.r0'
    StrCmp $0 0 0 bad_storage
    System::Call 'shlwapi::PathIsPrefixW(w "${right}", w "${left}") i.r0'
    StrCmp $0 0 0 bad_storage
  !macroend
  !insertmacro Disjoint $R0 $R1
  !insertmacro Disjoint $R0 $INSTDIR
  !insertmacro Disjoint $R1 $INSTDIR
  ${If} $DataPath != "${DATA_DEFAULT}"
    Push "$DataPath"
    Call CheckStorageContents
    Pop $0
    StrCmp $0 0 occupied
  ${EndIf}
  ${If} $CachePath != "${CACHE_DEFAULT}"
    Push "$CachePath"
    Call CheckStorageContents
    Pop $0
    StrCmp $0 0 occupied
  ${EndIf}
  Return
  occupied:
    MessageBox MB_ICONEXCLAMATION "请选择空文件夹，或包含原有邮境存储配置的文件夹。"
    Abort
  bad_storage:
    MessageBox MB_ICONEXCLAMATION "数据、缓存与程序目录必须是互不包含的本地文件夹。"
    Abort
FunctionEnd

Function CheckStorageContents
  Pop $0
  IfFileExists "$0\.postal-storage" allowed
  FindFirst $1 $2 "$0\*"
  ${DoWhile} $2 != ""
    ${If} $2 != "."
    ${AndIf} $2 != ".."
      FindClose $1
      Push 0
      Return
    ${EndIf}
    FindNext $1 $2
  ${Loop}
  FindClose $1
  allowed:
    Push 1
FunctionEnd

Function TasksPage
  nsDialogs::Create 1018
  Pop $0
  StrCmp $0 error 0 +2
  Abort
  !insertmacro MUI_HEADER_TEXT "快捷方式与附加任务" "选择邮境与 Windows 的集成方式。"
  ${NSD_CreateCheckbox} 0 5u 100% 15u "创建桌面快捷方式"
  Pop $DesktopCheck
  ${NSD_CreateCheckbox} 0 33u 100% 15u "创建开始菜单文件夹、主程序与卸载快捷方式"
  Pop $MenuCheck
  ${NSD_CreateCheckbox} 0 61u 100% 15u "关联 .cpform 邮政面单模板文件"
  Pop $AssocCheck
  ${NSD_CreateCheckbox} 0 89u 100% 15u "开机自动启动（用户登录后）"
  Pop $StartupCheck
  ${NSD_SetState} $DesktopCheck $TaskDesktop
  ${NSD_SetState} $MenuCheck $TaskMenu
  ${NSD_SetState} $AssocCheck $TaskAssoc
  ${NSD_SetState} $StartupCheck $TaskStartup
  nsDialogs::Show
FunctionEnd

Function TasksLeave
  ${NSD_GetState} $DesktopCheck $TaskDesktop
  ${NSD_GetState} $MenuCheck $TaskMenu
  ${NSD_GetState} $AssocCheck $TaskAssoc
  ${NSD_GetState} $StartupCheck $TaskStartup
FunctionEnd

!macro RemoveIntegration
  Delete "$DESKTOP\PostGlass.lnk"
  Delete "$SMPROGRAMS\PostGlass\PostGlass.lnk"
  Delete "$SMPROGRAMS\PostGlass\卸载邮境.lnk"
  RMDir "$SMPROGRAMS\PostGlass"
  !insertmacro RemoveAssociationAndStartup
!macroend

!macro RemoveAssociationAndStartup
  ReadRegStr $0 HKLM "${RUN_KEY}" "PostGlass"
  ${If} $0 == '$\"$INSTDIR\${APP}$\"'
    DeleteRegValue HKLM "${RUN_KEY}" "PostGlass"
  ${EndIf}
  ReadRegStr $0 HKLM "${CLASSES}\.cpform" ""
  ${If} $0 == "${PROGID}"
    ReadRegStr $0 HKLM "${INSTALL_KEY}" "PreviousAssociation"
    ${If} $0 != ""
      WriteRegStr HKLM "${CLASSES}\.cpform" "" "$0"
    ${Else}
      DeleteRegValue HKLM "${CLASSES}\.cpform" ""
    ${EndIf}
  ${EndIf}
  DeleteRegKey HKLM "${CLASSES}\${PROGID}"
!macroend

; Create a sibling temporary shortcut, then atomically replace the live link.
; A denied or unavailable desktop leaves the old shortcut in place.
!macro RefreshShortcut name target title
  ClearErrors
  CreateShortcut "${name}.new.lnk" "${target}" "" "${target}" 0 SW_SHOWNORMAL "" "${title}"
  ${IfNot} ${Errors}
    System::Call 'kernel32::MoveFileExW(w "${name}.new.lnk", w "${name}", i 9) i.r0'
  ${Else}
    StrCpy $0 0
  ${EndIf}
  ${If} $0 = 0
    DetailPrint "未能更新快捷方式：${name}。如有旧快捷方式，已保留。"
    Delete "${name}.new.lnk"
  ${EndIf}
!macroend

!macro CloseRunning executable
  DetailPrint "检查正在运行的邮境进程"
  ClearErrors
  ExecWait '$\"${executable}$\" --upgrade-check' $0
  IfErrors operation_failed
  ${If} $0 = 32
    MessageBox MB_OKCANCEL|MB_ICONINFORMATION "邮境正在运行。继续后将请求程序正常关闭，退出后继续。" /SD IDOK IDOK request_close
    SetErrorLevel 1602
    Goto cancelled
    request_close:
    ExecWait '$\"${executable}$\" --upgrade-close' $0
    IfErrors operation_failed
    StrCpy $1 50
    ${DoWhile} $0 = 32
      Sleep 200
      ExecWait '$\"${executable}$\" --upgrade-check' $0
      IfErrors operation_failed
      IntOp $1 $1 - 1
      ${If} $1 = 0
        ${ExitDo}
      ${EndIf}
    ${Loop}
  ${EndIf}
  StrCmp $0 0 0 busy
!macroend

Section "PostGlass"
  Call CheckProgramPath
  Pop $0
  ${If} $0 != ""
    MessageBox MB_ICONSTOP "$0" /SD IDOK
    SetErrorLevel 87
    Abort
  ${EndIf}
  ClearErrors
  SetOutPath "$INSTDIR"
  IfErrors operation_failed
  DetailPrint "释放适合当前系统的程序文件"
  ${If} $NativeArch == "arm64"
    File "/oname=${PENDING}" "${APP_ARM64}"
  ${ElseIf} $NativeArch == "x64"
  ${AndIf} ${AtLeastWin10}
    File "/oname=${PENDING}" "${APP_X64}"
  ${Else}
    !ifndef MODERN_PREVIEW
      File "/oname=${PENDING}" "${APP_X86}"
    !endif
  ${EndIf}
  IfErrors operation_failed
  !insertmacro CloseRunning "$INSTDIR\${PENDING}"

  DetailPrint "更新程序、说明与独立的卸载程序"
  ClearErrors
  WriteUninstaller "$INSTDIR\Uninstall.pending.exe"
  IfErrors operation_failed
  IfFileExists "$INSTDIR\${APP}" 0 replace_program
  InitPluginsDir
  ClearErrors
  CopyFiles /SILENT "$INSTDIR\${APP}" "$PLUGINSDIR"
  IfErrors operation_failed
  replace_program:
  System::Call 'kernel32::MoveFileExW(w "$INSTDIR\${PENDING}", w "$INSTDIR\${APP}", i 9) i.r0'
  StrCmp $0 0 busy
  System::Call 'kernel32::MoveFileExW(w "$INSTDIR\Uninstall.pending.exe", w "$INSTDIR\Uninstall.exe", i 9) i.r0'
  ${If} $0 = 0
    IfFileExists "$PLUGINSDIR\${APP}" 0 fresh_rollback
    System::Call 'kernel32::MoveFileExW(w "$PLUGINSDIR\${APP}", w "$INSTDIR\${APP}", i 11) i.r0'
    StrCmp $0 0 rollback_failed operation_failed
    fresh_rollback:
    Delete "$INSTDIR\${APP}"
    Goto operation_failed
  ${EndIf}
  Delete "$INSTDIR\${LEGACY_APP}"
  File "/oname=ThirdPartyNotices.txt" "..\third_party\NOTICE.txt"
  File "/oname=PostGlass.ico" "assets\postglass.ico"
  File "/oname=安装说明.txt" "installation-notice.txt"
  !ifdef TEMPLATE_PAYLOAD
    !insertmacro InstallPostalTemplates
    SetOutPath "$INSTDIR"
  !endif
  IfFileExists "$INSTDIR\StorageDefaults.ini" storage_done
    DetailPrint "写入首次启动的存储目录配置"
    ClearErrors
    FileOpen $0 "$INSTDIR\StorageDefaults.tmp" w
    IfErrors operation_failed
    FileWriteUTF16LE /BOM $0 "[Storage]$\r$\nData=$DataPath$\r$\nCache=$CachePath$\r$\n"
    FileClose $0
    IfErrors operation_failed
    Rename "$INSTDIR\StorageDefaults.tmp" "$INSTDIR\StorageDefaults.ini"
    IfErrors operation_failed
  storage_done:

  DetailPrint "更新 Windows 快捷方式与文件关联"
  !insertmacro RemoveAssociationAndStartup
  ${If} $TaskDesktop = ${BST_CHECKED}
    !insertmacro RefreshShortcut "$DESKTOP\PostGlass.lnk" "$INSTDIR\${APP}" "打开邮境"
  ${EndIf}
  ${If} $TaskMenu = ${BST_CHECKED}
    CreateDirectory "$SMPROGRAMS\PostGlass"
    !insertmacro RefreshShortcut "$SMPROGRAMS\PostGlass\PostGlass.lnk" "$INSTDIR\${APP}" "打开邮境"
    !insertmacro RefreshShortcut "$SMPROGRAMS\PostGlass\卸载邮境.lnk" "$INSTDIR\Uninstall.exe" "卸载邮境"
  ${EndIf}
  ${If} $TaskAssoc = ${BST_CHECKED}
    ReadRegStr $0 HKLM "${CLASSES}\.cpform" ""
    WriteRegStr HKLM "${INSTALL_KEY}" "PreviousAssociation" "$0"
    WriteRegStr HKLM "${CLASSES}\.cpform" "" "${PROGID}"
    WriteRegStr HKLM "${CLASSES}\${PROGID}" "" "邮境面单模板"
    WriteRegStr HKLM "${CLASSES}\${PROGID}\DefaultIcon" "" '$\"$INSTDIR\PostGlass.ico$\",0'
    WriteRegStr HKLM "${CLASSES}\${PROGID}\shell\open\command" "" '$\"$INSTDIR\${APP}$\" --open-template $\"%1$\"'
  ${EndIf}
  ${If} $TaskStartup = ${BST_CHECKED}
    WriteRegStr HKLM "${RUN_KEY}" "PostGlass" '$\"$INSTDIR\${APP}$\"'
  ${EndIf}
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'

  DetailPrint "登记安装版本与控制面板卸载信息"
  ClearErrors
  WriteRegStr HKLM "${INSTALL_KEY}" "InstallDir" "$INSTDIR"
  WriteRegStr HKLM "${INSTALL_KEY}" "Version" "${VERSION}"
  WriteRegDWORD HKLM "${INSTALL_KEY}" "DesktopShortcut" $TaskDesktop
  WriteRegDWORD HKLM "${INSTALL_KEY}" "StartMenu" $TaskMenu
  WriteRegDWORD HKLM "${INSTALL_KEY}" "FileAssociation" $TaskAssoc
  WriteRegDWORD HKLM "${INSTALL_KEY}" "AutoStart" $TaskStartup
  WriteRegStr HKLM "${ARP_KEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKLM "${ARP_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${ARP_KEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKLM "${ARP_KEY}" "DisplayIcon" '$\"$INSTDIR\PostGlass.ico$\",0'
  WriteRegStr HKLM "${ARP_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${ARP_KEY}" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
  WriteRegStr HKLM "${ARP_KEY}" "QuietUninstallString" '$\"$INSTDIR\Uninstall.exe$\" /S'
  ${GetSize} "$INSTDIR" "/S=0K /G=0" $0 $1 $2
  WriteRegDWORD HKLM "${ARP_KEY}" "EstimatedSize" $0
  WriteRegDWORD HKLM "${ARP_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${ARP_KEY}" "NoRepair" 1
  IfErrors operation_failed
  DeleteRegKey HKLM "${LEGACY_ARP}"
  DeleteRegKey HKLM "${LEGACY_KEY}"
  Goto done
  busy:
    MessageBox MB_ICONSTOP "邮境仍在运行或程序文件被占用。请关闭相关窗口后重试。" /SD IDOK
    SetErrorLevel 32
    Goto cancelled
  operation_failed:
    MessageBox MB_ICONSTOP "安装未能完成。请检查安装目录和可用磁盘空间。" /SD IDOK
    SetErrorLevel 1603
    Goto cancelled
  rollback_failed:
    MessageBox MB_ICONSTOP "升级未完成，旧程序也无法恢复。请关闭占用文件的程序后，重新运行安装包。用户资料未参与更新。" /SD IDOK
    SetErrorLevel 1603
  cancelled:
    Delete "$INSTDIR\${PENDING}"
    Delete "$INSTDIR\Uninstall.pending.exe"
    Delete "$INSTDIR\StorageDefaults.tmp"
    Abort
  done:
SectionEnd

Function LaunchPostGlass
  ${If} $SetupMutex != 0
    System::Call 'kernel32::CloseHandle(p $SetupMutex)'
    StrCpy $SetupMutex 0
  ${EndIf}
  ClearErrors
  ExecWait '$\"$INSTDIR\${APP}$\" --launch-desktop' $0
  ${If} ${Errors}
  ${OrIf} $0 != 0
    DetailPrint "桌面启动助手返回 $0，交由 Windows 资源管理器启动。"
    ClearErrors
    Exec '"$WINDIR\explorer.exe" "$INSTDIR\${APP}"'
    ${If} ${Errors}
      MessageBox MB_ICONEXCLAMATION "安装已完成。Windows 无法启动邮境（启动助手返回 $0）。程序位置为 $INSTDIR\${APP}"
    ${EndIf}
  ${EndIf}
FunctionEnd

Function un.onInit
  SetRegView 32
  SetShellVarContext all
  System::Call 'shell32::IsUserAnAdmin() i.r0'
  ${If} $0 = 0
    ${GetParameters} $0
    ClearErrors
    ${GetOptions} $0 "/ELEVATED" $1
    ${If} ${Errors}
      ClearErrors
      ExecShell "runas" "$INSTDIR\Uninstall.exe" '/ELEVATED $0' SW_SHOWNORMAL
      IfErrors +2 0
      Quit
    ${EndIf}
    MessageBox MB_ICONSTOP "需要管理员凭据才能卸载邮境。" /SD IDOK
    SetErrorLevel 740
    Quit
  ${EndIf}
  !insertmacro LockSetup
  ReadRegStr $0 HKLM "${INSTALL_KEY}" "InstallDir"
  StrCmp $0 "$INSTDIR" +3
    SetErrorLevel 1605
    Quit
  StrCpy $KeepData ${BST_CHECKED}
FunctionEnd

Function un.RetentionPage
  nsDialogs::Create 1018
  Pop $0
  StrCmp $0 error 0 +2
  Abort
  !insertmacro MUI_HEADER_TEXT "个人数据保留选项" "卸载前请选择当前 Windows 账户的资料处理方式。"
  ${NSD_CreateCheckbox} 0 7u 100% 18u "是否保留个人数据、模板与打印校准配置？"
  Pop $KeepCheck
  ${NSD_SetState} $KeepCheck $KeepData
  ${NSD_CreateLabel} 0 34u 100% 43u "默认保留。取消勾选会删除当前桌面账户的邮境资料、缓存、打印历史和校准配置；其他账户的资料仍保留。"
  Pop $0
  nsDialogs::Show
FunctionEnd

Function un.RetentionLeave
  ${NSD_GetState} $KeepCheck $KeepData
  ${If} $KeepData = ${BST_UNCHECKED}
    MessageBox MB_YESNO|MB_ICONEXCLAMATION|MB_DEFBUTTON2 "确定删除当前桌面账户的邮境资料、模板、打印历史、校准与缓存？" IDYES +2
    Abort
  ${EndIf}
FunctionEnd

Section "Uninstall"
  SetOutPath "$TEMP"
  IfFileExists "$INSTDIR\${APP}" 0 remove
  !insertmacro CloseRunning "$INSTDIR\${APP}"
  ${If} $KeepData = ${BST_UNCHECKED}
    DetailPrint "正在处理当前桌面账户的个人资料"
    ExecWait '$\"$INSTDIR\${APP}$\" --purge-desktop-profile' $0
    ${If} ${Errors}
    ${OrIf} $0 != 0
      MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "无法确认个人资料已清理（代码 $0）。按确定继续卸载程序，按取消退出卸载。" /SD IDCANCEL IDOK remove
      SetErrorLevel 1603
      Abort
    ${EndIf}
  ${EndIf}
  remove:
    ClearErrors
    !ifdef TEMPLATE_PAYLOAD
      !insertmacro UninstallPostalTemplates
    !endif
    ClearErrors
    Delete "$INSTDIR\${APP}"
    IfErrors busy
    !insertmacro RemoveIntegration
    DeleteRegKey HKLM "${ARP_KEY}"
    DeleteRegKey HKLM "${INSTALL_KEY}"
    System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
    Delete "$INSTDIR\${PENDING}"
    Delete "$INSTDIR\ThirdPartyNotices.txt"
    Delete "$INSTDIR\PostGlass.ico"
    Delete "$INSTDIR\安装说明.txt"
    Delete "$INSTDIR\StorageDefaults.ini"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
    Goto done
  busy:
    MessageBox MB_ICONSTOP "程序仍在运行，请关闭后重试。" /SD IDOK
    SetErrorLevel 32
    Abort
  operation_failed:
    MessageBox MB_ICONSTOP "无法确认程序已退出。" /SD IDOK
    SetErrorLevel 1603
  cancelled:
    Abort
  done:
SectionEnd
