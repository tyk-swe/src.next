#!/usr/bin/env python3
"""Time a XoBrowser launch and in-app navigation on a dedicated Android test profile."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import re
import secrets
import statistics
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


def scroll_results(body):
    """Only count complete trips with a sample after each requested move."""
    distance = body['distance']
    positions = body['positions']
    gaps = body['intervals']
    viewport_wait = body.get('viewportWaitFrames', 0)
    if type(viewport_wait) is not int or viewport_wait < 0:
        raise ValueError('Invalid viewport wait')
    if (type(distance) is not int or distance < 64 or
            not isinstance(positions, list) or len(positions) != 65 or
            not isinstance(gaps, list) or len(gaps) != 64):
        raise ValueError('Incomplete scroll')
    for i, position in enumerate(positions):
        expected = distance * min(i, 64 - i) / 32
        if (type(position) not in (int, float) or not math.isfinite(position)
                or abs(position - expected) > 1):
            raise ValueError('Unexpected scroll position')
    if any(type(t) not in (int, float) or not math.isfinite(t) or t <= 0 for t in gaps):
        raise ValueError('Invalid interval')
    p95 = sorted(gaps)[math.ceil(0.95 * len(gaps)) - 1]
    return dict(distanceCssPx=distance, viewportWaitFrames=viewport_wait, intervalsMs=gaps,
                medianMs=statistics.median(gaps), p95Ms=p95)


def handler(path, times, done, scroll=False, articles=False, scroll_delay_ms=0):
    page = PAGE
    if articles:
        style = Path(__file__).with_name('articles.css').read_bytes()
        page = page.replace(b'<h1>', b'<style>' + style + b'</style><h1>', 1)
    if scroll:
        script = Path(__file__).with_name('scroll.js').read_bytes()
        start = f'<script data-delay-ms="{scroll_delay_ms:d}">'.encode()
        page += start + script + b'</script>'

    class Request(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != path:
                return self.send_error(404)
            times.setdefault('get', time.monotonic())
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Content-Length', str(len(page)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(page)

        def do_POST(self):
            movement = scroll and self.path == path + 'scroll'
            if 'get' not in times or (not movement and self.path != path + 'ready'):
                return self.send_error(404)
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= (8192 if movement else 256):
                    raise ValueError
                body = json.loads(self.rfile.read(size))
                if movement:
                    times.setdefault('scroll', scroll_results(body))
                else:
                    elapsed = body['navigationMs']
                    if (body['count'] != 80 or type(elapsed) not in (int, float)
                            or not math.isfinite(elapsed) or elapsed <= 0):
                        raise ValueError
                    times.setdefault('navigationMs', elapsed)
                    times.setdefault('ready', time.monotonic())
            except (KeyError, TypeError, ValueError, OverflowError):
                return self.send_error(400)
            self.send_response(204)
            self.end_headers()
            if 'ready' in times and (not scroll or 'scroll' in times):
                done.set()

        def log_message(self, *args):
            pass

    return Request


def measure(adb, timeout, cold, scroll=False, articles=False, scroll_delay_ms=0):
    done = threading.Event()
    times = {}
    path = '/xobrowser-benchmark/' + secrets.token_hex(12) + '/'
    request = handler(path, times, done, scroll, articles, scroll_delay_ms)
    with ThreadingHTTPServer(('127.0.0.1', 0), request) as server:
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
                            'com.xobrowser.benchmark'], check=True, timeout=timeout)
            if not done.wait(max(0, timeout - (time.monotonic() - start))):
                if scroll and 'ready' in times:
                    raise TimeoutError('The page loaded but did not complete the scroll test')
                raise TimeoutError('XoBrowser did not render the local benchmark page')
            sample = dict(launch='cold' if cold else 'warm',
                          requestMs=round(1000 * (times['get'] - start)),
                          readyMs=round(1000 * (times['ready'] - start)),
                          navigationMs=round(times['navigationMs'], 1))
            if scroll:
                sample['scroll'] = times['scroll']
            return sample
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
    parser.add_argument('--articles', action='store_true',
                        help='Use a long article feed with gradients, text and shadows')
    parser.add_argument('--scroll', action='store_true',
                        help='Check 64 scroll steps and measure animation frame intervals')
    parser.add_argument('--scroll-delay-ms', type=int, default=0,
                        help='Delay scrolling after the first two frames on the device')
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--test-profile', action='store_true', required=True,
                        help='Confirm XoBrowser may be force-stopped and test tabs opened')
    args = parser.parse_args()
    if min(args.rounds, args.warm_links, args.timeout, args.settle) < 1:
        parser.error('Rounds, warm links, timeout and settle interval must be positive.')
    if args.scroll_delay_ms and not args.scroll:
        parser.error('--scroll-delay-ms requires --scroll.')
    if not 0 <= args.scroll_delay_ms < args.timeout * 1000:
        parser.error('The scroll delay must be nonnegative and shorter than the timeout.')
    if args.report.exists():
        parser.error('Specify a new report file.')
    adb = [args.adb, '-s', args.serial]
    report = dict(device=device_info(adb), rounds=args.rounds, warmLinks=args.warm_links,
                  workload='articles' if args.articles else 'grid',
                  scrollDelayMs=args.scroll_delay_ms, settleSeconds=args.settle, samples=[])
    print(report['device'], flush=True)
    for iteration in range(args.rounds):
        pid = None
        for link in range(args.warm_links + 1):
            sample = measure(adb, args.timeout, cold=link == 0, scroll=args.scroll,
                             articles=args.articles, scroll_delay_ms=args.scroll_delay_ms)
            print(iteration + 1, sample, flush=True)
            time.sleep(args.settle)
            sample['memory'] = sample_memory(adb, args.timeout, pid)
            pid = sample['memory']['browserPid']
            print(sample['memory'], flush=True)
            report['samples'].append(sample)
            args.report.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
