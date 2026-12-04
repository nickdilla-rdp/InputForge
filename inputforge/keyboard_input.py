"""Клавиатура и мышь как вход виртуального геймпада.
Только назначенные клавиши; никаких журналов и перехвата исходного ввода.
"""
import ctypes as c
from ctypes import wintypes as w
import sys
from .core import State,split_targets,clamp
from .keydefs import KEYS

MOUSE_KEYS={"Mouse1":1,"Mouse2":2,"Mouse3":4,"Mouse4":5,"Mouse5":6}

def keyboard_state(mapping,down,mouse_delta=(0,0),scale=24):
    pressed={k for k,expr in mapping.items() if expr and all(down(x) for x in split_targets(expr))}
    def pair(prefix):
        return (float(int(prefix+" Right" in pressed)-int(prefix+" Left" in pressed)),float(int(prefix+" Up" in pressed)-int(prefix+" Down" in pressed)))
    left=pair("Left");rx,ry=pair("Right")
    if not rx:rx=clamp(mouse_delta[0]/scale,-1,1)
    if not ry:ry=clamp(-mouse_delta[1]/scale,-1,1)
    return State(frozenset(k for k in pressed if not k.startswith(("Left ","Right "))),left,(rx,ry),tuple(float(k in pressed) for k in ("LT","RT")))

class RawDevice(c.Structure):
    _fields_=[("page",c.c_uint16),("usage",c.c_uint16),("flags",c.c_uint32),("hwnd",c.c_void_p)]
class RawHeader(c.Structure):
    _fields_=[("type",c.c_uint32),("size",c.c_uint32),("device",c.c_void_p),("param",c.c_size_t)]
class RawMouse(c.Structure):
    # Структура RAWMOUSE: USHORT + выравнивание + ULONG union, затем LONG.
    _fields_=[("flags",c.c_uint16),("buttons",c.c_uint32),("raw_buttons",c.c_uint32),("dx",c.c_int32),("dy",c.c_int32),("extra",c.c_uint32)]

class KeyboardSource:
    def __init__(self):
        if sys.platform!="win32":raise OSError("Требуется Windows")
        self.u=c.WinDLL("user32",use_last_error=True,winmode=0x800)
        self.u.GetAsyncKeyState.argtypes=[c.c_int];self.u.GetAsyncKeyState.restype=c.c_int16
        self.u.RegisterRawInputDevices.argtypes=[c.POINTER(RawDevice),c.c_uint32,c.c_uint32];self.u.RegisterRawInputDevices.restype=w.BOOL
        self.u.GetRawInputData.argtypes=[c.c_void_p,c.c_uint32,c.c_void_p,c.POINTER(c.c_uint32),c.c_uint32];self.u.GetRawInputData.restype=c.c_uint32
        self.registered=False;self.dx=0;self.dy=0
    def start(self,hwnd):
        if self.registered:return
        dev=RawDevice(1,2,0x100,hwnd) # INPUTSINK; не подавляем оригинальный мышиный ввод.
        if not self.u.RegisterRawInputDevices(c.byref(dev),1,c.sizeof(dev)):raise OSError(c.get_last_error(),"Не удалось включить чтение движения мыши")
        self.dx=self.dy=0;self.registered=True
    def stop(self):
        if self.registered:
            dev=RawDevice(1,2,1,None)
            self.u.RegisterRawInputDevices(c.byref(dev),1,c.sizeof(dev))
        self.registered=False;self.dx=self.dy=0
    def handle_raw(self,param):
        if not self.registered:return
        size=c.c_uint32();hsize=c.sizeof(RawHeader)
        if self.u.GetRawInputData(param,0x10000003,None,c.byref(size),hsize)!=0:return
        if not hsize+c.sizeof(RawMouse)<=size.value<=4096:return
        buf=c.create_string_buffer(size.value)
        if self.u.GetRawInputData(param,0x10000003,buf,c.byref(size),hsize)!=size.value:return
        header=RawHeader.from_buffer_copy(buf)
        if header.type!=0:return
        mouse=RawMouse.from_buffer_copy(buf,hsize)
        if mouse.flags&1:return # абсолютные координаты планшета не принимаем.
        self.dx=clamp(self.dx+mouse.dx,-100000,100000);self.dy=clamp(self.dy+mouse.dy,-100000,100000)
    def read(self,profile):
        dx,dy=self.dx,self.dy;self.dx=self.dy=0
        cache={}
        def down(key):
            if key not in cache:
                vk=MOUSE_KEYS.get(key,KEYS.get(key,0))
                cache[key]=bool(vk and self.u.GetAsyncKeyState(vk)&0x8000)
            return cache[key]
        return keyboard_state(profile.keyboard_input,down,(dx,dy) if profile.mouse_to_stick else (0,0),profile.mouse_scale)
