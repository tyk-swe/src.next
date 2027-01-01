#!/usr/bin/env python3
"""Decode one MP4 with the browser's ARMv7 FFmpeg objects on a test device."""

import argparse
from pathlib import Path
import secrets
import subprocess
import tempfile
import zlib


def make_480p_fixture(directory, tone):
    """Create moving High Profile frames and an independent reference decode."""
    clip = directory / 'moving.mp4'
    ffmpeg = ['ffmpeg', '-nostdin', '-v', 'error']
    subprocess.run([
        *ffmpeg, '-f', 'lavfi', '-i', 'testsrc2=size=854x480:rate=24:duration=1',
        '-i', tone, '-vf', 'drawbox=x=0:y=0:w=48:h=48:color=green:t=fill',
        '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'libx264', '-profile:v', 'high',
        '-preset', 'fast', '-threads', '1', '-pix_fmt', 'yuv420p', '-g', '12',
        '-bf', '3', '-crf', '26', '-c:a', 'copy', '-movflags', '+faststart', clip,
    ], check=True)
    raw = subprocess.check_output([
        *ffmpeg, '-threads', '1', '-i', clip, '-an', '-pix_fmt', 'yuv420p',
        '-f', 'rawvideo', '-',
    ])
    if len(raw) != 854 * 480 * 3 // 2 * 24:
        raise ValueError('Reference decoder did not return 24 full frames')
    return clip, f'{zlib.crc32(raw):08x}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Build directory containing src/')
    parser.add_argument('--out', default='XoBrowser', help='GN output directory name')
    parser.add_argument('--serial', required=True)
    parser.add_argument('--480p', dest='full_size', action='store_true',
                        help='Also check 24 moving 854x480 frames against host FFmpeg')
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
        fixture = make_480p_fixture(Path(directory), media / 'tone.m4a') if args.full_size else None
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
            if fixture:
                clip, checksum = fixture
                subprocess.run([*adb, 'push', clip, device + '/'], check=True)
                subprocess.run([*adb, 'shell', device + '/decode', device + '/' + clip.name,
                                checksum], check=True)
        finally:
            subprocess.run([*adb, 'shell', 'rm', '-rf', device], check=False)


if __name__ == '__main__':
    main()
