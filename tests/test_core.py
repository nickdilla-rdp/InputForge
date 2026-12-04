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
