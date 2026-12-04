import unittest
from inputforge.core import Binding, Engine, Profile, State
from inputforge.keydefs import KEY_DEFS, TARGETS, native_key
from inputforge.windows import SendOutput

class KeysTests(unittest.TestCase):
    def test_catalog(self):
        for name in TARGETS:Binding(name).validate()
        self.assertGreater(len(TARGETS),160)
        for key,code in (("Win",0x5b),("RWin",0x5c),("MediaNext",0xb0),("VolumeUp",0xaf),("F24",0x87),("Num9",0x69)):
            self.assertEqual(KEY_DEFS[key].code,code)
        self.assertEqual(native_key(0x0d,extended=True),"NumEnter")
        self.assertEqual(native_key(0x10,0x36),"RShift")
    def test_outputs(self):
        output=SendOutput.__new__(SendOutput);events=[];output._send=events.append
        output.key("Win",True);output.key("Win",False)
        self.assertEqual((events[0].keyboard.vk,events[0].keyboard.flags),(0x5b,1))
        self.assertEqual(events[1].keyboard.flags,3)
        output.key("Mouse5",True);output.key("Mouse5",False)
        self.assertEqual((events[2].mouse.data,events[2].mouse.flags),(2,0x80))
        self.assertEqual(events[3].mouse.flags,0x100)
        output.key("WheelDown",True);output.key("WheelDown",False)
        self.assertEqual((events[4].mouse.data,events[4].mouse.flags),(0xffffff88,0x800));self.assertEqual(len(events),5)
    def test_win_combo_order(self):
        class Output:
            def __init__(self):self.events=[]
            def key(self,k,d):self.events.append((k,d))
            def move(self,x,y):pass
        o=Output();e=Engine(o,Profile(bindings={"A":Binding("Win+R")}))
        e.tick(State(frozenset({"A"})));e.tick(State())
        self.assertEqual(o.events,[("Win",True),("R",True),("R",False),("Win",False)])
