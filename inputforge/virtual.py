"""Необязательный виртуальный выход Xbox 360 / DS4 через ViGEmClient.

Драйвер ядра не загружается и не устанавливается приложением. Используется
только собранная из закреплённых официальных исходников клиентская DLL.
"""
import copy
import ctypes as c
import sys
import time
from pathlib import Path
from .core import Binding, Engine, State, clamp, source_buttons, VIRTUAL_BUTTONS
from .windows import MASKS

SUCCESS=0x20000000
DRIVER_URL="https://github.com/nefarius/ViGEmBus/releases/tag/v1.22.0"
DRIVER_INSTALLER="https://github.com/nefarius/ViGEmBus/releases/download/v1.22.0/ViGEmBus_1.22.0_x64_x86_arm64.exe"

class DriverError(OSError):
    def __init__(self,code):
        self.code=code
        messages={
            0xE0000001:"ViGEmBus не обнаружен. Установите официальный драйвер и повторите попытку.",
            0xE0000008:"Версия ViGEmBus несовместима. Проверьте установленную версию драйвера.",
            0xE0000009:"Не удалось получить доступ к ViGEmBus. Проверьте состояние драйвера и перезагрузите Windows.",
        }
        super().__init__(messages.get(code,"Не удалось подключиться к виртуальному драйверу.")+f" (0x{code:08X})")

DIGITAL=tuple(k for k in VIRTUAL_BUTTONS if k not in ("LT","RT") and not k.startswith(("Left ","Right ")))
XBOX_MASK={name:mask for mask,name in MASKS.items()}|{"Guide":0x0400}
DS4_MASK={"X":1<<4,"A":1<<5,"B":1<<6,"Y":1<<7,"LB":1<<8,"RB":1<<9,"LT":1<<10,"RT":1<<11,"Back":1<<12,"Start":1<<13,"LS":1<<14,"RS":1<<15}

class Lightbar(c.Structure):
    _fields_=[("r",c.c_uint8),("g",c.c_uint8),("b",c.c_uint8)]

def callback_type(kind):
    convention=getattr(c,"WINFUNCTYPE",c.CFUNCTYPE)
    return convention(None,c.c_void_p,c.c_void_p,c.c_uint8,c.c_uint8,c.c_uint8 if kind=="xbox" else Lightbar,c.c_void_p)

class XUSBReport(c.Structure):
    _fields_=[("buttons",c.c_uint16),("lt",c.c_uint8),("rt",c.c_uint8),("lx",c.c_int16),("ly",c.c_int16),("rx",c.c_int16),("ry",c.c_int16)]

class DS4Report(c.Structure):
    _fields_=[("lx",c.c_uint8),("ly",c.c_uint8),("rx",c.c_uint8),("ry",c.c_uint8),("buttons",c.c_uint16),("special",c.c_uint8),("lt",c.c_uint8),("rt",c.c_uint8)]

def _axis(x):return round(clamp(x,-1,1)*(32768 if x<0 else 32767))
def _byte_axis(x):
    x=clamp(x,-1,1)
    return round(128+x*(128 if x<0 else 127))
def _trigger(x):return round(clamp(x,0,1)*255)

def xbox_report(state):
    return XUSBReport(sum(mask for k,mask in XBOX_MASK.items() if k in state.buttons),
        *map(_trigger,state.triggers),*map(_axis,state.left),*map(_axis,state.right))

def ds4_report(state):
    pressed=set(state.buttons)
    if state.triggers[0]>.0:pressed.add("LT")
    if state.triggers[1]>.0:pressed.add("RT")
    dx=int("D-pad Right" in pressed)-int("D-pad Left" in pressed)
    dy=int("D-pad Up" in pressed)-int("D-pad Down" in pressed)
    hat={(0,1):0,(1,1):1,(1,0):2,(1,-1):3,(0,-1):4,(-1,-1):5,(-1,0):6,(-1,1):7,(0,0):8}[dx,dy]
    mask=sum(bit for key,bit in DS4_MASK.items() if key in pressed)|hat
    special=int("Guide" in pressed)|2*int("Touchpad" in pressed)
    return DS4Report(_byte_axis(state.left[0]),_byte_axis(-state.left[1]),
        _byte_axis(state.right[0]),_byte_axis(-state.right[1]),mask,special,*map(_trigger,state.triggers))

