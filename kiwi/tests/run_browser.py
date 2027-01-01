#!/usr/bin/env python3
"""Open a loopback page in an installed XoBrowser build and check its actual renderer."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'com.xobrowser.browser'
CHECKS = {'Chromium 145', 'JavaScript', 'CSS layout', 'Canvas', 'Local network'}
PLATFORM_CHECKS = {'Cookie', 'IndexedDB', 'Web Worker', 'WebAssembly'}
FILTER_CHECKS = {'Ordinary script', 'Tracker script', 'Tracker redirect'}
MEDIA_CHECKS = {'H.264 video', 'VP8 video', 'VP9 video', 'AAC audio'}
SEEK_CHECKS = {'480p H.264 seeking', '480p VP9 seeking'}


def handler(prefix, reports, done, media=False, navigation=False,
            download=None, check_timeout=None, platform=False, blocker=None, webrtc=False,
            seek=False):
    expected = CHECKS
    page = Path(__file__).with_name('browser.html').read_bytes()
    if check_timeout is not None:
        if not 1 <= check_timeout <= 86400:
            raise ValueError('Use a check timeout between 1 and 86400 seconds')
        attribute = f'data-check-timeout-ms="{check_timeout * 1000}"'.encode()
        page = page.replace(b'<html ', b'<html ' + attribute + b' ', 1)
    if media:
        page = page.replace(b'<html ', b'<html data-verify-media ')
        expected = expected | MEDIA_CHECKS
    if seek:
        page = page.replace(b'<html ', b'<html data-verify-seek ')
        expected = expected | SEEK_CHECKS
    if navigation:
        page = page.replace(b'<html ', b'<html data-verify-navigation ')
        expected = expected | {'Navigation', 'Web storage', 'History'}
    if platform:
        page = page.replace(b'<html ', b'<html data-verify-platform ')
        expected = expected | PLATFORM_CHECKS
    if webrtc:
        page = page.replace(b'<html ', b'<html data-verify-webrtc ')
        expected = expected | {'WebRTC VP8 loopback'}
    if blocker is not None:
        if blocker not in ('on', 'off'):
            raise ValueError('Expected blocker on or off')
        page = page.replace(b'<html ', f'<html data-verify-blocker="{blocker}" '.encode())
        expected = expected | FILTER_CHECKS
    if download:
        link = f'id="download" href="{download}" download="{download}"'
        page = page.replace(b'id="download" hidden', link.encode())
    pages = {
        prefix: ('text/html; charset=utf-8', page),
        prefix + 'xobrowser.svg': ('image/svg+xml', (ROOT / 'kiwi/brand/xobrowser.svg').read_bytes()),
        prefix + 'download.txt': ('text/plain; charset=utf-8', b'XoBrowser download test\n'),
    }

    if download:
        pages[prefix + download] = ('application/octet-stream', download.encode() + b'\n')
    if blocker:
        # The shipped list matches /fingerprint.js^ on loopback. All three
        # endpoints serve the same harmless script. Also verify on the server
        # that a blocked request never reached the wire.
        control = prefix + 'app.js?trial=1'
        direct = prefix + 'fingerprint.js?trial=1'
        redirect = prefix + 'hop'
        target = prefix + 'fingerprint.js?trial=2'
        seen = set()
        mutex = threading.Lock()
        for path in (control, direct, target):
            pages[path] = ('text/javascript', b'window.xoProbe = true;')
    if platform:
        pages[prefix + 'platform.js'] = (
            'text/javascript; charset=utf-8', Path(__file__).with_name('platform.js').read_bytes())
    if webrtc:
        pages[prefix + 'webrtc.js'] = (
            'text/javascript; charset=utf-8', Path(__file__).with_name('webrtc.js').read_bytes())
    if navigation:
        pages[prefix + 'start'] = ('text/html; charset=utf-8', b"""<!doctype html>
<title>XoBrowser navigation test</title>
<script>
  // A restored browser can navigate to this URL twice. Give each visit its own
  // values so cleanup in one tab cannot remove another tab's storage test.
  const visit = crypto.randomUUID();
  const path = new URL('./', location).pathname + '#' + visit;
  try {
    sessionStorage.setItem(path, 'tab');
    localStorage.setItem(path, 'origin');
  } finally {
    location.assign('./#' + visit);
  }
