import unittest

from kiwi.tests.check_relro import verify


class RelroTest(unittest.TestCase):
    REGION = '891c8000-89377000 r--s 00000000 00:04 35697  /dev/ashmem/cr_relro (deleted)'

    def test_shared_read_only_range(self):
        child = '12c00000-12e08000 rw-p 00000000 00:04 812 /dev/ashmem/dalvik-main space\n'
        child += self.REGION.removesuffix(' (deleted)')
        self.assertEqual(verify(self.REGION, [child, self.REGION]), 1724 * 1024)

    def test_rejects_private_writable_missing_and_misaligned_mappings(self):
        for bad in ('', self.REGION + '\n' + self.REGION,
                    self.REGION.replace('r--s', 'r--p'), self.REGION.replace('r--s', 'rw-s'),
                    self.REGION.replace('00000000', '00001000'),
                    self.REGION.replace('35697', '0'), self.REGION.replace('c8000', 'c8001')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify(bad, [bad])

    def test_checks_each_child_and_the_backing_file(self):
        for before, after in [('35697', '36420'), ('00:04', '00:05'),
                              ('891c8000', '891c9000'), ('89377000', '89376000')]:
            with self.subTest(before=before), self.assertRaisesRegex(ValueError, 'Child 2'):
                verify(self.REGION, [self.REGION, self.REGION.replace(before, after)])
        with self.assertRaises(ValueError):
            verify(self.REGION, [])
