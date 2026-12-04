"""Управление опциональным оригинальным установщиком ViGEmBus 1.22.0.

Не удаляем драйвер, существовавший до InputForge. Удаление только по явному
согласию, через фиксированный MSI ProductCode (не команду из реестра).
"""
import ctypes as c
from ctypes import wintypes as w
import hashlib
from pathlib import Path
import sys

PRODUCT="{9C581C76-2D68-40F8-AA6F-94D3C5215C05}"
VERSION="1.22.0"
INSTALLER="ViGEmBus_1.22.0_x64_x86_arm64.exe"
SHA256="89220a7865076b342892f98865f3499fb7c4cfd673159e89d352c360fd014c6a"
UNINSTALL=r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
SERVICE=r"SYSTEM\CurrentControlSet\Services\ViGEmBus"
OWNER=r"Software\InputForge\Driver"
OWNER_VALUE="ManagedViGEmBus"

def bundled_path():
    return Path(sys.executable).resolve().parent/"drivers"/INSTALLER

def installed_product():
    """Проверяем точный продукт среди системных пакетов MSI."""
    if sys.platform!="win32":return False
    import winreg as r
    for view in (r.KEY_WOW64_64KEY,r.KEY_WOW64_32KEY):
        try:
            with r.OpenKey(r.HKEY_LOCAL_MACHINE,UNINSTALL+"\\"+PRODUCT,0,r.KEY_READ|view) as k:
                name=r.QueryValueEx(k,"DisplayName")[0];version=r.QueryValueEx(k,"DisplayVersion")[0]
                if name=="ViGEm Bus Driver" and version==VERSION:return True
        except FileNotFoundError:pass
    return False

def driver_present():
    """Консервативно обнаруживаем также старые/неполные установки."""
    if sys.platform!="win32":return False
    import winreg as r
    try:
        with r.OpenKey(r.HKEY_LOCAL_MACHINE,SERVICE):return True
    except FileNotFoundError:pass
    for view in (r.KEY_WOW64_64KEY,r.KEY_WOW64_32KEY):
        try:
            with r.OpenKey(r.HKEY_LOCAL_MACHINE,UNINSTALL,0,r.KEY_READ|view) as root:
                for i in range(r.QueryInfoKey(root)[0]):
                    try:
                        with r.OpenKey(root,r.EnumKey(root,i)) as k:
                            name=r.QueryValueEx(k,"DisplayName")[0]
                            if "vigem" in str(name).casefold() and "bus" in str(name).casefold():return True
                    except FileNotFoundError:pass
        except FileNotFoundError:pass
    return False

def owner_value():
    if sys.platform!="win32":return ""
    import winreg as r
    try:
        with r.OpenKey(r.HKEY_CURRENT_USER,OWNER) as k:return r.QueryValueEx(k,OWNER_VALUE)[0]
    except FileNotFoundError:return ""

def record_owner(value):
    import winreg as r
    with r.CreateKey(r.HKEY_CURRENT_USER,OWNER) as k:
        if value:r.SetValueEx(k,OWNER_VALUE,0,r.REG_SZ,value)
        else:
            try:r.DeleteValue(k,OWNER_VALUE)
            except FileNotFoundError:pass

def product_identity():
    if not installed_product():return ""
    # MSI хранит уникальное имя кэшированного пакета. Если драйвер был
    # удалён и установлен отдельно снова, старую отметку не используем.
    msi=c.WinDLL("msi",winmode=0x800)
    msi.MsiGetProductInfoW.argtypes=[w.LPCWSTR,w.LPCWSTR,w.LPWSTR,c.POINTER(w.DWORD)]
    msi.MsiGetProductInfoW.restype=w.UINT
    buf=c.create_unicode_buffer(32768);size=w.DWORD(len(buf))
    if msi.MsiGetProductInfoW(PRODUCT,"LocalPackage",buf,c.byref(size))!=0 or not buf.value:return ""
    return PRODUCT+"|"+buf.value.casefold()

def owned():
    recorded=owner_value()
    return bool(recorded and recorded==product_identity())

class ShellExecuteInfo(c.Structure):
    _fields_=[("cbSize",w.DWORD),("fMask",w.ULONG),("hwnd",w.HWND),("lpVerb",w.LPCWSTR),
              ("lpFile",w.LPCWSTR),("lpParameters",w.LPCWSTR),("lpDirectory",w.LPCWSTR),
              ("nShow",c.c_int),("hInstApp",w.HINSTANCE),("lpIDList",c.c_void_p),
              ("lpClass",w.LPCWSTR),("hkeyClass",w.HKEY),("dwHotKey",w.DWORD),
              ("hIcon",w.HANDLE),("hProcess",w.HANDLE)]

