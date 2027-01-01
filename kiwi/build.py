#!/usr/bin/env python3
"""Build XoBrowser on a pinned, separate Chromium Android checkout."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

if __package__:
    from . import afdo, desugar, verify_apk
else:
    import afdo
    import desugar
    import verify_apk

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / '.build/production_build_reference/args.gn'
CHROMIUM = 'https://chromium.googlesource.com/chromium/src.git'
DEPOT = 'https://chromium.googlesource.com/chromium/tools/depot_tools.git'
DEPOT_REV = '6c365a2e3ff5e78c24a658d46fd88f355773c0e3'
CLIENT = """solutions = [{
    'name': 'src',
    'url': '%s',
    'managed': False,
    'custom_vars': {
        'checkout_configuration': 'small',
        'checkout_instrumented_libraries': False,
        'checkout_js_coverage_modules': False,
        'checkout_press_benchmarks': False,
        'skip_wpr_archives_download': True,
    },
}]
target_os = ['android']
""" % CHROMIUM


def run(cwd, *command):
    print('+', *command, flush=True)
    subprocess.run(command, cwd=cwd, check=True)


def git(cwd, *args):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True).strip()


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def version():
    values = dict(line.split('=', 1) for line in
                  (ROOT / 'CHROMIUM_VERSION').read_text().splitlines())
    upstream = ''.join(f'{key}={values["CHROMIUM_" + key]}\n'
                       for key in ('MAJOR', 'MINOR', 'BUILD', 'PATCH'))
    require(upstream == (ROOT / 'chrome/VERSION').read_text(),
            'CHROMIUM_VERSION disagrees with chrome/VERSION')
    return values['CHROMIUM_REVISION']


def checkout(path, url, revision):
    if not path.exists():
        path.mkdir()
        run(path, 'git', 'init', '-q')
        run(path, 'git', 'remote', 'add', 'origin', url)
    require((path / '.git').is_dir(), f'{path} is not a dedicated Git checkout')
    head = subprocess.run(['git', 'rev-parse', '--verify', '--quiet', 'HEAD'],
                          cwd=path, stdout=subprocess.PIPE, text=True)
    if head.returncode:
        require(git(path, 'remote', 'get-url', 'origin') == url,
                f'Unexpected remote in {path}')
        run(path, 'git', 'fetch', '--depth=1', '--no-tags', 'origin', revision)
        run(path, 'git', 'checkout', '--detach', 'FETCH_HEAD')
    require(git(path, 'rev-parse', 'HEAD') == revision,
            f'{path} must be at {revision}. Use a new work directory.')


def fetch(work, revision, jobs):
    config = work / '.gclient'
    if config.exists():
        require(config.read_text() == CLIENT,
                'Use a dedicated work directory or --offline with a synced checkout.')
    else:
        config.write_text(CLIENT)
    checkout(work / 'depot_tools', DEPOT, DEPOT_REV)
    run(work, work / 'depot_tools/ensure_bootstrap')
    checkout(work / 'src', CHROMIUM, revision)
    run(work, 'gclient', 'sync', '--no-history', '--no-bootstrap', '--nohooks',
        '-j', str(min(jobs, 12)))
    run(work, 'gclient', 'runhooks')


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def apply(work, revision, root=ROOT):
    """Preflight the entire overlay before writing any managed source file."""
    src = work / 'src'
    require(git(src, 'rev-parse', 'HEAD') == revision,
            f'Use Chromium at {revision}')
    paths = (root / 'kiwi/overlay.list').read_text().splitlines()
    require(paths and paths == sorted(set(paths)), 'Sort and deduplicate overlay.list')
    # Reuse the Kiwi checkout state so an in-place rebuild also drops its old
    # extension patches. Never retire a file that this checkout did not manage.
    state_file = work / '.kiwi-overlay.json'
    previous = json.loads(state_file.read_text()) if state_file.exists() else {}
    retired_file = root / 'kiwi/retired.list'
    retired = retired_file.read_text().splitlines() if retired_file.exists() else []
    require(retired == sorted(set(retired)) and not set(retired).intersection(paths),
            'Retired paths must be sorted, unique and absent from overlay.list')
    restore = sorted(set(retired).intersection(previous))
    for name in paths + restore:
        require(name and not name.startswith(('.', '/')) and
                all(part not in ('', '.', '..', '.git') for part in name.split('/')),
                f'Invalid path in source list: {name!r}')
        require((src / name).resolve() == src / name, f'Symlink in checkout: {name}')
    for name in paths:
        require((root / name).is_file() and (root / name).resolve() == root / name,
                f'Missing source or symlink: {name}')
    original = {}
    # DEPS repositories such as libsync are gitlinks in Chromium. Check
    # their pinned commits before comparing their files to the overlay.
    groups = {}
    for name in paths + restore:
        repo = (src / name).parent
        while repo != src and not (repo / '.git').exists():
            repo = repo.parent
        groups.setdefault(repo, []).append(str((src / name).relative_to(repo)))
    for repo, files in groups.items():
        ref = revision
        if repo != src:
            ref = git(src, 'rev-parse', f'{revision}:{repo.relative_to(src)}')
            require(git(repo, 'rev-parse', 'HEAD') == ref,
                    f'Unsynced dependency at {repo}. Run gclient sync.')
        for row in git(repo, 'ls-tree', '-r', ref, '--', *files).splitlines():
            meta, name = row.split('\t')
            original[str((repo / name).relative_to(src))] = (repo, meta.split()[2])

    pending = []
    state = {}
    resets = {}
    for name in restore:
        file = src / name
        current = blob(file.read_bytes()) if file.is_file() else None
        repo, oid = original.get(name, (None, None))
        if current == oid:
            continue
        require(current == previous[name], f'Refusing to overwrite local changes in {file}')
        resets[name] = (subprocess.check_output(['git', 'cat-file', 'blob', oid], cwd=repo)
                        if oid else None)

    for name in paths:
        file = src / name
        state[name] = blob((root / name).read_bytes())
        current = blob(file.read_bytes()) if file.is_file() else None
        if current == state[name]:
            continue
        allowed = current == original.get(name, (None, None))[1] or (
            name in previous and current == previous[name])
        require(allowed, f'Refusing to overwrite local changes in {file}')
        pending.append(name)

    for name, data in resets.items():
        if data is None:
            (src / name).unlink()
        else:
            (src / name).write_bytes(data)
    for name in pending:
        dest = src / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, dest)
    state_file.write_text(json.dumps(state, sort_keys=True, indent=2) + '\n')
    print(f'Updated {len(pending)} of {len(paths)} XoBrowser files. '
          f'Restored {len(resets)} retired overrides.')


def output_path(name):
    require(name not in ('', '.', '..') and Path(name).name == name,
            'Choose a single output directory name under src/out.')
    return Path('out') / name


def check_a7_attributes(ir, name):
    """Check the CPU and ISA on the same function in a ThinLTO object."""
    required = {'+armv7-a', '+thumb-mode', '+neon', '+vfp4', '+hwdiv', '+hwdiv-arm'}
    for line in ir.splitlines():
        if not line.startswith('attributes ') or '"target-cpu"="cortex-a7"' not in line:
            continue
        features = re.search(r'"target-features"="([^"]+)"', line)
        if features and required.issubset(features[1].split(',')):
            return
    raise SystemExit(f'{name} is missing Cortex-A7 rendering features')


def check_a7_objects(src, out):
    # The manifest only identifies the ABI. Check actual code generation as
    # well, including the input bridge, tab preview and video paths.
    objects = (
        'base/base/sys_info',
        'cc/cc/layer_tree_settings',
        'cc/paint/paint/draw_looper',
        'chrome/browser/browser/tab_content_manager',
        'chrome/browser/thumbnail/cc/cc/jpeg_thumbnail_helper',
        'components/viz/service/service/display_utils',
        'content/renderer/renderer/render_thread_impl',
        'media/filters/filters/ffmpeg_video_decoder',
        'services/network/network_service/network_context',
        'services/network/xobrowser_matcher/matcher',
        'skia/skia/SkBmpBaseCodec',
        'skia/skia_core_and_effects/SkBitmap',
        'third_party/blink/renderer/core/core/absolute_utils',
        'third_party/blink/renderer/platform/platform/bitmap_image',
        'third_party/blink/renderer/platform/platform/layer_tree_settings',
        'third_party/blink/renderer/platform/loader/loader/resource_fetcher',
        'third_party/blink/renderer/platform/scheduler/scheduler/main_thread_scheduler_impl',
        'third_party/harfbuzz-ng/harfbuzz-ng/hb-shape',
        'ui/android/android/event_forwarder',
        'v8/v8_base_without_compiler/api',
    )
    clang = src / 'third_party/llvm-build/Release+Asserts/bin/clang'
    for name in objects:
        command = [
            clang, '-Werror=override-module', '-S', '-x', 'ir', '-emit-llvm',
            '-target', 'thumbv7-unknown-linux-android24', '-mthumb',
            out / 'obj' / f'{name}.o', '-o', '-',
        ]
        # Large translation units can emit hundreds of megabytes of IR. Only
        # retain function attributes and still check Clang's final exit status.
        with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
            attrs = b''.join(line for line in process.stdout
                             if line.startswith(b'attributes ') and b'"target-cpu"' in line)
            if process.wait() != 0:
                raise SystemExit(f'Could not read target attributes for {name}')
        check_a7_attributes(attrs.decode('utf-8'), name)
    print(f'Checked Cortex-A7 code generation in {len(objects)} native objects.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Dedicated parent of Chromium src/')
    parser.add_argument('-j', '--jobs', type=int, default=min(os.cpu_count() or 1, 16))
    parser.add_argument('--out', default='XoBrowser', help='GN output directory name under src/out')
    parser.add_argument('--offline', action='store_true',
                        help='Use an already synced checkout and local depot_tools')
    parser.add_argument('--apply-only', action='store_true',
                        help='Only apply to the pinned checkout, without fetching or building')
    parser.add_argument('--gen-only', action='store_true', help='Stop after GN generation')
    args = parser.parse_args()
    build_dir = output_path(args.out)
    work = args.work.expanduser().resolve()
    require(work != ROOT and ROOT not in work.parents and work / 'src' != ROOT,
            'Choose a separate build directory outside the XoBrowser repository.')
    require(args.jobs > 0, 'Job count must be positive')
    work.mkdir(parents=True, exist_ok=True)
    tools = work / 'depot_tools'
    os.environ.update(PATH=f"{tools}{os.pathsep}{os.environ['PATH']}",
                      DEPOT_TOOLS_DIR=str(tools), DEPOT_TOOLS_UPDATE='0')
    revision = version()
    if not (args.offline or args.apply_only):
        fetch(work, revision, args.jobs)
    apply(work, revision)
    if args.apply_only:
        return
    src = work / 'src'
    afdo.prepare(src, args.offline)
    desugar.prepare(src, args.offline)
    out = src / build_dir
    out.mkdir(parents=True, exist_ok=True)
    profile = out / 'args.gn'
    if not profile.exists() or profile.read_bytes() != PROFILE.read_bytes():
        shutil.copyfile(PROFILE, profile)
    run(src, 'gn', 'gen', '--fail-on-unused-args', build_dir)
    if not args.gen_only:
        run(src, src / 'third_party/ninja/ninja', '-C', build_dir, '-j', str(args.jobs),
            'chrome_public_apk')
        if re.search(r'^xobrowser_cortex_a7\s*=\s*true\b', profile.read_text(), re.M):
            check_a7_objects(src, out)
        flags = out / 'gen/extensions/buildflags/buildflags.h'
        verify_apk.check_extension_flags(flags.read_text())
        apk = out / 'apks/ChromePublic.apk'
        verify_apk.verify(work, apk)
        print(apk)


if __name__ == '__main__':
    main()
