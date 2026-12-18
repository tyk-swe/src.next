#!/usr/bin/env python3
"""Decode one MP4 with the browser's ARMv7 FFmpeg objects on a test device."""

import argparse
from pathlib import Path
import secrets
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Build directory containing src/')
    parser.add_argument('--out', default='XoBrowser', help='GN output directory name')
    parser.add_argument('--serial', required=True)
    args = parser.parse_args()
    src = args.work.resolve() / 'src'
    third = src / 'third_party'
    obj = src / 'out' / args.out / 'obj/third_party'
    media = Path(__file__).with_name('media').resolve()
    sysroot = third / 'android_toolchain/ndk/toolchains/llvm/prebuilt/linux-x86_64/sysroot'
    adb = [third / 'android_sdk/public/platform-tools/adb', '-s', args.serial]
    device = '/data/local/tmp/xobrowser-media-' + secrets.token_hex(8)
    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory) / 'decode'
        subprocess.run([
            third / 'llvm-build/Release+Asserts/bin/clang', '--target=arm-linux-androideabi24',
            '-march=armv7-a', '-mfpu=neon', f'--sysroot={sysroot}', '--unwindlib=none',
            '-fuse-ld=lld', '-O2', '-Ithird_party/ffmpeg/chromium/config/Chrome/android/arm-neon',
            '-Ithird_party/ffmpeg', media / 'avcheck.c', obj / 'ffmpeg/libffmpeg_internal.a',
            obj / 'opus/libopus.a', '-Wl,--gc-sections', '-lm', '-lz', '-llog', '-o', binary,
        ], cwd=src, check=True)
        subprocess.run([*adb, 'shell', 'mkdir', device], check=True)
        try:
            subprocess.run([*adb, 'push', binary, media / 'green.mp4', device + '/'], check=True)
            subprocess.run([*adb, 'shell', device + '/decode', device + '/green.mp4'], check=True)
        finally:
            subprocess.run([*adb, 'shell', 'rm', '-rf', device], check=False)


if __name__ == '__main__':
    main()
