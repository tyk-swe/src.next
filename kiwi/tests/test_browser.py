from io import BytesIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from kiwi.tests import run_browser


class BrowserReportTest(unittest.TestCase):
    def test_webrtc_fixture_is_opt_in(self):
        for enabled in (False, True):
            server = run_browser.handler('/test/', [], None, webrtc=enabled)
            page = Mock(path='/test/', wfile=BytesIO())
            server.do_GET(page)
            tag = page.wfile.getvalue().split(b'<html ', 1)[1].split(b'>', 1)[0]
            self.assertEqual(b'data-verify-webrtc' in tag.split(), enabled)
            module = Mock(path='/test/webrtc.js', wfile=BytesIO())
            server.do_GET(module)
            if enabled:
                module.send_response.assert_called_once_with(200)
                self.assertIn(b'export async function checkWebRtc', module.wfile.getvalue())
            else:
                module.send_error.assert_called_once_with(404)

    def test_video_fixtures(self):
        server = run_browser.handler('/test/', [], None, media=True)
        for codec in ('vp8', 'vp9'):
            request = Mock(path=f'/test/green-{codec}.webm', wfile=BytesIO())
            server.do_GET(request)
            request.send_response.assert_called_once_with(200)
            request.send_header.assert_any_call('Content-Type', 'video/webm')
            stream = request.wfile.getvalue()
            self.assertTrue(stream.startswith(bytes.fromhex('1a45dfa3')))
            self.assertIn(f'V_{codec.upper()}'.encode(), stream)

    def test_480p_seek_fixtures_only_when_requested(self):
        for enabled in (False, True):
            server = run_browser.handler('/test/', [], None, seek=enabled)
            page = Mock(path='/test/', wfile=BytesIO())
            server.do_GET(page)
            tag = page.wfile.getvalue().split(b'<html ', 1)[1].split(b'>', 1)[0]
            self.assertEqual(b'data-verify-seek' in tag.split(), enabled)
            for ext, marker in (('mp4', b'avc1'), ('webm', b'V_VP9')):
                item = Mock(path='/test/seek-480p.' + ext, wfile=BytesIO())
                server.do_GET(item)
                if not enabled:
                    item.send_error.assert_called_once_with(404)
                    continue
                item.send_response.assert_called_once_with(200)
                item.send_header.assert_any_call('Content-Type', 'video/' + ext)
                self.assertIn(marker, item.wfile.getvalue())

    def test_blocker_reports_must_match_actual_server_requests(self):
        def report(mode, paths):
            reports = []
            server = run_browser.handler('/test/', reports, Mock(), blocker=mode)
            for path in paths:
                request = Mock(path='/test/' + path, wfile=BytesIO())
                server.do_GET(request)
                if path == 'hop':
                    request.send_response.assert_called_once_with(302)
                    request.send_header.assert_any_call('Location', '/test/fingerprint.js?trial=2')
                else:
                    request.send_response.assert_called_once_with(200)
                    self.assertIn(b'xoProbe', request.wfile.getvalue())
            checks = dict.fromkeys(run_browser.CHECKS | run_browser.FILTER_CHECKS, True)
            data = json.dumps({'checks': checks, 'userAgent': 'test'}).encode()
            post = Mock(path='/test/report', headers={'Content-Length': len(data)},
                        rfile=BytesIO(data))
            server.do_POST(post)
            post.send_response.assert_called_once_with(204)
            return reports[0]['checks']['Filter network requests']

        blocked = ['app.js?trial=1', 'hop']
        allowed = blocked + ['fingerprint.js?trial=1', 'fingerprint.js?trial=2']
        self.assertTrue(report('on', blocked))
        self.assertTrue(report('off', allowed))
        self.assertFalse(report('off', blocked))
        self.assertFalse(report('on', allowed))
        self.assertFalse(report('on', ['app.js?trial=1']))
        self.assertFalse(report('on', []))
        self.assertFalse(report('off', allowed[:-1]))

    def test_filter_probe_is_opt_in(self):
        default = run_browser.handler('/test/', [], None)
        request = Mock(path='/test/hop')
        default.do_GET(request)
        request.send_error.assert_called_once_with(404)
        with self.assertRaisesRegex(ValueError, 'blocker'):
            run_browser.handler('/test/', [], None, blocker='invalid')

    def test_platform_module_is_opt_in(self):
        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                server = run_browser.handler('/test/', [], None, platform=enabled)
                page = Mock(path='/test/', wfile=BytesIO())
                server.do_GET(page)
                html_tag = page.wfile.getvalue().split(b'<html ', 1)[1].split(b'>', 1)[0]
                self.assertEqual(b'data-verify-platform' in html_tag.split(), enabled)
                module = Mock(path='/test/platform.js', wfile=BytesIO())
                server.do_GET(module)
                if enabled:
                    module.send_response.assert_called_once_with(200)
                    for name in run_browser.PLATFORM_CHECKS:
                        self.assertIn(name.encode(), module.wfile.getvalue())
                else:
                    module.send_error.assert_called_once_with(404)

    def test_slow_emulator_page_keeps_all_checks(self):
        def page(timeout):
            server = run_browser.handler('/test/', [], None, media=True,
                                         navigation=True, check_timeout=timeout)
            request = Mock(path='/test/', wfile=BytesIO())
            server.do_GET(request)
            request.send_response.assert_called_once_with(200)
            return request.wfile.getvalue()

        default = page(None)
        configured = page(240)
        self.assertIn(b'data-check-timeout-ms="240000"', configured)
        self.assertEqual(configured.replace(b'data-check-timeout-ms="240000" ', b''), default)
        html_tag = configured.split(b'<html ', 1)[1].split(b'>', 1)[0]
        for feature in (b'media', b'navigation'):
            self.assertIn(b'data-verify-' + feature, html_tag.split())
        for invalid in (0, -1, 86401):
            with self.assertRaisesRegex(ValueError, 'timeout'):
                page(invalid)

    @patch('subprocess.check_output')
    def test_device_details(self, check_output):
        check_output.return_value = (
            '7.1.1\n25\nPackages:\n    versionName=145.0.7632.161\n'
            '    versionCode=763216100 minSdk=24 targetSdk=36\n'
            '    primaryCpuAbi=armeabi-v7a\n    secondaryCpuAbi=null\n')
        self.assertEqual(run_browser.device_info(['adb']), {
            'androidRelease': '7.1.1', 'androidApi': 25, 'package': run_browser.PACKAGE,
            'versionName': '145.0.7632.161', 'versionCode': 763216100,
            'primaryCpuAbi': 'armeabi-v7a'})

    @patch('subprocess.check_output')
    def test_missing_browser(self, check_output):
        check_output.return_value = '7.0\n24\nUnable to find package\n'
        with self.assertRaisesRegex(SystemExit, 'installed XoBrowser'):
            run_browser.device_info(['adb'])

    @patch('subprocess.run')
    def test_download_only_removes_an_exact_match(self, run):
        filename = 'xobrowser-download-test.txt'
        run.side_effect = [
            SimpleNamespace(returncode=0, stdout=b'incomplete'),
            SimpleNamespace(returncode=1, stdout=b''),
            SimpleNamespace(returncode=0, stdout=filename.encode() + b'\n'),
            SimpleNamespace(returncode=0),
        ]
        with patch('time.sleep'), patch('builtins.print'):
            directory = run_browser.check_download(['adb'], filename, 10)
        self.assertEqual(directory, '/sdcard/Download')
        operations = [call.args[0][2] for call in run.call_args_list]
        self.assertEqual(operations, ['cat', 'cat', 'cat', 'rm'])
        self.assertEqual(run.call_args.args[0][-1], '/sdcard/Download/' + filename)

    @patch('subprocess.run')
    def test_download_in_app_directory(self, run):
        filename = 'xobrowser-private-test.txt'
        run.side_effect = [
            SimpleNamespace(returncode=1, stdout=b''),
            SimpleNamespace(returncode=0, stdout=filename.encode() + b'\n'),
            SimpleNamespace(returncode=0),
        ]
        with patch('builtins.print'):
            directory = run_browser.check_download(['adb'], filename, 10)
        self.assertEqual(directory, f'/sdcard/Android/data/{run_browser.PACKAGE}/files/Download')
        self.assertEqual(run.call_args.args[0], ['adb', 'shell', 'rm', f'{directory}/{filename}'])
