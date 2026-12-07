"""Экспериментальный клиент InputForge Pad. Без DLL сторонних драйверов.

Доступен в тестовом инструменте и изолированном режиме интерфейса.
HID и экспериментальный XUSB — отдельные режимы; без подмены VID/PID.
"""
import ctypes as c
import math
import struct
import sys
import time

ABI = 3
DEVICE = r"\\.\Global\InputForgePad"
DEVICE_TYPE = 0x8337

def _ctl(function, access):
    return (DEVICE_TYPE << 16) | (access << 14) | (function << 2)

VERSION, START, REPORT, STOP = (_ctl(0x800, 1), _ctl(0x801, 2),
                                _ctl(0x802, 2), _ctl(0x803, 2))
START_XUSB = _ctl(0x804, 2)
FEEDBACK = _ctl(0x805, 1)
REPORT_FORMAT = struct.Struct("<BH BhhhhBB")
BUTTONS = ("A", "B", "X", "Y", "LB", "RB", "Back", "Start", "LS", "RS",
           "Guide", "Touchpad", "Paddle1", "Paddle2", "Paddle3", "Paddle4")
HATS = {(0, 1): 0, (1, 1): 1, (1, 0): 2, (1, -1): 3,
        (0, -1): 4, (-1, -1): 5, (-1, 0): 6, (-1, 1): 7, (0, 0): 8}
NEUTRAL = REPORT_FORMAT.pack(1, 0, 8, 0, 0, 0, 0, 0, 0)

def _finite(value, low, high):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Некорректное значение оси")
    return max(low, min(high, value))

def encode_report(state):
    pressed = state.buttons
    x = int("D-pad Right" in pressed) - int("D-pad Left" in pressed)
    y = int("D-pad Up" in pressed) - int("D-pad Down" in pressed)
    buttons = sum(1 << i for i, name in enumerate(BUTTONS) if name in pressed)
    lx, ly = state.left
    rx, ry = state.right
    axes = [round(_finite(v, -1, 1) * 32767) for v in (lx, -ly, rx, -ry)]
    triggers = [round(_finite(v, 0, 1) * 255) for v in state.triggers]
    return REPORT_FORMAT.pack(1, buttons, HATS[x, y], *axes, *triggers)

class WindowsTransport:
    def __init__(self):
        if sys.platform != "win32":
            raise OSError("InputForge Pad работает только в Windows")
        from ctypes import wintypes as w
        k = self.kernel = c.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p,
                                  w.DWORD, w.DWORD, w.HANDLE]
        k.CreateFileW.restype = w.HANDLE
        k.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, c.c_void_p, w.DWORD,
                                     c.c_void_p, w.DWORD, c.POINTER(w.DWORD), c.c_void_p]
        k.DeviceIoControl.restype = w.BOOL
        k.CloseHandle.argtypes = [w.HANDLE]
        k.CloseHandle.restype = w.BOOL
        self.handle = k.CreateFileW(DEVICE, 0xC0000000, 3, None, 3, 0, None)
        if self.handle == c.c_void_p(-1).value or self.handle is None:
            raise c.WinError(c.get_last_error())

    def call(self, code, data=b"", size=0):
        if self.handle is None:
            raise OSError("Драйвер отключён")
        src = c.create_string_buffer(data, len(data)) if data else None
        dst = c.create_string_buffer(size) if size else None
        count = c.c_ulong()
        if not self.kernel.DeviceIoControl(self.handle, code, src, len(data),
                                           dst, size, c.byref(count), None):
            raise c.WinError(c.get_last_error())
        if count.value != size:
            raise OSError("Неверная длина ответа InputForge Pad")
        return dst.raw if dst is not None else b""

    def close(self):
        if self.handle is not None:
            handle, self.handle = self.handle, None
            if not self.kernel.CloseHandle(handle):
                raise c.WinError(c.get_last_error())

class NativePad:
    """Интерфейс send/close совместим с VirtualEngine; экспериментальные HID/XUSB-выходы."""
    kind = "hid"
    @property
    def feedback_state(self):
        if not self.active or self.closed or self.kind != "xbox":
            return (0, 0, None)
        large, small = struct.unpack("<BB", self.transport.call(FEEDBACK, size=2))
        return (large * 257, small * 257, None)

    def __init__(self, transport=None, *, kind="hid"):
        if kind not in ("hid", "xbox"):
            raise ValueError("Неизвестный тип InputForge Pad")
        self.kind = kind
        self.transport = transport if transport is not None else WindowsTransport()
        self.active = False
        self.closed = False
        self.last = None
        self.last_send = 0.
        try:
            if self.transport.call(VERSION, size=4) != struct.pack("<I", ABI):
                raise OSError("Несовместимая версия драйвера InputForge Pad")
            self.transport.call(START_XUSB if kind == "xbox" else START)
            self.active = True
            self._send(NEUTRAL)
        except BaseException:
            self.close()
            raise

    def _send(self, data):
        self.transport.call(REPORT, data)
        self.last = data
        self.last_send = time.monotonic()

    def send(self, state):
        if self.closed:
            raise OSError("Виртуальный контроллер отключён")
        data = encode_report(state)
        # Повторяем неизменившийся отчёт, чтобы watchdog не отпускал удержание.
        if self.last != data or time.monotonic() - self.last_send >= .25:
            self._send(data)

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            if self.active:
                try:
                    self.transport.call(REPORT, NEUTRAL)
                finally:
                    self.transport.call(STOP)
        finally:
            self.active = False
            self.transport.close()

def check_native_driver(transport_factory=WindowsTransport):
    """Read ABI only; no gamepad is created or installed."""
    transport = transport_factory()
    try:
        if transport.call(VERSION, size=4) != struct.pack("<I", ABI):
            raise OSError("Несовместимая версия драйвера InputForge Pad")
    finally:
        transport.close()


class NativeInputFence:
    """Experimental lab: only original SDL instance IDs remain eligible.
    Keep the fence across STOP and profile switching, including delayed PnP
    removal. Reconnect devices by restarting the lab (never by slot reuse).
    """
    def __init__(self):
        self.ids = None

    def begin(self, devices, selected):
        if selected != "keyboard" and not (
            selected and selected.startswith("sdl:") and
            any(d.id == selected for d in devices)
        ):
            raise OSError("Режим InputForge Pad: выберите один физический SDL2-контроллер или клавиатуру. Резервные входы и объединение пока не поддерживаются.")
        if self.ids is None:
            self.ids = frozenset(d.id for d in devices if d.id.startswith("sdl:"))
        if selected != "keyboard" and selected not in self.ids:
            raise OSError("Новый контроллер: перезапустите тестовый сеанс InputForge.")

    def allows(self, device_id):
        return self.ids is None or device_id in self.ids

def native_virtual_device(kind, factory=NativePad):
    """No silent fallback to another driver or to generic HID."""
    if kind != "xbox":
        raise OSError("InputForge Pad поддерживает пока только экспериментальный Xbox/XUSB. DualShock 4 не реализован.")
    return factory(kind="xbox")
