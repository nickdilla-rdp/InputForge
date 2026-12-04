"""Автозапуск только для текущего пользователя, без повышения привилегий."""
import subprocess
import sys
from pathlib import Path

RUN_KEY=r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE="InputForge"

def command(executable=None,frozen=None):
    executable=str(executable or sys.executable)
    frozen=getattr(sys,"frozen",False) if frozen is None else frozen
    if frozen:args=[executable,"--startup"]
    else:
        exe=Path(executable);pythonw=exe.with_name("pythonw.exe")
        args=[str(pythonw if pythonw.exists() else exe),str(Path(__file__).resolve().parent.parent/"launch.py"),"--startup"]
    cmd=subprocess.list2cmdline(args)
    if len(cmd)>260:raise ValueError("Путь автозапуска слишком длинный. Переместите программу в более короткую папку.")
    return cmd

def enabled():
    if sys.platform!="win32":return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY) as h:
            value,typ=winreg.QueryValueEx(h,VALUE)
            return typ==winreg.REG_SZ and value==command()
    except (OSError,ValueError):return False

def set_enabled(value):
    if sys.platform!="win32":raise OSError("Автозапуск доступен только в Windows")
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,RUN_KEY,0,winreg.KEY_SET_VALUE) as h:
        if value:winreg.SetValueEx(h,VALUE,0,winreg.REG_SZ,command())
        else:
            try:winreg.DeleteValue(h,VALUE)
            except FileNotFoundError:pass

def single_instance():
    """Системный mutex существует ровно пока запущен основной процесс."""
    if sys.platform!="win32":return True,None
    import ctypes as c
    from ctypes import wintypes
    k=c.WinDLL("kernel32",use_last_error=True,winmode=0x800)
    k.CreateMutexW.argtypes=[c.c_void_p,wintypes.BOOL,wintypes.LPCWSTR];k.CreateMutexW.restype=wintypes.HANDLE
    k.CloseHandle.argtypes=[wintypes.HANDLE];k.CloseHandle.restype=wintypes.BOOL
    c.set_last_error(0)
    h=k.CreateMutexW(None,False,r"Local\InputForge.Main.2026")
    if not h:raise OSError(c.get_last_error(),"Не удалось создать блокировку InputForge")
    if c.get_last_error()==183:k.CloseHandle(h);return False,None
    return True,(k,h)

def release_instance(instance):
    if instance:instance[0].CloseHandle(instance[1])

def wake_message():
    if sys.platform!="win32":return 0
    import ctypes as c
    from ctypes import wintypes
    u=c.WinDLL("user32",winmode=0x800)
    u.RegisterWindowMessageW.argtypes=[wintypes.LPCWSTR];u.RegisterWindowMessageW.restype=c.c_uint
    return u.RegisterWindowMessageW("InputForge.ShowMainWindow.v1")

def wake_existing():
    if sys.platform!="win32":return
    import ctypes as c
    from ctypes import wintypes
    u=c.WinDLL("user32",winmode=0x800)
    u.PostMessageW.argtypes=[wintypes.HWND,c.c_uint,wintypes.WPARAM,wintypes.LPARAM];u.PostMessageW.restype=wintypes.BOOL
    msg=wake_message()
    if msg:u.PostMessageW(0xffff,msg,0,0)
