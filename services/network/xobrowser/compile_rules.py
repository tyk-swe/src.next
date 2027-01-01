#!/usr/bin/env python3
"""Build XoBrowser's immutable network filter index from local subscriptions."""

import argparse
import collections
import gzip
from pathlib import Path
import re
import struct

# The order is shared with RequestType in matcher.h.
TYPES = ('script', 'image', 'stylesheet', 'xmlhttprequest', 'subdocument',
         'media', 'font', 'object', 'ping', 'websocket', 'other')
ALL = (1 << len(TYPES)) - 1
ALLOW, THIRD, FIRST, LEFT, RIGHT, DOMAIN = (1, 2, 4, 8, 16, 32)
LITERAL, LARGE_ID = 64, 128
HOST = re.compile(r'^\|\|([a-z0-9_-]+(?:\.[a-z0-9_-]+)+)(?=[\^/:]|$)')
SITE = re.compile(r'~?[a-z0-9_-]+(?:\.[a-z0-9_-]+)*')
HOST_BITS, TOKEN_BITS = 16, 14


def parse(line):
    """Do not broaden a rule when an option cannot be represented."""
    if not line.isascii() or not line or line.startswith(('!', '[')):
        return
    flags = ALLOW if line.startswith('@@') else 0
    pattern, _, options = line.removeprefix('@@').lower().partition('$')
    if not pattern or (pattern.startswith('/') and pattern.endswith('/') and len(pattern)>1):
        return
    domains = ''
    include = exclude = 0
    has_types = False
    for option in options.split(',') if options else ():
        if option in ('third-party', '~third-party'):
            flags |= THIRD if option == 'third-party' else FIRST
        elif option.startswith('domain='):
            domains = option[7:]
            if not all(SITE.fullmatch(d) for d in domains.split('|')):
                return
        elif option.removeprefix('~') == 'document':
            # Top-level navigations are never intercepted.
            if option == 'document':
                has_types = True
        elif option.removeprefix('~') in TYPES:
            bit = 1 << TYPES.index(option.removeprefix('~'))
            if option.startswith('~'):
                exclude |= bit
            else:
                include |= bit
                has_types = True
        else:
            return
    mask = (include if has_types else ALL) & ~exclude
    if not mask:
        return
    if pattern.endswith('|'):
        flags |= RIGHT
        pattern = pattern[:-1]
    host = ''
    match = HOST.match(pattern)
    if match:
        host = match[1]
        if len(host)>253:
            return
        pattern = pattern[match.end():]
        if pattern == '^' and not flags & RIGHT:
            pattern = ''
    elif pattern.startswith('||'):
        flags |= DOMAIN
        pattern = pattern[2:]
    elif pattern.startswith('|'):
        flags |= LEFT
        pattern = pattern[1:]
    # A trailing wildcard consumes any remaining suffix, even with a right
    # anchor. Strip it after host extraction to keep "||name.test*" generic.
    if pattern.endswith('*'):
        pattern = pattern.rstrip('*')
        flags &= ~RIGHT
    if '|' in pattern or (not host and not tokens(pattern)):
        return
    return host, pattern, domains, mask, flags


def tokens(pattern):
    return {part[i:i+4] for part in re.split(r'[*^]', pattern)
            for i in range(len(part)-3)}


# Rare in the filter lists but present on virtually every request. For
# instance, indexing "/stats.php?*http" by "http" scans every URL.
COMMON_TOKENS = set().union(*(tokens(s + '://www.')
                              for s in ('http', 'https', 'ws', 'wss')))


def host_hash(host):
    value = 2166136261
    for c in host[::-1].encode():
        value = ((value ^ c) * 16777619) & 0xffffffff
    return value ^ (value >> 16)


def build(inputs):
    rules = set()
    for path in inputs:
        source = gzip.open if path.suffix == '.gz' else open
        with source(path, 'rt', encoding='utf-8') as stream:
            lines = [l.strip() for l in stream if l.strip() and not l.startswith('!')]
        parsed = {r for line in lines if (r := parse(line))}
        print(f'{path.name} {len(parsed)} distinct supported network rules from {len(lines)} lines')
        rules.update(parsed)
    return sorted(rules)


