from io import BytesIO
import json
import threading
import unittest
from unittest.mock import Mock

from kiwi.tests import run_benchmark as bench


class BenchmarkTest(unittest.TestCase):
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
        report(path='/different/ready').send_error.assert_called_once_with(404)
        for count, ms in [(20, 10), (80, -2), (80, float('nan')), (80, True)]:
            report(count, ms).send_error.assert_called_once_with(400)
        self.assertFalse(done.is_set())
        report().send_response.assert_called_once_with(204)
        self.assertTrue(done.is_set())
        self.assertGreaterEqual(times['ready'], times['get'])
        self.assertEqual(times['navigationMs'], 35.5)