def elevated(file,params):
    if sys.platform!="win32":raise OSError("Требуется Windows")
    shell=c.WinDLL("shell32",use_last_error=True,winmode=0x800)
    kernel=c.WinDLL("kernel32",use_last_error=True,winmode=0x800)
    shell.ShellExecuteExW.argtypes=[c.POINTER(ShellExecuteInfo)];shell.ShellExecuteExW.restype=w.BOOL
    kernel.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];kernel.WaitForSingleObject.restype=w.DWORD
    kernel.GetExitCodeProcess.argtypes=[w.HANDLE,c.POINTER(w.DWORD)];kernel.GetExitCodeProcess.restype=w.BOOL
    kernel.CloseHandle.argtypes=[w.HANDLE]
    info=ShellExecuteInfo();info.cbSize=c.sizeof(info);info.fMask=0x40;info.lpVerb="runas";info.lpFile=str(file);info.lpParameters=params;info.lpDirectory=str(system_msiexec().parent);info.nShow=1
    if not shell.ShellExecuteExW(c.byref(info)):raise OSError(c.get_last_error(),"Запуск установки или удаления отменён либо не удалось получить разрешение Windows.")
    if not info.hProcess:raise OSError("Не удалось дождаться завершения установщика.")
    try:
        if kernel.WaitForSingleObject(info.hProcess,0xffffffff)!=0:raise OSError("Не удалось дождаться завершения установщика.")
        code=w.DWORD()
        if not kernel.GetExitCodeProcess(info.hProcess,c.byref(code)):raise OSError("Не удалось получить результат установщика.")
        return code.value
    finally:kernel.CloseHandle(info.hProcess)

def verify_digest(file):
    if hashlib.file_digest(file,"sha256").hexdigest()!=SHA256:
        raise ValueError("Контрольная сумма установщика ViGEmBus не совпадает. Установка остановлена.")

def verify_and_install(path):
    path=Path(path)
    if not path.is_file():raise OSError("Встроенный установщик драйвера не найден. Используйте полный установщик InputForge.")
    # Держим файл открытым без разрешения записи/удаления до окончания установки.
    import msvcrt
    kernel=c.WinDLL("kernel32",use_last_error=True,winmode=0x800)
    kernel.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE];kernel.CreateFileW.restype=w.HANDLE
    handle=kernel.CreateFileW(str(path),0x80000000,1,None,3,0x80,None)
    if handle in (None,c.c_void_p(-1).value):raise OSError("Не удалось открыть официальный установщик для проверки.")
    with open(msvcrt.open_osfhandle(handle,0),"rb",closefd=True) as f:
        verify_digest(f)
        # Повторная проверка перед запуском, чтобы не присваивать уже установленный пакет.
        if driver_present():return None
        return elevated(path,"/norestart")

def install(path=None):
    if driver_present():return "ViGEmBus уже установлен. InputForge не изменял его."
    code=verify_and_install(path or bundled_path())
    if code is None:return "ViGEmBus уже установлен. InputForge не изменял его."
    if code not in (0,3010,1641):raise OSError(f"Установка ViGEmBus не завершена (код {code}).")
    if not installed_product():raise OSError("Не удалось подтвердить установку ViGEmBus 1.22.0.")
    identity=product_identity()
    if identity:record_owner(identity)
    return "ViGEmBus установлен. При необходимости перезагрузите Windows."

def system_msiexec():
    kernel=c.WinDLL("kernel32",use_last_error=True,winmode=0x800)
    kernel.GetSystemDirectoryW.argtypes=[w.LPWSTR,w.UINT];kernel.GetSystemDirectoryW.restype=w.UINT
    buf=c.create_unicode_buffer(32768);n=kernel.GetSystemDirectoryW(buf,len(buf))
    if not n or n>=len(buf):raise OSError("Системная папка Windows недоступна.")
    return Path(buf.value)/"msiexec.exe"

def uninstall():
    if not owned():return "ViGEmBus не был установлен через InputForge. Драйвер оставлен в системе."
    code=elevated(system_msiexec(),f"/x {PRODUCT} /norestart")
    if code not in (0,3010,1641) or installed_product():raise OSError(f"Драйвер не удалён (код {code}). Его можно удалить через настройки Windows.")
    record_owner("")
    return "ViGEmBus удалён. При необходимости перезагрузите Windows."
