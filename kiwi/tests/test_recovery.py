from io import BytesIO
import json
from queue import Queue
import unittest
from unittest.mock import Mock, patch

from kiwi.tests import run_recovery as recovery


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.ready = dict(event='ready', page='one', y=1560, draft=True, session=True)
        self.events = Queue()
        for name in ('ready', 'hidden', 'resumed'):
            self.events.put(dict(self.ready, event=name))

    def test_rejects_incomplete_or_replaced_page(self):
        for change in ({'page': 'two'}, {'event': 'ready'}, {'y': 0}, {'y': 1563},
                       {'session': 1}, {'session': False}, {'draft': False}):
            with self.subTest(change):
                events = Queue()
                events.put({**self.ready, 'event': 'resumed', **change})
                with self.assertRaises(ValueError):
                    recovery.wait_for(events, 'resumed', 1, self.ready)

    def test_rejects_unrelated_or_oversized_posts(self):
        events = Queue()
        handler = recovery.handler('/test/', events)
        for path, data, status in [('/other', self.ready, 404),
                                   ('/test/event', {**self.ready, 'text': 'unrelated'}, 400),
                                   ('/test/event', {**self.ready, 'page': 'x' * 513}, 400),
                                   ('/test/event', {**self.ready, 'y': True}, 400)]:
            body = json.dumps(data).encode()
            request = Mock(path=path, rfile=BytesIO(body),
                           headers={'Content-Length': str(len(body))})
            handler.do_POST(request)
            request.send_error.assert_called_once_with(status)
        self.assertTrue(events.empty())

    @patch.object(recovery, 'sample_memory', return_value={'browserPid': 42})
    @patch.object(recovery.subprocess, 'check_output', return_value='')
    def test_trims_only_after_home_and_checks_same_pid(self, shell, sample):
        result = recovery.check_recovery(['adb'], 'url', self.events, 10)
        self.assertEqual(result['scrollY'], [1560, 1560])
        commands = [call.args[0][2:] for call in shell.call_args_list]
        self.assertEqual(commands[1], ['input', 'keyevent', 'KEYCODE_HOME'])
        self.assertEqual(commands[2], ['am', 'send-trim-memory', recovery.PACKAGE, 'COMPLETE'])
        self.assertIn(recovery.PACKAGE + '/.Main', commands[3])
        self.assertEqual([call.args[2:] for call in sample.call_args_list], [(), (42,), (42,)])

    @patch.object(recovery, 'sample_memory', return_value={'browserPid': 42})
    @patch.object(recovery.subprocess, 'check_output',
                  side_effect=['', '', 'Error: unable to trim memory', ''])
    def test_failed_trim_restores_app_and_fails_test(self, shell, sample):
        with self.assertRaisesRegex(ValueError, 'unable to trim'):
            recovery.check_recovery(['adb'], 'url', self.events, 10)
        self.assertIn(recovery.PACKAGE + '/.Main', shell.call_args.args[0])
        sample.assert_called_once()
