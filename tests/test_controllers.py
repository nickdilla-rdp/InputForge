import ctypes as c
import tempfile
import unittest
from pathlib import Path
from inputforge.controllers import (SDL, Controllers, Device, RawSample, RawLayout, LayoutStore, family_for)
from inputforge.core import Engine, Profile

class MappingTests(unittest.TestCase):
    def test_ds4_clone(self):
        d=Device("1","Wireless Controller","ps","HID","test",False,6,14,1)
        raw=RawSample((.5,-.25,-.75,1.,-1.,.5),frozenset((1,2,6,12,13)),(3,))
        state=RawLayout.default(d).state(raw)
        self.assertEqual(state.buttons,frozenset(("A","B","LT","Guide","Touchpad","D-pad Up","D-pad Right")))
        self.assertEqual(state.left,(.5,.25));self.assertEqual(state.right,(-.75,-.5));self.assertEqual(state.triggers,(1.,0.))
        idle=RawSample((0.,0.,0.,1.,-1.,0.),frozenset(),(0,))
        self.assertEqual(RawLayout.default(d).state(idle).triggers,(0.,0.))
    def test_layout_saved(self):
        d=Device("1","Wireless Controller","ps","HID","test",False,6,14,1)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"device-mappings.json";layout=RawLayout((0,1,3,4),(False,True,True,False),{"A":4},0)
            LayoutStore(p).save(d,layout)
            loaded=LayoutStore(p).get(d)
            self.assertEqual(loaded.state(RawSample((0,0,0,.5,-.3,0),frozenset((4,)),(0,))).right,(-.5,-.3))
            self.assertIn("A",loaded.state(RawSample((),frozenset((4,)))).buttons)
    def test_family(self):
        for n in ("Wireless Controller","DualShock 4","PLAYSTATION(R)3 Controller"):self.assertEqual(family_for(n),"ps")
        self.assertEqual(family_for("Generic",4),"ps")
        self.assertEqual(family_for("Switch Pro Controller"),"switch")
    def test_disconnected_engine_releases(self):
        d=Device("1","Wireless Controller","ps","HID","test",False,6,14,1)
        class Output:
            def __init__(self):self.events=[]
            def key(self,k,down):self.events.append((k,down))
            def move(self,x,y):pass
        o=Output();e=Engine(o,Profile.default());e.tick(RawLayout.default(d).state(RawSample((0,0,0,0,0,0),frozenset((1,)),(0,))));e.tick(None)
        self.assertEqual(o.events,[("Space",True),("Space",False)])

class SDLTests(unittest.TestCase):
    def setUp(self):
        try:self.sdl=SDL()
        except (OSError,ImportError) as exc:
            import sys
            if sys.platform=="win32":raise
            self.skipTest(str(exc))
    def tearDown(self):self.sdl.close()
    def attach(self,kind,buttons):
        s=self.sdl
        for n,ret,args in (
              ("JoystickAttachVirtual",c.c_int,[c.c_int,c.c_int,c.c_int,c.c_int]),
              ("JoystickDetachVirtual",c.c_int,[c.c_int]),
              ("JoystickSetVirtualAxis",c.c_int,[c.c_void_p,c.c_int,c.c_int16]),
              ("JoystickSetVirtualButton",c.c_int,[c.c_void_p,c.c_int,c.c_uint8]),
              ("JoystickSetVirtualHat",c.c_int,[c.c_void_p,c.c_int,c.c_uint8])):
            f=getattr(s.lib,"SDL_"+n);f.restype=ret;f.argtypes=args;setattr(s,n,f)
        index=s.JoystickAttachVirtual(kind,6,buttons,1);self.assertGreaterEqual(index,0)
        instance=s.JoystickGetDeviceInstanceID(index)
        key=f"sdl:{instance}";d=next(d for d in s.scan() if d.id==key)
        return index,d,s.opened[key][1]
    def test_mapped_virtual(self):
        s=self.sdl;i,d,joy=self.attach(1,21)
        try:
            self.assertTrue(d.mapped)
            self.assertEqual(s.JoystickSetVirtualButton(joy,0,1),0)
            self.assertEqual(s.JoystickSetVirtualAxis(joy,1,-16384),0)
            self.assertEqual(s.JoystickSetVirtualAxis(joy,4,32767),0);s.pump()
            state=s.read(d,RawLayout.default(d));self.assertIn("A",state.buttons);self.assertAlmostEqual(state.left[1],.5,places=2);self.assertAlmostEqual(state.triggers[0],1.)
        finally:
            self.assertEqual(s.JoystickDetachVirtual(i),0);s.scan()
        self.assertIsNone(s.read(d,RawLayout.default(d)))
    def test_fenced_scan_never_opens_new_virtual(self):
        s=self.sdl;i,d,joy=self.attach(1,21)
        j=s.JoystickAttachVirtual(1,6,21,1)
        self.assertGreaterEqual(j,0)
        new_key=f"sdl:{s.JoystickGetDeviceInstanceID(j)}"
        try:
            self.assertEqual([x.id for x in s.scan({d.id})],[d.id])
            self.assertNotIn(new_key,s.opened)
            self.assertEqual(s.scan(set()),[])
            self.assertNotIn(d.id,s.opened)
        finally:
            s.JoystickDetachVirtual(j);s.JoystickDetachVirtual(i);s.scan()

    def test_raw_virtual(self):
        s=self.sdl;i,d,joy=self.attach(0,14)
        try:
            self.assertFalse(d.mapped);self.assertEqual(d.axes,6);self.assertEqual(d.buttons,14)
            s.JoystickSetVirtualButton(joy,1,1);s.JoystickSetVirtualHat(joy,0,3);s.pump()
            raw=s.raw(d.id);self.assertIn(1,raw.buttons);self.assertEqual(raw.hats,(3,))
            from dataclasses import replace
            ps=replace(d,family="ps")
            state=s.read(ps,RawLayout.default(ps));self.assertIn("A",state.buttons);self.assertIn("D-pad Up",state.buttons)
        finally:s.JoystickDetachVirtual(i);s.scan()

class TriggerCalibrationTests(unittest.TestCase):
    def test_trigger_axis_reverse(self):
        from inputforge.controllers import RawLayout,RawSample
        layout=RawLayout(trigger_axes=(4,5),trigger_rest=(-1,1),trigger_full=(1,-1),buttons={"LT":0})
        s=layout.validate().state(RawSample((0,0,0,0,0.,0.),frozenset((0,)),()))
        self.assertEqual(s.triggers,(.5,.5));self.assertNotIn("LT",s.buttons)
        with self.assertRaises(ValueError):RawLayout(trigger_axes=(0,-1),trigger_rest=(0,0),trigger_full=(0,1)).validate()

class FencedControllerTests(unittest.TestCase):
    def test_no_reusable_slot_fallback(self):
        from unittest.mock import Mock
        c = Controllers.__new__(Controllers)
        c.sdl = Mock()
        c.sdl.scan.return_value = []
        c.xinput = Mock()
        c.winmm = Mock()
        self.assertEqual(c.scan(frozenset({"sdl:1"})),[])
        c.sdl.scan.assert_called_once_with(frozenset({"sdl:1"}))
        c.xinput.read.assert_not_called()
        c.winmm.scan.assert_not_called()
