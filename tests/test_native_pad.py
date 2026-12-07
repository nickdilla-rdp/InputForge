import struct
import re
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from inputforge.native_pad import *

def state(buttons=(), left=(0,0), right=(0,0), triggers=(0,0)):
    return SimpleNamespace(buttons=frozenset(buttons), left=left, right=right, triggers=triggers)

class Transport:
    def __init__(self, version=ABI, fail=None):
        self.version, self.fail, self.calls, self.closed = version, fail, [], False
        self.feedback = bytes((128,255))
    def call(self, code, data=b"", size=0):
        self.calls.append((code,data,size))
        if code == self.fail:
            raise OSError("test")
        if code == FEEDBACK:return self.feedback
        return struct.pack("<I",self.version) if code == VERSION else b""
    def close(self):
        self.closed = True

class PadTests(unittest.TestCase):
    def test_descriptor_matches_report(self):
        source = (Path(__file__).resolve().parents[1] / "driver" / "descriptor.h").read_text()
        descriptor = bytes(int(v,16) for v in re.findall(r"0x[0-9A-Fa-f]+", source))
        # Parse HID short items: record Input fields and report ID.
        size = count = report_id = 0
        inputs = []
        i = 0
        while i < len(descriptor):
            prefix = descriptor[i]
            i += 1
            length = (0,1,2,4)[prefix & 3]
            value = int.from_bytes(descriptor[i:i+length], "little")
            i += length
            tag = prefix & 0xfc
            if tag == 0x74: size = value
            elif tag == 0x94: count = value
            elif tag == 0x84: report_id = value
            elif tag == 0x80: inputs.append((size,count,value))
        self.assertEqual(report_id,1)
        self.assertEqual(inputs,[(1,16,2),(4,1,0x42),(4,1,3),(16,4,2),(8,2,2)])
        self.assertEqual(1 + sum(a*b for a,b,_ in inputs)//8, REPORT_FORMAT.size)

    def test_neutral(self):
        self.assertEqual(len(NEUTRAL),14)
        self.assertEqual(encode_report(state()),NEUTRAL)
    def test_axes_buttons_and_hat(self):
        r = encode_report(state(("A","RB","Touchpad","D-pad Up","D-pad Right"),
                                (-1,1),(1,-1),(.5,1)))
        self.assertEqual(REPORT_FORMAT.unpack(r),(1,1|32|2048,1,-32767,-32767,32767,32767,128,255))
    def test_opposites_and_clamping(self):
        r = encode_report(state(("D-pad Left","D-pad Right"),(2,-2),triggers=(-1,2)))
        self.assertEqual(REPORT_FORMAT.unpack(r),(1,0,8,32767,32767,0,0,0,255))
        with self.assertRaises(ValueError):
            encode_report(state(left=(float("nan"),0)))
    def test_ioctl_codes(self):
        self.assertEqual((VERSION,START,REPORT,STOP),(0x83376000,0x8337A004,0x8337A008,0x8337A00C))
    def test_session_and_keepalive(self):
        t = Transport()
        with patch("inputforge.native_pad.time.monotonic",side_effect=[0,.1,.3,.3]):
            p = NativePad(t)
            p.send(state())
            p.send(state())
        p.close()
        p.close()
        self.assertTrue(t.closed)
        self.assertEqual([c[0] for c in t.calls],[VERSION,START,REPORT,REPORT,REPORT,STOP])
        self.assertEqual(t.calls[-2][1],NEUTRAL)
    def test_xusb_is_explicit(self):
        t = Transport()
        p = NativePad(t, kind="xbox")
        self.assertEqual(p.kind, "xbox")
        self.assertEqual(t.calls[1], (START_XUSB, b"", 0))
        p.close()
        self.assertEqual(t.calls[-1][0], STOP)
    def test_native_xbox_engine_remap(self):
        from inputforge.core import Binding, Profile, State
        from inputforge.virtual import VirtualEngine
        t = Transport()
        p = NativePad(t, kind="xbox")
        engine = VirtualEngine(p, Profile(output_mode="xbox", virtual_bindings={"A": Binding("V:B")}))
        engine.tick(State(frozenset(("A",)), right=(0, 1)), 0)
        self.assertEqual(t.calls[-1][1], encode_report(state(("B",), right=(0, 1))))
        engine.close()
        self.assertTrue(t.closed)
    def test_version_mismatch(self):
        t = Transport(ABI + 1)
        with self.assertRaises(OSError):
            NativePad(t)
        self.assertTrue(t.closed)
        self.assertEqual([c[0] for c in t.calls],[VERSION])
    def test_start_failure(self):
        t = Transport(fail=START)
        with self.assertRaises(OSError):
            NativePad(t)
        self.assertTrue(t.closed)
    def test_close_failure_still_closes(self):
        t = Transport()
        p = NativePad(t)
        t.fail = REPORT
        with self.assertRaises(OSError):
            p.close()
        self.assertEqual(t.calls[-1][0],STOP)
        self.assertTrue(t.closed)

    def test_feedback_and_stop(self):
        t = Transport()
        p = NativePad(t, kind="xbox")
        self.assertEqual(p.feedback_state, (128*257,65535,None))
        self.assertEqual(t.calls[-1], (FEEDBACK,b"",2))
        t.feedback = bytes((0,0))
        self.assertEqual(p.feedback_state, (0,0,None))
        p.close()
        n = len(t.calls)
        self.assertEqual(p.feedback_state, (0,0,None))
        self.assertEqual(len(t.calls),n)

    def test_hid_has_no_feedback(self):
        t = Transport()
        p = NativePad(t)
        self.assertEqual(p.feedback_state, (0,0,None))
        self.assertNotIn(FEEDBACK,[call[0] for call in t.calls])
        p.close()

    def test_driver_probe_does_not_start(self):
        t = Transport()
        check_native_driver(lambda:t)
        self.assertEqual(t.calls,[(VERSION,b"",4)])
        self.assertTrue(t.closed)
        t = Transport(ABI-1)
        with self.assertRaises(OSError):
            check_native_driver(lambda:t)
        self.assertTrue(t.closed)

    def test_fence_persists_across_profile_switch(self):
        fence = NativeInputFence()
        original = [SimpleNamespace(id="sdl:3"),SimpleNamespace(id="xinput:0")]
        fence.begin(original,"sdl:3")
        self.assertTrue(fence.allows("sdl:3"))
        self.assertFalse(fence.allows("xinput:0"))
        self.assertFalse(fence.allows("sdl:4"))
        with self.assertRaises(OSError):
            fence.begin(original+[SimpleNamespace(id="sdl:4")],"sdl:4")
        fence.begin(original,"sdl:3")
        self.assertFalse(fence.allows("sdl:4"))

    def test_fence_keyboard_and_reusable_slot(self):
        f = NativeInputFence()
        devices = [SimpleNamespace(id="xinput:0")]
        with self.assertRaises(OSError):
            f.begin(devices,"xinput:0")
        self.assertIsNone(f.ids)
        f.begin(devices,"keyboard")
        self.assertEqual(f.ids,frozenset())
        self.assertFalse(f.allows("xinput:0"))

    def test_native_factory_no_fallback(self):
        with self.assertRaises(OSError):
            native_virtual_device("ds4", lambda **kw:self.fail("unexpected factory"))
        t = Transport()
        p = native_virtual_device("xbox",lambda **kw:NativePad(t,**kw))
        self.assertEqual(p.kind,"xbox")
        p.close()
