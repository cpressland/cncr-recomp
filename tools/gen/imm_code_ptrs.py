"""Find code reached only through an immediate: functions whose address is
pushed or stored as a constant, and never called directly.

MSVC registers each static object's destructor with `push offset dtor;
call _atexit`, and a callback is often handed over the same way (`push
offset proc; ...; call CreateThread`, `mov [ecx+8], offset handler`).
Nothing calls such a function directly and its address isn't in data, so
neither the disassembler nor data_code_ptrs.py finds it, and the indirect
call that finally reaches it (`_atexit`'s list, at exit) finds no lifted
function (`ICALL: unresolved`). Game.exe's first run stopped on one.

So every immediate in a catalogued function's instructions (push imm32, mov
reg/mem, imm32) that points into a code section, at a place no catalogued
function covers and that looks like a function start (just after int3, nop
or ret padding, or 16-byte aligned), is added to run_seeds.json. The seeds
already there are read too, from their start to their first ret (a
constructor table's entry, found by data_code_ptrs.py, is what registers the
destructor), and so are the ones this finds, until no more turn up.

Hand-written code keeps its tables beside it. Miles' mixer (Mss32.dll's
MSSMIXER section) has a table of 128 entry points into its own routines in
the middle of its code, which the disassembler read as instructions; the
routines it names, reached only through it, weren't lifted. So a run of
TABLE_RUN or more consecutive dwords inside a code section, every one of
them an address in that same section, is taken as such a table, and each of
its targets that no catalogued function covers is seeded, function start or
not: a run that long doesn't happen by chance. (A switch's jump table is
such a run too, but its targets are inside the function that uses it,
already lifted, so it adds nothing.)

    .venv/bin/python -I tools/gen/imm_code_ptrs.py MODULE functions.json run_seeds.json
"""
import bisect
import json
import os
import re
import sys

import pefile
from capstone import CS_ARCH_X86, CS_MODE_32, Cs

PAD = {0xCC, 0x90, 0xC3}
TABLE_RUN = 16


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    path, funcs_path, seeds_path = argv
    pe = pefile.PE(path)
    img = pe.get_memory_mapped_image()
    base = pe.OPTIONAL_HEADER.ImageBase
    code = [(base + s.VirtualAddress, base + s.VirtualAddress + max(s.Misc_VirtualSize, s.SizeOfRawData))
            for s in pe.sections if s.Characteristics & 0x20000000]
    cat = json.load(open(funcs_path))['functions']
    spans = sorted((f['address'], f.get('end') or f['address'] + 1) for f in cat)
    starts = [a for a, _ in spans]
    seeds = json.load(open(seeds_path)) if os.path.exists(seeds_path) else []
    known = set(starts) | {s['address'] for s in seeds}

    def covered(va):
        k = bisect.bisect_right(starts, va) - 1
        return k >= 0 and spans[k][0] <= va < spans[k][1]

    def looks_like_start(va):
        off = va - base
        return off > 0 and (img[off - 1] in PAD or va % 16 == 0) and img[off] not in PAD

    md = Cs(CS_ARCH_X86, CS_MODE_32)
    added = 0

    def seed_code(a):
        """A seed's instructions, from its start to its first ret (at most 4 KB)."""
        for ins in md.disasm(img[a - base:a - base + 0x1000], a):
            yield ins
            if ins.mnemonic in ('ret', 'retn', 'int3'):
                return

    work = [(a, e) for a, e in spans if e > a] + [(s['address'], None) for s in seeds]
    while work:
        a, e = work.pop()
        insns = md.disasm(img[a - base:e - base], a) if e else seed_code(a)
        for ins in insns:
            if ins.mnemonic not in ('push', 'mov'):
                continue
            m = re.search(r'(?:^|, )(0x[0-9a-f]{6,8})$', ins.op_str)
            if not m:
                continue
            va = int(m.group(1), 16)
            if va in known or not any(lo <= va < hi for lo, hi in code):
                continue
            if covered(va) or not looks_like_start(va):
                continue
            seeds.append({'address': va, 'from': ins.address})
            known.add(va)
            work.append((va, None))
            added += 1
    tables = 0
    for lo, hi in code:
        at = lo
        while at + 4 <= hi:
            n = 0
            while at + 4 * (n + 1) <= hi and lo <= int.from_bytes(img[at - base + 4 * n:at - base + 4 * n + 4], 'little') < hi:
                n += 1
            if n < TABLE_RUN:
                at += 1
                continue
            tables += 1
            for k in range(n):
                va = int.from_bytes(img[at - base + 4 * k:at - base + 4 * k + 4], 'little')
                if va not in known and not covered(va):
                    seeds.append({'address': va, 'from': at + 4 * k})
                    known.add(va)
                    added += 1
            at += 4 * n
    with open(seeds_path, 'w') as f:
        json.dump(seeds, f, indent=2)
    print(f'{added} code addresses found as immediates and in {tables} tables in code -> {seeds_path}')


if __name__ == '__main__':
    main(sys.argv[1:])
