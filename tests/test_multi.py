import unittest
from inputforge.core import Profile,Binding,State
from inputforge.multi import MultiEngine
class Output:
    def __init__(self):self.events=[]
    def key(self,k,d):self.events.append((k,d))
    def move(self,x,y):pass
class Virtual:
    def __init__(self,kind):self.kind=kind;self.states=[];self.closed=False
    def send(self,state):self.states.append(state)
    def close(self):self.closed=True
class MultiTests(unittest.TestCase):
    def test_shared_key_independent_release(self):
        out=Output();p=Profile(bindings={"A":Binding("R")})
        multi=MultiEngine({"d1":"p","d2":"p"},{"p":p},out,wait_neutral=False)
        down=State(frozenset(("A",)));values={"d1":down,"d2":down}
        multi.tick(values.get,0);self.assertEqual(out.events,[("R",True)])
        values.pop("d1");multi.tick(values.get,.1);self.assertEqual(out.events,[("R",True)])
        values["d2"]=State();multi.tick(values.get,.2);self.assertEqual(out.events,[("R",True),("R",False)])
        multi.close()
    def test_independent_modes_and_switch(self):
        out=Output();p=Profile(bindings={"A":Binding("Space"),"Touchpad":Binding(profile_id="next")})
        v=Profile(output_mode="xbox")
        multi=MultiEngine({"d1":"p","d2":"v"},{"p":p,"v":v},out,Virtual,False)
        d2=multi.engines["d2"].output
        values={"d1":State(frozenset(("Touchpad",))),"d2":State(frozenset(("B",)))}
        multi.tick(values.get,0)
        self.assertEqual(multi.assignments,{"d1":"v","d2":"v"})
        self.assertIsNot(multi.engines["d1"].output,d2)
        self.assertEqual(d2.states[-1].buttons,frozenset(("B",)))
        multi.close();self.assertTrue(d2.closed)