def load_client():
    if sys.platform!="win32":raise OSError("Виртуальный геймпад доступен только в Windows.")
    base=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))
    dll=base/"assets"/"virtual"/"ViGEmClient.dll"
    if not dll.is_file():raise OSError("Клиентская библиотека виртуального выхода не включена в эту сборку.")
    lib=c.CDLL(str(dll))
    specs={
        "alloc":(c.c_void_p,[]),"free":(None,[c.c_void_p]),
        "connect":(c.c_uint32,[c.c_void_p]),"disconnect":(None,[c.c_void_p]),
        "target_x360_alloc":(c.c_void_p,[]),"target_ds4_alloc":(c.c_void_p,[]),
        "target_free":(None,[c.c_void_p]),"target_add":(c.c_uint32,[c.c_void_p,c.c_void_p]),
        "target_remove":(c.c_uint32,[c.c_void_p,c.c_void_p]),
        "target_x360_update":(c.c_uint32,[c.c_void_p,c.c_void_p,XUSBReport]),
        "target_ds4_update":(c.c_uint32,[c.c_void_p,c.c_void_p,DS4Report]),
    }
    for n,(ret,args) in specs.items():
        f=getattr(lib,"vigem_"+n);f.restype=ret;f.argtypes=args
    for kind,prefix in (("xbox","x360"),("ds4","ds4")):
        register=getattr(lib,"vigem_target_"+prefix+"_register_notification",None)
        unregister=getattr(lib,"vigem_target_"+prefix+"_unregister_notification",None)
        if register and unregister:
            register.argtypes=[c.c_void_p,c.c_void_p,callback_type(kind),c.c_void_p];register.restype=c.c_uint32
            unregister.argtypes=[c.c_void_p];unregister.restype=None
    return lib

def check_driver(lib=None):
    """Проверка реального подключения к шине без создания виртуального геймпада."""
    lib=lib or load_client()
    client=lib.vigem_alloc()
    if not client:raise OSError("Не удалось создать клиент виртуального контроллера")
    try:
        code=lib.vigem_connect(client)
        if code!=SUCCESS:raise DriverError(code)
        lib.vigem_disconnect(client)
    finally:lib.vigem_free(client)


class VirtualDevice:
    def __init__(self,kind,lib=None):
        if kind not in ("xbox","ds4"):raise ValueError("Тип виртуального контроллера")
        self.kind=kind;self.lib=lib or load_client();self.client=None;self.target=None;self.connected=False;self.added=False;self.feedback_state=(0,0,None);self.callback=None;self.registered=False
        try:
            self.client=self.lib.vigem_alloc()
            if not self.client:raise OSError("Не удалось создать клиент виртуального контроллера")
            code=self.lib.vigem_connect(self.client)
            if code!=SUCCESS:raise DriverError(code)
            self.connected=True
            self.target=(self.lib.vigem_target_x360_alloc if kind=="xbox" else self.lib.vigem_target_ds4_alloc)()
            if not self.target:raise OSError("Не удалось создать виртуальный контроллер")
            code=self.lib.vigem_target_add(self.client,self.target)
            if code!=SUCCESS:raise OSError(f"Ошибка подключения виртуального контроллера: 0x{code:08X}")
            self.added=True;self.last=None;self.last_send=0.;self.send(State())
            # Callback only writes a small immutable tuple. SDL/UI calls stay on the Qt thread.
            if lib is None:
                prefix="x360" if kind=="xbox" else "ds4"
                register=getattr(self.lib,"vigem_target_"+prefix+"_register_notification",None)
                if register:
                    def receive(_client,_target,large,small,indicator,_user):
                        color=(indicator.r,indicator.g,indicator.b) if kind=="ds4" else None
                        self.feedback_state=(large*257,small*257,color)
                    self.callback=callback_type(kind)(receive)
                    self.registered=register(self.client,self.target,self.callback,None)==SUCCESS
                    if not self.registered:self.callback=None
        except BaseException:
            self.close();raise
    def send(self,state):
        if not self.added:raise OSError("Виртуальный контроллер отключён")
        report=(xbox_report if self.kind=="xbox" else ds4_report)(state)
        payload=bytes(report)
        if payload==self.last and time.monotonic()-self.last_send<.25:return
        f=self.lib.vigem_target_x360_update if self.kind=="xbox" else self.lib.vigem_target_ds4_update
        code=f(self.client,self.target,report)
        if code!=SUCCESS:raise OSError(f"Виртуальный контроллер: ошибка передачи 0x{code:08X}")
        self.last=payload;self.last_send=time.monotonic()
    def close(self):
        try:
            if self.added:
                if self.registered:
                    prefix="x360" if self.kind=="xbox" else "ds4"
                    getattr(self.lib,"vigem_target_"+prefix+"_unregister_notification")(self.target)
                    self.registered=False;self.callback=None
                try:self.send(State())
                except OSError:pass
                self.lib.vigem_target_remove(self.client,self.target)
        finally:
            self.added=False
            if self.target:self.lib.vigem_target_free(self.target);self.target=None
            if self.connected:self.lib.vigem_disconnect(self.client);self.connected=False
            if self.client:self.lib.vigem_free(self.client);self.client=None

