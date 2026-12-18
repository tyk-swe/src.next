#!/usr/bin/env python3
"""Check XoBrowser profile storage across an in-place APK upgrade on a test device."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import subprocess
import threading

if __package__:
    from .run_browser import PACKAGE, device_info
else:
    from run_browser import PACKAGE, device_info

PAGE = Path(__file__).with_name('profile.html').read_bytes()
CHECKS = {'Cookie', 'Local storage', 'IndexedDB'}


def read_state(path):
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError('Invalid profile test state')
    key, port = data.get('key'), data.get('port')
    if (not isinstance(key, str) or not re.fullmatch('[a-f0-9]{24}', key)
            or type(port) is not int or not 1024 <= port <= 65535):
        raise ValueError('Invalid profile test state')
    return key, port


def handler(path, results, done):
    class ProfileTest(BaseHTTPRequestHandler):
        def do_GET(self):
            # The check endpoint must never serve the seeding page, even if
            # Android automatically restores the original tab on launch.
            if self.path != path:
                return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Content-Length', str(len(PAGE)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(PAGE)

        def do_POST(self):
            if self.path != path + 'report':
                return self.send_error(404)
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length < 512:
                    raise ValueError
                checks = json.loads(self.rfile.read(length))
                if not isinstance(checks, dict):
                    raise ValueError
            except (ValueError, TypeError):
                return self.send_error(400)
            results.append({name: checks.get(name) is True for name in sorted(CHECKS)})
            self.send_response(204)
            self.end_headers()
            done.set()

        def log_message(self, *args):
            pass

    return ProfileTest


def settle_writes(adb, timeout):
    # Chrome requests an asynchronous flush when its last foreground activity
    # stops. Allow a full 30-second SQLite cookie batch interval as well.
    # A software emulator may advance its clock much more slowly than the host.
    subprocess.run([*adb, 'shell', 'am', 'start', '-a', 'android.intent.action.MAIN',
                    '-c', 'android.intent.category.HOME'], check=True, timeout=timeout)
    subprocess.run([*adb, 'shell', 'sleep', '35'], check=True, timeout=timeout + 35)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['seed', 'check'])
    parser.add_argument('--serial', required=True)
    parser.add_argument('--state', required=True, type=Path, help='Reuse this file after upgrading')
    parser.add_argument('--timeout', type=int, default=600)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--adb', default='adb')
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error('The timeout must be positive.')
    if args.report and args.report.resolve() == args.state.resolve():
        parser.error('Use separate state and report files.')
    if args.phase == 'seed':
        if args.state.exists():
            parser.error('Choose a new state file for each upgrade test.')
        key, port = secrets.token_hex(12), 0
    else:
        key, port = read_state(args.state)
    adb = [args.adb, '-s', args.serial]
    device = device_info(adb)
    prefix = f'/kiwi-profile/{key}/{args.phase}/'
    results = []
    done = threading.Event()
    with ThreadingHTTPServer(('127.0.0.1', port), handler(prefix, results, done)) as server:
        port = server.server_port
        endpoint = f'tcp:{port}'
        url = f'http://127.0.0.1:{port}{prefix}'
        subprocess.run([*adb, 'reverse', '--no-rebind', endpoint, endpoint], check=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            subprocess.run([*adb, 'shell', 'am', 'start', '-a', 'android.intent.action.VIEW',
                            '-d', url, '-p', PACKAGE], check=True, timeout=args.timeout)
            if not done.wait(args.timeout):
                raise SystemExit('No report from the profile test page')
        finally:
            server.shutdown()
            subprocess.run([*adb, 'reverse', '--remove', endpoint], check=False)
    report = json.dumps(dict(phase=args.phase, device=device, checks=results[0]), indent=2)
    if not all(results[0].values()):
        print(report)
        raise SystemExit('XoBrowser profile storage check failed')
    if args.phase == 'seed':
        print('Waiting for Android to save profile data.', flush=True)
        settle_writes(adb, args.timeout)
        with args.state.open('x') as state:
            json.dump(dict(port=port, key=key), state)
    if args.report:
        args.report.write_text(report + '\n')
    print(report)


if __name__ == '__main__':
    main()
