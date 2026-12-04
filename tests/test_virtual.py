import ctypes as c
import unittest
from inputforge.core import Profile,Binding,State,chord_key
from inputforge.virtual import DriverError,check_driver,VirtualEngine,VirtualDevice,xbox_report,ds4_report,SUCCESS,XUSBReport,DS4Report
from inputforge.keyboard_input import keyboard_state,RawMouse,RawHeader

class FakeDevice:
    def __init__(self,kind="xbox"):self.kind=kind;self.states=[];self.closed=False
    def send(self,state):self.states.append(state)
    def close(self):self.closed=True

class FakeClient:
    def __init__(self,connect=SUCCESS):self.calls=[];self.connect=connect
    def __getattr__(self,n):
        def f(*args):
            self.calls.append((n,args))
            if n=="vigem_alloc":return 1
            if n.endswith("_alloc"):return 2
            if n=="vigem_connect":return self.connect
            return SUCCESS
        return f

class VirtualTests(unittest.TestCase):
    def test_report_abi(self):
        self.assertEqual(c.sizeof(XUSBReport),12)
        self.assertEqual(c.sizeof(DS4Report),10)
        self.assertEqual(c.sizeof(RawMouse),24)
        self.assertEqual(c.sizeof(RawHeader),24 if c.sizeof(c.c_void_p)==8 else 16)
    def test_xbox_report(self):
        r=xbox_report(State(frozenset(("A","LB","D-pad Up")),(-1,1),(0,.5),(.5,1)))
        self.assertEqual(r.buttons,0x1101)
        self.assertEqual((r.lx,r.ly,r.rx,r.ry),(-32768,32767,0,16384))
        self.assertEqual((r.lt,r.rt),(128,255))
    def test_ds4_report(self):
        r=ds4_report(State(frozenset(("A","Touchpad","Guide","D-pad Up","D-pad Right")),(-1,1),(1,-1),(0,.5)))
        self.assertEqual((r.lx,r.ly,r.rx,r.ry),(0,0,255,255))
        self.assertEqual(r.buttons,0x821);self.assertEqual(r.special,3)
        n=ds4_report(State());self.assertEqual((n.lx,n.ly,n.buttons),(128,128,8))
    def test_virtual_passthrough(self):
        d=FakeDevice();p=Profile.default();p.output_mode="xbox"
        e=VirtualEngine(d,p);state=State(frozenset(("A","LB")),(.2,.8),(-.5,0),(.3,.7))
        e.tick(state,0)
        self.assertEqual(d.states[-1],state);e.reset();self.assertEqual(d.states[-1],State())
    def test_remap_and_block(self):
        d=FakeDevice("ds4")
        p=Profile(output_mode="ds4",virtual_bindings={"A":Binding("V:B+V:LB"),"LT":Binding(),"Right Up":Binding("V:X")})
        e=VirtualEngine(d,p)
        e.tick(State(frozenset(("A",)),right=(0,1),triggers=(.8,.4)),0)
        n=d.states[-1]
        self.assertEqual(n.buttons,frozenset(("B","LB","X")))
        self.assertEqual(n.right,(0,0));self.assertEqual(n.triggers,(0,.4))
    def test_switch_neutral(self):
        d=FakeDevice();p=Profile(output_mode="xbox",virtual_bindings={chord_key(("LB","RB")):Binding(profile_id="next")})
        e=VirtualEngine(d,p)
        self.assertEqual(e.tick(State(frozenset(("LB","RB"))),0),"next")
        self.assertEqual(d.states[-1],State())
        e.close();self.assertTrue(d.closed)
    def test_driver_failure_cleanup(self):
        f=FakeClient(connect=0xE0000001)
        with self.assertRaises(OSError):VirtualDevice("xbox",f)
        self.assertEqual([n for n,_ in f.calls],["vigem_alloc","vigem_connect","vigem_free"])
    def test_driver_close_and_dedup(self):
        f=FakeClient();d=VirtualDevice("ds4",f);d.send(State());d.send(State(frozenset(("A",))));d.close();d.close()
        n=[name for name,_ in f.calls]
        self.assertEqual(n.count("vigem_target_ds4_update"),3)
        self.assertEqual(n.count("vigem_target_remove"),1)
        self.assertEqual(n.count("vigem_free"),1)
    def test_keyboard_mapping(self):
        down={"W","D","Mouse1","Ctrl","R"}
        n=keyboard_state({"Left Up":"W","Left Right":"D","RT":"Mouse1","A":"Ctrl+R"},down.__contains__,(12,-6),24)
        self.assertEqual(n.left,(1,1));self.assertEqual(n.right,(.5,.25));self.assertEqual(n.triggers,(0,1));self.assertIn("A",n.buttons)
    def test_reject_invalid_virtual(self):
        for p in (Profile(virtual_bindings={"A":Binding("A")}),Profile(keyboard_input={"A":"WheelUp"}),Profile(output_mode="bad"),Profile(process_names=["C:/game.exe"])):
            with self.assertRaises(ValueError):p.validate()

    def test_virtual_layer_remaps_analog_and_consumes_modifier(self):
        from inputforge.core import Layer
        p=Profile(output_mode="xbox",layers=[Layer("L","LB",virtual_bindings={"A":Binding("V:B"),"Right Up":Binding("V:Y")})])
        d=FakeDevice();e=VirtualEngine(d,p)
        e.tick(State(frozenset(("LB","A")),right=(0,1)),0)
        self.assertEqual(d.states[-1].buttons,frozenset(("B","Y")))
        self.assertEqual(d.states[-1].right,(0,0))
        e.tick(State(frozenset(("A",)),right=(0,1)),.1)
        self.assertEqual(d.states[-1].buttons,frozenset(("A",)))
        self.assertEqual(d.states[-1].right,(0,1))

    def test_driver_probe_does_not_create_controller(self):
        f=FakeClient();check_driver(f)
        self.assertEqual([n for n,_ in f.calls],["vigem_alloc","vigem_connect","vigem_disconnect","vigem_free"])
        for code,expected in ((0xE0000001,"не обнаружен"),(0xE0000008,"несовместима"),(0xE0000009,"доступ")):
            f=FakeClient(connect=code)
            with self.assertRaises(DriverError) as err:check_driver(f)
            self.assertEqual(err.exception.code,code)
            self.assertIn(expected,str(err.exception))
            self.assertEqual([n for n,_ in f.calls],["vigem_alloc","vigem_connect","vigem_free"])