class VirtualKeys:
    def __init__(self):self.held=set()
    def key(self,key,down):
        if not key.startswith("V:"):raise OSError("Виртуальный выход не отправляет клавиши Windows")
        if down:self.held.add(key[2:])
        else:self.held.discard(key[2:])
    def move(self,*_):pass

def virtual_binding(profile,key):
    if key in profile.virtual_bindings:return profile.virtual_bindings[key]
    if key in DIGITAL and not (profile.output_mode=="xbox" and key=="Touchpad"):return Binding("V:"+key)
    return Binding()

class VirtualEngine:
    """Режим прямого аналогового входа с независимыми переопределениями."""
    def __init__(self,device,profile,wait_neutral=False):
        self.output=device;self.profile=profile.validate();self.keys=VirtualKeys()
        compiled=copy.deepcopy(profile)
        compiled.bindings={k:Binding("V:"+k) for k in DIGITAL if not (device.kind=="xbox" and k=="Touchpad")}
        compiled.bindings.update(profile.virtual_bindings);compiled.mouse_enabled=False;compiled.gyro_mouse=False;compiled.touch_mouse=False
        self.engine=Engine(self.keys,compiled,wait_neutral=wait_neutral,virtual_layers=True)
        overridden={k for src in profile.virtual_bindings for k in source_buttons(src)}
        self.overridden=overridden
        self.trigger_pass=tuple(k not in overridden for k in ("LT","RT"))
    @property
    def wait_neutral(self):return self.engine.wait_neutral
    @wait_neutral.setter
    def wait_neutral(self,value):self.engine.wait_neutral=value
    def reset(self):
        self.engine.reset();self.keys.held.clear();self.output.send(State())
    def close(self):
        try:self.reset()
        finally:self.output.close()
    def tick(self,state,now=None):
        if state is None:self.reset();return
        waiting=self.engine.wait_neutral
        action=self.engine.tick(state,now)
        if action or waiting:
            self.output.send(State());return action
        held=self.keys.held
        overridden=set(self.overridden)|self.engine.layer_consumed
        if self.engine.active_layer is not None:
            overridden.update(k for source in self.profile.layers[self.engine.active_layer].virtual_bindings for k in source_buttons(source))
        def axis_pair(prefix,analog):
            def component(value,positive,negative):
                pos=prefix+" "+positive;neg=prefix+" "+negative
                if pos in held or neg in held:return float(int(pos in held)-int(neg in held))
                if (value>0 and pos in overridden) or (value<0 and neg in overridden):return 0.
                return value
            return component(analog[0],"Right","Left"),component(analog[1],"Up","Down")
        sticks=(axis_pair("Left",state.left),axis_pair("Right",state.right))
        triggers=tuple(max(float(k in held),state.triggers[i] if k not in overridden else 0.) for i,k in enumerate(("LT","RT")))
        self.output.send(State(frozenset(k for k in held if k in DIGITAL),*sticks,triggers))
