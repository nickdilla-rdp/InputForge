import tempfile
import unittest
from pathlib import Path
from inputforge.core import *

class Output:
    def __init__(self): self.events=[]
    def key(self,k,d): self.events.append((k,d))
    def move(self,x,y): self.events.append((x,y))
class CoreTests(unittest.TestCase):
    def engine(self,b,**kwargs):
        out=Output(); return Engine(out,Profile(bindings=b,**kwargs)),out
    def test_hold_and_disconnect(self):
        e,o=self.engine({"A":Binding("Space")})
        e.tick(State(frozenset({"A"})),0)
        e.tick(State(frozenset({"A"})),.01)
        e.tick(None,.02)
        self.assertEqual(o.events,[("Space",True),("Space",False)])
    def test_shared_key(self):
        e,o=self.engine({"A":Binding("R"),"B":Binding("R")})
        for buttons in ({"A"},{"A","B"},{"B"},set()): e.tick(State(frozenset(buttons)))
        self.assertEqual(o.events,[("R",True),("R",False)])
    def test_combo_order(self):
        e,o=self.engine({"A":Binding("Ctrl+R")})
        e.tick(State(frozenset({"A"}))); e.tick(State())
        self.assertEqual(o.events,[("Ctrl",True),("R",True),("R",False),("Ctrl",False)])
    def test_toggle(self):
        e,o=self.engine({"A":Binding("R","toggle")})
        for buttons in ({"A"},set(),{"A"},set()): e.tick(State(frozenset(buttons)))
        self.assertEqual(o.events,[("R",True),("R",False)])
    def test_turbo(self):
        e,o=self.engine({"A":Binding("R","turbo")},turbo_hz=5)
        for t in (0,.05,.12,.21): e.tick(State(frozenset({"A"})),t)
        e.reset()
        self.assertEqual(o.events,[("R",True),("R",False),("R",True),("R",False)])
    def test_curve(self):
        self.assertEqual(curve(.05,0,.1,1),(0,0))
        self.assertAlmostEqual(curve(1,0,.1,2)[0],1)
        self.assertAlmostEqual(curve(1,1,.1,2)[0],2**-.5)
    def test_mouse(self):
        e,o=self.engine({},sensitivity=100)
        for t in (0,.02,.04): e.tick(State(right=(1,1)),t)
        self.assertEqual(o.events,[(1,-1),(1,-1)])
    def test_trigger_hysteresis(self):
        e,o=self.engine({"RT":Binding("Mouse1")})
        for t in (.5,.4,.2): e.tick(State(triggers=(0,t)))
        self.assertEqual(o.events,[("Mouse1",True),("Mouse1",False)])
    def test_profile(self):
        p=Profile.default()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"profile.json"; p.save(path)
            self.assertEqual(p,Profile.load(path))
    def test_invalid(self):
        for p in (Profile(deadzone=1),Profile(bindings={"A":Binding("Unknown")}), Profile(turbo_hz=float("nan"))):
            with self.assertRaises(ValueError): p.validate()

    def test_long_and_double(self):
        e,o=self.engine({"A": Binding("R","long",300)})
        for t,button in ((0,True),(.2,True),(.31,True),(.4,False)):
            e.tick(State(frozenset({"A"} if button else ())),t)
        self.assertEqual(o.events,[("R",True),("R",False)])
        e,o=self.engine({"A":Binding("E","double",300)})
        for t,button in ((0,True),(.05,False),(.15,True),(.25,False),(.6,True),(.8,False)):
            e.tick(State(frozenset({"A"} if button else ())),t)
        self.assertEqual(o.events,[("E",True),("E",False)])

    def test_gamepad_chord_priority_and_release(self):
        combo=chord_key(("A","LB"))
        e,o=self.engine({"A":Binding("Space"),"LB":Binding("Shift"),combo:Binding("Ctrl+R")})
        for t,keys in ((0,{"LB"}),(.03,{"A","LB"}),(.13,{"A"}),(.25,set())):
            e.tick(State(frozenset(keys)),t)
        self.assertEqual(o.events,[("Ctrl",True),("R",True),("R",False),("Ctrl",False)])
    def test_chord_does_not_swallow_short_single(self):
        e,o=self.engine({"A":Binding("Space"),chord_key(("A","LB")):Binding("R")})
        for t,keys in ((0,{"A"}),(.05,set()),(.06,set()),(.2,{"A"}),(.31,{"A"}),(.4,set())):
            e.tick(State(frozenset(keys)),t)
        self.assertEqual(o.events,[("Space",True),("Space",False),("Space",True),("Space",False)])
    def test_longest_chord_wins(self):
        e,o=self.engine({chord_key(("A","B")):Binding("Q"),chord_key(("A","B","X")):Binding("E")})
        e.tick(State(frozenset({"A","B","X"})),0)
        self.assertEqual(o.events,[("E",True)])
    def test_right_stick_directions(self):
        e,o=self.engine({"Right Up":Binding("Up"),"Right Right":Binding("Right")},mouse_enabled=False)
        e.tick(State(right=(1,1)),0);e.tick(State(),.01)
        self.assertEqual(o.events,[("Right",True),("Up",True),("Right",False),("Up",False)])
    def test_profile_action_releases_outputs_and_waits_for_neutral(self):
        e,o=self.engine({"A":Binding("Space"),"B":Binding(profile_id="next")})
        self.assertIsNone(e.tick(State(frozenset({"A"})),0))
        self.assertEqual(e.tick(State(frozenset({"A","B"})),.1),"next")
        self.assertEqual(o.events,[("Space",True),("Space",False)])
        e=Engine(o,Profile(bindings={"B":Binding(profile_id="previous")}),wait_neutral=True)
        self.assertIsNone(e.tick(State(frozenset({"B"})),.2))
        self.assertIsNone(e.tick(State(),.3))
        self.assertEqual(e.tick(State(frozenset({"B"})),.4),"previous")
    def test_profile_action_modes(self):
        e,o=self.engine({"A":Binding(mode="long",delay_ms=200,profile_id="next")})
        self.assertIsNone(e.tick(State(frozenset({"A"})),0))
        self.assertIsNone(e.tick(State(frozenset({"A"})),.1))
        self.assertEqual(e.tick(State(frozenset({"A"})),.21),"next")
        for b in (Binding("Space",profile_id="next"),Binding(mode="turbo",profile_id="next"),Binding(profile_id="bad")):
            with self.assertRaises(ValueError):b.validate()
    def test_old_profile_and_chord_roundtrip(self):
        old=Profile.from_dict({"schema":1,"bindings":{"A":{"target":"Space","mode":"hold","delay_ms":350}}})
        self.assertEqual(old.bindings["A"].profile_id,"")
        old.bindings[chord_key(("A","B"))]=Binding(profile_id="next")
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"p.json";old.save(path);self.assertEqual(Profile.load(path),old)
        with self.assertRaises(ValueError):Profile(bindings={"B+A":Binding("E")}).validate()

    def test_sequence_steps_and_reset(self):
        seq=[{"target":"Ctrl+R","hold_ms":100,"pause_ms":50},{"target":"E","hold_ms":100,"pause_ms":0}]
        e,o=self.engine({"A":Binding(sequence=seq)})
        for t,keys in ((0,{"A"}),(.11,set()),(.17,set()),(.28,set()),(.3,set())):e.tick(State(frozenset(keys)),t)
        self.assertEqual(o.events,[("Ctrl",True),("R",True),("R",False),("Ctrl",False),("E",True),("E",False)])
        e.tick(State(frozenset({"A"})),.4);e.tick(None,.45)
        self.assertEqual(o.events[-4:],[("Ctrl",True),("R",True),("R",False),("Ctrl",False)])
    def test_sequence_overlaps_held_key(self):
        e,o=self.engine({"A":Binding(sequence=[{"target":"R","hold_ms":100,"pause_ms":0}]),"B":Binding("R")})
        for t,keys in ((0,{"B"}),(.01,{"A","B"}),(.12,{"B"}),(.2,set())):e.tick(State(frozenset(keys)),t)
        self.assertEqual(o.events,[("R",True),("R",False)])

