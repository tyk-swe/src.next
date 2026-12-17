#!/usr/bin/env python3
"""Test the project's R8 and L8 pipeline on a connected Nougat ARMv7 device."""

import argparse
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Build directory containing src/')
    parser.add_argument('--api', type=int, choices=(24, 25), default=24)
    parser.add_argument('--serial', required=True, help='ADB serial of the test device')
    args = parser.parse_args()
    src = args.work.resolve() / 'src'
    third = src / 'third_party'
    jdk = third / 'jdk/current/bin'
    sdk = third / 'android_sdk/public'
    android = sdk / 'platforms/android-36/android.jar'
    library = third / 'kiwi_desugar'
    adb = [sdk / 'platform-tools/adb', '-s', args.serial]
    device = '/data/local/tmp/kiwi-' + secrets.token_hex(8)
    with tempfile.TemporaryDirectory(dir=src / 'out') as directory:
        tmp = Path(directory)
        probe = Path(__file__).with_name('KiwiApiProbe.java').resolve()
        subprocess.run([jdk / 'javac', '--release', '11', '-cp', android, '-d', tmp,
                        probe], check=True)
        subprocess.run([jdk / 'jar', 'cf', 'inputs.jar', 'KiwiApiProbe.class'],
                       check=True, cwd=tmp)
        (tmp / 'keep.txt').write_text(
            '-keep class KiwiApiProbe { public static void main(java.lang.String[]); }\n')
        subprocess.run([
            sys.executable, src / 'build/android/gyp/proguard.py',
            '--r8-path=../../third_party/r8/cipd/lib/r8.jar',
            '--custom-r8-path=../../third_party/r8/custom_r8.jar',
            '--kiwi-desugar-config=../../third_party/kiwi_desugar/desugar.json',
            '--kiwi-desugar-dex=../../third_party/kiwi_desugar/library.dex',
            '--min-api=24', '--mapping-output=probe.mapping', '--output-path=probe.jar',
            '--proguard-configs=["keep.txt"]', '--input-paths=["inputs.jar"]',
            '--sdk-jars=["../../third_party/android_sdk/public/platforms/android-36/android.jar"]',
            '--package-name=com.kiwibrowser.browser.unofficial', '--source-file=Probe',
            '--depfile=probe.d',
        ], cwd=tmp, check=True)
        with zipfile.ZipFile(tmp / 'probe.jar') as archive:
            if archive.read('classes2.dex') != (library / 'library.dex').read_bytes():
                raise SystemExit('Unexpected L8 runtime')
        subprocess.run([*adb, 'shell', 'mkdir', device], check=True)
        try:
            subprocess.run([*adb, 'push', tmp / 'probe.jar', device + '/'], check=True)
            output = subprocess.check_output([
                *adb, 'shell', f'CLASSPATH={device}/probe.jar', 'app_process',
                '/system/bin', 'KiwiApiProbe', '7', f'{device}/probe.txt',
            ], text=True)
            print(output, end='')
            if f'API {args.api}, armeabi-v7a' not in output or 'PASS ' not in output:
                raise SystemExit(f'The API {args.api} ARMv7 test did not pass.')
        finally:
            subprocess.run([*adb, 'shell', 'rm', '-rf', device], check=False)


if __name__ == '__main__':
    main()
