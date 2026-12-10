"""Renegade's MIX1 archives: `Data/*.mix`, `always.dat`, `Always2.dat`.

For looking into the game's data and for tests; the game reads its own
archives, so nothing here is needed to play.

The layout (W3D's wwlib, MixFileFactoryClass), all little-endian:

    0   "MIX1"
    4   u32 offset of the entry table
    8   u32 offset of the name table
    ... the files' bytes, each starting on an 8-byte boundary

    entry table:  u32 count, then count x { u32 crc, u32 offset, u32 size },
                  sorted by crc (a case-blind CRC of the name), for lookup
    name table:   u32 count, then count x { u8 length, the name and a NUL },
                  in the entry table's order

    .venv/bin/python -I tools/mix/mix.py list ARCHIVE [PATTERN]
    .venv/bin/python -I tools/mix/mix.py extract ARCHIVE OUTDIR [PATTERN]
    .venv/bin/python -I tools/mix/mix.py summary GAME/Data      # every archive, counted by kind

PATTERN is a shell pattern, matched case-blind against the names.
"""
import collections
import fnmatch
import os
import struct
import sys


class Mix:
    def __init__(self, path):
        self.path = path
        self.f = open(path, 'rb')
        size = os.fstat(self.f.fileno()).st_size
        head = self.f.read(12)
        if len(head) != 12 or head[:4] != b'MIX1':
            raise ValueError(f'{path}: not a MIX1 archive')
        at_entries, at_names = struct.unpack_from('<II', head, 4)
        if not (12 <= at_entries < size and 12 <= at_names < size):
            raise ValueError(f'{path}: tables outside the file')
        self.f.seek(at_entries)
        (n,) = struct.unpack('<I', self.f.read(4))
        raw = self.f.read(12 * n)
        if len(raw) != 12 * n:
            raise ValueError(f'{path}: entry table cut short')
        entries = [struct.unpack_from('<III', raw, 12 * i) for i in range(n)]
        self.f.seek(at_names)
        (m,) = struct.unpack('<I', self.f.read(4))
        if m != n:
            raise ValueError(f'{path}: {n} entries but {m} names')
        names = []
        for _ in range(m):
            (length,) = self.f.read(1)
            names.append(self.f.read(length).rstrip(b'\0').decode('latin-1'))
        self.files = []
        for name, (crc, offset, length) in zip(names, entries):
            if offset + length > size:
                raise ValueError(f'{path}: {name} runs past the end')
            self.files.append((name, offset, length, crc))

    def match(self, pattern=None):
        if not pattern:
            return list(self.files)
        p = pattern.lower()
        return [e for e in self.files if fnmatch.fnmatchcase(e[0].lower(), p)]

    def read(self, entry):
        self.f.seek(entry[1])
        return self.f.read(entry[2])

    def close(self):
        self.f.close()


def safe_join(out, name):
    """out/name, refusing a name that climbs out of out."""
    rel = os.path.normpath(name.replace('\\', '/'))
    if rel.startswith('..') or os.path.isabs(rel):
        raise ValueError(f'unsafe name in archive: {name!r}')
    return os.path.join(out, rel)


def main(argv):
    if len(argv) < 2 or argv[0] not in ('list', 'extract', 'summary'):
        raise SystemExit(__doc__)
    cmd = argv[0]
    if cmd == 'summary':
        total = collections.Counter()
        for fn in sorted(os.listdir(argv[1]), key=str.lower):
            path = os.path.join(argv[1], fn)
            if not os.path.isfile(path):
                continue
            with open(path, 'rb') as f:
                if f.read(4) != b'MIX1':
                    continue
            m = Mix(path)
            kinds = collections.Counter(os.path.splitext(e[0])[1].lower() or '(none)' for e in m.files)
            total.update(kinds)
            print(f'{fn:28} {len(m.files):6} files  ' + ' '.join(f'{k}:{v}' for k, v in kinds.most_common(6)))
            m.close()
        print('all:', ' '.join(f'{k}:{v}' for k, v in total.most_common()))
        return
    m = Mix(argv[1])
    if cmd == 'list':
        for name, offset, length, crc in m.match(argv[2] if len(argv) > 2 else None):
            print(f'{crc:08X} {offset:10} {length:10}  {name}')
    else:
        if len(argv) < 3:
            raise SystemExit(__doc__)
        out = argv[2]
        got = m.match(argv[3] if len(argv) > 3 else None)
        for e in got:
            dst = safe_join(out, e[0])
            os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
            with open(dst, 'wb') as f:
                f.write(m.read(e))
        print(f'{len(got)} files to {out}')
    m.close()


if __name__ == '__main__':
    main(sys.argv[1:])
