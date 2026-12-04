import unittest
from inputforge.startup import command
class StartupTests(unittest.TestCase):
    def test_quoted_command(self):
        self.assertEqual(command(r"C:\Program Files\InputForge\InputForge.exe",True),r'"C:\Program Files\InputForge\InputForge.exe" --startup')
        with self.assertRaises(ValueError):command("a"*260,True)
