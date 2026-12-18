#!/usr/bin/env python3
"""Measure allocations in XoBrowser's share preview decoder on a Nougat test device."""

import argparse
from pathlib import Path
import secrets
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Build directory containing src/')
    parser.add_argument('--serial', required=True)
    args = parser.parse_args()
    src = args.work.resolve() / 'src'
    third = src / 'third_party'
    jdk = third / 'jdk/current/bin'
    sdk = third / 'android_sdk/public'
    android = sdk / 'platforms/android-36/android.jar'
    adb = [sdk / 'platform-tools/adb', '-s', args.serial]
    api = subprocess.check_output([*adb, 'shell', 'getprop', 'ro.build.version.sdk'],
                                  text=True).strip()
    if api not in ('24', '25'):
        raise SystemExit('Use an Android 7.0 or 7.1 device for this probe')
    device = '/data/local/tmp/kiwi-image-' + secrets.token_hex(8)
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        helper = (src / 'components/browser_ui/share/android/java/src/org/chromium/'
                  'components/browser_ui/share/ShareImageDecoder.java')
        annotations = src / 'build/android/java/src/org/chromium/build/annotations'
        probe = Path(__file__).with_name('KiwiImageProbe.java')
        subprocess.run([jdk / 'javac', '--release', '11', '-cp', android, '-d', tmp,
                        annotations / 'NullMarked.java', annotations / 'Nullable.java',
                        helper, probe], check=True)
        jar = tmp / 'image.jar'
        subprocess.run([jdk / 'java', '-cp', third / 'r8/cipd/lib/r8.jar',
                        'com.android.tools.r8.D8', '--min-api', '24', '--lib', android,
                        '--output', jar, *sorted(tmp.rglob('*.class'))], check=True)
        subprocess.run([*adb, 'shell', 'mkdir', device], check=True)
        try:
            subprocess.run([*adb, 'push', jar, device + '/'], check=True)
            output = subprocess.check_output([
                *adb, 'shell', f'CLASSPATH={device}/image.jar', 'app_process', '/system/bin',
                'org.chromium.components.browser_ui.share.KiwiImageProbe', api,
            ], text=True)
            print(output, end='')
            if f'PASS API {api} ' not in output:
                raise SystemExit('The preview decoder check failed')
        finally:
            subprocess.run([*adb, 'shell', 'rm', '-rf', device], check=False)


if __name__ == '__main__':
    main()
