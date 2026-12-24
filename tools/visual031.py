"""Run the native app's own visual checks on a private, never activated desktop."""
import ctypes as c
from ctypes import wintypes as wt
from pathlib import Path
import uuid,subprocess, time
root=Path('out/qa031').resolve()
u=c.WinDLL('user32',use_last_error=True)
u.CreateDesktopW.restype=wt.HANDLE
u.CloseDesktop.argtypes=[wt.HANDLE]
name='PostGlassTest'+uuid.uuid4().hex
desk=u.CreateDesktopW(name,None,None,0,0x1ff,None)
if not desk:raise c.WinError(c.get_last_error())
try:
    class Start(c.Structure):
        _fields_=[('cb',wt.DWORD),('reserved',wt.LPWSTR),('desktop',wt.LPWSTR),('title',wt.LPWSTR),('fields',wt.DWORD*8),('extra',c.c_void_p*4)]
    class Proc(c.Structure):
        _fields_=[('handle',wt.HANDLE),('thread',wt.HANDLE),('pid',wt.DWORD),('tid',wt.DWORD)]
    si=Start();si.cb=c.sizeof(si);si.desktop=name
    pi=Proc();k=c.WinDLL('kernel32',use_last_error=True)
    k.CloseHandle.argtypes=[wt.HANDLE]
    exe=str(root/'PostalLabelStudio.exe')
    stamp=time.time()
    if not k.CreateProcessW(exe,c.create_unicode_buffer('"'+exe+'" --visual-check'),None,None,False,0,None,str(root),c.byref(si),c.byref(pi)):
        raise c.WinError(c.get_last_error())
    k.CloseHandle(pi.thread)
    try:
        if k.WaitForSingleObject(wt.HANDLE(pi.handle),45000)!=0:
            k.TerminateProcess(wt.HANDLE(pi.handle),1)
            raise TimeoutError('visual-check')
        status=wt.DWORD()
        k.GetExitCodeProcess(wt.HANDLE(pi.handle),c.byref(status))
        assert status.value==0,status.value
        images=[p.name for p in root.glob('*.png') if p.name.startswith(('dark-','light-')) and p.stat().st_mtime>=stamp-1]
        print(len(images),images)
        assert len(images)>=20
    finally:k.CloseHandle(pi.handle)
finally:u.CloseDesktop(desk)
