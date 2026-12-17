import bz2
import hashlib
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from kiwi import afdo


class SampleProfileTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.src = Path(temp.name)
        directory = self.src / 'chrome/android/profiles'
        directory.mkdir(parents=True)
        self.pin = directory / 'newest.txt'
        self.pin.write_text(afdo.PROFILE + '\n')
        self.dest = directory / 'afdo.prof'

    @patch('urllib.request.urlopen')
    def test_prepare_and_reuse(self, fetch):
        data = b'test profile'
        archive = bz2.compress(data)
        fetch.return_value = BytesIO(archive)
        with patch.object(afdo, 'ARCHIVE_SHA256', hashlib.sha256(archive).hexdigest()), \
                patch.object(afdo, 'SHA256', hashlib.sha256(data).hexdigest()):
            afdo.prepare(self.src, False)
            self.assertEqual(self.dest.read_bytes(), data)
            self.dest.touch()
            before = self.dest.stat().st_mtime_ns
            afdo.prepare(self.src, True)
            afdo.prepare(self.src, False)
            self.assertEqual(self.dest.stat().st_mtime_ns, before)
        fetch.assert_called_once_with(afdo.URL, timeout=120)

    @patch('urllib.request.urlopen')
    def test_corrupt_or_missing_profile(self, fetch):
        with self.assertRaisesRegex(SystemExit, 'without --offline'):
            afdo.prepare(self.src, True)
        fetch.assert_not_called()
        fetch.return_value = BytesIO(b'bad download')
        with self.assertRaisesRegex(SystemExit, 'Download checksum'):
            afdo.prepare(self.src, False)
        self.assertFalse(self.dest.exists())
        self.dest.write_bytes(b'bad cache')
        with self.assertRaisesRegex(SystemExit, 'Cached checksum'):
            afdo.prepare(self.src, True)
        self.assertEqual(self.dest.read_bytes(), b'bad cache')

    @patch('urllib.request.urlopen')
    def test_wrong_chromium_pin(self, fetch):
        self.pin.write_text('something-else.afdo.bz2')
        with self.assertRaisesRegex(SystemExit, 'pin changed'):
            afdo.prepare(self.src, False)
        fetch.assert_not_called()
