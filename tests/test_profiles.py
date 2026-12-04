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
            self.assertEqual(len(lib.items),2)
            lib.remove(new)
            self.assertEqual(Library(d).active,original)
            with self.assertRaises(ValueError):lib.remove(original)
