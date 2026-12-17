from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from kiwi.tests import run_upgrade_probe as probe


class UpgradeTest(unittest.TestCase):
    def test_state_limits_port_and_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            key = '1a' * 12
            path.write_text(json.dumps(dict(key=key, port=43210)))
            self.assertEqual(probe.read_state(path), (key, 43210))
            for invalid in ([], {}, dict(key='x/y', port=43210), dict(key=key, port=0),
                            dict(key=key, port=65536), dict(key=key, port='8080')):
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    probe.read_state(path)

    @patch('subprocess.run')
    def test_background_and_allow_pending_writes(self, run):
        adb = ['adb', '-s', 'emulator-5554']
        probe.settle_writes(adb, 60)
        home, wait = run.call_args_list
        self.assertEqual(home.args[0][:4], [*adb, 'shell'])
        self.assertIn('android.intent.category.HOME', home.args[0])
        self.assertEqual(wait.args[0], [*adb, 'shell', 'sleep', '35'])
        self.assertGreater(wait.kwargs['timeout'], 35)

    def test_verify_cannot_reseed(self):
        results, done = [], threading.Event()
        path = '/kiwi-profile/abcd/check/'
        request = probe.handler(path, results, done)
        old = Mock(path='/kiwi-profile/abcd/seed/')
        request.do_GET(old)
        old.send_error.assert_called_once_with(404)
        visit = Mock(path=path, wfile=BytesIO())
        request.do_GET(visit)
        visit.send_header.assert_any_call('Cache-Control', 'no-store')
        self.assertEqual(visit.wfile.getvalue(), probe.PAGE)

        def report(checks):
            body = json.dumps(checks).encode()
            message = Mock(path=path + 'report', headers={'Content-Length': str(len(body))},
                           rfile=BytesIO(body))
            request.do_POST(message)
            return message

        report([]).send_error.assert_called_once_with(400)
        self.assertFalse(done.is_set())
        report({'IndexedDB': 1, 'Cookie': True})
        self.assertTrue(done.is_set())
        self.assertEqual(results[0], {'Cookie': True, 'Local storage': False, 'IndexedDB': False})
        valid = dict.fromkeys(probe.CHECKS, True)
        report(valid).send_response.assert_called_once_with(204)
        self.assertEqual(results[1], valid)
