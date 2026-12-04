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
    double_target: str = ""
    repeat_interval_ms: int = 0
    hold_modifiers: bool = False
    def validate(self):
        if not isinstance(self.target, str) or any(x not in TARGETS and x not in VIRTUAL_TARGETS for x in split_targets(self.target)):
            raise ValueError("Неподдерживаемая клавиша назначения")
        if type(self.repeat_interval_ms)!=int or not (self.repeat_interval_ms==0 or 100<=self.repeat_interval_ms<=10000) or type(self.hold_modifiers)!=bool:
            raise ValueError("Интервал турбо: 100–10000 мс")
        if (self.repeat_interval_ms or self.hold_modifiers) and self.mode!="turbo":raise ValueError("Интервал доступен для турбо")
        if not isinstance(self.double_target,str) or any(k not in TARGETS and k not in VIRTUAL_TARGETS for k in split_targets(self.double_target)) or (self.double_target and (self.mode!="hold" or self.profile_id or self.sequence)):
            raise ValueError("Дополнительное двойное нажатие доступно для обычного удержания")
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
class Layer:
    name: str
    trigger: str
    mode: str = "hold"
    bindings: dict = field(default_factory=dict)
    virtual_bindings: dict = field(default_factory=dict)
    def validate(self):
        if not isinstance(self.name,str) or not 1<=len(self.name.strip())<=60 or self.mode not in ("hold","toggle"):
            raise ValueError("Некорректное имя или режим слоя")
        if not isinstance(self.trigger,str) or chord_key(source_buttons(self.trigger))!=self.trigger:raise ValueError("Кнопка слоя")
        for table,virtual in ((self.bindings,False),(self.virtual_bindings,True)):
            if not isinstance(table,dict):raise ValueError("Назначения слоя")
            for key,b in table.items():
                if chord_key(source_buttons(key))!=key or not isinstance(b,Binding):raise ValueError("Вход слоя")
                b.validate()
                targets=split_targets(b.target)+split_targets(b.double_target)+tuple(k for step in b.sequence for k in split_targets(step["target"]))
                if any((k in VIRTUAL_TARGETS)!=virtual for k in targets):raise ValueError("Тип выхода в слое")
        return self

