"""Встроенные раскладки, восстановленные из пользовательского экспорта.

Храним только нормализованные назначения InputForge; исходный архив и чужие
пресеты не входят в проект. Оба режима связаны нажатием тачпада.
"""
from .core import Profile, Binding, chord_key

MAIN_ID="1f000000000040008000000000000001"
GAME_ID="1f000000000040008000000000000002"

def builtins():
    main=Profile(name="Основной · Windows", mouse_enabled=True,invert_y=True,
        left_gain=(29394/32767,28844/32767),
        right_curve=[[0,0],[8192/32767,8195/32767],[18000/32767,26000/32767],[1,1]],
        bindings={key:Binding(target) for key,target in {
            "A":"Win+I","X":"Win+D","LB":"Mouse2","RB":"Mouse1","Back":"Ctrl+Shift+Esc",
            "Start":"Alt+F4","LS":"Mouse3","RS":"Enter","Guide":"Win",
            "D-pad Up":"Ctrl+C","D-pad Down":"Ctrl+V","D-pad Left":"Mouse4","D-pad Right":"Ctrl+X",
            "Left Up":"Up","Left Down":"Down","Left Left":"Left","Left Right":"Right",
            chord_key(("LB","D-pad Down")):"MediaPrevious",
            chord_key(("RB","A")):"MediaNext",chord_key(("LB","RB")):"MediaPlayPause",
        }.items()})
    main.bindings.update({"B":Binding("Alt+Tab","turbo",repeat_interval_ms=10000,hold_modifiers=True),"Y":Binding("Ctrl+Win+O",double_target="Shift+Alt"),
                          "LT":Binding("WheelDown","turbo"),"RT":Binding("WheelUp","turbo"),
                          "Touchpad":Binding(profile_id=GAME_ID)})
    # В исходной раскладке RightStickUp = mouse down, RightStickDown = mouse up.
    # Поэтому сохранена инверсия вертикали. Игровые оси передаём аналогово.
    game=Profile(name="Игровой · Xbox 360",output_mode="xbox",mouse_enabled=False,
                 virtual_bindings={"Touchpad":Binding(profile_id=MAIN_ID)})
    return {MAIN_ID:main.validate(),GAME_ID:game.validate()}
