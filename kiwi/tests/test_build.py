import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from kiwi import build


def git(repo, *args):
    return subprocess.check_output(
        ['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
         '-c', 'commit.gpgsign=false', *args], cwd=repo, text=True).strip()


class ProfileTest(unittest.TestCase):
    def test_branding_assets(self):
        args = build.PROFILE.read_text()
        self.assertIn('xobrowser_branding = true', args)
        managed = (build.ROOT / 'kiwi/overlay.list').read_text().splitlines()
        launcher = 'chrome/android/java/res_chromium_base'
        styles = 'components/browser_ui/styles/android/java/res_chromium'
        for density, side in [('mdpi', 48), ('hdpi', 72), ('xhdpi', 96),
                              ('xxhdpi', 144), ('xxxhdpi', 192)]:
            icon = f'{launcher}/mipmap-{density}/app_icon.png'
            logo = f'{styles}/drawable-{density}/fre_product_logo.png'
            for path in (icon, logo, f'{styles}/drawable-{density}/product_logo_name.png'):
                self.assertIn(path, managed)
            data = (build.ROOT / icon).read_bytes()
            self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack_from('>II', data, 16), (side, side))
            self.assertEqual(data, (build.ROOT / logo).read_bytes())
        labels = ET.parse(build.ROOT / launcher / 'values/channel_constants.xml')
        for item in labels.findall('string'):
            self.assertIn('XoBrowser', item.text)

    def test_nougat_starting_window(self):
        resources = build.ROOT / 'chrome/android/java/res'
        styles = ET.parse(resources / 'values/styles.xml')
        for name in ('Theme.Chromium.WithWindowAnimation',
                     'Base.Theme.Chromium.Activity.Fullscreen', 'Base.Theme.Chromium.Settings'):
            style = styles.find(f".//style[@name='{name}']")
            self.assertEqual(style.find("item[@name='android:navigationBarColor']").text,
                             '@android:color/black')
        for item in ('android:windowLightNavigationBar', 'android:navigationBarDividerColor'):
            self.assertIsNone(styles.find(f".//item[@name='{item}']"))
        activity = styles.find(".//style[@name='Base.Theme.Chromium.TabbedMode']")
        self.assertEqual(activity.find("item[@name='android:windowBackground']").text,
                         '@drawable/xobrowser_launch_background')
        android = '{http://schemas.android.com/apk/res/android}'
        background = ET.parse(resources / 'drawable/xobrowser_launch_background.xml')
        layers = background.findall('item')
        self.assertEqual([layer.get(android + 'drawable') for layer in layers],
                         ['@color/window_background_color', '@drawable/xobrowser_welcome'])
        self.assertEqual(layers[1].get(android + 'gravity'), 'center')

    def test_version_pin(self):
        self.assertRegex(build.version(), r'^[a-f0-9]{40}$')
        version = (build.ROOT / 'chrome/VERSION').read_text()
        self.assertEqual(version, (build.ROOT / 'KIWI_VERSION').read_text())
        self.assertIn('MAJOR=145\n', version)

    def test_download_sharing_roots(self):
        # Both destinations selected by PathUtils on API 24 must produce
        # content URIs. Never expose the entire app files directory.
        resource = 'chrome/android/java/res_template/xml/file_paths.xml'
        self.assertIn(resource, (build.ROOT / 'kiwi/overlay.list').read_text().splitlines())
        paths = ET.parse(build.ROOT / resource).getroot()
        external = [(node.tag, node.get('name'), node.get('path'))
                    for node in paths if node.tag.startswith('external')]
        self.assertCountEqual(external, [
            ('external-path', 'downloads', 'Download/'),
            ('external-files-path', 'private_downloads', 'Download/'),
        ])
        self.assertIsNone(paths.find('root-path'))

    def test_armv7_nougat(self):
        args = dict(re.findall(r'^(\w+) = (.*)$', build.PROFILE.read_text(), re.M))
        expected = dict(target_os='"android"', target_cpu='"arm"', arm_version='7',
                        xobrowser_cortex_a7='true',
                        default_min_sdk_version='24', default_target_sdk_version='"26"',
                        chrome_public_manifest_package='"com.xobrowser.browser"',
                        android_ndk_api_level='24',
                        is_debug='false', is_java_debug='false', debuggable_apks='false',
                        dcheck_always_on='false',
                        generate_about_credits='true', disable_fieldtrial_testing_config='true',
                        is_desktop_android='false', use_unofficial_version_number='false',
                        proprietary_codecs='true', ffmpeg_branding='"Chrome"',
                        enable_ffmpeg_video_decoders='true')
        for key, value in expected.items():
            self.assertEqual(args.get(key), value, key)

    def test_renderer_requires_a7_features_on_one_function(self):
        attrs = ('attributes #0 = { "target-cpu"="cortex-a7" '
                 '"target-features"="+armv7-a,+thumb-mode,+neon,+vfp4,+hwdiv,+hwdiv-arm" }')
        build.check_a7_attributes(attrs, 'paint')
        generic = attrs.replace('cortex-a7', 'generic')
        for invalid in ('', generic, attrs.replace('+neon', '-neon'),
                        attrs.replace('+hwdiv-arm', '-hwdiv-arm'),
                        attrs.replace('+vfp4', '-vfp4') + '\n' + generic):
            with self.subTest(ir=invalid), self.assertRaisesRegex(SystemExit, 'paint'):
                build.check_a7_attributes(invalid, 'paint')

    def test_optimized_apk(self):
        args = dict(re.findall(r'^(\w+) = (.*)$', build.PROFILE.read_text(), re.M))
        for key in ('use_thin_lto', 'thin_lto_enable_optimizations', 'clang_use_default_sample_profile',
                    'enable_resource_allowlist_generation',
                    'optimize_chrome_public_apk_resources',
                    'use_sized_deallocation', 'use_relative_vtables_abi',
                    'v8_force_optimize_speed',
                    'exclude_unwind_tables', 'init_stack_vars', 'init_stack_vars_zero'):
            self.assertEqual(args[key], 'true', key)
        self.assertEqual(args['safe_browsing_mode'], '2')
        for key in ('enable_java_asserts', 'use_v8_context_snapshot', 'sample_profile_is_accurate',
                    'enable_backup_ref_ptr_support', 'use_raw_ptr_backup_ref_impl'):
            self.assertEqual(args[key], 'false', key)
        self.assertEqual(args['chrome_orderfile_path'],
                         '"//chrome/android/orderfiles/arm/orderfile.arm.out"')
        code = int(args['android_override_version_code'].strip('"'))
        self.assertGreater(code, 0)
        self.assertEqual(code % 10, 0)

    def test_build_output_directory(self):
        self.assertEqual(build.output_path('XoBrowser'), Path('out/XoBrowser'))
        self.assertEqual(build.output_path('Tune'), Path('out/Tune'))
        for invalid in ('', '..', '.', 'test/build', '/tmp', '../tmp'):
            with self.assertRaisesRegex(SystemExit, 'output directory'):
                build.output_path(invalid)

    def test_qualified_android_theme_attributes(self):
        theme = build.ROOT / 'components/browser_ui/theme/android'
        rules = (theme / 'BUILD.gn').read_text()
        required = {
            'android:forceDarkAllowed': 29,
            'android:windowSplashScreenBackground': 31,
            'android:windowOptOutEdgeToEdgeEnforcement': 35,
        }
        seen = set()
        for template in (theme / 'templates/res').glob('values*/themes.xml'):
            self.assertIn(f'"{template.relative_to(theme)}"', rules)
            match = re.search(r'-v(\d+)$', template.parent.name)
            sdk = int(match[1]) if match else 24
            for item in ET.parse(template).iter('item'):
                name = item.get('name')
                if name in required:
                    self.assertGreaterEqual(sdk, required[name], name)
                    if sdk == required[name]:
                        seen.add(name)
        self.assertEqual(seen, set(required))

    def test_software_decoders(self):
        directory = (build.ROOT / 'third_party/ffmpeg/chromium/config/Chrome'
                     / 'android/arm-neon')
        flags = (directory / 'config_components.h').read_text().splitlines()
        for codec in ('aac', 'h264'):
            for kind in ('decoder', 'parser'):
                key = f'CONFIG_{codec.upper()}_{kind.upper()}'
                self.assertIn(f'#define {key} 1', flags)
                name = 'codec_list.c' if kind == 'decoder' else 'parser_list.c'
                table = (directory / 'libavcodec' / name).read_text()
                self.assertIn(f'&ff_{codec}_{kind},', table)

    def test_inventory(self):
        paths = (build.ROOT / 'kiwi/overlay.list').read_text().splitlines()
        self.assertEqual(paths, sorted(set(paths)))
        for name in paths:
            self.assertEqual((build.ROOT / name).resolve(), build.ROOT / name)
            self.assertTrue((build.ROOT / name).is_file(), name)


class OverlayTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.root = self.work / 'kiwi-fork'
        self.src = self.work / 'src'
        self.src.mkdir()
        (self.root / 'kiwi').mkdir(parents=True)
        self.inventory = self.root / 'kiwi/overlay.list'
        self.inventory.write_text('a\nb\n')
        git(self.src, 'init', '-q')
        for name in ('a', 'b'):
            (self.src / name).write_text('original')
            (self.root / name).write_text('kiwi')
        git(self.src, 'add', '.')
        git(self.src, 'commit', '-qm', 'upstream')
        self.rev = git(self.src, 'rev-parse', 'HEAD')

    def apply(self):
        build.apply(self.work, self.rev, self.root)

    def test_rerun_and_update(self):
        self.apply()
        file = self.src / 'a'
        self.assertEqual(file.read_text(), 'kiwi')
        os.utime(file, (1, 1))
        self.apply()
        self.assertEqual(file.stat().st_mtime, 1)
        (self.root / 'a').write_text('revision 2')
        self.apply()
        self.assertEqual(file.read_text(), 'revision 2')

    def test_preflight_protects_local_edits(self):
        (self.src / 'b').write_text('work in progress')
        with self.assertRaisesRegex(SystemExit, 'Refusing to overwrite'):
            self.apply()
        self.assertEqual((self.src / 'a').read_text(), 'original')
        self.assertEqual((self.src / 'b').read_text(), 'work in progress')

    def test_restore_managed_sources(self):
        self.inventory.write_text('a\nb\nlogo\n')
        (self.root / 'logo').write_bytes(b'old icon')
        self.apply()
        self.inventory.write_text('a\n')
        (self.root / 'kiwi/retired.list').write_text('b\nlogo\n')
        self.apply()
        self.assertEqual((self.src / 'b').read_text(), 'original')
        self.assertFalse((self.src / 'logo').exists())
        (self.src / 'logo').write_text('unmanaged')
        self.apply()
        self.assertEqual((self.src / 'logo').read_text(), 'unmanaged')

    def test_retiring_edited_file_is_atomic(self):
        self.apply()
        self.inventory.write_text('a\n')
        (self.root / 'kiwi/retired.list').write_text('b\n')
        (self.root / 'a').write_text('updated')
        (self.src / 'b').write_text('mine')
        with self.assertRaisesRegex(SystemExit, 'Refusing to overwrite'):
            self.apply()
        self.assertEqual((self.src / 'a').read_text(), 'kiwi')
        self.assertEqual((self.src / 'b').read_text(), 'mine')

    def test_wrong_revision(self):
        self.rev = '0' * 40
        with self.assertRaisesRegex(SystemExit, 'Use Chromium'):
            self.apply()

    def test_escape_and_symlink(self):
        for entry in ('../a', 'a/../b', '/absolute', 'a/.git/config'):
            self.inventory.write_text(entry + '\n')
            with self.assertRaisesRegex(SystemExit, 'Invalid path'):
                self.apply()
        self.inventory.write_text('a\n')
        (self.src / 'a').unlink()
        (self.src / 'a').symlink_to(self.src / 'b')
        with self.assertRaisesRegex(SystemExit, 'Symlink'):
            self.apply()

    def test_new_source_does_not_clobber_untracked_file(self):
        self.inventory.write_text('new\n')
        (self.root / 'new').write_bytes(b'kiwi\x00')
        (self.src / 'new').write_text('mine')
        with self.assertRaisesRegex(SystemExit, 'Refusing to overwrite'):
            self.apply()
        (self.src / 'new').unlink()
        self.apply()
        self.assertEqual((self.src / 'new').read_bytes(), b'kiwi\x00')

    def test_nested_dependency(self):
        dep = self.src / 'dep'
        dep.mkdir()
        git(dep, 'init', '-q')
        (dep / 'file').write_text('upstream')
        git(dep, 'add', 'file')
        git(dep, 'commit', '-qm', 'pinned')
        sha = git(dep, 'rev-parse', 'HEAD')
        git(self.src, 'update-index', '--add', '--cacheinfo', f'160000,{sha},dep')
        git(self.src, 'commit', '-qm', 'add a gitlink')
        self.rev = git(self.src, 'rev-parse', 'HEAD')
        self.inventory.write_text('dep/file\n')
        (self.root / 'dep').mkdir()
        (self.root / 'dep/file').write_text('modified')
        self.apply()
        self.assertEqual((dep / 'file').read_text(), 'modified')
        git(dep, 'commit', '-qam', 'other version')
        with self.assertRaisesRegex(SystemExit, 'Unsynced dependency'):
            self.apply()
