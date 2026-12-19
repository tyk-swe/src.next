#!/usr/bin/env python3
"""Collect EasyList network rules from a pinned local EasyList source checkout."""

import argparse
import gzip
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent


def collect(tree, subscription):
    template = (tree / (subscription + '.template')).read_text(encoding='utf-8')
    lines = ['! The EasyList authors (https://easylist.to/) — CC BY-SA 3.0',
             '! Network subset for XoBrowser. See README.chromium and LICENSE.']
    for source in re.findall(r'^%include easylist:([a-zA-Z0-9_./-]+)%', template, re.M):
        if any(tag in source for tag in ('popup', 'hide', 'header', '_abp', '_uBO')):
            continue
        lines.append('! ' + source)
        for raw in (tree / source).read_text(encoding='utf-8').splitlines():
            rule = raw.strip()
            if rule and not rule.startswith('!') and not re.search(r'#[@?$%]?#', rule):
                lines.append(rule)
    dest = ROOT / (subscription + '.txt.gz')
    with dest.open('wb') as output, gzip.GzipFile(
            filename='', mode='wb', fileobj=output, mtime=0) as archive:
        archive.write(('\n'.join(lines) + '\n').encode())
    print(dest.name, len(lines), dest.stat().st_size)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    args = parser.parse_args()
    for name in ('easylist', 'easyprivacy'):
        collect(args.checkout, name)
