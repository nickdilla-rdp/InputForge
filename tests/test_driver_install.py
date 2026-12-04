import unittest
from unittest.mock import patch
from inputforge import driver_install as d

class DriverInstallTests(unittest.TestCase):
    def test_preexisting_never_claimed(self):
        with patch.object(d,"driver_present",return_value=True),patch.object(d,"verify_and_install") as run,patch.object(d,"record_owner") as own:
            self.assertIn("уже установлен",d.install());run.assert_not_called();own.assert_not_called()
    def test_install_records_only_verified_identity(self):
        with patch.object(d,"driver_present",return_value=False),patch.object(d,"verify_and_install",return_value=0),patch.object(d,"installed_product",return_value=True),patch.object(d,"product_identity",return_value="test-package"),patch.object(d,"record_owner") as own:
            self.assertIn("установлен",d.install("test.exe"));own.assert_called_once_with("test-package")
    def test_failed_install_never_claimed(self):
        for code,installed in ((1602,False),(0,False)):
            with patch.object(d,"driver_present",return_value=False),patch.object(d,"verify_and_install",return_value=code),patch.object(d,"installed_product",return_value=installed),patch.object(d,"record_owner") as own:
                with self.assertRaises(OSError):d.install("test.exe")
                own.assert_not_called()
    def test_unrelated_or_reinstalled_package_is_not_removed(self):
        with patch.object(d,"owner_value",return_value="previous"),patch.object(d,"product_identity",return_value="new"),patch.object(d,"elevated") as run:
            self.assertIn("оставлен",d.uninstall());run.assert_not_called()
    def test_remove_owned_package(self):
        with patch.object(d,"owned",return_value=True),patch.object(d,"system_msiexec",return_value="msiexec.exe"),patch.object(d,"elevated",return_value=0) as run,patch.object(d,"installed_product",return_value=False),patch.object(d,"record_owner") as own:
            self.assertIn("удалён",d.uninstall());run.assert_called_once_with("msiexec.exe",f"/x {d.PRODUCT} /norestart");own.assert_called_once_with("")
    def test_cancel_remove_keeps_ownership(self):
        with patch.object(d,"owned",return_value=True),patch.object(d,"system_msiexec",return_value="msiexec.exe"),patch.object(d,"elevated",return_value=1602),patch.object(d,"record_owner") as own:
            with self.assertRaises(OSError):d.uninstall()
            own.assert_not_called()

    def test_digest_mismatch_blocks_setup(self):
        from io import BytesIO
        import hashlib
        with self.assertRaises(ValueError):d.verify_digest(BytesIO(b"invalid"))
        with patch.object(d,"SHA256",hashlib.sha256(b"verified").hexdigest()):
            d.verify_digest(BytesIO(b"verified"))

    def test_no_driver_install_without_explicit_file(self):
        with patch.object(d,"driver_present",return_value=False),patch.object(d,"verify_and_install") as run:
            with self.assertRaises(ValueError):d.install()
            run.assert_not_called()

    def test_selected_file_is_passed_to_verifier(self):
        from pathlib import Path
        with patch.object(d,"driver_present",return_value=False),patch.object(d,"verify_and_install",return_value=None) as run:
            d.install("ViGEmBus.exe")
            run.assert_called_once_with(Path("ViGEmBus.exe").resolve())
