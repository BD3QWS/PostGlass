from pathlib import Path
import shutil
root=Path('out/launch-smoke').resolve()
root.mkdir(exist_ok=True)
src=Path('installer/PostGlass.nsi').read_text(encoding='utf-8-sig')
func=src[src.index('Function LaunchPostGlass'):].split('FunctionEnd')[0]+'FunctionEnd'
(root/'smoke.nsi').write_text('''Unicode true
!include "LogicLib.nsh"
RequestExecutionLevel user
Name "PostGlass launch smoke"
OutFile "launch-check.exe"
SilentInstall silent
!define APP "PostalLabelStudio.exe"
Var SetupMutex
Section
StrCpy $SetupMutex 0
StrCpy $INSTDIR "$EXEDIR\\sandbox"
SetOutPath "$INSTDIR"
File "..\\phase6-x64\\PostalLabelStudio.exe"
Call LaunchPostGlass
SetErrorLevel $0
SectionEnd
'''+func,encoding='utf-8-sig')
dst=root/'sandbox'
dst.mkdir(exist_ok=True)
shutil.copyfile('D:/PostalLabelStudio/PostalLabelStudio.exe',dst/'PostalLabelStudio.exe')
for folder in ('templates','atlas'):
 shutil.copytree(Path('out/phase6-x64')/folder,dst/folder,dirs_exist_ok=True)
