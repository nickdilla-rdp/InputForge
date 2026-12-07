"""Единый ввод контроллеров: SDL2 (HID/DirectInput/XInput), резервный WinMM/XInput.

Логические кнопки остаются совместимы с профилями предыдущих версий.
Никаких драйверов, перехвата системного ввода или виртуального геймпада.
"""
from dataclasses import dataclass, field, asdict
import ctypes as c
import ctypes.util
import json
import math
from pathlib import Path
import sys
from .core import State, clamp
from .windows import XInput, axis

# SDL_GameControllerButton: единый порядок независимо от производителя.
STANDARD_BUTTONS=("A","B","X","Y","Back","Guide","Start","LS","RS","LB","RB",
                  "D-pad Up","D-pad Down","D-pad Left","D-pad Right","Misc","Paddle1","Paddle2",
                  "Paddle3","Paddle4","Touchpad")
DS4_BUTTONS=("X","A","B","Y","LB","RB","LT","RT","Back","Start","LS","RS","Guide","Touchpad")
GENERIC_BUTTONS=("A","B","X","Y","LB","RB","Back","Start","LS","RS","Guide","Touchpad")
DIRECTIONS=((1,"D-pad Up"),(2,"D-pad Right"),(4,"D-pad Down"),(8,"D-pad Left"))

@dataclass(frozen=True)
class RawSample:
    axes: tuple = ()
    buttons: frozenset = frozenset()
    hats: tuple = ()

@dataclass(frozen=True)
class Device:
    id: str
    name: str
    family: str
    backend: str
    guid: str
    mapped: bool
    axes: int = 0
    buttons: int = 0
    hats: int = 0
    @property
    def caption(self):
        return self.name + (" · "+self.backend if self.backend else "")

def family_for(name, controller_type=0):
    n=name.casefold()
    if controller_type in (3,4,7) or any(x in n for x in ("wireless controller","dualshock","dualsense","playstation","ps4","ps5","sony")):return "ps"
    if controller_type in (5,11,12,13) or any(x in n for x in ("nintendo","joy-con","switch pro")):return "switch"
    if controller_type in (1,2) or "xbox" in n or "xinput" in n:return "xbox"
    return "generic"

@dataclass
class RawLayout:
    axes: tuple = (0,1,2,3)
    invert: tuple = (False,True,False,True) # канонический Y вверх
    buttons: dict = field(default_factory=dict)
    hat: int = 0
    trigger_axes: tuple = (-1,-1)
    trigger_rest: tuple = (-1.,-1.)
    trigger_full: tuple = (1.,1.)
    def validate(self):
        from .core import BUTTONS
        if len(self.axes)!=4 or any(type(x)!=int or not -1<=x<64 for x in self.axes):raise ValueError("Оси")
        if len(self.invert)!=4 or any(type(x)!=bool for x in self.invert):raise ValueError("Инверсия")
        if type(self.hat)!=int or not -1<=self.hat<16:raise ValueError("Крестовина")
        if len(self.trigger_axes)!=2 or any(type(v)!=int or not -1<=v<64 for v in self.trigger_axes):raise ValueError("Оси триггеров")
        if len(self.trigger_rest)!=2 or len(self.trigger_full)!=2 or any(type(v) not in (float,int) or not math.isfinite(v) or not -1<=v<=1 for v in (*self.trigger_rest,*self.trigger_full)):raise ValueError("Диапазоны триггеров")
        if any(a>=0 and abs(f-r)<.1 for a,r,f in zip(self.trigger_axes,self.trigger_rest,self.trigger_full)):raise ValueError("Нейтраль и полное нажатие должны различаться")
        for k,v in self.buttons.items():
            if k not in BUTTONS or type(v)!=int or not 0<=v<128:raise ValueError("Кнопка")
        return self
    @classmethod
    def default(cls, device):
        ds4=device.family=="ps"
        order=DS4_BUTTONS if ds4 else GENERIC_BUTTONS
        # Неизвестные аналоговые триггеры не активируем автоматически: их
        # ненулевая нейтраль могла бы вызвать случайное нажатие мыши.
        axes=(0,1,2,5) if ds4 and device.axes>=6 else (0,1,2,3)
        return cls(tuple(a if a<device.axes else -1 for a in axes),
                   (False,True,False,True),{k:i for i,k in enumerate(order) if i<device.buttons},
                   0 if device.hats else -1)
    def state(self, raw):
        values=[(raw.axes[i] if 0<=i<len(raw.axes) else 0.)*(-1 if inv else 1) for i,inv in zip(self.axes,self.invert)]
        pressed={k for k,i in self.buttons.items() if i in raw.buttons}
        h=raw.hats[self.hat] if 0<=self.hat<len(raw.hats) else 0
        pressed.update(k for bit,k in DIRECTIONS if h&bit)
        triggers=[]
        for k,i,r,f in zip(("LT","RT"),self.trigger_axes,self.trigger_rest,self.trigger_full):
            if 0<=i<len(raw.axes):
                pressed.discard(k);triggers.append(clamp((raw.axes[i]-r)/(f-r),0.,1.))
            else:triggers.append(float(k in pressed))
        triggers=tuple(triggers)
        return State(frozenset(pressed),tuple(values[:2]),tuple(values[2:]),triggers)

