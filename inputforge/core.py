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
    def validate(self):
        if not isinstance(self.target, str) or any(x not in TARGETS for x in split_targets(self.target)):
            raise ValueError("Неподдерживаемая клавиша назначения")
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
    def validate(self):
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 100:
            raise ValueError("Название профиля должно содержать 1–100 символов")
        for name, binding in self.bindings.items():
            if not isinstance(name,str) or chord_key(source_buttons(name)) != name or not isinstance(binding, Binding):
                raise ValueError("Неизвестный вход")
            binding.validate()
        for key, lo, hi in (("deadzone", 0, .95), ("exponent", .25, 4),
                           ("sensitivity", 20, 3000), ("turbo_hz", 1, 20)):
            n = getattr(self, key)
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or not lo <= n <= hi:
                raise ValueError(f"Некорректное значение: {key}")
        if not isinstance(self.mouse_enabled, bool) or not isinstance(self.invert_y, bool):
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
        self.latched.clear()
        self.start.clear()
        self.last_tap.clear()
        self.double_active.clear()
        self.last = None
        self.remainder = [0.,0.]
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
        actions=[];profile_on=set()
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
                else:desired.update(split_targets(binding.target))
        self.profile_on=profile_on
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
            dx,dy = (int(v) for v in self.remainder)
            if dx or dy:
                self.output.move(dx,dy)
                self.remainder[0]-=dx
                self.remainder[1]-=dy
