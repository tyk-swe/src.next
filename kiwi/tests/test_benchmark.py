from io import BytesIO
import json
import threading
import unittest
from unittest.mock import Mock, patch

from kiwi.tests import run_benchmark as bench


class BenchmarkTest(unittest.TestCase):
    def test_scroll_requires_every_step_and_a_return_to_the_top(self):
        positions = [min(i, 64 - i) * 8 for i in range(65)]
        gaps = [16] * 60 + [72] * 4
        data = dict(distance=256, positions=positions, intervals=gaps)
        result = bench.scroll_results(data)
        self.assertEqual(result['medianMs'], 16)
        self.assertEqual(result['p95Ms'], 72)
        for change in (dict(distance=0), dict(positions=positions[:-1]),
                       dict(positions=positions[:-1] + [8]),
                       dict(positions=[0] * 65), dict(intervals=gaps[:-1]),
                       dict(intervals=[True] * 64), dict(intervals=[0] * 64),
                       dict(intervals=[float('nan')] * 64)):
            with self.assertRaises(ValueError):
                bench.scroll_results({**data, **change})

    def test_scroll_waits_for_both_reports(self):
        for first in ('ready', 'scroll'):
            done = threading.Event()
            times = {}
            request = bench.handler('/test/', times, done, scroll=True)
            get = Mock(path='/test/', wfile=BytesIO())
            request.do_GET(get)
            self.assertIn(b'scrollTo(', get.wfile.getvalue())
            reports = dict(ready=dict(navigationMs=15, count=80),
                           scroll=dict(distance=320, intervals=[17] * 64,
                                       positions=[min(i, 64 - i) * 10 for i in range(65)]))
            for key in (first, 'scroll' if first == 'ready' else 'ready'):
                body = json.dumps(reports[key]).encode()
                post = Mock(path='/test/' + key, headers={'Content-Length': str(len(body))},
                            rfile=BytesIO(body))
                request.do_POST(post)
                post.send_response.assert_called_once_with(204)
                self.assertEqual(done.is_set(), key != first)
            self.assertEqual(times['scroll']['distanceCssPx'], 320)

    def test_process_accounting(self):
        app = bench.PACKAGE
        def block(pid, name, pss):
            return (f'** MEMINFO in pid {pid} [{name}] **\n'
                    f'  TOTAL  {pss}  23  17  0  0  0  0\n'
                    f'     TOTAL:  {pss}   TOTAL SWAP PSS:   0\n')

        rows = (block(10, app, 100) + block(11, app + ':sandboxed_process0', 70)
                + block(12, app + ':privileged_process0', 50)
                + block(13, app + '.other', 10000))
        memory = bench.parse_memory(rows)
        self.assertEqual(memory['pssKiB'], 220)
        self.assertEqual(len(memory['processes']), 3)
        for invalid in ('', rows + 'DUMP TIMEOUT', rows.replace('pid 11', 'pid 10'),
                        rows.replace('TOTAL  70', 'TOTAL  0'), rows.replace('TOTAL  50', 'x'),
                        rows.replace(app + ']', 'browser]')):
            with self.assertRaises(ValueError):
                bench.parse_memory(invalid)

    @patch('time.sleep')
    @patch('subprocess.check_output')
    def test_memory_retry_requires_same_browser(self, command, sleep):
        browser = f'** MEMINFO in pid 10 [{bench.PACKAGE}] **\n  TOTAL  100  0\n'
        child = f'** MEMINFO in pid 12 [{bench.PACKAGE}:renderer] **\n  TOTAL  0  0\n'
        command.side_effect = [browser + child, browser]
        sample = bench.sample_memory(['adb'], 60)
        self.assertEqual((sample['pssKiB'], sample['attempts'], sample['browserPid']),
                         (100, 2, 10))
        sleep.assert_called_once()
        command.side_effect = [browser + child, browser.replace('pid 10', 'pid 14')]
        with self.assertRaisesRegex(ValueError, 'restarted'):
            bench.sample_memory(['adb'], 60)
        command.side_effect = [browser]
        with self.assertRaisesRegex(ValueError, 'restarted'):
            bench.sample_memory(['adb'], 60, previous_pid=12)
        command.side_effect = [browser + child] * 3
        with self.assertRaisesRegex(ValueError, 'invalid XoBrowser process'):
            bench.sample_memory(['adb'], 60)
        command.side_effect = [child]
        with self.assertRaisesRegex(ValueError, 'Missing or duplicate'):
            bench.sample_memory(['adb'], 60)

    def test_scroll_delay_is_per_request(self):
        for delay in (2500, 0):
            get = Mock(path='/test/', wfile=BytesIO())
            handler = bench.handler('/test/', {}, threading.Event(),
                                    scroll=True, scroll_delay_ms=delay)
            handler.do_GET(get)
            self.assertIn(f'data-delay-ms="{delay}"'.encode(), get.wfile.getvalue())

    def test_articles_preserve_scroll_and_leave_grid_unchanged(self):
        for articles in (True, False):
            get = Mock(path='/test/', wfile=BytesIO())
            request = bench.handler('/test/', {}, threading.Event(), scroll=True, articles=articles)
            request.do_GET(get)
            page = get.wfile.getvalue()
            self.assertIn(b'scrollTo(', page)
            self.assertIn(b'requestAnimationFrame', page)
            self.assertEqual(b'radial-gradient(' in page, articles)

    def test_readiness_requires_navigation_and_layout(self):
        times = {}
        done = threading.Event()
        request = bench.handler('/test/', times, done)

        def report(count=80, ms=35.5, path='/test/ready'):
            body = json.dumps(dict(count=count, navigationMs=ms)).encode()
            post = Mock(path=path, headers={'Content-Length': str(len(body))},
                        rfile=BytesIO(body))
            request.do_POST(post)
            return post

        report().send_error.assert_called_once_with(404)
        get = Mock(path='/test/', wfile=BytesIO())
        request.do_GET(get)
        self.assertIn(b'requestAnimationFrame', get.wfile.getvalue())
        self.assertNotIn(b'scrollTo(', get.wfile.getvalue())
        report(path='/different/ready').send_error.assert_called_once_with(404)
        for count, ms in [(20, 10), (80, -2), (80, float('nan')), (80, True)]:
            report(count, ms).send_error.assert_called_once_with(400)
        self.assertFalse(done.is_set())
        report().send_response.assert_called_once_with(204)
        self.assertTrue(done.is_set())
        self.assertGreaterEqual(times['ready'], times['get'])
        self.assertEqual(times['navigationMs'], 35.5)