class LayoutStore:
    def __init__(self,path):
        self.path=Path(path);self.items={}
        try:
            data=json.loads(self.path.read_text(encoding="utf-8"))
            for k,v in data.items():self.items[k]=RawLayout(**v).validate()
        except (OSError,ValueError,TypeError,AttributeError):pass
    def get(self,device):return self.items.get(device.guid,RawLayout.default(device))
    def save(self,device,layout):
        layout.validate();self.items[device.guid]=layout
        self.path.parent.mkdir(parents=True,exist_ok=True)
        temp=self.path.with_suffix(".tmp");temp.write_text(json.dumps({k:asdict(v) for k,v in self.items.items()},ensure_ascii=False,indent=2),encoding="utf-8");temp.replace(self.path)

class GUID(c.Structure):
    _fields_=[("data",c.c_uint8*16)]

def load_sdl():
    # В сборке DLL лежит в проверенной папке приложения, а не берётся из PATH.
    if sys.platform=="win32":
        frozen=Path(getattr(sys,"_MEIPASS",Path(__file__).parent.parent))/"assets"/"sdl"/"SDL2.dll"
        if frozen.is_file():return c.CDLL(str(frozen))
        import sdl2dll
        files=list(Path(sdl2dll.__file__).resolve().parent.rglob("SDL2.dll"))
        if not files:raise OSError("SDL2.dll не найдена")
        return c.CDLL(str(files[0]))
    path=ctypes.util.find_library("SDL2-2.0") or ctypes.util.find_library("SDL2")
    if not path:raise OSError("SDL2 недоступна")
    return c.CDLL(path)

