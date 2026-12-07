"""Проверка экспериментального XUSB через системный xinput1_4.dll в отдельной VM.

Требуется установленный разрешённый InputForge Pad ABI 3. Тест не устанавливает
драйвер и не отключает защиту. Не запускается на GitHub hosted runner.
"""
import argparse
import ctypes as c
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from inputforge.core import Binding, Profile, State
from inputforge.native_pad import NativePad, WindowsTransport, START, REPORT, STOP, NEUTRAL, FEEDBACK
from inputforge.virtual import VirtualEngine
from inputforge.windows import XInput, XState, MASKS
from integration_native_pad_windows import wait_for


def must_reject(fn, description):
    try:
        fn()
    except OSError:
        return
    raise AssertionError(description)


def test():
    if sys.platform != "win32":
        raise OSError("Требуется Windows VM")
    xinput = XInput()
    if any(xinput.read(i) is not None for i in range(4)):
        raise RuntimeError("В тестовой VM не должно быть других XInput-контроллеров")
    pad = NativePad(kind="xbox")
    other = None
    try:
        def slots():
            return [i for i in range(4) if xinput.read(i) is not None]
        connected = wait_for(slots, "регистрация XUSB в системном XInput", 30)
        assert len(connected) == 1
        slot = connected[0]
        def raw():
            value = XState()
            if xinput.get(slot, c.byref(value)) != 0:
                return None
            return value
        def sample():
            return xinput.read(slot)
        def verify(state, description):
            pad.send(state)
            def matches():
                r = sample()
                if r is None or r.buttons != state.buttons:
                    return False
                return all(abs(a-b) < .006 for a,b in zip(
                    r.left+r.right+r.triggers, state.left+state.right+state.triggers))
            wait_for(matches, description, .9)
        verify(State(), "нейтраль")
        for button in MASKS.values():
            verify(State(frozenset((button,))), button)
        verify(State(frozenset(("D-pad Up","D-pad Right"))), "диагональ")
        for left,right,triggers in [
            ((1,0),(0,0),(0,0)), ((-1,0),(0,0),(0,0)),
            ((0,1),(0,0),(0,0)), ((0,-1),(0,0),(0,0)),
            ((0,0),(1,0),(0,0)), ((0,0),(-1,0),(0,0)),
            ((0,0),(0,1),(0,0)), ((0,0),(0,-1),(0,0)),
            ((0,0),(0,0),(1,0)), ((0,0),(0,0),(0,1)),
            ((.3,-.7),(-.25,.5),(.25,.75)),
        ]:
            verify(State(left=left,right=right,triggers=triggers), "аналоговые оси")
        verify(State(), "нейтраль")
        number = raw().packet
        time.sleep(.1)
        assert raw().packet == number, "packet меняется без ввода"
        verify(State(frozenset(("A",))), "смена packet")
        assert raw().packet != number
        # Отдельный дескриптор не имеет права управлять чужой сессией.
        other = WindowsTransport()
        must_reject(lambda: other.call(START), "Второй владелец допущен")
        must_reject(lambda: other.call(REPORT, NEUTRAL), "Чужая запись принята")
        must_reject(lambda: other.call(STOP), "Чужой STOP принят")
        must_reject(lambda: pad.transport.call(REPORT, b"\x01"), "Короткий отчёт принят")
        must_reject(lambda: other.call(FEEDBACK, size=2), "Чужой FEEDBACK принят")
        # Проверка через системную XInputSetState, не имитация ответа драйвера.
        verify(State(), "нейтраль перед вибрацией")
        assert xinput.rumble(slot, 32768, 65535), "XInputSetState не принял команду"
        wait_for(lambda: pad.feedback_state[0] > 30000 and pad.feedback_state[1] > 65000,
                 "два независимых мотора", .9)
        assert xinput.rumble(slot, 0, 0), "Не удалось остановить вибрацию"
        wait_for(lambda: pad.feedback_state == (0,0,None), "остановка вибрации", .9)
        # Реальный движок InputForge с тем же контрактом профиля Xbox.
        engine = VirtualEngine(pad, Profile(output_mode="xbox", virtual_bindings={"A":Binding("V:B")}))
        engine.tick(State(frozenset(("A",)),right=(0,1)), time.monotonic())
        wait_for(lambda: sample() and sample().buttons == frozenset(("B",)) and sample().right[1] > .99,
                 "движок: A → B, правый стик вверх", .9)
        assert xinput.rumble(slot, 65535, 0)
        wait_for(lambda: pad.feedback_state[0] > 65000, "вибрация перед watchdog", .9)
        wait_for(lambda: sample() == State(), "watchdog освобождает все кнопки и оси", 4)
        assert pad.feedback_state == (0,0,None), "watchdog не сбросил моторы"
        if other is not None:
            other.close()
            other = None
        pad.close()
        wait_for(lambda: not slots(), "отключение XInput после STOP", 30)
        # Re-create to detect stale interface state.
        with_pad = NativePad(kind="xbox")
        try:
            wait_for(slots, "повторное подключение XInput", 30)
        finally:
            with_pad.close()
        wait_for(lambda: not slots(), "повторное отключение XInput", 30)
        print("XUSB и связка с VirtualEngine прошли проверку")
    finally:
        if other is not None:
            other.close()
        pad.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-vm", action="store_true", required=True)
    parser.parse_args()
    test()
