import tempfile
from pathlib import Path
import unittest

from kiwi.tests.run_class_probe import class_names


class ClassProbeTest(unittest.TestCase):
    def test_inlined_base_class_uses_its_concrete_toolbar(self):
        base = 'org.chromium.components.browser_ui.widget.ViewResourceCoordinatorLayout'
        child = ('org.chromium.chrome.browser.toolbar.top.'
                 'ToolbarControlContainer$ToolbarViewResourceCoordinatorLayout')
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            manifest = out / 'gen/chrome/android/chrome_public_apk/AndroidManifest.merged.xml'
            manifest.parent.mkdir(parents=True)
            manifest.write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android">
                <application android:name="test.App">
                    <activity android:name="test.Home"/>
                    <service android:name="test.SandboxedProcessService0"/>
                    <service android:name="test.SandboxedProcessService1"/>
                </application>
            </manifest>''')
            mapping = out / 'apks/ChromePublic.apk.mapping'
            mapping.parent.mkdir()
            mapping.write_text(f'{base} -> R8$$REMOVED$$CLASS$$1496:\n'
                               f'{child} -> test.Toolbar:\n'
                               'org.chromium.unrelated.Other -> unused:\n')
            expected = {'test.App', 'test.Home', 'test.SandboxedProcessService0', 'test.Toolbar'}
            self.assertEqual(class_names(out), sorted(expected))
            mapping.write_text(f'{base} -> test.Base:\n{child} -> test.Toolbar:\n')
            self.assertEqual(class_names(out), sorted(expected | {'test.Base'}))