class Index:
    def __init__(self, rules):
        self.text = bytearray()
        self.offsets = {}
        # Guarantee offset 0 is always the empty string so matchers can fast-path it.
        self.intern('')
        self.rules = []
        hosts = collections.defaultdict(list)
        generic = []
        for host, pattern, domains, mask, flags in rules:
            rule = pattern, domains, mask, flags
            if host:
                hosts[host].append(rule)
            else:
                generic.append(rule)
        self.host_index(hosts)
        self.token_index(generic)
        if len(self.rules) >= 65536:
            raise ValueError('Conditional rule index exceeds 16 bits')

    def intern(self, text):
        if text not in self.offsets:
            self.offsets[text] = len(self.text)
            self.text.extend(text.encode() + b'\0')
        return self.offsets[text]

    def intern_domains(self, domains):
        if domains in self.offsets or domains.count('|') < 11:
            return self.intern(domains)
        names = domains.split('|')
        # Add a Bloom filter before long lists. Plain strings are always
        # preceded by NUL, so nonzero metadata is unambiguous. The offset
        # still points to the original list, including for XBF2 readers
        # without the prefilter.
        # Use 8-16 bits per entry, capped at the 16-bit hash space.
        # Header: log2(byte count) and two flags for allowed list forms.
        shift = min(13, len(names).bit_length())
        bits = bytearray(1 << shift)
        header = shift
        for name in names:
            header |= 64 if name.startswith('~') else 128
            h = host_hash(name.removeprefix('~'))
            for v in (h, h >> 16):
                bits[(v >> 3) & (len(bits) - 1)] |= 1 << (v & 7)
        self.text.extend(bits)
        self.text.append(header)
        return self.intern(domains)

    def append(self, rule, lookup=0):
        pattern, domains, mask, flags = rule
        self.rules.append((self.intern(pattern), self.intern_domains(domains),
                           mask, flags, lookup))

    def host_index(self, groups):
        # The high byte is a hash tag. Only a tag hit reads the hostname.
        buckets = [[] for _ in range(1 << HOST_BITS)]
        self.hosts = bytearray()
        for name, group in groups.items():
            h = host_hash(name)
            if len(self.hosts) >= (1 << 24):
                raise ValueError('Host table offset exceeds 24 bits')
            buckets[h & (len(buckets)-1)].append((h & 0xff000000) | len(self.hosts))
            self.hosts.append(len(name))
            self.hosts.extend(name.encode())
            if group == [('', '', ALL, 0)]:
                self.hosts.append(0)
            elif group == [('', '', ALL, THIRD)]:
                self.hosts.append(1)
            else:
                self.hosts.append(2)
                self.hosts.extend(struct.pack('<HH', len(self.rules), len(group)))
                for rule in group:
                    # Reject unrelated paths before reading each pattern from
                    # the text table, especially on large shared CDNs.
                    path = rule[0]
                    tag = (ord(path[1]) if len(path) >= 2 and path[0] == '/'
                           and path[1] not in '^*' else 0)
                    self.append(rule, tag)
        self.offsets_host = [0]
        self.entries = []
        for bucket in buckets:
            self.entries.extend(bucket)
            self.offsets_host.append(len(self.entries))

    def token_index(self, generic):
        # Index each pattern by one relatively rare four-byte literal. Avoid
        # common URL fragments that would send most requests to a slow path.
        counts = collections.Counter(t for r in generic for t in tokens(r[0]))
        buckets = [[] for _ in range(1 << TOKEN_BITS)]
        self.bits = [0] * 2048
        self.allow_bits = [0] * 2048
        for rule in generic:
            value = min(tokens(rule[0]),
                        key=lambda t: (t in COMMON_TOKENS, counts[t], t))
            key = int.from_bytes(value.encode(), 'big')
            h = ((key * 2654435761) & 0xffffffff) >> 16
            word = h >> 5
            bit = 1 << (h & 31)
            self.bits[word] |= bit
            if rule[3] & ALLOW:
                self.allow_bits[word] |= bit
            buckets[h >> (16-TOKEN_BITS)].append((key, value, rule))
        self.keys = []
        self.offsets_token = [len(self.rules)]
        next_id = 1
        for bucket in buckets:
            for key, value, rule in bucket:
                pattern, domains, mask, flags = rule
                offset = pattern.index(value)
                # Reuse XBF2's reserved byte. Literal matches start at a
                # fixed distance before the current token. Remaining rules
                # search the whole URL once per request, even if the token
                # occurs repeatedly. ID 0 is uncached (also for older data).
                lookup = 0
                if (not flags & (LEFT | DOMAIN) and '*' not in pattern
                        and '^' not in pattern and offset <= 255):
                    flags |= LITERAL
                    lookup = offset
                elif next_id < 512:
                    if next_id >= 256:
                        flags |= LARGE_ID
                    lookup = next_id & 255
                    next_id += 1
                self.keys.append(key)
                self.append((pattern, domains, mask, flags), lookup)
            self.offsets_token.append(len(self.rules))

    def to_bytes(self):
        if len(self.rules) >= 65536:
            raise ValueError('Rule count exceeds 16 bits')

        def align4(buf):
            pad = (-len(buf)) & 3
            if pad:
                buf.extend(b'\0' * pad)

        out = bytearray(76)  # 19 * uint32_t header
        host_offsets_off = len(out)
        out.extend(struct.pack(f'<{len(self.offsets_host)}I', *self.offsets_host))
        host_entries_off = len(out)
        out.extend(struct.pack(f'<{len(self.entries)}I', *self.entries))
        hosts_off = len(out)
        out.extend(self.hosts)
        align4(out)
        token_bits_off = len(out)
        out.extend(struct.pack(f'<{len(self.bits)}I', *self.bits))
        allow_token_bits_off = len(out)
        out.extend(struct.pack(f'<{len(self.allow_bits)}I', *self.allow_bits))
        token_offsets_off = len(out)
        out.extend(struct.pack(f'<{len(self.offsets_token)}H', *self.offsets_token))
        align4(out)
        token_keys_off = len(out)
        out.extend(struct.pack(f'<{len(self.keys)}I', *self.keys))
        rules_off = len(out)
        for rule in self.rules:
            out.extend(struct.pack('<IIHBB', *rule))
        text_off = len(out)
        out.extend(self.text)
        align4(out)

        struct.pack_into(
            '<19I',
            out,
            0,
            0x32464258,  # 'XBF2'
            2,
            len(out),
            HOST_BITS,
            TOKEN_BITS,
            host_offsets_off,
            host_entries_off,
            len(self.entries),
            hosts_off,
            len(self.hosts),
            token_bits_off,
            token_offsets_off,
            token_keys_off,
            len(self.keys),
            rules_off,
            len(self.rules),
            text_off,
            len(self.text),
            allow_token_bits_off,
        )
        return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-bin', type=Path, required=True,
                        help='Output binary table file')
    parser.add_argument('--output-asm', type=Path,
                        help='Optional ELF assembly wrapper using .incbin')
    parser.add_argument('--incbin-path',
                        help='Path passed to .incbin inside --output-asm')
    parser.add_argument('inputs', nargs='+', type=Path)
    args = parser.parse_args()

    index = Index(build(args.inputs))
    blob = index.to_bytes()
    args.output_bin.parent.mkdir(parents=True, exist_ok=True)
    args.output_bin.write_bytes(blob)
    print(f'Wrote {args.output_bin} ({len(blob)} bytes, '
          f'{len(index.entries)} hosts, {len(index.keys)} token rules, '
          f'{len(index.rules)} conditional rules)')

    if args.output_asm:
        incbin = args.incbin_path or args.output_bin.as_posix()
        asm = (
            '.section .rodata.xobrowser_filters,"a",%progbits\n'
            '.balign 4\n'
            '.hidden kXoBrowserFilterData\n'
            '.global kXoBrowserFilterData\n'
            '.type kXoBrowserFilterData, %object\n'
            'kXoBrowserFilterData:\n'
            f'.incbin "{incbin}"\n'
            '.size kXoBrowserFilterData, . - kXoBrowserFilterData\n'
            '.hidden kXoBrowserFilterDataSize\n'
            '.global kXoBrowserFilterDataSize\n'
            '.type kXoBrowserFilterDataSize, %object\n'
            '.balign 4\n'
            'kXoBrowserFilterDataSize:\n'
            f'.long {len(blob)}\n'
            '.size kXoBrowserFilterDataSize, 4\n'
        )
        args.output_asm.parent.mkdir(parents=True, exist_ok=True)
        args.output_asm.write_text(asm, encoding='ascii')


if __name__ == '__main__':
    main()
