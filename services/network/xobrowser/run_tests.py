#!/usr/bin/env python3
"""Build and exercise the network matcher on a Linux host, without Chromium.

Run with --benchmark to measure the bundled filters against a fixed URL mix.
For a comparison, use the same runner on an earlier source tree:

    python3 services/network/xobrowser/run_tests.py --benchmark
    python3 services/network/xobrowser/run_tests.py --benchmark /path/to/old/tree

The old tree supplies the matcher and rule compiler. The subscriptions,
test cases and host compiler stay the same for both runs.
"""

import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

# Small, deterministic rules used by matcher_test.cc. Keep them independent of
# changes to the bundled EasyList and EasyPrivacy subscriptions.
DOMAINS = [f'd{i}.test' for i in range(16)]
CUSTOM_RULES = f"""\
||ads.example.com^
@@||ads.example.com/safe.js
||trk.example.org^$third-party
||onlyjs.example.net^$script
||dom.example.io^$domain=allow.com|~skip.allow.com
||sep.test/ad^
/promo/banner_*.js
@@/promo/banner_ok.js
||exact.test/*end|
||blocked.test^
@@/allowed_token
@@||safe.blocked.test^
||adgw-*.example^
||metrics.test/collect$third-party
@@||metrics.test/collect-safe$third-party
/once-only.js|
/tracker-pixel*
/stats.php?*http
/client_*.js*report|
|https://start.test/path
||lists.test/positive$domain={'|'.join(DOMAINS)}
||lists.test/negative$domain={'|'.join('~' + d for d in DOMAINS)}
||lists.test/mixed$domain={'|'.join(DOMAINS)}|~skip.d0.test
||port.test:8181/collect
||star.test/^ad
"""


def compile_table(source, output, inputs):
    subprocess.run([sys.executable, source / 'compile_rules.py',
                    '--output-bin', output, *inputs], check=True)


def without_hints(table):
    """Clear the optional path, token and domain hints, as on older XBF2."""
    data = bytearray(table)
    rules, count, text = struct.unpack_from('<III', data, 56)
    for pos in range(rules, rules + count * 12, 12):
        domains, = struct.unpack_from('<I', data, pos + 4)
        if domains:
            data[text + domains - 1] = 0
        data[pos + 10] &= 63
        data[pos + 11] = 0
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cxx', default=os.environ.get('CXX', 'c++'))
    parser.add_argument('--sanitize', action='store_true',
                        help='Enable ASan and UBSan')
    parser.add_argument('--benchmark', type=Path, nargs='?', const=ROOT,
                        metavar='TREE', help='Benchmark this checkout or TREE')
    args = parser.parse_args()
    root = (args.benchmark or ROOT).resolve()
    source = root / 'services/network/xobrowser'
    flags = ['-std=c++20', '-Wall', '-Wextra', '-Werror',
             '-DXOBROWSER_FILTER_NO_EMBEDDED_DATA', '-I', root]
    if args.sanitize:
        flags += ['-O1', '-g', '-fsanitize=address,undefined',
                  '-fno-sanitize-recover=all', '-fno-omit-frame-pointer']
    else:
        flags += ['-O3']

    with tempfile.TemporaryDirectory(prefix='xobrowser-matcher-') as tmp:
        work = Path(tmp)
        binary = work / 'matcher_test'
        combined = work / 'combined.bin'
        lists = ROOT / 'third_party/xobrowser_filters'
        compile_table(source, combined, [lists / 'easylist.txt.gz',
                                         lists / 'easyprivacy.txt.gz'])
        subprocess.run([args.cxx, *flags, source / 'matcher.cc',
                        HERE / 'matcher_test.cc', '-o', binary], check=True)
        if args.benchmark:
            subprocess.run([binary, '--benchmark', combined], check=True,
                           timeout=90)
            return
        rules = work / 'custom.txt'
        rules.write_text(CUSTOM_RULES, encoding='ascii')
        custom = work / 'custom.bin'
        compile_table(source, custom, [rules])
        subprocess.run([binary, custom, combined], check=True, timeout=90)
        legacy = work / 'legacy.bin'
        legacy.write_bytes(without_hints(custom.read_bytes()))
        subprocess.run([binary, legacy, '--fixture-only'], check=True, timeout=90)


if __name__ == '__main__':
    main()
