#!/usr/bin/env python3
"""Resolve R8-optimized browser classes in a 32-bit ART process on a test device."""

import argparse
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ANDROID = '{http://schemas.android.com/apk/res/android}'
EXTRA = {
    'org.chromium.base.ContextUtils',
    'org.chromium.base.PowerMonitor',
    'org.chromium.chrome.browser.app.ChromeActivity',
    'org.chromium.chrome.browser.compositor.overlays.strip.StripLayoutHelper',
    'org.chromium.chrome.browser.logo.LogoMediator',
    'org.chromium.chrome.browser.omnibox.UrlBar',
    'org.chromium.chrome.browser.omnibox.fusebox.FuseboxAttachmentDetailsFetcher',
    'org.chromium.chrome.browser.share.share_sheet.ShareSheetBottomSheetContent',
    'org.chromium.chrome.browser.tabbed_mode.TabbedAppMenuPropertiesDelegate',
    'org.chromium.chrome.browser.toolbar.top.ToolbarPhone',
    'org.chromium.chrome.browser.ui.extensions.ExtensionUi',
    'org.chromium.components.browser_ui.share.ShareImageDecoder',
    'org.chromium.components.browser_ui.share.ShareImageFileUtils',
    'org.chromium.content.browser.ChildProcessLauncherHelperImpl',
    'org.chromium.ui.base.WindowAndroid',
}


def class_names(out):
    path = out / 'gen/chrome/android/chrome_public_apk/AndroidManifest.merged.xml'
    app = ET.parse(path).getroot().find('application')
    names = {app.attrib[ANDROID + 'name']}
    for item in app:
        if item.tag not in {'receiver', 'activity', 'service', 'provider'}:
            continue
        if item.get(ANDROID + 'enabled') == 'false':
            continue
        name = item.attrib[ANDROID + 'name']
        # One representative per group of numbered renderer services.
        if not re.search(r'(Sandboxed|Privileged)ProcessService[1-9]', name):
            names.add(name)
    with (out / 'apks/ChromePublic.apk.mapping').open() as mapping:
        for line in mapping:
            if line.startswith('org.chromium.') and ' -> ' in line:
                source, target = line.rstrip(':\n').split(' -> ')
                if source in EXTRA:
                    names.add(target)
    return sorted(names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Build directory containing src/')
    parser.add_argument('--out', default='Kiwi', help='GN output directory name')
    parser.add_argument('--serial', required=True)
    args = parser.parse_args()
    src = args.work.resolve() / 'src'
    out = src / 'out' / args.out
    third = src / 'third_party'
    sdk = third / 'android_sdk/public'
    android = sdk / 'platforms/android-36/android.jar'
    jdk = third / 'jdk/current/bin'
    adb = [sdk / 'platform-tools/adb', '-s', args.serial]
    dex = out / 'obj/chrome/android/chrome_public_apk/chrome_public_apk.r8dex.jar'
    device = '/data/local/tmp/kiwi-classes-' + secrets.token_hex(8)
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        names = class_names(out)
        (tmp / 'names').write_text('\n'.join(names) + '\n')
        probe = Path(__file__).with_name('KiwiClassProbe.java').resolve()
        subprocess.run([jdk / 'javac', '--release', '11', '-cp', android, '-d', tmp,
                        probe], check=True)
        subprocess.run([jdk / 'java', '-cp', third / 'r8/cipd/lib/r8.jar',
                        'com.android.tools.r8.D8', '--lib', android, '--min-api', '24',
                        '--output', tmp / 'test.jar', tmp / 'KiwiClassProbe.class'], check=True)
        subprocess.run([*adb, 'shell', 'mkdir', device], check=True)
        try:
            subprocess.run([*adb, 'push', dex, tmp / 'names', tmp / 'test.jar', device + '/'],
                           check=True)
            subprocess.run([*adb, 'shell', f'CLASSPATH={device}/test.jar:{device}/{dex.name}',
                            '/system/bin/app_process32', '/system/bin', 'KiwiClassProbe',
                            device + '/names'], check=True)
        finally:
            subprocess.run([*adb, 'shell', 'rm', '-rf', device], check=False)


if __name__ == '__main__':
    main()
