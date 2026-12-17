import io
from pathlib import Path
import tempfile
import unittest
import zipfile

from kiwi import verify_apk


class ApkTest(unittest.TestCase):
    MANIFEST = """package: name='com.kiwibrowser.browser.unofficial' versionCode='763216100' versionName='145.0.7632.161'
sdkVersion:'24'
targetSdkVersion:'36'
  uses-gl-es: '0x20000'
application-label:'Kiwi Browser (unofficial)'
launchable-activity: name='org.chromium.chrome.browser.ChromeTabbedActivity'
"""

    def test_identity(self):
        self.assertEqual(verify_apk.check_manifest(self.MANIFEST), '145.0.7632.161')
        with self.assertRaisesRegex(ValueError, 'OpenGL ES'):
            verify_apk.check_manifest(self.MANIFEST.replace('0x20000', '0x30000'))

    def test_startup_assets(self):
        def verify(snapshot, compression=zipfile.ZIP_STORED):
            with zipfile.ZipFile(io.BytesIO(), 'w') as archive:
                for name in ('resources.pak', 'chrome_100_percent.pak',
                             'chrome_200_percent.pak', 'icudtl.dat', 'locales/en-US.pak'):
                    archive.writestr('assets/' + name, b'test')
                if snapshot is not None:
                    archive.writestr('assets/snapshot_blob_32.bin', snapshot, compression)
                verify_apk.check_assets(archive)

        verify(b'v8')
        with self.assertRaisesRegex(ValueError, 'Missing startup asset'):
            verify(None)
        with self.assertRaisesRegex(ValueError, 'Empty startup asset'):
            verify(b'')
        with self.assertRaisesRegex(ValueError, 'Compressed memory-mapped'):
            verify(b'v8', zipfile.ZIP_DEFLATED)

    def test_wrong_manifest(self):
        for value in ("'24'", "'36'", '.unofficial', 'Kiwi Browser', 'launchable-activity',
                      '145.0.7632.161'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                verify_apk.check_manifest(self.MANIFEST.replace(value, 'invalid'))

    def test_reject_debuggable_apk(self):
        with self.assertRaisesRegex(ValueError, 'debuggable'):
            verify_apk.check_manifest(self.MANIFEST + '\napplication-debuggable\n')

    def test_wrong_native_library(self):
        with tempfile.TemporaryDirectory() as directory:
            lib = Path(directory) / 'libchrome.so'
            for data in (b'', b'\x7fELF\x02\x01' + bytes(46),
                         b'\x7fELF\x01\x01' + bytes(46)):
                lib.write_bytes(data)
                with self.assertRaises(ValueError):
                    verify_apk.check_elf(lib, 'readelf', set())

    def test_aapt2_with_launcher_alias(self):
        badging = self.MANIFEST.split('launchable-activity')[0].replace(
            'sdkVersion:', 'minSdkVersion:')
        xml = """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
            <application>
              <activity android:name=".Browser" />
              <activity-alias android:name=".Main" android:targetActivity=".Browser"
                              android:exported="true">
                <intent-filter>
                  <action android:name="android.intent.action.MAIN" />
                  <category android:name="android.intent.category.LAUNCHER" />
                </intent-filter>
              </activity-alias>
            </application>
          </manifest>"""
        self.assertEqual(verify_apk.check_manifest(badging, xml), '145.0.7632.161')
        for invalid in (xml.replace('.Browser"', '.Missing"', 1),
                        xml.replace('true', 'false'),
                        xml.replace('LAUNCHER', 'DEFAULT')):
            with self.assertRaisesRegex(ValueError, 'Missing launcher'):
                verify_apk.check_manifest(badging, invalid)

    def test_optional_and_versioned_symbols(self):
        from unittest.mock import patch
        listing = """Symbol table '.dynsym' contains 4 entries:
   Num:    Value  Size Type    Bind   Vis      Ndx Name
     0: 00000000     0 NOTYPE  LOCAL  DEFAULT  UND
     1: 00000000     0 FUNC    GLOBAL DEFAULT  UND read@LIBC
     2: 00000000     0 NOTYPE  WEAK   DEFAULT  UND AHardwareBuffer_acquire
     3: 00002310    32 FUNC    GLOBAL DEFAULT   10 write@@LIBC
"""
        with patch('subprocess.check_output', return_value=listing):
            exports, imports = verify_apk.dynamic_symbols('readelf', ['libexample.so'])
        self.assertEqual(exports, {'write'})
        self.assertEqual(imports, {'read'})