class MergeTests(unittest.TestCase):
    def test_combined_devices(self):
        from inputforge.core import merge_states
        a=State(frozenset(("A",)),(.8,0),(0,.2),(.3,0))
        b=State(frozenset(("B",)),(.2,0),(0,-.8),(0,.9))
        self.assertEqual(merge_states([a,b,None]),State(frozenset(("A","B")),(.8,0),(0,-.8),(.3,.9)))
        self.assertEqual(merge_states([None,b]),b)
        self.assertIsNone(merge_states([None]))

class SensorTests(unittest.TestCase):
    def test_gyro_touch_opt_in_and_contact_reset(self):
        out=Output();e=Engine(out,Profile(mouse_enabled=False,gyro_mouse=True,touch_mouse=True,gyro_gain=100,touch_gain=1000))
        e.tick(State(gyro=(0,1,0),touch=(.2,.2)),0)
        e.tick(State(gyro=(0,1,0),touch=(.3,.2)),.02)
        self.assertEqual(out.events,[(97,0)]) # 100 touch pixels minus 2 gyro, float truncation
        e.tick(State(),.03);e.tick(State(touch=(.9,.9)),.04)
        self.assertEqual(len(out.events),1)
        e.reset();e.tick(State(touch=(.1,.1)),.05);self.assertEqual(len(out.events),1)
    def test_sensors_disabled_by_default(self):
        out=Output();e=Engine(out,Profile())
        e.tick(State(gyro=(0,5,0),touch=(.1,.1)),0)
        e.tick(State(gyro=(0,5,0),touch=(.3,.3)),.03)
        self.assertEqual(out.events,[])