</script>""")
    if media:
        directory = Path(__file__).with_name('media')
        pages[prefix + 'green.mp4'] = ('video/mp4', (directory / 'green.mp4').read_bytes())
        for video in ('green-vp8.webm', 'green-vp9.webm'):
            pages[prefix + video] = ('video/webm', (directory / video).read_bytes())
        pages[prefix + 'tone.m4a'] = ('audio/mp4', (directory / 'tone.m4a').read_bytes())
    if seek:
        directory = Path(__file__).with_name('media')
        for ext in ('mp4', 'webm'):
            name = 'seek-480p.' + ext
            pages[prefix + name] = ('video/' + ext, (directory / name).read_bytes())

    class BrowserTest(BaseHTTPRequestHandler):
        def do_GET(self):
            if blocker and self.path in (control, direct, redirect, target):
                with mutex:
                    seen.add(self.path)
                if self.path == redirect:
                    self.send_response(302)
                    self.send_header('Location', target)
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
            if self.path not in pages:
                self.send_error(404)
                return
            mime, data = pages[self.path]
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            if download and self.path == prefix + download:
                self.send_header('Content-Disposition', f'attachment; filename="{download}"')
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.path != prefix + 'report':
                self.send_error(404)
                return
            try:
                length = int(self.headers['Content-Length'])
                if not 0 < length < 4096:
                    raise ValueError()
                data = json.loads(self.rfile.read(length))
                if (not isinstance(data['checks'], dict) or set(data['checks']) != expected or
                        not isinstance(data['userAgent'], str)):
                    raise ValueError()
            except (ValueError, TypeError, KeyError):
                self.send_error(400)
                return
            report = {'checks': data['checks'], 'userAgent': data['userAgent']}
            if blocker:
                with mutex:
                    observed = seen.copy()
                required = {control, redirect}
                if blocker == 'off':
                    required.update((direct, target))
                report['checks']['Filter network requests'] = observed == required
                report['blocker'] = blocker
                report['filterRequests'] = sorted(path[len(prefix):] for path in observed)
            reports.append(report)
            self.send_response(204)
            self.end_headers()
            done.set()

    return BrowserTest


def check_download(adb, filename, timeout):
    """Check a user-initiated download in shared or app-specific storage."""
    directories = ('/sdcard/Download', f'/sdcard/Android/data/{PACKAGE}/files/Download')
    print(f'Tap "Download a test file" and confirm the default location for {filename}.',
          flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for directory in directories:
            path = f'{directory}/{filename}'
            result = subprocess.run([*adb, 'exec-out', 'cat', path], stdout=subprocess.PIPE)
            if result.returncode == 0 and result.stdout == filename.encode() + b'\n':
                print('Verified download at', path)
                subprocess.run([*adb, 'shell', 'rm', path], check=True)
                return directory
        time.sleep(2)
    raise SystemExit(f'Timed out checking {filename} in {directories}')


def device_info(adb):
    """Capture the OS, SDK, and installed package separately from the web user agent."""
    release, api, package = subprocess.check_output([
        *adb, 'shell', 'getprop ro.build.version.release && getprop ro.build.version.sdk'
        f' && dumpsys package {PACKAGE}',
    ], text=True).split('\n', 2)
    version = re.search(r'^\s*versionName=(\S+)', package, re.M)
    abi = re.search(r'^\s*primaryCpuAbi=(\S+)', package, re.M)
    code = re.search(r'^\s*versionCode=(\d+)\b', package, re.M)
    if not version or not code or not abi:
        raise SystemExit('Could not verify the installed XoBrowser version and ABI')
    return {'androidRelease': release, 'androidApi': int(api), 'package': PACKAGE,
            'versionName': version[1], 'versionCode': int(code[1]), 'primaryCpuAbi': abi[1]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Build directory containing src/')
    parser.add_argument('--serial', required=True)
    parser.add_argument('--timeout', type=int, default=300)
    parser.add_argument('--check-timeout', type=int,
                        help='Seconds per page check on slow emulators')
    parser.add_argument('--screenshot', type=Path)
    parser.add_argument('--report', type=Path,
                        help='Save the checks and Android package details as JSON')
    parser.add_argument('--navigation', action='store_true',
                        help='Navigate between pages and test storage and session history')
    parser.add_argument('--download', action='store_true',
                        help='Wait for a manual download and verify its contents over ADB')
    parser.add_argument('--media', action='store_true',
                        help='Decode H.264, VP8, VP9 and AAC and check pixel and audio samples')
    parser.add_argument('--seek-480p', action='store_true',
                        help='Verify forward and backward seeks in 854x480 H.264 and VP9 clips')
    parser.add_argument('--platform', action='store_true',
                        help='Check cookies, IndexedDB, Web Workers and WebAssembly')
    parser.add_argument('--blocker', choices=('on', 'off'),
                        help='Check the expected ad blocker state for 127.0.0.1')
    parser.add_argument('--webrtc', action='store_true',
                        help='Send generated canvas frames through a local VP8 peer connection')
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error('--timeout must be positive')
    if args.check_timeout is not None and not 1 <= args.check_timeout <= min(86400, args.timeout):
        parser.error('--check-timeout must be positive and within --timeout and 86400 seconds')
    tools = args.work.resolve() / 'src/third_party/android_sdk/public/platform-tools'
    adb = [tools / 'adb', '-s', args.serial]
    reports = []
    done = threading.Event()
    prefix = '/xobrowser-check/' + secrets.token_hex(12) + '/'
    download = f'xobrowser-{secrets.token_hex(10)}.txt' if args.download else None
    test = handler(prefix, reports, done, args.media, args.navigation,
                   download, args.check_timeout, args.platform, args.blocker, args.webrtc,
                   args.seek_480p)
    with ThreadingHTTPServer(('127.0.0.1', 0), test) as server:
        port = server.server_port
        endpoint = f'tcp:{port}'
        url = f'http://127.0.0.1:{port}{prefix}'
        if args.navigation:
            url += 'start'
        subprocess.run([*adb, 'reverse', '--no-rebind', endpoint, endpoint], check=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            subprocess.run([*adb, 'shell', 'am', 'start', '-a', 'android.intent.action.VIEW',
                            '-d', url, '-p', PACKAGE], check=True)
            if not done.wait(args.timeout):
                raise SystemExit('Timed out before XoBrowser reported the page checks')
            print(json.dumps(reports[0], indent=2))
            if args.screenshot:
                image = subprocess.check_output([*adb, 'exec-out', 'screencap', '-p'])
                if not image.startswith(b'\x89PNG'):
                    raise SystemExit('Could not capture the device screen')
                args.screenshot.write_bytes(image)
            if not all(value is True for value in reports[0]['checks'].values()):
                raise SystemExit('Browser check failed')
            if download:
                reports[0]['downloadDirectory'] = check_download(adb, download, args.timeout)
                reports[0]['checks']['Download contents'] = True
            if args.report:
                report = {'device': device_info(adb), **reports[0]}
                args.report.write_text(json.dumps(report, indent=2) + '\n')
        finally:
            server.shutdown()
            subprocess.run([*adb, 'reverse', '--remove', endpoint], check=False)


if __name__ == '__main__':
    main()
