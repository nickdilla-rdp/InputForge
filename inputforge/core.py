"""Профили и независимый от ОС движок переназначения ввода."""
from dataclasses import dataclass, field, asdict
from pathlib import Path
import json
import math
import time
import uuid

BUTTONS = ("A", "B", "X", "Y", "LB", "RB", "LT", "RT", "LS", "RS", "Back", "Start",
           "D-pad Up", "D-pad Down", "D-pad Left", "D-pad Right", "Left Up", "Left Down",
           "Left Left", "Left Right", "Right Up", "Right Down", "Right Left", "Right Right",
           "Guide", "Touchpad", "Misc", "Paddle1", "Paddle2", "Paddle3", "Paddle4")
from .keydefs import KEYS, TARGETS, MODIFIERS
MODES = ("hold", "toggle", "turbo", "long", "double")
VIRTUAL_BUTTONS=tuple(k for k in BUTTONS if k not in ("Misc","Paddle1","Paddle2","Paddle3","Paddle4"))
VIRTUAL_TARGETS=frozenset("V:"+k for k in VIRTUAL_BUTTONS)
OUTPUT_MODES=("keyboard","xbox","ds4")

def split_targets(value):
    return tuple(dict.fromkeys(x.strip() for x in value.split("+") if x.strip()))
def source_buttons(source):
    return tuple(source.split("+"))

def chord_key(keys):
    keys=set(keys)
    if not keys or not keys.issubset(BUTTONS):
        raise ValueError("Неизвестная кнопка")
    return "+".join(k for k in BUTTONS if k in keys)

def clamp(n, a, b):
    return max(a, min(b, n))
@dataclass
class Binding:
    target: str = ""
    mode: str = "hold"
    delay_ms: int = 350
    profile_id: str = ""
    sequence: list = field(default_factory=list)
    def validate(self):
        if not isinstance(self.target, str) or any(x not in TARGETS and x not in VIRTUAL_TARGETS for x in split_targets(self.target)):
            raise ValueError("Неподдерживаемая клавиша назначения")
        if not isinstance(self.sequence,list) or len(self.sequence)>32:raise ValueError("Последовательность: до 32 шагов")
        if self.sequence:
            if self.target or self.profile_id or self.mode not in ("hold","long","double"):
                raise ValueError("Последовательность запускается однократно нажатиями.")
            total=0
            for step in self.sequence:
                if not isinstance(step,dict) or set(step)!={"target","hold_ms","pause_ms"}:raise ValueError("Некорректный шаг")
                target=step["target"];hold=step["hold_ms"];pause=step["pause_ms"]
                if not isinstance(target,str) or not split_targets(target) or any(k not in TARGETS and k not in VIRTUAL_TARGETS for k in split_targets(target)):
                    raise ValueError("Недопустимое действие в последовательности")
                if type(hold)!=int or type(pause)!=int or not 10<=hold<=10000 or not 0<=pause<=10000:raise ValueError("Интервал шага 10–10000 мс, пауза 0–10000 мс")
                total+=hold+pause
            if total>60000:raise ValueError("Последовательность не длиннее 60 секунд")
        if not isinstance(self.profile_id,str):
            raise ValueError("Некорректный профиль назначения")
        if self.profile_id:
            if self.target or self.mode not in ("hold","long","double"):
                raise ValueError("Для смены профиля используйте нажатие, долгое или двойное нажатие")
            if self.profile_id not in ("next","previous"):
                try:
                    if uuid.UUID(self.profile_id).hex != self.profile_id:raise ValueError()
                except ValueError:raise ValueError("Некорректный идентификатор профиля") from None
        if self.mode not in MODES:
            raise ValueError("Неизвестный режим срабатывания")
        if type(self.delay_ms) is not int or not 100 <= self.delay_ms <= 1500:
            raise ValueError("Интервал должен быть от 100 до 1500 мс")