class LayerAndDoubleTests(unittest.TestCase):
    def test_dual_action_single_tap_and_double(self):
        o=Output();e=Engine(o,Profile(bindings={"Y":Binding("O",double_target="Alt+Shift")},mouse_enabled=False))
        e.tick(State(frozenset(("Y",))),0);e.tick(State(),.05);e.tick(State(),.36)
        self.assertEqual(o.events,[("O",True)])
        e.tick(State(),.37);self.assertEqual(o.events[-1],("O",False))
        e.tick(State(frozenset(("Y",))),1);e.tick(State(),1.02);e.tick(State(frozenset(("Y",))),1.1)
        self.assertEqual(o.events[-2:],[("Alt",True),("Shift",True)])
        e.tick(State(),1.2);self.assertEqual(o.events[-2:],[("Alt",False),("Shift",False)])
    def test_hold_layer_overlay_and_release(self):
        o=Output();e=Engine(o,Profile(bindings={"A":Binding("A"),"B":Binding("B"),"LB":Binding("Q")},layers=[Layer("L","LB",bindings={"A":Binding("R")})]))
        e.tick(State(frozenset(("A",))),0)
        e.tick(State(frozenset(("A","LB","B"))),.1)
        self.assertEqual(e.active_layer,0);self.assertEqual(e.active,{"R","B"})
        e.tick(State(frozenset(("A","B"))),.2)
        self.assertEqual(e.active_layer,None);self.assertEqual(e.active,{"A","B"})
        self.assertNotIn(("Q",True),o.events)
        e.reset();self.assertFalse(e.active)
    def test_toggle_layer_roundtrip(self):
        p=Profile(bindings={"A":Binding("A")},layers=[Layer("L","LB","toggle",{"A":Binding("R")})])
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"p";p.save(f);self.assertEqual(p,Profile.load(f))
        o=Output();e=Engine(o,p)
        for t,keys in enumerate((("LB",),(),("A",),(),("LB",),(),("A",))):e.tick(State(frozenset(keys)),t)
        self.assertIn(("R",True),o.events);self.assertEqual(e.active,{"A"})
    def test_curve_points(self):
        self.assertAlmostEqual(custom_axis(.5,[[0,0],[.5,.8],[1,1]]),.8)
        self.assertAlmostEqual(custom_axis(-.25,[[0,0],[.5,.8],[1,1]]),-.4)

    def test_alt_tab_repeat_keeps_modifier(self):
        out=Output();e=Engine(out,Profile(bindings={"B":Binding("Alt+Tab","turbo",repeat_interval_ms=10000,hold_modifiers=True)}))
        state=State(frozenset(("B",)))
        e.tick(state,0);e.tick(state,.1);e.tick(state,1)
        self.assertEqual(out.events,[("Alt",True),("Tab",True),("Tab",False)])
        e.tick(state,10);e.tick(State(),10.1)
        self.assertEqual(out.events[-3:],[("Tab",True),("Tab",False),("Alt",False)])

    def test_builtin_mouse_directions(self):
        from inputforge.presets import builtins,MAIN_ID
        for stick,sign,index in (((1,0),1,0),((-1,0),-1,0),((0,1),-1,1),((0,-1),1,1)):
            out=Output();e=Engine(out,builtins()[MAIN_ID])
            e.tick(State(),0);e.tick(State(right=stick),.02)
            moves=[v for v in out.events if isinstance(v[0],int)]
            self.assertTrue(moves)
            self.assertGreater(moves[-1][index]*sign,0)
            self.assertEqual(moves[-1][1-index],0)

    def test_smooth_trigger_scroll_proportional_and_stop(self):
        class ScrollOutput(Output):
            def scroll(self,x,y):self.events.append(("scroll",x,y))
        def run(pressure,side):
            out=ScrollOutput();p=Profile(bindings={"LT":Binding("WheelDown","turbo"),"RT":Binding("WheelUp","turbo")})
            e=Engine(out,p);e.tick(State(),0)
            for i in range(1,126):e.tick(State(triggers=(pressure,0) if side==0 else (0,pressure)),i*.008)
            events=[v for v in out.events if v[0]=="scroll"]
            self.assertTrue(events)
            self.assertTrue(all(abs(v[2])<120 for v in events))
            self.assertTrue(all(v[2]<0 if side==0 else v[2]>0 for v in events))
            count=len(out.events);e.tick(State(),1.008);e.tick(None,1.016);self.assertEqual(len(out.events),count)
            return abs(sum(v[2] for v in events))
        self.assertGreater(run(1.,1),run(.35,1)*2)
        self.assertAlmostEqual(run(1.,0),1440,delta=1)

    def test_smooth_scroll_keeps_custom_repeat_and_cancels_opposite(self):
        class ScrollOutput(Output):
            def scroll(self,x,y):self.events.append(("scroll",x,y))
        out=ScrollOutput();e=Engine(out,Profile(bindings={"LT":Binding("WheelDown","turbo"),"RT":Binding("WheelUp","turbo")}))
        e.tick(State(),0);e.tick(State(triggers=(1,1)),.02);self.assertEqual(out.events,[])
        e=Engine(out,Profile(bindings={"LT":Binding("WheelDown","turbo",repeat_interval_ms=100)}))
        for t in (0,.04,.06,.11):e.tick(State(triggers=(1,0)),t)
        self.assertEqual(out.events,[("WheelDown",True),("WheelDown",False),("WheelDown",True)])

    def test_scroll_waits_for_neutral_and_layer_consumes_trigger(self):
        class ScrollOutput(Output):
            def scroll(self,x,y):self.events.append(("scroll",x,y))
        out=ScrollOutput();p=Profile(bindings={"LT":Binding("WheelDown","turbo")},layers=[Layer("L","LT","hold")])
        e=Engine(out,p,wait_neutral=True)
        e.tick(State(triggers=(.2,0)),0);e.tick(State(triggers=(.2,0)),.02)
        self.assertEqual(out.events,[])
        e.tick(State(),.03);e.tick(State(triggers=(1,0)),.05);e.tick(State(triggers=(1,0)),.07)
        self.assertEqual(out.events,[])
