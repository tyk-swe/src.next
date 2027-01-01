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
PACKAGE = 'com.xobrowser.browser'
ABI = 'armeabi-v7a'
ANDROID_TESTKEY_SHA256 = 'a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc'
NOUGAT_DEX = (b'dex\n035\0', b'dex\n037\0')
# Base locale packs shipped by XoBrowser (pseudolocales disabled). Gender
# variants are supplemental packs and can legitimately contain no entries.
LOCALES = frozenset('''
    af am ar as az be bg bn bs ca cs da de el en-GB en-US es es-419 et eu fa
    fi fil fr fr-CA gl gu he hi hr hu hy id is it ja ka kk km kn ko ky lo lt lv mk ml mn
    mr ms my nb ne nl or pa pl pt-BR pt-PT ro ru si sk sl sq sr sr-Latn sv sw ta te th
    tr uk ur uz vi zh-CN zh-HK zh-TW zu
'''.split())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def parse_manifest(manifest):
    # aapt2 omits launchable-activity from badging when Chrome uses an alias.
    root = ET.fromstring(manifest)
    for node in root.iter():
        node.attrib = {k.split('}')[-1]: v for k, v in node.attrib.items()}
    return root


def check_app_identity(manifest):
    root = parse_manifest(manifest)
    require(root.get('package') == PACKAGE, 'Wrong application ID')
    require('sharedUserId' not in root.attrib, 'XoBrowser must have its own Android UID')
    require(not root.get('split') and root.find('uses-split') is None,
            'Expected a standalone APK with no split dependencies')
    app = root.find('application')
    require(app is not None and app.get('testOnly', 'false') == 'false',
            'A test-only APK cannot be installed from the phone file manager')
    require(app.get('isSplitRequired', 'false') == 'false',
            'This APK requires additional splits')
    for node in root.iter():
        for value in node.attrib.values():
            require('com.kiwibrowser.' not in value, 'Legacy package reference in manifest')
        if node.tag == 'provider':
            for authority in node.get('authorities', '').split(';'):
                require(authority == PACKAGE or authority.startswith(PACKAGE + '.'),
                        f'Provider outside XoBrowser namespace: {authority}')
            if node.get('authorities') == PACKAGE + '.FileProvider':
                require(node.get('exported') == 'false' and node.get('grantUriPermissions') == 'true',
                        'The file provider must grant access by URI only')
        if node.tag == 'permission':
            require(node.get('name', '').startswith(PACKAGE + '.'),
                    'Permission outside XoBrowser namespace')


def has_launcher(manifest):
    app = parse_manifest(manifest).find('application')
    if app is None or app.get('enabled') == 'false':
        return False
    activities = {n.get('name') for n in app.findall('activity')
                  if n.get('enabled') != 'false'}
    for node in app:
        if node.tag not in ('activity', 'activity-alias'):
            continue
        if node.get('name') not in ('.Main', PACKAGE + '.Main'):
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
    require("versionCode='763216260'" in package, f'Unexpected version code: {package}')
    require('application-debuggable' not in badging.splitlines(),
            'The release application must not be debuggable')
    require(re.search(r"^(?:minSdkVersion|sdkVersion):'24'$", badging, re.M), 'Expected minSdkVersion 24')
    require(re.search(r"^targetSdkVersion:'26'$", badging, re.M), 'Expected targetSdkVersion 26')
    require(re.search(r"^\s*uses-gl-es:\s*'0x0*20000'$", badging, re.M),
            'Expected OpenGL ES 2.0 minimum')
    if manifest is not None:
        check_app_identity(manifest)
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


def check_activity_themes(resources, manifest):
    # Style IDs belong to this APK. Android framework IDs resolve on the device.
    styles = {int(number, 16): name for number, name in re.findall(
        r'^\s*resource (0x[0-9a-fA-F]+) style/(\S+)', resources, re.M)}
    used = set()
    for node in parse_manifest(manifest).iter():
        ref = node.get('theme')
        if not ref or ref.startswith('@android:style/'):
            continue
        if ref.startswith('@style/'):
            name = ref.removeprefix('@style/')
            require(name in styles.values(), f'Missing theme {ref}')
        else:
            match = re.fullmatch(r'@(?:ref/)?(0x[0-9a-fA-F]+)', ref)
            require(match, f'Unexpected theme reference {ref}')
            number = int(match[1], 16)
            if number >> 24 == 1:
                continue
            require(number in styles, f'Unresolved theme {ref}')
            name = styles[number]
        used.add(name)
    require('Theme.Chromium.TabbedMode' in used, 'Missing tabbed activity theme')
    require('LauncherTheme' in used, 'Missing launcher theme')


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
    require(b'com.kiwibrowser.browser' not in data, 'Legacy Android package in DEX')
    for key in (b'XoBrowser.NightMode.PreviousTheme',
                b'Chrome.XoBrowserNightMode.PreviousWebContent'):
        require(key not in data, 'Retired XoBrowser preference key in DEX')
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
        require(z.getinfo(f'lib/{ABI}/libchrome.so').compress_type == zipfile.ZIP_STORED,
                'The browser library must remain memory-mappable')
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


def check_testkey(output, api):
    lines = output.splitlines()
    require('Verified using v2 scheme (APK Signature Scheme v2): true' in lines,
            f'The APK needs a verified v2 signature on API {api}')
    require('Number of signers: 1' in lines and
            f'Signer #1 certificate SHA-256 digest: {ANDROID_TESTKEY_SHA256}' in lines,
            f'Expected only the public AOSP testkey on API {api}')


def verify(work, apk, *, testkey=False):
    third = work / 'src/third_party'
    tools = third / 'android_sdk/public/build-tools/36.0.0'
    env = dict(os.environ, JAVA_HOME=str(third / 'jdk/current'))
    badging = subprocess.check_output([tools / 'aapt2', 'dump', 'badging', apk], text=True)
    analyzer = third / 'android_sdk/public/cmdline-tools/latest/bin/apkanalyzer'
    manifest = subprocess.check_output([analyzer, 'manifest', 'print', apk], env=env)
    version = check_manifest(badging, manifest)
    resources = subprocess.check_output(
        [tools / 'aapt2', 'dump', 'resources', '--no-values', apk], text=True)
    check_activity_themes(resources, manifest)
    subprocess.run([tools / 'apksigner', 'verify', '--verbose', '--print-certs',
                    '--min-sdk-version', '24', apk], env=env, check=True)
    if testkey:
        for api in ('24', '25'):
            output = subprocess.check_output(
                [tools / 'apksigner', 'verify', '--verbose', '--print-certs',
                 '--min-sdk-version', api, '--max-sdk-version', api, apk], env=env, text=True)
            check_testkey(output, api)
            print(f'API {api} verified v2 with the public AOSP testkey (test devices only)')
    # Also verify 4 KiB page alignment of the uncompressed ARM libraries.
    subprocess.run([tools / 'zipalign', '-c', '-P', '4', '4', apk], check=True)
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
    parser.add_argument('--testkey', action='store_true',
                        help='Require a v2 signature from the public AOSP testkey on API 24 and 25')
    options = parser.parse_args()
    work = options.work.expanduser().resolve()
    verify(work, options.apk or work / 'src/out/XoBrowser/apks/ChromePublic.apk',
           testkey=options.testkey)
