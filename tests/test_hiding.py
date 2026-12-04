import json,tempfile,unittest
from inputforge.hiding import Hiding,parse_snapshot,inventory
PAD=r"HID\VID_1234&PID_0001\7&123"
EXE=r"C:\InputForge\InputForge.exe"
class Fake:
    def __init__(self):self.cloak=False;self.inverse=False;self.apps=set();self.devices=set()
    def __call__(self,*args):
        if args==("--dev-gaming",):return json.dumps([{"friendlyName":"Pad","devices":[{"present":True,"gamingDevice":True,"deviceInstancePath":PAD},{"present":True,"gamingDevice":False,"deviceInstancePath":r"HID\Keyboard"}]}])
        if args[0]=="--cloak-state":
            return "\n".join(["--cloak-on" if self.cloak else "--cloak-off","--inv-on" if self.inverse else "--inv-off"]+[f'--dev-hide "{d}"' for d in self.devices]+[f'--app-reg "{a}"' for a in self.apps])
        i=iter(args)
        for a in i:
            if a=="--cloak-on":self.cloak=True
            elif a=="--cloak-off":self.cloak=False
            elif a=="--dev-hide":self.devices.add(next(i))
            elif a=="--dev-unhide":self.devices.discard(next(i))
            elif a=="--app-reg":self.apps.add(next(i))
            elif a=="--app-unreg":self.apps.discard(next(i))
        return ""
class HidingTests(unittest.TestCase):
    def test_session_restores_own_entries(self):
        f=Fake();f.apps.add("Other.exe")
        with tempfile.TemporaryDirectory() as d:
            h=Hiding(d,f,EXE);self.assertEqual(h.devices(),{PAD:"Pad"})
            h.activate(PAD);self.assertTrue(f.cloak);self.assertIn(PAD,f.devices);self.assertIn(EXE,f.apps)
            h.restore();self.assertFalse(f.cloak);self.assertEqual(f.apps,{"Other.exe"});self.assertFalse(f.devices)
    def test_refuses_global_change(self):
        f=Fake();f.devices.add("Other")
        with tempfile.TemporaryDirectory() as d:
            h=Hiding(d,f,EXE)
            with self.assertRaises(OSError):h.activate(PAD)
            self.assertFalse(h.path.exists())
    def test_preserves_existing_and_new_device(self):
        f=Fake();f.cloak=True;f.devices.add("Other");f.apps.add(EXE)
        with tempfile.TemporaryDirectory() as d:
            h=Hiding(d,f,EXE);h.activate(PAD)
            f.devices.add("New");h.restore()
            self.assertTrue(f.cloak);self.assertEqual(f.devices,{"Other","New"});self.assertIn(EXE,f.apps)