class SDL:
    INIT=0x200|0x2000
    def __init__(self):
        self.lib=load_sdl();self.opened={};self.closed=False;self.gyros=set()
        specs={
            "SetHint":(c.c_int,[c.c_char_p,c.c_char_p]),"InitSubSystem":(c.c_int,[c.c_uint32]),
            "QuitSubSystem":(None,[c.c_uint32]),"GetError":(c.c_char_p,[]),"JoystickUpdate":(None,[]),
            "PumpEvents":(None,[]),"FlushEvents":(None,[c.c_uint32,c.c_uint32]),
            "JoystickEventState":(c.c_int,[c.c_int]),"GameControllerEventState":(c.c_int,[c.c_int]),
            "NumJoysticks":(c.c_int,[]),"JoystickGetDeviceInstanceID":(c.c_int32,[c.c_int]),
            "JoystickGetDeviceGUID":(GUID,[c.c_int]),"JoystickNameForIndex":(c.c_char_p,[c.c_int]),
            "JoystickOpen":(c.c_void_p,[c.c_int]),"JoystickClose":(None,[c.c_void_p]),
            "JoystickGetAttached":(c.c_int,[c.c_void_p]),"JoystickNumAxes":(c.c_int,[c.c_void_p]),
            "JoystickNumButtons":(c.c_int,[c.c_void_p]),"JoystickNumHats":(c.c_int,[c.c_void_p]),
            "JoystickGetAxis":(c.c_int16,[c.c_void_p,c.c_int]),"JoystickGetButton":(c.c_uint8,[c.c_void_p,c.c_int]),
            "JoystickGetHat":(c.c_uint8,[c.c_void_p,c.c_int]),"IsGameController":(c.c_int,[c.c_int]),
            "GameControllerOpen":(c.c_void_p,[c.c_int]),"GameControllerClose":(None,[c.c_void_p]),
            "GameControllerGetJoystick":(c.c_void_p,[c.c_void_p]),"GameControllerGetType":(c.c_int,[c.c_void_p]),
            "GameControllerGetAxis":(c.c_int16,[c.c_void_p,c.c_int]),"GameControllerGetButton":(c.c_uint8,[c.c_void_p,c.c_int]),
            "GameControllerHasButton":(c.c_int,[c.c_void_p,c.c_int]),
        }
        for n,(restype,args) in specs.items():
            f=getattr(self.lib,"SDL_"+n);f.restype=restype;f.argtypes=args;setattr(self,n,f)
        sensor_specs={
            "GameControllerHasSensor":(c.c_int,[c.c_void_p,c.c_int]),
            "GameControllerSetSensorEnabled":(c.c_int,[c.c_void_p,c.c_int,c.c_int]),
            "GameControllerGetSensorData":(c.c_int,[c.c_void_p,c.c_int,c.POINTER(c.c_float),c.c_int]),
            "GameControllerGetNumTouchpads":(c.c_int,[c.c_void_p]),
            "GameControllerGetNumTouchpadFingers":(c.c_int,[c.c_void_p,c.c_int]),
            "GameControllerRumble":(c.c_int,[c.c_void_p,c.c_uint16,c.c_uint16,c.c_uint32]),
            "GameControllerSetLED":(c.c_int,[c.c_void_p,c.c_uint8,c.c_uint8,c.c_uint8]),
            "JoystickRumble":(c.c_int,[c.c_void_p,c.c_uint16,c.c_uint16,c.c_uint32]),
            "JoystickSetLED":(c.c_int,[c.c_void_p,c.c_uint8,c.c_uint8,c.c_uint8]),
            "GameControllerGetTouchpadFinger":(c.c_int,[c.c_void_p,c.c_int,c.c_int,c.POINTER(c.c_uint8),c.POINTER(c.c_float),c.POINTER(c.c_float),c.POINTER(c.c_float)])
        }
        for n,(restype,args) in sensor_specs.items():
            f=getattr(self.lib,"SDL_"+n,None)
            if f:f.restype=restype;f.argtypes=args
            setattr(self,n,f)
        self.SetHint(b"SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS",b"1")
        if self.InitSubSystem(self.INIT)!=0:raise OSError(self.error())
        self.JoystickEventState(0);self.GameControllerEventState(0)
    def error(self):return (self.GetError() or b"SDL2").decode("utf-8","replace")
    def pump(self):
        self.PumpEvents();self.JoystickUpdate();self.FlushEvents(0x600,0x65f)
    def scan(self, allowed_ids=None):
        self.pump();found=[]
        for index in range(max(0,self.NumJoysticks())):
            id=self.JoystickGetDeviceInstanceID(index)
            if id<0:continue
            key="sdl:"+str(id)
            if allowed_ids is not None and key not in allowed_ids:continue
            if key not in self.opened:
                controller=self.GameControllerOpen(index) if self.IsGameController(index) else None
                joy=self.GameControllerGetJoystick(controller) if controller else self.JoystickOpen(index)
                if not joy:
                    if controller:self.GameControllerClose(controller)
                    continue
                name=(self.JoystickNameForIndex(index) or b"Gamepad").decode("utf-8","replace")
                guid=bytes(self.JoystickGetDeviceGUID(index).data).hex()
                typ=self.GameControllerGetType(controller) if controller else 0
                d=Device(key,name,family_for(name,typ),"SDL2" if controller else "HID",guid,bool(controller),
                         max(0,self.JoystickNumAxes(joy)),max(0,self.JoystickNumButtons(joy)),max(0,self.JoystickNumHats(joy)))
                self.opened[key]=(d,joy,controller)
                if controller and self.GameControllerHasSensor and self.GameControllerSetSensorEnabled and self.GameControllerGetSensorData and self.GameControllerHasSensor(controller,2):
                    if self.GameControllerSetSensorEnabled(controller,2,1)==0:self.gyros.add(key)
            found.append(self.opened[key][0])
        for key in list(self.opened):
            if key not in {d.id for d in found}:self._close(key)
        return found
    def _close(self,key):
        _,joy,pad=self.opened.pop(key);self.gyros.discard(key)
        if pad:self.GameControllerClose(pad)
        else:self.JoystickClose(joy)
    def raw(self,key):
        if key not in self.opened:return None
        d,joy,_=self.opened[key]
        if not self.JoystickGetAttached(joy):return None
        return RawSample(tuple(axis(self.JoystickGetAxis(joy,i)) for i in range(min(d.axes,64))),
                         frozenset(i for i in range(min(d.buttons,128)) if self.JoystickGetButton(joy,i)),
                         tuple(self.JoystickGetHat(joy,i) for i in range(min(d.hats,16))))
    def read(self,device,layout):
        item=self.opened.get(device.id)
        if not item:return None
        _,joy,pad=item
        if not self.JoystickGetAttached(joy):return None
        if not pad:
            raw=self.raw(device.id);return layout.state(raw) if raw is not None else None
        buttons=frozenset(k for i,k in enumerate(STANDARD_BUTTONS) if self.GameControllerGetButton(pad,i))
        a=[self.GameControllerGetAxis(pad,i) for i in range(6)]
        gyro=();touch=()
        if device.id in self.gyros:
            values=(c.c_float*3)()
            if self.GameControllerGetSensorData(pad,2,values,3)==0 and all(math.isfinite(v) for v in values):
                gyro=tuple(clamp(v,-20.,20.) for v in values)
        if self.GameControllerGetNumTouchpads and self.GameControllerGetNumTouchpadFingers and self.GameControllerGetTouchpadFinger and self.GameControllerGetNumTouchpads(pad)>0 and self.GameControllerGetNumTouchpadFingers(pad,0)>0:
            held=c.c_uint8();x=c.c_float();y=c.c_float();pressure=c.c_float()
            if self.GameControllerGetTouchpadFinger(pad,0,0,c.byref(held),c.byref(x),c.byref(y),c.byref(pressure))==0 and held.value and all(math.isfinite(v) for v in (x.value,y.value)):
                touch=(clamp(x.value,0.,1.),clamp(y.value,0.,1.))
        return State(buttons,(axis(a[0]),-axis(a[1])),(axis(a[2]),-axis(a[3])),
                     (clamp(a[4]/32767,0.,1.),clamp(a[5]/32767,0.,1.)),gyro,touch)
    def feedback(self,key,*,rumble=None,led=None):
        if key not in self.opened:return False
        _,joy,pad=self.opened[key]
        if not self.JoystickGetAttached(joy):return False
        f=(self.GameControllerRumble if pad else self.JoystickRumble) if rumble is not None else (self.GameControllerSetLED if pad else self.JoystickSetLED)
        if f is None:return False
        return f(pad or joy,*(rumble if rumble is not None else led))==0
    def close(self):
        if self.closed:return
        for key in list(self.opened):self._close(key)
        self.QuitSubSystem(self.INIT);self.closed=True

