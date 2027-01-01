import io
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

from kiwi import verify_apk


class ApkTest(unittest.TestCase):
    MANIFEST = """package: name='com.xobrowser.browser' versionCode='763216260' versionName='145.0.7632.161'
sdkVersion:'24'
targetSdkVersion:'26'
  uses-gl-es: '0x20000'
application-label:'XoBrowser'
launchable-activity: name='org.chromium.chrome.browser.ChromeTabbedActivity'
"""

    def test_identity(self):
        self.assertEqual(verify_apk.check_manifest(self.MANIFEST), '145.0.7632.161')
        with self.assertRaisesRegex(ValueError, 'OpenGL ES'):
            verify_apk.check_manifest(self.MANIFEST.replace('0x20000', '0x30000'))

    def test_fresh_night_mode_preferences(self):
        verify_apk.check_mobile_dex(b'Chrome.XoBrowserNightMode.ReturnTheme')
        verify_apk.check_mobile_dex(b'Chrome.XoBrowserNightMode.ReturnWebContent')
        for key in (b'XoBrowser.NightMode.PreviousTheme',
                    b'Chrome.XoBrowserNightMode.PreviousWebContent'):
            with self.assertRaisesRegex(ValueError, 'Retired XoBrowser preference'):
                verify_apk.check_mobile_dex(key)

    def test_nougat_testkey(self):
        signer = verify_apk.ANDROID_TESTKEY_SHA256
        report = ('Verified using v2 scheme (APK Signature Scheme v2): true\n'
                  'Number of signers: 1\n'
                  f'Signer #1 certificate SHA-256 digest: {signer}\n')
        for api in ('24', '25'):
            verify_apk.check_testkey(report, api)
            for bad in (report.replace('true', 'false'), report.replace('signers: 1', 'signers: 2'),
                        report.replace('certificate', 'public key'), report.replace(signer, '0' * 64)):
                with self.assertRaisesRegex(ValueError, 'API ' + api):
                    verify_apk.check_testkey(bad, api)

    def test_locale_resources_and_aliases(self):
        def pack(second=3, alias=0):
            return (struct.pack('<IBxxxHH', 5, 1, 1, 1) + struct.pack('<HI', 1, 28)
                    + struct.pack('<HI', 0, 29) + struct.pack('<HH', second, alias) + b'X')

        self.assertEqual(verify_apk.locale_ids(pack(), 'test'), {1, 3})
        for malformed in (b'', pack()[:-1], pack(second=1), pack(alias=1)):
            with self.assertRaisesRegex(ValueError, 'locale'):
                verify_apk.locale_ids(malformed, 'test')

        def check(spanish):
            output = io.BytesIO()
            with zipfile.ZipFile(output, 'w') as z:
                for locale in verify_apk.LOCALES:
                    data = spanish if locale == 'es' else pack()
                    if data is not None:
                        z.writestr(f'assets/locales/{locale}.pak', data)
            with zipfile.ZipFile(output) as z:
                verify_apk.check_locales(z)

        self.assertEqual(len(verify_apk.LOCALES), 81)
        check(pack())
        with self.assertRaisesRegex(ValueError, 'Missing locale: es'):
            check(None)
        with self.assertRaisesRegex(ValueError, 'Translation IDs differ'):
            check(pack(second=4))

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

    def test_activity_themes_resolve_in_the_current_package(self):
        for first in (0x7f150002, 0x7f150080):
            resources = (f'resource {first:#x} style/LauncherTheme\n'
                         f'resource {first+1:#x} style/Theme.Chromium.TabbedMode')
            manifest = (f'<manifest><application theme="@ref/{first:#x}">'
                        f'<activity theme="@ref/{first+1:#x}"/>'
                        '<activity theme="@ref/0x1030010"/></application></manifest>')
            verify_apk.check_activity_themes(resources, manifest)
            with self.assertRaisesRegex(ValueError, 'Unresolved theme'):
                verify_apk.check_activity_themes(resources, manifest.replace(
                    f'{first+1:#x}', '0x7f15ffff'))

    def test_app_identity_is_private_to_xobrowser(self):
        xml = """<manifest package="com.xobrowser.browser">
          <permission name="com.xobrowser.browser.permission.DEBUG"/>
          <application>
            <provider authorities="com.xobrowser.browser.File;com.xobrowser.browser.data"/>
          </application>
        </manifest>"""
        verify_apk.check_app_identity(xml)
        for invalid in (
            xml.replace('com.xobrowser.browser', 'com.example.other'),
            xml.replace('browser.File', 'browser2.File'),
            xml.replace('com.xobrowser.browser.data', 'com.example.other.data'),
            xml.replace('browser.permission', 'other.permission'),
            xml.replace('<manifest ', '<manifest sharedUserId="shared" '),
        ):
            with self.assertRaises(ValueError):
                verify_apk.check_app_identity(invalid)

    def test_webapk_asset(self):
        def check(version=b'9', files=('webapk9.dex',), header=b'dex\n037\0'):
            with zipfile.ZipFile(io.BytesIO(), 'w') as archive:
                archive.writestr('assets/webapk_dex_version.txt', version)
                for name in files:
                    archive.writestr('assets/' + name, header +
                                     b'Lorg/chromium/webapk/lib/runtime_library/WebApkServiceImpl;')
                verify_apk.check_webapk(archive)

        check()
        with self.assertRaisesRegex(ValueError, 'version'):
            check(version=b'8')
        for files in [(), ('webapk8.dex',), ('webapk8.dex', 'webapk9.dex')]:
            with self.subTest(files=files), self.assertRaisesRegex(ValueError, 'stale'):
                check(files=files)
        with self.assertRaisesRegex(ValueError, 'Invalid Android 7'):
            check(header=b'dex\n038\0')

    def test_standalone_install_and_grant_only_file_provider(self):
        xml = """<manifest xmlns:android="http://schemas.android.com/apk/res/android"
            package="com.xobrowser.browser">
            <application>
                <provider android:authorities="com.xobrowser.browser.FileProvider"
                    android:exported="false" android:grantUriPermissions="true"/>
            </application>
        </manifest>"""
        verify_apk.check_app_identity(xml)
        for invalid in (
            xml.replace('<manifest ', '<manifest split="feature" '),
            xml.replace('<application>', '<uses-split android:name="main"/><application>'),
            xml.replace('<application>', '<application android:testOnly="true">'),
            xml.replace('<application>', '<application android:isSplitRequired="true">'),
            xml.replace('exported="false"', 'exported="true"'),
            xml.replace('grantUriPermissions="true"', 'grantUriPermissions="false"'),
        ):
            with self.assertRaises(ValueError):
                verify_apk.check_app_identity(invalid)

    def test_wrong_manifest(self):
        for value in ("'24'", "'26'", 'com.xobrowser.browser', 'XoBrowser', '763216260', 'launchable-activity',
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
        xml = """<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.xobrowser.browser">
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
        for invalid in (xml.replace('.Main"', 'com.google.android.apps.chrome.Main"'),
                        xml.replace('.Browser"', '.Missing"', 1),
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
