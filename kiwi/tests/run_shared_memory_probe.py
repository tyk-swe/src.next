#!/usr/bin/env python3
"""Build and exercise the shared-memory shim on an Android 7 device."""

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
    third = args.work.resolve() / 'src/third_party'
    clang = third / 'llvm-build/Release+Asserts/bin/clang++'
    sysroot = third / 'android_toolchain/ndk/toolchains/llvm/prebuilt/linux-x86_64/sysroot'
    adb = [third / 'android_sdk/public/platform-tools/adb', '-s', args.serial]
    device = '/data/local/tmp/xobrowser-ashmem-' + secrets.token_hex(8)
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / 'memory_probe'
        subprocess.run([
            clang, '--target=arm-linux-androideabi24', '-march=armv7-a', '-mfpu=neon',
            f'--sysroot={sysroot}', '--unwindlib=none', '-fuse-ld=lld', '-O2',
            '-D__ANDROID_UNAVAILABLE_SYMBOLS_ARE_WEAK__', '-nostdlib++',
            '-Wall', '-Werror', '-UNDEBUG', '-o', binary, '-I', third.parent,
            Path(__file__).with_name('shared_memory_probe.cc'),
            third.parent / 'base/android/linker/ashmem.cc', '-llog', '-ldl',
        ], check=True)
        subprocess.run([*adb, 'push', binary, device], check=True)
        try:
            subprocess.run([*adb, 'shell', device], check=True)
        finally:
            subprocess.run([*adb, 'shell', 'rm', '-f', device], check=False)


if __name__ == '__main__':
    main()
