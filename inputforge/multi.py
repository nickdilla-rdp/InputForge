"""Независимые профили физических устройств и безопасное совместное владение клавишами."""
import copy
from .core import Engine
from .virtual import VirtualEngine,VirtualDevice

class SharedKeys:
    def __init__(self,output):
        self.output=output;self.owners={}
    def channel(self,owner):return KeyChannel(self,owner)
    def key(self,owner,key,down):
        held=self.owners.get(key,set())
        if down:
            if owner in held:return
            if not held:self.output.key(key,True)
            self.owners.setdefault(key,set()).add(owner)
        elif owner in held:
            if len(held)==1:
                self.output.key(key,False);self.owners.pop(key,None)
            else:held.remove(owner)
    def release(self,owner):
        errors=[]
        for key in list(self.owners):
            try:self.key(owner,key,False)
            except OSError as exc:errors.append(exc)
        if errors:raise errors[0]

class KeyChannel:
    def __init__(self,shared,owner):self.shared=shared;self.owner=owner
    def key(self,key,down):self.shared.key(self.owner,key,down)
    def move(self,dx,dy):self.shared.output.move(dx,dy)
    def scroll(self,dx,dy):self.shared.output.scroll(dx,dy)

class MultiEngine:
    """Каждый вход имеет собственный движок, слой, профиль и виртуальное устройство.

    SDL/Windows и feedback вызываются владельцем на основном потоке.
    При отключении одного устройства остальные не останавливаются.
    """
    active_layer=None
    def __init__(self,assignments,profiles,keyboard_output,virtual_factory=VirtualDevice,wait_neutral=True):
        self.profiles=copy.deepcopy(profiles);self.assignments=dict(assignments);self.engines={}
        self.shared=SharedKeys(keyboard_output);self.virtual_factory=virtual_factory;self.errors=[]
        try:
            for device,profile_id in assignments.items():
                self.engines[device]=self.create(device,profile_id,wait_neutral)
        except BaseException:
            self.close();raise
    def create(self,device,profile_id,wait_neutral=True,previous=None):
        p=copy.deepcopy(self.profiles[profile_id]);p.validate()
        if p.output_mode=="keyboard":
            return Engine(self.shared.channel(device),p,wait_neutral)
        virtual=previous if previous is not None else self.virtual_factory(p.output_mode)
        try:return VirtualEngine(virtual,p,wait_neutral)
        except BaseException:virtual.close();raise
    def remove(self,device):
        e=self.engines.get(device)
        if e is None:return
        if isinstance(e,VirtualEngine):e.close()
        else:
            e.reset();self.shared.release(device)
        self.engines.pop(device,None)
    def close(self):
        errors=[]
        for device in list(self.engines):
            try:self.remove(device)
            except OSError as exc:errors.append(exc)
        if errors:raise errors[0]
    def switch(self,device,action):
        old=self.assignments[device];ids=list(self.profiles)
        target=ids[(ids.index(old)+(1 if action=="next" else -1))%len(ids)] if action in ("next","previous") else action
        e=self.engines[device]
        if target not in self.profiles or target==old:e.wait_neutral=True;return
        same=e.profile.output_mode==self.profiles[target].output_mode;reuse=e.output if same and isinstance(e,VirtualEngine) else None
        try:
            e.reset()
            if isinstance(e,VirtualEngine) and not same:e.close()
            self.engines[device]=self.create(device,target,previous=reuse)
            self.assignments[device]=target
        except (OSError,ValueError) as exc:
            self.errors.append((device,str(exc)))
            # На ошибке создания нового выхода восстанавливаем исходный.
            try:self.engines[device]=self.create(device,old,previous=reuse)
            except (OSError,ValueError):
                self.engines.pop(device,None);self.shared.release(device)
    def tick(self,read,now=None):
        for device,e in list(self.engines.items()):
            state=read(device)
            if state is None:
                self.remove(device);continue
            action=e.tick(state,now)
            if action:self.switch(device,action)
        return bool(self.engines)
    def feedback(self):
        for device,e in self.engines.items():
            if isinstance(e,VirtualEngine):
                large,small,color=getattr(e.output,"feedback_state",(0,0,None))
                p=e.profile
                yield device,(round(large*p.rumble_scale),round(small*p.rumble_scale),400),tuple(p.led_color) if p.led_color else color
