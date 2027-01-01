#!/usr/bin/env python3
"""Check that a visible tab survives an Android 7 background memory trim."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from queue import Empty, Queue
import re
import secrets
import subprocess
import threading

if __package__:
    from .run_benchmark import sample_memory
    from .run_browser import PACKAGE, device_info
else:
    from run_benchmark import sample_memory
    from run_browser import PACKAGE, device_info


def handler(prefix, events):
    page = Path(__file__).with_name('recovery.html').read_bytes()

    class TabRecovery(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != prefix:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def do_POST(self):
            if self.path != prefix + 'event':
                self.send_error(404)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 1 <= length <= 512:
                    raise ValueError
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict) or set(data) != {
                        'page', 'event', 'y', 'draft', 'session'}:
                    raise ValueError
                if not isinstance(data['page'], str) or not data['page'] or type(data['y']) is not int:
                    raise ValueError
            except ValueError:
                self.send_error(400)
                return
            self.send_response(204)
            self.end_headers()
            events.put(data)

    return TabRecovery


def wait_for(events, phase, timeout, original=None):
    try:
        event = events.get(timeout=timeout)
    except Empty:
        raise ValueError(f'Timed out waiting for {phase}') from None
    if event['event'] != phase:
        raise ValueError(f"Expected {phase}, got {event['event']}")
    if original and event['page'] != original['page']:
        raise ValueError('Tab reloaded or a different page responded')
    if event['draft'] is not True or event['session'] is not True:
        raise ValueError(f'Lost the draft or session at {phase}')
    if event['y'] < 1000 or (original and abs(event['y'] - original['y']) > 2):
        raise ValueError(f'Reading position changed at {phase}')
    print(f"{phase} at {event['y']} CSS pixels", flush=True)
    return event


def check_recovery(adb, url, events, timeout):
    def shell(*args):
        result = subprocess.check_output([*adb, 'shell', *args], text=True,
                                         stderr=subprocess.STDOUT, timeout=timeout)
        # On Nougat, am can report an error yet return a successful exit code.
        if re.search(r'^(?:Error|Exception|Failure)\b', result, re.M):
            raise ValueError(result.strip())

    shell('am', 'start', '-a', 'android.intent.action.VIEW', '-d', url, '-p', PACKAGE)
    ready = wait_for(events, 'ready', timeout)
    before = sample_memory(adb, timeout)
    shell('input', 'keyevent', 'KEYCODE_HOME')
    try:
        wait_for(events, 'hidden', timeout, ready)
        shell('am', 'send-trim-memory', PACKAGE, 'COMPLETE')
        background = sample_memory(adb, timeout, before['browserPid'])
    finally:
        shell('am', 'start', '-a', 'android.intent.action.MAIN',
              '-c', 'android.intent.category.LAUNCHER', '-f', '0x10200000',
              '-n', PACKAGE + '/.Main')
    resumed = wait_for(events, 'resumed', timeout, ready)
    after = sample_memory(adb, timeout, before['browserPid'])
    return {'trim': 'COMPLETE', 'sameBrowserProcess': True, 'sameDocument': True,
            'draft': True, 'session': True, 'scrollY': [ready['y'], resumed['y']],
            'memory': {'before': before, 'background': background, 'resumed': after}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--timeout', type=int, default=300)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--test-profile', action='store_true', required=True,
                        help='Confirm that this test may open a tab and send a memory trim')
    args = parser.parse_args()
    if args.timeout < 1:
        parser.error('Timeout must be positive')
    adb = [args.adb, '-s', args.serial]
    device = device_info(adb)
    events = Queue()
    prefix = '/xobrowser-recovery/' + secrets.token_hex(12) + '/'
    with ThreadingHTTPServer(('127.0.0.1', 0), handler(prefix, events)) as server:
        endpoint = f'tcp:{server.server_port}'
        url = f'http://127.0.0.1:{server.server_port}{prefix}'
        subprocess.run([*adb, 'reverse', '--no-rebind', endpoint, endpoint], check=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            report = check_recovery(adb, url, events, args.timeout)
            args.report.write_text(json.dumps({'device': device, **report}, indent=2) + '\n')
            print('Verified browser process, document, draft, session and position')
        finally:
            server.shutdown()
            subprocess.run([*adb, 'reverse', '--remove', endpoint], check=False)


if __name__ == '__main__':
    main()
