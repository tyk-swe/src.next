#!/usr/bin/env python3
"""Post and cancel a local notification using XoBrowser's packaged WebAPK runtime."""

import argparse
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Build directory containing src/')
    parser.add_argument('--serial', required=True)
    parser.add_argument('--apk', type=Path, required=True, help='XoBrowser APK under test')
    args = parser.parse_args()
    third = args.work.resolve() / 'src/third_party'
    jdk = third / 'jdk/current/bin'
    sdk = third / 'android_sdk/public'
    tools = sdk / 'build-tools/36.0.0'
    android = sdk / 'platforms/android-36/android.jar'
    adb = [sdk / 'platform-tools/adb', '-s', args.serial]
    api = subprocess.check_output([*adb, 'shell', 'getprop', 'ro.build.version.sdk'],
                                  text=True).strip()
    if api not in ('24', '25'):
        raise SystemExit('Use an Android 7.0 or 7.1 test device for this probe')
    with zipfile.ZipFile(args.apk) as apk:
        version = apk.read('assets/webapk_dex_version.txt').decode('ascii').strip()
        if not version.isdecimal():
            raise SystemExit('Invalid WebAPK runtime version')
        runtime = apk.read('assets/webapk' + version + '.dex')
    print('Testing WebAPK runtime', version, 'on API', api)
    package = 'org.kiwibrowser.test.webapk.p' + secrets.token_hex(8)
    test = 'org.kiwibrowser.test.KiwiWebApkProbe'
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        manifest = tmp / 'AndroidManifest.xml'
        manifest.write_text(f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{package}">
    <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="36" />
    <application android:allowBackup="false" android:testOnly="true" />
    <instrumentation android:name="{test}" android:targetPackage="{package}" />
</manifest>''')
        probe = Path(__file__).with_name('KiwiWebApkProbe.java')
        subprocess.run([jdk / 'javac', '--release', '11', '-cp', android, '-d', tmp, probe],
                       check=True)
        subprocess.run([jdk / 'java', '-cp', third / 'r8/cipd/lib/r8.jar',
                        'com.android.tools.r8.D8', '--min-api', '24', '--lib', android,
                        '--output', tmp, *sorted(tmp.rglob('*.class'))], check=True)
        unsigned = tmp / 'probe.apk'
        subprocess.run([tools / 'aapt2', 'link', '-I', android, '--manifest', manifest,
                        '-o', unsigned], check=True)
        with zipfile.ZipFile(unsigned, 'a', compression=zipfile.ZIP_DEFLATED) as z:
            z.write(tmp / 'classes.dex', 'classes.dex')
            z.writestr('classes2.dex', runtime)
        key = tmp / 'temporary.p12'
        env = dict(os.environ, TEST_KEY_PASSWORD=secrets.token_hex(12))
        subprocess.run([jdk / 'keytool', '-genkeypair', '-keyalg', 'RSA', '-keysize', '2048',
                        '-keystore', key, '-storepass:env', 'TEST_KEY_PASSWORD',
                        '-dname', 'CN=Temporary probe', '-alias', 'probe', '-validity', '1'],
                       env=env, check=True)
        # ADB stages non-streamed installs by basename on the device.
        signed = tmp / (package + '.apk')
        subprocess.run([jdk / 'java', '-jar', tools / 'lib/apksigner.jar', 'sign',
                        '--ks', key, '--ks-pass', 'env:TEST_KEY_PASSWORD',
                        '--out', signed, unsigned], env=env, check=True)
        subprocess.run([*adb, 'install', '--no-streaming', '-t', signed], check=True)
        try:
            output = subprocess.check_output([
                *adb, 'shell', 'am', 'instrument', '-w', package + '/' + test,
            ], text=True, timeout=600)
            print(output, end='')
            if (f'PASS API {api} post and cancel' not in output
                    or 'INSTRUMENTATION_CODE: -1' not in output):
                raise SystemExit('The WebAPK notification check failed')
        finally:
            subprocess.run([*adb, 'uninstall', package], check=True)


if __name__ == '__main__':
    main()
