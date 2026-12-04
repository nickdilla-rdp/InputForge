"""Адаптер Windows XInput и SendInput. Без установки драйвера."""
import ctypes as c
from ctypes import wintypes as w
import sys
from .core import State, KEYS
from .keydefs import KEY_DEFS, MOUSE

class Gamepad(c.Structure):
    _fields_ = [("buttons", c.c_uint16),("lt",c.c_uint8),("rt",c.c_uint8),
                ("lx",c.c_int16),("ly",c.c_int16),("rx",c.c_int16),("ry",c.c_int16)]
class XState(c.Structure):
    _fields_ = [("packet",c.c_uint32),("pad",Gamepad)]
MASKS = {1:"D-pad Up",2:"D-pad Down",4:"D-pad Left",8:"D-pad Right",16:"Start",32:"Back",
         64:"LS",128:"RS",256:"LB",512:"RB",4096:"A",8192:"B",16384:"X",32768:"Y"}
def axis(n):
    return n/(32768 if n<0 else 32767)
class Vibration(c.Structure):
    _fields_=[("left",c.c_uint16),("right",c.c_uint16)]
class XInput:
    def __init__(self):
        if sys.platform != "win32": raise OSError("Требуется Windows")
        for dll in ("xinput1_4.dll","xinput9_1_0.dll"):
            try:
                self.dll = c.WinDLL(dll, winmode=0x800)
                break
            except OSError: pass
        else: raise OSError("XInput недоступен")
        self.get = self.dll.XInputGetState
        self.get.argtypes = [c.c_uint32,c.POINTER(XState)]
        self.get.restype = c.c_uint32
        self.set=self.dll.XInputSetState;self.set.argtypes=[c.c_uint32,c.POINTER(Vibration)];self.set.restype=c.c_uint32
    def rumble(self,index,left,right):
        return self.set(index,c.byref(Vibration(left,right)))==0
    def read(self, index):
        state = XState()
        if self.get(index,c.byref(state)) != 0: return None
        p = state.pad
        return State(frozenset(v for k,v in MASKS.items() if p.buttons&k),
                     (axis(p.lx),axis(p.ly)),(axis(p.rx),axis(p.ry)),(p.lt/255,p.rt/255))
Ptr = c.c_size_t
class Mouse(c.Structure):
    _fields_ = [("dx",w.LONG),("dy",w.LONG),("data",w.DWORD),("flags",w.DWORD),("time",w.DWORD),("extra",Ptr)]
class Keyboard(c.Structure):
    _fields_ = [("vk",w.WORD),("scan",w.WORD),("flags",w.DWORD),("time",w.DWORD),("extra",Ptr)]
class Hardware(c.Structure):
    _fields_ = [("msg",w.DWORD),("low",w.WORD),("high",w.WORD)]
class Union(c.Union):
    _fields_ = [("mouse",Mouse),("keyboard",Keyboard),("hardware",Hardware)]
class Input(c.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type",w.DWORD),("u",Union)]
class SendOutput:
    def __init__(self):
        self.send = c.WinDLL("user32",use_last_error=True,winmode=0x800).SendInput
        self.send.argtypes = [w.UINT,c.POINTER(Input),c.c_int]
        self.send.restype = w.UINT
    def _send(self,event):
        if self.send(1,c.byref(event),c.sizeof(Input)) != 1:
            raise OSError(c.get_last_error(),"Ошибка SendInput (целевое приложение может иметь повышенные права)")
    def key(self,name,down):
        if name in ("Mouse1","Mouse2","Mouse3"):
            flag = {"Mouse1":2,"Mouse2":8,"Mouse3":32}[name] * (1 if down else 2)
            self._send(Input(type=0,mouse=Mouse(0,0,0,flag,0,0)))
        elif name in ("Mouse4","Mouse5"):
            self._send(Input(type=0,mouse=Mouse(0,0,1 if name=="Mouse4" else 2,0x80 if down else 0x100,0,0)))
        elif name.startswith("Wheel"):
            # Колесо — событие, а не удерживаемая кнопка; отправляем на фронте.
            if down:
                delta=120 if name in ("WheelUp","WheelRight") else -120
                self._send(Input(type=0,mouse=Mouse(0,0,delta & 0xffffffff,0x1000 if name in ("WheelLeft","WheelRight") else 0x800,0,0)))
        else:
            extended=KEY_DEFS[name].extended
            self._send(Input(type=1,keyboard=Keyboard(KEYS[name],0,(0 if down else 2)|(1 if extended else 0),0,0)))
    def scroll(self,dx,dy):
        # MOUSEEVENTF_(H)WHEEL принимает и высокоточные дельты меньше WHEEL_DELTA.
        for delta,flag in ((dx,0x1000),(dy,0x800)):
            if delta:self._send(Input(type=0,mouse=Mouse(0,0,delta & 0xffffffff,flag,0,0)))
    def move(self,dx,dy):
        self._send(Input(type=0,mouse=Mouse(dx,dy,0,1,0,0)))

def foreground_exe():
    """Имя exe окна на переднем плане; без чтения памяти процесса."""
    if sys.platform!="win32":return ""
    from pathlib import PureWindowsPath
    u=c.WinDLL("user32",winmode=0x800)
    k=c.WinDLL("kernel32",winmode=0x800)
    u.GetForegroundWindow.restype=w.HWND
    u.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
    u.GetWindowThreadProcessId.restype=w.DWORD
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
    k.QueryFullProcessImageNameW.restype=w.BOOL
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    hwnd=u.GetForegroundWindow();pid=w.DWORD()
    if not hwnd or not u.GetWindowThreadProcessId(hwnd,c.byref(pid)):return ""
    handle=k.OpenProcess(0x1000,False,pid.value)
    if not handle:return ""
    try:
        buf=c.create_unicode_buffer(32768);sz=w.DWORD(len(buf))
        if k.QueryFullProcessImageNameW(handle,0,buf,c.byref(sz)):return PureWindowsPath(buf.value).name.casefold()
        return ""
    finally:k.CloseHandle(handle)
