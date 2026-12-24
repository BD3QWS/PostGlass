"""Exercise the real NSIS file sections using a private HKCU registry and disposable paths.
Requires the 0.9.25 installer and 7z. No machine registration."""
from pathlib import Path
import subprocess, json, tempfile, shutil, uuid, winreg, os, re, time
base=Path.cwd()
version=re.search(r'project\(PostalLabelStudio VERSION ([0-9.]+)',(base/'CMakeLists.txt').read_text('utf8'))[1]
out=base/'out'/('qa0'+version.split('.')[-1])
out.mkdir(exist_ok=True)

key='Software\\PostGlassTest'+uuid.uuid4().hex
def run(*args,cwd=base):
    proc=subprocess.run(args,cwd=cwd,capture_output=True,timeout=180,creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode:
        print((proc.stdout+proc.stderr).decode("utf8","replace")[-1600:])
        proc.check_returncode()
def size(root):
    return sum(p.stat().st_size for p in root.rglob('*') if p.is_file())
with tempfile.TemporaryDirectory(dir=out) as temp:
    home=Path(temp)
    old=home/'original'
    archiver=shutil.which('7z.exe') or r'D:\7-Zip\7z.exe'
    run(archiver,'x',base/'out/installers/PostGlass-0.9.25-ModernPreview-Setup.exe','-o'+str(old),'-y')
    assert len(list(old.rglob('*.cpform')))==373
    app=home/'app'
    desktop=home/'desktop';desktop.mkdir()
    programs=home/'programs';programs.mkdir()
    app.mkdir()
    for src in old.iterdir():
        if src.name.startswith('$'):continue
        dst=app/src.name.replace('.pending.exe','.exe')
        (shutil.copytree if src.is_dir() else shutil.copy2)(src,dst)
    (app/'StorageDefaults.ini').write_text('[Storage]\n')
    pre=size(app)
    nsi=(base/'installer/PostGlass.nsi').read_text('utf-8-sig')
    nsi=nsi.replace('RequestExecutionLevel admin','RequestExecutionLevel user').replace('HKLM','HKCU')
    nsi=nsi.replace('"Software\\','"'+key+'\\').replace('$DESKTOP',str(desktop)).replace('$SMPROGRAMS',str(programs))
    nsi=nsi.replace('SetShellVarContext all','SetShellVarContext current')
    nsi=nsi.replace('SetCompressor /SOLID lzma','SetCompressor lzma\nSetCompress off')
    nsi=re.sub(r"  System::Call 'shell32::IsUserAnAdmin.*?  !insertmacro LockSetup", "  !insertmacro LockSetup",nsi,flags=re.S)
    assert 'HKLM' not in nsi and 'runas' not in nsi and nsi.count('!insertmacro LockSetup')==2
    (home/'installer').mkdir()
    for name in ['assets','installation-notice.txt']:
        p=base/'installer'/name
        (shutil.copytree if p.is_dir() else shutil.copy2)(p,home/'installer'/name)
    (home/'third_party').mkdir()
    shutil.copy2('third_party/NOTICE.txt',home/'third_party')
    (home/'installer/test.nsi').write_text(nsi,'utf8')
    script=Path('scripts/package.ps1').read_text('utf-8-sig')
    script=script.replace("(Join-Path $PSScriptRoot '..')","'"+str(base)+"'").replace("'installer/PostGlass.nsi'","'"+str(home/'installer/test.nsi')+"'")
    script=script.replace('$out = Join-Path $folder.FullName "PostGlass-$Version$suffix-Setup.exe"',"$out = '"+str(home/'test.exe')+"'")
    (home/'make.ps1').write_text(script,'utf-8-sig')
    run('pwsh.exe','-NoProfile','-File',home/'make.ps1','-ModernPreview','-Makensis',Path(os.environ['TEMP'])/'postal-label-build-tools/nsis-3.11/makensis.exe','-X64','out/phase6-x64/PostalLabelStudio.exe','-Arm64','out/phase6-arm64/PostalLabelStudio.exe')
    assert (home/'test.exe').exists()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,key+'\\PostGlass') as k:
        for name,val in [('Version','0.9.25'),('InstallDir',str(app))]:winreg.SetValueEx(k,name,0,winreg.REG_SZ,val)
    run(home/'test.exe','/S','/D='+str(home/'unused'))
    assert not (home/'unused').exists()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key+'\\PostGlass') as k:
        assert winreg.QueryValueEx(k,'Version')[0]==version
    assert not (app/'templates').exists() and not list(app.rglob('*.cpform'))
    assert (app/'atlas/atlas.pdf').is_file() and (app/'PostalLabelStudio.exe').read_bytes()==Path('out/phase6-x64/PostalLabelStudio.exe').read_bytes()
    report=dict(before=pre,after=size(app),loose=0)
    assert report['after']<50000000
    run(app/'PostalLabelStudio.exe','--catalog-benchmark',cwd=home)
    report.update(json.loads((home/'startup.json').read_bytes()))
    assert report['catalog_ms']<15 and not report['rejected']
    # Simulate the previous release leaving its own files behind on uninstall.
    for folder in ['atlas','templates']:
        shutil.copytree(old/folder,app/folder,dirs_exist_ok=True)
    run(app/'Uninstall.exe','/S')
    for _ in range(150):
        if not app.exists():break
        time.sleep(.1)
    report.update(removed=not app.exists(),residual=[p.name for p in app.rglob('*')])
    print(report)
    (out/'upgrade.json').write_text(json.dumps(report,indent=2))
    assert report['removed']
    def clear(path):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path) as k:
            while winreg.QueryInfoKey(k)[0]:clear(path+'\\'+winreg.EnumKey(k,0))
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER,path)
    clear(key)
