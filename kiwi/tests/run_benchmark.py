#!/usr/bin/env python3
"""Time a XoBrowser launch and in-app navigation on a dedicated Android test profile."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time

if __package__:
    from .run_browser import PACKAGE, device_info
else:
    from run_browser import PACKAGE, device_info

PAGE = Path(__file__).with_name('benchmark.html').read_bytes()


def parse_memory(output):
    """Sum PSS once per browser, sandbox and privileged process on Nougat."""
    if 'DUMP TIMEOUT' in output:
        raise ValueError('Incomplete memory report')
    blocks = re.split(r'^\*\* MEMINFO in pid (\d+) \[([^\]]+)\] \*\*', output, flags=re.M)
    processes = {}
    for pid, name, details in zip(blocks[1::3], blocks[2::3], blocks[3::3]):
        if name != PACKAGE and not name.startswith(PACKAGE + ':'):
            continue
        totals = re.findall(r'^ +TOTAL +(\d+) +', details, re.M)
        if len(totals) != 1 or int(pid) in processes or int(totals[0]) <= 0:
            raise ValueError('Duplicate or invalid XoBrowser process in dumpsys meminfo')
        processes[int(pid)] = dict(name=name, pssKiB=int(totals[0]))
    if sum(p['name'] == PACKAGE for p in processes.values()) != 1:
        raise ValueError('XoBrowser main process missing from dumpsys meminfo')
    return dict(processes=list(processes.values()),
                pssKiB=sum(p['pssKiB'] for p in processes.values()))


def sample_memory(adb, timeout, previous_pid=None):
    """Allow a child to exit mid-report, but fail if the browser restarts."""
    # Nougat's system-wide dump can time out under ARM emulation. A local
    # package dump includes sandboxed children without calling into the app.
    for attempt in range(1, 4):
        output = subprocess.check_output([
            *adb, 'shell', 'dumpsys', '-t', str(timeout), 'meminfo',
            '--local', '--package', PACKAGE,
        ], text=True, timeout=timeout + 10)
        pids = re.findall(r'^\*\* MEMINFO in pid (\d+) \[' + re.escape(PACKAGE)
                          + r'\] \*\*', output, re.M)
        if len(pids) != 1:
            raise ValueError('Missing or duplicate XoBrowser browser process')
        if previous_pid is not None and int(pids[0]) != previous_pid:
            raise ValueError('XoBrowser browser restarted during this round')
        previous_pid = int(pids[0])
        try:
            sample = parse_memory(output)
        except ValueError:
            if attempt == 3:
                raise
            time.sleep(3)
        else:
            return dict(sample, browserPid=previous_pid, attempts=attempt)


def handler(path, times, done):
    class Request(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != path:
                return self.send_error(404)
            times.setdefault('get', time.monotonic())
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Content-Length', str(len(PAGE)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(PAGE)

        def do_POST(self):
            if self.path != path + 'ready' or 'get' not in times:
                return self.send_error(404)
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 256:
                    raise ValueError
                body = json.loads(self.rfile.read(size))
                elapsed = body['navigationMs']
                if (body['count'] != 80 or type(elapsed) not in (int, float)
                        or not math.isfinite(elapsed) or elapsed <= 0):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                return self.send_error(400)
            times.setdefault('ready', time.monotonic())
            times.setdefault('navigationMs', elapsed)
            self.send_response(204)
            self.end_headers()
            done.set()

        def log_message(self, *args):
            pass

    return Request


def measure(adb, timeout, cold):
    done = threading.Event()
    times = {}
    path = '/kiwi-benchmark/' + secrets.token_hex(12) + '/'
    with ThreadingHTTPServer(('127.0.0.1', 0), handler(path, times, done)) as server:
        endpoint = f'tcp:{server.server_port}'
        url = f'http://127.0.0.1:{server.server_port}{path}'
        subprocess.run([*adb, 'reverse', '--no-rebind', endpoint, endpoint], check=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            if cold:
                subprocess.run([*adb, 'shell', 'am', 'force-stop', PACKAGE],
                               check=True, timeout=timeout)
            start = time.monotonic()
            subprocess.run([*adb, 'shell', 'am', 'start', '-a', 'android.intent.action.VIEW',
                            '-d', url, '-p', PACKAGE, '--es', 'com.android.browser.application_id',
                            'org.kiwibrowser.benchmark'], check=True, timeout=timeout)
            if not done.wait(max(0, timeout - (time.monotonic() - start))):
                raise TimeoutError('XoBrowser did not render the local benchmark page')
            return dict(launch='cold' if cold else 'warm',
                        requestMs=round(1000 * (times['get'] - start)),
                        readyMs=round(1000 * (times['ready'] - start)),
                        navigationMs=round(times['navigationMs'], 1))
        finally:
            server.shutdown()
            subprocess.run([*adb, 'reverse', '--remove', endpoint], check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--rounds', type=int, default=3)
    parser.add_argument('--warm-links', type=int, default=1,
                        help='Number of links to open without restarting XoBrowser per round')
    parser.add_argument('--timeout', type=int, default=300, help='Seconds per navigation')
    parser.add_argument('--settle', type=int, default=30, help='Seconds before sampling memory')
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--test-profile', action='store_true', required=True,
                        help='Confirm XoBrowser may be force-stopped and test tabs opened')
    args = parser.parse_args()
    if min(args.rounds, args.warm_links, args.timeout, args.settle) < 1:
        parser.error('Rounds, warm links, timeout and settle interval must be positive.')
    if args.report.exists():
        parser.error('Specify a new report file.')
    adb = [args.adb, '-s', args.serial]
    report = dict(device=device_info(adb), rounds=args.rounds, warmLinks=args.warm_links,
                  settleSeconds=args.settle, samples=[])
    print(report['device'], flush=True)
    for iteration in range(args.rounds):
        pid = None
        for link in range(args.warm_links + 1):
            sample = measure(adb, args.timeout, cold=link == 0)
            print(iteration + 1, sample, flush=True)
            time.sleep(args.settle)
            sample['memory'] = sample_memory(adb, args.timeout, pid)
            pid = sample['memory']['browserPid']
            print(sample['memory'], flush=True)
            report['samples'].append(sample)
            args.report.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
