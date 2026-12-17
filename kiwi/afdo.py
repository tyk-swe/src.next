"""Prepare the default Android sample profile pinned by Chromium 145."""

import bz2
import hashlib
from pathlib import Path
import tempfile
import urllib.request

# build/config/compiler/BUILD.gn uses profiles/afdo.prof for Android ARM32.
# The matching DEPS hook reads newest.txt, not arm.newest.txt.
PROFILE = 'chromeos-chrome-amd64-145.0.7632.157_rc-r1-merged.afdo.bz2'
URL = 'https://storage.googleapis.com/chromeos-prebuilt/afdo-job/llvm/' + PROFILE
ARCHIVE_SHA256 = '0a11d22d95f21ab98a969c540cb5fc71056d6eca39175a2081fcc13b59565635'
SHA256 = 'dcc5fcc5521a61de1ed2a8f4902f5f20472924906e714a0ba31bf83c165d81d0'


def prepare(src: Path, offline: bool):
    directory = src / 'chrome/android/profiles'
    if (directory / 'newest.txt').read_text().strip() != PROFILE:
        raise SystemExit('Chromium Android sample profile pin changed')
    dest = directory / 'afdo.prof'
    if dest.exists():
        if hashlib.sha256(dest.read_bytes()).hexdigest() != SHA256:
            raise SystemExit(f'Cached checksum mismatch for {dest}')
        return
    if offline:
        raise SystemExit(f'Missing {dest}. Run once without --offline.')
    with urllib.request.urlopen(URL, timeout=120) as response:
        archive = response.read()
    if hashlib.sha256(archive).hexdigest() != ARCHIVE_SHA256:
        raise SystemExit(f'Download checksum mismatch for {PROFILE}')
    data = bz2.decompress(archive)
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit('Unexpected decompressed Android sample profile')
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        path = Path(tmp) / dest.name
        path.write_bytes(data)
        path.replace(dest)
