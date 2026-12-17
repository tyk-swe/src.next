from pathlib import Path
import tempfile
import unittest

from kiwi import verify_apk


class ApkTest(unittest.TestCase):
    MANIFEST = """package: name='com.kiwibrowser.browser.unofficial' versionCode='763216100' versionName='145.0.7632.161'
sdkVersion:'24'
targetSdkVersion:'36'
application-label:'Kiwi Browser (unofficial)'
launchable-activity: name='org.chromium.chrome.browser.ChromeTabbedActivity'
"""

    def test_identity(self):
        self.assertEqual(verify_apk.check_manifest(self.MANIFEST), '145.0.7632.161')

    def test_wrong_manifest(self):
        for value in ("'24'", "'36'", '.unofficial', 'Kiwi Browser', 'launchable-activity',
                      '145.0.7632.161'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                verify_apk.check_manifest(self.MANIFEST.replace(value, 'invalid'))

    def test_wrong_native_library(self):
        with tempfile.TemporaryDirectory() as directory:
            lib = Path(directory) / 'libchrome.so'
            for data in (b'', b'\x7fELF\x02\x01' + bytes(46),
                         b'\x7fELF\x01\x01' + bytes(46)):
                lib.write_bytes(data)
                with self.assertRaises(ValueError):
                    verify_apk.check_elf(lib, 'readelf', set())
