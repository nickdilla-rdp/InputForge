import hashlib
import tempfile
import unittest
from pathlib import Path
from inputforge.updater import (version_tuple, asset_url, select_update, checksum_for,
                               validate_url, file_sha)

def release(tag, installed=True, draft=False):
    name=f"InputForge-Setup-{tag[1:]}-x64.exe" if installed else "InputForge.exe"
    return {"tag_name":tag,"draft":draft,"assets":[
        {"name":name,"browser_download_url":asset_url(tag,name),"size":1024,"state":"uploaded"},
        {"name":"SHA256SUMS.txt","browser_download_url":asset_url(tag,"SHA256SUMS.txt"),"state":"uploaded"}]}

class UpdateTests(unittest.TestCase):
    def test_numeric_order(self):
        self.assertGreater(version_tuple("v0.10.0"),version_tuple("0.9.9"))
    def test_newest_only(self):
        self.assertEqual(select_update([release("v0.11.0",draft=True),release("v0.9.0"),release("v0.10.0")],"0.8.0",True).tag,"v0.10.0")
        self.assertIsNone(select_update([release("v0.8.0")],"0.8.0",True))
    def test_portable_asset(self):
        self.assertEqual(select_update([release("v0.9.0",False)],"0.8.0",False).name,"InputForge.exe")
    def test_wrong_repository(self):
        r=release("v0.9.0"); r["assets"][0]["browser_download_url"]="https://github.com/other/repo/file.exe"
        self.assertIsNone(select_update([r],"0.8.0",True))
    def test_redirect_restrictions(self):
        for url in ("http://github.com/file","https://evil.example/a","https://github.com@evil.example/a","https://github.com:444/a"):
            with self.assertRaises(ValueError):validate_url(url)
        self.assertEqual(validate_url("https://release-assets.githubusercontent.com/a"),"https://release-assets.githubusercontent.com/a")
    def test_sha256(self):
        h=hashlib.sha256(b"test").hexdigest()
        self.assertEqual(checksum_for(f"{h}  InputForge.exe\n".encode(),"InputForge.exe"),h)
        with self.assertRaises(ValueError):checksum_for(f"{h}  NotInputForge.exe\n".encode(),"InputForge.exe")
        with self.assertRaises(ValueError):checksum_for(f"{h}  InputForge.exe\n{h}  InputForge.exe\n".encode(),"InputForge.exe")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"a";p.write_bytes(b"test");self.assertEqual(file_sha(p),h)

class DownloadTests(unittest.TestCase):
    def test_verified_download(self):
        import io
        from unittest.mock import patch
        from inputforge.updater import Update, download
        payload=b"test binary";expected=hashlib.sha256(payload).hexdigest()
        update=Update("v1.0.0","InputForge.exe",asset_url("v1.0.0","InputForge.exe"),asset_url("v1.0.0","SHA256SUMS.txt"),len(payload),expected)
        with patch("inputforge.updater.fetch_small",return_value=f"{expected}  InputForge.exe\n".encode()),patch("inputforge.updater.open_url",return_value=io.BytesIO(payload)):
            p,sha=download(update)
            try:self.assertEqual(p.read_bytes(),payload);self.assertEqual(sha,expected)
            finally:
                p.unlink();p.parent.rmdir()
    def test_reject_corrupted_download(self):
        import io
        from unittest.mock import patch
        from inputforge.updater import Update, download
        good=b"correct";expected=hashlib.sha256(good).hexdigest()
        update=Update("v1.0.0","InputForge.exe",asset_url("v1.0.0","InputForge.exe"),asset_url("v1.0.0","SHA256SUMS.txt"),len(good),expected)
        with patch("inputforge.updater.fetch_small",return_value=f"{expected}  InputForge.exe\n".encode()),patch("inputforge.updater.open_url",return_value=io.BytesIO(b"corrupt")):
            with self.assertRaises(ValueError):download(update)

class TLSTests(unittest.TestCase):
    def test_certificate_retries_only_verified_contexts(self):
        import ssl
        from unittest.mock import Mock, patch
        from urllib.error import URLError
        from inputforge.updater import open_url
        a=ssl.create_default_context();b=ssl.create_default_context()
        invalid=URLError(ssl.SSLCertVerificationError("invalid"))
        first=Mock();first.open.side_effect=invalid
        second=Mock();second.open.return_value.geturl.return_value="https://github.com/file"
        with patch("inputforge.updater.tls_contexts",return_value=iter((a,b))),patch("inputforge.updater.build_opener",side_effect=(first,second)) as opener:
            self.assertIs(open_url("https://github.com/file"),second.open.return_value)
            for call in opener.call_args_list:
                context=call.args[1]._context
                self.assertEqual(context.verify_mode,ssl.CERT_REQUIRED)
                self.assertTrue(context.check_hostname)
    def test_no_insecure_fallback(self):
        import ssl
        from unittest.mock import Mock, patch
        from urllib.error import URLError
        from inputforge.updater import open_url
        o=Mock();o.open.side_effect=URLError(ssl.SSLCertVerificationError("invalid"))
        with patch("inputforge.updater.tls_contexts",return_value=iter((ssl.create_default_context(),))),patch("inputforge.updater.build_opener",return_value=o):
            with self.assertRaises(URLError):open_url("https://github.com/file")
