#!/usr/bin/env python3
"""Check a standalone XoBrowser APK with Chromium's Android and LLVM tools."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = 'com.kiwibrowser.browser.unofficial'
ABI = 'armeabi-v7a'
NOUGAT_DEX = (b'dex\n035\0', b'dex\n037\0')
# Android 7 can restore a task with the previous APK's theme ID. Preserve
# the manifest themes used by the first 145.0.7632.161 release (763216100).
ACTIVITY_THEMES = {
    0x7f1501a5: 'LauncherTheme',
    0x7f150458: 'Theme.BrowserUI.DayNight.AlertDialog.NoActionBar',
    0x7f15045d: 'Theme.BrowserUI.NoDisplay',
    0x7f15045e: 'Theme.BrowserUI.Translucent',
    0x7f15045f: 'Theme.BrowserUI.Translucent.NoTitleBar',
    0x7f150461: 'Theme.Chromium.Activity',
    0x7f150462: 'Theme.Chromium.Activity.FakeTranslucent',
    0x7f150463: 'Theme.Chromium.Activity.Fullscreen',
    0x7f150464: 'Theme.Chromium.Activity.Fullscreen.Transparent',
    0x7f150465: 'Theme.Chromium.ClearDataDialogActivity',
    0x7f150466: 'Theme.Chromium.DialogWhenLarge',
    0x7f150469: 'Theme.Chromium.SearchActivity',
    0x7f15046a: 'Theme.Chromium.Settings',
    0x7f15046b: 'Theme.Chromium.Settings.ManageSpace',
    0x7f15046c: 'Theme.Chromium.SigninAndHistorySyncActivity',
    0x7f15046d: 'Theme.Chromium.TabbedMode',
    0x7f15046e: 'Theme.Chromium.Webapp',
    0x7f15046f: 'Theme.Chromium.Webapp.Translucent',
    0x7f150471: 'Theme.Chromium.WithWindowAnimation',
    0x7f15049d: 'Theme.Material3Expressive.DayNight',
    0x7f1504df: 'Theme.PlayCore.Transparent',
}
# Base locale packs shipped by the original standalone M145 build. Gender
# variants are supplemental packs and can legitimately contain no entries.
LOCALES = frozenset('''
    af am ar ar-XB as az be bg bn bs ca cs da de el en-GB en-US en-XA es es-419 et eu fa
    fi fil fr fr-CA gl gu he hi hr hu hy id is it ja ka kk km kn ko ky lo lt lv mk ml mn
    mr ms my nb ne nl or pa pl pt-BR pt-PT ro ru si sk sl sq sr sr-Latn sv sw ta te th
    tr uk ur uz vi zh-CN zh-HK zh-TW zu
'''.split())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def has_launcher(manifest):
    # aapt2 omits launchable-activity from badging when Chrome uses an alias.
    root = ET.fromstring(manifest)
    for node in root.iter():
        node.attrib = {k.split('}')[-1]: v for k, v in node.attrib.items()}
    app = root.find('application')
    if app is None or app.get('enabled') == 'false':
        return False
    activities = {n.get('name') for n in app.findall('activity')
                  if n.get('enabled') != 'false'}
    for node in app:
        if node.tag not in ('activity', 'activity-alias'):
            continue
        if node.get('enabled') == 'false' or node.get('exported') != 'true':
            continue
        if node.tag == 'activity-alias' and node.get('targetActivity') not in activities:
            continue
        for intent in node.findall('intent-filter'):
            if (intent.find("action[@name='android.intent.action.MAIN']") is not None and
                    intent.find("category[@name='android.intent.category.LAUNCHER']") is not None):
                return True
    return False


def check_manifest(badging, manifest=None):
    version = '.'.join(line.split('=')[1] for line in
                       (ROOT / 'chrome/VERSION').read_text().splitlines())
    package = next((line for line in badging.splitlines()
                    if line.startswith('package: ')), '')
    require(f"name='{PACKAGE}'" in package, f'Unexpected package: {package}')
    require(f"versionName='{version}'" in package, f'Unexpected version: {package}')
    require("versionCode='763216170'" in package, f'Unexpected version code: {package}')
    require('application-debuggable' not in badging.splitlines(),
            'The release application must not be debuggable')
    require(re.search(r"^(?:minSdkVersion|sdkVersion):'24'$", badging, re.M), 'Expected minSdkVersion 24')
    require(re.search(r"^targetSdkVersion:'36'$", badging, re.M), 'Expected targetSdkVersion 36')
    require(re.search(r"^\s*uses-gl-es:\s*'0x0*20000'$", badging, re.M),
            'Expected OpenGL ES 2.0 minimum')
    require(has_launcher(manifest) if manifest is not None else
            re.search(r"^launchable-activity: name='[^']+'", badging, re.M),
            'Missing launcher activity')
    require(re.search(r"^application-label:'XoBrowser'", badging, re.M),
            'Missing XoBrowser application label')
    return version


def check_elf(path, readelf, libraries):
    with path.open('rb') as binary:
        header = binary.read(52)
    require(len(header) == 52 and header[:6] == b'\x7fELF\x01\x01',
            f'{path.name} must be a 32-bit little-endian ELF')
    require(struct.unpack_from('<H', header, 18)[0] == 40,
            f'{path.name} must be ARM')
    dynamic = subprocess.check_output([readelf, '-d', path], text=True)
    required = set(re.findall(r'\(NEEDED\).*?\[(.*?)\]', dynamic))
    require(required <= libraries,
            f'{path.name} needs unavailable libraries: {sorted(required - libraries)}')
    require(not re.search(r'\((ANDROID_)?RELR(SZ|ENT)?\)', dynamic),
            f'{path.name} uses RELR relocations unsupported by Android 7')


def dynamic_symbols(readelf, files):
    """Return exported symbols and mandatory imports. Weak imports are optional."""
    output = subprocess.check_output([readelf, '--dyn-symbols', '-W', *files], text=True)
    defined, required = set(), set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 8 or fields[4] not in ('GLOBAL', 'WEAK'):
            continue
        name = fields[7].split('@')[0]
        if fields[6] != 'UND':
            defined.add(name)
        elif fields[4] == 'GLOBAL':
            required.add(name)
    return defined, required


def locale_ids(data, name):
    """Read IDs from a GRIT v5 UTF-8 pack, including translated string aliases."""
    require(len(data) >= 18, f'Truncated locale header: {name}')
    version, encoding, count, aliases = struct.unpack_from('<IBxxxHH', data)
    require(version == 5 and encoding == 1 and count, f'Invalid locale pack: {name}')
    alias_start = 12 + 6 * (count + 1)  # Includes the end-of-data sentinel.
    start = alias_start + 4 * aliases
    require(start < len(data), f'Truncated locale table: {name}')
    entries = list(struct.iter_unpack('<HI', data[12:alias_start]))
    require(entries[0][1] == start and entries[-1] == (0, len(data)),
            f'Invalid locale data bounds: {name}')
    ids = set()
    previous = 0
    for key, offset in entries[:-1]:
        require(previous < key and start <= offset <= len(data),
                f'Invalid locale index: {name}')
        ids.add(key)
        previous, start = key, offset
    for key, index in struct.iter_unpack('<HH', data[alias_start:entries[0][1]]):
        require(key and key not in ids and index < count, f'Invalid locale alias: {name}')
        ids.add(key)
    return ids


def check_locales(archive):
    names = set(archive.namelist())
    reference = None
    for locale in ['en-US', *sorted(LOCALES - {'en-US'})]:
        name = f'assets/locales/{locale}.pak'
        require(name in names, f'Missing locale: {locale}')
        require(archive.getinfo(name).compress_type == zipfile.ZIP_STORED,
                f'Compressed locale: {locale}')
        ids = locale_ids(archive.read(name), name)
        if reference is None:
            reference = ids
        require(ids == reference, f'Translation IDs differ from en-US: {locale}')


def check_assets(archive):
    # Chromium maps these assets directly out of the standalone APK.
    mapped = ('snapshot_blob_32.bin', 'icudtl.dat', 'resources.pak',
              'chrome_100_percent.pak', 'chrome_200_percent.pak')
    names = set(archive.namelist())
    for asset in (*mapped, 'locales/en-US.pak'):
        path = 'assets/' + asset
        require(path in names, f'Missing startup asset: {path}')
        info = archive.getinfo(path)
        require(info.file_size > 0, f'Empty startup asset: {path}')
        if asset in mapped:
            require(info.compress_type == zipfile.ZIP_STORED,
                    f'Compressed memory-mapped asset: {path}')


def check_activity_themes(resources):
    styles = {int(number, 16): name for number, name in re.findall(
        r'^\s*resource (0x[0-9a-fA-F]+) style/(\S+)', resources, re.M)}
    for number, expected in ACTIVITY_THEMES.items():
        actual = styles.get(number)
        require(actual == expected,
                f'Android 7 activity theme {number:#010x} must be {expected}, found {actual}')


def check_webapk(archive):
    # WebAPKs can cache this separate DEX until its version changes.
    config = ROOT / 'chrome/android/webapk/libs/runtime_library_version.gni'
    match = re.search(r'^runtime_library_version = (\d+)$', config.read_text(), re.M)
    require(match, 'Cannot determine the WebAPK runtime version')
    version = match[1]
    names = archive.namelist()
    marker = 'assets/webapk_dex_version.txt'
    require(marker in names and archive.read(marker).strip() == version.encode(),
            'Incorrect WebAPK runtime version')
    name = f'assets/webapk{version}.dex'
    require([n for n in names if re.fullmatch(r'assets/webapk\d+\.dex', n)] == [name],
            'Missing or stale WebAPK runtime')
    data = archive.read(name)
    require(data[:8] in NOUGAT_DEX and
            b'Lorg/chromium/webapk/lib/runtime_library/WebApkServiceImpl;' in data,
            'Invalid Android 7 WebAPK service DEX')


def check_extension_flags(flags):
    for key in ('ENABLE_EXTENSIONS', 'ENABLE_EXTENSIONS_CORE',
                'ENABLE_DESKTOP_ANDROID_EXTENSIONS', 'ENABLE_PLATFORM_APPS'):
        require(f'#define BUILDFLAG_INTERNAL_{key}() (0)' in flags.splitlines(),
                f'Expected {key} to be disabled')


def check_mobile_dex(data):
    # These JNI names are preserved by R8 in extension-capable Android builds.
    for name in ('ExtensionActionsBridge', 'ExtensionDeveloperPrivateBridge',
                 'ExtensionInstallDialogBridge', 'ExtensionUtilBridge',
                 'ExtensionsToolbarBridge', 'ExtensionsMenuBridge'):
        descriptor = f'Lorg/chromium/chrome/browser/ui/extensions/{name};'.encode()
        require(descriptor not in data, f'Browser extension code found: {name}')


def check_contents(apk, third):
    ndk = (third / 'android_toolchain/ndk/toolchains/llvm/prebuilt/linux-x86_64'
           '/sysroot/usr/lib/arm-linux-androideabi/24')
    # libc++.so in the NDK sysroot is a linker script, not a system library.
    system = {p.name for p in ndk.glob('*.so')} - {'libc++.so'}
    require('libc.so' in system, 'Missing API 24 ARM sysroot')
    readelf = third / 'llvm-build/Release+Asserts/bin/llvm-readelf'
    runtime = (third / 'kiwi_desugar/library.dex').read_bytes()
    with zipfile.ZipFile(apk) as z, tempfile.TemporaryDirectory() as tmp:
        files = z.namelist()
        require(len(files) == len(set(files)), 'APK has duplicate ZIP entries')
        libs = [n for n in files if n.startswith('lib/') and n.endswith('.so')]
        require(f'lib/{ABI}/libchrome.so' in libs, 'Missing 32-bit browser library')
        require(all(n.startswith(f'lib/{ABI}/') for n in libs), 'Unexpected ABI in APK')
        check_assets(z)
        check_locales(z)
        check_webapk(z)
        available = system | {Path(n).name for n in libs}
        exported, _ = dynamic_symbols(readelf, [ndk / n for n in sorted(system)])
        imports = {}
        for name in libs:
            dest = Path(tmp) / Path(name).name
            with z.open(name) as source, dest.open('wb') as output:
                shutil.copyfileobj(source, output)
            check_elf(dest, readelf, available)
            symbols, imports[name] = dynamic_symbols(readelf, [dest])
            exported.update(symbols)
        for name, required in imports.items():
            missing = sorted(required - exported)
            require(not missing, f'{name} requires unavailable symbols: {missing}')

        dex = {n for n in files if re.fullmatch(r'classes\d*\.dex', n)}
        expected = {'classes.dex'} | {f'classes{i}.dex' for i in range(2, len(dex) + 1)}
        require(dex == expected, 'Missing or nonconsecutive DEX files')
        found_runtime = False
        for name in dex:
            data = z.read(name)
            require(data[:8] in NOUGAT_DEX,
                    f'{name} targets a newer Android runtime')
            check_mobile_dex(data)
            found_runtime |= data == runtime
        require(found_runtime, 'Missing matching Android 7 Java backport')
        return len(libs), len(dex)


def verify(work, apk):
    third = work / 'src/third_party'
    tools = third / 'android_sdk/public/build-tools/36.0.0'
    env = dict(os.environ, JAVA_HOME=str(third / 'jdk/current'))
    badging = subprocess.check_output([tools / 'aapt2', 'dump', 'badging', apk], text=True)
    analyzer = third / 'android_sdk/public/cmdline-tools/latest/bin/apkanalyzer'
    manifest = subprocess.check_output([analyzer, 'manifest', 'print', apk], env=env)
    version = check_manifest(badging, manifest)
    resources = subprocess.check_output(
        [tools / 'aapt2', 'dump', 'resources', '--no-values', apk], text=True)
    check_activity_themes(resources)
    subprocess.run([tools / 'apksigner', 'verify', '--verbose', '--print-certs',
                    '--min-sdk-version', '24', apk], env=env, check=True)
    subprocess.run([tools / 'zipalign', '-c', '4', apk], check=True)
    libs, dex = check_contents(apk, third)
    checksum = hashlib.sha256()
    with apk.open('rb') as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b''):
            checksum.update(chunk)
    digest = checksum.hexdigest()
    print(f'XoBrowser {version} · Android API 24 · {ABI} · {libs} libraries · {dex} DEX files')
    print(f'{digest}  {apk.name}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Build directory containing src/')
    parser.add_argument('--apk', type=Path, help='Alternate signed APK to verify')
    options = parser.parse_args()
    work = options.work.expanduser().resolve()
    verify(work, options.apk or work / 'src/out/XoBrowser/apks/ChromePublic.apk')