@dataclass
class Profile:
    name: str = "Основной"
    bindings: dict = field(default_factory=dict)
    deadzone: float = .18
    exponent: float = 1.3
    sensitivity: float = 900
    turbo_hz: float = 6
    mouse_enabled: bool = True
    invert_y: bool = False
    output_mode: str = "keyboard"
    virtual_bindings: dict = field(default_factory=dict)
    process_names: list = field(default_factory=list)
    keyboard_input: dict = field(default_factory=lambda:{"Left Up":"W","Left Down":"S","Left Left":"A","Left Right":"D","A":"Space","B":"Esc","X":"R","Y":"E","LB":"Q","RB":"F","LT":"Mouse2","RT":"Mouse1","LS":"Shift","RS":"Ctrl","Start":"Enter"})
    mouse_to_stick: bool = True
    mouse_scale: float = 24.
    gyro_mouse: bool = False
    touch_mouse: bool = False
    gyro_gain: float = 600.
    touch_gain: float = 1500.

    def validate(self):
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 100:
            raise ValueError("Название профиля должно содержать 1–100 символов")
        if not isinstance(self.keyboard_input,dict) or any(k not in BUTTONS or not isinstance(v,str) or any(x not in TARGETS or x.startswith("Wheel") for x in split_targets(v)) for k,v in self.keyboard_input.items()):
            raise ValueError("Недопустимое назначение клавиатуры как входа")
        if not isinstance(self.mouse_to_stick,bool) or isinstance(self.mouse_scale,bool) or not isinstance(self.mouse_scale,(float,int)) or not math.isfinite(self.mouse_scale) or not 1<=self.mouse_scale<=1000:raise ValueError("Настройка мыши как входа")
        if self.output_mode not in OUTPUT_MODES:raise ValueError("Неизвестный тип выхода")
        if not isinstance(self.process_names,list) or len(self.process_names)>50 or any(not isinstance(n,str) or not n.lower().endswith(".exe") or len(n)>128 or any(c in n for c in "/\\:") for n in self.process_names):
            raise ValueError("Укажите имена процессов, например game.exe")
        for name, binding in self.bindings.items():
            if not isinstance(name,str) or chord_key(source_buttons(name)) != name or not isinstance(binding, Binding):
                raise ValueError("Неизвестный вход")
            binding.validate()
            if self.output_mode=="keyboard" and any(k in VIRTUAL_TARGETS for k in split_targets(binding.target)+tuple(k for step in binding.sequence for k in split_targets(step["target"]))):raise ValueError("Виртуальная кнопка в клавиатурной раскладке")
        for name,binding in self.virtual_bindings.items():
            if not isinstance(name,str) or chord_key(source_buttons(name))!=name or not isinstance(binding,Binding):raise ValueError("Неизвестный виртуальный вход")
            binding.validate()
            if any(k not in VIRTUAL_TARGETS for k in split_targets(binding.target)+tuple(k for step in binding.sequence for k in split_targets(step["target"]))):raise ValueError("Виртуальный выход принимает только кнопки геймпада")
        for key, lo, hi in (("deadzone", 0, .95), ("exponent", .25, 4),
                           ("sensitivity", 20, 3000), ("turbo_hz", 1, 20), ("gyro_gain",50,2000), ("touch_gain",100,3000)):
            n = getattr(self, key)
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or not lo <= n <= hi:
                raise ValueError(f"Некорректное значение: {key}")
        if not isinstance(self.mouse_enabled, bool) or not isinstance(self.invert_y, bool) or not isinstance(self.gyro_mouse,bool) or not isinstance(self.touch_mouse,bool):
            raise ValueError("Некорректная настройка мыши")
        return self
    @classmethod
    def default(cls):
        return cls(bindings={k: Binding(v) for k, v in {
            "A":"Space","B":"Esc","X":"R","Y":"E","LB":"Q","RB":"F","LT":"Mouse2",
            "RT":"Mouse1","Left Up":"W","Left Down":"S","Left Left":"A","Left Right":"D",
            "Start":"Enter","LS":"Shift","RS":"Ctrl"}.items()})
    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get("schema") != 1:
            raise ValueError("Неподдерживаемый формат профиля")
        values = {k:v for k,v in data.items() if k != "schema"}
        values["bindings"] = {k: Binding(**v) for k,v in values.get("bindings", {}).items()}
        values["virtual_bindings"] = {k: Binding(**v) for k,v in values.get("virtual_bindings", {}).items()}
        return cls(**values).validate()
    def save(self, path):
        self.validate()
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps({"schema":1, **asdict(self)}, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(path)
    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
@dataclass(frozen=True)
class State:
    buttons: frozenset = frozenset()
    left: tuple = (0., 0.)
    right: tuple = (0., 0.)
    triggers: tuple = (0., 0.)
    gyro: tuple = () # радианы в секунду, X/Y/Z
    touch: tuple = () # нормализованные координаты первого пальца
def merge_states(states):
    """Общий логический контроллер: объединение кнопок и наиболее активных осей."""
    states=[s for s in states if s is not None]
    if not states:return None
    return State(frozenset().union(*(s.buttons for s in states)),
                 max((s.left for s in states),key=lambda v:math.hypot(*v)),
                 max((s.right for s in states),key=lambda v:math.hypot(*v)),
                 tuple(max(s.triggers[i] for s in states) for i in range(2)))
def curve(x, y, deadzone, exponent):
    length = math.hypot(x,y)
    if length <= deadzone:
        return (0.,0.)
    gain = ((min(length,1.)-deadzone)/(1.-deadzone)) ** exponent / length
    return x*gain,y*gain
def physical_pressed(state, deadzone=.18, previous=()):
    pressed=set(state.buttons)
    for prefix,stick in (("Left",state.left),("Right",state.right)):
        x,y=curve(*stick,deadzone,1)
        for direction,value in (("Up",y),("Down",-y),("Left",-x),("Right",x)):
            key=f"{prefix} {direction}"
            if value >= (.25 if key in previous else .35):pressed.add(key)
    for key,value in zip(("LT","RT"),state.triggers):
        if value >= (.35 if key in previous else .45):pressed.add(key)
    return pressed

class Engine:
    """Интерфейс вывода: key(name, down) и move(dx, dy)."""
    def __init__(self, output, profile, wait_neutral=False):
        self.output, self.profile = output, profile.validate()
        self.previous = set()
        self.previous_physical=set()
        self.pending={}
        self.suppressed=set()
        self.profile_on=set()
        self.sequence_on=set();self.sequences={}
        self.wait_neutral=wait_neutral
        self.chords=sorted(((s,frozenset(source_buttons(s))) for s in profile.bindings if "+" in s),key=lambda item:(-len(item[1]),item[0]))
        self.chord_members=set().union(*(keys for _,keys in self.chords))
        self.latched = set()
        self.start = {}
        self.last_tap = {}
        self.double_active = set()
        self.active = set()
        self.last = None
        self.remainder = [0.,0.]
        self.touch_last=()
    def reset(self):
        errors = []
        for key in sorted(self.active, key=lambda k: k in MODIFIERS):
            try:
                self.output.key(key, False)
            except OSError as exc:
                errors.append(exc)
            else:
                self.active.discard(key)
        self.previous.clear()
        self.previous_physical.clear()
        self.pending.clear()
        self.suppressed.clear()
        self.profile_on.clear()
        self.sequence_on.clear();self.sequences.clear()
        self.latched.clear()
        self.start.clear()
        self.last_tap.clear()
        self.double_active.clear()
        self.last = None
        self.remainder = [0.,0.]
        self.touch_last=()
        if errors:
            raise errors[0]
    def tick(self, state, now=None):
        if state is None:
            self.reset()
            return
        now = time.monotonic() if now is None else now
        dt = 0 if self.last is None else clamp(now-self.last, 0, .05)
        self.last = now
        physical=physical_pressed(state,self.profile.deadzone,self.previous_physical)
        if self.wait_neutral:
            self.previous_physical=physical
            self.touch_last=state.touch
            if not physical:self.wait_neutral=False
            return
        # Полные сочетания имеют приоритет. Кнопки, входящие в сочетание,
        # ждут 100 мс прежде чем сработать отдельно. После сочетания оставшиеся
        # удерживаемые кнопки не срабатывают до физического отпускания.
        pressed=set();claimed=set()
        self.suppressed.intersection_update(physical)
        for source,keys in self.chords:
            if keys <= physical and not keys & claimed:
                pressed.add(source);claimed.update(keys);self.suppressed.update(keys)
                for k in keys:self.pending.pop(k,None)
        for k in physical:
            if k in self.suppressed:continue
            if k not in self.chord_members:
                pressed.add(k);continue
            if k not in self.previous_physical:self.pending[k]=now
            if now-self.pending.get(k,now)>=.10 or k in self.previous:
                pressed.add(k)
        for k in self.previous_physical-physical:
            # Короткое одиночное нажатие не теряется в окне распознавания.
            if k in self.pending and k not in self.previous:pressed.add(k)
            self.pending.pop(k,None)
        self.previous_physical=physical
        desired = set()
        actions=[];profile_on=set();sequence_on=set()
        for source,binding in self.profile.bindings.items():
            down = source in pressed
            edge = down and source not in self.previous
            if binding.mode == "toggle":
                if edge:
                    self.latched.symmetric_difference_update({source})
                on = source in self.latched
            elif binding.mode == "turbo":
                if edge: self.start[source] = now
                if not down: self.start.pop(source,None)
                on = down and (now-self.start.get(source,now))*self.profile.turbo_hz % 1 < .5
            elif binding.mode == "long":
                if edge: self.start[source] = now
                if not down: self.start.pop(source, None)
                on = down and now-self.start.get(source, now) >= binding.delay_ms/1000
            elif binding.mode == "double":
                if edge:
                    previous = self.last_tap.pop(source, None)
                    if previous is not None and now-previous <= binding.delay_ms/1000:
                        self.double_active.add(source)
                    else:
                        self.last_tap[source] = now
                if not down: self.double_active.discard(source)
                on = down and source in self.double_active
            else:
                on = down
            if on:
                if binding.profile_id:
                    profile_on.add(source)
                    if source not in self.profile_on:actions.append(binding.profile_id)
                elif binding.sequence:
                    sequence_on.add(source)
                    if source not in self.sequence_on and source not in self.sequences:self.sequences[source]=[0,True,now+binding.sequence[0]["hold_ms"]/1000]
                else:desired.update(split_targets(binding.target))
        self.profile_on=profile_on;self.sequence_on=sequence_on
        # Состояния шагов разделены как минимум одним опросом, чтобы отпускание
        # не пропадало даже при нулевой паузе или задержке системного таймера.
        for source,(idx,holding,until) in list(self.sequences.items()):
            steps=self.profile.bindings[source].sequence
            if now>=until:
                if holding:
                    holding=False;until=now+steps[idx]["pause_ms"]/1000
                else:
                    idx+=1
                    if idx>=len(steps):self.sequences.pop(source,None);continue
                    holding=True;until=now+steps[idx]["hold_ms"]/1000
                self.sequences[source]=[idx,holding,until]
            if holding:desired.update(split_targets(steps[idx]["target"]))
        if actions:
            self.reset()
            return actions[0]
        modifiers = MODIFIERS
        for key in sorted(self.active-desired,key=lambda k:(k in modifiers,k)):
            self.output.key(key,False)
            self.active.discard(key)
        for key in sorted(desired-self.active,key=lambda k:(k not in modifiers,k)):
            self.output.key(key,True)
            self.active.add(key)
        self.previous = pressed
        if self.profile.mouse_enabled:
            x,y = curve(*state.right,self.profile.deadzone,self.profile.exponent)
            if not self.profile.invert_y: y=-y
            for i,v in enumerate((x,y)):
                self.remainder[i] += v*self.profile.sensitivity*dt
        if self.profile.gyro_mouse and len(state.gyro)==3:
            pitch,yaw,_=state.gyro
            self.remainder[0]-=yaw*self.profile.gyro_gain*dt if abs(yaw)>.025 else 0.
            self.remainder[1]-=pitch*self.profile.gyro_gain*dt if abs(pitch)>.025 else 0.
        if self.profile.touch_mouse and state.touch and self.touch_last:
            for i in range(2):
                delta=state.touch[i]-self.touch_last[i]
                if abs(delta)<.35:self.remainder[i]+=delta*self.profile.touch_gain
        self.touch_last=state.touch
        dx,dy = (int(v) for v in self.remainder)
        if dx or dy:
            self.output.move(dx,dy)
            self.remainder[0]-=dx
            self.remainder[1]-=dy
