from io import BytesIO
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from kiwi.tests import run_browser


class BrowserReportTest(unittest.TestCase):
    def test_disabled_extensions_check(self):
        with self.assertRaisesRegex(ValueError, 'one extension test mode'):
            run_browser.handler('/test/', [], None, extensions=True, no_extensions=True)
        server = run_browser.handler('/test/', [], None, no_extensions=True)
        page = Mock(path='/test/', wfile=BytesIO())
        server.do_GET(page)
        html = page.wfile.getvalue()
        self.assertIn(b'data-no-extensions', html.split(b'<html ', 1)[1].split(b'>', 1)[0])
        self.assertIn(b'No MV2 activity', html)
        self.assertIn(b'No MV3 activity', html)
        icon = Mock(path='/test/xobrowser.svg', wfile=BytesIO())
        server.do_GET(icon)
        self.assertIn(b'<title id="title">XoBrowser</title>', icon.wfile.getvalue())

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
            server = run_browser.handler('/test/', [], None, extensions=True, media=True,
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
        for feature in (b'extensions', b'media', b'navigation'):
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
        filename = 'kiwi-download-test.txt'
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
        filename = 'kiwi-private-test.txt'
        run.side_effect = [
            SimpleNamespace(returncode=1, stdout=b''),
            SimpleNamespace(returncode=0, stdout=filename.encode() + b'\n'),
            SimpleNamespace(returncode=0),
        ]
        with patch('builtins.print'):
            directory = run_browser.check_download(['adb'], filename, 10)
        self.assertEqual(directory, f'/sdcard/Android/data/{run_browser.PACKAGE}/files/Download')
        self.assertEqual(run.call_args.args[0], ['adb', 'shell', 'rm', f'{directory}/{filename}'])
