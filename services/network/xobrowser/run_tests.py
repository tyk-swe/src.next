#!/usr/bin/env python3
"""Build and exercise the network matcher on a Linux host, without Chromium."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

# Small, deterministic rules used by matcher_test.cc. Keep them independent of
# changes to the bundled EasyList and EasyPrivacy subscriptions.
CUSTOM_RULES = """\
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
"""


def compile_table(output, inputs):
    subprocess.run([sys.executable, HERE / 'compile_rules.py',
                    '--output-bin', output, *inputs], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cxx', default=os.environ.get('CXX', 'c++'))
    parser.add_argument('--sanitize', action='store_true',
                        help='Enable AddressSanitizer and UndefinedBehaviorSanitizer')
    args = parser.parse_args()
    flags = ['-std=c++20', '-Wall', '-Wextra', '-Werror',
             '-DXOBROWSER_FILTER_NO_EMBEDDED_DATA', '-I', ROOT]
    if args.sanitize:
        flags += ['-O1', '-g', '-fsanitize=address,undefined',
                  '-fno-sanitize-recover=all', '-fno-omit-frame-pointer']
    else:
        flags += ['-O3']

    with tempfile.TemporaryDirectory(prefix='xobrowser-matcher-') as tmp:
        work = Path(tmp)
        binary = work / 'matcher_test'
        rules = work / 'custom.txt'
        rules.write_text(CUSTOM_RULES, encoding='ascii')
        custom = work / 'custom.bin'
        combined = work / 'combined.bin'
        compile_table(custom, [rules])
        lists = ROOT / 'third_party/xobrowser_filters'
        compile_table(combined, [lists / 'easylist.txt.gz',
                                 lists / 'easyprivacy.txt.gz'])
        subprocess.run([args.cxx, *flags, HERE / 'matcher.cc',
                        HERE / 'matcher_test.cc', '-o', binary], check=True)
        subprocess.run([binary, custom, combined], check=True, timeout=90)


if __name__ == '__main__':
    main()
