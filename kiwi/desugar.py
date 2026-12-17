#!/usr/bin/env python3
"""Prepare Android's Java API backport for R8 and L8 in an M145 checkout."""

import hashlib
from pathlib import Path
import subprocess
import tempfile
import urllib.request
import zipfile

VERSION = '2.1.5'
REPO = 'https://dl.google.com/dl/android/maven2/com/android/tools'
LIB = 'desugar_jdk_libs_nio'
CONFIG = 'desugar_jdk_libs_configuration_nio'
SHA256 = {
    LIB: 'd8044befae095781b9a80bf1faa92edc30382d75d437476784c1bf991598a976',
    CONFIG: '7db51661cd07d1fd5cf12769a75ba201910624bb3801c09363dd3cb28e31c51b',
}


def artifact(directory, name, offline):
    filename = f'{name}-{VERSION}.jar'
    dest = directory / filename
    if not dest.is_file():
        if offline:
            raise SystemExit(f'Missing {dest}. Run once without --offline.')
        url = f'{REPO}/{name}/{VERSION}/{filename}'
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != SHA256[name]:
            raise SystemExit(f'Download checksum mismatch for {filename}')
        dest.write_bytes(data)
    elif hashlib.sha256(dest.read_bytes()).hexdigest() != SHA256[name]:
        raise SystemExit(f'Cached checksum mismatch for {dest}')
    return dest


def write_if_changed(path, data):
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def prepare(src, offline):
    directory = src / 'third_party/kiwi_desugar'
    directory.mkdir(exist_ok=True)
    library = artifact(directory, LIB, offline)
    config = artifact(directory, CONFIG, offline)
    spec = directory / 'desugar.json'
    with zipfile.ZipFile(config) as archive:
        write_if_changed(spec, archive.read('META-INF/desugar/d8/desugar.json'))

    java = src / 'third_party/jdk/current/bin/java'
    r8 = src / 'third_party/r8/cipd/lib/r8.jar'
    android = src / 'third_party/android_sdk/public/platforms/android-36/android.jar'
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        output = Path(tmp) / 'library.zip'
        subprocess.run([java, '-Xmx3g', '-cp', r8, 'com.android.tools.r8.L8',
                        '--release', '--lib', android, '--min-api', '24',
                        '--desugared-lib', spec, '--output', output, library, config],
                       check=True)
        with zipfile.ZipFile(output) as archive:
            dex = [n for n in archive.namelist() if n.endswith('.dex')]
            if dex != ['classes.dex']:
                raise SystemExit(f'Unexpected L8 output: {dex}')
            write_if_changed(directory / 'library.dex', archive.read('classes.dex'))
