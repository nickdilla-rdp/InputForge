import tempfile
import unittest
from pathlib import Path
from inputforge.core import Profile
from inputforge.profiles import Library

class LibraryTests(unittest.TestCase):
    def test_migration_and_multiple(self):
        with tempfile.TemporaryDirectory() as d:
            Profile(name="Старый").save(Path(d)/"profile.json")
            lib=Library(d)
            original=lib.active
            self.assertEqual(lib.items[original].name,"Старый")
            new=lib.add(Profile(name="Новый"))
            self.assertNotEqual(original,new)
            lib=Library(d)
            self.assertEqual(lib.active,new)
            self.assertEqual(len(lib.items),4)
            lib.remove(new)
            self.assertEqual(Library(d).active,original)
            for k in list(lib.items):
                if k!=original:lib.remove(k)
            with self.assertRaises(ValueError):lib.remove(original)

    def test_builtin_profiles_link_and_no_reinstall_deleted(self):
        from inputforge.presets import MAIN_ID,GAME_ID
        with tempfile.TemporaryDirectory() as d:
            lib=Library(d);self.assertEqual(lib.active,MAIN_ID)
            self.assertEqual(lib.items[MAIN_ID].bindings["Touchpad"].profile_id,GAME_ID)
            self.assertEqual(lib.items[GAME_ID].virtual_bindings["Touchpad"].profile_id,MAIN_ID)
            self.assertEqual(lib.items[MAIN_ID].bindings["Y"].double_target,"Shift+Alt")
            lib.remove(GAME_ID);self.assertNotIn(GAME_ID,Library(d).items)

    def test_builtin_inversion_migration_preserves_other_settings(self):
        from inputforge.presets import MAIN_ID,GAME_ID
        from inputforge.core import Binding
        with tempfile.TemporaryDirectory() as d:
            lib=Library(d);lib.builtin_version=1
            lib.items[MAIN_ID].invert_y=True
            lib.items[MAIN_ID].bindings["A"]=Binding("F24")
            lib.items[MAIN_ID].sensitivity=321
            custom=lib.add(Profile(name="Пользовательский",invert_y=True))
            lib=Library(d)
            self.assertEqual(lib.builtin_version,2)
            self.assertFalse(lib.items[MAIN_ID].invert_y)
            self.assertEqual(lib.items[MAIN_ID].bindings["A"].target,"F24")
            self.assertEqual(lib.items[MAIN_ID].sensitivity,321)
            self.assertTrue(lib.items[custom].invert_y)
            self.assertEqual(lib.active,custom)
            lib.items[MAIN_ID].invert_y=True;lib.flush()
            self.assertTrue(Library(d).items[MAIN_ID].invert_y) # повторно не сбрасывается
            lib=Library(d);lib.remove(GAME_ID)
            self.assertNotIn(GAME_ID,Library(d).items)