class WinMM:
    """Резервная совместимость с устройствами, видимыми в joy.cpl."""
    class Info(c.Structure):
        _fields_=[(n,c.c_uint32) for n in ("size","flags","x","y","z","r","u","v","buttons","button","pov","reserved1","reserved2")]
    class Caps(c.Structure):
        _fields_=[("mid",c.c_uint16),("pid",c.c_uint16),("name",c.c_wchar*32)]+[(n,c.c_uint32) for n in
            ("xmin","xmax","ymin","ymax","zmin","zmax","buttons","periodmin","periodmax","rmin","rmax","umin","umax","vmin","vmax","caps","maxaxes","axes","maxbuttons")]+[("registry",c.c_wchar*32),("oem",c.c_wchar*260)]
    def __init__(self):
        if sys.platform!="win32":raise OSError("WinMM: только Windows")
        self.dll=c.WinDLL("winmm",winmode=0x800);self.caps={};self.ids={}
        self.dll.joyGetNumDevs.restype=c.c_uint32
        self.dll.joyGetPosEx.argtypes=[c.c_uint32,c.POINTER(self.Info)];self.dll.joyGetPosEx.restype=c.c_uint32
        self.dll.joyGetDevCapsW.argtypes=[c.c_size_t,c.POINTER(self.Caps),c.c_uint32];self.dll.joyGetDevCapsW.restype=c.c_uint32
    def position(self,index):
        p=self.Info();p.size=c.sizeof(p);p.flags=0xff
        return p if self.dll.joyGetPosEx(index,c.byref(p))==0 else None
    def name(self,index,caps):
        try:
            import winreg
            base=r"System\CurrentControlSet\Control\MediaProperties\PrivateProperties\Joystick"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,base+r"\CurrentJoystickSettings") as h:
                oem,_=winreg.QueryValueEx(h,f"Joystick{index+1}OEMName")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,base+"\\OEM\\"+oem) as h:return winreg.QueryValueEx(h,"OEMName")[0]
        except OSError:return caps.name or f"Gamepad {index+1}"
    def scan(self):
        found=[]
        for i in range(min(self.dll.joyGetNumDevs(),32)):
            if self.position(i) is None:continue
            caps=self.Caps()
            if self.dll.joyGetDevCapsW(i,c.byref(caps),c.sizeof(caps)):continue
            n=self.name(i,caps);key=f"winmm:{i}";self.ids[key]=i;self.caps[key]=caps
            # Порядок осей WinMM иной: X,Y,Z,R,U,V. R — четвёртая ось.
            family=family_for(n)
            d=Device(key,n,family,"WinMM",f"winmm:{caps.mid}:{caps.pid}:{n}",False,min(caps.axes,6),min(caps.buttons,32),int(bool(caps.caps&0x10)))
            found.append(d)
        return found
    def raw(self,key):
        if key not in self.ids:return None
        p=self.position(self.ids[key])
        if p is None:return None
        cap=self.caps[key];axes=[]
        for k in ("x","y","z","r","u","v")[:min(cap.axes,6)]:
            lo,hi=getattr(cap,k+"min"),getattr(cap,k+"max")
            axes.append(clamp(2*(getattr(p,k)-lo)/(hi-lo)-1,-1.,1.) if hi>lo else 0.)
        angle=p.pov
        hat=(1,3,2,6,4,12,8,9)[((angle+2250)//4500)%8] if angle<36000 else 0
        return RawSample(tuple(axes),frozenset(i for i in range(min(cap.buttons,32)) if p.buttons&(1<<i)),(hat,) if cap.caps&0x10 else ())
    def read(self,device,layout):
        raw=self.raw(device.id);return layout.state(raw) if raw is not None else None

class Controllers:
    def __init__(self, directory):
        self.layouts=LayoutStore(Path(directory)/"device-mappings.json");self.sdl=None;self.winmm=None;self.xinput=None;self.devices=[];self.error=""
        try:self.sdl=SDL()
        except (OSError,ImportError,AttributeError) as exc:self.error="SDL2: "+str(exc)
        try:self.winmm=WinMM()
        except OSError:pass
        try:self.xinput=XInput()
        except OSError:pass
    def scan(self, allowed_ids=None):
        if allowed_ids is not None:
            # During the native-driver lab never open newly enumerated SDL devices
            # and never fall back to reusable XInput/WinMM slot numbers.
            self.devices=self.sdl.scan(allowed_ids) if self.sdl else []
            return self.devices
        devices=self.sdl.scan() if self.sdl else []
        if not devices and self.xinput:
            devices=[Device(f"xinput:{i}",f"Xbox / XInput {i+1}","xbox","XInput",f"xinput:{i}",True) for i in range(4) if self.xinput.read(i) is not None]
        if not devices and self.winmm:devices=self.winmm.scan()
        self.devices=devices;return devices
    def pump(self):
        if self.sdl:self.sdl.pump()
    def get(self,key):return next((x for x in self.devices if x.id==key),None)
    def read(self,key):
        d=self.get(key)
        if not d:return None
        if key.startswith("sdl:"):return self.sdl.read(d,self.layouts.get(d))
        if key.startswith("winmm:"):return self.winmm.read(d,self.layouts.get(d))
        return self.xinput.read(int(key.split(":")[1]))
    def raw(self,key):
        if key.startswith("sdl:") and self.sdl:return self.sdl.raw(key)
        if key.startswith("winmm:") and self.winmm:return self.winmm.raw(key)
        return None
    def feedback(self,key,*,rumble=None,led=None):
        if key and key.startswith("sdl:") and self.sdl:return self.sdl.feedback(key,rumble=rumble,led=led)
        if key and key.startswith("xinput:") and self.xinput and rumble is not None:return self.xinput.rumble(int(key.split(":")[1]),*rumble[:2])
        return False
    def close(self):
        if self.sdl:self.sdl.close()
