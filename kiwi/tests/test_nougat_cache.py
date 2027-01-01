"""Exercise the Android 7.1 cache marker repair against private test directories."""

import errno
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('c++'),
                     'Requires Linux directory xattrs and a C++ compiler')
class CacheMarkersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.probe = Path(tmp.name) / 'cache-probe'
        # Pass the root by descriptor, exactly as the browser does.
        source = '''
#include "base/android/nougat_cache_dirs.h"
#include <cstdlib>
int main(int argc, const char** argv) {
  if (argc != 2) return 1;
  base::android::internal::RepairNougatCacheInodes(std::atoi(argv[1]));
}
'''
        subprocess.run(['c++', '-std=c++20', '-I', ROOT, '-x', 'c++', '-o', cls.probe, '-'],
                       input=source, text=True, check=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.profile = self.directory / 'app_chrome'
        self.profile.mkdir()
        (self.profile / 'sentinel').write_bytes(b'profile')
        for name in ('cache', 'code_cache', 'shared_prefs'):
            (self.directory / name).mkdir()
        try:
            os.setxattr(self.directory, 'user.inode_cache', self.inode('shared_prefs'))
        except OSError as error:
            if error.errno in (errno.ENOTSUP, errno.EPERM):
                self.skipTest('user xattrs unavailable on the temporary filesystem')
            raise

    def inode(self, name):
        return struct.pack('=Q', (self.directory / name).stat().st_ino)

    def repair(self):
        fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            subprocess.run([self.probe, str(fd)], pass_fds=(fd,), check=True)
        finally:
            os.close(fd)
        self.assertEqual((self.profile / 'sentinel').read_bytes(), b'profile')

    def test_stale_cache_and_code_cache_are_rebound_to_real_directories(self):
        os.setxattr(self.directory, 'user.inode_code_cache', self.inode('app_chrome'))
        os.setxattr(self.directory, 'user.other', b'keep')
        for _ in range(2):
            self.repair()
            for name in ('cache', 'code_cache'):
                self.assertEqual(os.getxattr(self.directory, 'user.inode_' + name),
                                 self.inode(name))
            self.assertEqual(os.getxattr(self.directory, 'user.other'), b'keep')

    def test_missing_and_malformed_metadata_are_not_replaced(self):
        self.repair()
        self.assertNotIn('user.inode_code_cache', os.listxattr(self.directory))
        for value in (b'', b'partial', b'longer than eight bytes'):
            os.setxattr(self.directory, 'user.inode_code_cache', value)
            self.repair()
            self.assertEqual(os.getxattr(self.directory, 'user.inode_code_cache'), value)

    def test_rejects_link_missing_or_nondirectory_cache_independently(self):
        cache = self.directory / 'cache'
        cache.rmdir()
        previous = self.inode('shared_prefs')
        os.setxattr(self.directory, 'user.inode_code_cache', self.inode('app_chrome'))
        self.repair()
        self.assertEqual(os.getxattr(self.directory, 'user.inode_cache'), previous)
        self.assertEqual(os.getxattr(self.directory, 'user.inode_code_cache'),
                         self.inode('code_cache'))
        cache.symlink_to(self.profile, target_is_directory=True)
        self.repair()
        self.assertEqual(os.getxattr(self.directory, 'user.inode_cache'), previous)
        cache.unlink()
        cache.touch()
        self.repair()
        self.assertEqual(os.getxattr(self.directory, 'user.inode_cache'), previous)
