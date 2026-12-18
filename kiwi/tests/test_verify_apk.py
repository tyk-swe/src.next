import io
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

from kiwi import verify_apk


class ApkTest(unittest.TestCase):
    MANIFEST = """package: name='com.kiwibrowser.browser.unofficial' versionCode='763216170' versionName='145.0.7632.161'
sdkVersion:'24'
targetSdkVersion:'36'
  uses-gl-es: '0x20000'
application-label:'XoBrowser'
launchable-activity: name='org.chromium.chrome.browser.ChromeTabbedActivity'
"""

    def test_no_native_extension_platform(self):
        names = ('ENABLE_EXTENSIONS', 'ENABLE_EXTENSIONS_CORE',
                 'ENABLE_DESKTOP_ANDROID_EXTENSIONS', 'ENABLE_PLATFORM_APPS')
        lines = [f'#define BUILDFLAG_INTERNAL_{name}() (0)' for name in names]
        verify_apk.check_extension_flags('\n'.join(lines))
        for line in lines:
            for changed in ('', line.replace('(0)', '(1)')):
                with self.subTest(flag=line), self.assertRaisesRegex(ValueError, 'disabled'):
                    verify_apk.check_extension_flags('\n'.join(lines).replace(line, changed))

    def test_rejects_extension_implementation(self):
        verify_apk.check_mobile_dex(b'Landroidx/window/extensions/WindowExtensions;')
        for name in (b'ExtensionInstallDialogBridge', b'ExtensionActionsBridge',
                     b'ExtensionDeveloperPrivateBridge', b'ExtensionsToolbarBridge'):
            with self.subTest(bridge=name), self.assertRaisesRegex(ValueError, 'extension'):
                verify_apk.check_mobile_dex(
                    b'Lorg/chromium/chrome/browser/ui/extensions/' + name + b';')

    def test_identity(self):
        self.assertEqual(verify_apk.check_manifest(self.MANIFEST), '145.0.7632.161')
        with self.assertRaisesRegex(ValueError, 'OpenGL ES'):
            verify_apk.check_manifest(self.MANIFEST.replace('0x20000', '0x30000'))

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

        self.assertEqual(len(verify_apk.LOCALES), 83)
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

    def test_nougat_activity_themes(self):
        self.assertEqual(verify_apk.ACTIVITY_THEMES[0x7f15046d], 'Theme.Chromium.TabbedMode')
        rows = [f'    resource {number:#010x} style/{name}'
                for number, name in verify_apk.ACTIVITY_THEMES.items()]
        table = '\n'.join(rows)
        verify_apk.check_activity_themes(table)
        for replacement in ['0x7f150473 style/Theme.Chromium.TabbedMode',
                            '0x7f15046d style/Theme.Chromium.Multiwindow.CloseConfirmDialog']:
            changed = table.replace('0x7f15046d style/Theme.Chromium.TabbedMode', replacement)
            with self.subTest(replacement=replacement), self.assertRaisesRegex(
                    ValueError, '0x7f15046d'):
                verify_apk.check_activity_themes(changed)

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

    def test_wrong_manifest(self):
        for value in ("'24'", "'36'", '.unofficial', 'XoBrowser', '763216170', 'launchable-activity',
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
