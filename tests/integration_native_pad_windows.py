"""Ручной интеграционный тест только в изолированной Windows VM.

Требует уже установленного разрешённым способом драйвера InputForge Pad.
Ничего не устанавливает и не меняет параметры защиты Windows.
"""
import argparse
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from inputforge.controllers import SDL
from inputforge.core import State
from inputforge.native_pad import BUTTONS, NativePad, REPORT
from inputforge.windows import XInput

def wait_for(fn, description, timeout=10):
    start = time.monotonic()
    while time.monotonic()-start < timeout:
        value = fn()
        if value:
            return value
        time.sleep(.05)
    raise AssertionError("Не пройдено: " + description)

def test():
    if sys.platform != "win32":
        raise OSError("Требуется Windows VM")
    reader = SDL()
    pad = None
    try:
        if reader.scan():
            raise RuntimeError("Отключите прочие контроллеры в тестовой VM")
        xinput = XInput()
        if any(xinput.read(i) is not None for i in range(4)):
            raise RuntimeError("Обнаружено другое устройство XInput")
        pad = NativePad()
        devices = wait_for(lambda: reader.scan(), "PnP: появление HID", 30)
        if len(devices) != 1:
            raise AssertionError("Ожидался ровно один новый геймпад")
        device = devices[0]
        print("Устройство:", device)
        assert device.axes == 6 and device.buttons == 16 and device.hats == 1
        def raw():
            reader.pump()
            return reader.raw(device.id)
        neutral = wait_for(raw, "нейтральный отчёт")
        assert not neutral.buttons and neutral.hats == (0,)
        for i, button in enumerate(BUTTONS):
            pad.send(State(frozenset((button,))))
            wait_for(lambda: raw().buttons == frozenset((i,)), "кнопка " + button, .8)
        pad.send(State(frozenset(("D-pad Up", "D-pad Right"))))
        wait_for(lambda: raw().hats == (3,) and not raw().buttons, "диагональ крестовины", .8)
        # Each analog channel must change exactly one distinct SDL axis.
        used = set()
        for name, state in (
            ("LX",State(left=(1,0))), ("LY",State(left=(0,1))),
            ("RX",State(right=(1,0))), ("RY",State(right=(0,1))),
            ("LT",State(triggers=(1,0))), ("RT",State(triggers=(0,1))),
        ):
            pad.send(state)
            def changed():
                sample = raw()
                delta = [i for i,(a,b) in enumerate(zip(sample.axes, neutral.axes)) if abs(a-b) > .5]
                return delta if len(delta) == 1 else None
            index = wait_for(changed, "ось " + name, .8)[0]
            assert index not in used, "Оси не независимы"
            used.add(index)
            pad.send(State())
            wait_for(lambda: all(abs(a-b)<.05 for a,b in zip(raw().axes,neutral.axes)), "сброс оси", .8)
        # Deliberately invalid short report, must be rejected without dropping session.
        try:
            pad.transport.call(REPORT, b"\x01")
        except OSError:
            pass
        else:
            raise AssertionError("Драйвер принял неправильную длину")
        pad.send(State(frozenset(("A",)),left=(1,0)))
        wait_for(lambda: bool(raw().buttons), "удержание перед watchdog", .8)
        wait_for(lambda: not raw().buttons and all(abs(a-b)<.05 for a,b in zip(raw().axes,neutral.axes)),
                 "watchdog сбрасывает ввод без keepalive", 4)
        print("XInput обнаружен:", any(xinput.read(i) is not None for i in range(4)))
        # Do not hold a HID handle during PnP removal.
        reader.close()
        pad.close()
        pad = None
        reader = SDL()
        wait_for(lambda: not reader.scan(), "PnP: удаление виртуального устройства", 30)
        print("Интеграционный тест пройден")
    finally:
        reader.close()
        if pad is not None:
            pad.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-vm", action="store_true", required=True,
                        help="Подтверждение: отдельная тестовая VM, не основной компьютер")
    parser.parse_args()
    test()
