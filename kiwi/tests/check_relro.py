#!/usr/bin/env python3
"""Compare saved browser and child process maps from one XoBrowser session."""

import argparse
from pathlib import Path


def shared_region(maps):
    """Return the exact virtual range and ashmem backing of Chromium's shared RELRO."""
    regions = []
    for line in maps.splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) != 6 or parts[5] not in (
                '/dev/ashmem/cr_relro', '/dev/ashmem/cr_relro (deleted)'):
            continue
        span, mode, offset, device, inode, _ = parts
        begin, end = (int(value, 16) for value in span.split('-'))
        if mode != 'r--s' or int(offset, 16) != 0 or int(inode) <= 0:
            raise ValueError('Expected a shared read-only RELRO mapping backed by a file')
        if not 0 < begin < end <= 2**32 or begin % 4096 or end % 4096:
            raise ValueError('Invalid 32-bit RELRO range')
        regions.append((begin, end, device, int(inode)))
    if len(regions) != 1:
        raise ValueError(f'Expected one cr_relro mapping, found {len(regions)}')
    return regions[0]


def verify(browser, children):
    if not children:
        raise ValueError('Capture at least one child process')
    reference = shared_region(browser)
    for index, child in enumerate(children, start=1):
        try:
            if shared_region(child) != reference:
                raise ValueError('RELRO address range or backing file differs from the browser')
        except ValueError as error:
            raise ValueError(f'Child {index} failed the sharing check. {error}') from error
    return reference[1] - reference[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('browser', type=Path, help='Saved /proc/<pid>/maps for the browser')
    parser.add_argument('children', nargs='+', type=Path, help='Saved maps for active children')
    args = parser.parse_args()
    if len({f.resolve() for f in [args.browser, *args.children]}) != 1 + len(args.children):
        parser.error('Use a distinct capture for each process')
    size = verify(args.browser.read_text(), [f.read_text() for f in args.children])
    print(f'Browser and {len(args.children)} child processes share a {size // 1024} KiB RELRO')


if __name__ == '__main__':
    main()