@dataclass
class Profile:
    name: str = "Основной"
    bindings: dict = field(default_factory=dict)
    deadzone: float = .18
    exponent: float = 1.3
    sensitivity: float = 900
    turbo_hz: float = 6
    smooth_scroll: bool = True
    scroll_speed: float = 12.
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
    left_gain: tuple = (1.,1.)
    right_curve: list = field(default_factory=list)
    rumble_scale: float = 1.
    led_color: list = field(default_factory=list)
    layers: list = field(default_factory=list)

    def validate(self):
        if not isinstance(self.layers,list) or len(self.layers)>8 or any(not isinstance(l,Layer) for l in self.layers):raise ValueError("До восьми слоёв")
        for l in self.layers:l.validate()
        if len({l.trigger for l in self.layers})!=len(self.layers):raise ValueError("Кнопки активации слоёв должны различаться")
        if not isinstance(self.led_color,list) or (self.led_color and (len(self.led_color)!=3 or any(type(v)!=int or not 0<=v<=255 for v in self.led_color))):raise ValueError("Цвет подсветки")
        if not isinstance(self.left_gain,(tuple,list)) or len(self.left_gain)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) or not 0.1<=v<=2 for v in self.left_gain):raise ValueError("Чувствительность левого стика")
        if not isinstance(self.right_curve,list) or len(self.right_curve)>16 or any(not isinstance(p,(tuple,list)) or len(p)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in p) for p in self.right_curve):raise ValueError("Кривая отклика")
        if self.right_curve and (self.right_curve[0]!=[0,0] or self.right_curve[-1]!=[1,1] or any(a[0]>=b[0] for a,b in zip(self.right_curve,self.right_curve[1:]))):raise ValueError("Точки кривой должны идти по возрастанию от 0 до 1")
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
            if self.output_mode=="keyboard" and any(k in VIRTUAL_TARGETS for k in split_targets(binding.target)+split_targets(binding.double_target)+tuple(k for step in binding.sequence for k in split_targets(step["target"]))):raise ValueError("Виртуальная кнопка в клавиатурной раскладке")
        for name,binding in self.virtual_bindings.items():
            if not isinstance(name,str) or chord_key(source_buttons(name))!=name or not isinstance(binding,Binding):raise ValueError("Неизвестный виртуальный вход")
            binding.validate()
            if any(k not in VIRTUAL_TARGETS for k in split_targets(binding.target)+split_targets(binding.double_target)+tuple(k for step in binding.sequence for k in split_targets(step["target"]))):raise ValueError("Виртуальный выход принимает только кнопки геймпада")
        for key, lo, hi in (("deadzone", 0, .95), ("exponent", .25, 4),
                           ("sensitivity", 20, 3000), ("turbo_hz", 1, 20), ("scroll_speed", 2, 30), ("gyro_gain",50,2000), ("touch_gain",100,3000), ("rumble_scale",0,1)):
            n = getattr(self, key)
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or not lo <= n <= hi:
                raise ValueError(f"Некорректное значение: {key}")
        if not isinstance(self.smooth_scroll, bool) or not isinstance(self.mouse_enabled, bool) or not isinstance(self.invert_y, bool) or not isinstance(self.gyro_mouse,bool) or not isinstance(self.touch_mouse,bool):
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
        if "left_gain" in values:values["left_gain"]=tuple(values["left_gain"])
        values["bindings"] = {k: Binding(**v) for k,v in values.get("bindings", {}).items()}
        values["virtual_bindings"] = {k: Binding(**v) for k,v in values.get("virtual_bindings", {}).items()}
        values["layers"]=[Layer(**{**l,"bindings":{k:Binding(**b) for k,b in l.get("bindings",{}).items()},"virtual_bindings":{k:Binding(**b) for k,b in l.get("virtual_bindings",{}).items()}}) for l in values.get("layers",[])]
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
def custom_axis(value,points):
    if not points:return value
    x=abs(value)
    for (a,b),(c,d) in zip(points,points[1:]):
        if x<=c:return math.copysign(b+(d-b)*(x-a)/(c-a),value)
    return math.copysign(1.,value)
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
    def __init__(self, output, profile, wait_neutral=False, virtual_layers=False):
        self.output, self.profile = output, profile.validate()
        self.virtual_layers=virtual_layers;self.active_layer=None;self.layer_latched=None;self.layer_edges=set();self.layer_consumed=set();self.bindings=profile.bindings
        self.layer_keys=[frozenset(source_buttons(l.trigger)) for l in profile.layers]
        self.previous = set()
        self.previous_physical=set()
        self.pending={}
        self.suppressed=set()
        self.profile_on=set()
        self.sequence_on=set();self.sequences={}
        self.wait_neutral=wait_neutral
        self.compile_chords()
        self.latched = set()
        self.start = {}
        self.last_tap = {}
        self.double_active = set()
        self.dual_taps={};self.dual_kind={}
        self.active = set()
        self.last = None
        self.remainder = [0.,0.]
        self.scroll_fraction={}
        self.touch_last=()
    def analog_scroll(self, source, binding):
        # Пользовательские интервалы турбо и сочетания сохраняют прежнюю семантику.
        return (self.profile.smooth_scroll and not self.virtual_layers and source in ("LT","RT")
                and binding.mode=="turbo" and binding.target in ("WheelUp","WheelDown","WheelLeft","WheelRight")
                and not binding.repeat_interval_ms and not binding.hold_modifiers)
    def compile_chords(self):
        self.chords=sorted(((s,frozenset(source_buttons(s))) for s in self.bindings if "+" in s),key=lambda item:(-len(item[1]),item[0]))
        self.chord_members=set().union(*(keys for _,keys in self.chords))
    def select_layer(self,physical):
        active={i for i,keys in enumerate(self.layer_keys) if keys<=physical}
        # Longer activation chords win; overlapping shorter ones must not toggle too.
        winners=set();claimed=set()
        for i in sorted(active,key=lambda n:(-len(self.layer_keys[n]),n)):
            if not self.layer_keys[i]&claimed:winners.add(i);claimed.update(self.layer_keys[i])
        for i in winners-self.layer_edges:
            if self.profile.layers[i].mode=="toggle":self.layer_latched=None if self.layer_latched==i else i
        self.layer_edges=winners
        held=sorted(i for i in winners if self.profile.layers[i].mode=="hold")
        layer=held[0] if held else self.layer_latched
        self.layer_consumed.intersection_update(physical);self.layer_consumed.update(claimed)
        if layer!=self.active_layer:
            self.reset(keep_layers=True)
            self.active_layer=layer;self.bindings=dict(self.profile.bindings)
            if layer is not None:
                item=self.profile.layers[layer]
                self.bindings.update(item.virtual_bindings if self.virtual_layers else item.bindings)
            self.compile_chords()
        return physical-self.layer_consumed
    def reset(self,keep_layers=False):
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
        self.double_active.clear();self.dual_taps.clear();self.dual_kind.clear()
        self.last = None
        self.remainder = [0.,0.]
        self.scroll_fraction={}
        self.touch_last=()
        if not keep_layers:
            self.active_layer=self.layer_latched=None;self.layer_edges.clear();self.layer_consumed.clear()
            self.bindings=self.profile.bindings;self.compile_chords()
        if errors:
            raise errors[0]
    def tick(self, state, now=None):
        if state is None:
            self.reset()
            return
        now = time.monotonic() if now is None else now
        dt = 0 if self.last is None else clamp(now-self.last, 0, .05)
        self.last = now
        if tuple(self.profile.left_gain)!=(1.,1.):
            from dataclasses import replace
            state=replace(state,left=tuple(clamp(v*g,-1,1) for v,g in zip(state.left,self.profile.left_gain)))
        physical=physical_pressed(state,self.profile.deadzone,self.previous_physical)
        if self.wait_neutral:
            for source,binding in self.bindings.items():
                if self.analog_scroll(source,binding) and state.triggers[("LT","RT").index(source)]>.10:physical.add(source)
            self.previous_physical=physical
            self.touch_last=state.touch
            if not physical:self.wait_neutral=False
            return
        physical=self.select_layer(physical)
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
        # Для аналоговой прокрутки без сочетаний допускаем лёгкое нажатие,
        # не меняя обычные цифровые назначения и кнопки активации слоя.
        for source,binding in self.bindings.items():
            if self.analog_scroll(source,binding) and source not in self.chord_members and not any(source in k for k in self.layer_keys):
                pressure=state.triggers[("LT","RT").index(source)]
                if pressure>.10 or source in state.buttons:pressed.add(source)
                else:pressed.discard(source)
        desired = set()
        scroll_delta=[0,0]
        actions=[];profile_on=set();sequence_on=set()
        for source,binding in self.bindings.items():
            down = source in pressed
            edge = down and source not in self.previous
            if self.analog_scroll(source,binding):
                pressure=clamp(state.triggers[("LT","RT").index(source)],0,1)
                if source in state.buttons and pressure<=.10:pressure=1.
                if down and pressure>.10:
                    speed=1.5+(self.profile.scroll_speed-1.5)*((pressure-.10)/.90)**1.5
                    units=self.scroll_fraction.get(source,0.)+speed*120*dt
                    whole=int(units);self.scroll_fraction[source]=units-whole
                    axis=0 if binding.target in ("WheelLeft","WheelRight") else 1
                    scroll_delta[axis]+=whole*(1 if binding.target in ("WheelRight","WheelUp") else -1)
                else:self.scroll_fraction.pop(source,None)
                continue
            if binding.double_target:
                # Одиночное нажатие откладываем на окно двойного: короткое
                # одиночное даёт импульс, долгое удержание остаётся удержанием.
                tap=self.dual_taps.get(source)
                kind=self.dual_kind.get(source)
                if edge:
                    if tap is not None and kind is None and now-tap<=binding.delay_ms/1000:
                        self.dual_kind[source]="double";self.dual_taps.pop(source,None)
                    else:
                        self.dual_taps[source]=now;self.dual_kind.pop(source,None)
                if self.dual_kind.get(source)=="double":
                    if down:desired.update(split_targets(binding.double_target))
                    else:self.dual_kind.pop(source,None)
                    continue
                tap=self.dual_taps.get(source)
                if tap is not None and now-tap>=binding.delay_ms/1000:
                    self.dual_taps.pop(source,None)
                    if down:self.dual_kind[source]="single"
                    desired.update(split_targets(binding.target));continue
                if self.dual_kind.get(source)=="single":
                    if down:desired.update(split_targets(binding.target))
                    else:self.dual_kind.pop(source,None)
                continue
            if binding.mode == "toggle":
                if edge:
                    self.latched.symmetric_difference_update({source})
                on = source in self.latched
            elif binding.mode == "turbo":
                if edge: self.start[source] = now
                if not down: self.start.pop(source,None)
                elapsed=now-self.start.get(source,now)
                interval=binding.repeat_interval_ms/1000 if binding.repeat_interval_ms else 1/self.profile.turbo_hz
                if binding.hold_modifiers and down:
                    desired.update(k for k in split_targets(binding.target) if k in MODIFIERS)
                    if elapsed % interval<min(.06,interval/2):desired.update(k for k in split_targets(binding.target) if k not in MODIFIERS)
                    continue
                on=down and elapsed%interval<interval/2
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
            steps=self.bindings[source].sequence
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
        if any(scroll_delta):self.output.scroll(*scroll_delta)
        self.previous = pressed
        mouse_enabled=self.profile.mouse_enabled and not (self.active_layer is not None and any(k.startswith("Right ") for source,b in self.profile.layers[self.active_layer].bindings.items() for k in source_buttons(source) if b.target or b.profile_id or b.sequence or b.double_target))
        if mouse_enabled:
            x,y = curve(*state.right,self.profile.deadzone,1 if self.profile.right_curve else self.profile.exponent)
            if self.profile.right_curve:x,y=(custom_axis(v,self.profile.right_curve) for v in (x,y))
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
